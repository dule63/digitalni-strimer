"""Poredi dve probe na suvo (sims_dry_run.py --save): isti primeri, dva modela ili dva prompta.

    .venv\\Scripts\\python.exe scripts\\compare_runs.py logs\\staro.jsonl logs\\novo.jsonl

Poredi se samo ono sto postoji u oba fajla (isti broj primera). Ne zove API.
"""

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from simsbot.lumi import tokens_cost  # noqa: E402 (cene po modelu su u lumi.py)


def load(path: Path) -> dict[int, dict]:
    """Zapisi po broju primera (kasniji zapis istog broja pregazi raniji)."""
    records = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                record = json.loads(line)
                records[record["example"]] = record
    return records


def call_cost(record: dict) -> float:
    return tokens_cost(record.get("model"), *record["tokens"])


def first_step(record: dict):
    steps = record.get("steps") or []
    return steps[0] if steps else None


def average(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def column(records: list[dict]) -> dict:
    """Brojke za jedan fajl, samo za zajednicke primere."""
    understood = [r for r in records if r["ok"]]
    return {
        "model": records[0].get("model", "?") if records else "?",
        "say_words": average([len((r["say"] or "").split()) for r in understood]),
        "understood": 100 * len(understood) / len(records) if records else 0.0,
        "tokens": [average([r["tokens"][i] for r in records]) for i in range(4)],
        "cost": average([call_cost(r) for r in records]),
    }


def compare(first: dict[int, dict], second: dict[int, dict]) -> str:
    common = sorted(set(first) & set(second))
    if not common:
        return "Nema zajednickih primera."
    a_records, b_records = [first[n] for n in common], [second[n] for n in common]
    # Prvi korak se poredi samo kad su oba odgovora razumljiva (bez odgovora nema koraka).
    pairs = [(a, b) for a, b in zip(a_records, b_records) if a["ok"] and b["ok"]]
    same = sum(1 for a, b in pairs if first_step(a) == first_step(b))
    a, b = column(a_records), column(b_records)
    lines = [
        f"Zajednickih primera: {len(common)}",
        f"Isti prvi korak: {same} od {len(pairs)} poredjenih (oba odgovora razumljiva)",
        "",
        f"{'':<26}{'A':>14}{'B':>14}",
        f"{'model':<26}{a['model']:>14}{b['model']:>14}",
        f"{'recenica (reci, prosek)':<26}{a['say_words']:>14.1f}{b['say_words']:>14.1f}",
        f"{'razumljivih (%)':<26}{a['understood']:>14.0f}{b['understood']:>14.0f}",
    ]
    for index, label in enumerate(("ulaz (tokeni)", "izlaz (tokeni)", "kes citanje (tokeni)", "kes upis (tokeni)")):
        lines.append(f"{label:<26}{a['tokens'][index]:>14.0f}{b['tokens'][index]:>14.0f}")
    lines.append(f"{'cena po pozivu ($)':<26}{a['cost']:>14.6f}{b['cost']:>14.6f}")
    return "\n".join(lines)


def main() -> int:
    if len(sys.argv) != 3:
        print("Upotreba: compare_runs.py A.jsonl B.jsonl")
        return 2
    print(compare(load(Path(sys.argv[1])), load(Path(sys.argv[2]))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
