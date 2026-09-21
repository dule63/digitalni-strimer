"""Poziv Claude-a: chat kontekst plus persona -> odgovor strimera."""

import logging

import anthropic

import safety
from persona import Persona
from selector import OWN_LABEL

log = logging.getLogger(__name__)

MODEL = "claude-haiku-4-5"
MAX_TOKENS = 150  # namerno malo: odgovori se izgovaraju naglas, kratki su

SPOKEN_FORMAT = "One or two short spoken sentences. No emoji, no asterisks, no markdown."


class Brain:
    def __init__(self, api_key: str, model: str = MODEL) -> None:
        self.client = anthropic.AsyncAnthropic(api_key=api_key)
        self.model = model
        self.persona = Persona()
        self.calls = 0
        self.input_tokens = 0
        self.output_tokens = 0

    @staticmethod
    def _history(context) -> list[str]:
        if not context:
            return ["Chat has been empty so far.", ""]
        lines = [f'Recent chat, oldest first. "{OWN_LABEL}" is what you said out loud:', ""]
        for msg in context:
            lines.append(f"{msg.user}: {msg.text}")
        lines.append("")
        return lines

    def _build_prompt(self, target_user: str, target_text: str, context) -> str:
        lines = self._history(context)
        lines += [
            f'Reply out loud to {target_user}, who said: "{target_text}"',
            "",
            SPOKEN_FORMAT,
        ]
        return "\n".join(lines)

    def _build_idle_prompt(self, move: str, context, quiet_seconds: float) -> str:
        lines = self._history(context)
        lines += [
            f"Nobody has written anything for {int(quiet_seconds)} seconds. "
            "Keep the stream alive and say something on your own.",
            f"This time: {move}",
            "",
            "Don't repeat or rephrase anything you already said above. Don't "
            "mention that chat is quiet unless this time's task is about that. "
            "You can't see how many people are watching, so never say a number.",
            SPOKEN_FORMAT,
        ]
        return "\n".join(lines)

    def _build_event_prompt(self, description: str, context) -> str:
        lines = self._history(context)
        lines += [
            f"Something just happened on stream: {description}",
            "",
            "React out loud right now and say their name. Make it personal and "
            "a little cheeky, not like an alert box reading a notification.",
            SPOKEN_FORMAT,
        ]
        return "\n".join(lines)

    async def respond(self, target_user: str, target_text: str, context) -> str | None:
        """Vraca ocisceni odgovor, ili None ako nista ne treba izgovoriti."""
        return await self._complete(self._build_prompt(target_user, target_text, context))

    async def idle(self, move: str, context, quiet_seconds: float) -> str | None:
        """LUMI sama zapocinje nesto dok chat cuti."""
        return await self._complete(self._build_idle_prompt(move, context, quiet_seconds))

    async def react(self, description: str, context) -> str | None:
        """Reakcija na follow, sub ili raid."""
        return await self._complete(self._build_event_prompt(description, context))

    async def _complete(self, prompt: str) -> str | None:
        try:
            response = await self.client.messages.create(
                model=self.model,
                max_tokens=MAX_TOKENS,
                system=self.persona.text(),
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

        if response.stop_reason == "refusal":
            log.warning("Model je odbio da odgovori na ovu poruku.")
            return None

        text = "".join(b.text for b in response.content if b.type == "text")
        text = safety.clean_for_speech(text)

        allowed, reason = safety.allow_outgoing(text)
        if not allowed:
            log.warning("Odgovor blokiran (%s): %s", reason, text[:80])
            return None

        return text

    def usage_summary(self) -> str:
        """Gruba procena troska po cenovniku Haiku 4.5 ($1 / $5 po M tokena)."""
        cost = self.input_tokens / 1e6 * 1.0 + self.output_tokens / 1e6 * 5.0
        return (
            f"{self.calls} poziva, "
            f"{self.input_tokens} ulaznih + {self.output_tokens} izlaznih tokena, "
            f"~${cost:.4f}"
        )
