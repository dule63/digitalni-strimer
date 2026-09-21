"""Dogadjaji na strimu - follow, sub, raid - i red u kome cekaju na reakciju.

Twitch ih salje kao zasebne EventSub tipove. Ovde se svaki pretvara u kratak
opis na engleskom koji LUMI dobija uz chat, npr. "ana just followed".
"""

import time
from dataclasses import dataclass

import safety

FOLLOW_SCOPE = "moderator:read:followers"
SUBS_SCOPE = "channel:read:subscriptions"

# Raid je najveci trenutak na strimu, follow najmanji.
PRIORITY = {"raid": 4, "gift": 3, "sub": 2, "resub": 2, "follow": 1}

# Reakcija na dogadjaj od pre dva minuta vise nema smisla.
MAX_AGE_SECONDS = 120.0
# Kad stigne vise follow-ova odjednom, LUMI imenuje najvise ovoliko.
MAX_FOLLOW_NAMES = 3


@dataclass
class StreamEvent:
    kind: str           # follow, sub, resub, gift, raid
    user_id: str
    user: str           # ime za izgovor; prazno kad je anonimno
    detail: str         # opis za LUMI
    received_at: float


def subscriptions(broadcaster_id: str, user_id: str) -> list[tuple[str, str, dict, str | None]]:
    """EventSub pretplate za dogadjaje: (tip, verzija, uslov, potreban scope)."""
    channel = {"broadcaster_user_id": broadcaster_id}
    return [
        ("channel.follow", "2",
         {"broadcaster_user_id": broadcaster_id, "moderator_user_id": user_id}, FOLLOW_SCOPE),
        ("channel.subscribe", "1", channel, SUBS_SCOPE),
        ("channel.subscription.message", "1", channel, SUBS_SCOPE),
        ("channel.subscription.gift", "1", channel, SUBS_SCOPE),
        ("channel.raid", "1", {"to_broadcaster_user_id": broadcaster_id}, None),
    ]


def _tier(event: dict) -> str:
    tier = str(event.get("tier") or "1000")
    return "" if tier == "1000" else f" at tier {tier[0]}"


def parse(sub_type: str, event: dict) -> StreamEvent | None:
    """Pretvara Twitch dogadjaj u StreamEvent. None = nema na sta da se reaguje."""
    now = time.monotonic()
    user_id = event.get("user_id") or ""
    user = event.get("user_name") or event.get("user_login") or ""

    if sub_type == "channel.follow":
        return StreamEvent("follow", user_id, user, f"{user} just followed the channel.", now)

    if sub_type == "channel.subscribe":
        # Pokloni stizu i kao channel.subscription.gift - tamo se reaguje jednom.
        if event.get("is_gift"):
            return None
        return StreamEvent("sub", user_id, user, f"{user} just subscribed{_tier(event)}.", now)

    if sub_type == "channel.subscription.message":
        months = event.get("cumulative_months") or 0
        detail = f"{user} resubscribed{_tier(event)}"
        detail += f", {months} months in total." if months > 1 else "."
        text = ((event.get("message") or {}).get("text") or "").strip()
        # Poruka uz resub je tekst gledaoca, isti filter kao za chat.
        if text and safety.allow_incoming(text)[0]:
            detail += f' Their resub message: "{text}"'
        return StreamEvent("resub", user_id, user, detail, now)

    if sub_type == "channel.subscription.gift":
        total = event.get("total") or 1
        subs = "a sub" if total == 1 else f"{total} subs"
        if event.get("is_anonymous") or not user:
            return StreamEvent("gift", "", "", f"An anonymous viewer just gifted {subs} to chat.", now)
        return StreamEvent("gift", user_id, user, f"{user} just gifted {subs} to chat.", now)

    if sub_type == "channel.raid":
        raider = event.get("from_broadcaster_user_name") or event.get("from_broadcaster_user_login") or ""
        viewers = event.get("viewers") or 0
        people = "1 viewer" if viewers == 1 else f"{viewers} viewers"
        return StreamEvent(
            "raid",
            event.get("from_broadcaster_user_id") or "",
            raider,
            f"{raider} just raided the stream with {people}. The raiders are new "
            "here and don't know you yet.",
            now,
        )

    return None


def _join_names(names: list[str]) -> str:
    if len(names) == 1:
        return names[0]
    return ", ".join(names[:-1]) + " and " + names[-1]


class EventQueue:
    """Dogadjaji koji cekaju da LUMI zavrsi ono sto trenutno prica."""

    def __init__(self) -> None:
        self._pending: list[StreamEvent] = []
        # Follow/unfollow spam: jednom gledaocu se zahvaljuje jednom po strimu.
        self._followed: set[str] = set()

    def add(self, event: StreamEvent) -> bool:
        """False ako je dogadjaj ponovljen i ne treba mu reakcija."""
        if event.kind == "follow":
            key = event.user_id or event.user.lower()
            if key in self._followed:
                return False
            self._followed.add(key)
        self._pending.append(event)
        return True

    def pending(self) -> bool:
        now = time.monotonic()
        self._pending = [e for e in self._pending if now - e.received_at <= MAX_AGE_SECONDS]
        return bool(self._pending)

    def take(self) -> tuple[str, list[StreamEvent]] | None:
        """Sledeci opis za reakciju. Svi follow-ovi koji cekaju idu zajedno."""
        if not self.pending():
            return None

        top = max(self._pending, key=lambda e: PRIORITY.get(e.kind, 0))
        if top.kind != "follow":
            self._pending.remove(top)
            return top.detail, [top]

        follows = [e for e in self._pending if e.kind == "follow"]
        self._pending = [e for e in self._pending if e.kind != "follow"]
        if len(follows) == 1:
            return follows[0].detail, follows

        names = [e.user for e in follows[:MAX_FOLLOW_NAMES]]
        rest = len(follows) - len(names)
        if rest:
            names.append(f"{rest} more" if rest > 1 else "one more person")
        return f"{_join_names(names)} just followed the channel.", follows
