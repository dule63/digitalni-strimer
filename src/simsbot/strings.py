"""Engleski tekstovi iz same igre (STBL tabele u .package fajlovima).

Mod iz igre vidi samo tehnicka imena ('fridge_Cook_PieMenu_Lunch...') i kljuceve
tekstova (npr. '0xCE5D7622' za naslov prozora). Pravi engleski tekst je u
Data/Client/Strings_ENG_US.package: DBPF paket sa STBL tabelom, zapakovanom
EA-ovom kompresijom RefPack. Ovde se to cita jednom i cuva u cache/.

Provera iz komandne linije:
    .venv\\Scripts\\python.exe src\\simsbot\\strings.py 0xCE5D7622 0x9B22EC55
"""

import gzip
import json
import logging
import re
import struct
import sys
import zlib
from pathlib import Path

log = logging.getLogger(__name__)

STBL_TYPE = 0x220557DA
DEFAULT_GAME_DIR = Path(r"C:\Program Files\EA Games\The Sims 4")
STRINGS_FILE = Path("Data") / "Client" / "Strings_ENG_US.package"
CACHE_VERSION = 2

# Tokeni u tekstovima igre: {0.SimFirstName}, {M0.he}{F0.she}, {1.String}...
_GENDER_PAIR = re.compile(r"\{M(\d+)\.([^}]*)\}\{F\1\.([^}]*)\}")
_TOKEN = re.compile(r"\{[^}]*\}")
_TAG = re.compile(r"<[^>]+>")


def find_game_dir() -> Path:
    """Folder igre iz Windows registra (EA ga upise pri instalaciji)."""
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Maxis\The Sims 4") as key:
            value, _ = winreg.QueryValueEx(key, "Install Dir")
            if value and Path(value).is_dir():
                return Path(value)
    except OSError:
        pass
    return DEFAULT_GAME_DIR


def refpack_decompress(data: bytes) -> bytes:
    """EA RefPack (QFS) - kompresija 0xFFFF u Sims 4 paketima."""
    flags, magic = data[0], data[1]
    if magic != 0xFB:
        raise ValueError("nije RefPack")
    size_bytes = 4 if flags & 0x80 else 3
    pos = 2
    if flags & 0x01:
        pos += size_bytes  # velicina zapakovanog - ne treba nam
    expected = int.from_bytes(data[pos:pos + size_bytes], "big")
    pos += size_bytes

    out = bytearray()
    n = len(data)
    while pos < n:
        b0 = data[pos]
        if b0 < 0x80:
            b1 = data[pos + 1]
            plain, copy = b0 & 0x03, ((b0 & 0x1C) >> 2) + 3
            offset = ((b0 & 0x60) << 3) + b1 + 1
            pos += 2
        elif b0 < 0xC0:
            b1, b2 = data[pos + 1], data[pos + 2]
            plain, copy = (b1 >> 6) & 0x03, (b0 & 0x3F) + 4
            offset = ((b1 & 0x3F) << 8) + b2 + 1
            pos += 3
        elif b0 < 0xE0:
            b1, b2, b3 = data[pos + 1], data[pos + 2], data[pos + 3]
            plain, copy = b0 & 0x03, ((b0 & 0x0C) << 6) + b3 + 5
            offset = ((b0 & 0x10) << 12) + (b1 << 8) + b2 + 1
            pos += 4
        elif b0 < 0xFC:
            plain, copy, offset = ((b0 & 0x1F) << 2) + 4, 0, 0
            pos += 1
        else:  # kraj toka
            plain, copy, offset = b0 & 0x03, 0, 0
            pos += 1
            out += data[pos:pos + plain]
            break
        out += data[pos:pos + plain]
        pos += plain
        if copy:
            start = len(out) - offset
            if offset >= copy:
                out += out[start:start + copy]
            else:  # preklapanje - bajt po bajt
                for i in range(copy):
                    out.append(out[start + i])
    if len(out) != expected:
        log.warning("RefPack: ocekivano %d bajtova, dobijeno %d", expected, len(out))
    return bytes(out)


def _package_entries(path: Path):
    """(tip, grupa, instanca, pozicija, velicina_u_fajlu, velicina, kompresija) za svaki resurs."""
    with open(path, "rb") as fh:
        header = fh.read(96)
        if header[:4] != b"DBPF":
            raise ValueError(f"{path.name} nije DBPF paket")
        count = struct.unpack_from("<I", header, 36)[0]
        index_pos = struct.unpack_from("<Q", header, 64)[0] or struct.unpack_from("<I", header, 40)[0]
        fh.seek(index_pos)
        flags = struct.unpack("<I", fh.read(4))[0]
        const = {}
        for bit, name in ((0, "type"), (1, "group"), (2, "hi")):
            if flags & (1 << bit):
                const[name] = struct.unpack("<I", fh.read(4))[0]
        for _ in range(count):
            fields = {n: const[n] if n in const else struct.unpack("<I", fh.read(4))[0]
                      for n in ("type", "group", "hi")}
            low, offset, file_size, mem_size = struct.unpack("<IIII", fh.read(16))
            compression = 0
            if file_size & 0x80000000:
                compression, _committed = struct.unpack("<HH", fh.read(4))
            yield (fields["type"], fields["group"], (fields["hi"] << 32) | low,
                   offset, file_size & 0x7FFFFFFF, mem_size, compression)


def _read_resource(fh, offset: int, file_size: int, compression: int) -> bytes:
    fh.seek(offset)
    raw = fh.read(file_size)
    if compression == 0x0000:
        return raw
    if compression == 0x5A42:
        return zlib.decompress(raw)
    if compression == 0xFFFF:
        return refpack_decompress(raw)
    raise ValueError(f"nepoznata kompresija 0x{compression:04X}")


def _decode(raw: bytes) -> str:
    """UTF-8; poneki stari tekst ima Windows-1252 apostrof (0x92)."""
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


def parse_stbl(data: bytes) -> dict[int, str]:
    """STBL v5: zaglavlje 21 bajt, pa (kljuc u32, flag u8, duzina u16, UTF-8 tekst)."""
    if data[:4] != b"STBL":
        raise ValueError("nije STBL")
    count = struct.unpack_from("<Q", data, 7)[0]
    pos = 21
    strings = {}
    for _ in range(count):
        key, _flags, length = struct.unpack_from("<IBH", data, pos)
        pos += 7
        strings[key] = _decode(data[pos:pos + length])
        pos += length
    return strings


def read_package_strings(path: Path) -> dict[int, str]:
    strings = {}
    with open(path, "rb") as fh:
        for rtype, _group, _instance, offset, file_size, _mem, compression in _package_entries(path):
            if rtype == STBL_TYPE:
                strings.update(parse_stbl(_read_resource(fh, offset, file_size, compression)))
    return strings


def clean(text: str, sim_name: str | None = None) -> str:
    """Tekst bez tokena igre: {M0.he}{F0.she} -> 'he/she', {0.SimFirstName} -> ime ili 'Sim'."""
    text = _GENDER_PAIR.sub(lambda m: f"{m.group(2)}/{m.group(3)}", text)

    def token(match: re.Match) -> str:
        inner = match.group(0)[1:-1]
        if "SimFirstName" in inner or "SimName" in inner or "SimFullName" in inner:
            return sim_name or "Sim"
        return "…"

    return " ".join(_TAG.sub("", _TOKEN.sub(token, text)).split())


_INDEXED = re.compile(r"\{(\d+)\.[^{}]*\}")


def loc_text(loc: dict | None, strings: "GameStrings | None") -> str | None:
    """Tekst prozora ili reda kako ga mod salje ({"key": "0x...", "tokens": [...]}) -> engleski tekst.

    Delovi (sirov tekst, imena, brojevi) se upisuju na svoja mesta u tekstu iz igre;
    bez teksta iz igre ostaju sami delovi.
    """
    if not loc:
        return None
    tokens = [loc_text(t, strings) if isinstance(t, dict) else str(t) for t in loc.get("tokens") or []]
    template = None
    if loc.get("key") and strings is not None:
        try:
            template = strings.strings.get(int(loc["key"], 16))
        except ValueError:
            template = None
    if template is None:
        return " ".join(t for t in tokens if t) or None

    def fill(match: re.Match) -> str:
        index = int(match.group(1))
        return tokens[index] if index < len(tokens) and tokens[index] else match.group(0)

    return clean(_INDEXED.sub(fill, template)) or None


class GameStrings:
    """Svi engleski tekstovi igre po kljucu. Prvo citanje ~par sekundi, posle iz cache/."""

    def __init__(self, cache_dir: Path, game_dir: Path | None = None) -> None:
        self.cache_path = cache_dir / "strings_en.json.gz"
        self.source = (game_dir or find_game_dir()) / STRINGS_FILE
        self._strings: dict[int, str] | None = None

    def _load(self) -> dict[int, str]:
        stat = self.source.stat()
        stamp = {"version": CACHE_VERSION, "source": str(self.source),
                 "mtime": stat.st_mtime, "size": stat.st_size}
        try:
            with gzip.open(self.cache_path, "rt", encoding="utf-8") as fh:
                cached = json.load(fh)
            if cached.get("stamp") == stamp:
                return {int(k): v for k, v in cached["strings"].items()}
        except (OSError, ValueError, KeyError):
            pass
        strings = read_package_strings(self.source)
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        with gzip.open(self.cache_path, "wt", encoding="utf-8") as fh:
            json.dump({"stamp": stamp, "strings": {str(k): v for k, v in strings.items()}}, fh,
                      ensure_ascii=False)
        log.info("Tekstovi igre procitani: %d (sacuvano u %s).", len(strings), self.cache_path)
        return strings

    @property
    def strings(self) -> dict[int, str]:
        if self._strings is None:
            try:
                self._strings = self._load()
            except (OSError, ValueError) as exc:
                log.warning("Tekstovi igre nisu procitani (%s) - ostaju tehnicka imena.", exc)
                self._strings = {}
        return self._strings

    def get(self, key, sim_name: str | None = None) -> str | None:
        """Tekst za kljuc (int ili '0x...'), bez tokena; None ako ga nema."""
        if key is None:
            return None
        if isinstance(key, str):
            try:
                key = int(key, 16) if key.lower().startswith("0x") else int(key)
            except ValueError:
                return None
        text = self.strings.get(key)
        return clean(text, sim_name) if text else None


def _tag(technical_object: str) -> str:
    """Oznaka iz moda na kraju imena predmeta, npr. 'Food Cereal (spoiled)' -> ' (spoiled)'."""
    if technical_object.endswith(")") and " (" in technical_object:
        return " (" + technical_object.rsplit(" (", 1)[1]
    return ""


def _social_text(option: dict, strings: "GameStrings | None", sim_name: str | None) -> str | None:
    """Korak C: radnja na drugom Simu 'Chat (David, Friendly)', na sebi 'Daydream (self)', telefon 'Phone: Chat'."""
    target, source = option.get("target"), option.get("source")
    if target not in ("other", "self") and source != "phone":
        return None
    action = (_readable(strings.get(option.get("name_key"), sim_name)) if strings is not None else None) \
        or option.get("action", "?")
    if source == "phone":
        return f"Phone: {action}"
    if target == "self":
        return f"{action} (self)"
    who = (option.get("object") or "someone").split()[0]
    kind = option.get("social_kind")
    return f"{action} ({who}, {kind.title()})" if kind else f"{action} ({who})"


_SERVINGS_RE = re.compile(r"\b(\d+)Servings?\b")


def serving_label(action: str) -> str | None:
    """'... Dinner 1Serving ...' -> 'for one', '... 8Servings ...' -> 'group meal', inace None.

    Proba 27.11: obe porcije su imale isto ime u listi, pa je grupna ispadala kao duplikat.
    """
    found = _SERVINGS_RE.search(action or "")
    if found is None:
        return None
    return "for one" if found.group(1) == "1" else "group meal"


def option_text(option: dict, strings: "GameStrings | None", sim_name: str | None = None) -> str:
    """'Grab a Snack: Chips (Fridgerator Classic)' - ili tehnicko ime ako teksta nema."""
    social = _social_text(option, strings, sim_name)
    if social is not None:
        return social
    technical = f"{option.get('action', '?')} ({option.get('object', '?')})"
    if strings is None:
        return technical
    action = _readable(strings.get(option.get("name_key"), sim_name))
    if not action:
        return technical
    choice = _readable(strings.get(option.get("choice_key"), sim_name))
    if choice and choice.lower() not in action.lower():
        action = f"{action}: {choice}"
    serving = serving_label(option.get("action", ""))
    if serving:
        action = f"{action}, {serving}"
    # Ime hrane je samo token ('{0.String}' -> '…'): igra ga popuni receptom, mi ne.
    obj = _readable(strings.get(option.get("object_key"), sim_name))
    if not obj:
        return f"{action} ({option.get('object', '?')})"
    # Kataloska imena su cesto samo brend ('The Ambassador' je WC solja) - uz njih ide vrsta predmeta.
    kind = object_kind(option.get("object", ""))
    if kind and kind not in obj.lower():
        obj = f"{obj}, {kind}"
    return f"{action} ({obj}{_tag(option.get('object', ''))})"


# Prva rec tehnickog imena je vrsta predmeta ('toiletC 02' -> 'toilet'); ove ne govore nista.
_NO_KIND = {"food", "drink", "object", "generic", "ingredient", "frying", "gardening", "puddle", "sim", "sit", "inviseractable"}


def object_kind(technical_object: str) -> str:
    """'toiletC 02' -> 'toilet', 'ShowerSC1x1 01' -> 'shower', 'tvSurfaceLOW1x1 01' -> 'tv'."""
    match = re.match(r"[A-Za-z]?[a-z]+", technical_object or "")
    kind = match.group(0).lower() if match else ""
    return "" if kind in _NO_KIND or len(kind) < 2 else kind


def _readable(text: str | None) -> str | None:
    """Tekst koji ima bar jedno slovo - ne samo '…' od tokena - i nije oznaka za programere.

    Proba 2026-11-24: bara u igri ima ime '** DEBUG **', pa je brisanje bare izgledalo kao 'Mop (** DEBUG **)'.
    """
    if not text or "DEBUG" in text.upper():
        return None
    return text if re.search(r"[^\W\d_]", text) else None


if __name__ == "__main__":
    import time

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from config import REPO_ROOT

    started = time.perf_counter()
    game = GameStrings(REPO_ROOT / "cache")
    print(f"{len(game.strings)} tekstova ({time.perf_counter() - started:.1f} s)")
    for arg in sys.argv[1:]:
        print(f"{arg}: {game.get(arg)!r}")
