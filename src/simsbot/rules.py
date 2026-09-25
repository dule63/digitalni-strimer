"""Pravila: gladan jede, umoran spava, racuni se placaju...

U M3 su pravila birala sve; od M4 bira LUMI (lumi.py), a pravila ostaju
sigurnosna mreza za ono sto ne sme da zavisi od nje. Bot bira samo iz liste
koju je poslala igra.
"""

import random
import re
import time

# Potreba ispod ovoga je hitna (0 = prazno, 100 = puno).
URGENT_BELOW = 45
# Ako je Sim besposlen ovoliko, a nista nije hitno - nadje mu zabavu.
IDLE_FUN_AFTER_SECONDS = 20.0
# Koliko se ceka da igra potvrdi zadatu radnju.
CONFIRM_TIMEOUT_SECONDS = 15.0
# Posle zadate radnje Sim dobija vremena da krene, pre nove odluke.
AFTER_ACTION_SECONDS = 10.0
# Noc po vremenu u igri: tada se spava; danju samo dremka.
NIGHT_FROM_HOUR, NIGHT_TO_HOUR = 21, 6
# Danju pravo spavanje samo kad je energija skoro na nuli.
DAY_SLEEP_BELOW = 20
# Budjenje: energija puna, pa dan ili neka druga potreba hitna.
WAKE_ENERGY_FROM = 95
WAKE_OTHER_NEED_BELOW = 20

# Za svaku potrebu: grupe reci, redom po zeljenosti. Radnja odgovara grupi
# kad ima SVE njene reci kao cele reci - "seating" nije "eat".
NEED_KEYWORDS = {
    "bladder": [("toilet", "use")],
    # Prvo hrana koja je vec napravljena (tanjir na stolu), pa tek nova.
    "hunger": [("consume", "food"), ("snack",), ("quick", "meal"), ("meal",), ("serving",), ("eat",)],
    "energy": [("sleep",), ("nap",)],  # danju se menja u dremku - vidi _need_groups
    "hygiene": [("shower",), ("bath",), ("bathe",), ("wash", "hands")],
    "fun": [("watch",), ("play",), ("dance",), ("listen",), ("read",), ("browse",)],
    "social": [("call",), ("chat",)],
}
FUN_KEYWORDS = NEED_KEYWORDS["fun"]
# Jako gladan -> pravi obrok za jednu osobu (kuvanje), a ne jos jedna uzina.
# "1Serving" daje rec "serving"; porcija za 8 ("8Servings") daje "servings" i ne bira se.
MEAL_BELOW = 30
MEAL_KEYWORDS = [("consume", "food"), ("cook", "serving"), ("quick", "meal"), ("eat",)]
# Radnje oko predmeta, a ne za Sima - ne zadovoljavaju nijednu potrebu.
CHORE_WORDS = {"clean", "repair", "replace", "upgrade", "unclog", "tinker", "examine", "buy", "sell", "move"}


# Sim samo stoji, sedi ili drzi nesto - to je besposlica.
IDLE_WORDS = {"sim", "stand", "seating", "sit", "carry", "hold", "holdobject", "object"}
# Stavke reda koje ne znace posao: pasivni deo trenutne radnje ('stand Passive',
# 'watch-passive'), 'Idle ...', kratke reakcije i animacije nelagodnosti.
QUEUE_IDLE_WORDS = {"passive", "idle", "reaction", "distress", "failure", "mixer"}
# Radnje koje se ne prekidaju zbog druge potrebe (spavanje ima svoje budjenje).
ESSENTIAL_WORDS = {
    "sleep", "nap", "snack", "eat", "meal", "cook", "toilet", "shower", "bath",
    "work", "career", "school", "homework", "travel",
}
# Potrebe zbog kojih sme da se prekine zabava (TV, knjiga...), i od kog praga.
PHYSICAL_NEEDS = ("hunger", "bladder", "energy", "hygiene")
INTERRUPT_BELOW = 35
# Ispod ovoga telesna potreba je kriticna - resava se pre svega ostalog.
CRITICAL_BELOW = 20
# Kucni poslovi bez kojih igra propada, uvek pre LUMI-ja: neplaceni racuni ->
# igra iskljuci struju, pa vodu; pokvaren vodovod -> nema kupanja ni WC-a.
BILLS_GROUP = ("pay", "bills")
BILLS_BLOCK_SECONDS = 600.0  # najvise jednom u 10 min, i ako opcija ostane u listi
# Popravlja se samo vodovod - popravka elektronike sa niskom vestinom moze
# da ubije Sima strujom.
PLUMBING_WORDS = {"shower", "bath", "bathtub", "tub", "toilet", "sink"}
# Ista radnja se ne bira ponovo ovoliko dugo - i ako je igra prihvati, Sim
# mozda jos nije krenuo, a ponavljanje samo puni red.
REPEAT_BLOCK_SECONDS = 45.0


def is_plumbing_repair(option: dict) -> bool:
    found = _words(option)
    return "repair" in found and "hire" not in found and bool(found & PLUMBING_WORDS)


def is_spoiled_meal(option: dict) -> bool:
    """Jelo sa pokvarenog tanjira (mod ga oznaci 'Food X (spoiled)') - Simu pozli."""
    return {"consume", "spoiled"} <= _words(option)


def is_risky(option: dict) -> bool:
    """Moze da naskodi Simu: popravka elektronike (struja) ili pokvarena hrana (mucnina)."""
    found = _words(option)
    if is_spoiled_meal(option):
        return True
    return bool(found & {"repair", "upgrade", "tinker"}) and not is_plumbing_repair(option)


def housekeeping(options: list[dict], recent: dict[str, float], now: float) -> tuple[dict | None, str]:
    """Racuni, pa popravka vodovoda - ako postoje u listi."""
    for option in options:
        if all(w in words(option.get("action", "")) for w in BILLS_GROUP):
            if now - recent.get(repeat_key(option), float("-inf")) >= BILLS_BLOCK_SECONDS:
                return option, "racuni cekaju (inace igra iskljuci struju i vodu)"
    for option in options:
        if is_plumbing_repair(option):
            return option, f"pokvaren vodovod: {option['object']}"
    return None, ""


def is_idle(doing: list[str] | None, queue: list[str] | None = None) -> bool:
    """Sim stoji ili sedi i ne radi nista - i nista ga ne ceka u redu.

    Izmedju dva koraka (uzme tanjir, pa krene da jede) Sim na trenutak samo
    stoji; tada je sledeci korak vec u redu, pa Sim nije slobodan.
    """
    return all(words(action) <= IDLE_WORDS for action in doing or []) and not queue_busy(queue)


def queue_busy(queue: list[str] | None) -> bool:
    """U redu ceka prava radnja (ne pasivni deo trenutne, stajanje ili kratka reakcija)."""
    for item in queue or []:
        found = words(item)
        if found & QUEUE_IDLE_WORDS or found <= IDLE_WORDS:
            continue
        return True
    return False


def is_interruptible(doing: list[str] | None, queue: list[str] | None = None) -> bool:
    """Sim se zabavlja (TV, knjiga...) - to sme da se prekine zbog hitne potrebe.

    Ni ono sto ceka u redu ne sme biti vazno (npr. 'Food Eat Active' - krece da jede).
    """
    return not any(words(action) & ESSENTIAL_WORDS for action in (doing or []) + (queue or []))


def words(text: str) -> set[str]:
    """'fridge GrabSnack PieMenu' -> {'fridge', 'grab', 'snack', 'pie', 'menu'}."""
    return {w.lower() for w in re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])|\d+", text)}


def _words(option: dict) -> set[str]:
    return words(option.get("action", "") + " " + option.get("object", ""))


def _matches(option: dict, group: tuple[str, ...]) -> bool:
    found = _words(option)
    if found & CHORE_WORDS or is_spoiled_meal(option):
        return False
    return all(w in found for w in group)


def find_option(options: list[dict], groups: list[tuple[str, ...]]) -> dict | None:
    """Prva (najbliza) radnja za najzeljeniju grupu reci."""
    for group in groups:
        for option in options:
            if _matches(option, group):
                return option
    return None


def repeat_key(option: dict) -> str:
    """Varijante iste radnje (druga uzina, mikrotalasna) se racunaju kao ista."""
    base = option.get("action", "").split(":")[0]
    kept = [w for w in base.split() if w.lower() != "microwave" and not w.startswith("#")]
    return " ".join(kept) + "@" + option.get("object", "")


def label(option: dict) -> str:
    return f"{option['action']} ({option['object']})" if option.get("object") else option["action"]


def game_hour(state: dict) -> int | None:
    """Sat po vremenu u igri iz stanja ('14:05', dan) -> 14."""
    try:
        return int(str(state["time"][0]).split(":")[0])
    except (KeyError, IndexError, TypeError, ValueError):
        return None


def is_night(hour: int | None) -> bool:
    return hour is not None and (hour >= NIGHT_FROM_HOUR or hour < NIGHT_TO_HOUR)


def sleeping(doing: list[str] | None) -> str | None:
    """'sleep' ili 'nap' ako Sim spava/drema, inace None."""
    found = set()
    for action in doing or []:
        found |= words(action)
    for word in ("sleep", "nap"):
        if word in found:
            return word
    return None


class RuleBrain:
    def __init__(self) -> None:
        self.pending: dict | None = None
        self.pending_at = 0.0
        self.quiet_until = 0.0
        self.idle_since: float | None = None
        self.recent: dict[str, float] = {}

    def decide(self, state: dict) -> tuple[dict | None, bool, list[str]]:
        """(radnja ili None, da li treba lista radnji u sledecem stanju, poruke za ispis)."""
        now = time.monotonic()
        messages: list[str] = []
        if not state.get("game_running"):
            return None, False, messages

        self._check_confirmation(state.get("last_action"), now, messages)

        wake = self._wake_up(state, now)
        if wake is not None:
            messages.append(f"ODLUKA: {wake['label']} - {wake['reason']}")
            return wake, False, messages

        doing = state.get("doing")
        queue = state.get("queue")
        needs = state.get("needs") or {}
        idle = is_idle(doing, queue)
        if idle:
            if self.idle_since is None:
                self.idle_since = now
        else:
            self.idle_since = None
            urgent = any(needs.get(n, 100) < INTERRUPT_BELOW for n in PHYSICAL_NEEDS)
            if not (urgent and is_interruptible(doing, queue)):
                return None, False, messages
        if self.pending is not None or now < self.quiet_until:
            return None, True, messages

        choice, reason = self._pick(state, needs, state.get("options") or [], now, idle, messages)
        if choice is None:
            return None, True, messages
        self.pending, self.pending_at = choice, now
        self.recent[repeat_key(choice)] = now
        messages.append(f"ODLUKA: {label(choice)} - {reason}")
        action = {"id": choice["id"], "label": label(choice), "reason": reason}
        if not idle:
            action["interrupt"] = True  # mod prvo zaustavi zabavu, pa zada ovo
        return action, False, messages

    def _pick(
        self, state: dict, needs: dict, options: list[dict], now: float, idle: bool, messages: list[str]
    ) -> tuple[dict | None, str]:
        """Bira radnju iz liste. Ovde pravila; LumiBrain (M4) ovde pita LUMI."""
        if not options:
            return None, ""
        if idle:
            choice, reason = self._must_do(needs, options, now, game_hour(state))
            if choice is not None:
                return choice, reason
        return self._choose(needs, options, now, game_hour(state), physical_only=not idle)

    def _fresh(self, options: list[dict], now: float) -> list[dict]:
        """Bez radnji izabranih u poslednjih REPEAT_BLOCK_SECONDS."""
        return [o for o in options if now - self.recent.get(repeat_key(o), float("-inf")) >= REPEAT_BLOCK_SECONDS]

    def _must_do(self, needs: dict, options: list[dict], now: float, hour: int | None) -> tuple[dict | None, str]:
        """Ono sto ne ceka nikog: kriticna potreba (ako se moze resiti), pa racuni i vodovod.

        Kriticna potreba koja trenutno nema resenja (npr. nema vode za tus) ne
        blokira racune - bas oni mogu da vrate vodu.
        """
        fresh = self._fresh(options, now)
        for need, value in sorted(needs.items(), key=lambda kv: kv[1]):
            if value >= CRITICAL_BELOW:
                break
            if need not in PHYSICAL_NEEDS:
                continue
            option = find_option(fresh, self._need_groups(need, value, hour))
            if option is not None:
                return option, f"{need} {value}%"
        return housekeeping(fresh, self.recent, now)

    def _check_confirmation(self, last: dict | None, now: float, messages: list[str]) -> None:
        if self.pending is None:
            return
        if last and last.get("id") == self.pending["id"]:
            done = "Sim se probudio" if str(last.get("id", "")).startswith("cancel:") else "Sim je krenuo"
            verdict = done if last.get("ok") else f"igra odbila: {last.get('result')}"
            messages.append(f"  -> {label(self.pending)}: {verdict}")
            self.pending = None
            self.quiet_until = now + AFTER_ACTION_SECONDS
        elif now - self.pending_at > CONFIRM_TIMEOUT_SECONDS:
            messages.append(f"  -> {label(self.pending)}: igra nije potvrdila, odustajem")
            self.pending = None

    def _wake_up(self, state: dict, now: float) -> dict | None:
        """Sims ne budi Sima kad mu se energija napuni - to radi bot."""
        what = sleeping(state.get("doing"))
        if what is None or self.pending is not None or now < self.quiet_until:
            return None
        needs = state.get("needs") or {}
        if needs.get("energy", 0) < WAKE_ENERGY_FROM:
            return None
        hour = game_hour(state)
        urgent = [f"{k} {v}%" for k, v in needs.items() if k != "energy" and v < WAKE_OTHER_NEED_BELOW]
        if is_night(hour) and not urgent:
            return None  # noc je, a nista ne gori - neka spava
        reason = f"energija {needs['energy']}%, " + (", ".join(urgent) if urgent else f"dan je ({hour}h)")
        self.pending = {"id": f"cancel:{what}", "action": f"budjenje ({what})"}
        self.pending_at = now
        return {"cancel": what, "label": self.pending["action"], "reason": reason}

    def _need_groups(self, need: str, value: int, hour: int | None) -> list[tuple[str, ...]]:
        if need == "energy" and not is_night(hour) and value >= DAY_SLEEP_BELOW:
            return [("nap",)]  # danju samo dremka, ne spavanje do jutra
        if need == "hunger" and value < MEAL_BELOW:
            return MEAL_KEYWORDS + NEED_KEYWORDS["hunger"]  # obrok, a uzina samo ako obroka nema
        return NEED_KEYWORDS.get(need, [])

    def _choose(
        self, needs: dict, options: list[dict], now: float, hour: int | None = None, physical_only: bool = False
    ) -> tuple[dict | None, str]:
        """physical_only: Sim se zabavlja - prekida se samo zbog hrane, WC-a, energije, higijene."""
        limit = INTERRUPT_BELOW if physical_only else URGENT_BELOW
        options = self._fresh(options, now)
        for need, value in sorted(needs.items(), key=lambda kv: kv[1]):
            if value >= limit:
                break
            if physical_only and need not in PHYSICAL_NEEDS:
                continue
            option = find_option(options, self._need_groups(need, value, hour))
            if option is not None:
                return option, f"{need} {value}%" + (" (prekida zabavu)" if physical_only else "")
        if physical_only:
            return None, ""
        if self.idle_since is not None and now - self.idle_since >= IDLE_FUN_AFTER_SECONDS:
            fun = [o for o in options if any(_matches(o, g) for g in FUN_KEYWORDS)]
            if fun:
                return random.choice(fun), "dosadno mu je"
        return None, ""
