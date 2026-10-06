"""Stanje igre kao obican recnik - isto ce kasnije ici Sims botu.

Svako polje se cita posebno: ako jedno pukne posle patcha igre, ostala i dalje
stizu, a greska se upise u 'errors' i u log.
"""

from . import game_api, log


def build():
    """Stanje bez liste radnji - nju ticker pravi u delovima (game_api.OptionScan)."""
    snap = {"errors": []}

    def field(key, fn, *args):
        try:
            snap[key] = fn(*args)
        except Exception as exc:
            snap["errors"].append("%s: %s" % (key, exc))
            log.exception("Polje '%s' nije procitano.", key)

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
    field("traits", game_api.personality_traits, sim_info)
    field("money", game_api.household_funds, sim_info)
    field("household", game_api.household_members, sim_info)
    field("skills", game_api.skills, sim_info)
    field("fire", game_api.fire_count)
    field("time", game_api.game_time)
    field("speed", game_api.game_speed)
    return snap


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
