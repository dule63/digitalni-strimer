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
