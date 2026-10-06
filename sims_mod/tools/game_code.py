"""Pregled Python koda igre: koje funkcije i polja postoje (bez dekompajliranja).

Igra isporucuje svoj Python kao .pyc u Data/Simulation/Gameplay/*.zip. Ovaj alat
iz njih cita samo imena - klase, funkcije, argumente i imena koja funkcija
koristi - da mod zove ono sto u ovoj verziji igre stvarno postoji.

Pokrece se Pythonom 3.7 (isti kao u igri, zbog formata .pyc):

    py -3.7 sims_mod\\tools\\game_code.py find career           # moduli sa 'career' u putanji
    py -3.7 sims_mod\\tools\\game_code.py show careers/career_base.pyc
    py -3.7 sims_mod\\tools\\game_code.py show careers/career_base.pyc get_next_work_time
    py -3.7 sims_mod\\tools\\game_code.py grep is_user_directed  # gde se ime koristi

'show' sa imenom funkcije ispisuje i imena i tekstove koje ta funkcija koristi.
"""

import marshal
import os
import sys
import types
import zipfile

try:
    import winreg
except ImportError:  # nije Windows
    winreg = None

ARCHIVES = ("base.zip", "core.zip", "simulation.zip")


def game_dir():
    override = os.environ.get("SIMS4_DIR")
    if override:
        return override
    if winreg is not None:
        for root, key in ((winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Maxis\The Sims 4"),
                          (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Maxis\The Sims 4")):
            try:
                with winreg.OpenKey(root, key) as handle:
                    return winreg.QueryValueEx(handle, "Install Dir")[0]
            except OSError:
                continue
    return r"C:\Program Files\EA Games\The Sims 4"


def archives():
    folder = os.path.join(game_dir(), "Data", "Simulation", "Gameplay")
    for name in ARCHIVES:
        path = os.path.join(folder, name)
        if os.path.exists(path):
            yield name, zipfile.ZipFile(path)


def modules():
    """(arhiva, putanja u arhivi, zip) za svaki .pyc."""
    for archive, zf in archives():
        for name in zf.namelist():
            if name.endswith(".pyc"):
                yield archive, name, zf


def load(zf, name):
    data = zf.read(name)
    return marshal.loads(data[16:])  # zaglavlje .pyc u Pythonu 3.7 je 16 bajtova


def walk(code, prefix=""):
    """(puno ime, kod) za svaku funkciju i klasu u modulu."""
    for const in code.co_consts:
        if isinstance(const, types.CodeType):
            name = prefix + const.co_name
            yield name, const
            for item in walk(const, name + "."):
                yield item


def signature(code):
    count = code.co_argcount + code.co_kwonlyargcount
    args = list(code.co_varnames[:count])
    if code.co_flags & 0x04:
        args.append("*" + code.co_varnames[count])
        count += 1
    if code.co_flags & 0x08:
        args.append("**" + code.co_varnames[count])
    return ", ".join(args)


def find_module(word):
    matches = [(a, n, zf) for a, n, zf in modules() if word.replace("\\", "/") in n]
    exact = [m for m in matches if m[1] == word or m[1].endswith("/" + word)]
    return exact or matches


def cmd_find(word):
    for archive, name, _ in modules():
        if word.lower() in name.lower():
            print("%-15s %s" % (archive, name))


def cmd_show(module, wanted=None):
    found = find_module(module)
    if not found:
        print("Nema modula:", module)
        return
    if len(found) > 1 and not wanted:
        for archive, name, _ in found:
            print("%-15s %s" % (archive, name))
        return
    for archive, name, zf in found:
        code = load(zf, name)
        if not wanted:
            print("# %s (%s)" % (name, archive))
            print("  imena na nivou modula:", ", ".join(sorted(set(code.co_names))))
        for full, item in walk(code):
            if "<" in item.co_name and item.co_name != "<lambda>":
                continue
            if wanted and wanted.lower() not in full.lower():
                continue
            print("%s(%s)" % (full, signature(item)))
            if wanted:
                print("    koristi: " + ", ".join(item.co_names))
                texts = [c for c in item.co_consts if isinstance(c, str) and c]
                if texts:
                    print("    tekstovi: " + " | ".join(t[:80] for t in texts[:12]))


def cmd_grep(word):
    """Funkcije koje koriste dato ime (atribut, funkciju, globalnu)."""
    for archive, name, zf in modules():
        try:
            code = load(zf, name)
        except Exception:
            continue
        hits = [full for full, item in walk(code) if word in item.co_names]
        if word in code.co_names:
            hits.insert(0, "<modul>")
        if hits:
            print("%s: %s" % (name, ", ".join(hits[:12]) + (" ..." if len(hits) > 12 else "")))


def cmd_dis(module, wanted):
    """Instrukcije jedne funkcije - kad treba tacno videti sta vraca ili kojim redom zove."""
    import dis

    for archive, name, zf in find_module(module):
        for full, item in walk(load(zf, name)):
            if full.lower().endswith(wanted.lower()):
                print("# %s  %s(%s)" % (name, full, signature(item)))
                dis.dis(item)


def main():
    if len(sys.argv) < 3 or sys.argv[1] not in ("find", "show", "grep", "dis"):
        print(__doc__)
        return 1
    if sys.argv[1] == "find":
        cmd_find(sys.argv[2])
    elif sys.argv[1] == "show":
        cmd_show(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
    elif sys.argv[1] == "dis":
        cmd_dis(sys.argv[2], sys.argv[3])
    else:
        cmd_grep(sys.argv[2])
    return 0


if __name__ == "__main__":
    sys.exit(main())
