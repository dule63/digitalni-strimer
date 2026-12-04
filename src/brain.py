"""Poziv Claude-a: chat kontekst plus persona -> odgovor strimera."""

import json
import logging
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import anthropic

import safety
from persona import LORE_PATH, Persona
from prompts import render
from selector import OWN_LABEL
from simsbot.lumi import tokens_cost
from spoken import drop_numbers, drop_opener
from worn import has_worn_phrase

log = logging.getLogger(__name__)

MODEL = "claude-haiku-5-5"
MAX_TOKENS = 150  # namerno malo: odgovori se izgovaraju naglas, kratki su
# Ovim odgovorom LUMI preskace poruku koja joj se ne svidja (chat_reply.v2): nista se ne izgovara.
SKIP_WORD = "SKIP"
NO_GAME = "You are not playing a game right now."
_SKIP_RE = re.compile(r"\W*(skip)\b(.*)", re.I | re.S)


def is_skip(text: str) -> bool:
    """Da li je odgovor preskakanje (nista se ne izgovara).

    Odgovor pocinje recju SKIP (posle znakova kao ** ` " ( ), pa: velikim slovima i bilo sta iza
    ('SKIP boring', 'SKIP\\n\\nThis repeats.'), ili bilo kako napisano bez reci iza ('skip.', 'Skip!')
    ili sa razlogom posle crte, dvotacke, zareza, tacke-zareza ili zagrade ('skip - boring').
    'Skip school? Never.' i 'Skipping rope...' su obicne recenice.
    """
    match = _SKIP_RE.match(text or "")
    if match is None:
        return False
    word, rest = match.group(1), match.group(2).strip()
    if word.isupper():
        return True
    return not re.search(r"\w", rest) or rest[:1] in ("-", ",", ":", ";", "(", "–", "—")


# Sala u tisini (proba 2.12.: sale od 40-60 reci, pa je odgovor chatu kasnio 20 s). 30 reci je ~8 s na brzini 0.95;
# trazi se 8-20 (chat_idle.v3). Ni prva recenica ne sme preko: takva sala se ne izgovara.
IDLE_MAX_WORDS = 30
REPLY_MAX_WORDS = 22   # (proba 27.11.: odgovori od 25-45 reci drze chat u redu i zvuce kao AI)
REPLY_MIN_WORDS = 6      # kraci pocetak (kratko pitanje-eho) ne ostaje sam
REPLY_SLACK_WORDS = 12   # tada sledeca recenica sme da predje REPLY_MAX_WORDS za ovoliko
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


def shorten_reply(text: str, max_words: int = REPLY_MAX_WORDS, keep_first: bool = True) -> str:
    """Zadrzava cele recenice dok ne predje max_words (nikad se ne sece usred).

    keep_first: prva recenica ostaje i kad je duza od max_words; bez toga se tada vraca "".
    """
    sentences = [part for part in _SENTENCE_END.split(text.strip()) if part]
    if not sentences:
        return text
    if not keep_first and len(sentences[0].split()) > max_words:
        return ""
    kept, words = [sentences[0]], len(sentences[0].split())
    for sentence in sentences[1:]:
        words += len(sentence.split())
        # Strim 3.12.: od "Gypsy song? <odgovor>" ostalo je samo "Gypsy song?". Kratak pocetak dobija jos jednu.
        short = keep_first and len(" ".join(kept).split()) < REPLY_MIN_WORDS   # tisina ima strogu duzinu
        if words > max_words and not (short and words <= max_words + REPLY_SLACK_WORDS):
            break
        kept.append(sentence)
    return " ".join(kept)


def lone_echo(text: str) -> bool:
    """Od odgovora je ostalo samo kratko pitanje-eho (proba 4.12.: "Cook something?" - filter brojeva je izbacio
    ostatak). Takav odgovor se ne izgovara; poruka ceka sledeci odgovor."""
    text = text.strip()
    return text.endswith("?") and len(_SENTENCE_END.split(text)) == 1 and len(text.split()) < REPLY_MIN_WORDS


class Brain:
    def __init__(self, api_key: str, model: str = MODEL, log_dir: Path | None = None) -> None:
        self.client = anthropic.AsyncAnthropic(api_key=api_key)
        self.model = model
        self.log_dir = log_dir
        self.persona = Persona(lore=LORE_PATH)
        self.calls = 0
        self.input_tokens = 0
        self.output_tokens = 0
        self.cache_read_tokens = 0
        self.cache_write_tokens = 0

    @staticmethod
    def _history(context) -> str:
        if not context:
            return "Chat has been empty so far."
        lines = [f'Recent chat, oldest first. "{OWN_LABEL}" is what you said out loud:', ""]
        for msg in context:
            lines.append(f"{msg.user}: {msg.text}")
        return "\n".join(lines)

    def _build_prompt(self, target_user: str, target_text: str, context, game: str = "", worn=()) -> str:
        on_screen = f"On screen right now: {game}" if game else NO_GAME
        return render("chat_reply", game=on_screen, history=self._history(context), user=target_user, text=target_text,
                      worn=", ".join(worn) or "none")

    def _build_idle_prompt(self, move: str, context, quiet_seconds: float, game: str = "", earlier=(),
                           worn=()) -> str:
        on_screen = f"On screen right now: {game}" if game else NO_GAME
        bits = "\n".join(f"- {line}" for line in earlier) or "- nothing yet"
        tired = ", ".join(worn) or "none"
        return render("chat_idle", game=on_screen, history=self._history(context), earlier=bits, worn=tired,
                      seconds=int(quiet_seconds), move=move)

    def _build_event_prompt(self, description: str, context) -> str:
        return render("chat_event", history=self._history(context), description=description)

    async def respond(self, target_user: str, target_text: str, context, game: str = "", worn=()) -> str | None:
        """Vraca ocisceni odgovor, ili None ako nista ne treba izgovoriti (i kad LUMI kaze SKIP).

        game: kratak opis onoga sto je sad na ekranu (simsbot/notes.py), prazno kad LUMI ne igra.
        worn: izlizane reci iz svega sto je skoro izgovorila (Stage.worn_now).
        """
        return await self._complete("reply", self._build_prompt(target_user, target_text, context, game, worn))

    async def idle(self, move: str, context, quiet_seconds: float, game: str = "", earlier=(),
                   worn=()) -> str | None:
        """LUMI sama prica dok chat cuti; game je opis ekrana, earlier su njene ranije sale (da se na njih vraca)."""
        prompt = self._build_idle_prompt(move, context, quiet_seconds, game, earlier, worn)
        line = await self._complete("idle", prompt, IDLE_MAX_WORDS)
        phrases = [w.strip('"') for w in worn if w.startswith('"')]
        if line and has_worn_phrase(line, phrases):
            # Strim 3.12.: "crime scene" 6x. Sala u tisini nije obavezna: izlizana se ne izgovara, dolazi sledeca.
            log.info("Sala u tisini ponavlja izlizanu frazu - ne izgovara se: %s", line[:80])
            return None
        return line

    async def react(self, description: str, context) -> str | None:
        """Reakcija na follow, sub ili raid."""
        return await self._complete("event", self._build_event_prompt(description, context))

    async def _complete(self, kind: str, prompt: str, max_words: int = REPLY_MAX_WORDS) -> str | None:
        started = time.perf_counter()
        try:
            response = await self.client.messages.create(
                model=self.model,
                max_tokens=MAX_TOKENS,
                system=[{"type": "text", "text": self.persona.text(), "cache_control": {"type": "ephemeral"}}],
                thinking={"type": "disabled"},
                messages=[{"role": "user", "content": prompt}],
            )
        except anthropic.AuthenticationError:
            log.error("ANTHROPIC_API_KEY nije ispravan.")
            return None
        except anthropic.RateLimitError as exc:
            retry = exc.response.headers.get("retry-after", "?")
            log.warning("Rate limit, pokusaj ponovo za %ss.", retry)
            return None
        except anthropic.APIStatusError as exc:
            log.error("Greska API-ja (%s): %s", exc.status_code, exc.message)
            return None
        except anthropic.APIConnectionError:
            log.error("Nema veze sa Anthropic API-jem.")
            return None

        self.calls += 1
        self.input_tokens += response.usage.input_tokens
        self.output_tokens += response.usage.output_tokens
        self.cache_read_tokens += getattr(response.usage, "cache_read_input_tokens", 0) or 0
        self.cache_write_tokens += getattr(response.usage, "cache_creation_input_tokens", 0) or 0
        ms = int((time.perf_counter() - started) * 1000)

        if response.stop_reason == "refusal":
            log.warning("Model je odbio da odgovori na ovu poruku.")
            self._log_call(kind, response.usage, ms, 0)
            return None

        text = "".join(b.text for b in response.content if b.type == "text")
        if is_skip(text):
            self._log_call(kind + "-skip", response.usage, ms, 0)
            return None
        text = safety.clean_for_speech(text)
        text = drop_numbers(text)  # "Fun is at 4." se ne izgovara (proba 2.12.), ni u chatu ni u tisini
        if kind == "idle":
            text = drop_opener(text)
        if not text:
            self._log_call(kind, response.usage, ms, 0)
            return None
        if kind == "idle" and response.stop_reason == "max_tokens":
            # Odsecena na pola: poslednja, nedovrsena recenica se ne izgovara.
            text = " ".join(_SENTENCE_END.split(text.strip())[:-1])
            if not text:
                self._log_call(kind, response.usage, ms, 0)
                return None
        full = text
        text = shorten_reply(text, max_words, keep_first=kind != "idle")
        self._log_call(kind, response.usage, ms, len(text), raw=full if text != full else None)
        if not text:
            return None
        if kind == "reply" and lone_echo(text):
            log.info("Odgovor je samo pitanje-eho - ne izgovara se: %s", text)
            return None

        allowed, reason = safety.allow_outgoing(text)
        if not allowed:
            log.warning("Odgovor blokiran (%s): %s", reason, text[:80])
            return None

        return text

    def _log_call(self, kind: str, usage, ms: int, chars: int, raw: str | None = None) -> None:
        """Svaki uspesan poziv u log_dir/brain-DATUM.jsonl: tokeni (ulaz, izlaz, citanje kesa, upis u kes), vreme, duzina."""
        if self.log_dir is None:
            return
        entry = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "model": self.model,
            "kind": kind,
            "tokens": [usage.input_tokens, usage.output_tokens,
                       getattr(usage, "cache_read_input_tokens", 0) or 0,
                       getattr(usage, "cache_creation_input_tokens", 0) or 0],
            "ms": ms,
            "chars": chars,
        }
        if raw is not None:
            entry["raw"] = raw[:300]   # odgovor pre skracivanja (strim 3.12.: ostalo samo "Gypsy song?")
        try:
            self.log_dir.mkdir(exist_ok=True)
            today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            with open(self.log_dir / f"brain-{today}.jsonl", "a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError:
            log.exception("Poziv nije upisan u log.")

    def usage_summary(self) -> str:
        """Gruba procena troska po cenovniku modela (Haiku 5.5: $0,10 / $0,50 po M tokena), sa kesom."""
        cost = tokens_cost(self.model, self.input_tokens, self.output_tokens,
                           self.cache_read_tokens, self.cache_write_tokens)
        return (
            f"{self.calls} poziva, "
            f"{self.input_tokens} ulaznih + {self.output_tokens} izlaznih tokena "
            f"(kes: {self.cache_read_tokens} procitano, {self.cache_write_tokens} upisano), "
            f"~${cost:.4f}"
        )
