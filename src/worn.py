"""Izlizane reci: fora koja se vrti u krug ('tilapia' u 15 od 26 sala, proba nove persone 1.12.)."""

import re
from collections import Counter
from collections.abc import Iterable

WORN_LINES = 8    # gleda se toliko poslednjih recenica
WORN_TIMES = 3    # rec u bar toliko njih je izlizana
# Obicne reci bez kojih se ne moze.
COMMON = frozenset("""about again already always another because before being could every everyone first going gonna
house little never nobody really right should someone something still that's their there these they're thing think this
those today tonight until where which while whole would you're your with from have that been just like into what when
over then than them were will more most only even very good time""".split())


def worn_words(lines: Iterable[str], names: Iterable[str] = ()) -> list[str]:
    """Reci (4+ slova) koje su u bar WORN_TIMES od poslednjih WORN_LINES recenica; imena ljudi se ne broje."""
    skip = COMMON | {part.lower() for name in names for part in name.split()}
    counts: Counter[str] = Counter()
    for line in list(lines)[-WORN_LINES:]:
        found = {re.sub(r"'s$", "", w) for w in re.findall(r"[a-z][a-z']{3,}", line.lower().replace("\u2019", "'"))}
        counts.update(found - skip)
    return sorted(word for word, n in counts.items() if n >= WORN_TIMES)

# Fraze (strim 3.12.: "crime scene" 6x, "like it owes him money" 6x kroz 2 h - reci od 8 recenica to ne vide).
PHRASE_LINES = 60   # gleda se toliko poslednjih izgovorenih recenica
PHRASE_TIMES = 2    # fraza u bar toliko njih je izlizana
PHRASE_MAX = 12     # najvise toliko fraza ide LUMI
OPENER_LINES = 10   # prva rec: gleda se toliko poslednjih recenica
OPENER_TIMES = 2    # ("Ha," u 15 odgovora; proba 4.12.: po 2 od 10, pa pravilo sa 3 nije nikad okinulo)
STOP = frozenset("the a an and of to in on is it i you he she at for with my his her".split())


def _tokens(line: str) -> list[str]:
    return [re.sub(r"'s$", "", w) for w in re.findall(r"[a-z][a-z']*", line.lower().replace("\u2019", "'"))]


def worn_phrases(lines: Iterable[str], names: Iterable[str] = ()) -> list[str]:
    """Fraze od 2-3 reci iz bar PHRASE_TIMES od poslednjih PHRASE_LINES recenica; duze pre kracih.

    Ne broje se fraze samo od obicnih reci, fraze koje pocinju ili se zavrsavaju malom recju (the, a, and...)
    ni fraze sa imenima. Fraza od dve reci koja je deo izlizane fraze od tri se ne vraca.
    """
    skip = {part.lower() for name in names for part in name.split()}
    plain = COMMON | STOP
    counts: Counter[str] = Counter()
    for line in list(lines)[-PHRASE_LINES:]:
        words = _tokens(line)
        found = set()
        for size in (2, 3):
            for i in range(len(words) - size + 1):
                gram = words[i:i + size]
                if gram[0] in STOP or gram[-1] in STOP or all(w in plain for w in gram) or any(w in skip for w in gram):
                    continue
                found.add(" ".join(gram))
        counts.update(found)
    worn = [g for g, n in counts.items() if n >= PHRASE_TIMES]
    threes = [g for g in worn if g.count(" ") == 2]
    worn = [g for g in worn if g.count(" ") == 2 or not any(f" {g} " in f" {t} " for t in threes)]
    worn.sort(key=lambda g: (-g.count(" "), -counts[g], g))
    return worn[:PHRASE_MAX]


def worn_openers(lines: Iterable[str]) -> list[str]:
    """Prva rec koja pocinje bar OPENER_TIMES od poslednjih OPENER_LINES recenica."""
    counts: Counter[str] = Counter()
    for line in list(lines)[-OPENER_LINES:]:
        first = re.match(r"[A-Za-z][A-Za-z'\u2019]*", line.strip())
        if first:
            counts[first.group(0)] += 1
    return sorted(word for word, n in counts.items() if n >= OPENER_TIMES)


def has_worn_phrase(text: str, phrases: Iterable[str]) -> bool:
    """Tekst sadrzi neku od izlizanih fraza (cele reci)."""
    joined = " " + " ".join(_tokens(text)) + " "
    return any(f" {phrase} " in joined for phrase in phrases)
