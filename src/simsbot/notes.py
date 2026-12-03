"""Kratak opis igre za LUMI-in odgovor chatu (Stage.set_game): da zna sta je sad na ekranu."""

import re
from collections.abc import Iterable

from simsbot import social
from simsbot.lead import LOW_BELOW, _doing_line, _person_role
from simsbot.rules import is_idle

LAST_LINES = 3   # njene poslednje recenice iz igre koje chat odgovor zna
MAX_AROUND = 4   # najvise ljudi u opisu
LAST_EVENTS = 3  # poslednji dogadjaji iz igre (LumiLead.recent_events)
LAST_MOVES = 3   # poslednje njene radnje iz istorije
EVENT_MAX_GAME_MINUTES = 60   # stariji dogadjaj se ne pominje (gost koji je otisao nije vise "at the door")


def readable_action(raw: str) -> str:
    """'tv WatchKids' -> 'Watch Kids', 'generic Stargaze' -> 'Stargaze': bez predmeta na pocetku, reci razdvojene.

    Proba 27.11: sirova imena ('generic Stargaze') su chat odgovor terala da izmisli (kauc, "gleda TV sa decom").
    """
    parts = raw.split()
    if len(parts) > 1 and parts[0].islower():
        parts = parts[1:]
    return " ".join(re.sub(r"(?<=[a-z])(?=[A-Z])", " ", part) for part in parts)


def game_summary(state: dict, history: list[dict], events: Iterable[str] = ()) -> str:
    """'In The Sims 4 you play X. Right now: ... Low needs: ... In the house: ... Walking past: ... Mood: ...
    Game time ..., day .... Just happened: ... Your last moves: ... Your last lines in the game: ...'

    Proba 2.12.: chat i tisina su izmisljali ko je u kuci i sta se desilo; sada znaju ko je sada tu (gost koji je
    otisao nije), poslednje dogadjaje ("HH:MM tekst", LumiLead.recent_events) i njene poslednje radnje.

    Deo za koji stanje nema podatak se izostavlja.
    """
    parts = [f"In The Sims 4 you play {state.get('name') or 'a Sim'}."]
    away = next((job for job in state.get("jobs") or [] if job.get("at_work")), None)
    if away is not None:
        # Proba 2.12.: dok je bio u skoli, LUMI je pricala "Ervin stoji i razmislja".
        where = "at school" if away.get("category") == "School" else "at work"
        back = f", back at {away['next_end']}" if away.get("next_end") else ""
        parts.append(f"Right now: {where}{back}. Not at home, you cannot see them.")
    elif "doing" in state:
        doing = state.get("doing")
        text = _doing_line(doing) if is_idle(doing) else ", ".join(readable_action(d) for d in doing or [])
        parts.append(f"Right now: {text}.")
    low = sorted(((value, need) for need, value in (state.get("needs") or {}).items() if value < LOW_BELOW))
    if low:
        parts.append("Low needs: " + ", ".join(f"{need} {value:g}" for value, need in low) + ".")
    rows = list(state.get("people") or [])
    inside = [f"{social.first_name(row)} ({_house_role(row)})" for row in rows if _person_role(row) != "passer-by"]
    if inside:
        parts.append("In the house: " + ", ".join(inside[:MAX_AROUND]) + ".")
    past = [social.first_name(row) for row in rows if _person_role(row) == "passer-by"]
    if past:
        parts.append("Walking past: " + ", ".join(past[:MAX_AROUND]) + ".")
    if state.get("mood"):
        mood, intensity = state["mood"]
        parts.append(f"Mood: {mood} ({intensity}/3).")
    if state.get("time"):
        clock, day = state["time"]
        parts.append(f"Game time {clock}, day {day}.")
    events = [event for event in events if _fresh(event, state)][-LAST_EVENTS:]
    if events:
        parts.append("Just happened: " + " / ".join(event.rstrip(".") for event in events) + ".")
    moves = [_move_text(item) for item in history if item.get("did")][-LAST_MOVES:]
    if moves:
        parts.append("Your last moves: " + ", ".join(moves) + ".")
    lines = [item["say"] for item in history if item.get("say")][-LAST_LINES:]
    if lines:
        parts.append("Your last lines in the game: " + " / ".join(f'"{line}"' for line in lines))
    return " ".join(parts)


def _house_role(row: dict) -> str:
    """'guest, at the door' / 'housemate, Sit' / 'guest': uloga, pa gde je ili sta radi (ako nesto radi)."""
    about = [_person_role(row)]
    if row.get("at_door"):
        about.append("at the door")
    elif row.get("doing") and not str(row["doing"]).startswith("sim-stand"):   # sedenje se vidi, stajanje ne
        about.append(readable_action(str(row["doing"])))
    return ", ".join(about)


def _minutes(clock: str) -> int | None:
    match = re.match(r"(\d{1,2}):(\d{2})", clock or "")
    return int(match.group(1)) * 60 + int(match.group(2)) if match else None


def _fresh(event: str, state: dict) -> bool:
    """Dogadjaj ("HH:MM tekst") nije stariji od EVENT_MAX_GAME_MINUTES po satu igre; bez sata ostaje."""
    now = _minutes(str((state.get("time") or [""])[0]))
    then = _minutes(event)
    return now is None or then is None or (now - then) % (24 * 60) <= EVENT_MAX_GAME_MINUTES


def _move_text(item: dict) -> str:
    """'19:02 Invite In (Robin)': radnja iz istorije (lista ili tekst), sa satom igre ako ga ima."""
    did = item["did"]
    text = ", ".join(did) if isinstance(did, (list, tuple)) else str(did)
    return f"{item['time']} {text}" if item.get("time") else text
