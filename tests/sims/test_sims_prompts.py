"""Zlatni testovi: tacan tekst promptova koji kod pravi (bez igre, bez mreze i bez API-ja).

    .venv\\Scripts\\python.exe tests\\sims\\test_sims_prompts.py            # samo poredi
    .venv\\Scripts\\python.exe tests\\sims\\test_sims_prompts.py --update   # ponovo pise zlatne fajlove

--update samo kad se tekst menja namerno: zlatni fajlovi su dokaz da se prompt nije promenio.
"""

import json
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from brain import Brain  # noqa: E402
from prompts import PromptError, PromptLibrary, render  # noqa: E402
from selector import OWN_LABEL  # noqa: E402
from simsbot.hands.windows import Target  # noqa: E402
from simsbot.lead import build_turn_prompt  # noqa: E402
from simsbot.window_lead import (  # noqa: E402
    build_window_prompt, clean_text, fallback, offer, rows_for_hands)

GOLDEN = Path(__file__).resolve().parent / "golden"
UPDATE = "--update" in sys.argv[1:]
ok = True


def check(label, got, want):
    global ok
    passed = got == want
    ok = ok and passed
    print("  %s %s%s" % ("OK  " if passed else "FAIL", label, "" if passed else ": %r (ocekivano %r)" % (got, want)))


def golden(name: str, text: str) -> None:
    """Poredi tekst sa fajlom bajt po bajt; sa --update fajl prvo ponovo napise."""
    path = GOLDEN / name
    got = text.encode("utf-8")
    if UPDATE:
        GOLDEN.mkdir(exist_ok=True)
        path.write_bytes(got)
    check(name, got, path.read_bytes() if path.exists() else None)


CONTEXT = [
    SimpleNamespace(user="kuma", text="ko je ovo nacrtao"),
    SimpleNamespace(user=OWN_LABEL, text="Ja, naravno, ko bi drugi."),
    SimpleNamespace(user="mile", text="lumi jel ti se svidja igra?"),
]

brain = Brain(api_key="test")  # klijent se ne koristi: zovu se samo funkcije koje prave tekst

golden("chat_reply.txt", brain._build_prompt("mile", "lumi jel ti se svidja igra?", CONTEXT))
golden("chat_reply_empty.txt", brain._build_prompt("mile", "lumi jel ti se svidja igra?", []))
golden("chat_reply_game.txt", brain._build_prompt("mile", "sta kuvas?", CONTEXT,
       game="In The Sims 4 you play Andrew Ivanov. Right now: Cook Mac and Cheese. Mood: Happy (1/3)."))
golden("chat_idle.txt", brain._build_idle_prompt("ask chat a question", CONTEXT, 95.4))
golden("chat_event.txt", brain._build_event_prompt("new follower: kuma", CONTEXT))

FULL_STATE = {
    "name": "Andrew Lewandowski",
    "traits": ["Lazy", "Foodie"],
    "time": ["14:05", 2],
    "mood": ["Sad", 1],
    "needs": {"hunger": 60, "energy": 70, "fun": 50, "social": 0, "hygiene": 80, "bladder": 90},
    "money": 6500,
    "skills": {"Cooking": 2, "Logic": 1},
    "jobs": [{"name": "Teen HighSchool", "category": "School", "at_work": False, "work_time": False,
              "day_off": False, "next_in": 95, "next_start": "16:00", "next_end": "21:00"}],
    "household": ["Andrew Lewandowski", "Mila Lewandowski"],
    "doing": ["tv WatchComedy"],
    "auto": ["tv WatchComedy"],
    "queue": ["tv WatchComedy", "bookshelf ReadSomething"],
}
FULL_OPTIONS = [
    {"id": "1:10", "text": "Watch Comedy (TV)", "distance": 1.8},
    {"id": "2:20", "text": "Grab a snack (Fridge)", "distance": 4.8},
    {"id": "3:30", "text": "Take a shower (Shower)"},
]
FULL_HISTORY = [
    {"time": "13:40", "say": "Ajde da vidimo sta ima u frizideru.", "did": "Grab a snack (Fridge)"},
    {"time": "13:55"},
]
golden("sims_turn_full.txt", build_turn_prompt(
    FULL_STATE, FULL_OPTIONS, FULL_HISTORY, strings=None,
    why="Andrew is free: nothing running, nothing queued. Decide what happens next.",
    notes=["Social is empty.", "School starts in 1 h 35 min (16:00)."],
    happened=["Mila came home.", "The phone rang."]))
golden("sims_turn_chat.txt", build_turn_prompt(
    FULL_STATE, FULL_OPTIONS, FULL_HISTORY, strings=None, chat=["mile: cook something!", "ana: lumi hi"]))
check("bez chata pise da je tih", "Chat is quiet right now." in build_turn_prompt(FULL_STATE, FULL_OPTIONS, FULL_HISTORY), True)
golden("sims_turn_minimal.txt", build_turn_prompt({"name": "Andrew Lewandowski"}, [], [], strings=None))

# ---------------------------------------------------------------- prozori igre

TEXTS = SimpleNamespace(strings={
    0x847A4379: "Cook...", 0xD0BACDFF: "Garden Salad", 0x53368121: "Mac and Cheese",
    0x1111: "Single Serving", 0x2222: "Family Size (4)",
    0x3001: "Teen HighSchool Event", 0x3002: "Your teacher asks if you want to join the school play.",
    0x3003: "Join the play", 0x3004: "Not this time",
    0x4001: "Name the book", 0x4002: "Type a name for the book.", 0x4003: "OK", 0x4004: "Cancel"})


def loc(key):
    return {"key": "0x%08X" % key}


RECIPE_WINDOW = {
    "id": 31, "type": "picker", "kind": "UiRecipePicker", "title_text": loc(0x847A4379), "cancel_id": 2, "choices": [],
    "rows": [{"id": 0, "enabled": True, "name": loc(0xD0BACDFF), "serving": loc(0x1111), "price": 3},
             {"id": 1, "enabled": True, "name": loc(0xD0BACDFF), "serving": loc(0x2222), "price": 9},
             {"id": 2, "enabled": False, "name": loc(0x53368121), "serving": loc(0x1111), "price": 3},
             {"id": 3, "enabled": True, "name": loc(0x53368121), "serving": loc(0x1111), "price": 3},
             {"id": 4, "enabled": True, "name": loc(0x53368121), "serving": loc(0x2222), "price": 9}]}
BUTTON_WINDOW = {
    "id": 32, "type": "choice", "kind": "UiDialogOkCancel", "cancel_id": 2,
    "title_text": loc(0x3001), "body_text": loc(0x3002),
    "choices": [{"id": 1, "label": loc(0x3003)}, {"id": 2, "label": loc(0x3004)}]}
TEXT_WINDOW = {
    "id": 33, "type": "text", "kind": "LumiTextWindow", "cancel_id": 2,
    "title_text": loc(0x4001), "body_text": loc(0x4002), "inputs": [{"name": "book"}],
    "choices": [{"id": 1, "label": loc(0x4003)}, {"id": 2, "label": loc(0x4004)}]}

recipes = offer(RECIPE_WINDOW, TEXTS)
buttons = offer(BUTTON_WINDOW, TEXTS)
texts = offer(TEXT_WINDOW, TEXTS)
golden("sims_window_recipes.txt", build_window_prompt(FULL_STATE, RECIPE_WINDOW, recipes, TEXTS))
golden("sims_window_buttons.txt", build_window_prompt(FULL_STATE, BUTTON_WINDOW, buttons, TEXTS))
golden("sims_window_text.txt", build_window_prompt(FULL_STATE, TEXT_WINDOW, texts, TEXTS))

print("prozori:")
check("recepti: zabranjen red se ne nudi", [c.prompt_text for c in recipes], [
    "Garden Salad - Single Serving, 3 simoleons", "Garden Salad - Family Size (4), 9 simoleons",
    "Mac and Cheese - Single Serving, 3 simoleons", "Mac and Cheese - Family Size (4), 9 simoleons"])
check("recept: klik na recept pa na porciju ispod njega, izbor je red igre",
      (recipes[1].clicks, recipes[1].response, recipes[1].picks, recipes[1].number),
      ([Target("Garden Salad"), Target("Family Size (4)", below="Garden Salad")], "ok", [1], 2))
check("recepti za ruke: imena bez ponavljanja", rows_for_hands(RECIPE_WINDOW, TEXTS), ["Garden Salad", "Mac and Cheese"])
check("dugmici: klik na dugme, odgovor je id", [(c.clicks, c.response, c.picks) for c in buttons],
      [([Target("Join the play", button=True)], 1, None), ([Target("Not this time", button=True)], 2, None)])
check("tekst prozor nudi dugmice", [c.label for c in texts], ["OK", "Cancel"])
check("picker: pravilo uzima prvu stavku", fallback(RECIPE_WINDOW, recipes).number, 1)
check("dugmici: pravilo uzima Cancel", fallback(BUTTON_WINDOW, buttons).label, "Not this time")
check("dugmici bez Cancel-a: prvo dugme", fallback(dict(BUTTON_WINDOW, cancel_id=9), buttons).label, "Join the play")
check("bez stavki nema pravila", fallback(BUTTON_WINDOW, []), None)
check("visestruki izbor: LUMI ne bira", offer(dict(RECIPE_WINDOW, min_selectable=2), TEXTS), [])
check("ime Sima i predmeta u spisku", [c.label for c in offer(
    {"type": "picker", "rows": [{"id": 5, "enabled": True, "sim": "Mila Lewandowski"},
                                {"id": 6, "enabled": True, "def": "0x847A4379"},
                                {"id": 7, "enabled": True}]}, TEXTS)], ["Mila Lewandowski", "Cook..."])
check("najvise 80 stavki", len(offer({"type": "picker", "rows": [
    {"id": i, "enabled": True, "sim": "Sim %d" % i} for i in range(120)]}, TEXTS)), 80)
check("tekst: samo dozvoljeni znakovi", clean_text("  Book *of* Mila's <b>life</b>!! "), "Book of Mila's blifeb")
check("tekst: najvise 24 znaka", clean_text("The Very Long Adventures Of Lumi The Streamer"), "The Very Long Adventures")
check("tekst: prazno je LUMI", (clean_text(""), clean_text("***")), ("LUMI", "LUMI"))

# ---------------------------------------------------------------- biblioteka sablona

def touch(path: Path, seconds: int) -> None:
    """Pomera vreme izmene fajla (dva upisa u istoj sekundi inace ne menjaju mtime pouzdano)."""
    stamp = path.stat().st_mtime_ns + seconds * 1_000_000_000
    os.utime(path, ns=(stamp, stamp))


def raises(call) -> str | None:
    try:
        call()
    except PromptError as exc:
        return str(exc)
    return None


print("sabloni:")
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    (root / "registry.json").write_text('{"hello": "hello.v1.md"}', encoding="utf-8")
    (root / "hello.v1.md").write_text("# opis\n\n---\nHello $name, $greeting!\n", encoding="utf-8")
    (root / "hello.v2.md").write_text("# opis\n\n---\nHi $name!\n", encoding="utf-8")
    library = PromptLibrary(root)

    check("render popunjava polja", library.render("hello", name="Mile", greeting="dobar dan"), "Hello Mile, dobar dan!")
    missing = raises(lambda: library.render("hello", name="Mile"))
    check("polje koje nedostaje daje PromptError", missing is not None, True)
    check("greska ima ime sablona i polja", "hello" in (missing or "") and "greeting" in (missing or ""), True)
    unknown = raises(lambda: library.render("nema_ga", name="Mile"))
    check("nepoznato ime daje PromptError sa imenom", unknown is not None and "nema_ga" in unknown, True)

    # izmena sablona se vidi bez restarta
    (root / "hello.v1.md").write_text("# opis\n\n---\nZdravo $name, $greeting!\n", encoding="utf-8")
    touch(root / "hello.v1.md", 10)
    check("izmena sablona se vidi posle promene vremena izmene",
          library.render("hello", name="Mile", greeting="dobar dan"), "Zdravo Mile, dobar dan!")

    # prebacivanje registra na v2 bez restarta
    (root / "registry.json").write_text('{"hello": "hello.v2.md"}', encoding="utf-8")
    touch(root / "registry.json", 10)
    check("registar na v2 daje novi tekst bez restarta", library.render("hello", name="Mile"), "Hi Mile!")

    # \r\n (checkout sa autocrlf) ne menja tekst
    (root / "hello.v2.md").write_bytes(b"# opis\r\n\r\n---\r\nHi $name!\r\nBye.\r\n")
    touch(root / "hello.v2.md", 20)
    check("\\r\\n u sablonu daje isti tekst kao \\n", library.render("hello", name="Mile"), "Hi Mile!\nBye.")

    (root / "hello.v2.md").write_text("bez separatora\n", encoding="utf-8")
    touch(root / "hello.v2.md", 30)
    check("sablon bez '---' daje PromptError", raises(lambda: library.render("hello", name="Mile")) is not None, True)

check("pravi registar ima svih pet sablona",
      sorted(json.loads((REPO / "prompts" / "registry.json").read_text(encoding="utf-8"))),
      ["chat_event", "chat_idle", "chat_reply", "sims_turn", "sims_window"])
check("pravi sablon bez polja daje PromptError", raises(lambda: render("chat_reply", history="x")) is not None, True)


print()
print("SVE PROLAZI" if ok else "IMA PADOVA")
sys.exit(0 if ok else 1)
