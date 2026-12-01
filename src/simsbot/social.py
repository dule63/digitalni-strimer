"""Ljudi i drustvene radnje (korak C): ko je gost, ko je na vratima, vrsta miksera, suzavanje spiska po osobi
i pravila za zivot sa ukucaninom. Ciste funkcije nad stanjem iz moda (state['people'], state['categories']).

Specifikacija: docs/superpowers/specs/2026-11-23-probni-strim-design.md (C, Kucni red, Zivot sa ukucaninom).
"""

from simsbot.rules import is_tv, words
from simsbot.situations import _thing_name
from simsbot.strings import loc_text

SOCIAL_PER_PERSON = 8
SOCIAL_SHARE = {"friendly": 3, "funny": 2, "romance": 1, "mean": 1, "mischief": 1}
MEAN_KINDS = frozenset({"mean", "mischief"})
# Zle i nestasne radnje prema ukucaninu: samo u svakom trecem slobodnom potezu (odluka 3, korisnik 26.11.).
MEAN_HOUSEMATE_EVERY = 3
LOUD_WORDS = frozenset({"tv", "television", "stereo", "radio", "guitar", "piano", "violin", "instrument", "dance",
                        "videogame", "console"})
QUIET_FROM_HOUR = 22
QUIET_TO_HOUR = 7
YOUNG_AGES = frozenset({"TEEN", "CHILD", "TODDLER", "INFANT", "BABY"})
GROWN_AGES = frozenset({"YOUNGADULT", "ADULT", "ELDER"})
# Rec u imenu radnje -> vrsta (bez tekstova igre).
KIND_WORDS = {"friendly": "friendly", "funny": "funny", "romance": "romance", "romantic": "romance",
              "flirty": "romance", "mean": "mean", "mischief": "mischief", "mischievous": "mischief"}


# ---------------------------------------------------------------- ko je ko

def people(state: dict) -> list[dict]:
    return list(state.get("people") or [])


def person(state: dict, pid: str | None) -> dict | None:
    return next((p for p in people(state) if p.get("id") == str(pid)), None)


def first_name(row: dict | None) -> str:
    return ((row or {}).get("name") or "someone").split()[0]


def guests(state: dict) -> list[dict]:
    """Gosti: nisu iz domacinstva ni sluzba, a na placu su (u kuci ili u dvoristu)."""
    return [p for p in people(state) if not p.get("household") and not p.get("service")
            and p.get("here") in ("house", "lot")]


def at_door(state: dict) -> list[dict]:
    return [p for p in people(state) if p.get("at_door") and not p.get("household")]


def passersby(state: dict) -> list[dict]:
    return [p for p in people(state) if p.get("here") == "street" and not p.get("household") and not p.get("service")]


def housemates(state: dict) -> list[dict]:
    return [p for p in people(state) if p.get("household")]


# ---------------------------------------------------------------- vrsta miksera

def _root_name(category: str, state: dict, strings) -> str | None:
    table = state.get("categories") or {}
    current, seen = str(category), set()
    while current in table and current not in seen:
        seen.add(current)
        parent = table[current].get("parent")
        if not parent or str(parent) not in table:
            return loc_text(table[current].get("name"), strings)
        current = str(parent)
    return None


def kind_of(option: dict, state: dict, strings) -> str | None:
    """Vrsta miksera po korenu kategorije menija ('friendly', 'funny', 'romance', 'mean', 'mischief'...).

    None kad radnja nije mikser. Bez tekstova igre vrsta se cita iz imena radnje.
    """
    if not option.get("category"):
        return None
    name = _root_name(option["category"], state, strings)
    if name:
        low = name.strip().lower()
        return KIND_WORDS.get(low, low)
    found = words(option.get("action", ""))
    return next((kind for word, kind in KIND_WORDS.items() if word in found), "other")


# ---------------------------------------------------------------- suzavanje

def _rotated(items: list, turn: int, take: int) -> list:
    if not items:
        return []
    start = (turn * max(take, 1)) % len(items)
    return (items[start:] + items[:start])[:take]


def tidy_social(options: list[dict], state: dict, strings, per_person: int = SOCIAL_PER_PERSON,
                turn: int = 0) -> list[dict]:
    """Najvise `per_person` miksera po osobi, po SOCIAL_SHARE, okrenuto po potezu. Sve ostale radnje ostaju."""
    by_person: dict[str, list[dict]] = {}
    for option in options:
        if option.get("category") and option.get("person"):
            by_person.setdefault(option["person"], []).append(option)
    keep: set[str] = set()
    for mixers in by_person.values():
        if len(mixers) <= per_person:
            keep |= {o["id"] for o in mixers}
            continue
        groups: dict[str, list[dict]] = {}
        for option in mixers:
            groups.setdefault(kind_of(option, state, strings) or "other", []).append(option)
        chosen: list[dict] = []
        for kind, share in SOCIAL_SHARE.items():
            chosen += _rotated(groups.get(kind, []), turn, share)
        rest = [o for kind in groups for o in _rotated(groups[kind], turn, len(groups[kind])) if o not in chosen]
        chosen += rest[:max(0, per_person - len(chosen))]
        keep |= {o["id"] for o in chosen[:per_person]}
    return [o for o in options if not (o.get("category") and o.get("person")) or o["id"] in keep]


# ---------------------------------------------------------------- zivot sa ukucaninom

def _hour(state: dict) -> int | None:
    try:
        return int(str((state.get("time") or ["?"])[0]).split(":")[0])
    except ValueError:
        return None


def is_quiet_time(state: dict) -> bool:
    hour = _hour(state)
    return hour is not None and (hour >= QUIET_FROM_HOUR or hour < QUIET_TO_HOUR)


def is_loud(option: dict) -> bool:
    return is_tv(option) or bool(words(option.get("action", "") + " " + option.get("object", "")) & LOUD_WORDS)


def _romance_not_allowed(our_age: str | None, other_age: str | None) -> bool:
    ages = {str(our_age or "").upper(), str(other_age or "").upper()}
    return bool(ages & YOUNG_AGES) and bool(ages & GROWN_AGES)


def housemate_filter(options: list[dict], state: dict, strings, free_turn: int) -> tuple[list[dict], list[str]]:
    """(spisak, napomene) bez zauzetih predmeta, tudjih kreveta, buke dok ukucanin spava, nedozvoljene romanse
    i zlih radnji tamo gde ne idu. Ukucaninom se ne upravlja: samo se suzava spisak naseg Sima."""
    sleepers = {p.get("room") for p in housemates(state) if p.get("asleep") and p.get("room")} \
        if is_quiet_time(state) else set()
    kept: list[dict] = []
    notes: list[str] = []

    def note(text: str) -> None:
        if text not in notes:
            notes.append(text)

    for option in options:
        users = [u for u in option.get("used_by") or []]
        if users:
            note(f"The {_thing_name(option.get('object'))} is in use by {first_name(person(state, users[0]))}; "
                 "do something else and come back.")
            continue
        owner = option.get("bed_owner")
        if owner and owner != "self":
            whose = f"{first_name(person(state, owner))}'s" if person(state, owner) else "someone else's"
            note(f"That bed is {whose}; sleep in your own bed.")
            continue
        if sleepers and option.get("room") in sleepers and is_loud(option):
            sleeper = next(p for p in housemates(state) if p.get("room") == option.get("room") and p.get("asleep"))
            note(f"{first_name(sleeper)} is asleep in that room: nothing loud there right now.")
            continue
        kind = kind_of(option, state, strings)
        target = person(state, option.get("person")) if option.get("person") else None
        if kind == "romance" and target is not None and _romance_not_allowed(state.get("age"), target.get("age")):
            continue
        if kind in MEAN_KINDS and target is not None:
            if float(target.get("friendship") or 0.0) < 0:
                continue
            if target.get("household") and free_turn % MEAN_HOUSEMATE_EVERY != 0:
                continue
        kept.append(option)
    return kept, notes
