"""Faza L: LUMI vodi igru (vidi docs/sims-plan.md).

Pravila ovde nista ne rade sama. Ona samo (a) kazu zasto je LUMI na potezu,
(b) dodaju napomene koje LUMI treba da zna i (c) na ivici opasnosti suze listu
na ono sto resava problem. Bira i komentarise uvek LUMI.
"""

from dataclasses import dataclass, field

from simsbot.rules import (
    PHYSICAL_NEEDS,
    broken_fixture,
    fire_action_kind,
    fire_risk_cooking,
    game_hour,
    is_bills,
    is_cooking,
    is_night,
    is_risky,
    kitchen_blocked,
    options_for_need,
)

# Telesna potreba ispod ovoga dobija napomenu (i LUMI sme da prekine nebitno).
LOW_BELOW = 35
VERY_LOW_BELOW = 20
# Ivica opasnosti: ispod ovoga lista se suzava na ono sto potrebu resava.
# Glad na nuli ubija Sima, WC na nuli je nezgoda, energija na nuli je padanje u nesvest.
EDGE_BELOW = {"hunger": 10, "bladder": 5, "energy": 5}
# Raspored: od kada se skola/posao pominje u napomenama, kada se LUMI pita da
# probudi Sima i od kada je budjenje jedini izbor.
SCHEDULE_NOTE_MINUTES = 180
WAKE_ASK_MINUTES = 90
WAKE_FORCE_MINUTES = 30
WAKE_ID = "cancel:sleep"

FIXTURE_TEXT = {"hygiene": "shower or bath", "bladder": "toilet"}
# Potrebe koje dobijaju napomenu. Druzenje jos ne: do faze S3 (telefon, drugi Simovi)
# LUMI nema cime da ga popravi, pa bi napomena samo smetala.
NOTED_NEEDS = PHYSICAL_NEEDS + ("fun",)


@dataclass
class Guard:
    """Sta LUMI vidi u jednom potezu."""

    shown: list[dict]                               # radnje medju kojima bira
    notes: list[str] = field(default_factory=list)  # sta treba da zna
    forced: str | None = None                       # zasto je izbor suzen, ili None


def minutes_text(minutes: int) -> str:
    hours, rest = divmod(max(0, int(minutes)), 60)
    if hours and rest:
        return f"{hours} h {rest} min"
    return f"{hours} h" if hours else f"{rest} min"


def job_label(job: dict) -> str:
    return "School" if job.get("category") == "School" else job.get("name", "Work")


def schedule_line(state: dict) -> str | None:
    """Jedan red rasporeda za opis stanja, ili None ako mod ne salje raspored."""
    if "jobs" not in state:
        return None
    parts = []
    for job in state.get("jobs") or []:
        label = job_label(job)
        if job.get("at_work"):
            left = f", {minutes_text(job['ends_in'])} left" if job.get("ends_in") is not None else ""
            parts.append(f"{label}: there right now{left}")
        elif job.get("work_time"):
            parts.append(f"{label}: in session right now, and not there")
        elif job.get("next_in") is not None:
            parts.append(f"{label} {job['next_start']}-{job['next_end']}, starts in {minutes_text(job['next_in'])}")
    return "; ".join(parts) or "nothing coming up"


def next_shift(state: dict) -> tuple[dict, int] | None:
    """(posao, minuta do pocetka) za najblizu smenu na koju Sim jos nije otisao."""
    coming = [(job, job["next_in"]) for job in state.get("jobs") or []
              if job.get("next_in") is not None and not job.get("at_work") and not job.get("day_off")]
    return min(coming, key=lambda pair: pair[1]) if coming else None


def _need_notes(needs: dict, hour: int | None = None) -> list[str]:
    notes = []
    for need, value in sorted(needs.items(), key=lambda kv: kv[1]):
        if need in NOTED_NEEDS and value < LOW_BELOW:
            note = f"{need.capitalize()} is {'very low' if value < VERY_LOW_BELOW else 'low'} ({value})."
            if need == "energy" and hour is not None:
                # Kao covek: nocu se spava u krevetu, danju je dremka dovoljna.
                note += (" It is night: that means the bed (Sleep), not a nap." if is_night(hour)
                         else " It is daytime: a nap is fine, a full sleep now would wreck the night.")
            notes.append(note)
    return notes


def _schedule_notes(state: dict) -> list[str]:
    notes = []
    for job in state.get("jobs") or []:
        label = job_label(job)
        if job.get("at_work") or job.get("day_off"):
            continue
        if job.get("work_time"):
            notes.append(f"{label} is in session right now and your Sim is not there.")
        elif job.get("next_in") is not None and job["next_in"] <= SCHEDULE_NOTE_MINUTES:
            notes.append(f"{label} starts in {minutes_text(job['next_in'])} ({job['next_start']}). It is not optional. "
                         "Your Sim leaves on their own when it starts, as long as they are awake - "
                         "use the time before for food and a wash.")
    return notes


def guard(state: dict, options: list[dict]) -> Guard:
    """Lista i napomene za potez: opasno se ne nudi, bitno se napomene, ivica suzi izbor."""
    needs = state.get("needs") or {}
    shown = [o for o in options if not is_risky(o)]
    notes = []

    if kitchen_blocked(options):
        shown = [o for o in shown if not is_cooking(o)]
        notes.append("A dirty pan is still sitting on the stove, so cooking is off the list until it gets cleaned up.")
    else:
        risky = fire_risk_cooking(shown, state.get("skills"))
        if risky:
            shown = [o for o in shown if o not in risky]
            notes.append("Stove recipes above your Sim's cooking skill are not on the list: they would set the kitchen on fire.")
    for need, fixture in FIXTURE_TEXT.items():
        if broken_fixture(options, need) is not None:
            notes.append(f"The {fixture} is broken. 'Repair' fixes it; until then it cannot be used.")
    if any(is_bills(o) for o in shown):
        notes.append("Bills are due at the mailbox. Unpaid bills get the power and the water cut.")
    notes += _need_notes(needs, game_hour(state))
    notes += _schedule_notes(state)

    if state.get("fire"):
        fighting = [o for o in options if fire_action_kind(o)]
        if fighting:
            return Guard(fighting, notes, "FIRE in the house. Nothing else matters: put it out or call the fire department.")
    for need, value in sorted(needs.items(), key=lambda kv: kv[1]):
        if value < EDGE_BELOW.get(need, -1):
            fixes = options_for_need(shown, need)
            if fixes:
                return Guard(fixes, notes, f"{need.capitalize()} is at {value}. This cannot wait - "
                                           "the list only has what fixes it.")
    return Guard(shown, notes)


# ---------------------------------------------------------------- zasto je LUMI na potezu

def why_free(name: str) -> str:
    return f"{name} is free: nothing running, nothing queued. Decide what happens next."


def why_own(name: str, activity: str) -> str:
    return (f'{name} just started "{activity}" on their own. Let them (no steps), '
            "or put them on something else.")


def why_need(name: str, doing: str) -> str:
    return (f"{name} is in the middle of something ({doing}), but a need is getting low - see the notes. "
            "Pull them off it, or let them finish (no steps).")


def why_long(name: str, activity: str) -> str:
    return f'{name} has been on "{activity}" for a long while. Keep going (no steps) or change it up.'


def why_event(what: str) -> str:
    return f"Something just happened: {what} React out loud. Steps are optional."


def wake_options() -> list[dict]:
    """Jedina 'radnja' dok Sim spava: budjenje (mod je izvrsava kao prekid spavanja)."""
    return [{"id": WAKE_ID, "text": "Wake up now"}]


def why_wake(name: str, job: dict, minutes: int) -> tuple[str, bool]:
    """(tekst, da li je budjenje jedini izbor)."""
    label, left = job_label(job), minutes_text(minutes)
    if minutes <= WAKE_FORCE_MINUTES:
        return (f"{name} is asleep and {label.lower()} starts in {left}. Out of time: wake them up now (step 1). "
                "They go tired today."), True
    return (f"{name} is asleep and {label.lower()} starts in {left} ({job.get('next_start', '?')}). "
            "Wake them up now (step 1) so there is time to eat and wash, or give them a little longer (no steps)."), False
