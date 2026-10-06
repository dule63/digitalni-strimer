"""Pracenje stanja iz igre: ispis u konzolu kad se nesto bitno promeni.

U M2 bot samo gleda. Stanje stize na svakih ~5 s, a ispisuje se samo kad
se promeni radnja, raspolozenje, brzina igre, neka potreba za 5+ poena,
ili na 30 s - da konzola ostane citljiva.
"""

import json
import time
from datetime import datetime, timezone
from pathlib import Path

from simsbot.lead import SCHEDULE_NOTE_MINUTES, minutes_text
from simsbot.rules import cooking_level
from simsbot.strings import option_text

NEED_LABELS = {
    "hunger": "glad",
    "energy": "energija",
    "fun": "zabava",
    "social": "druzenje",
    "hygiene": "higijena",
    "bladder": "wc",
}
NEED_CHANGE_POINTS = 5
REPRINT_SECONDS = 30.0


def describe(state: dict) -> str:
    """Jedan red: ko, raspolozenje, potrebe, sta radi, vreme i brzina, novac."""
    if not state.get("game_running"):
        return "igra je u meniju ili se ucitava"
    parts = [state.get("name", "?")]
    if state.get("mood"):
        mood, intensity = state["mood"]
        parts.append(f"{mood} {intensity}/3")
    needs = state.get("needs") or {}
    if needs:
        parts.append(" ".join(f"{NEED_LABELS.get(k, k)} {v}" for k, v in needs.items()))
    doing = state.get("doing")
    parts.append("radi: " + (", ".join(doing) if doing else "nista"))
    if state.get("auto"):
        parts.append("sam poceo: " + ", ".join(state["auto"]))
    schedule = _schedule(state)
    if schedule:
        parts.append(schedule)
    if state.get("time"):
        clock, _day = state["time"]
        parts.append(f"{clock} {state.get('speed', '')}".strip())
    if state.get("money") is not None:
        parts.append(f"{state['money']} simoleona")
    if "skills" in state:
        parts.append(f"kuvanje {cooking_level(state)}")
    if state.get("fire"):
        parts.append("POZAR")
    return " | ".join(parts)


def _schedule(state: dict) -> str:
    """'u skoli (jos 2 h 10 min)' ili 'skola za 1 h 35 min' kad je blizu; inace prazno."""
    for job in state.get("jobs") or []:
        what = "skola" if job.get("category") == "School" else "posao"
        if job.get("at_work"):
            left = f" (jos {minutes_text(job['ends_in'])})" if job.get("ends_in") is not None else ""
            return f"u {'skoli' if what == 'skola' else 'poslu'}{left}"
        if job.get("work_time"):
            return f"{what} traje, a Sim nije tamo"
        if job.get("next_in") is not None and job["next_in"] <= SCHEDULE_NOTE_MINUTES:
            return f"{what} za {minutes_text(job['next_in'])}"
    return ""


class StateMonitor:
    def __init__(self, log_dir: Path, strings=None, show_options: bool = True) -> None:
        self.log_dir = log_dir
        self.strings = strings  # GameStrings - pravi tekst prozora igre
        # Kad igra LUMI, lista se trazi stalno - u prozoru bota bi zatrpala njene poteze
        # (cela lista je i dalje u logs/sims-DATUM.jsonl).
        self.show_options = show_options
        self._printed: dict | None = None
        self._printed_at = 0.0
        self._seen_errors: set[str] = set()
        self._option_labels: set[str] = set()
        self._last_dialog_at = None

    def update(self, payload: dict) -> list[str]:
        """Vraca redove za ispis (prazna lista = nista bitno novo)."""
        state = payload.get("state") or {}
        lines = []
        for err in state.get("errors") or []:
            if err not in self._seen_errors:
                self._seen_errors.add(err)
                lines.append(f"GRESKA u modu: {err}")

        new_dialog = False
        dialog = state.get("last_dialog")
        if dialog and dialog.get("at") != self._last_dialog_at:
            new_dialog = True  # u JSONL ide i kad se nista drugo nije promenilo
            self._last_dialog_at = dialog.get("at")
            lines.append(self._dialog_line(dialog))

        options = state.get("options")
        if options is not None and self.show_options:
            labels = {option_text(o, self.strings) for o in options}
            if labels != self._option_labels:
                self._option_labels = labels
                stats = state.get("options_stats") or {}
                shown = ", ".join(sorted(labels)[:12]) + (" ..." if len(labels) > 12 else "")
                timing = f"{stats.get('ms', '?')} ms"
                if stats.get("steps"):
                    timing += f" u {stats['steps']} delova, najduzi {stats.get('max_step_ms')} ms"
                lines.append(f"Moguce radnje: {len(labels)} ({timing}): {shown}")

        if new_dialog or self._should_print(state):
            lines.append(describe(state))
            self._printed = state
            self._printed_at = time.monotonic()
            self._write(payload)
        return lines

    def _dialog_line(self, dialog: dict) -> str:
        source = ", ".join(dialog.get("source") or []) or dialog.get("kind", "?")
        choices = dialog.get("choices", [])
        if self.strings is None:
            return f"PROZOR IGRE ({source}): mod izabrao {dialog.get('chosen')} od {[c['id'] for c in choices]}"
        title = self.strings.get(dialog.get("title")) or source
        texts = {c["id"]: self.strings.get(c.get("text")) or str(c["id"]) for c in choices}
        chosen = texts.get(dialog.get("chosen"), str(dialog.get("chosen")))
        others = " / ".join(t for i, t in texts.items() if i != dialog.get("chosen"))
        return f"PROZOR IGRE \"{title}\": izabrano \"{chosen}\"" + (f" (umesto: {others})" if others else "")

    def _should_print(self, state: dict) -> bool:
        old = self._printed
        if old is None:
            return True
        if time.monotonic() - self._printed_at >= REPRINT_SECONDS:
            return True
        for key in ("game_running", "name", "mood", "doing", "speed"):
            if state.get(key) != old.get(key):
                return True
        old_needs = old.get("needs") or {}
        for key, value in (state.get("needs") or {}).items():
            if abs(value - old_needs.get(key, value)) >= NEED_CHANGE_POINTS:
                return True
        return False

    def _write(self, payload: dict) -> None:
        self.log_dir.mkdir(exist_ok=True)
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        entry = {"ts": datetime.now(timezone.utc).isoformat(), **payload}
        with open(self.log_dir / f"sims-{today}.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
