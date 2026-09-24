"""Pakuje lumi_sims/ u LumiSims.ts4script koji Sims 4 ucitava.

Sims 4 (od patcha 1.108) ucitava samo .pyc fajlove kompajlirane bas
Pythonom 3.7, pa se kompajlira njime (py -3.7), a ne Pythonom projekta.

Pokretanje (iz foldera projekta):
    .venv\\Scripts\\python.exe sims_mod\\build.py            # samo napravi fajl
    .venv\\Scripts\\python.exe sims_mod\\build.py --install  # i kopiraj u Mods

--install upise i "razvojnu" kopiju (.pyc) u mod_data/lumi_sims_dev - odatle je
u igri ucitava komanda lumi.reload, bez izlaska iz igre. Dok je igra otvorena,
LumiSims.ts4script se ne dira (koristi ga igra); mod pri sledecem pokretanju
igre sam ucita razvojnu kopiju jer je novija.
"""

import argparse
import ctypes
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PACKAGE = HERE / "lumi_sims"
DIST = HERE / "dist"
OUTPUT = DIST / "LumiSims.ts4script"
DEV_BUILD = DIST / "pyc"  # isti .pyc fajlovi, raspakovani - za lumi.reload

# Prva 4 bajta svakog .pyc fajla iz Pythona 3.7.
PY37_MAGIC = bytes.fromhex("420d0d0a")

COMPILE_SNIPPET = (
    "import py_compile, sys\n"
    "args = sys.argv[1:]\n"
    "for src, dst, shown in zip(args[0::3], args[1::3], args[2::3]):\n"
    "    py_compile.compile(src, cfile=dst, dfile=shown, doraise=True)\n"
)


def python37() -> list[str]:
    """Komanda za Python 3.7: PYTHON37 iz okruzenja, ili Windows launcher."""
    override = os.environ.get("PYTHON37")
    if override:
        return [override]
    if shutil.which("py"):
        return ["py", "-3.7"]
    raise SystemExit(
        "Python 3.7 nije pronadjen. Instaliraj ga sa:\n"
        "  winget install Python.Python.3.7"
    )


def compile_package(py37: list[str], work: Path) -> list[tuple[Path, str]]:
    """Svaki .py -> .pyc pored njega (bez __pycache__, kako igra ocekuje)."""
    sources = sorted(PACKAGE.rglob("*.py"))
    if not sources:
        raise SystemExit(f"Nema .py fajlova u {PACKAGE}")

    args, pairs = [], []
    for src in sources:
        rel = src.relative_to(HERE).with_suffix(".pyc").as_posix()
        dst = work / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        # dfile: ime koje se vidi u traceback-u u logu igre
        args += [str(src), str(dst), src.relative_to(HERE).as_posix()]
        pairs.append((dst, rel))

    subprocess.run([*py37, "-c", COMPILE_SNIPPET, *args], check=True)

    for dst, rel in pairs:
        if dst.read_bytes()[:4] != PY37_MAGIC:
            raise SystemExit(f"{rel} nije kompajliran Pythonom 3.7 - igra ga ne bi ucitala.")
    return pairs


def build() -> Path:
    py37 = python37()
    version = subprocess.run([*py37, "--version"], capture_output=True, text=True, check=True)
    print(f"Kompajliram sa: {version.stdout.strip() or version.stderr.strip()}")

    DIST.mkdir(exist_ok=True)
    if DEV_BUILD.exists():
        shutil.rmtree(DEV_BUILD)
    with tempfile.TemporaryDirectory(prefix="lumi-sims-") as tmp:
        pairs = compile_package(py37, Path(tmp))
        with zipfile.ZipFile(OUTPUT, "w", zipfile.ZIP_DEFLATED) as zf:
            for path, arcname in pairs:
                zf.write(path, arcname)
                (DEV_BUILD / arcname).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, DEV_BUILD / arcname)
                print(f"  {arcname}")
    print(f"\nNapravljen: {OUTPUT}")
    return OUTPUT


def documents_folder() -> Path:
    """Pravi Documents folder, i kad je preusmeren (npr. na OneDrive)."""
    buf = ctypes.create_unicode_buffer(260)
    CSIDL_PERSONAL = 5
    ctypes.windll.shell32.SHGetFolderPathW(None, CSIDL_PERSONAL, None, 0, buf)
    return Path(buf.value)


def game_running() -> bool:
    result = subprocess.run(
        ["tasklist", "/FI", "IMAGENAME eq TS4_x64.exe"], capture_output=True, text=True
    )
    return "TS4_x64.exe" in result.stdout


def install(script: Path) -> None:
    sims = documents_folder() / "Electronic Arts" / "The Sims 4"
    mods = sims / "Mods"
    if not mods.is_dir():
        raise SystemExit(f"Mods folder ne postoji: {mods}\nPokreni Sims 4 bar jednom.")

    # Razvojna kopija za lumi.reload - uvek, i dok igra radi.
    dev = sims / "mod_data" / "lumi_sims_dev"
    if dev.exists():
        shutil.rmtree(dev)
    shutil.copytree(DEV_BUILD, dev)
    print(f"Razvojna kopija: {dev}")

    if game_running():
        print("\nIgra je otvorena - LumiSims.ts4script se ne dira.")
        print("U igri ukucaj:  lumi.reload   (Ctrl+Shift+C) - nova verzija radi odmah.")
        print("Pri sledecem pokretanju igre mod sam ucitava ovu verziju.")
        return
    target = mods / script.name
    shutil.copy2(script, target)
    print(f"Instalirano u: {target}")
    print("Pri sledecem pokretanju igre ucitava se nova verzija.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Pravi LumiSims.ts4script")
    parser.add_argument("--install", action="store_true", help="kopiraj u Sims 4 Mods folder")
    args = parser.parse_args()

    script = build()
    if args.install:
        install(script)


if __name__ == "__main__":
    if sys.platform != "win32":
        print("Upozorenje: napravljeno za Windows.")
    main()
