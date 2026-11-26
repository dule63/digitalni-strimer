"""Izvestaj pokrivenosti (korak B): sta katalog situacija zna o svemu sto igra nudi u kuci.

U igri (sejv `LUMI test`, igra tece): konzola `Ctrl+Shift+C`, pa `lumi.coverage` i `Enter`. Mod samo cita
igru i upise mod_logs/lumi_coverage.json. Zatim:

    .venv\\Scripts\\python.exe scripts\\coverage_report.py                  # podrazumevani fajl iz igre
    .venv\\Scripts\\python.exe scripts\\coverage_report.py putanja.json --out docs\\pokrivenost.md

Pise docs/pokrivenost.md. Izlazni kod 1 kad ima nepoznatih radnji ili stanja (cilj pre generalne probe: 0).
"""

import argparse
import json
import os
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "src"))

from simsbot import situations  # noqa: E402

DEFAULT_JSON = Path(os.path.expanduser("~")) / "Documents" / "Electronic Arts" / "The Sims 4" / "mod_logs" / "lumi_coverage.json"
DEFAULT_OUT = REPO / "docs" / "pokrivenost.md"
SECTIONS = (("objects", "predmeti"), ("sims", "Simovi"), ("phone", "telefon"))


def _rows(data: dict):
    for key, where in SECTIONS:
        for row in data.get(key) or []:
            yield where, row


def classify(row: dict) -> tuple[str, str | None]:
    """(oblast, razlog blokade ili None)."""
    if row.get("mod_blocked"):
        return "blokirano", "mod: " + row["mod_blocked"]
    reason = situations.blocked_reason(row, row.get("text"))
    if reason:
        return "blokirano", reason
    return situations.area_of(row), None


def state_kind(value: str) -> str:
    if situations.is_quiet(value):
        return "obicno"
    entry = situations.situation_for_state(value)
    return entry.key if entry is not None else situations.UNKNOWN_AREA


def _state_values(data: dict) -> list[tuple[str, str, bool]]:
    """[(stanje, vrednost, vidjena sada na placu)]."""
    out = []
    for state, entry in sorted((data.get("states") or {}).items()):
        now = list(entry.get("now") or [])
        for value in list(entry.get("all") or []) + [v for v in now if v not in (entry.get("all") or [])]:
            out.append((state, value, value in now))
    return out


def report_counts(data: dict) -> Counter:
    counts = Counter()
    seen = set()
    for _, row in _rows(data):
        key = (row.get("action"), row.get("obj_type"), row.get("target"), row.get("source"))
        if key in seen:
            continue
        seen.add(key)
        counts[classify(row)[0]] += 1
    counts["nepoznata stanja"] = sum(state_kind(value) == situations.UNKNOWN_AREA for _, value, _ in _state_values(data))
    return counts


def write_report(data: dict, out: Path, source: str = "") -> str:
    counts = report_counts(data)
    unknown, blocked, seen = [], [], set()
    for where, row in _rows(data):
        key = (row.get("action"), row.get("obj_type"), row.get("target"), row.get("source"))
        if key in seen:
            continue
        seen.add(key)
        area, reason = classify(row)
        if area == situations.UNKNOWN_AREA:
            unknown.append((where, row))
        elif reason:
            blocked.append((where, row, reason))
    states = _state_values(data)
    unknown_states = sum(state_kind(value) == situations.UNKNOWN_AREA for _, value, _ in states)

    lines = [f"# Izvestaj pokrivenosti — {datetime.now():%Y-%m-%d %H:%M}", ""]
    if source:
        lines += [f"Izvor: `{source}`", ""]
    lines += [f"**Nepoznato: {counts[situations.UNKNOWN_AREA]} radnji, {unknown_states} stanja** "
              "(cilj pre generalne probe: 0 i 0).", "",
              "| Oblast | Radnji |", "|---|---|"]
    for area in situations.AREAS + (situations.UNKNOWN_AREA,):
        lines.append(f"| {area} | {counts[area]} |")
    lines += ["", "## Nepoznate radnje", ""]
    if unknown:
        lines += ["| Gde | Radnja | Predmet | Vrsta predmeta | Vrsta radnje |", "|---|---|---|---|---|"]
        lines += [f"| {where} | {row.get('action')} | {row.get('object')} | {row.get('obj_type')} | {row.get('kind')} |"
                  for where, row in unknown]
    else:
        lines.append("Nema.")
    lines += ["", "## Blokirano sa razlogom", ""]
    if blocked:
        lines += ["| Gde | Radnja | Predmet | Razlog |", "|---|---|---|---|"]
        lines += [f"| {where} | {row.get('action')} | {row.get('object')} | {reason} |" for where, row, reason in blocked]
    else:
        lines.append("Nema.")
    lines += ["", "## Stanja predmeta koja igra zna", "",
              "| Stanje | Vrednost | Sada na placu | Katalog |", "|---|---|---|---|"]
    lines += [f"| {state} | {value} | {'da' if now else ''} | {state_kind(value)} |" for state, value, now in states]
    if data.get("errors"):
        lines += ["", "## Greske pri citanju", ""] + [f"- {k}: {v}" for k, v in sorted(data["errors"].items())]
    text = "\n".join(lines) + "\n"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    return text


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("json", nargs="?", default=str(DEFAULT_JSON))
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    args = parser.parse_args()
    data = json.loads(Path(args.json).read_text(encoding="utf-8"))
    write_report(data, Path(args.out), args.json)
    counts = report_counts(data)
    print(f"Izvestaj: {args.out}")
    print("  " + ", ".join(f"{area} {counts[area]}" for area in situations.AREAS))
    print(f"  NEPOZNATO: {counts[situations.UNKNOWN_AREA]} radnji, {counts['nepoznata stanja']} stanja")
    return 1 if counts[situations.UNKNOWN_AREA] or counts["nepoznata stanja"] else 0


if __name__ == "__main__":
    sys.exit(main())
