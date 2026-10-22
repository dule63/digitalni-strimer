"""Otkucaji moda: dok igra tece, salje stanje botu i izvrsava njegove radnje.

Tajmer igre kuca svakog minuta vremena u igri (u glavnom toku igre). Na
svakom tiku se proverava da li je bot poslao radnju i napravi se deo liste
mogucih radnji; slanje stanja se ogranicava na ~5 s stvarnog vremena - na
brzini 3 minut u igri traje manje od sekunde, pa bi bez toga bot bio zatrpan.

Prozore igre sa izborom (koji bi zaustavili igru) mod odmah odgovara sam. Uz bot
sa rukama ('windows') prozor ceka LUMI i ruke; mod pritom cuva njen plan (pogresan
klik ne pusta igri, sam preda njen izbor) i rok: 20 s, ili odmah kad bot nestane.

Dok igra stoji (pauza) mod kuca botu na 5 s lakim stanjem ('knock'): bez toga bot ne bi znao da
je mod tu. Odgovor na kucanje mod obradjuje samo za probu sveta i 'reload_mod' - radnje i brzina
cekaju dok igra ne krene. Bot sa poljem 'world' vodi probu sveta (kamera, klik, kruzni meni):
mod tada salje lako stanje na 0.5 s, izvrsava numerisane komande ('start', 'focus', 'cancel',
'end'), belezi dogadjaje kuka i otkazuje samo ono sto je proba pokrenula; kad bota nema 15 s,
proba se zavrsava sama (igra ostaje pauzirana). 'reload_mod' u odgovoru: mod ucita noviju
razvojnu kopiju (kao lumi.reload) ako je ima.
"""

import collections
import json
import os
import random
import sys
import time

from . import VERSION, game_api, log, snapshot
from .bridge import BotBridge

# Stanje ide botu na ovoliko stvarnih sekundi. Krace = LUMI brze reaguje (od
# trenutka kad nesto treba odluciti do njene radnje prodju dva slanja + njen odgovor).
SEND_EVERY_SECONDS = 2.5
# Lista radnji se pravi u delovima na svakih 0.1 s stvarnog vremena (game_api.OptionScan).
SCAN_EVERY_SECONDS = 0.1
# Sta bot sme da prekine. Za sada samo spavanje - da ume da probudi Sima.
CANCELLABLE = ("sleep", "nap")
# LUMI sme da zada vise radnji odjednom (kao igrac koji naklika nekoliko stvari).
MAX_BATCH = 3
# Bot je bio povezan pa nestao (ugasen, pao): posle ovoliko sekundi mod pauzira
# igru, da Sim ne zivi sam satima. Dok igra stoji, veza se proverava na
# PROBE_EVERY_SECONDS; kad se bot vrati, igra se nastavlja sama.
BOT_LOST_PAUSE_SECONDS = 60.0
PROBE_EVERY_SECONDS = 5.0
# Vidljiv prozor (faza R): dok je otvoren, stanje ide botu cesce - i dok igra stoji.
WINDOW_SEND_EVERY_SECONDS = 1.0
# Prozor koji niko nije resio: posle ovoliko sekundi mod odgovara sam, da igra ne ostane zaglavljena.
WINDOW_MAX_SECONDS = 90.0
# Prozor otvoren za bota (ne probni): ruke i LUMI stizu za ~7 s, posle ovoga mod preda
# LUMI-in izbor (ili pravilo ako plana nema).
WINDOW_BOT_MAX_SECONDS = 20.0
# lumi.window: prozor se otvara posle ovoliko sekundi, da igrac stigne da zatvori konzolu.
TEST_WINDOW_DELAY_SECONDS = 5.0
# Dok igra stoji, mod kuca botu lakim stanjem ('knock') - inace bot ne zna da je mod tu.
KNOCK_EVERY_SECONDS = 5.0
# Proba sveta (faza R, R2.1): stanje ide botu na 0.5 s; bez bota 15 s proba se sama zavrsava.
WORLD_SEND_EVERY_SECONDS = 0.5
WORLD_IDLE_SECONDS = 15.0
WORLD_MAX_EVENTS = 40        # poslednjih dogadjaja kuka koje mod pamti
WORLD_EVENTS_PER_STATE = 20  # najvise dogadjaja u jednom stanju
WORLD_MAX_STARTED = 20       # najvise radnji koje proba prati kao svoje
# Kad je ovaj modul ucitan (posle lumi.reload je nov) - razvojna kopija novija od ovoga se ucitava.
LOADED_AT = time.time()


class Ticker:
    def __init__(self):
        self.bridge = BotBridge(version=VERSION)
        self.enabled = True
        self._timer = None
        self._scan_timer = None
        self._last_sent = 0.0
        # Bot trazi listu radnji samo kad mu treba - pravljenje liste kosta.
        self.want_options = True
        self._scan = None   # lista u izradi (game_api.OptionScan)
        self._ready = None  # gotova lista, ide uz sledece stanje
        # Bot sme da zada samo radnju koja je bila u poslednjoj poslatoj listi.
        self.offered = {}
        self.last_action = None
        self.last_batch = None   # ishod poslednje grupe radnji: {"batch": broj, "results": [...]}
        self.last_dialog = None
        # Bot koji ume da resava prozore "rukama" javlja 'windows': tada se prozori
        # prikazuju i cekaju, umesto da mod odmah odgovori sam.
        self.visible_windows = False
        self.test_window = False     # sledeci prozor je proba (lumi.window) - prikazi ga i prati
        self._test_due = None        # (kada, vrsta) probnog prozora koji tek treba otvoriti
        self._window = None          # otvoren prozor koji ceka odgovor
        self._window_sent = 0.0
        self._answering = False      # odgovor upravo salje mod (ne igrac)
        self._last_knock = 0.0       # kad je poslednji put kucano (igra stoji)
        self._knock_logged = False
        # Proba sveta: None dok nije pocela; inace {"speed_before", "targets", "at_start", "started"}.
        self._world = None
        self._world_done = None      # ishod poslednje komande: {"cmd", "do", "ok", "result"}
        self._world_last_cmd = 0
        self._world_ack = 0          # bot je primio dogadjaje do ovog broja
        self._world_seen_at = 0.0    # kad je stigla poslednja komanda/signal bota
        self._world_sent = 0.0
        self._world_n = 0
        self.world_events = collections.deque(maxlen=WORLD_MAX_EVENTS)
        self.world_manual = False    # lumi.world on: dogadjaji se beleze i bez probe
        self._reload_due = False
        self._reload_noted = False
        self._reset_guard()

    def _reset_guard(self):
        self._bot_lost_at = None     # kad je primeceno da bota nema
        self._guard_done = False     # u ovom prekidu je vec pauzirano (igrac sme da nastavi sam)
        self._held = None            # mod je pauzirao igru: "bot" (bot nestao) ili "lumi" (LUMI ne odgovara)
        self._hold_ignored = False   # igrac je sam pustio igru dok LUMI ne odgovara - ne pauziramo ponovo
        self._resume_speed = None
        self._last_probe = 0.0

    def start(self):
        """Posle svakog ucitavanja zone - stari tajmer (ako ga ima) se gasi."""
        self.stop()
        self.offered = {}
        self._scan = self._ready = None
        self._reset_guard()
        _hook_dialogs()  # posle lumi.reload kuka mozda jos ne postoji
        _hook_world()
        self._timer = game_api.start_repeating_timer(self, self._tick, sim_minutes=1)
        try:
            self._scan_timer = game_api.start_real_time_timer(self, self._scan_tick, SCAN_EVERY_SECONDS)
        except Exception:
            self._scan_timer = None
            log.exception("Tajmer za listu radnji nije pokrenut - lista se pravi na tiku igre (sporije).")
        log.info("Tajmer pokrenut - saljem stanje botu na svakih %ss.", SEND_EVERY_SECONDS)

    def stop(self):
        for name in ("_timer", "_scan_timer"):
            handle = getattr(self, name)
            if handle is None:
                continue
            try:
                game_api.stop_timer(handle)
            except Exception:
                log.exception("Tajmer nije ugasen.")
            setattr(self, name, None)

    def _tick(self):
        if not self.enabled:
            return
        try:
            self._handle_reply(self.bridge.take_reply())
        except Exception:
            log.exception("Odgovor bota nije obradjen.")
        if self._scan_timer is None:
            self._scan_tick()

        now = time.monotonic()
        try:
            self._guard_bot(now)
        except Exception:
            log.exception("Provera da li je bot tu nije uspela.")
        if now - self._last_sent < SEND_EVERY_SECONDS:
            return
        self._last_sent = now
        try:
            snap = snapshot.build()
            if self._ready is not None and snap.get("game_running"):
                options, stats, pairs = self._ready
                self._ready = None  # sledeci tik pocinje novu listu
                snap["options"], snap["options_stats"] = options, stats
                game_api.offer_pairs(pairs)
                self.offered = {o["id"]: "%s (%s)" % (o["action"], o["object"]) for o in options}
            self.bridge.offer(self._attach(snap))
        except Exception:
            log.exception("Stanje nije poslato.")

    def _attach(self, snap):
        """Uz stanje ide i ishod poslednjih radnji i prozora, i prozor koji je sada otvoren."""
        if self.last_action is not None:
            snap["last_action"] = self.last_action
        if self.last_batch is not None:
            snap["last_batch"] = self.last_batch
        if self.last_dialog is not None:
            snap["last_dialog"] = self.last_dialog
        window = self._window
        if window is not None:
            snap["window"] = dict(window["info"], events=list(window["events"]), plan=window.get("plan"),
                                  open_seconds=round(time.monotonic() - window["opened"], 1))
        if self._world is not None:
            snap["world"] = self._world_state()
        return snap

    def _guard_bot(self, now):
        """Bot je bio tu pa nestao: posle BOT_LOST_PAUSE_SECONDS igra se pauzira."""
        bridge = self.bridge
        if bridge.connected is not False or bridge.last_ok_at is None:
            # Povezan - ili bot u ovoj igri jos nije ni bio tu (igrac igra sam).
            self._bot_lost_at, self._guard_done = None, False
            return
        if self._bot_lost_at is None:
            self._bot_lost_at = now
        if self._guard_done or now - self._bot_lost_at < BOT_LOST_PAUSE_SECONDS:
            return
        self._guard_done = True  # jednom po prekidu - ako igrac sam nastavi, ne diramo vise
        speed = game_api.pause_game()
        if speed is None:
            return
        self._held, self._resume_speed = "bot", speed
        log.info("Sims bot je nestao - igra je PAUZIRANA. Nastavlja se sama kad se bot vrati; "
                 "za igranje bez bota samo pusti igru dalje.")
        self._notify("Sims bot is gone, so the game is paused. It resumes when the bot is back.")

    def _hold_for_lumi(self, reason):
        """Bot javlja da LUMI ne odgovara: igra stoji dok se ne vrati - nista se ne desava bez nje."""
        if not reason:
            self._hold_ignored = False
            return
        if self._held or self._hold_ignored:
            return
        speed = game_api.pause_game()
        if speed is None:
            return
        self._held, self._resume_speed = "lumi", speed
        log.info("LUMI ne odgovara - igra je PAUZIRANA. Nastavlja se sama kad se LUMI vrati; "
                 "za igranje bez nje samo pusti igru dalje.")
        self._notify(reason)

    def _notify(self, text):
        try:
            game_api.notify("LUMI", text)
        except Exception:
            log.exception("Obavestenje u igri nije prikazano.")

    def _probe(self):
        """Igra stoji zbog nas: povremeno posalji stanje botu; kad razlog nestane - nastavi."""
        if game_api.game_speed() != "PAUSED":
            # Igrac je sam pustio igru - od sada igra po svom.
            self._hold_ignored = self._held == "lumi"
            self._held = None
            return
        if self._held == "bot":
            if self.bridge.connected is True:
                self._held = None
                game_api.resume_game(self._resume_speed)
                log.info("Sims bot se vratio - igra se nastavlja.")
                return
        else:
            reply = self.bridge.take_reply()
            if reply is not None and not reply.get("hold"):
                self._held = None
                game_api.resume_game(self._resume_speed)
                log.info("LUMI se vratila - igra se nastavlja.")
                self._handle_reply(reply)  # njen potez koji je upravo stigao
                return
            if self.bridge.connected is False:
                self._held = "bot"  # u medjuvremenu je nestao i bot - ceka se on
        now = time.monotonic()
        if now - self._last_probe >= PROBE_EVERY_SECONDS:
            self._last_probe = now
            self.bridge.offer(snapshot.build())

    def open_test_window_later(self, kind):
        """lumi.window: prozor se otvara malo kasnije. Vraca za koliko sekundi."""
        self._test_due = (time.monotonic() + TEST_WINDOW_DELAY_SECONDS, kind)
        return int(TEST_WINDOW_DELAY_SECONDS)

    def _open_test_window(self, kind):
        sim_info = game_api.active_sim_info()
        if sim_info is None:
            return
        self.test_window = True
        try:
            game_api.open_test_window(kind, sim_info)
        except Exception:
            log.exception("Probni prozor '%s' nije otvoren.", kind)
            self._notify("Test window '%s' failed - see mod_logs/lumi_sims.log" % kind)
        finally:
            self.test_window = False

    def _scan_tick(self):
        if self._reload_due:
            self._reload_due = False
            from . import reload

            reload.reload_all()
            return
        if not self.enabled:
            return
        if self._test_due is not None and time.monotonic() >= self._test_due[0]:
            kind, self._test_due = self._test_due[1], None
            self._open_test_window(kind)
        if self._window is not None:
            try:
                self._window_tick()
            except Exception:
                self._window = None
                log.exception("Otvoren prozor nije obradjen - ostaje igracu.")
        try:
            if self._world is not None:
                self._world_tick(time.monotonic())
                return
            if not self._held and self._window is None and game_api.game_speed() == "PAUSED":
                self._knock(time.monotonic())
        except Exception:
            log.exception("Proba sveta ili kucanje nije obradjeno.")
        if self._held:
            try:
                self._probe()
            except Exception:
                log.exception("Provera dok igra stoji nije uspela.")
            return
        try:
            self._advance_scan()
        except Exception:
            self._scan = None
            log.exception("Lista radnji nije napravljena.")

    def _advance_scan(self):
        """Dok bot trazi listu: jos jedan deo liste (~15 ms)."""
        if not self.want_options:
            self._scan = self._ready = None
            return
        if self._ready is not None:
            return  # gotova lista ceka slanje
        if self._scan is None:
            sim_info = game_api.active_sim_info()
            if sim_info is None:
                return
            self._scan = game_api.OptionScan(sim_info)
        if self._scan.step():
            self._ready = (self._scan.options, self._scan.stats, self._scan.pairs)
            self._scan = None

    def _handle_reply(self, reply):
        if not reply:
            return
        self.want_options = bool(reply.get("want_options", True))
        self.visible_windows = bool(reply.get("windows"))
        if reply.get("window_plan"):
            self._plan_window(reply["window_plan"])
        if reply.get("window"):
            self._window_command(reply["window"])
        self._world_reply(reply.get("world"))
        if reply.get("reload_mod"):
            self._want_reload()
        self._hold_for_lumi(reply.get("hold"))
        self._set_speed(reply.get("speed"))
        actions = reply.get("actions")
        if actions:
            self.run_batch(reply.get("batch"), actions)
            return
        action = reply.get("action")
        if action:
            self._run(action)

    def _set_speed(self, speed):
        """LUMI upravlja brzinom kao igrac: sporije dok je Sim budan, brze dok spava ili je u skoli."""
        if not speed:
            return
        try:
            if game_api.set_game_speed(speed):
                log.info("Brzina igre: %s (zadala LUMI).", speed)
        except Exception:
            log.exception("Brzina igre nije promenjena.")

    def _run(self, action):
        if action.get("cancel"):
            self.cancel(action["cancel"], action.get("reason", ""))
        else:
            self.execute(action.get("id", ""), action.get("reason", ""), bool(action.get("interrupt")))

    def run_batch(self, batch, actions):
        """Vise radnji redom - idu u red igre (ikonice gore levo), kao kad ih igrac naklika.

        Svaka se proverava i zadaje posebno; ishod svake ide botu u 'last_batch'.
        """
        results = []
        for action in list(actions)[:MAX_BATCH]:
            self._run(action)
            results.append(self.last_action)
        self.last_batch = {"batch": batch, "results": results}

    def cancel(self, word, reason=""):
        """Prekida trenutnu radnju (npr. budjenje). Samo reci sa spiska CANCELLABLE."""
        if word not in CANCELLABLE:
            ok, result = False, "bot ne sme da prekine '%s'" % word
        else:
            sim_info = game_api.active_sim_info()
            if sim_info is None:
                ok, result = False, "nema aktivnog Sima"
            else:
                ok, result = game_api.cancel_running(sim_info, word)
        log.info("Prekid '%s' %s: %s%s", word, "URADJEN" if ok else "ODBIJEN", result,
                 (" (bot: %s)" % reason) if reason else "")
        self.last_action = {"id": "cancel:%s" % word, "label": "prekid %s" % word, "ok": ok, "result": result}
        return ok, result

    def execute(self, option_id, reason="", interrupt=False):
        """Izvrsava radnju iz poslednje liste. Isti put koristi i lumi.do."""
        label = self.offered.get(option_id)
        if label is None:
            ok, result = False, "radnja nije bila u ponudjenoj listi"
        else:
            sim_info = game_api.active_sim_info()
            if sim_info is None:
                ok, result = False, "nema aktivnog Sima"
            else:
                ok, result = game_api.push_action(sim_info, option_id, interrupt=interrupt)
        log.info("Radnja %s %s: %s%s", label or option_id, "ZADATA" if ok else "ODBIJENA",
                 result, (" (bot: %s)" % reason) if reason else "")
        self.last_action = {"id": option_id, "label": label, "ok": ok, "result": result}
        return ok, result


    # ------------------------------------------------------------ kucanje i osvezavanje
    def _knock(self, now):
        """Igra stoji: javi botu da smo tu, i obradi samo njegov nalog za probu sveta ili osvezavanje."""
        reply = self.bridge.take_reply()
        if reply:
            if not self._knock_logged:
                self._knock_logged = True
                log.info("Odgovor dok igra stoji - izvrsavam samo proba/reload")
            self._world_reply(reply.get("world"))
            if reply.get("reload_mod"):
                self._want_reload()
        if now - self._last_knock >= KNOCK_EVERY_SECONDS and now - self._last_sent >= KNOCK_EVERY_SECONDS:
            self._last_knock = now
            self.bridge.offer(self._attach(snapshot.light(knock=True)))

    def _want_reload(self):
        """Bot trazi osvezavanje: ako je razvojna kopija novija od ucitanog koda, ucitaj je."""
        from . import reload

        folder = reload.dev_folder()
        stamp = reload._dev_time(folder) if folder is not None and os.path.isdir(folder) else None
        if stamp is not None and stamp > LOADED_AT + 1.0:
            self._reload_due = True
            log.info("reload_mod: nova razvojna kopija - ucitavam")
        elif not self._reload_noted:
            self._reload_noted = True
            log.info("reload_mod: nema novije kopije")

    # ------------------------------------------------------------ proba sveta
    def on_world_event(self, event):
        """Kuka je cula nesto (hover, meni, izbor, kamera): zapamti pod rednim brojem."""
        self._world_n += 1
        self.world_events.append(dict(event, n=self._world_n))

    def _world_state(self):
        world = self._world
        sim_info = game_api.active_sim_info()
        try:
            queue = game_api.queue_details(sim_info) if sim_info is not None else []
        except Exception:
            queue = []
            log.exception("Red radnji za probu nije procitan.")
        events = [e for e in self.world_events if e["n"] > self._world_ack][:WORLD_EVENTS_PER_STATE]
        return {"active": True, "done": self._world_done, "speed_before": world["speed_before"],
                "targets": world["targets"], "queue": queue, "started": list(world["started"]),
                "events": events, "loaded_at": LOADED_AT}

    def _world_reply(self, command):
        """Nalog bota za probu sveta; svaki numerisani nalog se izvrsava jednom."""
        if not command:
            return
        self._world_seen_at = time.monotonic()
        self._world_ack = max(self._world_ack, int(command.get("seen") or 0))
        cmd = int(command.get("cmd") or 0)
        if cmd <= self._world_last_cmd:
            return
        self._world_last_cmd = cmd
        do = command.get("do")
        if do == "end":
            running = self._world is not None
            self._world_done = {"cmd": cmd, "do": do, "ok": running,
                                "result": "kraj probe" if running else "proba nije pocela"}
            self._world_end("kraj probe")
            return
        try:
            ok, result = self._world_run(do, command)
        except Exception as exc:
            log.exception("Komanda probe sveta '%s' nije uspela.", do)
            ok, result = False, "greska: %s" % exc
        self._world_done = {"cmd": cmd, "do": do, "ok": bool(ok), "result": result}

    def _world_run(self, do, command):
        if do == "start":
            if self._world is not None:
                return True, "vec radi"
            sim_info = game_api.active_sim_info()
            if sim_info is None:
                return False, "nema aktivnog Sima"
            speed = game_api.pause_game()
            before = getattr(speed, "name", str(speed)) if speed is not None else "PAUSED"
            targets = game_api.world_targets(sim_info)
            at_start = set(row["id"] for row in game_api.queue_details(sim_info))
            self._world = {"speed_before": before, "targets": targets, "at_start": at_start, "started": []}
            game_api.world_recording(True)
            log.info("Proba sveta: pocinje (igra pauzirana, bila %s), ciljeva %d", before, len(targets))
            return True, "pocelo"
        if self._world is None:
            return False, "proba nije pocela"
        if do == "focus":
            return game_api.focus_camera(command.get("target"))
        if do == "cancel":
            if command.get("id") not in self._world["started"]:
                return False, "nije pokrenuto u probi"  # mod ne otkazuje tudje radnje
            sim_info = game_api.active_sim_info()
            if sim_info is None:
                return False, "nema aktivnog Sima"
            return game_api.cancel_interaction(sim_info, command["id"])
        return False, "nepoznata komanda '%s'" % do

    def _world_tick(self, now):
        """U probi: primi nalog bota, prati radnje koje je proba pokrenula, salji lako stanje."""
        if now - self._world_seen_at > WORLD_IDLE_SECONDS:
            self._world_end("bot nestao")
            return
        if now - self._world_sent < WORLD_SEND_EVERY_SECONDS:
            return
        self._world_sent = now
        self._handle_reply(self.bridge.take_reply())
        world = self._world
        if world is None:
            return  # nalog je upravo zavrsio probu
        sim_info = game_api.active_sim_info()
        if sim_info is not None:
            for row in game_api.queue_details(sim_info):
                if (row["id"] not in world["at_start"] and row["source"] == "pie_menu"
                        and row["id"] not in world["started"] and len(world["started"]) < WORLD_MAX_STARTED):
                    world["started"].append(row["id"])
        self.bridge.offer(self._attach(snapshot.light()))

    def _world_end(self, why):
        """Kraj probe: otkazi sto je proba pokrenula, kamera na Sima. Igra OSTAJE pauzirana."""
        world = self._world
        if world is None:
            return
        cancelled = 0
        sim_info = game_api.active_sim_info()
        if sim_info is not None:
            try:
                waiting = set(row["id"] for row in game_api.queue_details(sim_info))
                for interaction_id in world["started"]:
                    if interaction_id in waiting and game_api.cancel_interaction(sim_info, interaction_id)[0]:
                        cancelled += 1
                sim = sim_info.get_sim_instance()
                if sim is not None:
                    game_api.focus_camera(sim.id)
            except Exception:
                log.exception("Kraj probe sveta: ciscenje nije do kraja uspelo.")
        if not self.world_manual:
            game_api.world_recording(False)
        self._world = None
        snap = self._attach(snapshot.light())
        snap["world"] = {"active": False, "done": self._world_done, "why": why}
        self.bridge.offer(snap)
        log.info("Proba sveta: kraj (%s), otkazano %d", why, cancelled)

    # ------------------------------------------------------------ vidljivi prozori
    def _shows_window(self, info):
        """Prozor se prikazuje i ceka ruke: proba (lumi.window) ili bot koji ume da ih resava."""
        if info["type"] == "notification" or not self.enabled or self._window is not None:
            return False
        if self.test_window:
            return True
        return self.visible_windows and self.bridge.connected is True and game_api.active_sim_info() is not None

    def _open_window(self, dialog, info):
        test, self.test_window = self.test_window, False
        # Opis ide botu kao JSON - sve sto nije prost podatak postaje tekst.
        full = json.loads(json.dumps(game_api.describe_window(dialog, info), default=str))
        self._window = {"dialog": dialog, "info": full, "opened": time.monotonic(), "events": [],
                        "test": test}
        self._window_sent = 0.0  # prvo stanje sa prozorom ide na sledecem otkucaju (0.1 s)
        log.info("Prozor igre OTVOREN, ceka odgovor: %s", full)

    def _window_tick(self):
        """Dok je prozor otvoren: primi nalog bota, salji stanje, pazi na rok."""
        window = self._window
        now = time.monotonic()
        if not game_api.window_is_open(window["dialog"]):
            self._finish_window({"what": "gone", "by": "game"})
            return
        reply = self.bridge.take_reply()
        if reply:
            self._handle_reply(reply)
        if self._window is not window:
            return
        limit = WINDOW_MAX_SECONDS if window["test"] else WINDOW_BOT_MAX_SECONDS
        if now - window["opened"] >= limit:
            self._expire(window, "istekao rok")
            return
        if not window["test"] and self.bridge.connected is False:
            self._expire(window, "bot nestao")
            return
        if now - self._window_sent >= WINDOW_SEND_EVERY_SECONDS:
            self._window_sent = now
            self.bridge.offer(self._attach(snapshot.build()))

    def _window_command(self, command):
        """Bot trazi da mod sam preda odgovor (ruke nisu uspele ili igra nije u prvom planu)."""
        window = self._window
        if window is None or command.get("id") != window["info"]["id"]:
            log.info("Nalog za prozor %s preskocen - taj prozor nije otvoren.", command.get("id"))
            return
        response = self._resolve_response(window, command.get("response"))
        self._answer(window, response, command.get("picks"), command.get("text"), "po nalogu bota")

    @staticmethod
    def _resolve_response(window, response):
        info = window["info"]
        return {"ok": info.get("ok_id"), "cancel": info.get("cancel_id")}.get(response, response)

    def _plan_window(self, plan):
        """LUMI je izabrala sta se u prozoru klikne: mod to pamti (ispravka klika, rok)."""
        window = self._window
        if window is None or plan.get("id") != window["info"]["id"]:
            log.info("Plan za prozor %s preskocen - taj prozor nije otvoren.", plan.get("id"))
            return
        window["plan"] = plan
        window["plan_response"] = self._resolve_response(window, plan.get("response"))
        log.info("Prozor %s: LUMI-in plan %s", plan.get("id"), plan)

    def guard_dialog_call(self, event):
        """Pre igre: False = ovaj klik nije LUMI-in izbor, mod umesto njega preda plan."""
        window = self._window
        if window is None or self._answering or event.get("id") != window["info"]["id"]:
            return True
        plan = window.get("plan")
        if plan is None:
            return True
        response = window["plan_response"]
        what = event.get("what")
        if what == "pick":
            differs = list(event.get("picks") or []) != plan.get("picks")
        elif what == "text":
            wanted = plan.get("text") or {}
            differs = event.get("name") in wanted and wanted[event["name"]] != event.get("value")
        elif what == "respond":
            differs = response is not None and int(event.get("response")) != response
        else:
            differs = False
        if not differs:
            return True
        # Odbijeni klik se belezi ovde: odgovor plana zatvara prozor pre nego sto igra javi 'ignored'.
        t = round(time.monotonic() - window["opened"], 2)
        window["events"].append(dict(event, ok=False, ignored=True, by="player", t=t))
        window["events"].append({"what": "guard", "got": event})
        log.info("Prozor %s: klik nije LUMI-in izbor (%s) - mod predaje plan", event["id"], event)
        self._answer(window, response, plan.get("picks"), plan.get("text"), "ispravka klika")
        return False

    def _expire(self, window, reason):
        """Rok je istekao ili bota nema: mod preda LUMI-in izbor, a bez plana pravilo."""
        plan = window.get("plan")
        if plan is None:
            self._answer_by_rule(window, reason)
            return
        answered = self._answer(window, window["plan_response"], plan.get("picks"), plan.get("text"),
                                "%s - LUMI-in izbor" % reason)
        if not answered and self._window is window:
            self._window = None  # ne mozemo ga resiti - ostaje igracu

    def _answer(self, window, response, picks, text, why):
        self._answering = True
        try:
            ok, result = game_api.answer_window(window["dialog"], response, picks, text)
        finally:
            self._answering = False
        log.info("Prozor igre %s (mod, %s): odgovor %s, izbor %s, tekst %s - %s",
                 "ODGOVOREN" if ok else "NIJE ODGOVOREN", why, response, picks, text, result)
        if not ok:
            window["events"].append({"what": "answer_failed", "result": result})
        return ok

    def _answer_by_rule(self, window, reason="istekao rok"):
        """Niko nije odgovorio na vreme: Cancel ako postoji, inace nasumicno - kao i pre."""
        info = window["info"]
        choice = choose_dialog_response(info) if info["choices"] else info.get("cancel_id")
        if not self._answer(window, choice, None, None, reason) and self._window is window:
            self._window = None  # ne mozemo ga resiti - ostaje igracu

    def on_dialog_event(self, event):
        """Igra je primila odgovor na prozor (klik u prozoru ili nas nalog)."""
        window = self._window
        if window is None or event.get("id") != window["info"]["id"]:
            return
        if event.get("ignored"):
            return  # odbijen klik je vec zabelezen u guard_dialog_call
        event = dict(event, by="mod" if self._answering else "player",
                     t=round(time.monotonic() - window["opened"], 2))
        window["events"].append(event)
        log.info("Prozor igre - igra primila: %s", event)
        if event["what"] == "respond" and event.get("ok"):
            self._finish_window(event)

    def _finish_window(self, event):
        window, self._window = self._window, None
        events = window["events"]
        picks = [e.get("picks") for e in events if e["what"] == "pick"]
        typed = dict((e.get("name"), e.get("value")) for e in events if e["what"] == "text")
        self.last_dialog = dict(
            window["info"], chosen=event.get("response"), picks=picks[-1] if picks else None,
            typed=typed or None, by=event.get("by"), events=events, plan=window.get("plan"),
            open_seconds=round(time.monotonic() - window["opened"], 1), at=round(time.time(), 3))
        log.info("Prozor igre ZATVOREN (%s): odgovor %s, izbor %s, tekst %s, otvoren %.1f s",
                 event.get("by"), event.get("response"), self.last_dialog["picks"], typed or None,
                 self.last_dialog["open_seconds"])
        try:
            # Ishod ide botu odmah - redovno stanje stize tek na sledecem tiku igre.
            self.bridge.offer(self._attach(snapshot.build()))
        except Exception:
            log.exception("Ishod prozora nije poslat odmah.")

    def on_dialog(self, dialog):
        """Prozor igre sa izborom. True = mod je odgovorio, prozor se ne prikazuje."""
        info = game_api.describe_dialog(dialog)
        if self._shows_window(info):
            self._open_window(dialog, info)
            return False
        if info["answerable"] and not self.enabled:
            info["answerable"], info["why"] = False, "lumi.pause - igra igrac"
        if not info["answerable"]:
            # Kratko - obavestenja stizu cesto.
            log.info("Prozor igre prikazan igracu (%s): %s %s", info["why"], info["kind"], info["source"])
            return False
        choice = choose_dialog_response(info)
        ok, result = game_api.answer_dialog(dialog, choice)
        log.info("Prozor igre %s: izabrano %s od %s (%s) %s", "ODGOVOREN" if ok else "NIJE ODGOVOREN",
                 choice, [c["id"] for c in info["choices"]], result, info)
        if ok:
            self.last_dialog = dict(info, chosen=choice, at=round(time.time(), 3))
        return ok


def choose_dialog_response(info):
    """Kao ugradjeni auto_respond igre: 'Cancel' ako postoji (odbij poziv, ne
    putuj nigde), inace nasumicno. Od M4 bira LUMI."""
    ids = [c["id"] for c in info["choices"]]
    if info.get("cancel_id") in ids:
        return info["cancel_id"]
    return random.choice(ids)


TICKER = Ticker()


def _on_zone_ready():
    # TICKER se trazi tek sada - posle lumi.reload to je nov tajmer sa novim kodom.
    sys.modules[__name__].TICKER.start()


def _on_dialog(dialog):
    return sys.modules[__name__].TICKER.on_dialog(dialog)


def _on_dialog_event(event):
    return sys.modules[__name__].TICKER.on_dialog_event(event)


def _on_dialog_guard(event):
    return sys.modules[__name__].TICKER.guard_dialog_call(event)


def _on_world_event(event):
    return sys.modules[__name__].TICKER.on_world_event(event)


def _hook_world():
    try:
        game_api.on_world_events(_on_world_event)
    except Exception:
        log.exception("Kuke za probu sveta nisu postavljene - kamera i meni se ne beleze.")


def _hook_dialogs():
    try:
        game_api.on_dialog_shown(_on_dialog)
    except Exception:
        log.exception("Kuka za prozore igre nije postavljena - igra ce stajati na prozorima.")
    try:
        game_api.on_dialog_events(_on_dialog_event, _on_dialog_guard)
    except Exception:
        log.exception("Kuke za odgovore na prozore nisu postavljene - mod ne vidi sta je kliknuto.")


def install():
    game_api.on_zone_ready(_on_zone_ready)
    _hook_dialogs()
    _hook_world()
    log.info("Ceka se ucitavanje sejva.")
