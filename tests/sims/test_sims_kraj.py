"""Kraj strima (--minutes uz --stream): LUMI se odjavi, igra stane bez najave, OBS ugasi strim.

Bez igre, mreze i troska: lazni mozak, lazni OBS (obs-websocket 5 na lokalnom portu).

    .venv\\Scripts\\python.exe tests\\sims\\test_sims_kraj.py
"""

import asyncio
import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(REPO / "src")]

import websockets  # noqa: E402

import obs  # noqa: E402
import sims_bot  # noqa: E402
import stage as stage_module  # noqa: E402

ok = True


def check(label, got, want):
    global ok
    passed = got == want
    ok = ok and passed
    print("  %s %s: %r%s" % ("OK  " if passed else "FAIL", label, got, "" if passed else " (ocekivano %r)" % (want,)))


CONFIG = SimpleNamespace(can_reply=True, can_speak=False, can_animate=False, anthropic_key="test",
                         streamer_name="lumi", reply_cooldown=0, idle_chatter_seconds=25.0,
                         idle_chatter_max_seconds=25.0)


class FakeBrain:
    def __init__(self, line):
        self.line, self.moves = line, []

    async def idle(self, move, *args, **kwargs):
        self.moves.append(move)
        return self.line


def make_stage(line):
    st = stage_module.Stage(CONFIG, log_dir=Path(tempfile.mkdtemp(prefix="kraj-")))
    st.brain = FakeBrain(line)
    spoken = []

    async def speak(kind, text, waited=None, since=None):
        spoken.append((kind, text))
        await asyncio.sleep(0)

    st._speak = speak
    return st, spoken


print("\n== LUMI se odjavljuje ==")


async def farewell_run(line):
    st, spoken = make_stage(line)
    st.start()
    st.say_game("Dinner time.", made_at=st.clock())        # vec u redu, ali odjava ide prva
    said = await st.farewell()
    st.say_game("Bed now.", made_at=st.clock())             # posle odjave nista vise
    await asyncio.sleep(0.05)
    await st.aclose()
    return said, spoken, st.brain.moves


said, spoken, moves = asyncio.run(farewell_run("Thanks for watching, chat, see ya soon!"))
check("odjava svojim recima", said, "Thanks for watching, chat, see ya soon!")
check("model je dobio potez za odjavu", moves[:1] == [stage_module.FAREWELL_MOVE], True)
check("odjava se izgovara prva, posle nje nista", spoken, [("goodbye", "Thanks for watching, chat, see ya soon!")])
said, spoken, _ = asyncio.run(farewell_run(None))
check("model ne odgovori: gotova odjava", said in stage_module.FAREWELL_FALLBACK, True)
check("i ona se izgovori", [k for k, _ in spoken], ["goodbye"])

print("\n== tajmer: odjava pa tiha pauza ==")


def timed_run(with_farewell):
    timed = sims_bot.SimsBot(Path(tempfile.mkdtemp(prefix="kraj-timed-")), "rules")
    order, canned = [], []
    timed._to_stage = lambda method, *args: canned.append((method, args))

    async def fake_sleep(seconds):
        timed._started = True
        if timed.operator_hold:
            timed.on_state({"state": {"knock": True, "held": "lumi"}})

    async def farewell():
        order.append(("odjava", timed.operator_hold))

    result = asyncio.run(timed.pause_after(7200, sleep=fake_sleep, before_pause=farewell if with_farewell else None))
    return result, order, timed.operator_hold, [c for c in canned if c[0] == "say_canned"]


result, order, hold, canned = timed_run(True)
check("odjava pre pauze (igra jos ide)", order, [("odjava", False)])
check("posle odjave igra stoji", (result, hold), (True, True))
check("pauza se ne najavljuje ('Hang on...')", canned, [])
check("proba bez strima: pauza se najavi kao do sad", timed_run(False)[3], [("say_canned", ("pause",))])

print("\n== OBS ==")
PASSWORD = "tajna"
SALT, CHALLENGE = "c2FsdA==", "Y2hhbGxlbmdl"


async def fake_obs(port, password=PASSWORD, live=True):
    """obs-websocket 5: Hello sa izazovom, Identify, StopStream / GetStreamStatus."""
    state = {"live": live, "stops": 0}

    async def handler(ws):
        try:
            await serve_one(ws)
        except websockets.ConnectionClosed:
            pass      # klijent je zatvorio vezu (pogresna lozinka, kraj zahteva)

    async def serve_one(ws):
        await ws.send(json.dumps({"op": 0, "d": {"rpcVersion": 1, "authentication": {"salt": SALT, "challenge": CHALLENGE}}}))
        identify = json.loads(await ws.recv())
        if identify["d"].get("authentication") != obs.auth_string(password, SALT, CHALLENGE):
            await ws.close(4009, "Authentication failed")
            return
        await ws.send(json.dumps({"op": 2, "d": {"negotiatedRpcVersion": 1}}))
        request = json.loads(await ws.recv())["d"]
        if request["requestType"] == "StopStream":
            running = state["live"]
            state["live"], state["stops"] = False, state["stops"] + running
            status = {"result": True, "code": 100} if running else {"result": False, "code": 501, "comment": "not running"}
            await ws.send(json.dumps({"op": 7, "d": {"requestType": "StopStream", "requestId": request["requestId"],
                                                     "requestStatus": status}}))
        else:
            await ws.send(json.dumps({"op": 7, "d": {"requestType": "GetStreamStatus", "requestId": request["requestId"],
                                                     "requestStatus": {"result": True, "code": 100},
                                                     "responseData": {"outputActive": state["live"]}}}))

    server = await websockets.serve(handler, "127.0.0.1", port)
    return server, state


async def obs_cases():
    server, state = await fake_obs(0)
    port = server.sockets[0].getsockname()[1]
    url = f"ws://127.0.0.1:{port}"
    out = {"status": await obs.stream_status(url=url, password=PASSWORD),
           "stop": await obs.stop_stream(url=url, password=PASSWORD),
           "stops": state["stops"],
           "again": await obs.stop_stream(url=url, password=PASSWORD),
           "wrong": await obs.stop_stream(url=url, password="pogresna"),
           "none": await obs.stop_stream(url=url, password="")}
    server.close()
    await server.wait_closed()
    out["closed"] = await obs.stop_stream(url=url, password=PASSWORD, timeout=3)
    return out


cases = asyncio.run(obs_cases())
check("preflight: veza radi, strim ide", cases["status"], (True, None))
check("StopStream: ugasen", (cases["stop"], cases["stops"]), (None, 1))
check("vec ugasen: razlog, bez pada", cases["again"], "not running")
check("pogresna lozinka: jasna poruka", cases["wrong"], "OBS je prekinuo vezu (pogresna lozinka?)")
check("bez lozinke: kaze gde se upisuje", cases["none"], "OBS trazi lozinku (OBS_WS_PASSWORD u .env)")
check("OBS ne radi: poruka da se ukljuci WebSocket", "WebSocket Server Settings" in str(cases["closed"]), True)


async def end_run(error):
    waited = []

    async def fake_sleep(seconds):
        waited.append(seconds)

    async def fake_stop():
        return error

    real = obs.stop_stream
    obs.stop_stream = fake_stop
    try:
        await sims_bot.end_obs_stream(sleep=fake_sleep)
    finally:
        obs.stop_stream = real
    return waited


check("pre gasenja OBS-a pauza (poslednje reci da se cuju)", asyncio.run(end_run(None)), [sims_bot.END_TAIL_SECONDS])
check("OBS ne moze: bot se ipak gasi bez pada", asyncio.run(end_run("nema veze")), [sims_bot.END_TAIL_SECONDS])

print("\nSVE PROLAZI" if ok else "\nIMA PADOVA")
sys.exit(0 if ok else 1)
