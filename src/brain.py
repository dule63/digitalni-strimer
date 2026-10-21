"""Poziv Claude-a: chat kontekst plus persona -> odgovor strimera."""

import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path

import anthropic

import safety
from persona import Persona
from prompts import render
from selector import OWN_LABEL

log = logging.getLogger(__name__)

MODEL = "claude-haiku-5-5"
MAX_TOKENS = 150  # namerno malo: odgovori se izgovaraju naglas, kratki su
# Haiku 5.5, $ po milion tokena (ulaz, izlaz); kes: citanje 0.1, upis 1.25 cene ulaza.
PRICE_PER_MTOK = (0.10, 0.50)
CACHE_READ_FACTOR = 0.1
CACHE_WRITE_FACTOR = 1.25


class Brain:
    def __init__(self, api_key: str, model: str = MODEL, log_dir: Path | None = None) -> None:
        self.client = anthropic.AsyncAnthropic(api_key=api_key)
        self.model = model
        self.log_dir = log_dir
        self.persona = Persona()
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

    def _build_prompt(self, target_user: str, target_text: str, context) -> str:
        return render("chat_reply", history=self._history(context), user=target_user, text=target_text)

    def _build_idle_prompt(self, move: str, context, quiet_seconds: float) -> str:
        return render("chat_idle", history=self._history(context), seconds=int(quiet_seconds), move=move)

    def _build_event_prompt(self, description: str, context) -> str:
        return render("chat_event", history=self._history(context), description=description)

    async def respond(self, target_user: str, target_text: str, context) -> str | None:
        """Vraca ocisceni odgovor, ili None ako nista ne treba izgovoriti."""
        return await self._complete("reply", self._build_prompt(target_user, target_text, context))

    async def idle(self, move: str, context, quiet_seconds: float) -> str | None:
        """LUMI sama zapocinje nesto dok chat cuti."""
        return await self._complete("idle", self._build_idle_prompt(move, context, quiet_seconds))

    async def react(self, description: str, context) -> str | None:
        """Reakcija na follow, sub ili raid."""
        return await self._complete("event", self._build_event_prompt(description, context))

    async def _complete(self, kind: str, prompt: str) -> str | None:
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
        text = safety.clean_for_speech(text)
        self._log_call(kind, response.usage, ms, len(text))

        allowed, reason = safety.allow_outgoing(text)
        if not allowed:
            log.warning("Odgovor blokiran (%s): %s", reason, text[:80])
            return None

        return text

    def _log_call(self, kind: str, usage, ms: int, chars: int) -> None:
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
        try:
            self.log_dir.mkdir(exist_ok=True)
            today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            with open(self.log_dir / f"brain-{today}.jsonl", "a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError:
            log.exception("Poziv nije upisan u log.")

    def usage_summary(self) -> str:
        """Gruba procena troska po cenovniku Haiku 5.5 ($0,10 / $0,50 po M tokena), sa kesom."""
        price_in, price_out = PRICE_PER_MTOK
        cost = (self.input_tokens * price_in + self.output_tokens * price_out
                + self.cache_read_tokens * price_in * CACHE_READ_FACTOR
                + self.cache_write_tokens * price_in * CACHE_WRITE_FACTOR) / 1e6
        return (
            f"{self.calls} poziva, "
            f"{self.input_tokens} ulaznih + {self.output_tokens} izlaznih tokena "
            f"(kes: {self.cache_read_tokens} procitano, {self.cache_write_tokens} upisano), "
            f"~${cost:.4f}"
        )
