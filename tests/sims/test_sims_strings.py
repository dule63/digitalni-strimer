"""Tekstovi igre: RefPack, STBL, DBPF, kes, tokeni, prikaz opcija (bez igre).

    .venv\\Scripts\\python.exe test_sims_strings.py
"""

import os
import struct
import sys
import tempfile
import time
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from simsbot import strings as S  # noqa: E402
from simsbot.lead import build_turn_prompt  # noqa: E402
from simsbot.monitor import StateMonitor  # noqa: E402

ok = True


def check(label, got, want):
    global ok
    passed = got == want
    ok = ok and passed
    print("  %s %s: %r%s" % ("OK  " if passed else "FAIL", label, got, "" if passed else " (ocekivano %r)" % (want,)))


print("\n== RefPack ==")
# 'abc' kao tekst, pa dve kopije od 3 bajta unazad 3 -> 'abcabcabc'; na kraju 'xy' i kraj toka.
stream = bytes([0x10, 0xFB, 0x00, 0x00, 0x0B, 0x03, 0x02]) + b"abc" + bytes([0x00, 0x02, 0xFE]) + b"xy"
check("tekst + kopije + kraj", S.refpack_decompress(stream), b"abcabcabcxy")
# kopija koja se preklapa: 'a' pa 5 kopija sa pomakom 1 -> 'aaaaaa'
stream = bytes([0x10, 0xFB, 0x00, 0x00, 0x06, 0x09, 0x00]) + b"a" + bytes([0xFC])
check("preklapanje (pomak 1)", S.refpack_decompress(stream), b"aaaaaa")
# E0-FB: 4 bajta teksta bez kopije
stream = bytes([0x10, 0xFB, 0x00, 0x00, 0x04, 0xE0]) + b"wxyz" + bytes([0xFC])
check("dugacak tekst (E0)", S.refpack_decompress(stream), b"wxyz")


def stbl(entries):
    body = b"".join(struct.pack("<IBH", k, 0, len(t.encode())) + t.encode() for k, t in entries.items())
    return b"STBL" + struct.pack("<HBQHI", 5, 0, len(entries), 0, len(body)) + body


def package(resources):
    """DBPF 2.1 sa indeksom bez konstanti; resources = [(tip, podaci, kompresija, sirovo)]."""
    data = bytearray(96)
    index = bytearray(struct.pack("<I", 0))
    for i, (rtype, raw, comp) in enumerate(resources):
        pos = len(data)
        data += raw
        index += struct.pack("<IIIIIIIHH", rtype, 0, 0, i + 1, pos, len(raw) | 0x80000000, len(raw), comp, 1)
    index_pos = len(data)
    data += index
    struct.pack_into("<4sII", data, 0, b"DBPF", 2, 1)
    struct.pack_into("<I", data, 36, len(resources))
    struct.pack_into("<I", data, 44, len(index))
    struct.pack_into("<Q", data, 64, index_pos)
    return bytes(data)


print("\n== STBL i DBPF ==")
table = {0x1234ABCD: "Grab a Snack", 0x00000AAA: "Chips", 0xCE5D7622: "Stressed Teacher"}
check("STBL", S.parse_stbl(stbl(table)), table)
raw1 = stbl({1: "one"})
raw2 = zlib.compress(stbl({2: "two"}))
lit = stbl({3: "three"})
refpack = bytes([0x10, 0xFB]) + len(lit).to_bytes(3, "big")
for i in range(0, len(lit), 4):  # tekst u komadima od 4 (komanda E0)
    chunk = lit[i:i + 4]
    if len(chunk) == 4:
        refpack += bytes([0xE0]) + chunk
    else:
        refpack += bytes([0xFC | len(chunk)]) + chunk
        break
else:
    refpack += bytes([0xFC])
tmp = Path(tempfile.mkdtemp(prefix="strings-test-"))
game = tmp / "The Sims 4"
(game / "Data" / "Client").mkdir(parents=True)
pkg = game / "Data" / "Client" / "Strings_ENG_US.package"
pkg.write_bytes(package([(S.STBL_TYPE, raw1, 0), (S.STBL_TYPE, raw2, 0x5A42), (S.STBL_TYPE, refpack, 0xFFFF),
                         (0x01A527DB, b"zvuk", 0)]))
check("sve tri kompresije, zvuk preskocen", S.read_package_strings(pkg), {1: "one", 2: "two", 3: "three"})

print("\n== kes ==")
gs = S.GameStrings(tmp / "cache", game)
check("prvo citanje", gs.get("0x00000002"), "two")
check("kes napravljen", (tmp / "cache" / "strings_en.json.gz").exists(), True)
gs2 = S.GameStrings(tmp / "cache", game)
check("iz kesa", (gs2.get(3), gs2.get("3")), ("three", "three"))
pkg.write_bytes(package([(S.STBL_TYPE, stbl({1: "novo"}), 0)]))
os.utime(pkg, (time.time() + 10, time.time() + 10))
check("fajl igre promenjen -> kes osvezen", S.GameStrings(tmp / "cache", game).get(1), "novo")
missing = S.GameStrings(tmp / "cache2", tmp / "nema-igre")
check("nema igre: bez pada", (missing.get(1), len(missing.strings)), (None, 0))

print("\n== ciscenje teksta ==")
check("pol i ime", S.clean("{0.SimFirstName} lets {M0.him}{F0.her}self go", "Andrew"), "Andrew lets him/herself go")
check("ostali tokeni i HTML", S.clean("Cook {0.String} <b>now</b>"), "Cook … now")

print("\n== prikaz opcija ==")


class FakeStrings:
    def __init__(self, table):
        self.table = table

    def get(self, key, sim_name=None):
        return self.table.get(key)


names = FakeStrings({"0x1": "Grab a Snack...", "0x2": "Chips", "0x3": "Fridgerator Classic", "0x4": "Plate"})
snack = {"action": "fridge GrabSnack PieMenu: Food Snack Chips", "object": "fridgeLOW 01",
         "name_key": "0x1", "choice_key": "0x2", "object_key": "0x3", "distance": 1.7, "id": "1:2:0"}
check("pravo ime", S.option_text(snack, names), "Grab a Snack...: Chips (Fridgerator Classic)")
plate = {"action": "generic consume food", "object": "Food Cereal (spoiled)", "name_key": "0x9", "object_key": "0x4"}
check("bez teksta radnje -> tehnicko", S.option_text(plate, names), "generic consume food (Food Cereal (spoiled))")
plate["name_key"] = "0x1"
check("oznaka tanjira ostaje", S.option_text(plate, names), "Grab a Snack... (Plate (spoiled))")
check("bez tekstova uopste", S.option_text(snack, None), "fridge GrabSnack PieMenu: Food Snack Chips (fridgeLOW 01)")
# Proba 27.11: obe porcije su imale isto ime, pa je grupna ispadala kao duplikat i Ervin je kuvao samo za sebe.
cook_names = FakeStrings({"0xK": "Cook: Grilled Cheese", "0x3": "Fridgerator Classic"})
single = {"action": "fridge Cook PieMenu Dinner 1Serving Ingredients: Food Homestyle GrilledCheese-Single",
          "object": "fridgeLOW 01", "name_key": "0xK", "object_key": "0x3"}
group = dict(single, action="fridge Cook PieMenu Dinner 8Servings Ingredients: Food Homestyle GrilledCheese-Large")
check("porcija za jednog i grupna imaju razlicita imena",
      (S.option_text(single, cook_names), S.option_text(group, cook_names)),
      ("Cook: Grilled Cheese, for one (Fridgerator Classic)",
       "Cook: Grilled Cheese, group meal (Fridgerator Classic)"))
brands = FakeStrings({"0xU": "Use", "0xA": "The Ambassador", "0xS": "Post Modern Shower Stall", "0xC": "Clean Up", "0xP": "Plate"})
check("brend bez vrste -> dodata vrsta predmeta",
      S.option_text({"action": "toilet-use-sitting", "object": "toiletC 02", "name_key": "0xU", "object_key": "0xA"}, brands),
      "Use (The Ambassador, toilet)")
check("vrsta je vec u imenu -> bez dodatka",
      S.option_text({"action": "shower TakeShower", "object": "ShowerSC1x1 01", "name_key": "0xU", "object_key": "0xS"}, brands),
      "Use (Post Modern Shower Stall)")
check("hrana: bez vrste, oznaka ostaje",
      S.option_text({"action": "cleanup Dishes", "object": "Food Cereal (spoiled)", "name_key": "0xC", "object_key": "0xP"}, brands),
      "Clean Up (Plate (spoiled))")
check("vrsta iz tehnickog imena", [S.object_kind(n) for n in ("tvSurfaceLOW1x1 01", "bedSingleSC 01", "Mailbox", "Food Chips", "")],
      ["tv", "bed", "mailbox", "", ""])
tokens = FakeStrings({"0x1": "Clean Up", "0x5": "……", "0x6": "…"})
dish = {"action": "cleanup Dishes Aggregate", "object": "Food Cereal (empty plate)", "name_key": "0x1", "object_key": "0x5"}
check("ime hrane je samo token -> tehnicko ime", S.option_text(dish, tokens), "Clean Up (Food Cereal (empty plate))")
check("radnja samo token -> tehnicko", S.option_text(dict(dish, name_key="0x6"), tokens),
      "cleanup Dishes Aggregate (Food Cereal (empty plate))")
state = {"name": "Andrew Lewandowski", "needs": {"hunger": 40}, "doing": ["sim-stand"]}
prompt = build_turn_prompt(state, [snack], [], names, "Andrew is free.")
check("u promptu za LUMI", "1. Grab a Snack...: Chips (Fridgerator Classic, 1.7 m)" in prompt, True)

print("\n== prozor igre u ispisu bota ==")
mon = StateMonitor(tmp / "logs", FakeStrings({"0xT": "Bathroom Cash", "0xA": "\"Save\" It", "0xB": "Turn It In"}))
line = mon._dialog_line({"source": ["AdventureMoment._on_dialog_response"], "title": "0xT", "chosen": 1,
                         "choices": [{"id": 0, "text": "0xA"}, {"id": 1, "text": "0xB"}]})
check("naslov i izbor", line, 'PROZOR IGRE "Bathroom Cash": izabrano "Turn It In" (umesto: "Save" It)')

print("\n" + ("SVE PROLAZI" if ok else "IMA PADOVA"))
sys.exit(0 if ok else 1)
