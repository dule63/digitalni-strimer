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
    sims4.commands.CheatOutput(_connection)("LUMI: slanje botu pauzirano. lumi.resume za nastavak.")


@sims4.commands.Command("lumi.resume", command_type=sims4.commands.CommandType.Live)
def lumi_resume(_connection=None):
    from .ticker import TICKER

    TICKER.enabled = True
    log.info("Slanje nastavljeno (lumi.resume).")
    sims4.commands.CheatOutput(_connection)("LUMI: slanje botu nastavljeno.")
