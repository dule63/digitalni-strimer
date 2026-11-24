"""Kratak opis igre za LUMI-in odgovor chatu (Stage.set_game): da zna sta je sad na ekranu."""

from simsbot.lead import _doing_line

LAST_LINES = 3   # njene poslednje recenice iz igre koje chat odgovor zna


def game_summary(state: dict, history: list[dict]) -> str:
    """'In The Sims 4 you play X. Right now: ... Mood: ... Game time ..., day .... Your last lines in the game: ...'

    Deo za koji stanje nema podatak se izostavlja.
    """
    parts = [f"In The Sims 4 you play {state.get('name') or 'a Sim'}."]
    if "doing" in state:
        parts.append(f"Right now: {_doing_line(state.get('doing'))}.")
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
