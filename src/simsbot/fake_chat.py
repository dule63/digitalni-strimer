"""Lazni chat za probe (sims_bot.py --fake-chat FAJL): snimljene poruke idu kroz isti put kao Twitch.

Fajl je JSONL sa poljima user_name, text i ts (kao tests/sample-chat.jsonl ili logs/chat-*.jsonl).
Pauza izmedju poruka je razlika ts-ova, svedena na opseg gaps, pa se fajl vrti ukrug.
"""

import asyncio
import json
import logging
from datetime import datetime
from pathlib import Path

log = logging.getLogger(__name__)


def fake_event(user: str, text: str, n: int) -> dict:
    """Dogadjaj kao channel.chat.message sa Twitcha, sa svim poljima koja cita main.record_message."""
    return {"message_id": f"fake-{n}", "chatter_user_id": f"fake-{user.lower()}", "chatter_user_login": user.lower(),
            "chatter_user_name": user, "message": {"text": text}, "message_type": "text", "badges": []}


def _load(path: Path) -> list[dict]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        row = json.loads(line)
        if row.get("user_name") and row.get("text"):
            rows.append(row)
    return rows


def _gap(before: dict, after: dict, gaps: tuple[float, float]) -> float:
    try:
        seconds = (datetime.fromisoformat(after["ts"]) - datetime.fromisoformat(before["ts"])).total_seconds()
    except (KeyError, ValueError):
        seconds = gaps[0]
    return min(max(seconds, gaps[0]), gaps[1])


async def play_fake_chat(path: Path, pipeline, gaps: tuple[float, float] = (8.0, 40.0), sleep=asyncio.sleep,
                         forever: bool = True) -> None:
    rows = _load(Path(path))
    if not rows:
        log.warning("Lazni chat: u %s nema poruka.", path)
        return
    log.info("Lazni chat: %d poruka iz %s%s.", len(rows), path, " (ukrug)" if forever else "")
    n = 0
    while True:
        previous = None
        for row in rows:
            if previous is not None:
                await sleep(_gap(previous, row, gaps))
            n += 1
            await pipeline.dispatch("channel.chat.message", fake_event(row["user_name"], row["text"], n))
            previous = row
        if not forever:
            return
        await sleep(gaps[1])
