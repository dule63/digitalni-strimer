"""Jedino mesto koje dira igru.

Svaka funkcija je mali omotac oko Python API-ja same igre. Nacin pozivanja je
preuzet iz Sims 4 Community Library (CC BY 4.0, ColonolNutty), gde je proveren
na mnogo verzija igre. Kad patch igre nesto promeni, popravlja se samo ovaj fajl.

Pozivati samo iz glavnog toka igre (komande, tajmeri igre) - nikad iz niti.
"""

import services
from sims4.resources import Types

# Potrebe Sima: (nase ime, ID statistike u igri). ID-jevi iz S4CL CommonMotiveId.
MOTIVES = (
    ("hunger", 16656),
    ("energy", 16654),
    ("fun", 16655),
    ("social", 16658),
    ("hygiene", 16657),
    ("bladder", 16652),
)
# Potrebe u igri idu od -100 (prazno) do 100 (puno).
MOTIVE_MIN = -100.0
MOTIVE_MAX = 100.0


def is_game_running():
    """True kad je ucitan sejv i igra tece (ne glavni meni, ne ekran ucitavanja)."""
    zone = services.current_zone()
    return zone is not None and bool(getattr(zone, "is_zone_running", False))


def active_sim_info():
    """Sim sa zelenim plumbobom iznad glave, ili None."""
    client = services.client_manager().get_first_client()
    if client is None:
        return None
    return client.active_sim_info


def sim_name(sim_info):
    return ("%s %s" % (sim_info.first_name, sim_info.last_name)).strip()


def switch_active_sim(name):
    """Plumbob na Sima iz istog domacinstva sa tim imenom (kao klik na njegov portret). Vraca (uspelo, zasto).

    Sim mora biti u igri (kod kuce): onaj u skoli ili na poslu nema instancu i ne moze da se izabere.
    """
    client = services.client_manager().get_first_client()
    current = getattr(client, "active_sim_info", None) if client is not None else None
    if current is None:
        return False, "nema aktivnog Sima"
    if sim_name(current) == name:
        return True, "vec je aktivan"
    household = getattr(current, "household", None)
    members = list(household.sim_info_gen()) if household is not None else []
    wanted = next((m for m in members if sim_name(m) == name), None)
    if wanted is None:
        return False, "nema ga u domacinstvu"
    if wanted.get_sim_instance() is None:
        return False, "nije kod kuce"
    result = client.set_active_sim_info(wanted)
    if result is False:
        return False, "igra nije prihvatila"
    return True, "prebacen"


def _load_statistic(stat_id):
    for instance_type in (Types.STATISTIC, Types.STATIC_COMMODITY):
        manager = services.get_instance_manager(instance_type)
        stat = manager.get(stat_id) if manager is not None else None
        if stat is not None:
            return stat
    return None


def needs(sim_info):
    """{'hunger': 0-100, ...} - 0 je prazno (hitno), 100 puno."""
    import objects.components.types as component_types

    component = sim_info.get_component(component_types.STATISTIC_COMPONENT)
    if component is None:
        return {}
    result = {}
    for name, stat_id in MOTIVES:
        stat = _load_statistic(stat_id)
        if stat is None:
            continue
        value = component.get_stat_value(stat)
        if value is None:
            continue
        percent = (value - MOTIVE_MIN) / (MOTIVE_MAX - MOTIVE_MIN) * 100
        result[name] = int(round(max(0.0, min(100.0, percent))))
    return result


def _clean_name(raw, prefixes=()):
    """'Mood_Happy' -> 'Happy', 'fridge_GrabSnack' ostaje citljiv."""
    name = raw
    for prefix in prefixes:
        if name.lower().startswith(prefix.lower()):
            name = name[len(prefix):]
            break
    return name.replace("_", " ").strip()


def mood(sim_info):
    """(ime raspolozenja, jacina 0-3)."""
    current = sim_info.get_mood()
    name = _clean_name(getattr(current, "__name__", str(current)), ("Mood_",)) if current else "Fine"
    intensity = sim_info.get_mood_intensity()
    return name, int(intensity or 0)


def current_actions(sim_info):
    """Radnje koje Sim trenutno izvodi, npr. ['sim Chat', 'stereo Dance']."""
    sim = sim_info.get_sim_instance()
    if sim is None or sim.si_state is None:
        return []
    return [_clean_name(si.affordance.__name__) for si in tuple(sim.si_state)]


def personality_traits(sim_info):
    from traits.trait_type import TraitType

    result = []
    for trait in sim_info.trait_tracker.equipped_traits:
        if getattr(trait, "trait_type", None) == TraitType.PERSONALITY:
            result.append(_clean_name(trait.__name__, ("trait_",)))
    return result


def household_funds(sim_info):
    household = sim_info.household
    if household is None:
        return None
    return int(household.funds.money)


def household_members(sim_info):
    household = sim_info.household
    if household is None:
        return []
    return [sim_name(member) for member in household.sim_info_gen()]


SKILL_PREFIXES = ("statistic_Skill_AdultMajor_", "statistic_Skill_AdultMinor_", "statistic_Skill_")


def skills(sim_info):
    """{'HomestyleCooking': 2, ...} - vestine od nivoa 1 navise."""
    all_skills = getattr(sim_info, "all_skills", None)
    if callable(all_skills):
        stats = list(all_skills())
    else:
        stats = [s for s in (getattr(sim_info, "commodity_tracker", None) or []) if getattr(s, "is_skill", False)]
    result = {}
    for stat in stats:
        stat_type = getattr(stat, "stat_type", type(stat))
        name = _clean_name(getattr(stat_type, "__name__", str(stat_type)), SKILL_PREFIXES).replace(" ", "")
        level = int(stat.get_user_value())
        if level > 0:
            result[name] = level
    return result


def fire_count():
    """Koliko vatri sada gori (predmeti izvedeni iz klase Fire iz igre)."""
    count = 0
    for obj in services.object_manager().get_all():
        if any(cls.__name__ == "Fire" for cls in type(obj).__mro__):
            count += 1
    if count == 0:
        # Igra i sama vodi racuna o pozaru (FireService.fire_is_active) [kod igre].
        get_service = getattr(services, "get_fire_service", None)
        if callable(get_service) and _read(get_service(), "fire_is_active"):
            count = 1
    return count


def _read(owner, name):
    """Polje ili metoda bez argumenata - u raznim verzijama igre je jedno ili drugo."""
    value = getattr(owner, name, None)
    return value() if callable(value) else value


def autonomous_actions(sim_info):
    """Radnje koje je Sim sam izabrao (slobodna volja), a nije ih zadao igrac ili bot.

    Igra to pamti kao izvor radnje: Interaction.is_autonomous [kod igre].
    """
    sim = sim_info.get_sim_instance()
    if sim is None or sim.si_state is None:
        return []
    result = []
    for interaction in tuple(sim.si_state):
        try:
            if _read(interaction, "is_autonomous"):
                result.append(_clean_name(interaction.affordance.__name__))
        except Exception:
            continue
    return result


def _clock(moment):
    return "%02d:%02d" % (moment.hour(), moment.minute())


def jobs(sim_info):
    """Skola i poslovi Sima: da li je sada tamo i kada je sledeci put.

    [{'name': 'Teen HighSchool', 'category': 'School', 'at_work': False,
      'work_time': False, 'next_in': 95, 'next_start': '08:00', 'next_end': '15:00', ...}]
    'next_in' su minuti igre do pocetka (CareerBase.get_next_work_time [kod igre]).
    """
    tracker = getattr(sim_info, "career_tracker", None)
    if tracker is None:
        return []
    result = []
    for career in tuple(tracker):
        job = {"name": _clean_name(type(career).__name__, ("career_",))}
        try:
            category = getattr(career, "career_category", None)
            if category is not None:
                job["category"] = getattr(category, "name", str(category))
            job["at_work"] = bool(_read(career, "currently_at_work"))
            job["work_time"] = bool(_read(career, "is_work_time"))
            job["day_off"] = bool(_read(career, "taking_day_off"))
            level, performance = _read(career, "user_level"), _read(career, "work_performance")
            if level is not None:
                job["level"] = int(level)
            if performance is not None:
                job["performance"] = int(round(performance))
            until, start, end = career.get_next_work_time(
                offset_time=None, check_if_can_go_now=False, consider_skipped_shifts=True, ignore_pto=False)
            if until is not None:
                job["next_in"] = int(until.in_minutes())
                job["next_start"], job["next_end"], job["next_day"] = _clock(start), _clock(end), int(start.day())
            if job["work_time"]:
                job["ends_in"] = int(career.time_until_end_of_work().in_minutes())
        except Exception as exc:
            job["error"] = "%s: %s" % (type(exc).__name__, exc)
        result.append(job)
    return result


# ---------------------------------------------------------------- pauza i obavestenja

PLAY_SPEEDS = ("NORMAL", "SPEED2", "SPEED3")


def pause_game():
    """Pauzira igru. Vraca brzinu koja je bila, ili None ako je vec stajala."""
    from clock import ClockSpeedMode

    service = services.game_clock_service()
    previous = service.clock_speed
    if previous == ClockSpeedMode.PAUSED:
        return None
    service.set_clock_speed(ClockSpeedMode.PAUSED)
    return previous


def resume_game(speed=None):
    """Nastavlja igru koju je pauzirao mod. False ako ju je igrac vec sam pokrenuo."""
    from clock import ClockSpeedMode

    service = services.game_clock_service()
    if service.clock_speed != ClockSpeedMode.PAUSED:
        return False
    if isinstance(speed, str):
        speed = getattr(ClockSpeedMode, speed, None)   # dan D: bot salje ime brzine ("SPEED2")
    if getattr(speed, "name", None) not in PLAY_SPEEDS:
        speed = ClockSpeedMode.NORMAL  # npr. ubrzanje dok svi spavaju ne sme da se zada rucno
    service.set_clock_speed(speed)
    return True


def set_game_speed(name):
    """Zadaje brzinu igre ('NORMAL', 'SPEED2', 'SPEED3'). True ako je promenjena.

    Pauziranu igru ne dira (pauzirao ju je igrac ili mod). Kad se trazi brzina 3,
    a igra je vec u svom ubrzanju dok svi spavaju (SUPER_SPEED3), ostaje tako.
    """
    from clock import ClockSpeedMode

    if name not in PLAY_SPEEDS:
        return False
    service = services.game_clock_service()
    current = getattr(service.clock_speed, "name", str(service.clock_speed))
    if current == "PAUSED" or current == name or (name == "SPEED3" and current == "SUPER_SPEED3"):
        return False
    service.set_clock_speed(getattr(ClockSpeedMode, name))
    return True


def notify(title, text):
    """Obavestenje u igri (gore desno), kao u S4CL. Bez njega mod radi isto."""
    from sims4.localization import LocalizationHelperTuning
    from ui.ui_dialog_notification import UiDialogNotification

    def raw(value):
        return lambda *_, **__: LocalizationHelperTuning.get_raw_text(value)

    UiDialogNotification.TunableFactory().default(None, title=raw(title), text=raw(text)).show_dialog()


def game_time():
    """('14:05', dan) po vremenu u igri."""
    now = services.time_service().sim_now
    return "%02d:%02d" % (now.hour(), now.minute()), int(now.day())


def game_speed():
    """'PAUSED', 'NORMAL', 'SPEED2', 'SPEED3'..."""
    speed = services.game_clock_service().clock_speed
    return getattr(speed, "name", str(speed))


# ---------------------------------------------------------------- radnje (M3)
#
# Isto sto igra radi kad igrac klikne na predmet: za predmete oko Sima uzme
# njihove radnje i proveri koje Sim bas sada moze da uradi. Zadavanje ide
# istim putem kao kad igrac klikne (push_super_affordance sa kontekstom),
# kao u S4CL-ovom queue_super_interaction.

SEARCH_RADIUS = 25.0        # metara oko Sima
MAX_OBJECTS = 80            # najvise razlicitih predmeta koji se proveravaju
MAX_FOOD_OBJECTS = 8        # tanjiri hrane se proveravaju svaki posebno, najvise ovoliko
# Lista se pravi u delovima od ~15 ms (ticker ih zove na svakih 0.1 s), pa
# nastavlja gde je stala. Igra ne zaseca, a lista obuhvata celu kucu - ne samo
# predmete koje stigne za jedno merenje (tus u kupatilu, frizider u kuhinji).
SCAN_STEP_SECONDS = 0.015
# Radnje koje nikad ne nudimo, bez obzira sta igra dozvoljava. Poslednja grupa
# otvara ekrane igre (pravljenje Sima, garderoba, inventar) i zaustavlja igru.
# Porede se kao CELE reci imena ("ingredients" nije "die").
BLOCKED_WORDS = {
    "debug", "cheat", "delete", "destroy", "reset", "sell", "kill", "death", "die",
    "inventory",
    # Podesavanja kuce, a ne igranje - i trose vreme pre nego sto se stigne do kuhinje.
    "immediate", "padlock", "trespass", "trespassing", "lights", "dialog",
}
# Slozenice koje otvaraju ekrane igre - traze se kao deo imena.
BLOCKED_PHRASES = ("changesim", "planoutfit", "tryonoutfit", "switchactivehousehold", "lightcolor")


def name_words(name):
    """'fridge_Cook_PieMenu_Lunch_1Serving_Ingredients' -> {'fridge', 'cook', ..., 'ingredients'}."""
    import re

    return {w.lower() for w in re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])|\d+", name)}


def _context(sim):
    from interactions.context import InteractionContext, QueueInsertStrategy
    from interactions.priority import Priority

    return InteractionContext(
        sim,
        InteractionContext.SOURCE_SCRIPT_WITH_USER_INTENT,
        Priority.High,
        run_priority=Priority.High,
        insert_strategy=QueueInsertStrategy.LAST,
    )


def _phone_context(sim):
    """Kao kad igrac otvori telefon (generate_phone_choices pravi kontekst klijenta, izvor PIE_MENU).

    Radnje telefona sa prozorom za izbor Sima (Chat With, Send Text, Invite Over) igra sa skript-kontekstom
    odbija, pa ih mod nije ni nudio (proba 28.11: Ervin je za Social imao samo Davida).
    """
    from interactions.context import InteractionContext, QueueInsertStrategy
    from interactions.priority import Priority

    return InteractionContext(
        sim,
        InteractionContext.SOURCE_PIE_MENU,
        Priority.High,
        run_priority=Priority.High,
        insert_strategy=QueueInsertStrategy.LAST,
    )


# Radnje telefona koje se testiraju i zadaju kontekstom menija telefona (id opcije).
_PHONE_PIE_IDS = set()
_PHONE_REPORTED = set()


def _report_phone_once(affordance, script_test, pie_test):
    """Jednom po radnji u log moda: zasto igra ne da radnju telefona sa izborom Sima."""
    name = getattr(affordance, "__name__", "?")
    if name in _PHONE_REPORTED:
        return
    _PHONE_REPORTED.add(name)
    try:
        from . import log
        log.info("Telefon - %s: skript %s | meni %s", name,
                 str(getattr(script_test, "reason", None) or script_test)[:120],
                 str(getattr(pie_test, "reason", None) or pie_test)[:120])
    except Exception:
        pass


def _distance(a, b):
    pa, pb = a.position, b.position
    return ((pa.x - pb.x) ** 2 + (pa.y - pb.y) ** 2 + (pa.z - pb.z) ** 2) ** 0.5


def object_name(obj):
    definition = getattr(obj, "definition", None)
    name = getattr(definition, "name", None)
    if not isinstance(name, str) or not name:
        name = type(obj).__name__
    return _clean_name(name, ("object_",))


def _affordances(obj, context):
    getter = getattr(obj, "super_affordances", None)
    if callable(getter):
        try:
            return list(getter(context))
        except TypeError:
            pass
    return list(getattr(obj, "_super_affordances", None) or ())


def _base_names(affordance):
    """Imena Python klasa od kojih radnja potice, bez nje same (npr. SimPickerInteraction)."""
    return [cls.__name__ for cls in getattr(affordance, "__mro__", ())[1:]]


def needs_player_choice(affordance):
    """Radnja otvara prozor za izbor (npr. 'Cook Together With...') - igra se tada
    pauzira dok igrac ne klikne, pa je bot ne sme birati.

    Izuzetak su '...PieMenu' varijante: tamo se izbor pravi u samom meniju i
    radnja radi bez prozora (provereno u igri na fridge_GrabSnack_PieMenu).
    """
    name = affordance.__name__
    if "piemenu" in name.lower():
        return False
    if "picker" in name.lower():
        return True
    return any("Picker" in base for base in _base_names(affordance))


def _is_aggregate(affordance):
    """Zbirna radnja ('Clean Up' tanjira): igra njen allow_user_directed racuna tek u testu radnje."""
    return "AggregateSuperInteraction" in _base_names(affordance)


def blocked_reason(affordance):
    """Zasto mod radnju nikad ne nudi (za izvestaj pokrivenosti), ili None."""
    # Zbirnoj radnji se ovo pita posle testa (_scan_affordance), kao u meniju igre (ChoiceMenu.add_aop): pre testa
    # stoji odgovor od poslednje provere igre (proba 2026-10-28: tanjiri na stolu ispali sa spiska).
    if not _is_aggregate(affordance) and not getattr(affordance, "allow_user_directed", True):
        return "not user directed"
    if getattr(affordance, "cheat", False) or getattr(affordance, "debug", False):
        return "cheat/debug"
    name = affordance.__name__
    found = sorted(name_words(name) & BLOCKED_WORDS)
    if found:
        return "blocked word: %s" % found[0]
    phrase = next((phrase for phrase in BLOCKED_PHRASES if phrase in name.lower()), None)
    if phrase:
        return "blocked phrase: %s" % phrase
    if needs_player_choice(affordance):
        return "picker window"
    return None


def _allowed(affordance):
    return blocked_reason(affordance) is None


# Stavke menija iz poslednje liste: id -> AffordanceObjectPair (AOP). AOP je
# isto sto igra pravi za meni; za podmeni (npr. izbor uzine) nosi i izabranu
# stavku - bez nje "Grab a Snack" nema sta da uzme i odmah se zavrsi.
_OFFERED_PAIRS = {}  # iz liste koja je poslednja poslata botu (ili ispisana u lumi.options)
MAX_SUBITEMS = 3  # iz podmenija je dovoljno par stavki (ne 20 vrsta uzine)


def _menu_pairs(affordance, obj, context):
    """Stavke menija za radnju, kao kad igrac klikne predmet. None = igra ih ne daje."""
    generator = getattr(affordance, "potential_interactions", None)
    if generator is None:
        return None
    try:
        return list(generator(obj, context))
    except Exception:
        return None


def _is_submenu(affordance):
    return "piemenu" in affordance.__name__.lower()


def _picked_ids(pair):
    params = getattr(pair, "interaction_parameters", None) or {}
    return params.get("picked_item_ids") or ()


def _pair_row(pair):
    """Red pickera koji nosi stavka podmenija, ili None.

    Za "...PieMenu" radnje igra za svaki red pravi posebnu radnju
    (_PickerPieMenuProxyInteraction) i u nju upise red kao picker_row_data [kod igre].
    """
    return getattr(getattr(pair, "affordance", None), "picker_row_data", None)


def _pair_choice(pair):
    """Ime izabrane stavke podmenija ako je igra negde pamti, inace None."""
    row = _pair_row(pair)
    tag = getattr(row, "tag", None)
    if tag is not None and hasattr(tag, "__name__"):
        return _clean_name(tag.__name__, ("recipe_",))  # npr. 'Food Snack Chips'
    params = getattr(pair, "interaction_parameters", None) or {}
    for key in ("recipe", "picked_recipe", "chosen_recipe"):
        value = params.get(key) or getattr(pair, key, None)
        if value is not None:
            return _clean_name(getattr(value, "__name__", str(value)), ("recipe_",))
    picked = _picked_ids(pair)
    if picked:
        return _picked_name(picked)
    return None


def recipe_requirement(pair):
    """(potreban nivo vestine, vestina) za recept iz stavke podmenija, ili (None, None).

    Recipe.required_skill_level / required_skill, tj. skill_test [kod igre]. Sansa
    za pozar pri kuvanju zavisi od razlike izmedju vestine Sima i ovog nivoa.
    """
    recipe = getattr(_pair_row(pair), "tag", None)
    if recipe is None:
        return None, None
    level = skill = None
    try:
        level = getattr(recipe, "required_skill_level", None)
        if not isinstance(level, (int, float)):
            level = getattr(getattr(recipe, "skill_test", None), "skill_range_min", None)
        level = int(level) if isinstance(level, (int, float)) else None
    except Exception:
        level = None
    try:
        stat = getattr(recipe, "required_skill", None)
        if not hasattr(stat, "__name__"):
            stat = getattr(getattr(recipe, "skill_test", None), "skill", None)
        if hasattr(stat, "__name__"):
            skill = _clean_name(stat.__name__, SKILL_PREFIXES).replace(" ", "")
    except Exception:
        skill = None
    return level, skill


def _picked_name(picked_ids):
    """Ime izabrane stavke (npr. recept uzine), ili njen broj."""
    item_id = next(iter(picked_ids))
    try:
        recipe = services.get_instance_manager(Types.RECIPE).get(item_id)
        if recipe is not None:
            return _clean_name(recipe.__name__, ("recipe_",))
    except Exception:
        pass
    return "#%s" % item_id


def food_tags(obj):
    """Oznake tanjira iz stanja predmeta: ['empty plate'], ['spoiled'], ['stale'] ili [].

    Igra ih drzi u state_component._states (provereno sa lumi.inspect):
    Freshness = Freshness_Fresh/_Stale/_Spoiled, Consumable = Consumable_Empty.
    """
    comp = getattr(obj, "state_component", None)
    table = getattr(comp, "_states", None) if comp is not None else None
    if not isinstance(table, dict):
        return []
    values = {getattr(s, "__name__", str(s)): getattr(v, "__name__", str(v)) for s, v in table.items()}
    if values.get("Consumable", "").endswith("_Empty"):
        return ["empty plate"]  # svezina praznog tanjira nije bitna
    freshness = values.get("Freshness", "")
    for tag in ("Spoiled", "Stale"):
        if freshness.endswith("_" + tag):
            return [tag.lower()]
    return []


def object_name_key(obj):
    """Kljuc engleskog imena predmeta iz kataloga (GameObject.catalog_name)."""
    for owner, attr in ((obj, "catalog_name"), (getattr(obj, "definition", None), "catalog_name_key")):
        try:
            key = getattr(owner, attr, None)
        except Exception:
            continue
        if isinstance(key, int) and key > 0:
            return "0x%08X" % (key & 0xFFFFFFFF)
    return None


def _target_type(obj):
    """Vrsta mete za pamcenje pomaka: 'sim' za Sima, inace ime klase predmeta."""
    return "sim" if getattr(obj, "is_sim", False) else type(obj).__name__


def _nearby_objects(sim):
    """(udaljenost, predmet) za vidljive predmete oko Sima, najblizi prvi."""
    nearby = []
    for obj in services.object_manager().get_all():
        if obj is sim or getattr(obj, "is_sim", False):
            continue
        try:
            if obj.is_hidden():
                continue
            distance = _distance(sim, obj)
        except Exception:
            continue
        if distance <= SEARCH_RADIUS:
            nearby.append((distance, obj))
    nearby.sort(key=lambda pair: pair[0])
    return nearby


HOUSE_OBJECTS_PER_STEP = 20  # pregled stanja svih predmeta na placu: toliko predmeta po koraku generatora
# Predmeti u neobicnom stanju se pregledaju uvek, ali najvise ovoliko najblizih (pregled 2026-11-26: ako spisak
# obicnih stanja propusti cestu vrednost, sve lampe bi se pregledale na svakoj listi).
MAX_UNUSUAL_OBJECTS = 30


def state_values(obj):
    """Imena trenutnih vrednosti stanja predmeta (state_component._states), prazno kad ih nema."""
    comp = getattr(obj, "state_component", None)
    table = getattr(comp, "_states", None) if comp is not None else None
    if not isinstance(table, dict):
        return []
    try:
        return [getattr(value, "__name__", str(value)) for value in table.values()]
    except Exception:
        return []


def _quiet_match(value, prefixes, exact):
    low = value.lower()
    return low in exact or low.startswith(prefixes)


def unusual_states(obj, quiet):
    """Vrednosti stanja van spiska obicnih (bot ga salje: prefiksi, a '$' na kraju = tacno ime)."""
    prefixes = tuple(prefix.lower() for prefix in quiet if not prefix.endswith("$"))
    exact = frozenset(prefix[:-1].lower() for prefix in quiet if prefix.endswith("$"))
    return [value for value in state_values(obj) if not _quiet_match(value, prefixes, exact)]


def _on_active_lot(obj):
    test = getattr(obj, "is_on_active_lot", None)
    if not callable(test):
        return False
    try:
        return bool(test())
    except Exception:
        return False


class OptionScan:
    """Radnje koje Sim sada moze da uradi, pravljene u delovima.

    step() radi dok ne potrosi zadato vreme, pa na sledecem tiku nastavlja gde
    je stao; posle svake radnje sme da stane, pa ni frizider sa 74 radnje ne
    zaseca igru. Najblizi predmeti prvi, svaki tip predmeta samo jednom (deset
    istih lampi = jedna provera; tanjiri hrane ipak svaki posebno), bez
    predmeta bez ijedne dozvoljene radnje.

    Svaka radnja ima id 'predmet:radnja[:stavka]' po kome se kasnije zadaje -
    igra ne cuva reference izmedju tikova.
    """

    def __init__(self, sim_info, quiet=None):
        import time

        self.options = []
        self.pairs = {}
        self.house = []   # predmeti na placu u neobicnom stanju (korak B); prazno bez spiska obicnih stanja
        self._quiet = tuple(quiet) if quiet else None
        self.done = False
        self.stats = {"nearby": 0, "checked": 0, "tested": 0, "from_menu": 0,
                      "ms": 0, "steps": 0, "max_step_ms": 0}
        self._busy = 0.0
        self._started = time.monotonic()
        sim = sim_info.get_sim_instance()
        if sim is None:
            self.stats["reason"] = "Sim nije na lotu"
            self.done = True
            self._work = iter(())
            return
        nearby = _nearby_objects(sim)
        self.stats["nearby"] = len(nearby)
        self._work = self._scan(sim, _context(sim), nearby)

    def step(self, budget_seconds=SCAN_STEP_SECONDS):
        """Nastavlja listu. None = bez ogranicenja. Vraca True kad je lista gotova."""
        import time

        if self.done:
            return True
        started = time.perf_counter()
        while True:  # bar jedan korak, pa tek onda provera vremena
            try:
                next(self._work)
            except StopIteration:
                self.done = True
                break
            if budget_seconds is not None and time.perf_counter() - started >= budget_seconds:
                break
        spent = time.perf_counter() - started
        self._busy += spent
        self.stats["ms"] = int(self._busy * 1000)
        self.stats["steps"] += 1
        self.stats["max_step_ms"] = max(self.stats["max_step_ms"], int(spent * 1000))
        if self.done:
            self.stats["seconds"] = round(time.monotonic() - self._started, 1)
        return self.done

    def _house(self, sim):
        """Generator: stanja svih predmeta na placu. Neobicni ulaze u self.house; vraca ih (udaljenost, predmet)."""
        unusual = []
        for index, obj in enumerate(list(services.object_manager().get_all())):
            if index and index % HOUSE_OBJECTS_PER_STEP == 0:
                yield
            if obj is sim or getattr(obj, "is_sim", False) or not _on_active_lot(obj):
                continue
            try:
                if obj.is_hidden():
                    continue
                found = unusual_states(obj, self._quiet)
                if not found:
                    continue
                distance = _distance(sim, obj)
                self.house.append({"id": str(obj.id), "object": object_name(obj), "obj_type": _target_type(obj),
                                   "states": found, "distance": round(distance, 1)})
                unusual.append((distance, obj))
            except Exception:
                continue  # predmet je nestao izmedju dva tika
        unusual.sort(key=lambda pair: pair[0])
        self._unusual = unusual[:MAX_UNUSUAL_OBJECTS]

    def _scan(self, sim, context, nearby):
        """Generator: jedan korak = jedna radnja jednog predmeta.

        Sa spiskom obicnih stanja (korak B) prvo pregleda stanja svih predmeta na placu: predmet u neobicnom
        stanju se pregleda uvek - i kad je iste vrste kao vec pregledan, i van SEARCH_RADIUS, i preko MAX_OBJECTS.
        Posle njih (korak C) drugi Simovi (svaki posebno, sa mikserima), sopstveni Sim i telefon, pa okolina.
        """
        self._seen_types = set()
        self._food_seen = 0
        self._unusual = []
        try:
            from . import people
            self._bed_owners = people.bed_owners(sim.sim_info)
        except Exception:
            self._bed_owners = {}
        if self._quiet:
            for _ in self._house(sim):
                yield
        special = {id(obj) for _, obj in self._unusual}
        for _ in self._scan_objects(sim, context, list(self._unusual), special):
            yield
        for _ in self._scan_people(sim, context):
            yield
        for _ in self._scan_self(sim, context):
            yield
        for _ in self._scan_phone(sim, context):
            yield
        for _ in self._scan_objects(sim, context, [pair for pair in nearby if id(pair[1]) not in special], special):
            yield

    def _object_extra(self, sim, obj):
        """Ko koristi predmet (osim naseg Sima), soba i ciji je krevet (korak C)."""
        extra = {}
        try:
            getter = getattr(obj, "get_users", None)
            users = list(getter(sims_only=True)) if callable(getter) else []
            others = [str(u.id) for u in users if getattr(u, "is_sim", False) and u is not sim
                      and getattr(u, "id", None) != getattr(sim, "id", None)]
            if others:
                extra["used_by"] = others
        except Exception:
            pass
        try:
            from . import people
            extra["room"] = people.room_of(obj) or None
        except Exception:
            extra["room"] = None
        owner = self._bed_owners.get(str(getattr(obj, "id", "")))
        if owner is not None:
            extra["bed_owner"] = "self" if owner == str(getattr(sim, "id", "")) else owner
        return extra

    def _scan_objects(self, sim, context, order, special):
        stats = self.stats
        for distance, obj in order:
            always = id(obj) in special
            if stats["checked"] >= MAX_OBJECTS and not always:
                continue
            try:
                kind = type(obj).__name__
                name = object_name(obj)
                if name.lower().startswith("food"):
                    # Tanjiri hrane svaki posebno: svez obrok i prljav tanjir istog
                    # recepta su iste vrste, a samo svez ima "pojedi".
                    if not always:
                        if self._food_seen >= MAX_FOOD_OBJECTS:
                            continue
                        self._food_seen += 1
                    tags = food_tags(obj)
                    if tags:
                        name = "%s (%s)" % (name, ", ".join(tags))  # npr. 'Food Cereal (spoiled)'
                elif always:
                    pass    # ne broji se u vrste: obican predmet iste vrste se pregleda i dalje
                elif kind in self._seen_types:
                    continue
                else:
                    self._seen_types.add(kind)
                allowed = [a for a in _affordances(obj, context) if _allowed(a)]
                extra = self._object_extra(sim, obj) if allowed else {}
            except Exception:
                continue  # predmet je nestao izmedju dva tika
            if not allowed:
                continue
            if not always:
                stats["checked"] += 1
            for affordance in allowed:
                yield
                stats["tested"] += 1
                self._scan_affordance(sim, context, obj, name, distance, affordance, extra)

    def _scan_people(self, sim, context):
        """Drugi Simovi na placu i ispred kuce: njihove radnje i mikseri (kao meni igre), svaki Sim posebno."""
        try:
            others = [o for o in services.sim_info_manager().instanced_sims_gen()
                      if o is not None and o is not sim and getattr(o, "id", None) != sim.id]
        except Exception:
            others = []
        rows = []
        for other in others:
            try:
                if other.is_hidden():
                    continue
                distance = _distance(sim, other)
                if not _on_active_lot(other) and distance > SEARCH_RADIUS:
                    continue
                rows.append((distance, other))
            except Exception:
                continue
        rows.sort(key=lambda pair: pair[0])
        for distance, other in rows:
            yield
            try:
                name = sim_name(other.sim_info)
                affordances = _affordances(other, context)
            except Exception:
                continue
            extra = {"target": "other", "person": str(other.id)}
            mixers = []
            for affordance in affordances:
                yield
                if _allowed(affordance):
                    self.stats["tested"] += 1
                    self._scan_affordance(sim, context, other, name, distance, affordance, extra)
                for found in self._mixers(context, other, affordance):
                    mixers.append(found)
                    yield
            for pair, category in _balanced(mixers, MAX_SOCIALS_PER_PERSON):
                self._add_mixer(other, name, distance, pair, category, extra)

    def _mixers(self, context, other, affordance):
        """(AOP miksera, kategorija) koje igra dozvoljava - kao ChoiceMenu.add_potential_aops."""
        generator = getattr(affordance, "potential_pie_menu_sub_interactions_gen", None)
        if generator is None or blocked_reason(affordance) not in (None, "not user directed"):
            return
        try:
            found = list(mixer_aops(generator, other, context))
        except Exception as exc:
            self.stats["mixer_errors"] = self.stats.get("mixer_errors", 0) + 1
            if self.stats["mixer_errors"] == 1:
                from . import log

                log.info("Mikseri za %s nisu procitani: %s", getattr(affordance, "__name__", "?"), exc)
            return
        for aop, result in found:
            mixer = getattr(aop, "affordance", None)
            if mixer is None or not _allowed(mixer) or not result:
                continue
            yield aop, pie_category(mixer)

    def _add_mixer(self, other, name, distance, pair, category, extra):
        mixer = pair.affordance
        option_id = "%d:%d:%d" % (other.id, mixer.guid64, len(self.options))
        self.pairs[option_id] = pair
        option = dict(extra, id=option_id, action=_clean_name(mixer.__name__), object=name,
                      distance=round(distance, 1), obj_type="sim", kind=(_base_names(mixer) or [""])[0],
                      category=category)
        key = _loc_hash(getattr(mixer, "display_name", None))
        if key:
            option["name_key"] = key
        self.options.append(option)

    def _scan_self(self, sim, context):
        """Radnje na sopstvenom Simu (klik na svog Sima): domaci, razmisljanje, vezbanje..."""
        try:
            allowed = [a for a in _affordances(sim, context) if _allowed(a)]
        except Exception:
            return
        name = sim_name(sim.sim_info)
        for affordance in allowed:
            yield
            self.stats["tested"] += 1
            self._scan_affordance(sim, context, sim, name, 0.0, affordance, {"target": "self"})

    def _scan_phone(self, sim, context):
        """Radnje telefona (sim.potential_phone_interactions). Prozor za izbor Sima resava WindowLead."""
        getter = getattr(sim, "potential_phone_interactions", None)
        if not callable(getter):
            return
        try:
            pairs = list(getter(context))
        except Exception:
            return
        for index, pair in enumerate(pairs):
            yield
            affordance = getattr(pair, "affordance", None)
            if affordance is None or not (_allowed(affordance) or _phone_picker_allowed(affordance)):
                continue
            picker = _phone_picker_allowed(affordance)
            try:
                result = pair.test(context)
            except Exception as exc:
                result = None if picker else False
                error = exc
            else:
                error = None
            use_menu = False
            if not result and picker:
                try:
                    menu_result = pair.test(_phone_context(sim))
                except Exception as exc:
                    menu_result = exc
                if menu_result is True or (not isinstance(menu_result, Exception) and menu_result):
                    use_menu = True
                else:
                    _report_phone_once(affordance, error if error is not None else result, menu_result)
                    continue
            elif not result:
                continue
            option_id = "phone:%d:%d" % (affordance.guid64, index)
            if use_menu:
                _PHONE_PIE_IDS.add(option_id)
            else:
                _PHONE_PIE_IDS.discard(option_id)
            self.pairs[option_id] = pair
            option = {"id": option_id, "action": _clean_name(affordance.__name__), "object": "phone",
                      "distance": 0.0, "obj_type": "phone", "kind": (_base_names(affordance) or [""])[0],
                      "source": "phone"}
            key = _loc_hash(getattr(affordance, "display_name", None))
            if key:
                option["name_key"] = key
            self.options.append(option)

    def _scan_affordance(self, sim, context, obj, name, distance, affordance, extra=None):
        bases = _base_names(affordance)
        base_option = dict(extra or {})
        base_option.update({
            "action": _clean_name(affordance.__name__),
            "object": name,
            "distance": round(distance, 1),
            "obj_type": _target_type(obj),
            # Vrsta radnje u igri - da iz logova ucimo koje otvaraju prozore.
            "kind": bases[0] if bases else "",
        })
        # Kljucevi engleskih tekstova (bot ih prevodi iz fajla sa tekstovima igre).
        for field, key in (("name_key", _loc_hash(getattr(affordance, "display_name", None))),
                           ("object_key", object_name_key(obj))):
            if key:
                base_option[field] = key
        # Prvo brz test cele radnje - vecina odmah padne (radnje za bebe,
        # nadogradnje, obroci u pogresno doba dana), pa za njih ne pravimo
        # skupe stavke podmenija. Frizider ih ima 74, a prolazi ~17.
        try:
            if not sim.test_super_affordance(affordance, obj, context, picked_object=obj):
                return
            if not getattr(affordance, "allow_user_directed", True):
                return      # zbirna radnja: tek sada vazi (vidi _allowed)
        except Exception:
            return
        pairs = _menu_pairs(affordance, obj, context)
        if pairs is None:
            # Igra ne daje stavke menija - radnja se zadaje direktno.
            self.options.append(dict(base_option, id="%d:%d" % (obj.id, affordance.guid64)))
            return

        added = 0
        for index, pair in enumerate(pairs):
            # Stavka ulazi ako je igra dozvoljava - kao u meniju igre. (Kako igra
            # pamti izbor iz podmenija zavisi od vrste radnje; AOP ga nosi sam.)
            try:
                if not pair.test(context):
                    continue
            except Exception:
                continue
            option_id = "%d:%d:%d" % (obj.id, affordance.guid64, index)
            self.pairs[option_id] = pair
            option = dict(base_option, id=option_id)
            choice = _pair_choice(pair)
            choice_key = _loc_hash(getattr(_pair_row(pair), "name", None))
            if choice_key:
                option["choice_key"] = choice_key
            recipe_level, recipe_skill = recipe_requirement(pair)
            if recipe_level is not None:
                option["recipe_level"] = recipe_level
            if recipe_skill:
                option["recipe_skill"] = recipe_skill
            if choice:
                option["action"] += ": " + choice
            elif _is_submenu(affordance):
                option["action"] += " #%d" % (index + 1)
            self.options.append(option)
            self.stats["from_menu"] += 1
            added += 1
            if added >= MAX_SUBITEMS:
                break


# Korak C: najvise ovoliko miksera po Simu u listi (kategorije ravnomerno). Bot ih jos suzi po osobi.
MAX_SOCIALS_PER_PERSON = 40
# Radnje telefona koje otvaraju prozor za izbor, a ipak se nude: prozor resava WindowLead (izbor Sima, usluga).
PHONE_PICKERS_ALLOWED = ("phonepickerchat", "phonepickertext", "phonepickerinviteover", "phonepickerprankcall",
                         "phonepickservicesstartservices")


def _phone_picker_allowed(affordance):
    if blocked_reason(affordance) != "picker window":
        return False
    return affordance.__name__.lower().replace("_", "").replace(" ", "") in PHONE_PICKERS_ALLOWED


def mixer_aops(generator, target, context):
    """Mikseri jedne drustvene radnje kao u meniju igre: (aop, rezultat testa).

    U igri je potential_pie_menu_sub_interactions_gen(target, context, scoring_gsi_handler, **parametri) i daje
    parove (aop, rezultat) - ChoiceMenu.add_potential_aops ih ne testira ponovo. Stavka bez para (starija igra)
    dobija svoj test.
    """
    for item in generator(target, context, None):
        if isinstance(item, tuple) and len(item) == 2:
            yield item
        else:
            yield item, item.test(context)


def pie_category(affordance):
    """guid64 kategorije kruznog menija za radnju (mikser), kao tekst, ili None."""
    category = None
    getter = getattr(affordance, "get_pie_menu_category", None)
    if callable(getter):
        try:
            category = getter()
        except Exception:
            category = None
    category = category or getattr(affordance, "category", None)
    guid = getattr(category, "guid64", None)
    return str(guid) if guid is not None else None


def _balanced(found, limit):
    """Najvise `limit` (par, kategorija), redom po kategorijama (ne prvih `limit` iz jedne)."""
    groups = {}
    for pair, category in found:
        groups.setdefault(category, []).append((pair, category))
    picked, queues = [], list(groups.values())
    while queues and len(picked) < limit:
        for queue in list(queues):
            if not queue:
                queues.remove(queue)
                continue
            picked.append(queue.pop(0))
            if len(picked) >= limit:
                break
    return picked


def offer_pairs(pairs, keep=()):
    """Lista je poslata botu (ili ispisana u lumi.options) - od sada se zadaje iz nje.

    keep: id-jevi sa prosle liste koji jos vaze (ticker.OFFER_GRACE_SECONDS) - njihovi parovi ostaju.
    """
    global _OFFERED_PAIRS
    kept = dict((k, _OFFERED_PAIRS[k]) for k in keep if k in _OFFERED_PAIRS and k not in pairs)
    _OFFERED_PAIRS = dict(pairs, **kept) if kept else pairs


def available_actions(sim_info):
    """Cela lista odjednom, za lumi.options (tada kratko zastajanje ne smeta)."""
    scan = OptionScan(sim_info)
    scan.step(budget_seconds=None)
    offer_pairs(scan.pairs)
    return scan.options, scan.stats


# ---------------------------------------------------------------- izvestaj pokrivenosti (lumi.coverage, korak B)
#
# Samo cita: sve radnje na svim predmetima na placu, na Simovima i na telefonu, i sva stanja predmeta (sa svim
# mogucim vrednostima). Ne testira radnje, ne zadaje, ne pauzira - radi u delovima kao OptionScan.

COVERAGE_OBJECTS_PER_STEP = 5


def _state_names(obj):
    """[(ime stanja, ime trenutne vrednosti, [sve moguce vrednosti])] za predmet."""
    comp = getattr(obj, "state_component", None)
    table = getattr(comp, "_states", None) if comp is not None else None
    if not isinstance(table, dict):
        return []
    rows = []
    for state, value in table.items():
        everything = getattr(state, "values", None)
        try:
            everything = everything() if callable(everything) else everything
            names = [getattr(v, "__name__", str(v)) for v in (everything or ())]
        except Exception:
            names = []
        rows.append((getattr(state, "__name__", str(state)), getattr(value, "__name__", str(value)), names))
    return rows


class CoverageScan:
    """Izvestaj pokrivenosti u delovima; data je gotov recnik kad step() vrati True."""

    def __init__(self, sim_info):
        import time

        self.done = False
        self.data = {"objects": [], "sims": [], "phone": [], "states": {}, "errors": {},
                     "stats": {"objects": 0, "actions": 0, "steps": 0, "max_step_ms": 0, "ms": 0}}
        self._busy = 0.0
        self._started = time.monotonic()
        self._sim = sim_info.get_sim_instance()
        if self._sim is None:
            self.data["errors"]["sim"] = "Sim nije na lotu"
            self.done = True
            self._work = iter(())
            return
        self._context = _context(self._sim)
        self._work = self._run()

    def step(self, budget_seconds=SCAN_STEP_SECONDS):
        import time

        if self.done:
            return True
        started = time.perf_counter()
        while True:
            try:
                next(self._work)
            except StopIteration:
                self.done = True
                break
            except Exception as exc:
                self.data["errors"]["scan"] = "%s: %s" % (type(exc).__name__, str(exc)[:200])
                self.done = True
                break
            if budget_seconds is not None and time.perf_counter() - started >= budget_seconds:
                break
        spent = time.perf_counter() - started
        self._busy += spent
        stats = self.data["stats"]
        stats["steps"] += 1
        stats["ms"] = int(self._busy * 1000)
        stats["max_step_ms"] = max(stats["max_step_ms"], int(spent * 1000))
        if self.done:
            stats["seconds"] = round(time.monotonic() - self._started, 1)
        return self.done

    def _row(self, obj, affordance, **extra):
        row = {"action": _clean_name(affordance.__name__), "object": object_name(obj), "obj_type": _target_type(obj),
               "kind": (_base_names(affordance) or [""])[0], "mod_blocked": blocked_reason(affordance)}
        for field, key in (("name_key", _loc_hash(getattr(affordance, "display_name", None))),
                           ("object_key", object_name_key(obj))):
            if key:
                row[field] = key
        row.update(extra)
        self.data["stats"]["actions"] += 1
        return row

    def _run(self):
        sim, context, data = self._sim, self._context, self.data
        seen_types = set()
        for index, obj in enumerate(list(services.object_manager().get_all())):
            if index % COVERAGE_OBJECTS_PER_STEP == 0:
                yield
            if obj is sim or getattr(obj, "is_sim", False) or not _on_active_lot(obj):
                continue
            try:
                states = _state_names(obj)
                for state, value, everything in states:
                    entry = data["states"].setdefault(state, {"now": [], "all": everything})
                    if value not in entry["now"]:
                        entry["now"].append(value)
                kind = type(obj).__name__
                special = bool(states) and any(value != (everything or [value])[0] for _, value, everything in states)
                if kind in seen_types and not special:
                    continue
                seen_types.add(kind)
                data["stats"]["objects"] += 1
                for affordance in _affordances(obj, context):
                    data["objects"].append(self._row(obj, affordance))
            except Exception as exc:
                data["errors"]["object %s" % getattr(obj, "id", "?")] = str(exc)[:200]
        yield
        try:
            others = [s.get_sim_instance() if hasattr(s, "get_sim_instance") else s
                      for s in services.sim_info_manager().instanced_sims_gen()]
        except Exception as exc:
            others = []
            data["errors"]["sims"] = str(exc)[:200]
        targets = [(sim, "self")] + [(other, "other") for other in others if other is not None and other is not sim]
        for target, who in targets:
            yield
            try:
                for affordance in _affordances(target, context):
                    data["sims"].append(self._row(target, affordance, target=who))
                    if who != "other":
                        continue
                    # Mikseri (Friendly, Funny...) - bez testa radnje, kao i ostatak izvestaja.
                    generator = getattr(affordance, "potential_pie_menu_sub_interactions_gen", None)
                    if generator is None:
                        continue
                    yield
                    for pair, _ in mixer_aops(generator, target, context):
                        mixer = getattr(pair, "affordance", None)
                        if mixer is not None:
                            data["sims"].append(self._row(target, mixer, target=who, category=pie_category(mixer)))
            except Exception as exc:
                data["errors"]["sim %s" % who] = str(exc)[:200]
        yield
        try:
            for aop in sim.potential_phone_interactions(context):
                affordance = getattr(aop, "affordance", None)
                if affordance is not None:
                    data["phone"].append(self._row(sim, affordance, source="phone"))
        except Exception as exc:
            data["errors"]["phone"] = str(exc)[:200]


# Radnje koje se nikad ne prekidaju da bi se ubacila druga (spavanje ima
# posebno budjenje). Namerno siroko - bolje ne prekinuti nego prekinuti jelo.
# CELE reci imena (name_words): ranije je 'eat' kao deo teksta cuvao i 'seating' (sedenje uz jelo) - to
# ostaje namerno ('seating', 'sit'). Kucni poslovi (tanjir, ciscenje, popravka) se ne prekidaju: proba
# 2026-11-26 - stop_leisure je otkazao bas tanjir koji su ruke upravo stavile u red.
ESSENTIAL_WORDS = frozenset((
    "sleep", "sleeping", "nap", "napping", "snack", "eat", "eating", "meal", "cook", "cooking", "consume", "food",
    "toilet", "shower", "bath", "bathe", "bathtub", "work", "career", "school", "homework", "travel",
    "cleanup", "dish", "dishes", "clean", "repair", "unclog", "mop", "puddle", "trash", "collect",
    "seating", "sit",
))


def _running_and_queued(sim):
    items = list(tuple(sim.si_state)) if sim.si_state is not None else []
    if sim.queue is not None:
        items += list(tuple(sim.queue))
    return items


# TV je zabava i kad kanal ima 'cooking' u imenu ('tv WatchCooking'): bez ovoga tanjir opet ceka iza TV-a.
LEISURE_FIRST_WORDS = frozenset(("tv", "television", "watch"))


def _is_leisure(interaction):
    found = name_words(interaction.affordance.__name__)
    return bool(found & LEISURE_FIRST_WORDS) or not found & ESSENTIAL_WORDS


def _keeps(keep):
    """keep moze biti jedan guid64 ili vise njih (ruke: trazena radnja i ona koja je stvarno u redu)."""
    if keep is None:
        return frozenset()
    if isinstance(keep, (set, frozenset, list, tuple)):
        return frozenset(keep)
    return frozenset((keep,))


def _guid(interaction):
    guid = getattr(interaction, "guid64", None)
    return guid if guid is not None else getattr(getattr(interaction, "affordance", None), "guid64", None)


def _stop_leisure(sim, keep=None):
    """Zaustavlja zabavu (TV, knjiga...) kao klik na X - da nova radnja krene odmah.

    Bez ovoga igra novu radnju samo stavi u red iza TV-a, pa Sim gleda dalje. Otkazuje i zabavu koja
    ceka u redu ISPRED nove radnje (keep = guid64 nove radnje; nje nema u redu - onda sve iz reda),
    a samu novu radnju nikad.
    """
    from interactions.interaction_finisher import FinishingType

    kept = _keeps(keep)
    queued = list(tuple(sim.queue)) if getattr(sim, "queue", None) is not None else []
    if kept:
        at = next((i for i, item in enumerate(queued) if _guid(item) in kept), None)
        if at is not None:
            queued = queued[:at]
    stopped = []
    for interaction in list(tuple(sim.si_state)) + queued:
        if _guid(interaction) in kept:
            continue
        if not _is_leisure(interaction):
            continue
        name = interaction.affordance.__name__
        interaction.cancel(FinishingType.USER_CANCEL, "LUMI Sims bot")
        stopped.append(_clean_name(name))
    return stopped


def push_action(sim_info, option_id, interrupt=False):
    """Zadaje radnju iz liste. interrupt=True prvo zaustavi zabavu. Vraca (uspelo, opis)."""
    sim = sim_info.get_sim_instance()
    if sim is None:
        return False, "Sim nije na lotu"

    pair = _OFFERED_PAIRS.get(option_id)
    if pair is not None:
        context = _phone_context(sim) if option_id in _PHONE_PIE_IDS else None
        return _execute_pair(sim, pair, interrupt, context)
    parts = option_id.split(":")
    if len(parts) != 2:
        return False, "lista radnji je zastarela - sacekaj novu"
    try:
        obj_id, affordance_id = (int(part) for part in parts)
    except ValueError:
        return False, "neispravan id"
    obj = services.object_manager().get(obj_id)
    if obj is None:
        return False, "predmet vise ne postoji"
    affordance = services.get_instance_manager(Types.INTERACTION).get(affordance_id)
    if affordance is None:
        return False, "radnja ne postoji"

    # Ista radnja dva puta u redu = Sim je posle ponavlja (npr. 6 uzina zaredom).
    if any(getattr(item, "guid64", None) == affordance.guid64 for item in _running_and_queued(sim)):
        return True, "vec radi ili ceka u redu"

    context = _context(sim)
    test = sim.test_super_affordance(affordance, obj, context, picked_object=obj)
    if not test:
        return False, "igra ne dozvoljava: %s" % (getattr(test, "reason", None) or test)
    stopped = _stop_leisure(sim, keep=affordance.guid64) if interrupt else []
    result = sim.push_super_affordance(affordance, obj, context, picked_object=obj)
    note = (" (zaustavljeno: %s)" % ", ".join(stopped)) if stopped else ""
    return bool(result), str(result) + note


def _execute_pair(sim, pair, interrupt, context=None):
    """Kao klik na stavku menija - ukljucujuci izbor iz podmenija (po uzoru na S4CL)."""
    affordance = pair.affordance
    if any(getattr(item, "guid64", None) == affordance.guid64 for item in _running_and_queued(sim)):
        return True, "vec radi ili ceka u redu"
    context = context or _context(sim)
    test = pair.test(context)
    if not test:
        return False, "igra ne dozvoljava: %s" % (getattr(test, "reason", None) or test)
    stopped = _stop_leisure(sim, keep=affordance.guid64) if interrupt else []
    result = pair.test_and_execute(context)
    note = (" (zaustavljeno: %s)" % ", ".join(stopped)) if stopped else ""
    return bool(result), str(result) + note


def hold_pairs(option_ids):
    """{id: par ili None} - ticker ih drzi uz grupu, jer nova lista radnji zameni _OFFERED_PAIRS."""
    return {option_id: _OFFERED_PAIRS.get(option_id) for option_id in option_ids}


def action_target(option_id, pair=None):
    """Meta radnje: {'id', 'type', 'name', 'level'} ili None kad predmeta nema.

    Radnja telefona nema metu za ruke (korak C, odluka 1): ikonicu telefona danas zadaje mod.
    """
    if str(option_id).startswith("phone:"):
        return None
    obj = getattr(pair, "target", None) if pair is not None else None
    if obj is None:
        try:
            obj = services.object_manager().get(int(str(option_id).split(":")[0]))
        except (ValueError, TypeError):
            obj = None
    if obj is None:
        return None
    obj = getattr(obj, "part_owner", None) or obj  # deo predmeta (npr. sedista): meni i kamera koriste vlasnika
    target = {"id": obj.id, "type": _target_type(obj), "name": _thing_name(obj),
              "level": getattr(obj, "level", None)}
    try:
        target["pos"] = _xyz(obj.position)  # bot racuna gde je meta na ekranu
    except Exception:
        pass
    return target


def object_position(obj_id):
    """[x, y, z] predmeta ili Sima (Sim hoda, pa se cita iznova), ili None."""
    try:
        obj = services.object_manager().get(obj_id)
        return _xyz(obj.position) if obj is not None else None
    except Exception:
        return None


def sim_position(sim_info):
    """[x, y, z] aktivnog Sima (kamera ga prati), ili None kad nije na placu (posao, skola)."""
    try:
        sim = sim_info.get_sim_instance() if sim_info is not None else None
        return _xyz(sim.position) if sim is not None else None
    except Exception:
        return None


def camera_pose():
    """Kamera kako je igra poslednji put javila: {"camera": [x, y, z], "target": [x, y, z]} ili None.

    Igra (camera.update, sa klijenta) drzi polozaj kamere i tacku u koju gleda u modulu camera;
    ugla vidnog polja tu nema - bot ga uci iz pogodaka.
    """
    try:
        import camera

        position = getattr(camera, "_camera_position", None)
        target = getattr(camera, "_target_position", None)
        if position is None or target is None:
            return None
        return {"camera": _xyz(position), "target": _xyz(target)}
    except Exception:
        return None


def sim_on_lot(sim_id):
    """Da li je Sim (id kao tekst ili broj) jos u svetu, kao instanca (nije otisao sa placa)."""
    try:
        wanted = int(sim_id)
        return any(getattr(sim, "id", None) == wanted or getattr(sim, "sim_id", None) == wanted
                   for sim in services.sim_info_manager().instanced_sims_gen())
    except Exception:
        return True     # ne zna se - ponasanje kao do sada


def object_exists(object_id):
    """Da li predmet (ili Sim) sa tim id-jem jos postoji u svetu."""
    try:
        return services.object_manager().get(int(object_id)) is not None
    except Exception:
        return True     # ne zna se - bolje ponasanje kao do sada


BROKEN_VALUE_WORDS = ("broken", "unavailable")


def object_broken(object_id):
    """Predmet je jos pokvaren (vrednost stanja 'Broken'/'Unavailable'); None kad se ne zna."""
    try:
        obj = services.object_manager().get(int(object_id))
    except Exception:
        return None
    if obj is None:
        return None
    values = [v.lower() for v in state_values(obj)]
    return any(word in v and "unbroken" not in v for v in values for word in BROKEN_VALUE_WORDS)


BROKEN_STATES = frozenset(("brokenstate_broken", "brokenness_broken"))


def object_unusable(object_id):
    """Predmet je sigurno pokvaren (tacna imena stanja iz igre); u nedoumici False.

    Proba 30.11. 17:11: object_broken trazi rec 'broken' bilo gde u imenu i ispravan WC je proglasio pokvarenim.
    """
    try:
        obj = services.object_manager().get(int(object_id))
    except Exception:
        return False
    return obj is not None and any(v.lower() in BROKEN_STATES for v in state_values(obj))


def push_held(sim_info, option_id, pair, interrupt=False):
    """Rezerva moda za radnju koju ruke nisu stavile u red: sa sacuvanim parom ili iz liste."""
    if pair is None:
        return push_action(sim_info, option_id, interrupt)
    sim = sim_info.get_sim_instance()
    if sim is None:
        return False, "Sim nije na lotu"
    return _execute_pair(sim, pair, interrupt)


def stop_leisure(sim_info, keep=None):
    """Zaustavlja zabavu (TV...) posle radnje koju su ruke stavile u red (keep = njen guid64). Vraca imena."""
    sim = sim_info.get_sim_instance()
    if sim is None or sim.si_state is None:
        return []
    return _stop_leisure(sim, keep)


def queued_actions(sim_info):
    """Radnje koje cekaju u redu (ikonice gore levo)."""
    sim = sim_info.get_sim_instance()
    if sim is None or sim.queue is None:
        return []
    return [_clean_name(type(item).__name__) for item in tuple(sim.queue)]


def cancel_running(sim_info, word):
    """Prekida radnje ciji naziv sadrzi rec (npr. 'sleep' = probudi Sima).

    Isto kao kad igrac klikne X na radnji (FinishingType.USER_CANCEL), po uzoru
    na S4CL cancel_interaction. Vraca (uspelo, opis).
    """
    from interactions.interaction_finisher import FinishingType

    sim = sim_info.get_sim_instance()
    if sim is None or sim.si_state is None:
        return False, "Sim nije na lotu"
    cancelled = []
    for interaction in tuple(sim.si_state):
        name = interaction.affordance.__name__
        if word.lower() in name.lower():
            interaction.cancel(FinishingType.USER_CANCEL, "LUMI Sims bot")
            cancelled.append(_clean_name(name))
    if not cancelled:
        return False, "Sim ne radi nista sa '%s'" % word
    return True, "prekinuto: " + ", ".join(cancelled)


# ---------------------------------------------------------------- tajmer i kuke


def start_repeating_timer(owner, callback, sim_minutes=1):
    """Poziva callback() na svakih N minuta vremena u igri, u glavnom toku igre.

    Vreme u igri stoji dok je igra pauzirana, pa tada nema ni poziva.
    Vraca rucku za stop_timer.
    """
    import alarms
    import clock

    return alarms.add_alarm(
        owner,
        clock.interval_in_sim_minutes(sim_minutes),
        lambda _handle: callback(),
        repeating=True,
    )


def start_real_time_timer(owner, callback, seconds):
    """Poziva callback() na svakih N stvarnih sekundi, u glavnom toku igre.

    Za razliku od start_repeating_timer ne zavisi od brzine igre (na normalnoj
    brzini minut u igri traje ~1.5 s). Isti poziv kao u modovima sa MTS-a.
    """
    import alarms
    import clock

    return alarms.add_alarm_real_time(
        owner,
        clock.interval_in_real_seconds(seconds),
        lambda _handle: callback(),
        repeating=True,
        use_sleep_time=True,
        cross_zone=False,
    )


def stop_timer(handle):
    import alarms

    alarms.cancel_alarm(handle)


def on_zone_ready(callback):
    """callback() posle svakog ekrana za ucitavanje - ucitan sejv ili putovanje.

    Isto mesto koje koristi S4CL (Zone.on_loading_screen_animation_finished).
    Greska u callback-u ne sme da pokvari ucitavanje igre.
    """
    import functools

    from zone import Zone

    from . import log

    original = Zone.on_loading_screen_animation_finished
    if getattr(original, "_lumi_hook", False):
        return  # vec zakaceno (npr. posle lumi.reload) - kuka sama nalazi nov tajmer

    @functools.wraps(original)
    def wrapped(self, *args, **kwargs):
        result = original(self, *args, **kwargs)
        try:
            callback()
        except Exception:
            log.exception("Greska posle ucitavanja zone.")
        return result

    wrapped._lumi_hook = True
    Zone.on_loading_screen_animation_finished = wrapped


# ---------------------------------------------------------------- prozori igre
#
# Neki dogadjaji (npr. "Bathroom Cash" dok je Sim u skoli) otvore prozor sa
# izborom i igra stoji dok igrac ne klikne. Na strimu nema igraca, pa mod
# odgovara umesto njega - kao ugradjena komanda ui.dialog.auto_respond: prozor
# se ni ne prikaze, a odgovor ide istim putem kao klik (dialog_respond).
# Tekst prozora postoji samo u UI-ju igre; Python vidi samo ko ga je otvorio.

# Prozori koji ne zaustavljaju igru ili traze vise od klika - njih ne diramo.
DIALOG_SKIP_WORDS = ("Notification", "Picker", "TextInput")


def on_dialog_shown(callback):
    """callback(dialog) pre nego sto igra prikaze prozor. Ako vrati True, mod je
    odgovorio i prozor se ne prikazuje. Greska -> prozor se prikaze kao i inace."""
    import functools

    from ui.ui_dialog_service import UiDialogService

    from . import log

    original = UiDialogService.dialog_show
    if getattr(original, "_lumi_hook", False):
        return  # vec zakaceno - callback sam nalazi nov TICKER

    @functools.wraps(original)
    def wrapped(self, *args, **kwargs):
        dialog = args[0] if args else kwargs.get("dialog")
        try:
            if dialog is not None and callback(dialog):
                return None
        except Exception:
            log.exception("Prozor igre nije obradjen - prikazuje se igracu.")
        return original(self, *args, **kwargs)

    wrapped._lumi_hook = True
    UiDialogService.dialog_show = wrapped


def _loc_hash(value):
    """Kljuc teksta u tabelama igre (tekst na engleskom je samo u UI-ju)."""
    try:
        if callable(value):
            value = value()
        key = getattr(value, "hash", None)
        return "0x%08X" % key if key else None
    except Exception:
        return None


def _dialog_responses(dialog):
    gen = getattr(dialog, "_get_responses_gen", None)
    responses = list(gen()) if callable(gen) else list(getattr(dialog, "responses", None) or ())
    return [r for r in responses if getattr(r, "dialog_response_id", None) is not None]


def _dialog_source(dialog):
    """Ko ceka odgovor (npr. dogadjaj u skoli) - imena iz koda igre."""
    names = []
    for fn in list(getattr(dialog, "_listeners", None) or ())[:3]:
        owner = getattr(fn, "__self__", None)
        if owner is not None:
            names.append("%s.%s" % (type(owner).__name__, getattr(fn, "__name__", "?")))
        else:
            names.append(getattr(fn, "__qualname__", repr(fn))[:80])
    return names


def _cancel_response_id():
    try:
        from ui.ui_dialog import ButtonType

        return int(ButtonType.DIALOG_RESPONSE_CANCEL)
    except Exception:
        return None


MAX_LOC_DEPTH = 3   # ugnezdeni tekst u tekstu (natpis 'Have Dinner' -> '{recept} (3)' -> recept)


def _loc_text(value, depth=0):
    """Tekst iz igre: kljuc u tabelama igre i delovi koje nosi sa sobom (sirov tekst, imena, brojevi).

    Vraca {"key": "0x...", "tokens": [...]} ili None. Bot iz toga slaze engleski tekst. Deo koji je i sam tekst
    igre nosi svoje delove (proba 27.11: bez njih je natpis recepta bio '… (3)' i ruke ga nisu nasle).
    """
    try:
        if callable(value):
            value = value()
        if value is None:
            return None
        out = {}
        key = getattr(value, "hash", None)
        if key:
            out["key"] = "0x%08X" % key
        tokens = []
        for token in list(getattr(value, "tokens", None) or ())[:4]:
            raw = getattr(token, "raw_text", "") or ""
            if not raw:
                raw = " ".join(p for p in (getattr(token, "first_name", ""), getattr(token, "last_name", "")) if p)
            if not raw:
                inner = getattr(token, "text_string", None)
                if getattr(inner, "hash", None):
                    nested = _loc_text(inner, depth + 1) if depth < MAX_LOC_DEPTH else None
                    raw = nested or {"key": "0x%08X" % inner.hash}
            if not raw and getattr(token, "number", 0):
                raw = "%g" % token.number
            tokens.append(raw[:120] if isinstance(raw, str) else raw)
        if not tokens and getattr(value, "raw", None):  # lazna igra u testovima
            tokens.append(str(value.raw))
        if tokens:
            out["tokens"] = tokens
        return out or None
    except Exception:
        return None


MAX_WINDOW_ROWS = 150  # prozor sa receptima ima ~75 redova (svaka velicina je red)


def _definition_name_key(def_id):
    """Kljuc imena predmeta iz kataloga, za redove koji nose samo broj predmeta."""
    try:
        definition = services.definition_manager().get(def_id)
    except Exception:
        return None
    for attr in ("catalog_name_key", "name"):
        key = getattr(definition, attr, None)
        if isinstance(key, int) and key > 0:
            return "0x%08X" % (key & 0xFFFFFFFF)
    return None


def _row_info(row, index):
    """Jedan red prozora za izbor: sta pise i da li sme da se izabere."""
    option_id = getattr(row, "option_id", None)
    info = {"id": index if option_id is None else int(option_id),
            "enabled": bool(getattr(row, "is_enable", True))}
    name = _loc_text(getattr(row, "name", None))
    if name:
        info["name"] = name
    sim_id = getattr(row, "sim_id", None)
    if sim_id:
        sim = services.sim_info_manager().get(sim_id)
        if sim is not None:
            info["sim"] = sim_name(sim)
    def_id = getattr(row, "def_id", None)
    if def_id:
        key = _definition_name_key(def_id)
        if key:
            info["def"] = key
    for attr in ("price", "cost"):
        value = getattr(row, attr, None)
        if isinstance(value, (int, float)) and value:
            info["price"] = value
    if getattr(row, "is_selected", False) or getattr(row, "select_default", False):
        info["selected"] = True
    tag = getattr(row, "tag", None)
    if hasattr(tag, "__name__"):
        info["tag"] = tag.__name__[:60]
    # Recepti: red se na ekranu prvo rasiri, pa se bira velicina porcije - svaka
    # velicina je poseban red sa svojim natpisom (RecipePickerRow.display_name) [kod igre].
    serving = _loc_text(getattr(row, "display_name", None))
    if serving:
        info["serving"] = serving
    linked = getattr(row, "linked_option_ids", None)
    if linked:
        info["linked"] = [int(option) for option in list(linked)[:8]]
    if getattr(row, "visible_as_subrow", None) is not None:
        info["subrow"] = bool(row.visible_as_subrow)
    if not info["enabled"]:
        why = _loc_text(getattr(row, "row_tooltip", None))  # zasto ne moze (igra to pise u oblacicu)
        if why:
            info["why"] = why
    return info


def _window_inputs(dialog):
    """Polja za tekst u prozoru: imena pod kojima igra ocekuje unos."""
    names = list(getattr(dialog, "lumi_inputs", None) or ())
    try:
        names += [n for n in (getattr(dialog, "text_inputs", None) or {}) if n not in names]
    except TypeError:
        pass
    return [{"name": str(name)} for name in names]


def _window_type(kinds, dialog):
    """'notification' (ne ceka odgovor), 'picker', 'text' ili 'choice' (dugmici)."""
    if any("Notification" in k for k in kinds):
        return "notification"
    if any("TextInput" in k for k in kinds):
        return "text"
    if any("Picker" in k for k in kinds) or hasattr(dialog, "picker_rows"):
        return "picker"
    return "choice"


def describe_dialog(dialog):
    """Sve sto se o prozoru moze saznati, plus da li mod sme da odgovori (answerable)."""
    kinds = [type(dialog).__name__] + _base_names(type(dialog))
    owner = getattr(dialog, "owner", None)
    info = {
        "id": getattr(dialog, "dialog_id", None),
        "type": _window_type(kinds, dialog),
        "kind": kinds[0],
        "bases": kinds[1:5],
        "owner": sim_name(owner) if owner is not None and hasattr(owner, "first_name") else None,
        "source": _dialog_source(dialog),
        "title": _loc_hash(getattr(dialog, "title", None)),
        "text": _loc_hash(getattr(dialog, "text", None)),
        "choices": [],
        "cancel_id": _cancel_response_id(),
    }
    skip = next((w for w in DIALOG_SKIP_WORDS if any(w in k for k in kinds)), None)
    if skip:
        info["answerable"], info["why"] = False, "vrsta prozora (%s)" % skip
        return info
    if services.current_zone() is None:
        info["answerable"], info["why"] = False, "nije ucitan sejv"
        return info
    info["choices"] = [{"id": int(r.dialog_response_id), "text": _loc_hash(getattr(r, "text", None))}
                       for r in _dialog_responses(dialog)]
    info["answerable"] = bool(info["choices"])
    if not info["answerable"]:
        info["why"] = "nema ponudjenih odgovora"
    return info


def answer_dialog(dialog, response_id):
    """Odgovor kao da je igrac kliknuo. Vraca (uspelo, opis)."""
    service = services.ui_dialog_service()
    active = getattr(service, "_active_dialogs", None)
    if isinstance(active, dict) and hasattr(service, "dialog_respond"):
        # Isti put kao klik: prozor se upise kao otvoren, pa mu se odgovori.
        active[dialog.dialog_id] = dialog
        if service.dialog_respond(dialog.dialog_id, response_id):
            return True, "dialog_respond"
        active.pop(dialog.dialog_id, None)
        return False, "igra nije prihvatila odgovor %s" % response_id
    dialog.respond(response_id)
    return True, "respond"


# ---------------------------------------------------------------- vidljivi prozori (faza R)
#
# Kad LUMI igra pravim misem, prozor se prikaze kao igracu i ostaje otvoren dok
# ga "ruke" ne rese. Mod botu opise sta u prozoru pise, a kroz kuke ispod vidi
# sta je igra stvarno primila (klik u prozoru stize istim putem kao komande
# ui.dialog.pick_result / text_input / respond) [kod igre].

def ok_response_id():
    try:
        from ui.ui_dialog import ButtonType

        return int(ButtonType.DIALOG_RESPONSE_OK)
    except Exception:
        return None


def _dialog_loc(dialog, value):
    """Tekst prozora sa popunjenim imenima, kao sto ga igra salje na ekran."""
    if value is None:
        return None
    build = getattr(dialog, "_build_localized_string_msg", None)
    if callable(build):
        try:
            return _loc_text(build(value))
        except Exception:
            pass
    return _loc_text(value)


def _dialog_sender(dialog):
    """Ime Sima koji zove ili pise. Igra ga drzi u _target_sim_id (drama_scheduler: _sender_sim_info.id), a vlasnik
    prozora je nas Sim. None kad prozor nema posiljaoca."""
    sim_id = getattr(dialog, "_target_sim_id", None)
    if not sim_id:
        return None
    try:
        owner = getattr(dialog, "owner", None)
        if getattr(owner, "id", None) == sim_id:
            return None
        info = services.sim_info_manager().get(sim_id)
        return sim_name(info) if info is not None else None
    except Exception:
        return None


def describe_window(dialog, info=None):
    """Pun opis prozora koji ostaje otvoren: tekst, redovi, polja i dugmici - za LUMI i za ruke."""
    info = dict(info if info is not None else describe_dialog(dialog))
    info["title_text"] = _dialog_loc(dialog, getattr(dialog, "title", None))
    info["body_text"] = _dialog_loc(dialog, getattr(dialog, "text", None))
    info["ok_id"] = ok_response_id()
    info["caller"] = _dialog_sender(dialog)
    try:
        info["choices"] = [{"id": int(r.dialog_response_id), "text": _loc_hash(getattr(r, "text", None)),
                            "label": _dialog_loc(dialog, getattr(r, "text", None))}
                           for r in _dialog_responses(dialog)]
    except Exception:
        info["choices"] = []
    if info["type"] == "picker":
        rows = list(getattr(dialog, "picker_rows", None) or ())
        info["rows"] = [_row_info(row, index) for index, row in enumerate(rows[:MAX_WINDOW_ROWS])]
        info["row_count"] = len(rows)
        for attr in ("min_selectable", "max_selectable"):
            value = getattr(dialog, attr, None)
            if isinstance(value, int):
                info[attr] = value
    elif info["type"] == "text":
        info["inputs"] = _window_inputs(dialog)
    return info


def window_is_open(dialog):
    active = getattr(services.ui_dialog_service(), "_active_dialogs", None)
    return isinstance(active, dict) and active.get(getattr(dialog, "dialog_id", None)) is dialog


def answer_window(dialog, response_id, picks=None, text=None):
    """Odgovor na otvoren prozor istim putem kao klik: prvo tekst i izbor, pa dugme.

    Igra posle odgovora sama zatvara prozor na ekranu. Vraca (uspelo, opis).
    """
    service = services.ui_dialog_service()
    if not window_is_open(dialog):
        return False, "prozor vise nije otvoren"
    dialog_id = dialog.dialog_id
    for name, value in (text or {}).items():
        service.dialog_text_input(dialog_id, str(name), str(value))
    if picks is not None and not service.dialog_pick_result(dialog_id, [int(p) for p in picks]):
        return False, "igra nije prihvatila izbor %s" % (list(picks),)
    if service.dialog_respond(dialog_id, response_id):
        return True, "dialog_respond"
    return False, "igra nije prihvatila odgovor %s" % response_id


# Sta igra javlja kad stigne odgovor na prozor. Kuke se kace jednom po pokretanju
# igre, a sta rade nalazi se pri svakom pozivu - tako lumi.reload menja ponasanje
# bez izlaska iz igre.
_DIALOG_EVENTS = {"callback": None, "guard": None}
_DIALOG_EVENT_METHODS = {
    "dialog_pick_result": "pick",
    "dialog_pick_result_def_ids_and_counts": "pick_defs",
    "dialog_text_input": "text",
    "dialog_respond": "respond",
}


def _plain(value):
    if isinstance(value, (list, tuple, set, frozenset)):
        return [_plain(v) for v in list(value)[:20]]
    if isinstance(value, (bool, int, float, str)) or value is None:
        return value
    return str(value)[:80]


def _dialog_event(name, args, kwargs):
    """Dogadjaj iz argumenata poziva (bez 'ok' - to se zna tek posle poziva)."""
    values = list(args)
    event = {"what": _DIALOG_EVENT_METHODS.get(name, name),
             "id": values[0] if values else kwargs.get("dialog_id")}
    rest = values[1:]
    if name == "dialog_pick_result":
        event["picks"] = _plain(rest[0] if rest else kwargs.get("picked_results", []))
        recipe_id = kwargs.get("recipe_id", rest[3] if len(rest) > 3 else None)
        if recipe_id is not None:
            event["recipe_id"] = _plain(recipe_id)
    elif name == "dialog_pick_result_def_ids_and_counts":
        event["defs"] = _plain(rest[0] if rest else kwargs.get("picked_def_ids", []))
    elif name == "dialog_text_input":
        event["name"] = _plain(rest[0] if rest else kwargs.get("text_input_name"))
        event["value"] = _plain(rest[1] if len(rest) > 1 else kwargs.get("text_input_value"))
    elif name == "dialog_respond":
        event["response"] = _plain(rest[0] if rest else kwargs.get("response"))
    return event


def _dialog_call(name, original, service, args, kwargs):
    callback = _DIALOG_EVENTS["callback"]
    if callback is None:
        return original(service, *args, **kwargs)
    event = None
    try:
        event = _dialog_event(name, args, kwargs)
        guard = _DIALOG_EVENTS.get("guard")
        if guard is not None and not _guard_allows(guard, event):
            # Cuvar: ovo nije ono sto je LUMI izabrala - igra to ne dobija.
            callback(dict(event, ok=False, ignored=True))
            return False
    except Exception:
        from . import log

        log.exception("Odgovor na prozor nije zabelezen.")
    result = original(service, *args, **kwargs)
    if event is not None:
        try:
            callback(dict(event, ok=bool(result)))
        except Exception:
            from . import log

            log.exception("Odgovor na prozor nije zabelezen.")
    return result


def _guard_allows(guard, event):
    try:
        return bool(guard(event))
    except Exception:
        from . import log

        log.exception("Cuvar klika u prozoru nije uspeo - klik se pusta.")
        return True


def on_dialog_events(callback, guard=None):
    """callback(dogadjaj) kad igra primi odgovor na prozor - od igraca (klik) ili od moda.

    dogadjaj: {"what": "pick" | "pick_defs" | "text" | "respond", "id": broj prozora, "ok": ...}
    guard(dogadjaj) -> bool se zove pre igre (dogadjaj je bez "ok"): False = igra ovaj
    odgovor ne dobija, callback dobija dogadjaj sa ok=False, ignored=True.
    """
    import functools
    import sys

    from ui.ui_dialog_service import UiDialogService

    _DIALOG_EVENTS["callback"] = callback
    _DIALOG_EVENTS["guard"] = guard
    module_name = __name__

    def wrap(name):
        original = getattr(UiDialogService, name, None)
        if original is None or getattr(original, "_lumi_hook", False):
            return

        @functools.wraps(original)
        def wrapped(self, *args, **kwargs):
            handler = getattr(sys.modules.get(module_name), "_dialog_call", None)
            if handler is None:
                return original(self, *args, **kwargs)
            return handler(name, original, self, args, kwargs)

        wrapped._lumi_hook = True
        setattr(UiDialogService, name, wrapped)

    for method in _DIALOG_EVENT_METHODS:
        wrap(method)


# Probni prozori (lumi.window): pravi prozori igre, napravljeni kao u S4CL
# (CommonChooseObjectDialog, CommonInputTextDialog), da se ruke probaju odmah.
TEST_WINDOW_ROWS = ("Grilled Cheese", "Mac and Cheese", "Scrambled Eggs", "Fruit Salad",
                    "Garden Salad", "Pancakes", "Fish Tacos", "Chili Con Carne")
TEST_INPUT_NAME = "lumi_text"


def open_test_window(kind, sim_info):
    """Otvara pravi prozor igre: 'picker' (spisak), 'text' (polje za tekst) ili 'ok' (dugmici)."""
    from sims4.localization import LocalizationHelperTuning

    raw = LocalizationHelperTuning.get_raw_text

    def text(value):
        return lambda *_, **__: raw(value)

    if kind == "picker":
        from ui.ui_dialog_picker import ObjectPickerRow, UiObjectPicker

        dialog = UiObjectPicker.TunableFactory().default(
            sim_info, title=text("LUMI test"), text=text("Pick one of these."),
            min_selectable=1, max_selectable=1,
            picker_type=UiObjectPicker.UiObjectPickerObjectPickerType.OBJECT)
        for index, name in enumerate(TEST_WINDOW_ROWS):
            dialog.add_row(ObjectPickerRow(option_id=index, name=raw(name),
                                           row_description=raw("Test row %d" % (index + 1)), tag=name))
    elif kind == "text":
        dialog = _text_window_class().TunableFactory().default(
            sim_info, title=text("LUMI test"), text=text("Type a name for the book."))
    elif kind == "ok":
        from ui.ui_dialog import UiDialogOkCancel

        dialog = UiDialogOkCancel.TunableFactory().default(
            sim_info, title=text("LUMI test"), text=text("This window is a test for the hands of LUMI."))
    else:
        raise ValueError("nepoznata vrsta prozora: %s" % kind)
    dialog.show_dialog()
    return dialog


def _text_window_class():
    """Prozor sa jednim poljem za tekst. Klasa se pravi tek u igri, jer nasledjuje klasu igre."""
    from ui.ui_dialog_generic import UiDialogTextInputOkCancel

    class LumiTextWindow(UiDialogTextInputOkCancel):
        lumi_inputs = (TEST_INPUT_NAME,)

        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.text_input_responses = {}

        def on_text_input(self, text_input_name="", text_input=""):
            self.text_input_responses[text_input_name] = text_input
            return True

        def build_msg(self, text_input_overrides=None, additional_tokens=(), **kwargs):
            msg = super().build_msg(additional_tokens=(), **kwargs)
            field = msg.text_input.add()
            field.text_input_name = TEST_INPUT_NAME
            return msg

    return LumiTextWindow


def object_details(obj):
    """Dijagnostika: stanja predmeta (npr. svezina hrane), statistike i komponente.

    Nazivi atributa se razlikuju po verzijama igre, pa se sve cita oprezno -
    cilj je da iz loga vidimo gde igra drzi ono sto nam treba.
    """
    details = {"type": type(obj).__name__}
    try:
        details["attrs"] = sorted(k for k in dir(obj) if any(
            w in k.lower() for w in ("fresh", "spoil", "consum", "serving", "state", "commodit")))[:40]
    except Exception as exc:
        details["attrs"] = "GRESKA: %s" % exc

    comp = getattr(obj, "state_component", None)
    if comp is not None:
        states = {}
        for attr in ("_states", "_state_values", "states"):
            table = getattr(comp, attr, None)
            if isinstance(table, dict):
                try:
                    for state, value in table.items():
                        states[getattr(state, "__name__", str(state))[:60]] = getattr(value, "__name__", str(value))[:60]
                except Exception as exc:
                    states["GRESKA"] = str(exc)
                details["states_from"] = attr
                break
        details["states"] = states
        details["state_component_attrs"] = sorted(k for k in dir(comp) if not k.startswith("__"))[:40]

    tracker = getattr(obj, "commodity_tracker", None)
    if tracker is not None:
        values = {}
        for method in ("get_all_commodities", "all_statistics", "__iter__"):
            getter = getattr(tracker, method, None)
            if not callable(getter):
                continue
            try:
                for stat in getter():
                    value = stat.get_value() if hasattr(stat, "get_value") else getattr(stat, "value", None)
                    values[type(stat).__name__[:60]] = round(float(value), 1) if value is not None else None
                details["commodities_from"] = method
            except Exception as exc:
                values["GRESKA " + method] = str(exc)[:100]
                continue
            break
        details["commodities"] = values

    try:
        details["components"] = [type(c).__name__ for c in getattr(obj, "components", ())][:30]
    except Exception as exc:
        details["components"] = "GRESKA: %s" % exc
    return details


# Proba posle strima 3.12.: korisnik pravi kvar da vidi da li ga LUMI popravlja pre gostiju i gladi. U meniju igre
# (ni uz testingcheats) nema "Break", a igra ima debug radnju "Break Object (DEBUG)" / "Make Broken (State)".
BREAK_WORDS = ("break", "broken")
BREAK_DEBUG_WORDS = ("debug", "cheat")


def _is_break_debug(affordance):
    name = affordance.__name__.lower()
    return (any(w in name for w in BREAK_WORDS) and any(w in name for w in BREAK_DEBUG_WORDS)
            and "breakless" not in name and "upgrade" not in name)


def break_object(sim_info, word):
    """Najblizi predmet sa reci u imenu se kvari debug radnjom igre. (ime predmeta, poruka) ili (None, poruka)."""
    from . import log

    sim = sim_info.get_sim_instance()
    if sim is None:
        return None, "nema aktivnog Sima"
    context = _context(sim)
    matches = []
    for obj in services.object_manager().get_all():
        if obj is sim or getattr(obj, "is_sim", False):
            continue
        try:
            if word.lower() in object_name(obj).lower():
                matches.append((_distance(sim, obj), obj))
        except Exception:
            continue
    if not matches:
        return None, "nema predmeta sa '%s' u imenu" % word
    matches.sort(key=lambda pair: pair[0])
    obj = matches[0][1]
    seen = []
    for affordance in _affordances(obj, context) + list(getattr(obj, "_super_affordances", None) or ()):
        if affordance not in seen:
            seen.append(affordance)
    found = [a for a in seen if _is_break_debug(a)]
    if not found:
        near = [a.__name__ for a in seen if any(w in a.__name__.lower() for w in BREAK_WORDS + ("fire",))]
        log.info("lumi.break %s: nema debug radnje za kvar; slicne: %s", object_name(obj), near)
        return object_name(obj), "nema debug radnje za kvar (slicne: %s)" % (", ".join(near) or "nijedna")
    affordance = found[0]
    result = sim.push_super_affordance(affordance, obj, context, picked_object=obj)
    log.info("lumi.break %s: %s -> %s", object_name(obj), affordance.__name__, result)
    return object_name(obj), "%s -> %s" % (affordance.__name__, "ZADATO" if result else "ODBIJENO (%s)" % result)


def inspect_object(sim_info, word):
    """Dijagnostika: sve radnje najblizeg predmeta ciji naziv sadrzi rec.

    Za svaku radnju: da li je dozvoljena, sta igra daje kao stavke menija
    (i sa kojim parametrima) i da li test prolazi. Ide u log, za analizu.
    """
    sim = sim_info.get_sim_instance()
    if sim is None:
        return None, []
    context = _context(sim)
    matches = []
    for obj in services.object_manager().get_all():
        if obj is sim or getattr(obj, "is_sim", False):
            continue
        try:
            if word.lower() in object_name(obj).lower():
                matches.append((_distance(sim, obj), obj))
        except Exception:
            continue
    if not matches:
        return None, []
    matches.sort(key=lambda pair: pair[0])
    obj = matches[0][1]

    # Stanja do 8 najblizih takvih predmeta (npr. svi tanjiri: svez/pokvaren/prljav),
    # pa radnje samo najblizeg.
    report = [{"object": object_name(o), "id": o.id, "distance": round(d, 1), "details": object_details(o)}
              for d, o in matches[:8]]
    for affordance in _affordances(obj, context):
        entry = {
            "name": affordance.__name__,
            "bases": _base_names(affordance)[:4],
            "allowed": _allowed(affordance),
        }
        try:
            entry["direct_test"] = str(sim.test_super_affordance(affordance, obj, context, picked_object=obj))[:150]
        except Exception as exc:
            entry["direct_test"] = "GRESKA: %s" % exc
        pairs = _menu_pairs(affordance, obj, context)
        if pairs is None:
            entry["pairs"] = None
        else:
            entry["pair_count"] = len(pairs)
            entry["pairs"] = []
            for pair in pairs[:5]:
                params = getattr(pair, "interaction_parameters", None) or {}
                item = {
                    "params": {str(k): repr(v)[:80] for k, v in params.items()},
                    "aop": repr(pair)[:160],
                    "attrs": sorted(k for k in getattr(pair, "__dict__", {}) if not k.startswith("__"))[:20],
                }
                try:
                    item["test"] = str(pair.test(context))[:150]
                except Exception as exc:
                    item["test"] = "GRESKA: %s" % exc
                entry["pairs"].append(item)
        report.append(entry)
    return object_name(obj), report


# ---------------------------------------------------------------- istrazivanje (lumi.catalog)
#
# Samo cita: sta sve postoji u OVOJ instalaciji igre (paketi, karijere,
# vestine, mesta...), sta nudi telefon aktivnog Sima i koji placevi postoje.
# Sluzi za plan - ne menja nista u igri.

# Vrste podesavanja (tuning) cija se imena upisuju cela; ostale samo prebrojane.
CATALOG_NAMED_TYPES = (
    "CAREER", "CAREER_TRACK", "ASPIRATION", "ASPIRATION_TRACK", "TRAIT", "VENUE", "RECIPE",
    "ZONE_MODIFIER", "HOLIDAY_DEFINITION", "HOLIDAY_TRADITION", "WHIM", "CLUB_SEED",
    "SICKNESS", "LOT_DECORATION", "SOCIAL_GROUP", "AWAY_ACTION", "REWARD",
)
CATALOG_MAX_NAMES = 3000


def _tuning_classes(type_value):
    manager = services.get_instance_manager(type_value)
    if manager is None:
        return []
    table = getattr(manager, "types", None)
    if isinstance(table, dict):
        return list(table.values())
    getter = getattr(manager, "get_ordered_types", None)
    return list(getter()) if callable(getter) else []


def _proto_fields(proto, depth=0):
    """Protobuf poruka -> recnik prostih polja (za placeve u svetu)."""
    out = {}
    try:
        for field, value in proto.ListFields():
            if isinstance(value, (int, float, str, bool)):
                out[field.name] = value
            elif depth < 1 and hasattr(value, "ListFields"):
                out[field.name] = _proto_fields(value, depth + 1)
    except Exception as exc:
        out["GRESKA"] = str(exc)[:100]
    return out


def catalog(sim_info):
    """Recnik sa svim sto igra ima; svaki deo posebno, greska jednog ne rusi ostale."""
    result = {"errors": {}}

    def part(key, fn):
        try:
            result[key] = fn()
        except Exception as exc:
            result["errors"][key] = "%s: %s" % (type(exc).__name__, str(exc)[:200])

    def packs():
        import sims4.common
        return sorted(getattr(p, "name", str(p)) for p in sims4.common.get_available_packs())

    def tuning():
        counts, names = {}, {}
        for type_name in sorted(n for n in dir(Types) if n.isupper()):
            try:
                classes = _tuning_classes(getattr(Types, type_name))
            except Exception:
                continue
            if not classes:
                continue
            counts[type_name] = len(classes)
            if type_name in CATALOG_NAMED_TYPES:
                names[type_name] = sorted(c.__name__ for c in classes)[:CATALOG_MAX_NAMES]
        return {"counts": counts, "names": names}

    def skills():
        found = []
        for cls in _tuning_classes(Types.STATISTIC):
            name = cls.__name__
            if "skill" in name.lower():
                found.append({"name": name, "max_level": getattr(cls, "max_level", None)})
        return sorted(found, key=lambda s: s["name"])

    def phone():
        sim = sim_info.get_sim_instance()
        if sim is None:
            return "Sim nije na lotu"
        context = _context(sim)
        rows = []
        for aop in sim.potential_phone_interactions(context):
            affordance = getattr(aop, "affordance", None)
            row = {"name": getattr(affordance, "__name__", repr(aop))[:80],
                   "picker": bool(affordance is not None and needs_player_choice(affordance))}
            try:
                test = aop.test(context)
                row["ok"] = bool(test)
                if not test:
                    row["why"] = str(getattr(test, "reason", test))[:120]
            except Exception as exc:
                row["ok"], row["why"] = False, "GRESKA: %s" % str(exc)[:100]
            rows.append(row)
        return sorted(rows, key=lambda r: r["name"])

    def world():
        persistence = services.get_persistence_service()
        zones = []
        for proto in persistence.zone_proto_buffs_gen():
            zones.append(_proto_fields(proto))
            if len(zones) >= 300:
                break
        current = services.current_zone()
        venue_service = services.venue_service()
        active_venue = getattr(venue_service, "active_venue", None)
        return {"current_zone_id": getattr(current, "id", None),
                "active_venue": type(active_venue).__name__ if active_venue is not None else None,
                "zones": zones}

    def household():
        home = sim_info.household
        members = [{"name": sim_name(s), "age": str(getattr(s, "age", "?")),
                    "career": [type(c).__name__ for c in getattr(getattr(s, "career_tracker", None), "careers", {}).values()]
                    if getattr(s, "career_tracker", None) is not None else []}
                   for s in home.sim_info_gen()]
        return {"funds": home.funds.money, "home_zone_id": getattr(home, "home_zone_id", None),
                "members": members}

    def sims_here():
        rows = []
        for other in services.sim_info_manager().instanced_sims_gen():
            info = other.sim_info
            rows.append({"name": sim_name(info), "age": str(getattr(info, "age", "?")),
                         "in_household": info.household is sim_info.household})
        return rows

    part("packs", packs)
    part("tuning", tuning)
    part("skills", skills)
    part("phone", phone)
    part("world", world)
    part("household", household)
    part("sims_on_lot", sims_here)
    return result


# ---- svet: kamera i kruzni meni (faza R, R2.1)
#
# Proba sveta: mod pomera kameru na predmet ili Sima, cuje sta je klik pogodio i
# koji kruzni meni je server vratio, i ume da otkaze radnju koju je proba pokrenula.
# Brojeve dogadjaja (n) dodeljuje ticker, ne ovaj fajl.

WORLD_TARGET_WORDS = (("fridge", ("fridge",)), ("bed", ("bed",)), ("toilet", ("toilet",)))
WORLD_MAX_MENU_ITEMS = 80
WORLD_MAX_CATEGORY_LEVELS = 4  # kategorija stavke i njeni roditelji, najvise ovoliko nivoa


def _xyz(v):
    return [round(v.x, 2), round(v.y, 2), round(v.z, 2)]


def _thing_name(obj):
    """Ime Sima ili predmeta (None ako ga nema)."""
    if obj is None:
        return None
    try:
        if getattr(obj, "is_sim", False):
            return sim_name(obj.sim_info)
        return object_name(obj)
    except Exception:
        return None


def _world_row(kind, obj, name, distance):
    return {"kind": kind, "id": obj.id, "name": name, "name_key": object_name_key(obj),
            "pos": _xyz(obj.position), "level": getattr(obj, "level", None),
            "distance": round(distance, 2)}


def world_targets(sim_info):
    """Ciljevi probe: najblizi frizider, krevet i WC, drugi Sim i aktivni Sim."""
    sim = sim_info.get_sim_instance()
    if sim is None:
        return []
    rows = []
    nearby = _nearby_objects(sim)
    for kind, words in WORLD_TARGET_WORDS:
        for distance, obj in nearby:
            try:
                if not name_words(type(obj).__name__ + " " + object_name(obj)) & set(words):
                    continue
                rows.append(_world_row(kind, obj, object_name(obj), distance))
            except Exception:
                continue
            break
    others = []
    for obj in services.object_manager().get_all():
        try:
            if obj is sim or not getattr(obj, "is_sim", False) or obj.is_hidden():
                continue
            others.append((_distance(sim, obj), obj))
        except Exception:
            continue
    if others:
        distance, obj = min(others, key=lambda pair: pair[0])
        rows.append(_world_row("sim", obj, _thing_name(obj), distance))
    rows.append(_world_row("self", sim, sim_name(sim_info), 0.0))
    return rows


def focus_camera(target_id):
    """Pomera kameru na predmet ili Sima. follow je uvek False (kamera se ne zakacinje).
    Vraca (uspelo, nacin ili razlog)."""
    obj = services.object_manager().get(target_id)
    if obj is None:
        return False, "nema predmeta %s" % (target_id,)
    import camera

    try:
        camera.focus_on_object(obj, False)
        return True, "focus_on_object"
    except Exception:
        pass
    try:
        camera.focus_on_position(obj.position, services.client_manager().get_first_client())
        return True, "focus_on_position"
    except Exception as exc:
        return False, str(exc)


def focus_active_sim():
    """Kamera na aktivnog Sima (kao klik na njegov portret) - samo kad je na placu. Vraca (uspelo, kako ili zasto).

    Proba 27.11: dok je Sim u skoli, pracenje ga je trazilo daleko od kuce; sad se kamera tada ne dira.
    """
    sim_info = active_sim_info()
    sim = sim_info.get_sim_instance() if sim_info is not None else None
    if sim is None:
        return False, "Sim nije u igri"
    if sim.is_hidden() or not _on_active_lot(sim):
        return False, "Sim nije na placu"
    import camera

    try:
        camera.focus_on_object(sim, False)
        return True, "focus_on_object"
    except Exception:
        pass
    try:
        camera.focus_on_position(sim.position, services.client_manager().get_first_client())
        return True, "focus_on_position"
    except Exception as exc:
        return False, str(exc)


def _source_name(source):
    """InteractionContext.SOURCE_PIE_MENU -> 'pie_menu'; nepoznat izvor ostaje kakav jeste."""
    try:
        from interactions.context import InteractionContext

        for attr in dir(InteractionContext):
            if attr.startswith("SOURCE_") and getattr(InteractionContext, attr) == source:
                return attr[len("SOURCE_"):].lower()
    except Exception:
        pass
    return str(source)


def queue_details(sim_info):
    """Radnje u redu i one koje rade, sa izvorom (pie_menu = od igraca) i metom."""
    sim = sim_info.get_sim_instance()
    if sim is None:
        return []
    rows = {}
    for state, items in (("queued", sim.queue), ("running", sim.si_state)):
        for item in tuple(items or ()):
            try:
                aff = item.affordance
                row = {"id": item.id, "name": _clean_name(aff.__name__), "guid": aff.guid64,
                       "source": _source_name(item.context.source),
                       "target_id": getattr(getattr(item, "target", None), "id", None), "state": state}
            except Exception:
                continue
            rows[row["id"]] = row  # radnja koja radi je i u redu - ostaje jedan red, "running"
    return list(rows.values())


def cancel_interaction(sim_info, interaction_id):
    """Otkazuje radnju iz reda ili medju onima koje rade (kao X). Vraca (uspelo, ime ili razlog)."""
    from interactions.interaction_finisher import FinishingType

    sim = sim_info.get_sim_instance()
    if sim is None:
        return False, "Sim nije na lotu"
    for items in (sim.queue, sim.si_state):
        for item in tuple(items or ()):
            if getattr(item, "id", None) != interaction_id:
                continue
            try:
                name = _clean_name(item.affordance.__name__)
                item.cancel(FinishingType.USER_CANCEL, "LUMI proba sveta")
                return True, name
            except Exception as exc:
                return False, str(exc)
    return False, "nema radnje %s" % (interaction_id,)


# Kuke se kace jednom po pokretanju igre, a sta rade nalazi se pri svakom pozivu
# (kao kod prozora) - lumi.reload menja ponasanje bez restarta. Greska u kuki se
# loguje i nikad ne menja ono sto original vrati.
_WORLD_EVENTS = {"callback": None, "active": False, "pick": None, "want": None, "guard": None}
# (vrsta, modul, klasa ili None, ime) - sta se kaci
_WORLD_HOOK_POINTS = (
    ("camera", "camera", None, "update"),
    ("pick", "server_commands.interaction_commands", None, "_get_targets_from_pick"),
    ("hover", "server_commands.interaction_commands", None, "_send_interactable_message"),
    ("menu", "server_commands.interaction_commands", None, "create_pie_menu_message"),
    ("select", "server.client", "Client", "select_interaction"),
)
_PICK_ARGS = ("sim", "pick_target", "pick_type", "position", "level", "zone_id", "lot_id",
              "is_routable", "preferred_objects")


def world_recording(on):
    """Beleske kuka (pick, hover, meni, izbor, kamera) idu callback-u samo dok je ovo True."""
    _WORLD_EVENTS["active"] = bool(on)


def _hook_world_point(kind, module_name, class_name, attr):
    import functools
    import importlib
    import sys

    from . import log

    try:
        owner = importlib.import_module(module_name)
    except ImportError:
        return  # igra bez tog dela - nije greska
    try:
        if class_name:
            owner = getattr(owner, class_name, None)
        original = getattr(owner, attr, None) if owner is not None else None
        if original is None or getattr(original, "_lumi_hook", False):
            return
        module_key = __name__

        @functools.wraps(original)
        def wrapped(*args, **kwargs):
            handler = getattr(sys.modules.get(module_key), "_world_hook", None)
            if handler is None:
                return original(*args, **kwargs)
            return handler(kind, original, args, kwargs)

        wrapped._lumi_hook = True
        setattr(owner, attr, wrapped)
    except Exception:
        log.exception("Kuka sveta %s.%s nije zakacena.", module_name, attr)


def on_world_events(callback):
    """callback(dogadjaj) za hover/menu/select/camera dok je world_recording(True)."""
    _WORLD_EVENTS["callback"] = callback
    for point in _WORLD_HOOK_POINTS:
        _hook_world_point(*point)


def _arg(args, kwargs, index, name, default=None):
    if index < len(args):
        return args[index]
    return kwargs.get(name, default)


def _pick_info(args, kwargs):
    values = [_arg(args, kwargs, i, name) for i, name in enumerate(_PICK_ARGS)]
    target, pick_type, position = values[1], values[2], values[3]
    return {"type": getattr(pick_type, "name", None) or str(pick_type),
            "target_id": getattr(target, "id", None), "target": _thing_name(target),
            "pos": _xyz(position) if position is not None else None, "level": values[4]}


def _has_field(message, name):
    """Polje poruke je postavljeno (protobuf HasField), ili obican atribut sa vrednoscu."""
    has_field = getattr(message, "HasField", None)
    if callable(has_field):
        try:
            return bool(has_field(name))
        except Exception:
            return False
    return bool(getattr(message, name, None))


def _menu_categories(keys):
    """Kategorije stavki i njihovi roditelji (najvise 4 nivoa): {str(kljuc): opis}."""
    result = {}
    try:
        manager = services.get_instance_manager(Types.PIE_MENU_CATEGORY)
    except Exception:
        return result
    for key in keys:
        current = key
        for _ in range(WORLD_MAX_CATEGORY_LEVELS):
            if current is None or str(current) in result:
                break
            try:
                category = manager.get(current)
                if category is None:
                    break
                parent = getattr(category, "_parent", None)
                special = getattr(category, "_special_category", None)
                result[str(current)] = {
                    "name": _loc_text(getattr(category, "_display_name", None)),
                    "parent": str(parent.guid64) if parent is not None else None,
                    "special": getattr(special, "name", None) or None,
                    "collapsible": bool(getattr(category, "_collapsible", False)),
                    "priority": getattr(category, "_display_priority", None)}
                current = parent.guid64 if parent is not None else None
            except Exception:
                break
    return result


def _menu_item(item, choice_menu):
    disabled = _has_field(item, "disabled_text")
    aff = None
    try:
        aff = choice_menu.menu_items.get(item.id).aop.affordance
    except Exception:
        pass
    safe = (aff is not None and _allowed(aff)
            and not getattr(aff, "immediate", False) and not disabled)
    return {"id": item.id, "name": _loc_text(item.loc_string),
            "cat": getattr(item, "category_key", 0) or None,
            "priority": getattr(item, "pie_menu_priority", None), "score": getattr(item, "score", None),
            "disabled": disabled, "aff": getattr(aff, "__name__", None),
            "guid": getattr(aff, "guid64", None), "safe": bool(safe)}


def want_menu_item(target_id, option_id=None, pair=None):
    """Koju stavku kruznog menija trazi LUMI-ina radnja; target_id None = ne trazi se nista.

    Meni koji server vrati za tu metu dobija polje 'want' (vidi _find_wanted).
    """
    if target_id is None:
        _WORLD_EVENTS["want"] = None
        return
    guid = name_key = choice_key = None
    try:
        parts = str(option_id).split(":")
        guid = int(parts[1]) if len(parts) > 1 else None
    except ValueError:
        guid = None
    try:
        affordance = pair.affordance if pair is not None else None
        if affordance is None and guid is not None:
            affordance = services.get_instance_manager(Types.INTERACTION).get(guid)
        if guid is None and affordance is not None:
            guid = affordance.guid64
        name_key = _loc_hash(getattr(affordance, "display_name", None))
        choice_key = _loc_hash(getattr(_pair_row(pair), "name", None)) if pair is not None else None
    except Exception:
        from . import log

        log.exception("Trazena stavka menija nije potpuna.")
    _WORLD_EVENTS["want"] = {"target_id": target_id, "option_id": option_id, "pair": pair, "guid": guid,
                             "name_key": name_key, "choice_key": choice_key}


def guard_select(item_id):
    """Dok je zadato, igra prima samo izbor stavke item_id; svaki drugi se odbija. None = iskljuceno."""
    _WORLD_EVENTS["guard"] = item_id


def _row_key(aop):
    return _loc_hash(getattr(_pair_row(aop), "name", None))


def _match_aop(want, entries):
    pair = want["pair"]
    if pair is None:
        return []
    guid, picked, key = pair.affordance.guid64, _picked_ids(pair), _row_key(pair)
    return [item for item, aop in entries
            if aop is not None and aop.affordance.guid64 == guid
            and _picked_ids(aop) == picked and _row_key(aop) == key]


def _match_guid(want, entries):
    if want["guid"] is None:
        return []
    return [item for item, aop in entries if aop is not None and aop.affordance.guid64 == want["guid"]]


def _match_name(want, entries):
    keys = {want["choice_key"], want["name_key"]} - {None}
    if not keys:
        return []
    return [item for item, _ in entries if _loc_hash(item.loc_string) in keys]


def _find_wanted(want, items, choice_menu, categories):
    """{'item_id', 'how', 'path', 'more'} - prvi nivo (aop, guid, name) koji da tacno jednu stavku."""
    entries = []
    for item in items:
        try:
            entries.append((item, choice_menu.menu_items.get(item.id).aop))
        except Exception:
            entries.append((item, None))
    for how, match in (("aop", _match_aop), ("guid", _match_guid), ("name", _match_name)):
        try:
            found = match(want, entries)
        except Exception:
            from . import log

            log.exception("Trazenje stavke menija (%s) nije uspelo.", how)
            continue
        if len(found) != 1:
            continue
        item = found[0]
        chain, current = [], str(getattr(item, "category_key", 0) or "") or None
        if current and current not in categories:
            categories.update(_menu_categories([int(current)]))
        while current and current in categories and len(chain) < WORLD_MAX_CATEGORY_LEVELS:
            chain.append(categories[current])
            current = categories[current]["parent"]
        chain.reverse()
        return {"item_id": item.id, "how": how,
                "path": [c["name"] for c in chain] + [_loc_text(item.loc_string)],
                "more": any(c["special"] == "MORE_CATEGORY" for c in chain)}
    return {"item_id": None, "how": "none"}


def _menu_event(args, kwargs, message):
    choice_menu = _arg(args, kwargs, 1, "choice_menu")
    target = _arg(args, kwargs, 4, "target")
    pick, _WORLD_EVENTS["pick"] = _WORLD_EVENTS["pick"], None
    items = list(message.items)
    rows = [_menu_item(item, choice_menu) for item in items[:WORLD_MAX_MENU_ITEMS]]
    target_id = getattr(target, "id", None)
    if target_id is None and pick:
        target_id = pick["target_id"]
    event = {"what": "menu", "ref": _arg(args, kwargs, 2, "reference_id"), "target_id": target_id,
             "target": _thing_name(target) if target is not None else (pick or {}).get("target"),
             "pick": pick, "count": len(items), "items": rows,
             "categories": _menu_categories(sorted({r["cat"] for r in rows if r["cat"]}))}
    want = _WORLD_EVENTS["want"]
    if want is not None and target_id is not None and target_id == want["target_id"]:
        event["want"] = _find_wanted(want, items, choice_menu, event["categories"])
    return event


def _world_event(kind, args, kwargs, result):
    """Dogadjaj iz poziva igre; None = nista za javiti (pick se samo pamti)."""
    if kind == "pick":
        _WORLD_EVENTS["pick"] = _pick_info(args, kwargs)
        return None
    if kind == "hover":
        target_id = _arg(args, kwargs, 1, "target_id")
        pick, _WORLD_EVENTS["pick"] = _WORLD_EVENTS["pick"], None
        return {"what": "hover", "target_id": target_id,
                "target": _thing_name(services.object_manager().get(target_id)),
                "interactable": bool(_arg(args, kwargs, 2, "is_interactable")), "pick": pick}
    if kind == "menu":
        return _menu_event(args, kwargs, result)
    if kind == "select":
        return {"what": "select", "choice_id": _arg(args, kwargs, 1, "choice_id"),
                "ref": _arg(args, kwargs, 2, "revision"), "ok": bool(result), "result": str(result)[:80]}
    if kind == "camera":
        return {"what": "camera", "target": _xyz(_arg(args, kwargs, 1, "target_position")),
                "camera": _xyz(_arg(args, kwargs, 2, "camera_position")),
                "follow": bool(_arg(args, kwargs, 3, "follow_mode"))}
    return None


def _select_refused(args, kwargs):
    """Cuvar izbora: dogadjaj 'ignored' ako je zadat cuvar, a ovo nije stavka koju on dozvoljava; inace None."""
    try:
        guard = _WORLD_EVENTS["guard"]
        choice_id = _arg(args, kwargs, 1, "choice_id")
        if guard is not None and choice_id != guard:
            return {"what": "select", "choice_id": choice_id, "ok": False, "ignored": True}
    except Exception:
        from . import log

        log.exception("Cuvar izbora u meniju nije uspeo - izbor se pusta.")
    return None


def _world_hook(kind, original, args, kwargs):
    if kind == "select":
        refused = _select_refused(args, kwargs)
        if refused is not None:
            callback = _WORLD_EVENTS["callback"]
            try:
                if callback is not None:
                    callback(refused)
            except Exception:
                from . import log

                log.exception("Dogadjaj sveta nije zabelezen.")
            return None  # igra ovaj izbor ne dobija
    result = original(*args, **kwargs)  # prvo igra; njena greska se ne guta
    callback = _WORLD_EVENTS["callback"]
    if callback is None or not _WORLD_EVENTS["active"]:
        return result
    try:
        event = _world_event(kind, args, kwargs, result)
        if event is not None:
            callback(event)
    except Exception:
        from . import log

        log.exception("Dogadjaj sveta nije zabelezen.")
        if kind == "menu" and _WORLD_EVENTS["want"] is not None:
            _WORLD_EVENTS["guard"] = -1  # meni se nije obradio: stari cuvar ne sme da vazi za nov meni
    return result
