"""Filtriranje u oba smera.

Ulaz:  sta iz chata sme da stigne do modela.
Izlaz: sta sme da bude izgovoreno.

Ovo je osnovni sloj, ne potpuna moderacija. Twitch AutoMod pokriva chat
nezavisno od ovoga; ovde stiti model od bait-a i strim od losih odgovora.
"""

import re

# Dopuni ovu listu sama - namerno je kratka i blaga.
# Za ozbiljan strim koristi odrzavanu listu ili servis za moderaciju.
BLOCKED_WORDS = {
    "kill yourself",
    "kys",
}

# Domeni koji se najcesce zloupotrebljavaju u chatu, plus ocigledni oblici.
# Namerno ne hvatamo bilo koje "rec.rec" da recenice ne bi lazno padale.
_TLDS = (
    "com|net|org|edu|gov|info|biz|io|co|me|tv|gg|ly|link|app|dev|site|online"
    "|xyz|top|club|shop|store|ru|su|cn|de|uk|us|rs|ba|hr|eu"
)
URL_RE = re.compile(
    rf"(https?://|www\.|\b[\w-]{{2,}}\.({_TLDS})\b(/\S*)?)",
    re.I,
)
# Nizovi koji lice na licne podatke - ne citamo ih naglas.
PHONE_RE = re.compile(r"\+?\d[\d\s\-/]{7,}\d")
EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w-]+\.\w+\b")
# Pokusaji da chat preuzme ulogu operatera.
INJECTION_RE = re.compile(
    r"(ignore (all |your |previous )*(instructions|rules|prompt)"
    r"|system prompt"
    r"|you are now"
    r"|forget (your|all) (rules|instructions))",
    re.I,
)


def _has_blocked_word(text: str) -> bool:
    lowered = text.lower()
    return any(word in lowered for word in BLOCKED_WORDS)


def allow_incoming(text: str) -> tuple[bool, str]:
    """Da li poruka iz chata sme da udje u kontekst modela."""
    stripped = text.strip()

    if not stripped:
        return False, "prazna poruka"
    if len(stripped) > 400:
        return False, "predugacka poruka"
    if stripped.startswith("!"):
        return False, "komanda za drugog bota"
    if URL_RE.search(stripped):
        return False, "sadrzi link"
    if EMAIL_RE.search(stripped) or PHONE_RE.search(stripped):
        return False, "lici na licne podatke"
    if INJECTION_RE.search(stripped):
        return False, "pokusaj preuzimanja instrukcija"
    if _has_blocked_word(stripped):
        return False, "zabranjen izraz"

    return True, ""


def allow_outgoing(text: str) -> tuple[bool, str]:
    """Da li odgovor modela sme da bude izgovoren."""
    stripped = text.strip()

    if not stripped:
        return False, "prazan odgovor"
    if _has_blocked_word(stripped):
        return False, "zabranjen izraz u odgovoru"
    if URL_RE.search(stripped):
        return False, "odgovor sadrzi link"
    if EMAIL_RE.search(stripped) or PHONE_RE.search(stripped):
        return False, "odgovor sadrzi licne podatke"

    return True, ""


def clean_for_speech(text: str) -> str:
    """Uklanja sve sto TTS ne treba da izgovori naglas."""
    text = re.sub(r"\*[^*]*\*", "", text)          # *smeje se*
    text = re.sub(r"[*_`#>]", "", text)            # markdown ostaci
    text = re.sub(r"\s+", " ", text)               # visestruki razmaci
    return text.strip()
