"""Sta se ne izgovara naglas: recenice koje citaju brojke iz igre (potrebe, prijateljstvo, vestine, nivoi, procenti).

Proba 2.12.: "a 83 friendship score", "Cooking skill ten" - zvuci kao citanje tabele. Sat i novac ostaju
("Bed at 11 with 500 simoleons"). Vazi za svaki izgovoren red: igra (simsbot/lumi.tidy_say) i chat/tisina (brain).
"""

import re

_STAT_WORDS = {"hunger", "food", "bladder", "energy", "fun", "social", "hygiene",
               "friendship", "romance", "relationship", "relationships", "score", "skill", "skills", "level"}
# Vestine (proba 3.12.: "Charisma 1, Homestyle Cooking 1", "Homestyle Cooking at 2"): to su i obicne reci
# ("cooking for two"), pa vaze samo sa cifrom do SKILL_REACH reci.
_SKILL_WORDS = {"charisma", "cooking", "homestyle", "gourmet", "logic", "fitness", "comedy", "gaming", "painting",
                "writing", "programming", "handiness", "gardening", "mischief", "guitar", "piano", "violin",
                "rocket", "mixology", "photography", "baking", "dancing", "singing", "wellness", "fishing",
                "herbalism", "creativity", "mental", "motor", "imagination"}
_NUMBER_WORDS = {"zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven",
                 "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen",
                 "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety", "hundred",
                 "quarter", "half", "third"}
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
# Deo recenice do zareza: "Dinner for 2, cooking like a pro" - broj i vestina nisu u istom delu.
_CLAUSE_END = re.compile(r"[,;:–—]")
_TOKEN = re.compile(r"\d+(?:[.,]\d+)?%?|[a-z]+(?:'[a-z]+)?")
# Stat pa broj: izmedju smeju da stoje samo ove reci, najvise STAT_GAP ("Fun is at two", "Bladder's at a quarter",
# "Cooking skill ten"). Pregled 3.12.: blizina u bilo kom redu je brisala i "We had fun for two hours".
_LINK_WORDS = {"is", "are", "was", "at", "a", "of", "only", "just", "now", "still", "down", "to", "sitting", "on"}
STAT_GAP = 3
# Cifra pa stat ("a 83 friendship score", "at 98 on the relationships panel"); samo cifra - broj recima ispred
# je obican govor ("half the fun", "two fun nerds").
_BEFORE_WORDS = {"on", "the", "in", "of", "a", "her", "his", "their"}
# Reci koje persona zabranjuje za potrebe (persona/sims.md): samo odmah uz potrebu ("energy is in the basement"),
# ne "That was fun, Robin screaming at the toaster".
_NEED_CLICHE = re.compile(r"\b(?:hunger|food|bladder|energy|fun|social|hygiene)(?:'s| is| are)? (?:\w+ ){0,2}?"
                          r"(?:in the basement|through the floor|screaming|begging)\b", re.I)
# Zabranjen oblik "problem, so action" (persona/sims.md): proba 2.12. "Fun is at zero, so Ervin's pulling out the
# phone", "Robin was rude, so Ervin is making a salad" - razlog je cesto izmisljen ili brojka. Ostaje samo radnja.
_SO_CLAUSE = re.compile(r"^([^,.!?]{3,70}), so (\S.*)$", re.S)
SO_REST_MIN_WORDS = 4


def _is_number(token: str) -> bool:
    return token[0].isdigit() or token in _NUMBER_WORDS


def _clause_reads_stat(clause: str) -> bool:
    tokens = [t[:-2] if t.endswith("'s") else t for t in _TOKEN.findall(clause.lower())]
    stat = [t in _STAT_WORDS or t in _SKILL_WORDS for t in tokens]
    for i, token in enumerate(tokens):
        if token[0].isdigit() and token.endswith("%"):
            return True
        if not stat[i]:
            continue
        # stat ... broj ("one" samo odmah posle: "level one", a ne "fun is one big mess")
        for j in range(i + 1, min(len(tokens), i + STAT_GAP + 2)):
            if _is_number(tokens[j]) and (tokens[j] != "one" or j == i + 1):
                return True
            if tokens[j] not in _LINK_WORDS:
                break
        # cifra ... stat
        for j in range(i - 1, max(-1, i - STAT_GAP - 2), -1):
            if tokens[j][0].isdigit():
                return True
            if tokens[j] not in _BEFORE_WORDS:
                break
    return False


def _reads_stat(sentence: str) -> bool:
    if _NEED_CLICHE.search(sentence):
        return True
    return any(_clause_reads_stat(clause) for clause in _CLAUSE_END.split(sentence))


_FILLER_OPENERS = ("right", "alright", "all right", "okay", "ok", "so", "well")


def drop_opener(text: str) -> str:
    """Bez postapalice na pocetku ("Right, ...", "Okay. ..."); proba 3.12.: 8 recenica u tisini pocinje sa "Right,"."""
    text = (text or "").strip()
    changed = True
    while changed:
        changed = False
        lowered = text.lower()
        for opener in _FILLER_OPENERS:
            for mark in (", ", ". ", "! "):
                if lowered.startswith(opener + mark):
                    text = text[len(opener) + len(mark):]
                    text = text[:1].upper() + text[1:]
                    changed = True
                    break
            if changed:
                break
    return text


def drop_reason(text: str) -> str:
    """Prva recenica oblika "<razlog>, so <radnja>" ostaje samo "<Radnja>" (ako radnja ima bar SO_REST_MIN_WORDS reci)."""
    text = (text or "").strip()
    match = _SO_CLAUSE.match(text)
    if match is None:
        return text
    rest = match.group(2)
    first = _SENTENCE_END.split(rest, 1)[0]
    # "Robin left, so that is the end" - "so that" nije "razlog, so radnja" (pregled 3.12.: ostajalo je "Is the end").
    if rest.lower().startswith("that ") or len(first.split()) < SO_REST_MIN_WORDS:
        return text
    return rest[:1].upper() + rest[1:]


def drop_numbers(text: str) -> str:
    """Izbacuje svaku recenicu koja cita stat; ostale ostaju kakve jesu. "" ako ne ostane nista."""
    sentences = [part for part in _SENTENCE_END.split((text or "").strip()) if part]
    return " ".join(part for part in sentences if not _reads_stat(part))
