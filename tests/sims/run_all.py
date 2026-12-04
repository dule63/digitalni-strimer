"""Svi testovi Sims moda i Sims bota - jedna komanda.

    .venv\\Scripts\\python.exe tests\\sims\\run_all.py           # svi
    .venv\\Scripts\\python.exe tests\\sims\\run_all.py scan lumi  # samo neki

Prvo napravi mod (bez instaliranja u igru), pa pokrene svaki test u svom
Pythonu: mod se testira na Pythonu 3.7 (kao u igri) uz laznu igru
(fake_game.py), bot na Pythonu iz .venv. Testovi ne pricaju sa pravim botom
(port 18770, privremeni folder za logove) i ne zovu pravi API.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
# Mod: lazna igra + Python 3.7. Bot: Python iz .venv.
MOD_TESTS = ["autoload", "reload", "scan", "people", "names", "dialogs", "windows", "world", "clicks", "inspect", "catalog", "safety", "life", "coverage", "m2", "m3"]
BOT_TESTS = ["strings", "situations", "social", "rules", "hands", "view", "worldprobe", "pie", "actions", "popups", "lead", "turns", "prompts", "chat", "compare", "hotkeys", "stage", "talk", "keys", "blocker", "proba", "proba3", "kraj", "strim1"]


def python37() -> list[str]:
    override = os.environ.get("PYTHON37")
    if override:
        return [override]
    if shutil.which("py"):
        return ["py", "-3.7"]
    raise SystemExit("Python 3.7 nije pronadjen (winget install Python.Python.3.7).")


def run(command: list[str]) -> tuple[bool, str]:
    done = subprocess.run(command, cwd=REPO, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return done.returncode == 0, done.stdout + done.stderr


def main() -> int:
    wanted = sys.argv[1:] or MOD_TESTS + BOT_TESTS
    unknown = [name for name in wanted if name not in MOD_TESTS + BOT_TESTS]
    if unknown:
        raise SystemExit(f"Nepoznat test: {', '.join(unknown)}. Postoje: {', '.join(MOD_TESTS + BOT_TESTS)}")

    ok, output = run([sys.executable, str(REPO / "sims_mod" / "build.py")])
    if not ok:
        print(output)
        raise SystemExit("Mod nije napravljen - testovi nisu pokrenuti.")

    failed = []
    for name in wanted:
        interpreter = python37() if name in MOD_TESTS else [sys.executable]
        ok, output = run(interpreter + [str(HERE / f"test_sims_{name}.py")])
        print(f"{name:<9} {'prolazi' if ok else 'PADA'}")
        if not ok:
            failed.append(name)
            problems = [line for line in output.splitlines() if "FAIL" in line or "Error" in line or "Traceback" in line]
            for line in problems or output.splitlines()[-15:]:
                print("    " + line)
    print()
    print("SVE PROLAZI" if not failed else f"IMA PADOVA: {', '.join(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
