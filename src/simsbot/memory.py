"""Sta LUMI pamti o zivotu Sima izmedju dva pokretanja bota (korak C): svoj krevet i ciljevi.

Fajl je cache/lumi_life.json. Upis ide preko .tmp i os.replace (kao ClickMemory u hands/pie.py); pokvaren fajl se
sacuva kao .bad i pocinje se prazno.
"""

import json
import logging
import os
import shutil
from pathlib import Path

log = logging.getLogger(__name__)


class LifeMemory:
    def __init__(self, path: Path | None) -> None:
        self.path = Path(path) if path is not None else None
        self.own_bed: str | None = None
        self.goals: list[dict] = []
        self.goals_day: int | None = None
        self.milestone: str | None = None   # etapa aspiracije kad su ciljevi izabrani (promena = nov izbor)
        self._load()

    def _load(self) -> None:
        if self.path is None or not self.path.exists():
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("nije recnik")
            own_bed = data.get("own_bed")
            self.own_bed = str(own_bed) if own_bed is not None else None
            self.goals = [g for g in data.get("goals") or [] if isinstance(g, dict) and g.get("text")]
            day = data.get("goals_day")
            self.goals_day = int(day) if day is not None else None
            milestone = data.get("milestone")
            self.milestone = str(milestone) if milestone is not None else None
        except (ValueError, OSError, TypeError) as exc:
            log.warning("Memorija zivota (%s) je pokvarena (%r) - pocinje prazno.", self.path.name, exc)
            self.own_bed, self.goals, self.goals_day = None, [], None
            try:
                shutil.copyfile(self.path, self.path.with_name(self.path.name + ".bad"))
            except OSError:
                pass

    def save(self) -> None:
        if self.path is None:
            return
        data = {"own_bed": self.own_bed, "goals": self.goals, "goals_day": self.goals_day,
                "milestone": self.milestone}
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temp = self.path.with_name(self.path.name + ".tmp")
            temp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
            os.replace(temp, self.path)
        except OSError:
            log.exception("Memorija zivota nije upisana (%s).", self.path)
