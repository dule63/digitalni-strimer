"""Stanje igre kao obican recnik - isto ce kasnije ici Sims botu.

Svako polje se cita posebno: ako jedno pukne posle patcha igre, ostala i dalje
stizu, a greska se upise u 'errors' i u log.
"""

from . import game_api, log, people

# Sta ovaj mod ume, da bot zna sta sme da trazi (stariji mod ovo polje nema).
FEATURES = ("world", "reload_mod", "knock", "hands_actions", "people")


def _field(snap, key, fn, *args):
    try:
        snap[key] = fn(*args)
    except Exception as exc:
        snap["errors"].append("%s: %s" % (key, exc))
        log.exception("Polje '%s' nije procitano.", key)


def light(knock=False):
    """Lako stanje: samo da bot zna da je mod tu (dok igra stoji, dok ruke rade i u probi sveta).

    'light' kaze botu da ovde nema potreba ni sta Sim radi - ne sme da ga cita kao celo stanje.
    """
    snap = {"errors": [], "features": list(FEATURES), "light": True}

    def field(key, fn, *args):
        _field(snap, key, fn, *args)

    field("game_running", game_api.is_game_running)
    if snap.get("game_running"):
        sim_info = game_api.active_sim_info()
        if sim_info is not None:
            field("name", game_api.sim_name, sim_info)
        field("speed", game_api.game_speed)
        field("time", game_api.game_time)
    if knock:
        snap["knock"] = True
    return snap


def build():
    """Stanje bez liste radnji - nju ticker pravi u delovima (game_api.OptionScan)."""
    snap = {"errors": [], "features": list(FEATURES)}

    def field(key, fn, *args):
        _field(snap, key, fn, *args)

    field("game_running", game_api.is_game_running)
    if not snap.get("game_running"):
        return snap

    sim_info = game_api.active_sim_info()
    if sim_info is None:
        snap["errors"].append("nema aktivnog Sima")
        return snap

    field("name", game_api.sim_name, sim_info)
    field("needs", game_api.needs, sim_info)
    field("mood", game_api.mood, sim_info)
    field("doing", game_api.current_actions, sim_info)
    field("queue", game_api.queued_actions, sim_info)
    field("auto", game_api.autonomous_actions, sim_info)
    field("jobs", game_api.jobs, sim_info)
    field("traits", game_api.personality_traits, sim_info)
    field("money", game_api.household_funds, sim_info)
    field("household", game_api.household_members, sim_info)
    field("skills", game_api.skills, sim_info)
    field("fire", game_api.fire_count)
    field("time", game_api.game_time)
    field("speed", game_api.game_speed)
    field("age", people.age_of, sim_info)
    field("people", people.people, sim_info)
    field("talk", people.talk, sim_info)
    field("aspiration", people.aspiration, sim_info)
    field("wants", people.wants, sim_info)
    keys = [i.get("category") for i in (snap.get("talk") or {}).get("incoming") or []]
    field("categories", people.categories, [k for k in keys if k])
    return snap


def describe_job(job):
    """'Teen HighSchool (School): sledeci put za 1 h 35 min (08:00-15:00)'."""
    text = job.get("name", "?")
    if job.get("category"):
        text += " (%s)" % job["category"]
    if job.get("error"):
        return text + ": GRESKA %s" % job["error"]
    if job.get("at_work"):
        text += ": sada je tamo"
    elif job.get("work_time"):
        text += ": TRAJE, a Sim nije tamo"
    if job.get("ends_in") is not None:
        text += ", jos %d h %02d min" % divmod(job["ends_in"], 60)
    if job.get("day_off"):
        text += "; slobodan dan"
    if job.get("next_in") is not None:
        text += "; sledeci put za %d h %02d min (%s-%s)" % (divmod(job["next_in"], 60) + (job["next_start"], job["next_end"]))
    return text


def describe(snap):
    """Citljive linije za konzolu u igri."""
    if not snap.get("game_running"):
        return ["LUMI: igra jos nije ucitana - udji u sejv pa probaj ponovo."]

    lines = ["=== LUMI status ==="]
    if "name" in snap:
        lines.append("Sim: %s" % snap["name"])
    if "time" in snap:
        clock, day = snap["time"]
        lines.append("Vreme: %s, dan %s" % (clock, day))
    if "mood" in snap:
        name, intensity = snap["mood"]
        lines.append("Raspolozenje: %s (%s/3)" % (name, intensity))
    if snap.get("needs"):
        lines.append("Potrebe: " + ", ".join("%s %d%%" % kv for kv in snap["needs"].items()))
    if "doing" in snap:
        lines.append("Radi: " + (", ".join(snap["doing"]) or "nista"))
    if snap.get("auto"):
        lines.append("Sam izabrao: " + ", ".join(snap["auto"]))
    for job in snap.get("jobs") or []:
        lines.append("Raspored: " + describe_job(job))
    if snap.get("traits"):
        lines.append("Osobine: " + ", ".join(snap["traits"]))
    if snap.get("money") is not None:
        lines.append("Novac: %s" % snap["money"])
    if snap.get("household"):
        lines.append("Domacinstvo: " + ", ".join(snap["household"]))
    if snap.get("skills"):
        lines.append("Vestine: " + ", ".join("%s %d" % kv for kv in sorted(snap["skills"].items())))
    if snap.get("fire"):
        lines.append("POZAR: gori (%d)" % snap["fire"])
    for err in snap["errors"]:
        lines.append("GRESKA: " + err)
    return lines
