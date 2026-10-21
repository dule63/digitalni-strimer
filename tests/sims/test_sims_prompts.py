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
from simsbot.lead import build_turn_prompt  # noqa: E402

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
golden("sims_turn_minimal.txt", build_turn_prompt({"name": "Andrew Lewandowski"}, [], [], strings=None))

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

check("pravi registar ima sva cetiri sablona",
      sorted(json.loads((REPO / "prompts" / "registry.json").read_text(encoding="utf-8"))),
      ["chat_event", "chat_idle", "chat_reply", "sims_turn"])
check("pravi sablon bez polja daje PromptError", raises(lambda: render("chat_reply", history="x")) is not None, True)


print()
print("SVE PROLAZI" if ok else "IMA PADOVA")
sys.exit(0 if ok else 1)
