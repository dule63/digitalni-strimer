"""Komande u konzoli igre (Ctrl+Shift+C).

Ispis ide preko CheatOutput - to je nacin koji se vidi u konzoli za cheatove.
(sims4.commands.output pise u debug konzolu koja se u pravoj igri ne vidi.)
"""

import json

import sims4.commands

from . import VERSION, log, snapshot


@sims4.commands.Command("lumi.ping", command_type=sims4.commands.CommandType.Live)
def lumi_ping(_connection=None):
    output = sims4.commands.CheatOutput(_connection)
    output("LUMI mod %s radi. Log: %s" % (VERSION, log.path() or "nije pronadjen"))
    log.info("lumi.ping")


@sims4.commands.Command("lumi.status", command_type=sims4.commands.CommandType.Live)
def lumi_status(_connection=None):
    output = sims4.commands.CheatOutput(_connection)
    try:
        snap = snapshot.build()
        for line in snapshot.describe(snap):
            output(line)
        log.info("lumi.status %s", json.dumps(snap, ensure_ascii=False))
    except Exception:
        log.exception("lumi.status nije uspeo.")
        output("LUMI: greska - detalji su u mod_logs/lumi_sims.log")


@sims4.commands.Command("lumi.bot", command_type=sims4.commands.CommandType.Live)
def lumi_bot(_connection=None):
    from .ticker import TICKER

    output = sims4.commands.CheatOutput(_connection)
    bridge = TICKER.bridge
    if bridge.connected is None:
        state = "jos nije pokusano (ucitaj sejv)"
    elif bridge.connected:
        state = "povezan"
    else:
        state = "NIJE dostupan - pokreni src/sims_bot.py (%s)" % bridge.last_error
    output("Sims bot: %s" % state)
    output("Poslato: %d, neuspelo: %d, slanje %s" % (
        bridge.sent, bridge.failed, "ukljuceno" if TICKER.enabled else "PAUZIRANO"))


@sims4.commands.Command("lumi.pause", command_type=sims4.commands.CommandType.Live)
def lumi_pause(_connection=None):
    from .ticker import TICKER

    TICKER.enabled = False
    log.info("Slanje pauzirano (lumi.pause).")
    sims4.commands.CheatOutput(_connection)(
        "LUMI: slanje botu pauzirano, prozore igre bira igrac. lumi.resume za nastavak.")


@sims4.commands.Command("lumi.resume", command_type=sims4.commands.CommandType.Live)
def lumi_resume(_connection=None):
    from .ticker import TICKER

    TICKER.enabled = True
    log.info("Slanje nastavljeno (lumi.resume).")
    sims4.commands.CheatOutput(_connection)("LUMI: slanje botu nastavljeno.")


# Poslednja lista iz lumi.options - lumi.do bira iz nje po broju.
_MANUAL = []


@sims4.commands.Command("lumi.options", command_type=sims4.commands.CommandType.Live)
def lumi_options(_connection=None):
    """Ispise radnje koje Sim sada moze da uradi - isto sto dobija bot."""
    from . import game_api
    from .ticker import TICKER

    output = sims4.commands.CheatOutput(_connection)
    try:
        sim_info = game_api.active_sim_info()
        if sim_info is None:
            output("LUMI: nema aktivnog Sima.")
            return
        options, stats = game_api.available_actions(sim_info)
        TICKER.offered = {o["id"]: "%s (%s)" % (o["action"], o["object"]) for o in options}
        _MANUAL[:] = options
        output("Moguce radnje: %d (predmeta u blizini %s, provereno %s, %s ms)" % (
            len(options), stats.get("nearby"), stats.get("checked"), stats.get("ms")))
        for i, option in enumerate(options[:40], 1):
            output("%2d. %s  (%s, %sm)" % (i, option["action"], option["object"], option["distance"]))
        output("lumi.do <broj> zadaje radnju.")
        log.info("lumi.options %s", json.dumps({"stats": stats, "options": options}, ensure_ascii=False))
    except Exception:
        log.exception("lumi.options nije uspeo.")
        output("LUMI: greska - detalji su u mod_logs/lumi_sims.log")


@sims4.commands.Command("lumi.do", command_type=sims4.commands.CommandType.Live)
def lumi_do(number=None, _connection=None):
    """Zadaje radnju broj N iz poslednjeg lumi.options - proba bez bota."""
    from .ticker import TICKER

    output = sims4.commands.CheatOutput(_connection)
    try:
        index = int(number) - 1
        option = _MANUAL[index]
        if index < 0:
            raise IndexError
    except (TypeError, ValueError, IndexError):
        output("LUMI: prvo lumi.options, pa lumi.do <broj iz liste>.")
        return
    try:
        ok, result = TICKER.execute(option["id"], "rucno (lumi.do)")
        output("LUMI: %s -> %s (%s)" % (option["action"], "ZADATO" if ok else "ODBIJENO", result))
    except Exception:
        log.exception("lumi.do nije uspeo.")
        output("LUMI: greska - detalji su u mod_logs/lumi_sims.log")


@sims4.commands.Command("lumi.break", command_type=sims4.commands.CommandType.Live)
def lumi_break(word="fridge", _connection=None):
    """Proba: najblizi predmet sa reci u imenu se pokvari (npr. lumi.break fridge, lumi.break toilet)."""
    from . import game_api

    output = sims4.commands.CheatOutput(_connection)
    try:
        sim_info = game_api.active_sim_info()
        if sim_info is None:
            output("LUMI: nema aktivnog Sima.")
            return
        name, message = game_api.break_object(sim_info, word)
        output("LUMI: %s%s" % ("%s: " % name if name else "", message))
    except Exception:
        log.exception("lumi.break nije uspeo.")
        output("LUMI: greska - detalji su u mod_logs/lumi_sims.log")


@sims4.commands.Command("lumi.inspect", command_type=sims4.commands.CommandType.Live)
def lumi_inspect(word="fridge", _connection=None):
    """Dijagnostika: upise u log sve radnje najblizeg predmeta (npr. lumi.inspect fridge)."""
    from . import game_api

    output = sims4.commands.CheatOutput(_connection)
    try:
        sim_info = game_api.active_sim_info()
        if sim_info is None:
            output("LUMI: nema aktivnog Sima.")
            return
        name, report = game_api.inspect_object(sim_info, word)
        if name is None:
            output("LUMI: nema predmeta sa '%s' u imenu." % word)
            return
        for entry in report:
            log.info("lumi.inspect %s", json.dumps(entry, ensure_ascii=False))
        output("LUMI: %s - %d radnji upisano u log." % (name, len(report)))
    except Exception:
        log.exception("lumi.inspect nije uspeo.")
        output("LUMI: greska - detalji su u mod_logs/lumi_sims.log")


@sims4.commands.Command("lumi.window", command_type=sims4.commands.CommandType.Live)
def lumi_window(kind="picker", _connection=None):
    """Proba ruku: otvara pravi prozor igre - picker (spisak), text (polje za tekst) ili ok (dugmici)."""
    from . import game_api
    from .ticker import TICKER

    output = sims4.commands.CheatOutput(_connection)
    kind = str(kind).lower()
    if kind not in ("picker", "text", "ok"):
        output("LUMI: lumi.window picker | text | ok")
        return
    if game_api.active_sim_info() is None:
        output("LUMI: nema aktivnog Sima.")
        return
    # Prozor se otvara malo kasnije: dok je konzola otvorena, tastatura kuca u nju.
    seconds = TICKER.open_test_window_later(kind)
    output("LUMI: probni prozor '%s' se otvara za %d s. Zatvori konzolu (Esc) i ne diraj mis." % (kind, seconds))
    log.info("lumi.window %s", kind)


@sims4.commands.Command("lumi.camera", command_type=sims4.commands.CommandType.Live)
def lumi_camera(kind="me", _connection=None):
    """Pomera kameru na frizider, krevet, WC, drugog Sima ili na aktivnog Sima (me)."""
    from . import game_api

    output = sims4.commands.CheatOutput(_connection)
    kind = str(kind).lower()
    if kind not in ("fridge", "bed", "toilet", "sim", "me"):
        output("LUMI: lumi.camera fridge | bed | toilet | sim | me")
        return
    try:
        sim_info = game_api.active_sim_info()
        if sim_info is None:
            output("LUMI: nema aktivnog Sima.")
            return
        wanted = "self" if kind == "me" else kind
        target = next((t for t in game_api.world_targets(sim_info) if t["kind"] == wanted), None)
        if target is None:
            output("LUMI: nema cilja '%s' na placu." % kind)
            return
        ok, how = game_api.focus_camera(target["id"])
        output("LUMI: kamera na %s (%s) - %s" % (target["name"], target["id"], how) if ok
               else "LUMI: kamera nije pomerena: %s" % how)
    except Exception:
        log.exception("lumi.camera nije uspeo.")
        output("LUMI: greska - detalji su u mod_logs/lumi_sims.log")


@sims4.commands.Command("lumi.world", command_type=sims4.commands.CommandType.Live)
def lumi_world(mode=None, _connection=None):
    """lumi.world on | off: belezi sta igra radi na klik (hover, meni, izbor); bez argumenta ispise poslednje."""
    from . import game_api
    from .ticker import TICKER

    output = sims4.commands.CheatOutput(_connection)
    mode = str(mode).lower() if mode is not None else None
    try:
        if mode == "on":
            TICKER.world_manual = True
            game_api.world_recording(True)
            output("LUMI: beleske sveta ukljucene - klikni na predmet, pa lumi.world.")
        elif mode == "off":
            TICKER.world_manual = False
            if TICKER._world is None and TICKER._hands is None:
                game_api.world_recording(False)
            output("LUMI: beleske sveta iskljucene.")
        elif mode is None:
            _print_world(output, TICKER)
        else:
            output("LUMI: lumi.world on | off")
    except Exception:
        log.exception("lumi.world nije uspeo.")
        output("LUMI: greska - detalji su u mod_logs/lumi_sims.log")


def _print_world(output, ticker):
    events = list(ticker.world_events)
    last = [next((e for e in reversed(events) if e.get("what") == what), None) for what in ("hover", "menu", "select")]
    last = [e for e in last if e is not None]
    if not last:
        output("LUMI: jos nema beleski - lumi.world on, pa klikni na predmet.")
        return
    for event in last:
        pick = (event.get("pick") or {}).get("type")
        if event["what"] == "hover":
            output("hover: %s (%s), pick %s" % (event.get("target"), event.get("target_id"), pick))
        elif event["what"] == "menu":
            names = [(i.get("name") or {}).get("key") or "?" for i in event["items"][:12]]
            output("menu: %d stavki za %s (%s), pick %s" % (event["count"], event.get("target"),
                                                          event.get("target_id"), pick))
            output("  " + ", ".join(names))
        else:
            output("select: stavka %s, ok %s" % (event.get("choice_id"), event.get("ok")))
    log.info("lumi.world %s", json.dumps(last, ensure_ascii=False, default=str))


@sims4.commands.Command("lumi.reload", command_type=sims4.commands.CommandType.Live)
def lumi_reload(_connection=None):
    """Ucitava novu verziju moda (posle build.py --install) bez izlaska iz igre."""
    from . import reload

    output = sims4.commands.CheatOutput(_connection)
    try:
        ok, message = reload.reload_all()
        output("LUMI: %s" % message)
    except Exception:
        log.exception("lumi.reload nije uspeo.")
        output("LUMI: greska - detalji su u mod_logs/lumi_sims.log")


@sims4.commands.Command("lumi.coverage", command_type=sims4.commands.CommandType.Live)
def lumi_coverage(_connection=None):
    """Izvestaj pokrivenosti -> mod_logs/lumi_coverage.json. Samo cita igru, u delovima (igra ne staje)."""
    import os

    from . import game_api
    from .ticker import TICKER

    output = sims4.commands.CheatOutput(_connection)
    try:
        sim_info = game_api.active_sim_info()
        if sim_info is None:
            output("LUMI: nema aktivnog Sima.")
            return
        path = os.path.join(os.path.dirname(log.path()), "lumi_coverage.json")
        TICKER.start_coverage(sim_info, path)
        output("LUMI: izvestaj pokrivenosti krenuo - stize obavestenje kad je upisan u %s" % path)
        log.info("lumi.coverage: krenuo -> %s", path)
    except Exception:
        log.exception("lumi.coverage nije uspeo.")
        output("LUMI: greska - detalji su u mod_logs/lumi_sims.log")


@sims4.commands.Command("lumi.catalog", command_type=sims4.commands.CommandType.Live)
def lumi_catalog(_connection=None):
    """Istrazivanje: sta sve postoji u ovoj igri -> mod_logs/lumi_catalog.json (traje par sekundi)."""
    import os

    from . import game_api

    output = sims4.commands.CheatOutput(_connection)
    try:
        sim_info = game_api.active_sim_info()
        if sim_info is None:
            output("LUMI: nema aktivnog Sima.")
            return
        data = game_api.catalog(sim_info)
        path = os.path.join(os.path.dirname(log.path()), "lumi_catalog.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=1, default=str)
        counts = (data.get("tuning") or {}).get("counts", {})
        output("LUMI: katalog upisan (%d vrsta podesavanja, gresaka: %d) -> %s" % (
            len(counts), len(data["errors"]), path))
        log.info("lumi.catalog: %s; greske: %s", path, data["errors"])
    except Exception:
        log.exception("lumi.catalog nije uspeo.")
        output("LUMI: greska - detalji su u mod_logs/lumi_sims.log")
