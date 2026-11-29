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
# Popravka takodje - bas ona vraca pokvaren tus ili WC. Koraci kuvanja
# ('stove MakeFood FryingPan Staging') - prekinuto kuvanje ostavi tiganj na sporetu.
# I sklanjanje posudja - prekinuto ostavi gomilu prljavih tanjira usput.
ESSENTIAL_WORDS = {
    "sleep", "nap", "snack", "eat", "meal", "cook", "food", "staging", "toilet", "shower", "bath",
    "work", "career", "school", "homework", "travel", "repair", "unclog", "cleanup", "dish", "dishes",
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
# Pravi predmet za potrebu. Ako je pokvaren, prvo se popravlja - zamena (pranje
# ruku umesto tusa) malo pomogne, ali potreba ostaje kriticna i Sim se vrti u krug.
FIXTURE_WORDS = {"hygiene": {"shower", "bath", "bathtub", "tub"}, "bladder": {"toilet"}}
FIXTURE_NAMES = {"hygiene": "tus/kada", "bladder": "WC"}
WEAK_GROUPS = {"hygiene": [("wash", "hands")]}
# Posudje od kuvanja koje je ostalo (tiganj ili serpa na sporetu, posude sa
# sastojcima): dok tiganj stoji na sporetu, novo kuvanje propada - Sim izvadi
# sastojke, spusti ih i ostane bez jela (a sastojci su placeni).
COOKWARE_WORDS = {"pan", "pot", "wok", "ingredient", "tray"}
STOVE_WARE_WORDS = {"pan", "pot", "wok"}
KITCHEN_BLOCK_SECONDS = 300.0  # isti komad posudja najvise jednom u 5 min
# Kuvanje koje ipak propadne (Sim posle par sekundi opet stoji, a nije poceo da
# kuva) se ne nudi ovoliko dugo - bira se uzina.
COOK_FAIL_AFTER_SECONDS = 8.0
COOK_WATCH_SECONDS = 90.0
COOK_FAIL_BLOCK_SECONDS = 600.0
# Ne ceka se da Sim bude besposlen (LUMI cesto odmah zada i nesto drugo): kad su sastojci
# izvadjeni (fridge CreateTray je prosao), a Sim ih spusti pre pripreme, ili priprema ne pocne
# ni posle ovoliko minuta igre - kuvanje je propalo. Bez vremena igre (pauza) zaboravlja se posle
# COOK_TOOK_MAX_SECONDS.
COOK_PREP_GAME_MINUTES = 30
COOK_TOOK_MAX_SECONDS = 300.0
PUT_DOWN_WORDS = ({"putdownchooser"}, {"put", "down"})
# Sporet (i rerna, rostilj) tek od ovog nivoa kuvanja: ispod je sansa za pozar
# velika, narocito na jeftinom sporetu - a Sim moze da izgori.
STOVE_MIN_COOKING = 3  # samo kad mod ne salje nivo recepta
FIRE_SAFE_MARGIN = 2   # vestina mora biti bar ovoliko iznad nivoa recepta
COOKING_SKILLS = ("HomestyleCooking", "GourmetCooking")
STOVE_WORDS = {"stove", "oven", "grill"}
# Pozar: dok gori, bot samo gasi ili zove vatrogasce. Ponovni pokusaj posle:
FIRE_REPEAT_SECONDS = {"extinguish": 30.0, "call": 300.0}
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
    if "hire" in found:
        # Majstor nema rizika od struje; vodovod Sim popravlja sam (odluka korisnika 2026-10-27).
        return bool(found & PLUMBING_WORDS)
    return bool(found & {"repair", "upgrade", "tinker"}) and not is_plumbing_repair(option)


def is_bills(option: dict) -> bool:
    """Placanje racuna ('mailbox PayBills')."""
    return all(w in words(option.get("action", "")) for w in BILLS_GROUP)


def pay_bills(options: list[dict], recent: dict[str, float], now: float) -> tuple[dict | None, str]:
    for option in options:
        if is_bills(option):
            if now - recent.get(repeat_key(option), float("-inf")) >= BILLS_BLOCK_SECONDS:
                return option, "racuni cekaju (inace igra iskljuci struju i vodu)"
    return None, ""


def plumbing_repair(options: list[dict]) -> tuple[dict | None, str]:
    for option in options:
        if is_plumbing_repair(option):
            return option, f"pokvaren vodovod: {option['object']}"
    return None, ""


def broken_fixture(options: list[dict], need: str) -> dict | None:
    """Popravka pravog predmeta za potrebu (tus/kada za higijenu, WC) - ako je pokvaren."""
    fixture = FIXTURE_WORDS.get(need, set())
    for option in options:
        if is_plumbing_repair(option) and _words(option) & fixture:
            return option
    return None


def is_weak(need: str, option: dict) -> bool:
    """Zamena koja potrebu ne resava (pranje ruku za higijenu)."""
    return any(_matches(option, group) for group in WEAK_GROUPS.get(need, []))


def fix_first(need: str, value: int) -> str:
    return f"{need} {value}%, a {FIXTURE_NAMES[need]} je pokvaren - prvo popravka"


def is_cooking(option: dict) -> bool:
    """'fridge Cook PieMenu ...', 'stove Cook ...' (a ne 'tv WatchCooking')."""
    return "cook" in words(option.get("action", ""))


def is_group_cooking(option: dict) -> bool:
    """Kuvanje za vise osoba: '... 8Servings ...' (porcija za jednog je '1Serving')."""
    return is_cooking(option) and "servings" in words(option.get("action", ""))


def cooking_level(state: dict) -> int:
    """Nivo kuvanja iz stanja (0 ako ga mod ne salje ili Sim ne ume)."""
    skills = state.get("skills") or {}
    return max((int(skills.get(name, 0)) for name in COOKING_SKILLS), default=0)


def _recipe(option: dict) -> str:
    """'fridge Cook PieMenu Lunch ...: Food Homestyle MacNCheese-Single' -> recept posle ':'."""
    return option.get("action", "").partition(":")[2].strip()


def stove_cooking(options: list[dict]) -> list[dict]:
    """Kuvanje koje ide na sporet: sa samog sporeta, i isti recept kad se bira iz frizidera."""
    on_stove = [o for o in options if is_cooking(o) and words(o.get("object", "")) & STOVE_WORDS]
    recipes = {_recipe(o) for o in on_stove if _recipe(o)}
    return on_stove + [o for o in options if is_cooking(o) and _recipe(o) in recipes and o not in on_stove]


def fire_risk_cooking(options: list[dict], skills: dict | None) -> list[dict]:
    """Kuvanje na sporetu koje je za ovog Sima rizicno (pozar).

    Sansa za pozar zavisi od razlike vestine i nivoa recepta: isti nivo ~6%,
    jedan iznad ~2%, dva i vise ~1%. Bezbedno je tek od FIRE_SAFE_MARGIN iznad.
    Mod salje nivo uz recept ('recipe_level'); bez njega (stariji mod) vazi
    stari prag STOVE_MIN_COOKING.
    """
    skills = skills or {}
    best = max((int(skills.get(name, 0)) for name in COOKING_SKILLS), default=0)
    risky = []
    for option in stove_cooking(options):
        level = option.get("recipe_level")
        if level is None:
            if best < STOVE_MIN_COOKING:
                risky.append(option)
        elif int(skills.get(option.get("recipe_skill") or COOKING_SKILLS[0], 0)) < level + FIRE_SAFE_MARGIN:
            risky.append(option)
    return risky


# TV je gledaocima dosadan (proba 2026-10-26): posle LUMI-inog TV-a se ne nudi ovoliko minuta igre,
# osim kad je zabava ispod TV_FUN_CRITICAL a druge zabave na spisku nema.
TV_COOLDOWN_GAME_MINUTES = 240
TV_FUN_CRITICAL = 15


def is_tv(option: dict) -> bool:
    """Radnja na televizoru ('tv-watch-comedy', 'TV WatchRandomChannel', predmet 'tvSurface...')."""
    return "tv" in _words(option)


def options_for_need(options: list[dict], need: str) -> list[dict]:
    """Sve radnje koje stvarno resavaju potrebu (bez slabih zamena kao sto je pranje ruku)."""
    groups = NEED_KEYWORDS.get(need, []) + (MEAL_KEYWORDS if need == "hunger" else [])
    return [o for o in options if any(_matches(o, g) for g in groups) and not is_weak(need, o)]


def on_fire(doing: list[str] | None, queue: list[str] | None = None) -> bool:
    """Sam Sim gori ('fire OnFire') - tada ne moze nista, igra ga vodi."""
    return any({"fire", "on"} <= words(a) for a in (doing or []) + (queue or []))


def fire_action_kind(option: dict) -> str | None:
    """'extinguish' (gasi), 'call' (zove vatrogasce) ili None."""
    found = words(option.get("action", ""))
    if "extinguish" in found:
        return "extinguish"
    if "call" in found and found & {"firefighter", "firefighters", "department"}:
        return "call"
    return None


def pick_fire_action(options: list[dict], recent: dict[str, float], now: float) -> dict | None:
    """Prvo gasi (brze), pa poziv vatrogascima - svako ne cesce od FIRE_REPEAT_SECONDS."""
    for kind in ("extinguish", "call"):
        for option in options:
            if fire_action_kind(option) == kind and \
                    now - recent.get(repeat_key(option), float("-inf")) >= FIRE_REPEAT_SECONDS[kind]:
                return option
    return None


def is_cooking_step(action: str) -> bool:
    """Sim stvarno kuva: 'stove MakeFood FryingPan Staging Basic', 'generic cook'."""
    found = words(action)
    return {"make", "food"} <= found or "staging" in found or found == {"generic", "cook"}


def game_minutes(state: dict) -> int | None:
    """Vreme u igri kao broj minuta od pocetka (dan * 1440 + minuti u danu)."""
    try:
        clock, day = state["time"]
        hours, minutes = str(clock).split(":")
        return int(day) * 1440 + int(hours) * 60 + int(minutes)
    except (KeyError, TypeError, ValueError):
        return None


def new_cook_watch(now: float) -> dict:
    """Pracenje jednog zadatog kuvanja (vidi cook_watch_step)."""
    return {"at": now, "tray": False, "took": None, "place": None}


def cook_watch_step(watch: dict, doing, queue, now: float, minutes: int | None, idle_ready: bool) -> tuple[str | None, str]:
    """Jedno stanje igre za zadato kuvanje: ('ok' | 'failed' | 'forget' | None, razlog).

    Razlog neuspeha: 'put_down' (sastojci spusteni pre pripreme), 'no_prep' (priprema ne pocinje
    COOK_PREP_GAME_MINUTES), 'idle' (Sim posle COOK_FAIL_AFTER_SECONDS stoji, a nije poceo).
    idle_ready: Sim je besposlen i nista od zadatog ne ceka potvrdu. Gde se kuvalo ('counter'/'stove')
    ostaje u watch['place'].
    """
    actions = list(doing or []) + list(queue or [])
    if any(is_cooking_step(a) for a in actions):
        return "ok", ""
    found = [words(a) for a in actions]
    for w in found:
        if "counter" in w:
            watch["place"] = "counter"
        elif w & STOVE_WORDS:
            watch["place"] = "stove"
    if any({"create", "tray"} <= w for w in found):
        watch["tray"] = True          # sastojci se vade (ili su tek na redu)
    elif watch["tray"] and watch["took"] is None:
        watch["took"] = minutes if minutes is not None else -1   # izvadjeni su
    took = watch["took"]
    if took is not None:
        if any(put <= w for w in found for put in PUT_DOWN_WORDS):
            return "failed", "put_down"
        if minutes is not None and took >= 0 and minutes - took >= COOK_PREP_GAME_MINUTES:
            return "failed", "no_prep"
    if idle_ready and now - watch["at"] >= COOK_FAIL_AFTER_SECONDS:
        return "failed", "idle"
    if now - watch["at"] > (COOK_TOOK_MAX_SECONDS if took is not None else COOK_WATCH_SECONDS):
        return "forget", ""
    return None, ""


COOK_PLACE_SR = {"counter": " kod pulta", "stove": " kod sporeta"}
COOK_PLACE_EN = {"counter": " to the counter", "stove": " to the stove"}


def cook_fail_reason(why: str, place: str | None) -> str:
    """Razlog neuspelog kuvanja za konzolu bota."""
    if why == "put_down":
        return "Sim je spustio sastojke%s" % COOK_PLACE_SR.get(place, "")
    if why == "no_prep":
        return "Sim nije poceo da kuva ni posle %d min igre" % COOK_PREP_GAME_MINUTES
    return "Sim nije poceo da kuva"


def _cookware(option: dict) -> set[str]:
    """Reci posudja u imenu predmeta ('FryingPan EggScrambled'); tanjir hrane nije posudje."""
    found = words(option.get("object", ""))
    return set() if "food" in found else found & COOKWARE_WORDS


def is_cookware_cleanup(option: dict) -> bool:
    return bool(words(option.get("action", "")) & {"cleanup", "clean"}) and bool(_cookware(option))


def kitchen_blocked(options: list[dict]) -> bool:
    """Tiganj ili serpa stoji (na sporetu) - kuvanje bi propalo."""
    return any(is_cookware_cleanup(o) and _cookware(o) & STOVE_WARE_WORDS for o in options)


def clear_cookware(options: list[dict], recent: dict[str, float], now: float) -> tuple[dict | None, str]:
    """Sklanja posudje od kuvanja - prvo tiganj/serpu (drze sporet), pa posude sa sastojcima."""
    found = [o for o in options if is_cookware_cleanup(o)
             and now - recent.get(repeat_key(o), float("-inf")) >= KITCHEN_BLOCK_SECONDS]
    if not found:
        return None, ""
    found.sort(key=lambda o: not _cookware(o) & STOVE_WARE_WORDS)
    return found[0], f"kuhinja: ostalo posudje od kuvanja ({found[0]['object']}) - dok stoji, kuvanje propada"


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
        # Kuvanje: kad je zadato (prati se da li je Sim poceo) i do kad se ne nudi.
        self.cook_watch: dict | None = None  # new_cook_watch
        self.cook_blocked_until = 0.0
        self.skills: dict = {}  # dok mod ne javi vestine - kao da ne ume (bez sporeta)
        self.fire_since: float | None = None
        # Kako se radnja ispisuje u "ODLUKA:" redovima (LumiBrain: pravo englesko ime).
        self.describe = label

    def decide(self, state: dict) -> tuple[dict | None, bool, list[str]]:
        """(radnja ili None, da li treba lista radnji u sledecem stanju, poruke za ispis)."""
        now = time.monotonic()
        messages: list[str] = []
        if not state.get("game_running"):
            return None, False, messages

        self._check_confirmation(state.get("last_action"), now, messages)
        self._watch_cooking(state, now, messages)
        if "skills" in state:
            self.skills = state.get("skills") or {}

        fire = self._fire(state, now, messages)
        if fire is not None:
            return fire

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
        if is_cooking(choice):
            self.cook_watch = new_cook_watch(now)
        messages.append(f"ODLUKA: {self.describe(choice)} - {reason}")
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
        """Bez radnji izabranih u poslednjih REPEAT_BLOCK_SECONDS, bez kuvanja koje bi propalo
        i bez sporeta dok Sim ne ume da kuva (pozar)."""
        no_cooking = now < self.cook_blocked_until or kitchen_blocked(options)
        no_stove = fire_risk_cooking(options, self.skills)
        return [o for o in options
                if now - self.recent.get(repeat_key(o), float("-inf")) >= REPEAT_BLOCK_SECONDS
                and not (no_cooking and is_cooking(o)) and o not in no_stove]

    def _fire(self, state: dict, now: float, messages: list[str]) -> tuple[dict | None, bool, list[str]] | None:
        """Pozar ima prednost nad svim: bot samo gasi ili zove vatrogasce. None = nema pozara."""
        doing, queue = state.get("doing") or [], state.get("queue") or []
        options = state.get("options") or []
        burning = on_fire(doing, queue)
        if "fire" in state:  # mod broji vatre; lista radnji ume da kasni par sekundi
            fire = bool(state["fire"])
        else:
            fire = any(fire_action_kind(o) for o in options)
        if not (fire or burning):
            if self.fire_since is not None:
                self.fire_since = None
                messages.append("POZAR je ugasen - bot nastavlja normalno.")
            return None
        if self.fire_since is None:
            self.fire_since = now
            messages.append("POZAR! Dok gori, bot samo gasi ili zove vatrogasce.")
        if burning or self.pending is not None:
            return None, False, messages  # Sim sam gori (igra ga vodi) ili je gasenje vec zadato
        choice = pick_fire_action(options, self.recent, now)
        if choice is None:
            return None, True, messages  # treba sveza lista radnji ('Extinguish', poziv)
        reason = "POZAR: gasi" if fire_action_kind(choice) == "extinguish" else "POZAR: zove vatrogasce"
        self.pending, self.pending_at = choice, now
        self.recent[repeat_key(choice)] = now
        messages.append(f"ODLUKA: {self.describe(choice)} - {reason}")
        action = {"id": choice["id"], "label": label(choice), "reason": reason}
        if not is_idle(doing, queue):
            action["interrupt"] = True  # prekida paniku ili sta god radi
        return action, False, messages

    def _watch_cooking(self, state: dict, now: float, messages: list[str]) -> None:
        """Kuvanje koje propadne (Sim izvadi sastojke, spusti ih i stoji) se ne ponavlja 10 min."""
        if self.cook_watch is None:
            return
        doing, queue = state.get("doing") or [], state.get("queue") or []
        watch = self.cook_watch
        outcome, why = cook_watch_step(watch, doing, queue, now, game_minutes(state),
                                       self.pending is None and is_idle(doing, queue))
        if outcome in ("ok", "forget"):
            self.cook_watch = None  # kuva (ili se vise ne zna) - sve u redu
        elif outcome == "failed":
            self.cook_watch = None
            self.cook_blocked_until = now + COOK_FAIL_BLOCK_SECONDS
            messages.append(f"  -> kuvanje nije uspelo ({cook_fail_reason(why, watch['place'])}) - "
                            f"{int(COOK_FAIL_BLOCK_SECONDS // 60)} min bez kuvanja")

    def _must_do(self, needs: dict, options: list[dict], now: float, hour: int | None) -> tuple[dict | None, str]:
        """Ono sto ne ceka nikog: kriticna potreba (ako se moze resiti), pa racuni i vodovod.

        Kriticna potreba koja trenutno nema resenja (npr. nema vode za tus) ne
        blokira racune - bas oni mogu da vrate vodu. Ako je pravi predmet
        pokvaren (tus), posle racuna ide njegova popravka, a ne zamena (pranje ruku).
        Na kraju posudje od kuvanja koje blokira sporet.
        """
        fresh = self._fresh(options, now)
        broken: list[tuple[str, int]] = []
        stopgap: tuple[dict | None, str] = (None, "")
        for need, value in sorted(needs.items(), key=lambda kv: kv[1]):
            if value >= CRITICAL_BELOW:
                break
            if need not in PHYSICAL_NEEDS:
                continue
            option = find_option(fresh, self._need_groups(need, value, hour))
            if (option is None or is_weak(need, option)) and broken_fixture(options, need) is not None:
                broken.append((need, value))
                if option is not None and stopgap[0] is None:
                    stopgap = option, f"{need} {value}%"
                continue
            if option is not None:
                return option, f"{need} {value}%"
        choice, reason = pay_bills(fresh, self.recent, now)
        if choice is not None:
            return choice, reason
        for need, value in broken:
            repair = broken_fixture(fresh, need)
            if repair is not None:
                return repair, fix_first(need, value)
        choice, reason = plumbing_repair(fresh)
        if choice is not None:
            return choice, reason
        choice, reason = clear_cookware(fresh, self.recent, now)
        if choice is not None:
            return choice, reason
        return stopgap  # popravka je upravo zadata, a Sim je opet slobodan

    def _check_confirmation(self, last: dict | None, now: float, messages: list[str]) -> None:
        if self.pending is None:
            return
        if last and last.get("id") == self.pending["id"]:
            done = "Sim se probudio" if str(last.get("id", "")).startswith("cancel:") else "Sim je krenuo"
            verdict = done if last.get("ok") else f"igra odbila: {last.get('result')}"
            messages.append(f"  -> {label(self.pending)}: {verdict}")
            if not last.get("ok"):
                self.cook_watch = None  # odbijeno (npr. rucak posle 16h) - kuhinja nije kriva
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
            suffix = " (prekida zabavu)" if physical_only else ""
            option = find_option(options, self._need_groups(need, value, hour))
            if option is None or is_weak(need, option):
                repair = broken_fixture(options, need)
                if repair is not None:
                    return repair, fix_first(need, value) + suffix
            if option is not None:
                return option, f"{need} {value}%" + suffix
        if physical_only:
            return None, ""
        if self.idle_since is not None and now - self.idle_since >= IDLE_FUN_AFTER_SECONDS:
            fun = [o for o in options if any(_matches(o, g) for g in FUN_KEYWORDS)]
            if fun:
                return random.choice(fun), "dosadno mu je"
        return None, ""
