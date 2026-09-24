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
OPTIONS_TIME_BUDGET = 0.12  # sekundi po pravljenju liste - igra ne sme da zasteka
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


def _allowed(affordance):
    if not getattr(affordance, "allow_user_directed", True):
        return False
    if getattr(affordance, "cheat", False) or getattr(affordance, "debug", False):
        return False
    name = affordance.__name__
    if name_words(name) & BLOCKED_WORDS:
        return False
    if any(phrase in name.lower() for phrase in BLOCKED_PHRASES):
        return False
    return not needs_player_choice(affordance)


# Stavke menija iz poslednje liste: id -> AffordanceObjectPair (AOP). AOP je
# isto sto igra pravi za meni; za podmeni (npr. izbor uzine) nosi i izabranu
# stavku - bez nje "Grab a Snack" nema sta da uzme i odmah se zavrsi.
_OFFERED_PAIRS = {}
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


def _pair_choice(pair):
    """Ime izabrane stavke podmenija ako je igra negde pamti, inace None."""
    params = getattr(pair, "interaction_parameters", None) or {}
    for key in ("recipe", "picked_recipe", "chosen_recipe"):
        value = params.get(key) or getattr(pair, key, None)
        if value is not None:
            return _clean_name(getattr(value, "__name__", str(value)), ("recipe_",))
    picked = _picked_ids(pair)
    if picked:
        return _picked_name(picked)
    return None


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


def available_actions(sim_info):
    """Radnje koje Sim sada moze da uradi, najblizi predmeti prvi.

    Vraca (lista, statistika). Svaka radnja ima id 'predmet:radnja' po kome
    se kasnije zadaje - igra ne cuva reference izmedju tikova.
    """
    import time

    sim = sim_info.get_sim_instance()
    if sim is None:
        return [], {"reason": "Sim nije na lotu"}
    context = _context(sim)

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

    # Najblizi prvi, ali svaki tip predmeta samo jednom (deset istih lampi =
    # jedna provera) i bez predmeta koji nemaju nijednu dozvoljenu radnju - inace
    # dekoracija u sobi pojede vreme pre nego sto se stigne do frizidera.
    started = time.perf_counter()
    options, tested, checked, from_menu = [], 0, 0, 0
    seen_types = set()
    _OFFERED_PAIRS.clear()
    for distance, obj in nearby:
        if checked >= MAX_OBJECTS or time.perf_counter() - started > OPTIONS_TIME_BUDGET:
            break
        kind = type(obj).__name__
        if kind in seen_types:
            continue
        seen_types.add(kind)
        allowed = [a for a in _affordances(obj, context) if _allowed(a)]
        if not allowed:
            continue
        checked += 1
        for affordance in allowed:
            tested += 1
            bases = _base_names(affordance)
            base_option = {
                "action": _clean_name(affordance.__name__),
                "object": object_name(obj),
                "distance": round(distance, 1),
                # Vrsta radnje u igri - da iz logova ucimo koje otvaraju prozore.
                "kind": bases[0] if bases else "",
            }
            # Prvo brz test cele radnje - vecina odmah padne (radnje za bebe,
            # nadogradnje, obroci u pogresno doba dana), pa za njih ne pravimo
            # skupe stavke podmenija. Frizider ih ima 74, a prolazi ~17.
            try:
                if not sim.test_super_affordance(affordance, obj, context, picked_object=obj):
                    continue
            except Exception:
                continue
            pairs = _menu_pairs(affordance, obj, context)
            if pairs is None:
                # Igra ne daje stavke menija - radnja se zadaje direktno.
                options.append(dict(base_option, id="%d:%d" % (obj.id, affordance.guid64)))
                continue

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
                _OFFERED_PAIRS[option_id] = pair
                option = dict(base_option, id=option_id)
                choice = _pair_choice(pair)
                if choice:
                    option["action"] += ": " + choice
                elif _is_submenu(affordance):
                    option["action"] += " #%d" % (index + 1)
                options.append(option)
                from_menu += 1
                added += 1
                if added >= MAX_SUBITEMS:
                    break
    stats = {
        "nearby": len(nearby),
        "checked": checked,
        "tested": tested,
        "from_menu": from_menu,
        "ms": int((time.perf_counter() - started) * 1000),
    }
    return options, stats


# Radnje koje se nikad ne prekidaju da bi se ubacila druga (spavanje ima
# posebno budjenje). Namerno siroko - bolje ne prekinuti nego prekinuti jelo.
ESSENTIAL_WORDS = (
    "sleep", "nap", "snack", "eat", "meal", "cook", "toilet", "shower", "bath",
    "work", "career", "school", "homework", "travel",
)


def _running_and_queued(sim):
    items = list(tuple(sim.si_state)) if sim.si_state is not None else []
    if sim.queue is not None:
        items += list(tuple(sim.queue))
    return items


def _stop_leisure(sim):
    """Zaustavlja zabavu (TV, knjiga...) kao klik na X - da nova radnja krene odmah.

    Bez ovoga igra novu radnju samo stavi u red iza TV-a, pa Sim gleda dalje.
    """
    from interactions.interaction_finisher import FinishingType

    stopped = []
    for interaction in tuple(sim.si_state):
        name = interaction.affordance.__name__
        if any(word in name.lower() for word in ESSENTIAL_WORDS):
            continue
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
        return _execute_pair(sim, pair, interrupt)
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
    stopped = _stop_leisure(sim) if interrupt else []
    result = sim.push_super_affordance(affordance, obj, context, picked_object=obj)
    note = (" (zaustavljeno: %s)" % ", ".join(stopped)) if stopped else ""
    return bool(result), str(result) + note


def _execute_pair(sim, pair, interrupt):
    """Kao klik na stavku menija - ukljucujuci izbor iz podmenija (po uzoru na S4CL)."""
    affordance = pair.affordance
    if any(getattr(item, "guid64", None) == affordance.guid64 for item in _running_and_queued(sim)):
        return True, "vec radi ili ceka u redu"
    context = _context(sim)
    test = pair.test(context)
    if not test:
        return False, "igra ne dozvoljava: %s" % (getattr(test, "reason", None) or test)
    stopped = _stop_leisure(sim) if interrupt else []
    result = pair.test_and_execute(context)
    note = (" (zaustavljeno: %s)" % ", ".join(stopped)) if stopped else ""
    return bool(result), str(result) + note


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

    report = []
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
