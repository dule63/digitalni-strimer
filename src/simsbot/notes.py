"""Kratak opis igre za LUMI-in odgovor chatu (Stage.set_game): da zna sta je sad na ekranu."""

import re

from simsbot import social
from simsbot.lead import LOW_BELOW, _doing_line, _person_role
from simsbot.rules import is_idle

LAST_LINES = 3   # njene poslednje recenice iz igre koje chat odgovor zna
MAX_AROUND = 4   # najvise ljudi u opisu


def readable_action(raw: str) -> str:
    """'tv WatchKids' -> 'Watch Kids', 'generic Stargaze' -> 'Stargaze': bez predmeta na pocetku, reci razdvojene.

    Proba 27.11: sirova imena ('generic Stargaze') su chat odgovor terala da izmisli (kauc, "gleda TV sa decom").
    """
    parts = raw.split()
    if len(parts) > 1 and parts[0].islower():
        parts = parts[1:]
    return " ".join(re.sub(r"(?<=[a-z])(?=[A-Z])", " ", part) for part in parts)


def game_summary(state: dict, history: list[dict]) -> str:
    """'In The Sims 4 you play X. Right now: ... Low needs: ... Around: ... Mood: ... Game time ..., day ....
    Your last lines in the game: ...'

    Deo za koji stanje nema podatak se izostavlja.
    """
    parts = [f"In The Sims 4 you play {state.get('name') or 'a Sim'}."]
    if "doing" in state:
        doing = state.get("doing")
        text = _doing_line(doing) if is_idle(doing) else ", ".join(readable_action(d) for d in doing or [])
        parts.append(f"Right now: {text}.")
    low = sorted(((value, need) for need, value in (state.get("needs") or {}).items() if value < LOW_BELOW))
    if low:
        parts.append("Low needs: " + ", ".join(f"{need} {value:g}" for value, need in low) + ".")
    around = [f"{social.first_name(row)} ({_person_role(row)})" for row in (state.get("people") or [])[:MAX_AROUND]]
    if around:
        parts.append("Around: " + ", ".join(around) + ".")
    if state.get("mood"):
        mood, intensity = state["mood"]
        parts.append(f"Mood: {mood} ({intensity}/3).")
    if state.get("time"):
        clock, day = state["time"]
        parts.append(f"Game time {clock}, day {day}.")
    lines = [item["say"] for item in history if item.get("say")][-LAST_LINES:]
    if lines:
        parts.append("Your last lines in the game: " + " / ".join(f'"{line}"' for line in lines))
    return " ".join(parts)
