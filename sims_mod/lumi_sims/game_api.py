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

    @functools.wraps(original)
    def wrapped(self, *args, **kwargs):
        result = original(self, *args, **kwargs)
        try:
            callback()
        except Exception:
            log.exception("Greska posle ucitavanja zone.")
        return result

    Zone.on_loading_screen_animation_finished = wrapped
