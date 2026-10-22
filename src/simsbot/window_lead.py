"""Prozori igre: sta LUMI vidi u prozoru i sta ruke i mod rade sa njenim izborom.

Ovde su (zasad) samo cista pravila bez niti: iz opisa prozora koji salje mod
(`offer`) nastaju stavke koje LUMI vidi, njena odluka kad nije stigla na vreme
(`fallback`), ocisceni tekst za polje i pitanje za nju (`build_window_prompt`).
"""

import re
from dataclasses import dataclass

from prompts import render
from simsbot.hands.windows import Target
from simsbot.strings import GameStrings, loc_text

MAX_WINDOW_OPTIONS = 80   # kao spisak radnji u potezu
TEXT_MAX_CHARS = 24       # tekst za polje: kratko ime
BODY_MAX_CHARS = 300      # tekst prozora u pitanju
_TEXT_FORBIDDEN = re.compile(r"[^A-Za-z0-9 '-]")


@dataclass
class Choice:
    """Jedna stavka koju LUMI vidi, sa onim sto ruke kliknu i sto mod predaje."""

    number: int                 # redni broj u pitanju (od 1)
    label: str                  # kratak natpis, za ispis u konzoli
    clicks: list[Target]        # sta ruke klikcu, redom
    response: str | int         # odgovor modu: 'ok' ili id dugmeta
    picks: list[int] | None     # izabrani redovi (picker), inace None
    prompt_text: str            # kako stavka izgleda u pitanju


def _row_name(row: dict, strings: GameStrings | None) -> str | None:
    """Ime reda kako ga igra pise: tekst, ime Sima ili ime predmeta (kao hands_probe)."""
    return loc_text(row.get("name"), strings) or row.get("sim") or loc_text({"key": row.get("def")}, strings)


def _price_text(row: dict) -> str:
    price = row.get("price")
    if not isinstance(price, (int, float)) or not price:
        return ""
    return ", %g simoleon%s" % (price, "" if price == 1 else "s")


def offer(window: dict, strings: GameStrings | None) -> list[Choice]:
    """Stavke koje LUMI moze da izabere u prozoru; prazna lista = nista da se bira (mod predaje cancel)."""
    kind = window.get("type")
    choices: list[Choice] = []
    if kind == "picker":
        if (window.get("min_selectable") or 1) > 1:
            return []  # odluka planera: visestruki izbor jos ne
        for row in window.get("rows") or []:
            name = _row_name(row, strings)
            if not row.get("enabled") or not name:
                continue
            serving = loc_text(row.get("serving"), strings)
            if serving:
                clicks = [Target(name), Target(serving, below=name)]
                label = "%s - %s" % (name, serving)
            else:
                clicks, label = [Target(name)], name
            choices.append(Choice(len(choices) + 1, label, clicks, "ok", [row["id"]], label + _price_text(row)))
            if len(choices) >= MAX_WINDOW_OPTIONS:
                break
        return choices
    for button in window.get("choices") or []:
        label = loc_text(button.get("label"), strings)
        if label:
            choices.append(Choice(len(choices) + 1, label, [Target(label, button=True)], button["id"], None, label))
    return choices


def rows_for_hands(window: dict, strings: GameStrings | None) -> list[str]:
    """Natpisi redova spiska bez ponavljanja, redom kako ih igra prikazuje."""
    names: list[str] = []
    for row in window.get("rows") or []:
        name = _row_name(row, strings)
        if name and name not in names:
            names.append(name)
    return names


def fallback(window: dict, choices: list[Choice]) -> Choice | None:
    """Sta bira pravilo kad LUMI ne odgovori: prvi red; za dugmice Cancel ako ga ima, inace prvo. None = ni jedne stavke."""
    if not choices:
        return None
    if window.get("type") != "picker":
        cancel = window.get("cancel_id")
        return next((c for c in choices if cancel is not None and c.response == cancel), choices[0])
    return choices[0]


def clean_text(text: str) -> str:
    """Tekst za polje: samo slova, brojevi, razmak, apostrof i crtica; najvise TEXT_MAX_CHARS; prazno -> 'LUMI'."""
    cleaned = _TEXT_FORBIDDEN.sub("", text or "").strip()[:TEXT_MAX_CHARS].rstrip()
    return cleaned or "LUMI"


def _sim_text(state: dict) -> str:
    parts = ["Your Sim: %s." % state.get("name", "the Sim")]
    if state.get("time"):
        clock, day = state["time"]
        parts.append("Time in game: %s, day %s." % (clock, day))
    if state.get("needs"):
        parts.append("Needs: %s." % ", ".join("%s %s" % item for item in state["needs"].items()))
    return " ".join(parts)


def _window_text(window: dict, strings: GameStrings | None) -> str:
    title = loc_text(window.get("title_text"), strings)
    text = 'A window popped up in the game: "%s".' % title if title else "A window popped up in the game."
    body = loc_text(window.get("body_text"), strings)
    if body:
        if len(body) > BODY_MAX_CHARS:
            body = body[:BODY_MAX_CHARS - 3].rstrip() + "..."
        if body[-1] not in ".!?":
            body += "."
        text += ' It says: "%s"' % body
    if window.get("type") == "text":
        text += " It has a text field."
    return text


def build_window_prompt(state: dict, window: dict, choices: list[Choice], strings: GameStrings | None) -> str:
    """Pitanje za LUMI o jednom prozoru (sablon sims_window)."""
    kind = window.get("type")
    options = ["What it offers:" if kind == "picker" else "The buttons:"]
    options += ["%d. %s" % (c.number, c.prompt_text) for c in choices]
    if kind == "picker":
        ask = "Pick one number from the list."
    elif kind == "text":
        ask = "Pick a button, and write what to type in the field: a short name, at most 3 words."
    else:
        ask = "Pick one button by its number."
    return render("sims_window", sim=_sim_text(state), window=_window_text(window, strings),
                  options="\n".join(options), ask=ask)
