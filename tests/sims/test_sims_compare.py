"""Merenje: scripts/compare_runs.py na dva mala .jsonl fajla i sazetak probe na suvo (bez API-ja).

    .venv\\Scripts\\python.exe tests\\sims\\test_sims_compare.py
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "scripts"))

import sims_dry_run  # noqa: E402

ok = True


def check(label, got, want):
    global ok
    passed = got == want
    ok = ok and passed
    print("  %s %s: %r%s" % ("OK  " if passed else "FAIL", label, got, "" if passed else " (ocekivano %r)" % (want,)))


def record(example, model, say, steps, tokens, understood=True):
    return {"example": example, "model": model, "say": say, "steps": steps, "tokens": tokens, "ms": 500, "ok": understood}


OLD, NEW = "claude-haiku-4-5", "claude-haiku-5-5"
run_a = [record(1, OLD, "Breakfast, then a shower.", [2, 3], [2000, 40, 0, 0]),
         record(2, OLD, "Fine. Books.", [4], [2000, 20, 0, 0]),
         record(3, OLD, "Only in the old run.", [1], [2000, 20, 0, 0]),
         record(4, OLD, "Nothing.", [], [2000, 10, 0, 0])]
run_b = [record(1, NEW, "Breakfast first.", [2], [500, 30, 1500, 0]),
         record(2, NEW, None, None, [500, 20, 1500, 0], understood=False),
         record(4, NEW, "Standing here.", [], [500, 10, 1500, 0])]

folder = Path(tempfile.mkdtemp(prefix="compare-runs-"))
for name, run in (("a.jsonl", run_a), ("b.jsonl", run_b)):
    (folder / name).write_text("\n".join(json.dumps(r) for r in run) + "\n", encoding="utf-8")

print("\n== compare_runs.py ==")
done = subprocess.run([sys.executable, str(REPO / "scripts" / "compare_runs.py"), str(folder / "a.jsonl"), str(folder / "b.jsonl")],
                      capture_output=True, text=True, encoding="utf-8")
lines = {line.split("  ")[0].strip(): line.split() for line in done.stdout.splitlines() if line.strip()}
check("izlaz bez greske", (done.returncode, done.stderr), (0, ""))
check("zajednicki primeri (3 od 4 u A, 3 u B -> 1, 2, 4)", done.stdout.splitlines()[0], "Zajednickih primera: 3")
check("isti prvi korak: samo parovi gde su oba razumljiva (1 i 4; primer 2 ne ulazi)", done.stdout.splitlines()[1],
      "Isti prvi korak: 2 od 2 poredjenih (oba odgovora razumljiva)")
check("prosecna duzina recenice (A: 4, 2, 1 rec; B: 2, 2 reci)", lines["recenica (reci, prosek)"][-2:], ["2.3", "2.0"])
check("razumljivih (%)", lines["razumljivih (%)"][-2:], ["100", "67"])
check("ulaz i kes citanje", (lines["ulaz (tokeni)"][-2:], lines["kes citanje (tokeni)"][-2:]), (["2000", "500"], ["0", "1500"]))
# A: (2000*1.00 + 40*5.00) / 1e6 = 0.0022; (2000 + 100) = 0.0021; (2000 + 50) = 0.00205 -> 0.002117
# B: 50 + 15 + 15 = 80 ; 50 + 10 + 15 = 75 ; 50 + 5 + 15 = 70 -> prosek 75 / 1e6 = 0.000075
check("cena po pozivu: svaki model po svom cenovniku", lines["cena po pozivu ($)"][-2:], ["0.002117", "0.000075"])

print("\n== dva neuspela odgovora se ne racunaju kao slaganje ==")
bad_a = [record(1, OLD, None, None, [2000, 40, 0, 0], understood=False), record(2, OLD, "Hi.", [2], [2000, 40, 0, 0])]
bad_b = [record(1, NEW, None, None, [500, 30, 0, 0], understood=False), record(2, NEW, "Hello.", [2], [500, 30, 0, 0])]
for name, run in (("c.jsonl", bad_a), ("d.jsonl", bad_b)):
    (folder / name).write_text("\n".join(json.dumps(r) for r in run) + "\n", encoding="utf-8")
done = subprocess.run([sys.executable, str(REPO / "scripts" / "compare_runs.py"), str(folder / "c.jsonl"), str(folder / "d.jsonl")],
                      capture_output=True, text=True, encoding="utf-8")
check("1 od 1 poredjenih (neuspeli par ne racuna)", done.stdout.splitlines()[1], "Isti prvi korak: 1 od 1 poredjenih (oba odgovora razumljiva)")

print("\n== sazetak probe na suvo ==")
player = SimpleNamespace(model=NEW, cache_read_tokens=4500, cache_write_tokens=0, cost=lambda: 0.000225)
summary = sims_dry_run.run_summary(run_b, player)
check("sazetak", summary, [
    "Model: claude-haiku-5-5",
    "Poziva: 3, prosek 500 ulaznih + 20 izlaznih tokena",
    "Kes procitano ukupno: 4500 tokena (upisano 0)",
    "Trosak probe: ~$0.0002",
    "Razumljivih odgovora: 67%",
    "Recenica do 12 reci: 100%",
])
check("sa neuspelim pozivom u imeniocu", sims_dry_run.run_summary(run_b, player, failures=1)[4], "Razumljivih odgovora: 50%")
check("prazna proba", sims_dry_run.run_summary([], player), ["Nijedan poziv nije uspeo."])

print("\n" + ("SVE PROLAZI" if ok else "IMA PADOVA"))
sys.exit(0 if ok else 1)
