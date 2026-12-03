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

Radnje rukama (R2.2): grupa radnji sa 'hands' se ne zadaje odmah - mod ceka da bot kursorom klikne na
predmet i izabere stavku u kruznom meniju. Mod pritom javlja gde je koja radnja ('hands_batch'), cuva
izbor u meniju (samo LUMI-ina stavka prolazi) i potvrdjuje kad se radnja pojavi u redu od igraca.
Ako ruke ne stignu (rok 15 s po radnji, 8 s kad je hitno, bot ne javlja 3 s, pozar, bot nestao),
mod sam zadaje sve sto je preostalo - kao i pre.
"""

import collections
import json
import os
import random
import sys
import time

from . import VERSION, game_api, log, people, snapshot
from . import reload as _reload
from .bridge import BotBridge


def _refresh_people():
    """Proba 30.11. 18:13: reload.py u igri ne osvezava sam sebe, a u starom 'people' nije bio na spisku.

    Igra upaljena sa starom verzijom bi do gasenja radila sa starim people.py; ovde se ucita jednom i tu.
    """
    if "people" in _reload.ORDER:
        return
    import importlib.machinery

    folder = _reload.dev_folder()
    path = os.path.join(folder, "people.pyc") if folder else None
    if path and os.path.exists(path):
        importlib.machinery.SourcelessFileLoader("lumi_sims.people", path).exec_module(people)
        log.info("Osvezen i people (reload.py u igri je stariji).")


try:
    _refresh_people()
except Exception:
    log.exception("people nije osvezen.")

# Stanje ide botu na ovoliko stvarnih sekundi. Krace = LUMI brze reaguje (od
# trenutka kad nesto treba odluciti do njene radnje prodju dva slanja + njen odgovor).
SEND_EVERY_SECONDS = 2.5
PLAY_AS_EVERY_SECONDS = 5.0   # bot trazi drugog Sima (plumbob): najvise jedan pokusaj na ovoliko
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
# Radnje kojih nema na pokvarenom predmetu; popravka i ciscenje uvek smeju.
BROKEN_USE_WORDS = {"wash", "use", "take", "shower", "bath", "brush", "watch", "sitting"}
BROKEN_FIX_WORDS = {"repair", "replace", "unclog", "clean", "mop", "upgrade"}
# Proba sveta (faza R, R2.1): stanje ide botu na 0.5 s; bez bota 15 s proba se sama zavrsava.
WORLD_SEND_EVERY_SECONDS = 0.5
WORLD_IDLE_SECONDS = 15.0
WORLD_MAX_EVENTS = 40        # poslednjih dogadjaja kuka koje mod pamti
WORLD_EVENTS_PER_STATE = 20  # najvise dogadjaja u jednom stanju
WORLD_MAX_STARTED = 20       # najvise radnji koje proba prati kao svoje
# Radnje rukama (R2.2): najduze ovoliko po radnji dok ruke rade, pa mod ubacuje sam.
HANDS_ACTION_MAX_SECONDS = 20.0   # najduzi rok ruku po radnji (drustvene radnje kroz podmenije, proba 29.11.)
HANDS_URGENT_SECONDS = 10.0       # rok do ovoliko = hitna grupa (opasnost); posle prve radnje vazi HANDS_NORMAL_SECONDS
HANDS_NORMAL_SECONDS = 15.0
# Bot javlja 'more' kad je meni otvoren i LUMI-ina stavka je u njemu (proba 2.12.: mod je preuzeo Hand Buzzer dok su
# ruke citale poslednji natpis). Rok te radnje se produzava jednom, najvise za ovoliko.
HANDS_MORE_MAX_SECONDS = 10.0
# Bot salje 'walking' dok meta (Sim) hoda: ruke cekaju da stane (odluka korisnika 3.12.), rok se tada ne broji.
HANDS_WALK_MAX_SECONDS = 20.0     # po radnji najvise ovoliko zaustavljenog roka
HANDS_WALK_FRESH_SECONDS = 1.5    # 'walking' vazi dok ga bot ponavlja (odgovor na ~0.5 s)
HANDS_SILENT_SECONDS = 3.0      # bot ne javlja (nema 'hands_job') ovoliko - mod preuzima
HANDS_PEOPLE_EVERY_SECONDS = 1.0   # dok ruke rade: da li neko zvoni i da li je meta jos tu
DOOR_DROP_EVERY_SECONDS = 60.0
SOMEONE_AT_DOOR = "neko je na vratima"
TARGET_LEFT = "Sim je otisao"
HANDS_SEND_EVERY_SECONDS = 0.5  # lako stanje botu dok grupa radnji postoji
HANDS_OPEN = ("waiting", "focus", "clicking")         # radnja jos nije gotova
MENU_MISSING = "radnje nema u meniju"          # razlog ruku kad stavke nema u meniju igre (jobs.py)
# Ruke je prekinuo prozor igre (jobs.WINDOW_OPEN): 'wait' sa ovim razlogom vraca radnju na "waiting" i rok krece
# iznova, pa je posle prozora ruke pokusaju ponovo (action_lead.py).
WINDOW_RETRY = "prozor igre je otvoren"
NOT_IN_GAME_MENU = "nije u meniju igre"         # ishod: mod je ne ubacuje (dan D)
# Dan D (proba 28.11.): prolaznik ode sa spiska dok LUMI bira - radnja sa spiska vazi jos ovoliko, dok je osoba tu.
OFFER_GRACE_SECONDS = 20.0
PERSON_GONE = "osoba je otisla"
# Dogadjaji kuka koji idu botu (pie_events). Kamera ne: igra je javlja stotine puta u sekundi dok se pomera,
# pa bi istisnula hover i meni; polozaj kamere ide kao posebno polje stanja ("camera").
HANDS_EVENTS = ("hover", "menu", "select")
# Kad je ovaj modul ucitan (posle lumi.reload je nov) - razvojna kopija novija od ovoga se ucitava.
LOADED_AT = time.time()



def add_option_categories(snap, options):
    """Kategorije menija za miksere iz liste (i njihovi roditelji) idu u snap['categories'] (korak C)."""
    keys = [o.get("category") for o in options if o.get("category")]
    if not keys:
        return
    try:
        snap.setdefault("categories", {}).update(people.categories(keys))
    except Exception:
        log.exception("Kategorije radnji nisu procitane.")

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
        self.quiet_states = None  # spisak obicnih stanja predmeta (prefiksi) iz kataloga bota (korak B)
        self.coverage = None      # izvestaj pokrivenosti u izradi (game_api.CoverageScan, lumi.coverage)
        self.coverage_path = None # gde se upisuje kad je gotov
        # Bot sme da zada samo radnju koja je bila u poslednjoj poslatoj listi.
        self.offered = {}
        self._grace = {}         # id -> (natpis, osoba ili None, do kada vazi): radnje sa prosle liste
        self._persons = {}       # id radnje sa poslednje liste -> osoba (str) ili None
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
        # Grupa radnji za ruke (R2.2): None dok je nema; vidi _hands_begin.
        self._hands = None
        self._pie_seen = 0           # bot je primio dogadjaje kuka do ovog broja
        self._reset_guard()

    def _reset_guard(self):
        self._bot_lost_at = None     # kad je primeceno da bota nema
        self._guard_done = False     # u ovom prekidu je vec pauzirano (igrac sme da nastavi sam)
        self._held = None            # mod je pauzirao igru: "bot" (bot nestao) ili "lumi" (LUMI ne odgovara)
        self._hold_ignored = False   # igrac je sam pustio igru dok LUMI ne odgovara - ne pauziramo ponovo
        self._resume_speed = None
        self._door_dropped = {}      # gost na vratima -> kad je poslednji put prekinuo ruke
        self._last_hold = False      # poslednji odgovor bota je jos nosio 'hold' (dan D: tasteri)
        self._last_probe = 0.0

    def start(self):
        """Posle svakog ucitavanja zone - stari tajmer (ako ga ima) se gasi."""
        self.stop()
        self.offered = {}
        self._scan = self._ready = None
        self._reset_guard()
        if self._hands is not None:  # nova zona: stari parovi i mete ne vaze, cuvar ne sme da ostane
            try:
                self._hands_drop("promena zone")
            except Exception:
                log.exception("Grupa radnji za ruke nije zatvorena pri promeni zone.")
                self._hands_abort("promena zone")
        if self._window is not None:
            self._expire_safely("promena zone")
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
                options, stats, pairs, house = self._ready
                self._ready = None  # sledeci tik pocinje novu listu
                snap["options"], snap["options_stats"] = options, stats
                snap["house"] = house
                snap["house_quiet"] = len(self.quiet_states or ())
                add_option_categories(snap, options)
                self._new_offer(options, pairs, time.monotonic())
            self.bridge.offer(self._attach(snap))
        except Exception:
            log.exception("Stanje nije poslato.")

    def _new_offer(self, options, pairs, now):
        """Nova lista radnji za LUMI. Radnje sa prosle liste kojih vise nema vaze jos OFFER_GRACE_SECONDS."""
        fresh = {o["id"]: "%s (%s)" % (o["action"], o["object"]) for o in options}
        for option_id, label in self.offered.items():
            if option_id not in fresh and option_id not in self._grace:
                self._grace[option_id] = (label, self._persons.get(option_id), now + OFFER_GRACE_SECONDS)
        self._grace = dict((k, v) for k, v in self._grace.items() if v[2] > now and k not in fresh)
        game_api.offer_pairs(pairs, keep=list(self._grace))
        self.offered = fresh
        self._persons = dict((o["id"], o.get("person")) for o in options)

    def _offered_label(self, option_id):
        """(natpis, None) za radnju sa liste ili iz OFFER_GRACE_SECONDS; inace (None, razlog)."""
        label = self.offered.get(option_id)
        if label is not None:
            return label, None
        grace = self._grace.get(option_id)
        if grace is None or grace[2] <= time.monotonic():
            return None, "radnja nije bila u ponudjenoj listi"
        if grace[1] is not None and not game_api.sim_on_lot(grace[1]):
            return None, PERSON_GONE
        return grace[0], None

    def _attach(self, snap):
        """Uz stanje ide i ishod poslednjih radnji i prozora, i prozor koji je sada otvoren."""
        if self._held:
            snap["held"] = self._held        # dan D: bot zna da je pauza njegova (tasteri)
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
        # Kamera i Sim u svakom stanju: ruke vracaju Sima u kadar kad ode (proba 2026-10-28: iznosio djubre van kadra).
        snap["camera"] = game_api.camera_pose()
        try:
            snap["sim_pos"] = game_api.sim_position(game_api.active_sim_info())
        except Exception:   # glavni meni / ucitavanje: nema klijenta
            snap["sim_pos"] = None
        if self._hands is not None:
            snap["hands_batch"] = self._hands_state()
            snap["pie_events"] = [e for e in self.world_events if e["n"] > self._pie_seen
                                  and e.get("what") in HANDS_EVENTS][:WORLD_EVENTS_PER_STATE]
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

    def _hold_for_lumi(self, reason, by_keys=False):
        """Bot javlja da LUMI ne odgovara: igra stoji dok se ne vrati - nista se ne desava bez nje.

        by_keys (dan D): bot sam pritiska P - mod ne pauzira, nego preuzme pauzu koju vidi (held=lumi).
        """
        self._last_hold = bool(reason)
        if not reason:
            self._hold_ignored = False
            return
        if self._held or self._hold_ignored:
            return
        if by_keys:
            if game_api.game_speed() != "PAUSED":
                return
            self._held, self._resume_speed = "lumi", None
            log.info("LUMI ne odgovara - igra je PAUZIRANA (taster). Nastavlja se kad se LUMI vrati; "
                     "za igranje bez nje samo pusti igru dalje.")
            self._notify(reason)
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
            # Igrac je sam pustio igru - od sada igra po svom. Dan D: ako je LUMI vec bila tu (bez 'hold'),
            # igru je pustio bot tasterom, pa to nije igrac.
            self._hold_ignored = self._held == "lumi" and self._last_hold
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
            if reply is not None and not reply.get("hold") and reply.get("keys") and self._resume_speed is None:
                # Dan D: pauza je od tastera P - nastavlja je bot tasterom brzine, mod samo obradi potez.
                self._last_hold = False
                self._handle_reply(reply)
                return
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
            snap = snapshot.build()
            if self._held:
                snap["held"] = self._held
            self.bridge.offer(snap)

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

    def start_coverage(self, sim_info, path):
        """lumi.coverage: izvestaj se pravi u delovima uz listu radnji, pa se upise u path."""
        self.coverage = game_api.CoverageScan(sim_info)
        self.coverage_path = path

    def _coverage_step(self):
        scan = self.coverage
        if scan is None:
            return
        try:
            finished = scan.step()
        except Exception:
            log.exception("Izvestaj pokrivenosti nije uspeo.")
            self.coverage = None
            return
        if not finished:
            return
        self.coverage = None
        try:
            with open(self.coverage_path, "w", encoding="utf-8") as fh:
                json.dump(scan.data, fh, ensure_ascii=False, indent=1, default=str)
            log.info("lumi.coverage: %s (%s)", self.coverage_path, scan.data["stats"])
            game_api.notify("LUMI", "Izvestaj pokrivenosti je upisan.")
        except Exception:
            log.exception("Izvestaj pokrivenosti nije upisan.")

    def _scan_tick(self):
        if self._reload_due and self._hands is None and self._window is None and self._world is None:
            # Osvezavanje ceka dok grupa radnji, prozor ili proba rade (svi imaju rok) - inace bi se izgubili.
            self._reload_due = False
            from . import reload

            try:
                reload.reload_all()
            except Exception:
                log.exception("lumi.reload (reload_mod) nije uspeo - ostaje stari kod.")
            return
        if not self.enabled:
            if self._hands is not None:
                self._hands_drop("lumi.pause")  # igrac preuzima: cuvar izbora ne sme da ostane
            return
        if self._test_due is not None and time.monotonic() >= self._test_due[0]:
            kind, self._test_due = self._test_due[1], None
            self._open_test_window(kind)
        if self._window is not None:
            try:
                self._window_tick()
            except Exception:
                log.exception("Otvoren prozor nije obradjen - mod preda izbor.")
                self._expire_safely("greska")
        if self._hands is not None:
            try:
                self._hands_tick(time.monotonic())
            except Exception:
                log.exception("Grupa radnji za ruke nije obradjena - mod zadaje sve sto je preostalo.")
                self._hands_abort("greska u modu")
        try:
            if self._world is not None:
                self._world_tick(time.monotonic())
                return
            if (not self._held and self._window is None and self._hands is None
                    and game_api.game_speed() == "PAUSED"):
                self._knock(time.monotonic())
        except Exception:
            log.exception("Proba sveta ili kucanje nije obradjeno.")
        if self._held:
            try:
                self._probe()
            except Exception:
                log.exception("Provera dok igra stoji nije uspela.")
            return
        self._coverage_step()   # lumi.coverage: deo izvestaja (~15 ms), samo cita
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
            self._scan = game_api.OptionScan(sim_info, quiet=self.quiet_states)
        if self._scan.step():
            self._ready = (self._scan.options, self._scan.stats, self._scan.pairs, self._scan.house)
            self._scan = None

    def _handle_reply(self, reply):
        if not reply:
            return
        self.want_options = bool(reply.get("want_options", True))
        self.visible_windows = bool(reply.get("windows"))
        if reply.get("quiet_states"):
            self.quiet_states = tuple(str(prefix) for prefix in reply["quiet_states"])
        if reply.get("window_plan"):
            self._plan_window(reply["window_plan"])
        if reply.get("window"):
            self._window_command(reply["window"])
        self._world_reply(reply.get("world"))
        if reply.get("reload_mod"):
            self._want_reload()
        self._hold_for_lumi(reply.get("hold"), by_keys=bool(reply.get("keys")))
        self._set_speed(reply.get("speed"))
        if reply.get("unpause") and game_api.game_speed() == "PAUSED":
            # Dan D: rezerva za tastere - pauza ne sme da ostane zauvek.
            if game_api.resume_game(reply["unpause"]):
                log.info("Igra nastavljena (rezerva za tastere): %s", reply["unpause"])
            self._held = None
        if reply.get("play_as"):
            handle_play_as(reply["play_as"])
        handle_focus_sim(reply.get("focus_sim"))
        try:
            self._pie_seen = max(self._pie_seen, int(reply.get("pie_seen") or 0))
        except (TypeError, ValueError):
            pass
        if reply.get("hands_job"):
            self._hands_reply(reply["hands_job"])
        actions = reply.get("actions")
        if actions:
            self.run_batch(reply.get("batch"), actions, hands=bool(reply.get("hands")),
                           max_seconds=reply.get("hands_max_seconds") or HANDS_NORMAL_SECONDS)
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

    def run_batch(self, batch, actions, hands=False, max_seconds=HANDS_NORMAL_SECONDS):
        """Vise radnji redom - idu u red igre (ikonice gore levo), kao kad ih igrac naklika.

        Svaka se proverava i zadaje posebno; ishod svake ide botu u 'last_batch'.
        Sa hands=True (bot koji klika misem) radnje ne idu odmah u red nego cekaju ruke - vidi _hands_begin.
        """
        if self._hands is not None:
            self._hands_flush("nova grupa")  # ne bi trebalo da se desi - LUMI ne pita dok ceka potvrdu
        if hands and self.bridge.connected is True and self.enabled:
            self._hands_begin(batch, actions, max_seconds)
            return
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
        label, refused = self._offered_label(option_id)
        if label is None:
            ok, result = False, refused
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
            if reply.get("keys") and reply.get("hold"):
                # Dan D: pauza je od tastera P (LUMI ne odgovara) - mod je preuzima, pa je bot posle i pusta.
                self._hold_for_lumi(reply["hold"], by_keys=True)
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
        try:
            event = json.loads(json.dumps(event, default=str))  # sve sto nije prost podatak postaje tekst
        except Exception:
            log.exception("Dogadjaj sveta nije pretvoren u JSON.")
            event = {"what": event.get("what")}
        self.world_events.append(dict(event, n=self._world_n))
        if self._hands is not None:
            try:
                self._hands_event(event)
            except Exception:
                log.exception("Dogadjaj sveta nije obradjen za ruke.")
                game_api.guard_select(-1)  # greska: nista se ne sme izabrati dok meni ne bude obradjen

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
        self._world = None
        game_api.world_recording(self._hands is not None or self.world_manual)
        snap = self._attach(snapshot.light())
        snap["world"] = {"active": False, "done": self._world_done, "why": why}
        self.bridge.offer(snap)
        log.info("Proba sveta: kraj (%s), otkazano %d", why, cancelled)

    # ------------------------------------------------------------ radnje rukama (R2.2)
    def _hands_begin(self, batch, actions, max_seconds):
        """Grupa radnji za ruke. Odbijene (nije u listi, nema Sima) dobijaju ishod odmah, kao danas;
        ostale cekaju kursor jedna po jedna. Radnja bez mete: mod odmah zadaje sam."""
        now = time.monotonic()
        sim_info = game_api.active_sim_info()
        items = []
        for index, action in enumerate(list(actions)[:MAX_BATCH]):
            option_id = action.get("id", "")
            label, refused = self._offered_label(option_id)
            item = {"index": index, "id": option_id, "label": label,
                    "reason": action.get("reason", ""), "interrupt": bool(action.get("interrupt")),
                    "status": "waiting", "target": None, "attempt": 0, "step": None, "why": None,
                    "interaction": None, "ok": False, "result": None, "by": "mod"}
            if action.get("cancel"):
                # Prekid (npr. budjenje) ide odmah, kao i pre - ne ceka kursor.
                item["id"] = "cancel:%s" % action["cancel"]
                item["ok"], item["result"] = self.cancel(action["cancel"], item["reason"])
                item["label"], item["status"] = self.last_action["label"], "skipped"
            elif item["label"] is None:
                self._hands_reject(item, refused)
            elif sim_info is None:
                self._hands_reject(item, "nema aktivnog Sima")
            items.append(item)
        pairs = game_api.hold_pairs([item["id"] for item in items if item["status"] == "waiting"])
        self._hands = {"batch": batch, "items": items, "max": min(float(max_seconds), HANDS_ACTION_MAX_SECONDS),
                       "pairs": pairs, "current": 0, "heard": now, "started": now, "begun": now, "tick_at": now,
                       "sent": now}
        for item in items:
            if item["status"] != "waiting":
                continue
            try:
                item["target"] = game_api.action_target(item["id"], pairs.get(item["id"]))
            except Exception:
                log.exception("Meta radnje %s nije procitana.", item["id"])
            if item["target"] is None:
                phone = str(item["id"]).startswith("phone:")
                self._hands_push(item, "telefon - mod" if phone else "nema mete")
                if phone:
                    item["by"] = "mod-phone"   # ruke jos ne klikcu ikonicu telefona (korak D)
        waiting = sum(1 for item in items if item["status"] == "waiting")
        self._hands["first"] = next((item["index"] for item in items if item["status"] == "waiting"), None)
        if waiting:
            game_api.world_recording(True)
            game_api.guard_select(-1)  # dok grupa postoji ne sme nista da se izabere osim LUMI-ine stavke
            log.info("Ruke: grupa %s - %d radnji ceka kursor", batch, waiting)
        self._hands_sync(now)

    @staticmethod
    def _hands_reject(item, why):
        item["status"], item["result"] = "skipped", why
        log.info("Radnja %s ODBIJENA: %s%s", item["label"] or item["id"], why,
                 (" (bot: %s)" % item["reason"]) if item["reason"] else "")

    def _hands_state(self):
        hands = self._hands
        keys = ("index", "id", "label", "status", "target", "step", "attempt", "why", "interaction")
        current = self._hands_item()
        if current is not None and current.get("target"):
            # Polozaj tekuce mete iznova (Sim hoda); stari ostaje ako se ne procita.
            position = game_api.object_position(current["target"]["id"])
            if position is not None:
                current["target"] = dict(current["target"], pos=position)
        return {"batch": hands["batch"], "current": hands["current"],
                "items": [dict((key, item[key]) for key in keys) for item in hands["items"]]}

    def _hands_item(self):
        """Radnja na kojoj ruke sada rade (prva koja nije gotova), ili None."""
        hands = self._hands
        if hands is None:
            return None
        for item in hands["items"]:
            if item["status"] in HANDS_OPEN:
                return item
        return None

    def _hands_sync(self, now):
        """Tekuca radnja; kad se promeni, njeni rokovi krecu iznova. Nema je = kraj grupe."""
        hands = self._hands
        item = self._hands_item()
        if item is None:
            self._hands_finish()
            return None
        if item["index"] != hands["current"]:
            hands["current"], hands["started"], hands["heard"] = item["index"], now, now
        return item

    @staticmethod
    def _hands_guard(item, value):
        item["guard"] = value
        game_api.guard_select(value)

    def _hands_want(self, item):
        game_api.want_menu_item(item["target"]["id"], item["id"], self._hands["pairs"].get(item["id"]))

    def _hands_reply(self, job):
        """Nalog bota za tekucu radnju: focus (kamera), clicking (trazi se stavka u meniju) ili giveup."""
        hands = self._hands
        if hands is None or job.get("batch") != hands["batch"]:
            return
        hands["heard"] = time.monotonic()  # bot je ziv, pa i kad nalog nije za tekucu radnju
        item = self._hands_item()
        if item is None or job.get("index") != item["index"]:
            return
        do, attempt = job.get("do"), int(job.get("attempt") or 0)
        if job.get("walking"):
            item["walking_at"] = time.monotonic()
        if job.get("more") and not item.get("more"):
            try:
                extra = min(float(job["more"]), HANDS_MORE_MAX_SECONDS)
            except (TypeError, ValueError):
                extra = 0.0
            if extra > 0:
                item["more"] = extra
                hands["started"] += extra
                hands["begun"] += extra
                log.info("Ruke: %s - meni sa stavkom je otvoren, rok +%.0f s", item["label"] or item["id"], extra)
        if do == "focus":
            if item.get("focused") != attempt:  # jednom po pokusaju, i kad se nalog ponavlja
                item.update(focused=attempt, status="focus", step="focus", attempt=attempt, selected_at=None)
                self._hands_guard(item, -1)
                self._hands_want(item)
                ok, result = game_api.focus_camera(item["target"]["id"])
                if not ok:
                    log.info("Ruke: %s - kamera nije pomerena: %s", item["label"], result)
        elif do == "clicking":
            if item["status"] != "clicking" or item["attempt"] != attempt:
                item.update(status="clicking", step="clicking", attempt=attempt, selected_at=None)
                self._hands_guard(item, -1)  # do menija nista ne sme da se izabere; meni sam postavlja cuvara
                self._hands_want(item)
                sim_info = game_api.active_sim_info()
                rows = game_api.queue_details(sim_info) if sim_info is not None else []
                item["queue_before"] = set(row["id"] for row in rows)
        elif do == "wait" and job.get("why") == WINDOW_RETRY and item["status"] in ("focus", "clicking"):
            self._hands_guard(item, -1)
            game_api.want_menu_item(None)
            item.update(status="waiting", step=None, focused=None, selected_at=None)
            hands["started"] = hands["heard"] = time.monotonic()
            log.info("Ruke: %s - prekinute prozorom igre, posle njega ponovo", item["label"] or item["id"])
        elif do == "giveup":
            if job.get("why") == MENU_MISSING:
                # Dan D: radnje nema u meniju igre (Snuggle, Pay Bills bez racuna) - ubacena bi bila "fantomska".
                self._hands_guard(item, -1)
                game_api.want_menu_item(None)
                self._hands_reject(item, NOT_IN_GAME_MENU)
            else:
                self._hands_push(item, job.get("why") or "ruke odustale")
            self._hands_sync(time.monotonic())

    def _hands_event(self, event):
        """Dogadjaj kuke dok ruke rade: meni dobija cuvara, a izbor LUMI-ine stavke se pamti."""
        item = self._hands_item()
        if item is None or item["status"] not in ("focus", "clicking"):
            return
        what = event.get("what")
        if what == "menu":
            want = event.get("want")
            if want is not None and event.get("target_id") == item["target"]["id"]:
                # Samo LUMI-ina stavka sme da se izabere (-1: stavke nema u meniju - ne sme nista).
                self._hands_guard(item, want["item_id"] if want.get("item_id") is not None else -1)
            else:
                self._hands_guard(item, -1)  # meni nekog drugog predmeta: ruke ga zatvaraju
        elif (what == "select" and not event.get("ignored") and item.get("guard") is not None
              and event.get("choice_id") == item["guard"]):
            # Proba 29.11. 16:15: igra je za Discuss Fine Cuisine (Ervin je kuvao) vratila "ne", a radnju stavila u red.
            # I posle "ne" se gleda red (_hands_confirm, _chosen_present) - nema druge iste radnje od moda.
            item["selected_at"] = time.monotonic()

    def _hands_tick(self, now):
        """Na 0.1 s dok grupa postoji: odgovor bota, potvrda, rokovi, a na 0.5 s lako stanje botu."""
        hands = self._hands
        dt, hands["tick_at"] = max(0.0, now - hands["tick_at"]), now
        # Vreme dok je otvoren prozor igre, ili dok bot drzi igru (prekidac korisnika, LUMI ne odgovara),
        # se ne broji: inace bi mod ubacio radnju u red dok igra stoji.
        current = self._hands_item()
        walking = (current is not None and current.get("walking_at") is not None
                   and now - current["walking_at"] < HANDS_WALK_FRESH_SECONDS
                   and current.get("walked", 0.0) < HANDS_WALK_MAX_SECONDS)
        if self._window is not None or self._held or walking:
            hands["started"] += dt
            hands["heard"] += dt
            hands["begun"] += dt
            if walking and self._window is None and not self._held:
                current["walked"] = current.get("walked", 0.0) + dt
        reply = self.bridge.take_reply()
        if reply:
            self._handle_reply(reply)
        if self._hands is not hands:
            return  # odgovor je zavrsio ili zamenio grupu
        item = self._hands_sync(now)
        if item is None:
            return
        if self._hands_confirm(item):
            item = self._hands_sync(now)
            if item is None:
                return
        if self.bridge.connected is False:
            self._hands_flush("bot nestao")
            return
        if now - hands["sent"] >= HANDS_SEND_EVERY_SECONDS:
            hands["sent"] = now
            if game_api.fire_count() > 0:
                self._hands_flush("pozar - mod odmah")
                return
            self.bridge.offer(self._attach(snapshot.light()))
        if now - hands.get("people_at", 0.0) >= HANDS_PEOPLE_EVERY_SECONDS:
            hands["people_at"] = now
            if self._hands_people(item):
                self._hands_sync(now)
                return
        if self._hands_broken(item):
            self._hands_sync(now)
            return
        urgent = hands["max"] <= HANDS_URGENT_SECONDS
        first = item["index"] == hands.get("first", item["index"])
        if urgent and first and now - hands["begun"] > hands["max"]:
            # Hitno je samo prvo (WC na ivici): kratak rok vazi za njega. Proba 29.11: WC je pojeo i rok kreveta.
            self._hands_push(item, "istekao rok ruku (hitno)")
        elif now - hands["started"] > (HANDS_NORMAL_SECONDS if urgent and not first else hands["max"]):
            self._hands_push(item, "istekao rok ruku")
        elif now - hands["heard"] > HANDS_SILENT_SECONDS:
            self._hands_push(item, "bot ne javlja")
        self._hands_sync(now)

    def _hands_people(self, item):
        """Proba 30.11. 17:55: ruke su klikale po meniju Davida koji je otisao, a Liberty je cekala na vratima.

        Neko zvoni: sve sto ceka se pusta (osim hitnog i radnje bas prema tom gostu). Meta otisla: ta radnja se preskace.
        """
        hands = self._hands
        try:
            waiting = people.door_ids()
            names = dict(waiting) if isinstance(waiting, dict) else {}
            target = item["target"]
            gone = target.get("type") == "sim" and people.is_here(target["id"]) is False
        except Exception:
            log.exception("Ljudi nisu procitani dok ruke rade.")
            return False
        targets = {str((other.get("target") or {}).get("id")) for other in hands["items"]}
        # Jedan gost prekida najvise jednom u DOOR_DROP_EVERY_SECONDS: ako ga bot ne docekuje, nema smisla ponavljati.
        now = time.monotonic()
        waiting = {pid for pid in waiting if now - self._door_dropped.get(pid, float("-inf")) >= DOOR_DROP_EVERY_SECONDS}
        if waiting and not waiting & targets and hands["max"] > HANDS_URGENT_SECONDS:
            dropped = [other for other in hands["items"] if other["status"] in HANDS_OPEN]
            why = SOMEONE_AT_DOOR
            self._door_dropped.update((pid, now) for pid in waiting)
            log.info("Na vratima: %s", ", ".join(str(names.get(pid, pid)) for pid in sorted(waiting)))
            self._set_speed("NORMAL")   # gost ne ceka dugo, a na brzini 3 su to sekunde
        elif gone:
            dropped, why = [item], TARGET_LEFT
        else:
            return False
        for other in dropped:
            self._hands_guard(other, -1)
            self._hands_reject(other, why)
        game_api.want_menu_item(None)
        return True

    def _hands_broken(self, item):
        """Predmet se pokvario dok je radnja cekala (proba 30.11.: pranje ruku): preskace se, jednom po radnji."""
        if item["status"] not in ("waiting", "focus") or item.get("broken_checked"):
            return False
        item["broken_checked"] = True
        words = game_api.name_words(str(item.get("label") or ""))
        if not words & BROKEN_USE_WORDS or words & BROKEN_FIX_WORDS:
            return False
        if not game_api.object_unusable(item["target"]["id"]):
            return False
        self._hands_guard(item, -1)
        game_api.want_menu_item(None)
        self._hands_reject(item, "predmet se pokvario")
        return True

    def _hands_confirm(self, item):
        """Radnja je u redu od igraca (izvor pie_menu) posle izbora LUMI-ine stavke: gotovo."""
        if item["status"] != "clicking" or item.get("selected_at") is None:
            return False
        sim_info = game_api.active_sim_info()
        if sim_info is None:
            return False
        before = item.get("queue_before") or set()
        new = [row for row in game_api.queue_details(sim_info)
               if row["id"] not in before and row["source"] == "pie_menu"]
        if not new:
            return False
        pair = self._hands["pairs"].get(item["id"])
        guid = getattr(getattr(pair, "affordance", None), "guid64", None)
        if guid is None:
            parts = item["id"].split(":")
            guid = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else None
        same = [row for row in new if row["guid"] == guid]
        row = (same or new)[0]
        if not same:
            log.info("Ruke: %s - u redu je druga radnja nego sto se ocekivalo: %s (guid %s, trazen %s)",
                     item["label"], row["name"], row["guid"], guid)
        item.update(status="done", interaction=row["id"], ok=True, result="u redu od igraca", by="hands")
        self._hands_guard(item, -1)
        game_api.want_menu_item(None)
        if item["interrupt"]:  # zabavu (TV...) zaustavlja mod tek sada, kao pre ubacivanja
            try:
                stopped = game_api.stop_leisure(sim_info, keep={guid, row["guid"]})
            except Exception:
                stopped = []
                log.exception("Zabava nije zaustavljena.")
            if stopped:
                log.info("Ruke: %s - zaustavljeno: %s", item["label"], ", ".join(stopped))
        log.info("Ruke: %s - u redu od igraca", item["label"] or item["id"])
        return True

    def _chosen_present(self, item):
        """LUMI-ina radnja (isti guid) je u redu ili radi."""
        sim_info = game_api.active_sim_info()
        if sim_info is None:
            return True     # ne zna se - bolje ne ubacivati dvaput
        pair = (self._hands or {}).get("pairs", {}).get(item["id"])
        guid = getattr(getattr(pair, "affordance", None), "guid64", None)
        if guid is None:
            parts = item["id"].split(":")
            guid = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else None
        try:
            rows = game_api.queue_details(sim_info)
        except Exception:
            return True
        return guid is None or any(row["guid"] == guid for row in rows)

    def _hands_push(self, item, why):
        """Ruke nisu uspele (ili ih nema): mod sam zadaje radnju, kao pre ruku."""
        self._hands_guard(item, -1)  # kasni klik u meniju ne sme da prodje posle ubacivanja
        game_api.want_menu_item(None)
        if item.get("selected_at") is not None:
            if self._chosen_present(item) or getattr(self, "_window", None) is not None:
                # Igra je primila LUMI-in izbor i radnja je tu (ili je otvorila prozor): ubacivanje bi je udvostrucilo.
                item.update(status="done", why=why, ok=True, result="izbor primljen, red nije potvrdjen", by="hands")
                log.info("Ruke: %s - izbor primljen, red nije potvrdjen (%s) - mod ne ubacuje drugi put",
                         item["label"] or item["id"], why)
                return
            target = (item.get("target") or {}).get("id")
            replace = "replace" in str(item.get("label") or item.get("id") or "").lower()
            if target is not None and replace and game_api.object_broken(target) is False:
                # Proba 29.11. 16:51: frizider je zamenjen na istom mestu (isti predmet) - mod ga je "menjao" opet
                # i igra je odbila ("does not have the <Unavailable> state").
                item.update(status="done", why=why, ok=True, result="zamenjeno odmah", by="hands")
                log.info("Ruke: %s - izbor primljen, predmet vise nije pokvaren (zamenjen)", item["label"] or item["id"])
                return
            if target is not None and not game_api.object_exists(target):
                # Proba 28.11: "Replace" - predmet je odmah zamenjen novim, u redu nema nista. Ubacivanje bi
                # samo dalo lazno "igra odbila".
                item.update(status="done", why=why, ok=True, result="uradjeno odmah", by="hands")
                log.info("Ruke: %s - izbor primljen, predmeta vise nema (uradjeno odmah)", item["label"] or item["id"])
                return
            # Proba 27.11: "Clean Up" je primljen, a nikad se nije pojavio u redu - bot je javio "krenulo" za nista.
            log.info("Ruke: %s - izbor primljen, ali radnje nema u redu - mod je ubacuje", item["label"] or item["id"])
        hands = self._hands
        pair = hands["pairs"].get(item["id"]) if hands is not None else None
        sim_info = game_api.active_sim_info()
        if sim_info is None:
            ok, result = False, "nema aktivnog Sima"
        else:
            try:
                ok, result = game_api.push_held(sim_info, item["id"], pair, item["interrupt"])
            except Exception as exc:
                log.exception("Radnja %s nije zadata.", item["id"])
                ok, result = False, "greska: %s" % exc
        item.update(status="pushed" if ok else "failed", why=why, ok=bool(ok), result=result, by="mod")
        log.info("Ruke: %s - mod ubacio sam (%s): %s", item["label"] or item["id"], why, result)

    def _hands_flush(self, why):
        """Sve preostale radnje odmah zadaje mod (pozar, bot nestao, nova grupa)."""
        while True:
            item = self._hands_item()
            if item is None:
                break
            self._hands_push(item, why)
        self._hands_sync(time.monotonic())

    def _hands_drop(self, why):
        """lumi.pause usred grupe: preostale radnje se ne zadaju, samo se javlja da nisu uradjene."""
        for item in self._hands["items"]:
            if item["status"] in HANDS_OPEN:
                item.update(status="failed", why=why, ok=False, result=why, by="mod")
        log.info("Ruke: grupa %s - odustalo se (%s)", self._hands["batch"], why)
        self._hands_sync(time.monotonic())

    def _hands_abort(self, why):
        """Greska u obradi grupe: preostalo zadaje mod, grupa se zatvara."""
        try:
            self._hands_flush(why)
        except Exception:
            log.exception("Grupa radnji za ruke nije zatvorena kako treba.")
        if self._hands is not None:
            self._hands = None
            game_api.guard_select(None)
            game_api.want_menu_item(None)
            game_api.world_recording(self._world is not None or self.world_manual)

    def _hands_finish(self):
        """Nijedna radnja nije u toku: ishod grupe ide botu u 'last_batch' (isti oblik kao i pre + 'by')."""
        hands = self._hands
        results = [{"id": item["id"], "label": item["label"], "ok": bool(item["ok"]),
                    "result": item["result"], "by": item["by"]} for item in hands["items"]]
        by_hands = sum(1 for row in results if row["by"] == "hands")
        game_api.guard_select(None)
        game_api.want_menu_item(None)
        self.last_batch = {"batch": hands["batch"], "results": results}
        if results:
            self.last_action = dict((key, results[-1][key]) for key in ("id", "label", "ok", "result"))
        log.info("Ruke: grupa %s - %d rukama, %d mod", hands["batch"], by_hands, len(results) - by_hands)
        try:
            self.bridge.offer(self._attach(snapshot.build()))  # ishod odmah, ne tek na sledecem tiku
        except Exception:
            log.exception("Ishod grupe radnji nije poslat odmah.")
        self._hands = None
        game_api.world_recording(self._world is not None or self.world_manual)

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
        dt, window["tick_at"] = max(0.0, now - window.get("tick_at", now)), now
        if self._held:
            window["opened"] += dt   # dok bot drzi igru (prekidac korisnika), rok prozora stoji
        elif now - window["opened"] >= limit:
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
        try:
            plan = window.get("plan")
            if plan is None:
                if self._hands is None:
                    return True
                # Dok ruke rade, kursor ne sme da odgovori na prozor koji LUMI nije izabrala:
                # prozor ide svojim putem (plan, rok).
                window["events"].append(dict(event, ok=False, ignored=True, by="player",
                                             t=round(time.monotonic() - window["opened"], 2)))
                log.info("Prozor %s: klik bez LUMI-inog plana se ne pusta dok ruke rade (%s)", event["id"], event)
                return False
            response = window["plan_response"]
            what = event.get("what")
            if what == "pick":
                if event.get("recipe_id") is not None and not event.get("picks"):
                    # Izbor recepta ide kroz dialog_pick_result(id, [], recipe_id=X): prazan izbor nije greska.
                    differs = plan.get("recipe_id") is not None and plan["recipe_id"] != event["recipe_id"]
                else:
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
        except Exception:
            # Cuvar ne sme da pusti klik kad ne zna sta je LUMI izabrala: klik se odbija, prozor ide po roku.
            log.exception("Cuvar klika u prozoru nije uspeo - klik se odbija.")
            self._expire_safely("greska u cuvaru")
        return False

    def _expire_safely(self, reason):
        """Otvoren prozor se zatvara odgovorom (plan ili pravilo); ako ni to ne ide, ostaje igracu."""
        window = self._window
        if window is None:
            return
        try:
            self._expire(window, reason)
        except Exception:
            log.exception("Prozor nije zatvoren odgovorom - ostaje igracu.")
            if self._window is window:
                self._window = None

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


_play_as_tried = {"at": None}


def handle_play_as(name, now=None):
    """Bot trazi da LUMI igra tog Sima: plumbob se prebaci na njega (najvise jednom na PLAY_AS_EVERY_SECONDS)."""
    now = time.monotonic() if now is None else now
    last = _play_as_tried["at"]
    if last is not None and now - last < PLAY_AS_EVERY_SECONDS:
        return
    _play_as_tried["at"] = now
    try:
        ok, why = game_api.switch_active_sim(name)
    except Exception:
        log.exception("Plumbob nije prebacen na %s.", name)
        return
    if why != "vec je aktivan":
        log.info("Plumbob na %s: %s (%s).", name, "da" if ok else "ne", why)


_focus_seen = {"number": None}


def handle_focus_sim(number):
    """Bot trazi kameru na Simu (broj zahteva raste): radi se jednom po broju."""
    if not number or number == _focus_seen["number"]:
        return
    _focus_seen["number"] = number
    try:
        ok, why = game_api.focus_active_sim()
    except Exception:
        log.exception("Kamera nije vracena na Sima.")
        return
    log.info("Kamera na Sima: %s (%s).", "da" if ok else "ne", why)
