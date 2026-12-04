"""Sims bot - veza izmedju igre The Sims 4 i LUMI (vidi docs/sims-plan.md).

Prima stanje iz igre (sims_mod) i vraca sta Sim radi. Igra LUMI (Claude sa
njenom licnoscu, persona/sims.md): svaki potez je njen - prvo kaze, pa uradi
(simsbot/lead.py). Bez ANTHROPIC_API_KEY u .env igraju samo pravila.

Prozore koji iskacu (spisak, recepti, polje za tekst, dugmici) bira LUMI jednim
kratkim pozivom, a pravi kursor klikne njen izbor (simsbot/window_lead.py, ruke u
simsbot/hands/); mod zna njen plan i sam preda izbor ako ruke zakasne ili zakazu.
--no-hands: LUMI i dalje bira, ali mod predaje izbor bez kursora.

Pokretanje (iz foldera projekta, pre ili posle igre - svejedno):
    .venv\\Scripts\\python.exe src\\sims_bot.py                       # samo igra, LUMI se ne cuje
    .venv\\Scripts\\python.exe src\\sims_bot.py --stream              # strim: Twitch chat, glas, avatar (.env)
    .venv\\Scripts\\python.exe src\\sims_bot.py --fake-chat tests\\sample-chat.jsonl   # proba: chat iz fajla

Na strimu (--stream / --fake-chat) jedna LUMI igra i govori (stage.py): chat ima prednost, recenice
iz igre idu istim glasom. Prekidac: Ctrl+Alt+P zaustavi ruke i pauzira igru, Ctrl+Alt+R pusti dalje.

Ne radi zajedno sa scripts/hands_probe.py: oba slusaju isti port (8770).
"""

import argparse
import asyncio
import ctypes
import logging
import os
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

import anthropic

from config import LOG_DIR, REPO_ROOT
from simsbot import DEFAULT_PORT
from simsbot.action_lead import ActionLead
from simsbot.key_lead import KeyLead
from simsbot.hands import blocker
from simsbot.hands.input import PLAYER_QUIET_SECONDS
from simsbot.hands.jobs import BotHands
from simsbot.lead import LumiLead
from simsbot.lumi import MODEL, LumiPlayer
from simsbot.memory import LifeMemory
from simsbot import situations
from simsbot.monitor import StateMonitor
from simsbot.notes import game_summary
from simsbot.rules import RuleBrain, sleeping
from simsbot.server import StateServer
from simsbot.strings import GameStrings
from simsbot.window_lead import WindowLead

log = logging.getLogger("sims-bot")

# Bez stanja ovoliko sekundi = igra pauzirana, u meniju ili zatvorena.
SILENCE_SECONDS = 15.0
# Igra stoji, a ni LUMI, ni korisnik (prekidac), ni otvoren prozor koji mod zna nisu razlog: posle ovoliko sekundi
# ruke traze prozor na ekranu i zatvaraju ga (proba 30.11.: "Aged Up" je drzao igru 71 s).
STUCK_SECONDS = 4.0
UNBLOCK_EVERY_SECONDS = 8.0
VISION_EVERY_SECONDS = 20.0   # Claude gleda sliku najvise ovoliko cesto
# Toliko posle prvog stanja moda koji zna za osvezavanje bot trazi da mod ucita noviju razvojnu kopiju.
RELOAD_MOD_SECONDS = 5.0
# Na pocetku LUMI ne odlucuje dok ruke ne krenu (igrac pusti mis, igra u prvom planu); najduze ovoliko.
START_WAIT_MAX_SECONDS = 60.0
# Obavestenje u igri dok prekidac korisnika (Ctrl+Alt+P) drzi pauzu.
OPERATOR_HOLD_TEXT = "Short break - back in a moment."
# --minutes: koliko se najduze ceka da igra stane pre nego sto se bot ugasi (mod je tada ionako pauzira).
TIMED_PAUSE_SECONDS = 45.0


def lumi_plays(kind: str) -> bool:
    """Igra li LUMI (a ne pravila): zadato 'lumi' i ima kljuca."""
    return kind != "rules" and bool(os.getenv("ANTHROPIC_API_KEY", "").strip())


def make_brain(kind: str, log_dir: Path, strings: GameStrings | None = None) -> "RuleBrain | LumiLead":
    """'lumi' (podrazumevano) ili 'rules' - testovi nikad ne zovu pravi API."""
    key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    if not lumi_plays(kind):
        return RuleBrain()
    client = anthropic.Anthropic(api_key=key, timeout=20.0, max_retries=1)
    brain = LumiLead(LumiPlayer(client, log_dir=log_dir, strings=strings),
                     memory=LifeMemory(REPO_ROOT / "cache" / "lumi_life.json"))
    # Brojevi grupa kreci od vremena pokretanja: stari last_batch iz moda posle restarta bota ne moze da zavrsi novu grupu.
    brain.batch = int(time.time()) % 1_000_000 * 1000
    return brain


def describe_brain(brain: "RuleBrain | LumiLead") -> str:
    if isinstance(brain, LumiLead):
        return f"Igra LUMI ({MODEL}): svaki potez je njen - prvo kaze, pa uradi."
    return "Igraju samo pravila (nema ANTHROPIC_API_KEY ili je zadato --brain rules)."


# Sim koga LUMI igra na strimu (sejvovi LUMI test / LUMI strim); SIMS_PLAY_AS u .env ili --sim ga menja.
DEFAULT_PLAY_AS = "Ervin Rogers"
PLAY_AS_HELP_SECONDS = 15.0   # plumbob i dalje nije prebacen: uputstvo igracu


class SimsBot:
    def __init__(self, log_dir: Path = LOG_DIR, brain: str = "lumi", strings: GameStrings | None = None,
                 hands=None, play_as: str | None = None) -> None:
        """`hands`: bilo sta sa start(job) i start_click(...) - u botu BotHands (pravi kursor), u testovima lazne ruke ili nista.

        `play_as`: Sim koga LUMI igra (ime i prezime). Dok je plumbob na drugom Simu iz istog domacinstva, LUMI
        ne igra, a mod prebacuje plumbob; sejv bez tog Sima se igra normalno.
        """
        self.brain = make_brain(brain, log_dir, strings)
        self.play_as = play_as
        self._wrong_since: float | None = None   # od kada je plumbob na pogresnom Simu
        self._wrong_told = False
        self.hands = hands
        # Strim (attach_stage): kuda idu LUMI-ine recenice i opis igre; prekidac korisnika.
        self.stage = None
        self._stage_loop: asyncio.AbstractEventLoop | None = None
        self.operator_hold = False
        self.game_paused = False   # dok traje prekidac: igra je javila da stoji
        self._lumi_down_said = False
        self._stuck_since: float | None = None   # od kada igra stoji bez poznatog razloga
        self._unblock_at = self._vision_at = float("-inf")
        self._unblocking = False
        self._closed_window = False              # ruke su zatvorile prozor: ako igra i dalje stoji, taster brzine
        self.windows = WindowLead(self.brain, hands) if isinstance(self.brain, LumiLead) else None
        self.actions = ActionLead(hands) if isinstance(self.brain, LumiLead) and hands is not None else None
        # Dan D: brzina i pauza tasterom (rezerva: mod, kao pre). Bez ruku sve ide kao do sada.
        self.keys = (KeyLead(hands, stopped=self._keys_stopped)
                     if isinstance(self.brain, LumiLead) and hasattr(hands, "start_keys") else None)
        self.clock = time.monotonic
        self._reload_since: float | None = None
        self._started = False                  # ruke su jednom krenule (ili ih nema) - posle toga se vise ne ceka
        self._start_wait: float | None = None  # od kada bot ceka ruke na pocetku
        self._want_options = True   # iz poslednjeg celog stanja; lako stanje ga samo ponovi
        self.monitor = StateMonitor(log_dir, strings, show_options=not isinstance(self.brain, LumiLead))
        self._messages: list[str] = []
        self._lock = threading.Lock()
        self._latest: dict | None = None
        self._received_at = 0.0
        self._loop: asyncio.AbstractEventLoop | None = None
        self._wake = asyncio.Event()

    def on_state(self, payload: dict) -> dict:
        """Poziva ga HTTP nit za svako stanje iz igre. Mora biti brz."""
        # LUMI (Claude) razmislja u pozadini, pa njen potez ide u odgovoru na
        # neko od sledecih stanja. Pravila (--brain rules) odgovaraju odmah.
        state = payload.get("state") or {}
        if self.operator_hold:
            self.game_paused = bool(state.get("held")) or state.get("speed") == "PAUSED"
            # Prekidac korisnika: igra stoji (mod je drzi dok odgovor nosi 'hold'), niko nista ne zadaje.
            reply = {"ok": True, "action": None, "want_options": False, "hold": OPERATOR_HOLD_TEXT}
            if self.windows is not None:
                reply["windows"] = True   # prozor koji iskoci ceka LUMI posle pauze (mod mu tada ne gasi rok)
            return reply
        if state.get("knock"):
            self._check_stuck(state)
            # Mod kuca dok igra stoji: samo potvrda, LUMI ne trosi pozive.
            reply = {"ok": True, "action": None, "want_options": False}
            if self.keys is not None:
                # Bez ovoga mod ne bi saznao da je pauza od tastera P njegova (held=lumi).
                try:
                    reply.update(self.keys.on_state(state, None, self.brain.hold()))
                except Exception:
                    log.exception("Tasteri (KeyLead) nisu obradili kucanje.")
            if self._reload_wanted(state):
                reply["reload_mod"] = True   # igra stoji, a upravo tada mod treba da se osvezi
            return reply
        self._stuck_since, self._closed_window = None, False
        # Lako stanje (mod ga salje na 0.5 s dok ruke rade): nema potreba ni sta Sim radi. Mozak, ispis i
        # brzina ga preskacu, inace bi konzola pisala "radi: nista", a brzina skakala 2 <-> 3.
        light = bool(state.get("light"))
        # Na pocetku (igrac jos drzi mis posle pokretanja bota) LUMI ceka ruke - inace bi mod ubacio
        # njen prvi potez bez kursora. Samo jednom: kasnije pomeren mis i dalje predaje radnje modu.
        wrong_sim = None if light else self._wrong_sim(state)
        if light or not self._hands_started():
            result, want_options, messages = None, self._want_options, []
        elif wrong_sim is not None:
            result, want_options, messages = None, False, wrong_sim
        else:
            result, want_options, messages = self.brain.decide(state)
            self._want_options = want_options
            # Dan D: panel ide u red ruku pre klika radnje (kao igrac koji prvo pogleda, pa uradi).
            look = self.brain.take_look() if self.keys is not None and hasattr(self.brain, "take_look") else None
            if look:
                try:
                    self.keys.look(look)
                except Exception:
                    log.exception("Panel nije otvoren.")
        if not light:
            self._tell_stage(state)   # i dok ruke cekaju miran mis: chat mora da zna da LUMI igra
        # Obicne radnje: ruke ih zadaju klikom, mod ih ubacuje tek kad ruke zakazu (ActionLead).
        # Greska u ruci ne sme da baci LUMI-in potez: bez ruku mod sam zadaje radnju / predaje izbor.
        action_reply = {}
        if self.actions is not None:
            try:
                if result and result.get("actions"):
                    result = self.actions.mark(result, state, *self.brain.last_mark)
                action_reply = self.actions.on_state(state, messages, (payload.get("mod_version"), payload.get("seq")))
            except Exception:
                log.exception("Radnje klikom (ActionLead) nisu obradile stanje - mod ubacuje sam.")
                action_reply = {}
        # Prozori koji iskacu: LUMI bira, ruke klikcu, mod garantuje (poruke idu u isti ispis).
        window_reply = {}
        if self.windows is not None:
            try:
                window_reply = self.windows.on_state(state, messages)
            except Exception:
                log.exception("Prozori (WindowLead) nisu obradili stanje.")
                window_reply = {}
        with self._lock:
            if not light:
                self._latest = payload
            self._received_at = time.monotonic()
            self._messages.extend(messages)
        if self._loop is not None:
            self._loop.call_soon_threadsafe(self._wake.set)
        reply = {"ok": True, "action": None, "want_options": want_options}
        if situations.QUIET_STATES:
            reply["quiet_states"] = list(situations.QUIET_STATES)   # mod salje 'house' samo uz ovaj spisak (korak B)
        if isinstance(self.brain, LumiLead):
            reply.update(result or {})  # 'actions' (do 3 radnje redom) ili 'action' (budjenje)
            reply.update(window_reply)  # 'windows', 'window_plan', 'window'
            reply.update(action_reply)  # 'hands_job', 'pie_seen' dok ruke rade na radnji
            hold = self.brain.hold()
            keys_reply = None
            if self.keys is not None:
                try:
                    keys_reply = self.keys.on_state(state, None if light else self.brain.speed(state), hold)
                except Exception:
                    log.exception("Tasteri (KeyLead) nisu obradili stanje - brzinu drzi mod.")
            if keys_reply is not None:
                reply.update(keys_reply)   # 'keys' (bot pritiska tastere) ili rezerva: 'speed', 'hold', 'unpause'
            else:
                if not light:
                    reply["speed"] = self.brain.speed(state)
                if hold:
                    reply["hold"] = hold  # LUMI ne odgovara - mod drzi igru na pauzi
        else:
            reply["action"] = result
        if getattr(self.brain, "door_waiting", None) and reply.get("keys") and state.get("speed") in ("SPEED2", "SPEED3"):
            if self.brain.speed(dict(state)) == "NORMAL":
                reply["speed"] = "NORMAL"   # neko zvoni: mod usporava odmah, taster ceka da ruke zavrse
        if wrong_sim is not None:
            reply["play_as"] = self.play_as   # mod prebacuje plumbob (game_api.switch_active_sim)
        if self._reload_wanted(state):
            reply["reload_mod"] = True  # mod ucita noviju razvojnu kopiju (build.py --install) ako postoji
        return reply

    def _check_stuck(self, state: dict) -> None:
        """Kucanje: igra stoji. Ako za to nema poznatog razloga, ruke zatvaraju prozor koji je drzi."""
        hold = getattr(self.brain, "hold", None)
        if (state.get("held") or state.get("window") or (hold is not None and hold())
                or state.get("speed") not in (None, "PAUSED")):
            self._stuck_since = None
            return
        now = self.clock()
        if self._stuck_since is None:
            self._stuck_since = now
        if now - self._stuck_since >= STUCK_SECONDS:
            self._unblock(now)

    def _unblock(self, now: float, ask: bool = True) -> None:
        start = getattr(self.hands, "start_unblock", None)
        if start is None or self._unblocking or self.operator_hold or now - self._unblock_at < UNBLOCK_EVERY_SECONDS:
            return
        started = getattr(self.hands, "started", None)
        if started is not None and not started():
            return
        if self._closed_window and hasattr(self.hands, "start_keys"):
            self._closed_window, self._unblock_at = False, now
            log.info("Prozor je zatvoren, a igra i dalje stoji - ruke je pustaju tasterom 2.")
            self.hands.start_keys(["2"], lambda outcome: None)
            return
        ask = ask and now - self._vision_at >= VISION_EVERY_SECONDS
        if ask:
            self._vision_at = now
        self._unblock_at, self._unblocking = now, True
        log.info("Igra stoji bez poznatog razloga - ruke traze prozor na ekranu.")

        def done(outcome) -> None:
            self._unblocking = False
            self._closed_window = outcome.ok and outcome.why.startswith("zatvoren")
            log.info("Prozor na ekranu: %s%s", outcome.why, " (%s)" % ", ".join(outcome.steps) if outcome.steps else "")
        try:
            start(done, ask)
        except Exception:
            self._unblocking = False
            log.exception("Zatvaranje prozora nije pokrenuto.")

    def _keys_stopped(self) -> bool:
        """Tasteri stoje: prekidac korisnika, ili ruke jos cekaju miran mis (proba 29.11.: to se brojalo kao neuspeh)."""
        started = getattr(self.hands, "started", None)
        return self.operator_hold or (started is not None and not started())

    def _wrong_sim(self, state: dict) -> list[str] | None:
        """Poruke kad je plumbob na drugom Simu iz domacinstva (LUMI tada ne igra), inace None."""
        name = state.get("name")
        if (not self.play_as or not name or name == self.play_as
                or self.play_as not in (state.get("household") or [])):
            self._wrong_since, self._wrong_told = None, False
            return None
        now = self.clock()
        messages = []
        if self._wrong_since is None:
            self._wrong_since = now
            messages.append(f"Igra vodi {name}, a LUMI igra {self.play_as} - mod prebacuje plumbob.")
        elif now - self._wrong_since >= PLAY_AS_HELP_SECONDS and not self._wrong_told:
            self._wrong_told = True
            messages.append(f"Plumbob nije prebacen ({self.play_as} je mozda van kuce) - klikni njegov portret dole levo.")
        return messages

    # ------------------------------------------------------------ strim

    def attach_stage(self, stage, loop: asyncio.AbstractEventLoop) -> None:
        """LUMI-ine recenice idu u stage.say_game, a chat iz stage.recent_chat u njen potez."""
        self.stage, self._stage_loop = stage, loop
        if isinstance(self.brain, LumiLead):
            self.brain.on_say = lambda say, kind: loop.call_soon_threadsafe(stage.say_game, say, time.monotonic())
            self.brain.chat_feed = stage.recent_chat
            self.brain.worn_feed = stage.worn_now

    def set_operator_hold(self, on: bool, quiet: bool = False) -> None:
        """Prekidac korisnika (nit precica): ruke staju i igra se pauzira, ili obrnuto. quiet: LUMI to ne najavljuje."""
        if on == self.operator_hold:
            return
        self.game_paused = False
        self.operator_hold = on
        log.info("Prekidac: igra i ruke STOJE (Ctrl+Alt+R za nastavak)." if on else "Prekidac: igra i ruke nastavljaju.")
        hold = getattr(self.hands, "hold", None)
        if hold is not None:
            hold(on)
        if not quiet:
            self._to_stage("say_canned", "pause" if on else "resume")

    def _to_stage(self, method: str, *args) -> None:
        if self.stage is not None and self._stage_loop is not None:
            self._stage_loop.call_soon_threadsafe(getattr(self.stage, method), *args)

    def _tell_stage(self, state: dict) -> None:
        """Opis igre za odgovore chatu; jednom 'lumi_down' kad LUMI prestane da odgovara."""
        if self.stage is None:
            return
        try:
            self._to_stage("set_game", game_summary(state, list(getattr(self.brain, "history", [])),
                                                    list(getattr(self.brain, "recent_events", []))))
            self._to_stage("set_sleeping", sleeping(state.get("doing")) is not None)
            self._to_stage("set_away", any(job.get("at_work") for job in state.get("jobs") or []))
            hold = getattr(self.brain, "hold", None)
            down = bool(hold()) if hold is not None else False
            if down and not self._lumi_down_said:
                self._to_stage("say_canned", "lumi_down")
            self._lumi_down_said = down
        except Exception:
            log.exception("Stanje igre nije poslato na strim.")

    def _hands_started(self) -> bool:
        """False dok ruke na pocetku cekaju miran mis (BotHands.started); posle prvog True uvek True."""
        if self._started:
            return True
        hands = self.actions.hands if self.actions is not None else None
        started = getattr(hands, "started", None)
        if started is None or started():
            self._started = True
            if started is not None:
                log.info("Ruke spremne - LUMI krece.")
            return True
        now = self.clock()
        if self._start_wait is None:
            self._start_wait = now
            log.info("Ruke cekaju: pusti mis i ostavi igru u prvom planu (%d s mira), pa LUMI krece.", PLAYER_QUIET_SECONDS)
        if now - self._start_wait >= START_WAIT_MAX_SECONDS:
            self._started = True
            log.warning("Ruke ni posle %d s nisu krenule - LUMI krece, a radnje ubacuje mod dok ruke ne budu spremne.",
                        START_WAIT_MAX_SECONDS)
        return self._started

    def _reload_wanted(self, state: dict) -> bool:
        """Prvih RELOAD_MOD_SECONDS posle prvog stanja moda koji zna za 'reload_mod'."""
        now = self.clock()
        if self._reload_since is None and "reload_mod" in (state.get("features") or []):
            self._reload_since = now
        return self._reload_since is not None and now - self._reload_since <= RELOAD_MOD_SECONDS

    async def pause_after(self, seconds: float, sleep=asyncio.sleep, before_pause=None) -> bool:
        """--minutes: od kretanja ruku odbroji, pauzira igru i vrati se. True = igra je javila da stoji.

        before_pause (strim): korutina pre pauze - LUMI se odjavi dok igra jos ide; pauza se tada ne najavljuje.
        """
        while not self._started:
            await sleep(1.0)
        log.info("Traje %.0f min, pa bot sam pauzira igru%s.", seconds / 60,
                 " (LUMI se pre toga odjavi)" if before_pause is not None else "")
        await sleep(seconds)
        if before_pause is not None:
            log.info("Vreme je isteklo - LUMI se odjavljuje.")
            try:
                await before_pause()
            except Exception:
                log.exception("Odjava nije uspela - pauziram igru i bez nje.")
        log.info("Vreme je isteklo - pauziram igru.")
        self.set_operator_hold(True, quiet=before_pause is not None)
        for _ in range(int(TIMED_PAUSE_SECONDS)):
            if self.game_paused:
                log.info("Igra je pauzirana.")
                return True
            await sleep(1.0)
        log.warning("Igra nije potvrdila pauzu - mod je pauzira kad se bot ugasi.")
        return False

    async def run(self) -> None:
        self._loop = asyncio.get_running_loop()
        connected = False
        while True:
            try:
                await asyncio.wait_for(self._wake.wait(), timeout=SILENCE_SECONDS)
            except TimeoutError:
                pass
            self._wake.clear()

            with self._lock:
                payload, self._latest = self._latest, None
                messages, self._messages = self._messages, []
                silent_for = time.monotonic() - self._received_at
            if payload is not None and not connected:
                log.info("Igra je povezana (mod %s).", payload.get("mod_version", "?"))
                connected = True
            for message in messages:
                log.info(message)

            if payload is not None:
                for line in self.monitor.update(payload):
                    log.info(line)
            elif connected and silent_for >= SILENCE_SECONDS:
                log.warning(
                    "Igra ne salje stanje %.0f s - pauzirana, u meniju ili zatvorena.",
                    silent_for,
                )
                connected = False
                # Ni kucanje ne stize: gleda se samo slika (zatamnjen ekran), bez Claude-a - mozda je igra u meniju.
                if silent_for < 10 * SILENCE_SECONDS:
                    self._unblock(self.clock(), ask=False)


def keep_console(log_dir: Path) -> None:
    """Ispis probe i u fajl: terminal pamti samo poslednjih 1000 redova."""
    handler = logging.FileHandler(log_dir / datetime.now().strftime("console-%Y-%m-%d_%H-%M-%S.log"), encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s  %(levelname)s  %(message)s"))
    logging.getLogger().addHandler(handler)


async def run_bot(bot: "SimsBot", minutes: float | None, farewell=None, after=None) -> None:
    """Bot dok ga korisnik ne ugasi, ili do isteka --minutes (strim: odjava, pauza, pa after - gasenje OBS-a)."""
    if minutes is None:
        await bot.run()
        return
    timer = asyncio.create_task(bot.pause_after(minutes * 60, before_pause=farewell))
    tasks = [asyncio.create_task(bot.run()), timer]
    try:
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()
        if timer in done and after is not None:
            await after()
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


# Posle odjave: toliko se ceka pre gasenja strima (OBS salje sa malim kasnjenjem, poslednje reci da se cuju).
END_TAIL_SECONDS = 5.0


async def end_obs_stream(sleep=asyncio.sleep) -> None:
    """Kraj strima: posle kratke pauze OBS gasi strim (obs.py); ako ne moze, jasna poruka da se ugasi rucno."""
    import obs

    await sleep(END_TAIL_SECONDS)
    error = await obs.stop_stream()
    if error is None:
        log.info("OBS: strim je ugasen.")
    else:
        log.warning("OBS: strim NIJE ugasen (%s) - ugasi ga rucno (Stop Streaming).", error)


def start_stream(bot: SimsBot, fake_chat: Path | None):
    """Stage (jedna LUMI: chat, glas, avatar), chat sa Twitcha ili iz fajla i precice za prekidac."""
    from config import load_config
    from simsbot.fake_chat import play_fake_chat
    from simsbot.hotkeys import PAUSE_HOTKEY, RESUME_HOTKEY, Hotkeys
    from stage import Stage
    from twitch_chat import run_chat

    config = load_config()
    stage = Stage(config)
    stage.silent_pace = not config.can_speak    # proba bez glasa ide istim tempom kao strim
    bot.attach_stage(stage, asyncio.get_running_loop())
    stage.start()
    chat = play_fake_chat(fake_chat, stage) if fake_chat is not None else run_chat(config, stage)
    task = asyncio.create_task(chat, name="chat")
    task.add_done_callback(_chat_ended)
    if sys.platform == "win32":
        Hotkeys({PAUSE_HOTKEY: lambda: bot.set_operator_hold(True),
                 RESUME_HOTKEY: lambda: bot.set_operator_hold(False)}).start()
    log.info("Strim: %s. Prekidac: Ctrl+Alt+P pauza, Ctrl+Alt+R nastavak.",
             "lazni chat iz %s" % fake_chat if fake_chat is not None else "Twitch chat")
    return stage, task


def _chat_ended(task: asyncio.Task) -> None:
    if task.cancelled():
        return
    error = task.exception()
    if error is not None:
        log.error("Chat je prestao da radi (%s) - LUMI i dalje igra, ali ne cita chat.", error)


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s", datefmt="%H:%M:%S")
    parser = argparse.ArgumentParser(description="Sims bot")
    # Mod u igri uvek gadja 8770 (bridge.py) - drugi port je samo za testove.
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help=argparse.SUPPRESS)
    parser.add_argument("--log-dir", type=Path, default=LOG_DIR, help=argparse.SUPPRESS)
    parser.add_argument("--brain", choices=("lumi", "rules"), default="lumi", help=argparse.SUPPRESS)
    parser.add_argument("--no-hands", action="store_true",
                        help="LUMI bira u prozorima, mod predaje bez kursora")
    parser.add_argument("--stream", action="store_true",
                        help="strim: Twitch chat, glas i avatar iz .env - LUMI igra i prica sa chatom")
    parser.add_argument("--sim", default=os.getenv("SIMS_PLAY_AS", DEFAULT_PLAY_AS), metavar="IME",
                        help=f"Sim koga LUMI igra (podrazumevano {DEFAULT_PLAY_AS}; prazno = ko god je izabran)")
    parser.add_argument("--fake-chat", type=Path, metavar="FAJL",
                        help="kao --stream, ali chat stize iz snimljenog fajla (proba bez Twitcha)")
    parser.add_argument("--minutes", type=float, metavar="N",
                        help="posle N minuta igre bot pauzira igru i ugasi se; uz --stream LUMI se pre toga "
                             "odjavi, a OBS ugasi strim (obs.py); ispis ide i u logs/console-*.log")
    args = parser.parse_args()
    if args.minutes is not None:
        if args.minutes <= 0:
            parser.error("--minutes mora biti vece od 0")
        args.log_dir.mkdir(parents=True, exist_ok=True)
        keep_console(args.log_dir)
        if sys.platform == "win32":   # racunar i ekran ne spavaju dok bot radi (ES_CONTINUOUS | SYSTEM | DISPLAY)
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000003)
    if args.fake_chat is not None:
        os.environ["TWITCH_MOCK"] = "1"   # Twitch kljucevi tada nisu potrebni
    port = args.port

    strings = GameStrings(REPO_ROOT / "cache")
    log.info("Tekstovi igre: %d (prava imena radnji, predmeta i prozora).", len(strings.strings))
    hands = None
    if lumi_plays(args.brain) and not args.no_hands and sys.platform == "win32":
        hands = BotHands(LOG_DIR / "hands" / datetime.now().strftime("bot-%Y-%m-%d_%H-%M-%S"), strings=strings)
    if hands is not None:
        hands.vision = blocker.Vision(anthropic.Anthropic(timeout=20.0, max_retries=1), MODEL)
    bot = SimsBot(args.log_dir, args.brain, strings, hands, play_as=args.sim.strip() or None)
    server = StateServer(port, bot.on_state)
    server.start()
    log.info("Sims bot slusa na 127.0.0.1:%d. Pokreni Sims i ucitaj sejv. Ctrl+C za kraj.", port)
    log.info(describe_brain(bot.brain))
    if bot.windows is not None:
        log.info("Ruke: ukljucene (prozori i radnje kursorom; mod preuzima posle 2 neuspeha ili 15 s)." if hands is not None
                 else "Ruke: iskljucene (--no-hands) - prozore i radnje bira LUMI, predaje mod.")
    stage, chat_task = None, None
    if args.stream or args.fake_chat is not None:
        stage, chat_task = start_stream(bot, args.fake_chat)
    farewell = stage.farewell if stage is not None else None
    after = end_obs_stream if args.stream and args.fake_chat is None else None
    try:
        await run_bot(bot, args.minutes, farewell=farewell, after=after)
    finally:
        server.stop()
        if chat_task is not None:
            chat_task.cancel()
            await asyncio.gather(chat_task, return_exceptions=True)
        if stage is not None:
            summary = stage.summary()
            if summary:
                log.info("Potroseno na strimu: %s", summary)
            await stage.aclose()
        if args.minutes is not None:
            log.info("KRAJ STRIMA." if after is not None else "KRAJ PROBE.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nZaustavljeno.")
    except OSError as exc:
        print(f"\nServer nije pokrenut: {exc}\nDa li je sims_bot.py vec pokrenut u drugom prozoru?")
        raise SystemExit(1)
