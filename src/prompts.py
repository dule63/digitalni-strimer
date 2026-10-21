"""Sabloni promptova sa verzijama (fascikla prompts/).

registry.json kaze koji fajl je trenutna verzija svakog sablona. Sablon ima
isti oblik kao persona fajl: iznad reda `---` je opis za ljude, ispod je tekst
sa poljima `$ime` (string.Template). Registar i sabloni se ponovo citaju kad se
promeni vreme izmene, pa se tekst dorajuje dok bot radi - bez restartovanja.
"""

import json
import logging
from pathlib import Path
from string import Template

from config import REPO_ROOT

log = logging.getLogger(__name__)

PROMPTS_DIR = REPO_ROOT / "prompts"
REGISTRY_NAME = "registry.json"
SEPARATOR = "\n---\n"


class PromptError(Exception):
    pass


class PromptLibrary:
    def __init__(self, root: Path = PROMPTS_DIR) -> None:
        self.root = root
        self._registry: dict[str, str] = {}
        self._registry_mtime = 0
        self._templates: dict[Path, tuple[int, Template]] = {}

    def _read(self, path: Path) -> str:
        """Tekst fajla; \\r\\n postaje \\n pa checkout na Windowsu ne menja prompt."""
        try:
            return path.read_text(encoding="utf-8").replace("\r\n", "\n")
        except FileNotFoundError:
            raise PromptError(f"Fajl ne postoji: {path}")

    def _registry_now(self) -> dict[str, str]:
        path = self.root / REGISTRY_NAME
        try:
            mtime = path.stat().st_mtime_ns
        except FileNotFoundError:
            raise PromptError(f"Registar sablona ne postoji: {path}")
        if mtime != self._registry_mtime:
            try:
                registry = json.loads(self._read(path))
            except ValueError as exc:
                raise PromptError(f"{REGISTRY_NAME} nije ispravan JSON: {exc}")
            if not isinstance(registry, dict):
                raise PromptError(f"{REGISTRY_NAME} mora biti objekat {{ime: fajl}}.")
            self._registry = registry
            self._registry_mtime = mtime
            log.info("Registar sablona ucitan (%d sablona).", len(registry))
        return self._registry

    def _template(self, name: str) -> Template:
        registry = self._registry_now()
        if name not in registry:
            raise PromptError(f"Nepoznat sablon '{name}'. Postoje: {', '.join(sorted(registry))}")
        path = self.root / registry[name]
        try:
            mtime = path.stat().st_mtime_ns
        except FileNotFoundError:
            raise PromptError(f"Sablon '{name}': fajl ne postoji: {path}")
        cached = self._templates.get(path)
        if cached is None or cached[0] != mtime:
            raw = self._read(path)
            if SEPARATOR not in raw:
                raise PromptError(f"{path.name} nema liniju '---' koja odvaja opis od teksta.")
            # Sve posle prvog '---' je tekst; iznad je dokumentacija za tebe.
            body = raw.split(SEPARATOR, 1)[1].strip()
            if not body:
                raise PromptError(f"{path.name} nema sadrzaj ispod '---'.")
            cached = (mtime, Template(body))
            self._templates[path] = cached
            log.info("Sablon %s ucitan (%s).", name, path.name)
        return cached[1]

    def render(self, name: str, /, **fields: object) -> str:
        """Tekst sablona sa popunjenim poljima; PromptError ako sablon ili polje ne postoji."""
        template = self._template(name)
        try:
            return template.substitute(fields)
        except KeyError as exc:
            raise PromptError(f"Sablon '{name}': nedostaje polje {exc.args[0]}")
        except ValueError as exc:
            raise PromptError(f"Sablon '{name}': neispravno polje ({exc})")


_library = PromptLibrary()


def render(name: str, /, **fields: object) -> str:
    """render() zajednicke biblioteke (fascikla prompts/ u repou)."""
    return _library.render(name, **fields)
