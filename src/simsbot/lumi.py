"""M4: u igri odlucuje LUMI - Claude sa njenom licnoscu (persona/sims.md).

Kad je Sim slobodan, LUMI iz liste koju je poslala igra bira sta ce raditi i
daje jednu recenicu za chat (u M5 je izgovara na strimu). Pravila iz M3 ostaju
sigurnosna mreza i biraju odmah, bez cekanja na Claude-a: budjenje, prekid
zabave zbog hitne potrebe, kriticne potrebe (ispod 20%), racuni i pokvaren
vodovod.

Claude se pita u pozadinskoj niti: odgovor serveru igre se vraca odmah, a
LUMI-in izbor ide uz odgovor na neko od sledecih stanja (~5 s kasnije).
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
from pydantic import BaseModel, Field

from config import REPO_ROOT
from persona import Persona
from simsbot.lead import schedule_line
from simsbot.rules import (STOVE_MIN_COOKING, RuleBrain, cooking_level, game_hour, is_idle, is_risky, label,
                           queue_busy)
from simsbot.strings import GameStrings, option_text

log = logging.getLogger(__name__)

MODEL = "claude-haiku-4-5"  # isto kao LUMI-in mozak za chat
MAX_TOKENS = 300
PERSONA_PATH = REPO_ROOT / "persona" / "sims.md"

# Trosak u granicama: najmanji razmak izmedju dva pitanja i najvise po satu.
MIN_SECONDS_BETWEEN_CALLS = 8.0
MAX_CALLS_PER_HOUR = 240
# Odgovor stariji od ovoga se baca - Sim je u medjuvremenu mozda otisao u skolu.
RESULT_MAX_AGE_SECONDS = 20.0
# Posle greske mreze/servera (429, 5xx) pauza pre novog pitanja.
ERROR_BACKOFF_SECONDS = 30.0
HISTORY_SIZE = 6        # LUMI-ine poslednje odluke idu u prompt (bez ponavljanja, sa kontinuitetom)
MAX_OPTIONS_SHOWN = 80  # lista iz igre ima ~50-70 stavki
COST_REPORT_EVERY = 25  # ispis troska na svakih N odluka

# Haiku 4.5, $ po milion tokena (ulaz, izlaz).
PRICE_PER_MTOK = (1.00, 5.00)


class LumiPick(BaseModel):
    choice: int = Field(description="The number of the chosen action from the list.")
    thought: str = Field(description="What LUMI says out loud to chat about this choice. Maximum 12 words.")


def _needs_line(needs: dict) -> str:
    return ", ".join(f"{k} {v}" for k, v in needs.items())


def _doing_line(doing: list[str] | None) -> str:
    if is_idle(doing):
        return "nothing - just standing around"
    return ", ".join(doing or [])


def build_prompt(state: dict, options: list[dict], history: list[dict],
                 strings: GameStrings | None = None) -> str:
    """Stanje Sima, LUMI-ine skorasnje odluke i numerisana lista radnji (prava imena iz igre)."""
    name = state.get("name", "the Sim")
    first_name = name.split()[0] if name else None
    lines = [f"Your Sim: {name}."]
    if state.get("traits"):
        lines.append("Traits: " + ", ".join(state["traits"]) + ".")
    if state.get("mood"):
        mood, intensity = state["mood"]
        lines.append(f"Mood: {mood} ({intensity}/3).")
    if state.get("needs"):
        lines.append(f"Needs (0 = empty, 100 = full): {_needs_line(state['needs'])}.")
    if state.get("time"):
        clock, day = state["time"]
        lines.append(f"Time in game: {clock}, day {day}.")
    if state.get("money") is not None:
        lines.append(f"Money: {state['money']} simoleons.")
    if "skills" in state:
        skills = ", ".join(f"{k} {v}" for k, v in sorted((state.get("skills") or {}).items()))
        lines.append(f"Skills: {skills or 'none yet'}.")
        if cooking_level(state) < STOVE_MIN_COOKING:
            lines.append(f"Cooking is below level {STOVE_MIN_COOKING}, so the stove is off-limits (fire risk) - "
                         "stove recipes are not in the list until the Sim learns to cook.")
    household = [m for m in state.get("household") or [] if m != name]
    lines.append("Lives with: " + (", ".join(household) if household else "nobody, lives alone") + ".")
    lines.append(f"Doing right now: {_doing_line(state.get('doing'))}.")
    lines.append("")

    if history:
        lines.append("Your recent decisions, oldest first:")
        for item in history:
            lines.append(f'- {item["time"]} {item["label"]}: "{item["thought"]}"')
        lines.append("")

    lines.append(f"What {name} can do right now (nearest first):")
    for number, option in enumerate(options, 1):
        text = option_text(option, strings, first_name)  # "Radnja (predmet)"
        if option.get("distance") is not None:
            text = f"{text[:-1]}, {option['distance']} m)"
        lines.append(f"{number}. {text}")
    lines.append("")
    lines.append(f"Pick what {name} does next.")
    return "\n".join(lines)


class LumiTurn(BaseModel):
    """Jedan LUMI-in potez u fazi L: prvo kaze, pa uradi."""

    say: str = Field(description=(
        "What LUMI says out loud right before it happens. One short line, at most 12 words, "
        "about the first step. Empty string when it is not worth a comment."))
    steps: list[int] = Field(description=(
        "Numbers of the actions to do next, in order - like queuing clicks. One to three numbers. "
        "Empty list = leave the Sim doing what they are doing."))


SAY_MAX_WORDS = 15
# Haiku voli da pocne ovako bez obzira na uputstvo; na strimu to zvuci kao postapalica.
_FILLER_OPENERS = ("right", "alright", "all right", "okay", "ok", "so", "well")


def tidy_say(text: str) -> str:
    """LUMI-ina recenica spremna za izgovor: bez postapalice na pocetku i ne duza od SAY_MAX_WORDS.

    Predugacka se skracuje na cele recenice (nikad usred recenice), a ako je i
    prva predugacka, ostaje cela - bolje duza nego odsecena.
    """
    text = " ".join((text or "").split())
    lowered = text.lower()
    for opener in _FILLER_OPENERS:
        for mark in (", ", ". ", "! "):
            if lowered.startswith(opener + mark):
                text = text[len(opener) + len(mark):]
                text = text[:1].upper() + text[1:]
                lowered = text.lower()
    if len(text.split()) <= SAY_MAX_WORDS:
        return text
    kept: list[str] = []
    for sentence in re.findall(r"[^.!?]+[.!?]+|[^.!?]+$", text):
        if kept and len(" ".join(kept + [sentence.strip()]).split()) > SAY_MAX_WORDS:
            break
        kept.append(sentence.strip())
    return " ".join(kept)


def build_turn_prompt(state: dict, shown: list[dict], history: list[dict], strings: GameStrings | None = None,
                      why: str = "", notes: list[str] | tuple = (), happened: list[str] | tuple = ()) -> str:
    """Pitanje za jedan potez: stanje, raspored, sta se desilo, zasto je na potezu, napomene, lista.

    history: [{'time': '14:05', 'say': '...', 'did': 'Read Something (Bookshelf)'}]
    """
    name = state.get("name", "the Sim")
    first_name = name.split()[0] if name else None
    lines = [f"Your Sim: {name}."]
    if state.get("traits"):
        lines.append("Traits: " + ", ".join(state["traits"]) + ".")
    if state.get("time"):
        clock, day = state["time"]
        lines.append(f"Time in game: {clock}, day {day}.")
    if state.get("mood"):
        mood, intensity = state["mood"]
        lines.append(f"Mood: {mood} ({intensity}/3).")
    if state.get("needs"):
        lines.append(f"Needs (0 = empty, 100 = full): {_needs_line(state['needs'])}.")
    if state.get("money") is not None:
        lines.append(f"Money: {state['money']} simoleons.")
    if "skills" in state:
        skills = ", ".join(f"{k} {v}" for k, v in sorted((state.get("skills") or {}).items()))
        lines.append(f"Skills: {skills or 'none yet'}.")
    schedule = schedule_line(state)
    if schedule:
        lines.append(f"Schedule: {schedule}.")
    household = [m for m in state.get("household") or [] if m != name]
    lines.append("Lives with: " + (", ".join(household) if household else "nobody, lives alone") + ".")
    doing = f"Doing right now: {_doing_line(state.get('doing'))}."
    if state.get("auto"):
        doing += f" Started on their own: {', '.join(state['auto'])}."
    lines.append(doing)
    if queue_busy(state.get("queue")):
        lines.append("Still queued: " + ", ".join(state["queue"]) + ".")
    lines.append("")

    if happened:
        lines.append("What just happened:")
        lines += [f"- {item}" for item in happened]
        lines.append("")
    if history:
        lines.append("Your recent turns, oldest first:")
        for item in history:
            said = f'"{item["say"]}"' if item.get("say") else "(said nothing)"
            lines.append(f"- {item['time']} {said} -> {item.get('did') or 'left them to it'}")
        lines.append("")

    lines.append(f"Why you are up: {why}")
    if notes:
        lines.append("Keep in mind:")
        lines += [f"- {note}" for note in notes]
    lines.append("")

    if shown:
        lines.append(f"What {first_name or name} can do right now (nearest first):")
        for number, option in enumerate(shown, 1):
            text = option.get("text") or option_text(option, strings, first_name)  # "Radnja (predmet)"
            if option.get("distance") is not None:
                text = f"{text[:-1]}, {option['distance']} m)"
            lines.append(f"{number}. {text}")
    else:
        lines.append("There is no list this time: you can only react (no steps).")
    lines.append("")
    lines.append("Say your line, then give the steps.")
    return "\n".join(lines)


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
        self.history: deque[dict] = deque(maxlen=HISTORY_SIZE)
        self.calls = 0
        self.input_tokens = 0
        self.output_tokens = 0
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="lumi")
        self._future: Future | None = None
        self._asked_at = float("-inf")
        self._not_before = float("-inf")
        self._recent_calls: deque[float] = deque()

    @property
    def available(self) -> bool:
        return self.disabled_reason is None

    def cost(self) -> float:
        price_in, price_out = PRICE_PER_MTOK
        return (self.input_tokens * price_in + self.output_tokens * price_out) / 1_000_000

    # ------------------------------------------------------------ odluka

    def pick(self, state: dict, options: list[dict], now: float, fresh: list[dict],
             messages: list[str]) -> tuple[dict | None, str]:
        """(radnja, razlog) kad je LUMI-in izbor spreman, inace (None, "") - i po potrebi pita."""
        if self._future is not None:
            if not self._future.done():
                return None, ""
            future, self._future = self._future, None
            picked = self._collect(future, state, now, options, messages)
            if picked is not None:
                return picked
        if options and self._can_ask(now):
            # fresh = bez skoro izabranih; opasno (popravka elektronike, pokvarena hrana) LUMI ni ne vidi.
            shown = [o for o in fresh if not is_risky(o)][:MAX_OPTIONS_SHOWN]
            if shown:
                self._ask(state, shown, now)
        return None, ""

    def _can_ask(self, now: float) -> bool:
        if not self.available or now < self._not_before:
            return False
        if now - self._asked_at < MIN_SECONDS_BETWEEN_CALLS:
            return False
        while self._recent_calls and now - self._recent_calls[0] > 3600:
            self._recent_calls.popleft()
        return len(self._recent_calls) < MAX_CALLS_PER_HOUR

    def _ask(self, state: dict, shown: list[dict], now: float) -> None:
        prompt = build_prompt(state, shown, list(self.history), self.strings)
        system = self.persona.text()
        self._asked_at = now
        self._recent_calls.append(now)
        self._future = self._executor.submit(self._call, system, prompt, shown, state.get("time"))

    def _call(self, system: str, prompt: str, shown: list[dict], game_time, output_format=None) -> dict:
        """U pozadinskoj niti. Vraca recnik - izuzeci ostaju ovde."""
        started = time.perf_counter()
        try:
            response = self.client.messages.parse(
                model=self.model,
                max_tokens=MAX_TOKENS,
                system=system,
                messages=[{"role": "user", "content": prompt}],
                output_format=output_format or LumiPick,
            )
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError,
                anthropic.NotFoundError, anthropic.BadRequestError) as exc:
            return {"fatal": f"{type(exc).__name__}: {getattr(exc, 'message', exc)}"}
        except anthropic.APIError as exc:  # 429, 5xx, mreza, timeout - probaj kasnije
            return {"retry": f"{type(exc).__name__}: {getattr(exc, 'message', exc)}"}
        return {
            "pick": response.parsed_output,
            "stop_reason": response.stop_reason,
            "usage": (response.usage.input_tokens, response.usage.output_tokens),
            "ms": int((time.perf_counter() - started) * 1000),
            "shown": shown,
            "game_time": game_time,
            "prompt": prompt,
        }

    def _collect(self, future: Future, state: dict, now: float, options: list[dict],
                 messages: list[str]) -> tuple[dict, str] | None:
        result = future.result()
        if "fatal" in result:
            self.disabled_reason = result["fatal"]
            messages.append(f"LUMI iskljucena ({self.disabled_reason}) - dalje biraju pravila.")
            return None
        if "retry" in result:
            self._not_before = now + ERROR_BACKOFF_SECONDS
            messages.append(f"LUMI nije odgovorila ({result['retry']}) - nova proba za {ERROR_BACKOFF_SECONDS:.0f} s.")
            return None

        self.calls += 1
        self.input_tokens += result["usage"][0]
        self.output_tokens += result["usage"][1]
        if self.calls % COST_REPORT_EVERY == 0:
            messages.append(f"LUMI trosak: {self.calls} odluka, {self.input_tokens} + {self.output_tokens} "
                            f"tokena, ~${self.cost():.2f}")

        pick: LumiPick | None = result["pick"]
        shown = result["shown"]
        if pick is None or not 1 <= pick.choice <= len(shown):
            messages.append(f"LUMI je izabrala nepostojeci broj ({pick.choice if pick else '?'}, "
                            f"stop: {result['stop_reason']}) - preskacem.")
            self._log(result, None, "nepostojeci broj")
            return None
        if now - self._asked_at > RESULT_MAX_AGE_SECONDS:
            self._log(result, shown[pick.choice - 1], "zakasnilo")
            return None

        option = self._current(shown[pick.choice - 1], options)
        thought = " ".join(pick.thought.split())
        self.history.append({"time": (state.get("time") or ["?"])[0],
                             "label": option_text(option, self.strings), "thought": thought})
        self._log(result, option, None)
        return option, f"LUMI: {thought}"

    @staticmethod
    def _current(option: dict, options: list[dict]) -> dict:
        """Ista radnja iz najnovije liste (id moze da se promeni), ako je tu."""
        if any(o["id"] == option["id"] for o in options):
            return option
        for other in options:
            if other["action"] == option["action"] and other["object"] == option["object"]:
                return other
        return option  # mod ce je odbiti ako vise nije ponudjena

    def _log(self, result: dict, option: dict | None, skipped: str | None) -> None:
        if self.log_dir is None:
            return
        pick = result.get("pick")
        entry = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "model": self.model,
            "game_time": result.get("game_time"),
            "choice": pick.choice if pick else None,
            "action": label(option) if option else None,
            "text": option_text(option, self.strings) if option else None,
            "id": option["id"] if option else None,
            "thought": pick.thought if pick else None,
            "skipped": skipped,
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
            log.exception("Odluka nije upisana u log.")


class LumiBrain(RuleBrain):
    """Pravila (M3) + LUMI: pravila za hitno, LUMI za sve ostalo."""

    def __init__(self, player: LumiPlayer) -> None:
        super().__init__()
        self.player = player
        self.describe = lambda option: option_text(option, player.strings)

    def _pick(self, state: dict, needs: dict, options: list[dict], now: float, idle: bool,
              messages: list[str]) -> tuple[dict | None, str]:
        if not idle or not self.player.available:
            # Prekid zabave zbog hitne potrebe, ili nema Claude-a - pravila.
            return super()._pick(state, needs, options, now, idle, messages)
        choice, reason = self._must_do(needs, options, now, game_hour(state))
        if choice is not None:
            return choice, reason  # kriticno, racuni, vodovod - odmah
        return self.player.pick(state, options, now, self._fresh(options, now), messages)
