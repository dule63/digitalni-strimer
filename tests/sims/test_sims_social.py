"""Korak C: ljudi i drustvene radnje - gosti, vrata, sluzba, suzavanje spiska, zivot sa ukucaninom (bez igre).

    .venv\\Scripts\\python.exe tests\\sims\\test_sims_social.py
"""

import json
import sys
import tempfile
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from simsbot import social  # noqa: E402
from simsbot.memory import LifeMemory  # noqa: E402

ok = True


def check(label, got, want):
    global ok
    passed = got == want
    ok = ok and passed
    print("  %s %s: %r%s" % ("OK  " if passed else "FAIL", label, got, "" if passed else " (ocekivano %r)" % (want,)))


def ids(options):
    return [o["id"] for o in options]


class Strings:
    """Lazni GameStrings za kategorije: .strings kao pravi."""

    strings = {0x7001: "Friendly", 0x7002: "Funny", 0x7003: "Romance", 0x7004: "Mean", 0x7005: "Mischief",
               0x7006: "Jokes"}

    def get(self, key, sim_name=None):
        return self.strings.get(int(key, 16) if isinstance(key, str) else key)


STRINGS = Strings()
CATS = {"7001": {"name": {"key": "0x00007001"}, "parent": None}, "7002": {"name": {"key": "0x00007002"}, "parent": None},
        "7003": {"name": {"key": "0x00007003"}, "parent": None}, "7004": {"name": {"key": "0x00007004"}, "parent": None},
        "7005": {"name": {"key": "0x00007005"}, "parent": None}, "7006": {"name": {"key": "0x00007006"}, "parent": "7002"}}
KIND_CAT = {"friendly": "7001", "funny": "7002", "romance": "7003", "mean": "7004", "mischief": "7005"}


def person(pid, name, household=False, here="house", service=False, at_door=False, age="ADULT", friendship=20.0,
           asleep=False, room=3):
    return {"id": pid, "name": name, "household": household, "here": here, "service": service, "at_door": at_door,
            "age": age, "friendship": friendship, "romance": 0.0, "bits": [], "asleep": asleep, "room": room,
            "trouble": [], "with_us": False}


DAVID = person("901", "David Rogers", household=True)
MIA_INSIDE = person("902", "Mia Moon")
MIA_AT_DOOR = person("902", "Mia Moon", here="lot", at_door=True)
MAID = person("903", "Maid Jones", service=True)
WALKER = person("904", "Walker Lee", here="street", room=None)
ENEMY = person("905", "Ed Enemy", friendship=-30.0)


def state(people=(), time=("15:00", 2), age="TEEN"):
    return {"people": list(people), "categories": CATS, "time": list(time), "name": "Ervin Rogers", "age": age}


STATE_CATS = state([DAVID, MIA_INSIDE, ENEMY])


def mixer(pid, kind, n, name="David Rogers"):
    return {"id": "%s:%d:%d" % (pid, 9000 + n, n), "action": "mixer social %s%02d" % (kind.title(), n),
            "object": name, "target": "other", "person": pid, "obj_type": "sim", "category": KIND_CAT[kind]}


HUG_DAVID = mixer("901", "friendly", 1)
MEAN_DAVID = mixer("901", "mean", 2)
FLIRT_DAVID = mixer("901", "romance", 3)
MEAN_ENEMY = mixer("905", "mean", 4, "Ed Enemy")
JOKE_SUB = dict(mixer("901", "funny", 5), category="7006")
MIXERS_80 = ([mixer("901", "friendly", i) for i in range(30)] + [mixer("901", "funny", 30 + i) for i in range(20)]
             + [mixer("901", "romance", 50 + i) for i in range(10)] + [mixer("901", "mean", 60 + i) for i in range(10)]
             + [mixer("901", "mischief", 70 + i) for i in range(10)])
REPAIR_STOVE = {"id": "30:1", "action": "object Repair Stove", "object": "stoveMinorLOW 02"}
GREET_MIA = {"id": "902:1:0", "action": "social Greet Neighbor", "object": "Mia Moon", "target": "other", "person": "902"}
SHOWER_USED = {"id": "41:1", "action": "shower TakeShower", "object": "ShowerSC1x1 01", "used_by": ["901"], "room": 2}
TV = {"id": "1:10", "action": "tv-watch-comedy", "object": "tvSurfaceLOW1x1 01", "room": 4}
TV_SAME_ROOM = dict(TV, id="1:11", room=3)
TV_OTHER_ROOM = dict(TV, id="1:12", room=4)
BOOK = {"id": "7:1", "action": "bookshelf Read", "object": "bookshelf", "room": 3}
BED_DAVID = {"id": "40:1", "action": "bed Sleep", "object": "bedTwin", "bed_owner": "901"}
BED_FREE = {"id": "41:2", "action": "bed Sleep", "object": "bedTwin"}


def night_state_david_asleep():
    return state([dict(DAVID, asleep=True, room=3)], time=("23:30", 2))


print("\n== ko je ko ==")
check("sobarica nije gost", [p["name"] for p in social.guests(state([MAID, DAVID]))], [])
check("gosca u kuci je gost", [p["name"] for p in social.guests(state([MIA_INSIDE, DAVID]))], ["Mia Moon"])
check("gosca na placu je gost", [p["name"] for p in social.guests(state([MIA_AT_DOOR]))], ["Mia Moon"])
check("ukucanin nikad nije gost", social.guests(state([DAVID])), [])
check("prolaznik nije gost", social.guests(state([WALKER])), [])
check("prolaznik", [p["name"] for p in social.passersby(state([WALKER]))], ["Walker Lee"])
check("na vratima", [p["name"] for p in social.at_door(state([MIA_AT_DOOR, DAVID]))], ["Mia Moon"])
check("osoba po id", social.person(state([DAVID]), "901")["name"], "David Rogers")
check("nepoznata osoba", social.person(state([DAVID]), "999"), None)
check("prvo ime", social.first_name(DAVID), "David")

print("\n== vrsta miksera ==")
check("vrsta miksera", social.kind_of(HUG_DAVID, STATE_CATS, STRINGS), "friendly")
check("podkategorija -> koren", social.kind_of(JOKE_SUB, STATE_CATS, STRINGS), "funny")
check("bez tekstova igre: iz imena radnje", social.kind_of(MEAN_DAVID, STATE_CATS, None), "mean")
check("nije mikser", social.kind_of(GREET_MIA, STATE_CATS, STRINGS), None)

print("\n== suzavanje drustvenih radnji ==")
tidy = social.tidy_social(MIXERS_80, STATE_CATS, STRINGS)
check("najvise 8 po osobi", len([o for o in tidy if o.get("person") == "901"]), 8)
check("kucni posao ostaje uz 80 miksera", REPAIR_STOVE in social.tidy_social(MIXERS_80 + [REPAIR_STOVE], STATE_CATS, STRINGS),
      True)
check("radnja koja nije mikser ostaje", GREET_MIA in social.tidy_social(MIXERS_80 + [GREET_MIA], STATE_CATS, STRINGS), True)
kinds = Counter(social.kind_of(o, STATE_CATS, STRINGS) for o in tidy)
check("raspodela po kategorijama", dict(kinds), {"friendly": 3, "funny": 2, "romance": 1, "mean": 1, "mischief": 1})
check("drugi potez, drugi mikseri", ids(social.tidy_social(MIXERS_80, STATE_CATS, STRINGS, turn=0))
      != ids(social.tidy_social(MIXERS_80, STATE_CATS, STRINGS, turn=1)), True)
check("malo miksera: svi ostaju", ids(social.tidy_social([HUG_DAVID, MEAN_DAVID], STATE_CATS, STRINGS)),
      ids([HUG_DAVID, MEAN_DAVID]))
few_kinds = [mixer("901", "friendly", 100 + i) for i in range(12)]
check("prazna mesta pune ostale kategorije", len(social.tidy_social(few_kinds, STATE_CATS, STRINGS)), 8)

print("\n== zivot sa ukucaninom ==")
check("zauzet tus ispada, uz napomenu", social.housemate_filter([SHOWER_USED, TV], STATE_CATS, STRINGS, 1),
      ([TV], ["The shower is in use by David; do something else and come back."]))
check("tudji krevet ispada", ids(social.housemate_filter([BED_DAVID, BED_FREE], STATE_CATS, STRINGS, 1)[0]),
      [BED_FREE["id"]])
check("krevet odsutnog ukucanina ispada", social.housemate_filter([dict(BED_DAVID, bed_owner="990")], STATE_CATS, STRINGS, 1),
      ([], ["That bed is someone else's; sleep in your own bed."]))
check("moj krevet ostaje", social.housemate_filter([dict(BED_FREE, bed_owner="self")], STATE_CATS, STRINGS, 1)[0],
      [dict(BED_FREE, bed_owner="self")])
check("TV nocu dok David spava u istoj sobi",
      ids(social.housemate_filter([TV_SAME_ROOM, BOOK], night_state_david_asleep(), STRINGS, 1)[0]), [BOOK["id"]])
check("TV nocu u drugoj sobi ostaje",
      TV_OTHER_ROOM in social.housemate_filter([TV_OTHER_ROOM], night_state_david_asleep(), STRINGS, 1)[0], True)
check("TV danju ostaje i kad David drema u sobi",
      TV_SAME_ROOM in social.housemate_filter([TV_SAME_ROOM], state([dict(DAVID, asleep=True)]), STRINGS, 1)[0], True)
check("zlo prema ukucaninu samo svaki treci",
      [MEAN_DAVID in social.housemate_filter([MEAN_DAVID], STATE_CATS, STRINGS, t)[0] for t in (1, 2, 3)],
      [False, False, True])
mean_mia = mixer("902", "mean", 6, "Mia Moon")
check("zlo prema gostu (dobar odnos) ostaje", mean_mia in social.housemate_filter([mean_mia], STATE_CATS, STRINGS, 1)[0],
      True)
check("zlo nikad kad je odnos los", MEAN_ENEMY in social.housemate_filter([MEAN_ENEMY], STATE_CATS, STRINGS, 3)[0], False)
check("romansa tinejdzer-odrasli ispada", social.housemate_filter([FLIRT_DAVID], STATE_CATS, STRINGS, 3)[0], [])
check("romansa odrasli-odrasli ostaje",
      social.housemate_filter([FLIRT_DAVID], dict(STATE_CATS, age="ADULT"), STRINGS, 3)[0], [FLIRT_DAVID])

print("\n== memorija zivota ==")
folder = Path(tempfile.mkdtemp())
memory = LifeMemory(folder / "lumi_life.json")
check("prazna memorija", (memory.own_bed, memory.goals, memory.goals_day), (None, [], None))
memory.own_bed = "40"
memory.goals = [{"text": "Reach level 3 in Logic", "from": "aspiration", "day": 2}]
memory.goals_day = 2
memory.save()
again = LifeMemory(folder / "lumi_life.json")
check("memorija prezivi restart", (again.own_bed, again.goals[0]["text"], again.goals_day), ("40", "Reach level 3 in Logic", 2))
broken = folder / "broken.json"
broken.write_text("{nije json", encoding="utf-8")
check("memorija: pokvaren fajl", LifeMemory(broken).own_bed, None)
check("pokvaren fajl ostaje kao .bad", (folder / "broken.json.bad").exists(), True)
check("fajl je JSON", json.loads((folder / "lumi_life.json").read_text(encoding="utf-8"))["own_bed"], "40")

print()
print("SVE PROLAZI" if ok else "IMA PADOVA")
sys.exit(0 if ok else 1)
