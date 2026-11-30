"""LUMI-in glas u igri: pitanje Claude-u (sa njenom licnoscu) i njen odgovor.

Jedan potez = jedna recenica koju LUMI kaze pre nego sto nesto uradi, i do tri
radnje redom. Sta je na potezu i zasto odlucuje simsbot/lead.py; ovde je samo
razgovor sa Claude-om: poziv u pozadinskoj niti (igra nikad ne ceka mrezu),
granice troska i log svakog poteza. Pored poteza LUMI odgovara i na prozore igre
(LumiPick): poseban poziv u drugoj niti, isti kesirani sistemski blok.
"""

import json
import logging
import re
import time
from collections import deque
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import anthropic
from pydantic import BaseModel, Field, ValidationError

from config import REPO_ROOT
from persona import Persona
from simsbot.strings import GameStrings

log = logging.getLogger(__name__)

MODEL = "claude-haiku-5-5"  # isto kao LUMI-in mozak za chat
MAX_TOKENS = 300
# Odgovor za prozor igre je kratak: recenica i broj (sims_window).
WINDOW_MAX_TOKENS = 150
PERSONA_PATH = REPO_ROOT / "persona" / "sims.md"

# Trosak u granicama: najmanji razmak izmedju dva pitanja i najvise po satu.
MIN_SECONDS_BETWEEN_CALLS = 8.0
MAX_CALLS_PER_HOUR = 240
# Odgovor stariji od ovoga se baca - Sim je u medjuvremenu mozda otisao u skolu.
RESULT_MAX_AGE_SECONDS = 20.0
# Prozor je otvoren samo nekoliko sekundi, pa njen odgovor brze stari.
WINDOW_RESULT_MAX_AGE_SECONDS = 10.0
# Posle greske mreze/servera (429, 5xx) pauza pre novog pitanja.
ERROR_BACKOFF_SECONDS = 30.0
# Prvo odbijanje (refusal) u nizu: brzo novo pitanje, bez chata i dogadjaja (lead.LumiLead); drugo: ERROR_BACKOFF.
REFUSAL_RETRY_SECONDS = 2.0
# Posle greske koja se ne popravlja sama (los kljuc, nema kredita) proba se redje -
# kredit moze da se dopuni i dok bot radi.
FATAL_BACKOFF_SECONDS = 60.0
COST_REPORT_EVERY = 25  # ispis troska na svakih N poteza

# $ po milion tokena (ulaz, izlaz) za modele koje koristimo i poredimo.
PRICES = {"claude-haiku-5-5": (0.10, 0.50), "claude-haiku-4-5": (1.00, 5.00)}
PRICE_PER_MTOK = PRICES["claude-haiku-5-5"]  # nepoznat model se racuna kao Haiku 5.5
# Kes (isti faktori za oba Haiku-a): citanje kosta 0.1 cene ulaza, upis u kes 1.25 cene ulaza.
CACHE_READ_FACTOR = 0.1
CACHE_WRITE_FACTOR = 1.25


def price_for(model: str) -> tuple[float, float]:
    """Cena (ulaz, izlaz) po milion tokena za dati model."""
    return PRICES.get(model, PRICE_PER_MTOK)


def tokens_cost(model: str, tokens_in: int, tokens_out: int, cache_read: int = 0, cache_write: int = 0) -> float:
    """Trosak u dolarima, sa kesom: citanje 0.1, upis 1.25 cene ulaza."""
    price_in, price_out = price_for(model)
    return (tokens_in * price_in + tokens_out * price_out
            + cache_read * price_in * CACHE_READ_FACTOR
            + cache_write * price_in * CACHE_WRITE_FACTOR) / 1_000_000


# Jedan LUMI-in potez: izgovori se pre radnje, ali se pise posle izbora.
# Polja idu redom kojim ih model pise: razlog (za nju, ne izgovara se), brojevi, prepisana imena, pa
# recenica o njima. Proba 24.11: recenica je bila prva ("Bathroom now"), a brojevi posle nje su pogodili
# tus i knjigu. Proba 26.11: brojevi su bili prvi, bez razmisljanja - u 23:33 sa energijom 33 dva TV programa.
# Docstring klase ide MODELU kao opis seme: samo kratko uputstvo na engleskom. Proba 27.11: ove beleske su bile
# docstring i Haiku 5.5 je zbog njih odbijao svaki potez (refusal).
class LumiTurn(BaseModel):
    """One turn in The Sims 4: a private reason, the chosen steps, their names, and the line LUMI says."""

    why: str = Field(description=(
        "One short private sentence, not spoken: what matters most for your Sim right now and what you will do. "
        "Look at the needs, the time and the notes."))
    steps: list[int] = Field(description=(
        "Numbers of the actions to do next, in order - like queuing clicks. One to three numbers. "
        "Empty list = leave the Sim doing what they are doing."))
    names: list[str] = Field(description=(
        "The same steps again, each copied word for word from the list, in the same order. "
        "Empty list when there are no steps."))
    say: str = Field(description=(
        "What LUMI says out loud right before it happens. One short line, at most 16 words, "
        "connected to the first step: a joke or an opinion about it, not the reason for it. Do not reuse phrases from your recent lines. "
        "Empty string when it is not worth a comment."))
    look: str = Field(default="", description=(
        "Name of one game panel to glance at before acting - only one listed under 'Keep in mind' this turn. "
        "Empty string almost always."))


# LUMI-in izbor u prozoru igre: recenica o ponudjenom i broj stavke (docstring ide modelu, kao gore).
class LumiPick(BaseModel):
    """A choice in a game window: the line LUMI says and the number of the option."""

    say: str = Field(description=(
        "What LUMI says out loud about what the window offers. One short joke or opinion, at most 16 words. "
        "Empty string when it is not worth a comment."))
    choice: int = Field(description="Number of the option to pick.")
    text: str = Field(description=(
        "Only when the window has a text field: what to type, at most 3 words. Otherwise empty string."))


SAY_MAX_WORDS = 18
# Haiku voli da pocne ovako bez obzira na uputstvo; na strimu to zvuci kao postapalica.
_FILLER_OPENERS = ("right", "alright", "all right", "okay", "ok", "so", "well")


# "Fun is 26 and food is 32" (proba nove persone 1.12.): recenica koja cita brojku potrebe se ne izgovara.
_STAT = re.compile(r"\b(hunger|food|bladder|energy|fun|social|hygiene)(?:'s| is| at)+ (?:at )?\d", re.I)


def tidy_say(text: str) -> str:
    """LUMI-ina recenica spremna za izgovor: bez postapalice na pocetku i ne duza od SAY_MAX_WORDS.

    Predugacka se skracuje na cele recenice (nikad usred recenice), a ako je i
    prva predugacka, ostaje cela - bolje duza nego odsecena.
    """
    # Zagrade se ne izgovaraju (proba 27.11: "...for everyone.}" - glas bi ih procitao ili zastao).
    text = " ".join(re.sub(r"[{}\[\]]", "", text or "").split())
    lowered = text.lower()
    for opener in _FILLER_OPENERS:
        for mark in (", ", ". ", "! "):
            if lowered.startswith(opener + mark):
                text = text[len(opener) + len(mark):]
                text = text[:1].upper() + text[1:]
                lowered = text.lower()
    if _STAT.search(text):
        text = " ".join(part for part in re.split(r"(?<=[.!?])\s+", text) if not _STAT.search(part))
    if len(text.split()) <= SAY_MAX_WORDS:
        return text
    kept: list[str] = []
    for sentence in re.findall(r"[^.!?]+[.!?]+|[^.!?]+$", text):
        if kept and len(" ".join(kept + [sentence.strip()]).split()) > SAY_MAX_WORDS:
            break
        kept.append(sentence.strip())
    return " ".join(kept)


class LumiPlayer:
    """Pita Claude-a (u pozadinskoj niti) i vodi racuna o trosku."""

    def __init__(self, client, model: str = MODEL, persona: Persona | None = None,
                 log_dir: Path | None = None, clock=time.monotonic,
                 strings: GameStrings | None = None) -> None:
        self.client = client
        self.strings = strings
        self.model = model
        self.persona = persona or Persona(PERSONA_PATH)
        self.log_dir = log_dir
        self.clock = clock
        self.disabled_reason: str | None = None if client is not None else "nema ANTHROPIC_API_KEY"
        self.calls = 0
        self.input_tokens = 0
        self.output_tokens = 0
        self.cache_read_tokens = 0
        self.cache_write_tokens = 0
        # Dve niti: prozor igre ne ceka iza poteza (a potez ne iza prozora).
        self._executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="lumi")
        self._future: Future | None = None
        self._window_future: Future | None = None
        self._asked_at = float("-inf")
        self._window_asked_at = float("-inf")
        self._not_before = float("-inf")
        self._recent_calls: deque[float] = deque()
        self.refusals = 0   # odbijanja zaredom; dok nije 0, pitanje za potez ide bez chata i dogadjaja

    @property
    def available(self) -> bool:
        return self.disabled_reason is None

    @property
    def waiting(self) -> bool:
        """Pitanje je postavljeno, odgovor jos nije preuzet."""
        return self._future is not None

    def cost(self) -> float:
        return tokens_cost(self.model, self.input_tokens, self.output_tokens,
                           self.cache_read_tokens, self.cache_write_tokens)

    def hurry(self) -> None:
        """Sledece pitanje ne ceka razmak izmedju poteza (neko zvoni)."""
        self._asked_at = float("-inf")

    def can_ask(self, now: float) -> bool:
        if self.client is None or self._future is not None or now < self._not_before:
            return False
        if now - self._asked_at < MIN_SECONDS_BETWEEN_CALLS:
            return False
        return self._calls_left(now)

    def ask(self, prompt: str, shown: list[dict], game_time, now: float) -> None:
        """Postavlja pitanje za potez; odgovor se preuzima sa take()."""
        self._asked_at = now
        self._recent_calls.append(now)
        self._future = self._executor.submit(self._call, self.persona.text(), prompt, shown, game_time)

    def can_ask_window(self, now: float) -> bool:
        """Prozor se pita i kad je potez upravo pitan: ne gleda razmak izmedju poteza, deli sat i pauzu posle greske."""
        if self.client is None or self._window_future is not None or now < self._not_before:
            return False
        return self._calls_left(now)

    def ask_window(self, prompt: str, shown: list[dict], game_time, now: float) -> None:
        """Postavlja pitanje za prozor; odgovor (LumiPick u 'turn') se preuzima sa take_window()."""
        self._window_asked_at = now
        self._recent_calls.append(now)
        self._window_future = self._executor.submit(self._call, self.persona.text(), prompt, shown, game_time,
                                                    LumiPick, WINDOW_MAX_TOKENS)

    def take(self, now: float, messages: list[str]) -> dict | None:
        """Odgovor na poslednje pitanje.

        None = jos se ceka. Inace recnik: {'turn': LumiTurn, 'shown': [...], ...},
        ili {'failed': razlog} kad odgovora nema (greska, zakasnio, nerazumljiv).
        Uz 'failed' ide 'down': True kad do LUMI uopste nije moglo da se dodje.
        """
        if self._future is None or not self._future.done():
            return None
        future, self._future = self._future, None
        return self._settle(self._result_of(future), now, messages, self._asked_at, RESULT_MAX_AGE_SECONDS)

    def take_window(self, now: float, messages: list[str]) -> dict | None:
        """Kao take(), za pitanje o prozoru: 'turn' je tada LumiPick."""
        if self._window_future is None or not self._window_future.done():
            return None
        future, self._window_future = self._window_future, None
        return self._settle(self._result_of(future), now, messages, self._window_asked_at,
                            WINDOW_RESULT_MAX_AGE_SECONDS)

    def _calls_left(self, now: float) -> bool:
        while self._recent_calls and now - self._recent_calls[0] > 3600:
            self._recent_calls.popleft()
        return len(self._recent_calls) < MAX_CALLS_PER_HOUR

    @staticmethod
    def _result_of(future: Future) -> dict:
        try:
            return future.result()
        except Exception as exc:  # nista iz pozadinske niti ne sme da zaglavi LUMI
            log.exception("LUMI poziv je pao.")
            return {"retry": f"{type(exc).__name__}: {exc}"}

    def _settle(self, result: dict, now: float, messages: list[str], asked_at: float, max_age: float) -> dict:
        """Zajednicko za potez i prozor: greska, brojanje tokena, odbijeno, nerazumljivo, zakasnelo."""
        if "fatal" in result:
            self.disabled_reason = result["fatal"]
            self._not_before = now + FATAL_BACKOFF_SECONDS
            messages.append(f"LUMI nije dostupna ({self.disabled_reason}) - nova proba za {FATAL_BACKOFF_SECONDS:.0f} s.")
            return {"failed": self.disabled_reason, "down": True}
        if "retry" in result:
            self._not_before = now + ERROR_BACKOFF_SECONDS
            messages.append(f"LUMI nije odgovorila ({result['retry']}) - nova proba za {ERROR_BACKOFF_SECONDS:.0f} s.")
            return {"failed": result["retry"], "down": True}

        self.disabled_reason = None
        self.calls += 1
        self.input_tokens += result["usage"][0]
        self.output_tokens += result["usage"][1]
        self.cache_read_tokens += result["usage"][2]
        self.cache_write_tokens += result["usage"][3]
        if self.calls % COST_REPORT_EVERY == 0:
            messages.append(f"LUMI trosak: {self.calls} poteza, {self.input_tokens} + {self.output_tokens} "
                            f"tokena (kes: {self.cache_read_tokens} procitano, {self.cache_write_tokens} upisano), "
                            f"~${self.cost():.2f}")
        if result["stop_reason"] == "refusal":
            self.refusals += 1
            if self.refusals == 1:
                self._not_before = now + REFUSAL_RETRY_SECONDS
                messages.append(f"LUMI je odbila ovaj potez (refusal) - pitam ponovo za {REFUSAL_RETRY_SECONDS:.0f} s, "
                                "bez chata i dogadjaja.")
            else:
                self._not_before = now + ERROR_BACKOFF_SECONDS
                messages.append(f"LUMI je odbila ovaj potez (refusal) - nova proba za {ERROR_BACKOFF_SECONDS:.0f} s.")
            return {"failed": "odbijeno", "refused": True}
        self.refusals = 0
        if result["turn"] is None:
            messages.append(f"LUMI-in odgovor nije razumljiv (stop: {result['stop_reason']}) - pitam ponovo.")
            return {"failed": "nerazumljiv odgovor"}
        if now - asked_at > max_age:
            return {"failed": "zakasnio"}
        return result

    def _call(self, system: str, prompt: str, shown: list[dict], game_time,
              output_format: type[BaseModel] = LumiTurn, max_tokens: int = MAX_TOKENS) -> dict:
        """U pozadinskoj niti. Vraca recnik - izuzeci ostaju ovde. Potez i prozor dele isti kesirani sistemski blok."""
        started = time.perf_counter()
        try:
            response = self.client.messages.parse(
                model=self.model,
                max_tokens=max_tokens,
                system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                thinking={"type": "disabled"},
                messages=[{"role": "user", "content": prompt}],
                output_format=output_format,
            )
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError,
                anthropic.NotFoundError, anthropic.BadRequestError) as exc:
            return {"fatal": f"{type(exc).__name__}: {getattr(exc, 'message', exc)}"}
        except anthropic.APIError as exc:  # 429, 5xx, mreza, timeout - probaj kasnije
            return {"retry": f"{type(exc).__name__}: {getattr(exc, 'message', exc)}"}
        except ValidationError as exc:  # odbijen odgovor sa tekstom ili JSON presecen na MAX_TOKENS
            return {"retry": f"nerazumljiv ili odbijen odgovor ({exc.error_count()} greska u formatu)"}
        return {
            "turn": response.parsed_output,
            "stop_reason": response.stop_reason,
            "usage": (response.usage.input_tokens, response.usage.output_tokens,
                      getattr(response.usage, "cache_read_input_tokens", 0) or 0,
                      getattr(response.usage, "cache_creation_input_tokens", 0) or 0),
            "ms": int((time.perf_counter() - started) * 1000),
            "shown": shown,
            "game_time": game_time,
        }

    def log_turn(self, result: dict, kind: str, say: str, did: list[str], note: str | None = None) -> None:
        """Svaki potez u logs/sims-lumi-DATUM.jsonl: zasto je pitana, sta je rekla i sta je zadala."""
        if self.log_dir is None:
            return
        turn = result.get("turn")
        entry = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "model": self.model,
            "game_time": result.get("game_time"),
            "kind": kind,
            "say": say,
            "why": getattr(turn, "why", None) if turn else None,
            "steps": (list(turn.steps) if hasattr(turn, "steps") else [turn.choice]) if turn else None,
            "names": list(getattr(turn, "names", None) or []) if turn else None,
            "look": getattr(turn, "look", None) or None if turn else None,
            "did": did,
            "note": note,
            "tokens": result.get("usage"),
            "ms": result.get("ms"),
            "options": len(result.get("shown") or []),
        }
        try:
            self.log_dir.mkdir(exist_ok=True)
            today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            with open(self.log_dir / f"sims-lumi-{today}.jsonl", "a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError:
            log.exception("Potez nije upisan u log.")
