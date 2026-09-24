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
