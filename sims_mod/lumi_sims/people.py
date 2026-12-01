"""Ljudi oko naseg Sima (korak C): ko je na placu i ispred kuce, odnos, razgovor, kreveti, sobe.

Mod ovde samo cita igru. Svako polje reda se cita posebno: kad jedno pukne posle patcha
igre, ostala i dalje stizu (kao snapshot._field).
"""

import services

from . import game_api

# Ivice potreba za druge Simove - iste kao u botu (lead.EDGE_BELOW).
PEOPLE_EDGE = {"hunger": 10, "bladder": 20, "energy": 5}
DOOR_WORDS = frozenset(("doorbell", "knock", "ring"))
SERVICE_WORDS = ("service", "maid", "repair", "mail", "delivery", "firefight", "police", "butler", "nanny",
                 "gardener")
SLEEP_WORDS = frozenset(("sleep", "nap"))
SICK_WORDS = ("sick", "illness")


def _name(obj):
    return getattr(getattr(obj, "affordance", None), "__name__", None) or type(obj).__name__


def _try(fn, default=None):
    try:
        return fn()
    except Exception:
        return default


def _running(sim):
    """Radnje koje Sim radi i koje cekaju u redu (prvo one koje radi)."""
    found = []
    for owner in ("si_state", "queue"):
        items = _try(lambda: list(getattr(sim, owner, None) or ()), [])
        found.extend(items)
    return found


def _same_sim(a, b):
    return a is b or (a is not None and b is not None and getattr(a, "id", None) == getattr(b, "id", None))


def zone_id():
    return _try(lambda: services.current_zone().id)


def room_of(obj):
    """Id sobe u kojoj je predmet ili Sim (0/None = napolju), ili None."""
    def read():
        import build_buy

        room = build_buy.get_room_id(zone_id(), obj.position, getattr(obj, "level", 0))
        return int(room) if room is not None else None
    return _try(read)


def _bed_tag():
    """Oznaka 'krevet' iz igre (RoommateService.BED_PREFERENCE_TAG ili ObjectPreferenceTag.BED)."""
    def roommate():
        from services.roommate_service import RoommateService
        return RoommateService.BED_PREFERENCE_TAG

    def preference():
        from autonomy.autonomy_preference import ObjectPreferenceTag
        return ObjectPreferenceTag.BED

    return _try(roommate) or _try(preference)


def own_bed(sim):
    """Id kreveta koji igra vodi kao Simov (Sim.get_use_only_object), ili None."""
    tag = _bed_tag()
    if tag is None:
        return None
    bed = _try(lambda: sim.get_use_only_object(tag))
    bed = getattr(bed, "part_owner", None) or bed
    return str(bed.id) if bed is not None and getattr(bed, "id", None) is not None else None


def _household_sims(sim_info):
    return _try(lambda: [info.get_sim_instance() for info in sim_info.household.sim_info_gen()], []) or []


def bed_owners(sim_info=None):
    """{id kreveta: id Sima} za Simove iz domacinstva koji imaju svoj krevet."""
    sim_info = sim_info or game_api.active_sim_info()
    owners = {}
    if sim_info is None:
        return owners
    for sim in _household_sims(sim_info):
        if sim is None:
            continue
        bed = own_bed(sim)
        if bed is not None:
            owners[bed] = str(sim.id)
    return owners


def _relationship(sim_info, other_id):
    """(prijateljstvo, romansa, oznake) prema drugom Simu."""
    tracker = getattr(sim_info, "relationship_tracker", None)
    if tracker is None:
        return 0.0, 0.0, []

    def score(attr):
        from relationships.relationship_track import RelationshipTrack
        return round(float(tracker.get_relationship_score(other_id, getattr(RelationshipTrack, attr))), 1)

    def bits():
        return sorted(game_api._clean_name(getattr(bit, "__name__", str(bit)), ("relbit_", "romantic-", "friendship-"))
                      for bit in tracker.get_all_bits(other_id))

    return _try(lambda: score("FRIENDSHIP_TRACK"), 0.0), _try(lambda: score("ROMANCE_TRACK"), 0.0), _try(bits, [])


def _situation_names(sim):
    def read():
        manager = services.get_zone_situation_manager()
        return [type(s).__name__.lower() for s in manager.get_situations_sim_is_in(sim)]
    return _try(read, [])


def _buff_names(sim_info):
    def read():
        getter = getattr(sim_info, "get_active_buff_types", None) or getattr(sim_info.Buffs, "get_active_buff_types")
        return [getattr(buff, "__name__", str(buff)).lower() for buff in getter()]
    return _try(read, [])


def _on_fire(sim):
    return bool(_try(lambda: services.get_fire_service().sim_is_on_fire(sim), False))


def _trouble(sim, info):
    found = []
    needs = _try(lambda: game_api.needs(info), {}) or {}
    found += [need for need, edge in sorted(PEOPLE_EDGE.items()) if needs.get(need, 100) < edge]
    if _on_fire(sim):
        found.append("fire")
    if any(word in buff for buff in _buff_names(info) for word in SICK_WORDS):
        found.append("sick")
    return found


def _group_members(sim):
    """Simovi u istoj drustvenoj grupi sa nasim (bez njega), ili []."""
    group = _try(sim.get_main_group) if hasattr(sim, "get_main_group") else None
    if group is None:
        return []
    return [other for other in _try(lambda: list(group), []) if not _same_sim(other, sim)]


def _here(obj, room):
    if not game_api._on_active_lot(obj):
        return "street"
    return "house" if room else "lot"


def age_of(sim_info):
    """Starost Sima kao ime iz igre ('TEEN', 'ADULT'...)."""
    age = getattr(sim_info, "age", None)
    return getattr(age, "name", None) or str(age)


def person_row(sim, other, group_ids=()):
    """Jedan red za drugog Sima (vidi people())."""
    info = other.sim_info
    row = {"id": str(other.id), "name": _try(lambda: game_api.sim_name(info), "?")}
    names = [_name(i) for i in _running(other)]
    words = set()
    for name in names:
        words |= game_api.name_words(name)
    room = room_of(other)
    household = _try(lambda: info.household is sim.sim_info.household
                     or getattr(info, "household_id", None) == sim.sim_info.household_id, False)
    friendship, romance, bits = _relationship(sim.sim_info, other.id)
    situations = _situation_names(other)
    row.update({
        "household": bool(household),
        "age": _try(lambda: age_of(info), "?"),
        "here": _try(lambda: _here(other, room), "lot"),
        "distance": _try(lambda: round(game_api._distance(sim, other), 1), None),
        "doing": game_api._clean_name(names[0]) if names else None,
        "asleep": bool(words & SLEEP_WORDS),
        "room": room or None,
        "at_door": not household and bool(words & DOOR_WORDS or any("doorbell" in s for s in situations)),
        "service": any(word in s for s in situations for word in SERVICE_WORDS),
        "with_us": str(other.id) in group_ids,
        "friendship": friendship,
        "romance": romance,
        "bits": bits,
        "trouble": _try(lambda: _trouble(other, info), []),
        "bed": own_bed(other) if household else None,
    })
    return row


def _others(sim):
    for other in _try(lambda: list(services.sim_info_manager().instanced_sims_gen()), []):
        if other is None or _same_sim(other, sim):
            continue
        if _try(other.is_hidden, False):
            continue
        yield other


def people(sim_info):
    """Drugi Simovi na placu ili do SEARCH_RADIUS od naseg (prolaznici ispred kuce), najblizi prvi."""
    sim = sim_info.get_sim_instance()
    if sim is None:
        return []
    group_ids = {str(other.id) for other in _group_members(sim)}
    rows = []
    for other in _others(sim):
        on_lot = game_api._on_active_lot(other)
        distance = _try(lambda: game_api._distance(sim, other), None)
        if not on_lot and (distance is None or distance > game_api.SEARCH_RADIUS):
            continue
        try:
            rows.append(person_row(sim, other, group_ids))
        except Exception:
            continue  # Sim je otisao izmedju dva tika
    rows.sort(key=lambda r: r["distance"] if r["distance"] is not None else 999.0)
    return rows


def door_ids():
    """{id: ime} Simova koji cekaju na nasim vratima (nisu ukucani). Dok ruke rade zove se jednom u sekundi.

    Samo ko je vec na placu: Sim koji tek dolazi i 'zvoni' sa ulice nije gost (proba 30.11. 19:16: pet lazno
    prekinutih poteza, a bot - koji gleda do SEARCH_RADIUS - nikoga nije video na vratima).
    """
    sim_info = game_api.active_sim_info()
    sim = sim_info.get_sim_instance() if sim_info is not None else None
    if sim is None:
        return {}
    found = {}
    for other in _others(sim):
        if not _try(lambda: game_api._on_active_lot(other), False):
            continue
        row = _try(lambda: person_row(sim, other), None)
        if row and row["at_door"] and not row["service"]:
            found[row["id"]] = row["name"]
    return found


def is_here(sim_id):
    """Sim je u svetu i vidi se; False = otisao (posao, kuci). None kad se ne zna."""
    sim_info = game_api.active_sim_info()
    sim = sim_info.get_sim_instance() if sim_info is not None else None
    if sim is None:
        return None
    present = {str(other.id) for other in _others(sim)} | {str(sim.id)}
    return str(sim_id) in present


def _mixer_category(interaction):
    affordance = getattr(interaction, "affordance", None)
    category = _try(lambda: affordance.get_pie_menu_category()) if hasattr(affordance, "get_pie_menu_category") else None
    category = category or getattr(affordance, "category", None)
    guid = getattr(category, "guid64", None)
    return str(guid) if guid is not None else None


def _is_mixer(interaction):
    if getattr(interaction, "is_super", None) is False:
        return True
    return "mixer" in _name(interaction).lower()


def talk(sim_info):
    """{'with': [id u istoj grupi], 'incoming': [{'from', 'action', 'category'}]} - mikseri ciji je cilj nas Sim."""
    sim = sim_info.get_sim_instance()
    if sim is None:
        return {"with": [], "incoming": []}
    incoming = []
    for other in _others(sim):
        for interaction in _running(other):
            if not _same_sim(getattr(interaction, "target", None), sim) or not _is_mixer(interaction):
                continue
            incoming.append({"from": str(other.id), "action": game_api._clean_name(_name(interaction)),
                             "category": _mixer_category(interaction)})
    return {"with": [str(other.id) for other in _group_members(sim)], "incoming": incoming}


def categories(keys):
    """Kategorije menija (i njihovi roditelji) za kljuceve - isto sto i meni-dogadjaj ruku."""
    ints = []
    for key in keys:
        try:
            ints.append(int(key))
        except (TypeError, ValueError):
            continue
    return game_api._menu_categories(ints)


# ---------------------------------------------------------------- C2: ciljevi (aspiracija i zelje igre)

def _call(owner, name, *args):
    value = getattr(owner, name, None)
    return value(*args) if callable(value) else value


def _milestones(track):
    """Etape staze po redu. Igra ih cuva kao parove (nivo, etapa): AspirationTrack._sorted_aspirations."""
    found = []
    for item in _try(lambda: list(track.get_aspirations()), []) or []:
        if isinstance(item, tuple) and len(item) == 2:
            item = item[1]
        if item is not None:
            found.append(item)
    return found


def aspiration(sim_info):
    """{'name', 'milestone', 'objectives': [{'text', 'done'}]} za trenutnu etapu aspiracije, ili None."""
    tracker = getattr(sim_info, "aspiration_tracker", None)
    track = _try(lambda: _call(tracker, "active_track")) if tracker is not None else None
    if track is None:
        track = getattr(sim_info, "primary_aspiration", None)
    if track is None:
        return None
    milestones = _milestones(track)
    current = getattr(tracker, "_active_aspiration", None)
    if current is None or (milestones and current not in milestones):
        current = next((m for m in milestones if not _try(lambda m=m: tracker.milestone_completed(m), False)), None)
    result = {"name": game_api._loc_text(getattr(track, "display_text", None)), "milestone": None, "objectives": []}
    if current is not None:
        result["milestone"] = game_api._loc_text(getattr(current, "display_name", None))
        for objective in _try(lambda: list(getattr(current, "objectives", None) or ()), []) or []:
            done = bool(_try(lambda o=objective: tracker.objective_completed(o), False))
            result["objectives"].append({"text": game_api._loc_text(getattr(objective, "display_text", None)),
                                         "done": done})
    _report_goals_once("aspiracija: staza %s, etapa %d, trenutna %s, zadataka %d" % (
        getattr(track, "__name__", type(track).__name__), len(milestones),
        getattr(current, "__name__", None), len(result["objectives"])))
    return result


def wants(sim_info):
    """Trenutne zelje Sima (tekstovi igre), bez praznih mesta. Tekst daje cilj u mestu (goal_instance)."""
    tracker = getattr(sim_info, "whim_tracker", None)
    if tracker is None:
        _report_goals_once("zelje: Sim nema whim_tracker")
        return []
    found = []
    slots = _try(lambda: list(tracker.slots_gen()), []) or []
    for slot in slots:
        goal = getattr(slot, "goal_instance", None)
        text = _try(lambda g=goal: game_api._loc_text(g.get_display_name())) if goal is not None else None
        if not text:
            whim = getattr(slot, "whim", None)
            text = game_api._loc_text(getattr(whim, "display_name", None)) if whim is not None else None
        if text:
            found.append(text)
    _report_goals_once("zelje: mesta %d, sa tekstom %d" % (len(slots), len(found)))
    return found


_reported = set()


def _report_goals_once(line):
    """Jednom po sesiji u log moda: sta mod vidi od ciljeva (proba 27.11: sve je stizalo prazno)."""
    key = line.split(":", 1)[0]
    if key in _reported:
        return
    _reported.add(key)
    try:
        from . import log
        log.info("Ciljevi - %s", line)
    except Exception:
        pass
