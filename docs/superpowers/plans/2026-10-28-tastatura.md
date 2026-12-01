# Tastatura umesto kursora i moda - plan izrade

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Sve što u Sims 4 ima prečicu (brzina, pauza, kamera, kamera na Sima, paneli) bot radi tasterom, a LUMI i dalje bira svaki potez.

**Architecture:** Ruke (`hands/input.py`) dobijaju slova, brojeve i `tap`. Nov `src/simsbot/key_lead.py` (`KeyLead`) u glavnoj niti bota odlučuje koje tastere treba pritisnuti (brzina, pauza dok LUMI ne odgovara, panel i povratak na potrebe) i šalje ih kao posao u nit ruku (`BotHands.start_keys`). Proverava ih iz polja `speed` u stanju moda, a posle dva neuspeha prelazi na mod kao rezervu. Kamera prelazi na `W A S D`, a `SimFollow` koristi `Enter`. LUMI-jev odgovor (`LumiTurn`) dobija polje `look`.

**Tech Stack:** Python 3.13 (bot, `.venv`), Python 3.7 (mod, lažna igra u testovima), pydantic, Windows `SendInput`.

**Spec:** `docs/superpowers/specs/2026-10-28-tastatura-design.md`

## Global Constraints

- Radi se u `C:\Claude\wt-r2`, grana `r2-0-ziv-kursor`. **Na istoj grani radi i druga sesija** (2026-10-28 commitovala `idle.py`, `jobs.py`, `input.py`, `lead.py`). Pre svakog taska: `git status` i `git log -3`. Ako postoje necommitovane izmene koje nisu tvoje, stani i pitaj korisnika.
- **Nema commita po tasku.** Korisnik commituje samo ono što je potvrdio u igri: posle Task 8 sledi proba u igri, pa jedan commit i push (autor `dule63 <134781227+dule63@users.noreply.github.com>`, poruka na srpskom, poslednji red `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`). Pre commita proveri `git check-ignore -q .env`.
- Komentari i docstringovi su na srpskom, ASCII bez dijakritika, kao u postojećem kodu.
- Testovi: skripte sa `check(label, got, want)` u `tests/sims/test_sims_<ime>.py`; nov test ide u `BOT_TESTS` ili `MOD_TESTS` u `tests/sims/run_all.py`. Pokretanje: `.venv\Scripts\python.exe tests\sims\run_all.py <imena>`. Testovi ne zovu pravi API i ne pomeraju pravi miš i tastaturu.
- Poznato stanje: `m2` i `m3` padaju i na `main` (zastareli testovi), ne popravljaju se ovde. Svi ostali moraju da prolaze.
- Nema posebnih proba u igri (`world_probe.py` se ne pokreće). Tasteri se proveravaju tokom prave igre.
- Raspored tastature: engleski (US) scan kodovi.
- Tasteri igre (iz spec-a): pauza `p`; brzine `1` = `NORMAL`, `2` = `SPEED2`, `3` = `SPEED3`; kamera `w a s d`; okretanje `,` `.`; zum `z` `x`; kamera na Sima `enter`; paneli `o` potrebe, `r` odnosi, `l` veštine, `j` karijera, `g` aspiracija, `i` inventar, `y` osobine.
- `look` se nudi samo za `moment.kind` u `{"free", "own", "long", "event"}`, nikad za vreme požara, i tek kad su od poslednjeg pogleda prošla bar 3 LUMI-jeva poteza.

## Review Focus

1. Igrač sam pauzira igru (ili je otvoren ekran igre): bot ne sme da pritisne taster brzine dok je igra pauzirana, osim kada je pauza njegova (mod javlja `held: "lumi"`). Test u Task 5.
2. Tasteri ne deluju (igra van prvog plana, igrač drži miš) dok je igra pauzirana zbog LUMI: igra ne sme da ostane pauzirana zauvek. Posle 2 neuspeha bot prelazi na mod (`unpause`). Testovi u Task 4 i Task 5.
3. Bot se restartuje dok je igra pauzirana njegovim `P`: novi bot vidi `held: "lumi"` i nastavlja igru. Test u Task 5.
4. Igra je u `SUPER_SPEED3` (svi spavaju), a traži se `SPEED3`: nikakav taster. Test u Task 5.
5. LUMI vrati `look` za panel koji nije ponuđen (npr. `inventory`), ili stari `cache/hands_world.json` nema odeljak za `Enter`: ništa se ne pritiska ili se koristi podrazumevana vrednost, bez greške. Testovi u Task 3 i Task 6.

---

### Task 1: Tasteri u rukama i posao tastera

**Files:**
- Modify: `src/simsbot/hands/input.py` (`KEYS`, nova `Hands.tap`, konstanta `KEY_HESITATE_SECONDS`)
- Modify: `src/simsbot/hands/jobs.py` (`BotHands.start_keys`, `BotHands.busy`)
- Test: `tests/sims/test_sims_hands.py`

**Interfaces:**
- Produces:
  - `KEYS` dobija (US scan kodovi, nijedan nije prošireni taster): `"1": 0x02, "2": 0x03, "3": 0x04, "0": 0x0B, "p": 0x19, "o": 0x18, "r": 0x13, "l": 0x26, "j": 0x24, "g": 0x22, "i": 0x17, "y": 0x15, "w": 0x11, "a": 0x1E, "s": 0x1F, "d": 0x20, "z": 0x2C, "x": 0x2D, ",": 0x33, ".": 0x34`.
  - `KEY_HESITATE_SECONDS = (0.15, 0.6)`
  - `Hands.tap(name: str) -> None`: kratko slučajno oklevanje (`KEY_HESITATE_SECONDS`), pa `press(name)`. Pre pritiska `keep_watch()` i `_check_cursor()`, kao `hold`; igrač koji drži miš ili igra van prvog plana daje `HandsStopped`.
  - `BotHands.start_keys(keys: list[str], done: Callable[[Outcome], None], read_seconds: float = 0.0) -> None`: posao u isti `HandsWorker` red. Za svaki taster `tap`, a posle poslednjeg čeka `read_seconds` (čovek čita panel). Ishod je `Outcome(True, "tasteri")`, ili `Outcome(False, why, stopped=True)` kad ruke stanu. `done` se zove iz niti ruku.
  - `BotHands.busy() -> bool`: `self.worker.busy`.

- [ ] **Step 1: Napiši testove koji padaju** (u `test_sims_hands.py`, sa `FakeBackend` i lažnim satom):
  - `check("tap: jedan pritisak tacnog scan koda", [e for e in backend.events if e[0] == "key"], [("key", 0x19)])` posle `hands.tap("p")`
  - `check("tap: oklevanje pre pritiska", 0.15 <= vreme_pre_pritiska <= 0.6 + 0.1, True)`
  - `check("tap: igra nije u prvom planu -> HandsStopped, bez pritiska", ...)` sa `backend.exe = "notepad.exe"`
  - `check("KEYS: svi tasteri iz spec-a postoje", all(k in KEYS for k in "1230polrjgiywasdzx,."), True)`
- [ ] **Step 2: Pokreni i proveri da padaju**: `.venv\Scripts\python.exe tests\sims\run_all.py hands`. Očekivano: `PADA` (`tap` ne postoji).
- [ ] **Step 3: Implementiraj** `KEYS`, `KEY_HESITATE_SECONDS`, `Hands.tap`, `BotHands.start_keys` i `BotHands.busy` kao gore. `start_keys` hvata `HandsStopped` i vraća `stopped=True`, kao `run_window_job`.
- [ ] **Step 4: Pokreni**: `run_all.py hands`. Očekivano: `hands prolazi`.

### Task 2: Kamera na `W A S D`

**Files:**
- Modify: `src/simsbot/hands/pie.py:101` (`PAN_KEYS`), komentari koji kažu „strelice" u `pie.py` i `idle.py`
- Modify: `tests/sims/pie_fakes.py:19,140-141`, `tests/sims/test_sims_actions.py:383,915`
- Test: `tests/sims/test_sims_actions.py`, `tests/sims/test_sims_pie.py`

**Interfaces:**
- Produces: `PAN_KEYS = {("forward", 1): "w", ("forward", -1): "s", ("right", 1): "d", ("right", -1): "a"}`. Naučeni `pan_sign`, `pan_speed` i `dead` u `hands_world.json` ostaju važeći (isto kretanje kamere).

- [ ] **Step 1: Promeni lažnu igru i testove** da tastere kamere prepoznaju kao `w a s d` (`ARROWS` u `pie_fakes.py` postaje mapa scan → `"w"/"s"/"d"/"a"`, sa istim značenjem napred/nazad/desno/levo). Dodaj test: `check("kamera se pomera W A S D, ne strelicama", {scan za sve pritiske tokom pan_to} <= {KEYS[k][0] for k in "wasd"}, True)`.
- [ ] **Step 2: Pokreni**: `run_all.py actions pie`. Očekivano: `PADA` (kod i dalje šalje strelice).
- [ ] **Step 3: Promeni `PAN_KEYS`** kao gore.
- [ ] **Step 4: Pokreni**: `run_all.py actions pie hands`. Očekivano: sve `prolazi`.

### Task 3: `Enter` vraća kameru na Sima

**Files:**
- Modify: `src/simsbot/hands/pie.py` (`ClickMemory`: `enter_works`, `enter_moved`, `enter_retry`; `PieHands.center_on_sim`)
- Modify: `src/simsbot/hands/idle.py` (`SimFollow.step`, konstante)
- Test: `tests/sims/test_sims_hands.py` (postojeći testovi za `SimFollow`)

**Interfaces:**
- Consumes: `Hands.tap` (Task 1).
- Produces:
  - `FOLLOW_ENTER_METERS = 6.0` (`idle.py`): od ove udaljenosti (po podu, `pose.target` do Sima), ili kad Sim ne može da se projektuje na ekran, ide `Enter`. Inače `pan_to` kao danas.
  - `ENTER_NEAR_METERS = 2.0` (`pie.py`): posle `Enter` tačka gledanja mora biti ovoliko blizu Sima da bi se računalo da je uspelo.
  - `PieHands.center_on_sim(pos: list) -> bool`: `tap("enter")`, pa isto čekanje novog položaja kao u `pan_to` (`PAN_SETTLE_SECONDS`, `PAN_POSE_WAIT_SECONDS`). Vraća da li je `target` bliži Simu od `ENTER_NEAR_METERS` i upisuje `memory.enter_moved(ok)`.
  - `ClickMemory.enter_works() -> bool`, `enter_moved(ok: bool) -> None`, `enter_retry() -> bool`: isto kao `pan_works`, `pan_moved` i `pan_retry` (`PAN_DEAD_LIMIT`, `PAN_RETRY_AFTER`), nad `self._data["view"]["enter"] = {"dead": 0, "skips": 0}`. Fajl bez tog odeljka dobija podrazumevanu vrednost pri učitavanju.
  - `SimFollow.step`: kad je Sim dovoljno dugo van kadra i daleko, a `enter_works()` (ili `enter_retry()`), pokuša `center_on_sim`; ako ne uspe, odmah `pan_to` kao danas.

- [ ] **Step 1: Napiši testove koji padaju:**
  - `check("Sim daleko van kadra: Enter, bez W A S D", (pritisnut enter, broj wasd pritisaka), (True, 0))`
  - `check("Sim blizu ivice: W A S D, bez Entera", ...)`
  - `check("Enter ne pomeri kameru: odmah W A S D, enter_moved(False) zapisan", ...)`
  - `check("Enter ne radi 3 puta: preskace se, W A S D odmah", ...)`
  - `check("stari hands_world.json bez 'enter': enter_works() je True", ...)`
- [ ] **Step 2: Pokreni**: `run_all.py hands`. Očekivano: `PADA`.
- [ ] **Step 3: Implementiraj** sve iz Interfaces. Lažna igra iz `pie_fakes.py` na `Enter` pomera `target` na Sima.
- [ ] **Step 4: Pokreni**: `run_all.py hands actions pie view`. Očekivano: sve `prolazi`.

### Task 4: Mod - pauza tasterom dok LUMI ne odgovara

**Files:**
- Modify: `sims_mod/lumi_sims/ticker.py` (`_handle_reply`, `_hold_for_lumi`, `_probe`, stanje `held`)
- Modify: `sims_mod/lumi_sims/game_api.py` (`resume_game` prima i ime brzine)
- Test: `tests/sims/test_sims_life.py` (pored postojećeg „LUMI ne odgovara")

**Interfaces:**
- Consumes (polja odgovora bota): `"keys": True` znači da bot sam pritiska tastere za brzinu i pauzu; `"hold": tekst` kao danas; `"unpause": "SPEED2"` (rezerva) znači da mod nastavi pauziranu igru tom brzinom.
- Produces:
  - Polje stanja `held`: `"lumi"` ili `"bot"` u punom i lakom stanju dok mod drži igru, inače ga nema.
  - `_hold_for_lumi(reason, by_keys=False)`: sa `by_keys` mod **ne pauzira**. Ako je igra već pauzirana (bot je pritisnuo `P`), a nije držana niti `_hold_ignored`: `_held = "lumi"`, `_resume_speed = None`, i obaveštenje kao danas.
  - `_probe`, odgovor bez `hold` dok je `_held == "lumi"`: ako je `_resume_speed is None` i odgovor ima `keys`, mod ne nastavlja igru i ne briše `_held` (bot pritiska taster). U suprotnom radi kao danas, a `resume_game(None)` znači `NORMAL`.
  - `_probe`, igra teče dok je `_held == "lumi"`: `_held = None`; `_hold_ignored` postaje `True` samo ako je poslednji odgovor još imao `hold` (pustio ju je igrač, a ne bot posle LUMI-jevog povratka).
  - `unpause`: ako je igra pauzirana, `resume_game(ime)`. `resume_game` prima i string (`"SPEED2"` → `ClockSpeedMode.SPEED2`).

- [ ] **Step 1: Napiši testove koji padaju** (lažna igra `fg`, kao postojeći blok):
  - `check("keys+hold dok igra tece: mod NE pauzira", fg.GAME["speed"], "SPEED2")`
  - `check("keys+hold, igra pauzirana (bot pritisnuo P): mod drzi, stanje ima held=lumi, obavestenje", ...)`
  - `check("LUMI se vratila (keys, bez hold): mod ne pusta igru sam", fg.GAME["speed"], "PAUSED")`
  - `check("bot pritisnuo 2: held nestaje, hold_ignored ostaje False", ...)`
  - `check("igrac pustio dok hold traje: hold_ignored", ...)`
  - `check("unpause SPEED2 na pauziranu igru: SPEED2", ...)`
  - `check("bez keys: ponasanje kao danas (mod pauzira i nastavlja)", ...)`: postojeći testovi ostaju nepromenjeni.
- [ ] **Step 2: Pokreni**: `run_all.py life`. Očekivano: `PADA`.
- [ ] **Step 3: Implementiraj** sve iz Interfaces.
- [ ] **Step 4: Pokreni**: `run_all.py life world safety`. Očekivano: sve `prolazi`.

### Task 5: `KeyLead` - brzina i pauza tasterima

**Files:**
- Create: `src/simsbot/key_lead.py`
- Create: `tests/sims/test_sims_keys.py` (dodaj `"keys"` u `BOT_TESTS`)

**Interfaces:**
- Consumes: `BotHands.start_keys`, `BotHands.busy` (Task 1); polja stanja `speed`, `game_running`, `held` (Task 4).
- Produces:
  - Konstante: `SPEED_KEYS = {"NORMAL": "1", "SPEED2": "2", "SPEED3": "3"}`, `PAUSE_KEY = "p"`, `KEY_CHECK_SECONDS = 3.0` (rok da stanje pokaže novu brzinu), `KEY_FAILS_LIMIT = 2`, `KEY_FALLBACK_SECONDS = 300.0`, `SPEED_MIN_GAP_SECONDS = 5.0`.
  - `class KeyLead.__init__(self, hands, clock=time.monotonic, rng: random.Random | None = None)`
  - `KeyLead.on_state(self, state: dict, want_speed: str | None, hold: str | None) -> dict`: deo odgovora modu. `want_speed=None` znači „isto kao prošli put".

Pravila za `on_state` (redom):
1. Nema `speed` ili `game_running` je netačno: nema pritiska; vraća se samo ono iz tačke 7.
2. Čeka se provera prethodnog pritiska: ako `speed` odgovara očekivanom, to je uspeh i brojač neuspeha se nulira. Ako je posao završen sa `stopped` ili je prošao `KEY_CHECK_SECONDS` bez promene, neuspeh `+1`. Na `KEY_FAILS_LIMIT` bot ide u rezervu za `KEY_FALLBACK_SECONDS`, uz jedan red u logu. Dok čeka proveru, ne šalje nov pritisak.
3. **Rezerva:** odgovor je kao danas: `{"speed": want_speed}` i `{"hold": hold}` bez `keys`, plus `{"unpause": want_speed}` kad je igra pauzirana, `held == "lumi"` i nema `hold` (igra nikad ne ostaje stajati).
4. **Pauza:** `hold` postoji, igra teče, nije `ignored`, a `held` nije u stanju: pritisak `PAUSE_KEY`, očekuje se `"PAUSED"`. Ako je igra tekla dok je `held == "lumi"` bio viđen i `hold` još postoji, to je pustio igrač: `ignored = True` dok `hold` ne nestane.
5. **Nastavak:** nema `hold`, `speed == "PAUSED"` i `held == "lumi"`: taster brzine iz poslednje `want_speed` (`"SPEED2"` ako je nema). Ovo važi i posle restarta bota.
6. **Brzina:** igra teče (`speed` je jedno od `NORMAL`, `SPEED2`, `SPEED3`, `SUPER_SPEED3`) i razlikuje se od `want_speed`. Ne pritiska se kad je `want_speed == "SPEED3"` i `speed == "SUPER_SPEED3"`, kad je igra pauzirana (tuđa pauza se ne dira), ni pre isteka `SPEED_MIN_GAP_SECONDS` od poslednje promene.
7. Povratna vrednost van rezerve: `{"keys": True}`, plus `{"hold": hold}` kad `hold` postoji. Nikad `speed`.

- [ ] **Step 1: Napiši testove koji padaju** (lažne ruke: `start_keys` pamti tastere i odmah zove `done(Outcome(True, ...))`; lažni sat):
  - `check("SPEED2 -> zeli SPEED3: taster 3, odgovor bez speed", (pritisnuto, odgovor), (["3"], {"keys": True}))`
  - `check("igra pauzirana (igrac), zeli SPEED2: nista", pritisnuto, [])`
  - `check("SUPER_SPEED3, zeli SPEED3: nista", ...)`
  - `check("promena pre 5 s: ceka", ...)`
  - `check("hold, igra tece: taster p; odgovor ima hold i keys", ...)`
  - `check("held=lumi, hold nestao: taster 2", ...)`
  - `check("novi KeyLead (restart), held=lumi, bez hold: taster 2", ...)`
  - `check("igrac pustio dok hold traje: ne pauzira ponovo dok hold ne nestane", ...)`
  - `check("dva neuspeha: rezerva -> odgovor ima speed, nema keys", ...)`
  - `check("rezerva, pauzirano zbog LUMI, ona se vratila: unpause", ...)`
  - `check("posle KEY_FALLBACK_SECONDS: opet tasteri", ...)`
  - `check("ruke stale (stopped) se racuna kao neuspeh", ...)`
- [ ] **Step 2: Pokreni**: `run_all.py keys`. Očekivano: `PADA` (modul ne postoji).
- [ ] **Step 3: Implementiraj `KeyLead`** po pravilima iznad.
- [ ] **Step 4: Pokreni**: `run_all.py keys`. Očekivano: `keys prolazi`.

### Task 6: Paneli - LUMI bira `look`

**Files:**
- Modify: `src/simsbot/lumi.py` (`LumiTurn.look`, `log_turn` upisuje `look`)
- Modify: `src/simsbot/lead.py` (`offered_panels`, ponuda u `_decide`, čitanje u `_apply`, `take_look`)
- Modify: `persona/sims.md` (kratko uputstvo)
- Modify: `src/simsbot/key_lead.py` (`PANEL_KEYS`, `KeyLead.look`, povratak na potrebe u `on_state`)
- Test: `tests/sims/test_sims_turns.py`, `tests/sims/test_sims_lead.py`, `tests/sims/test_sims_keys.py`

**Interfaces:**
- Consumes: `KeyLead`, `BotHands.start_keys`, `BotHands.busy`.
- Produces:
  - `LumiTurn.look: str = Field(default="", description="Name of one game panel to glance at before acting - only one listed under 'Keep in mind' this turn. Empty string almost always.")`
  - `lead.py`: `PANEL_DATA = {"needs": "needs", "skills": "skills", "career": "jobs", "traits": "traits", "relationships": "relationships", "aspiration": "aspiration"}`, `LOOK_KINDS = {"free", "own", "long", "event"}`, `LOOK_GAP_TURNS = 3`.
  - `offered_panels(state: dict) -> list[str]`: imena iz `PANEL_DATA` čije polje u stanju postoji i nije prazno, redom iz `PANEL_DATA`. Inventar se nikad ne nudi.
  - U `_decide`, kad je `moment.kind in LOOK_KINDS`, nema požara i `self.turns_since_look >= LOOK_GAP_TURNS`: `notes` dobija red `"Panels you can glance at this turn: skills, career, traits, needs."` (stvarni spisak), a `self.asked["panels"]` je taj spisak (inače `[]`). Šablon `sims_turn` se ne menja.
  - U `_apply`: `look = (turn.look or "").strip().lower()`. Ako je u `asked["panels"]`, onda `self._look = look`, `turns_since_look = 0` i poruka `"  -> pogled: <ime> panel"`. Inače `turns_since_look += 1`. Polje van spiska se tiho odbacuje.
  - `LumiLead.take_look() -> str | None`: vrati i obriši `self._look`.
  - Persona (`persona/sims.md`), jedan pasus: kad je slobodna da bira, LUMI ponekad prvo pogleda jedan panel sa spiska iz „Keep in mind", kao igrač koji proverava pre odluke, i stavi njegovo ime u `look`. Tada je rečenica kratko o onome što vidi. Ne svaki put. Hitno i dalje ide prvo.
  - `key_lead.py`: `PANEL_KEYS = {"needs": "o", "relationships": "r", "skills": "l", "career": "j", "aspiration": "g", "inventory": "i", "traits": "y"}`, `PANEL_READ_SECONDS = (1.2, 2.5)`, `PANEL_BACK_SECONDS = (3.0, 8.0)`.
  - `KeyLead.look(panel: str) -> None`: `start_keys([PANEL_KEYS[panel]], done, read_seconds=uniform(PANEL_READ_SECONDS))`. Ako panel nije `needs`, pamti da treba vratiti potrebe. U `on_state`: kad ruke prvi put više nisu zauzete, rok je `now + uniform(PANEL_BACK_SECONDS)`; kad rok prođe, `start_keys(["o"], ...)`.

- [ ] **Step 1: Napiši testove koji padaju:**
  - `test_sims_lead.py`: `check("offered_panels: bez relationships/aspiration u stanju", offered_panels(stanje_sa_skills_jobs_traits_needs), ["needs", "skills", "career", "traits"])`; `check("offered_panels: bez posla nema career", ...)`.
  - `test_sims_turns.py` (lažni klijent kao do sada): `check("free potez: notes ima spisak panela", ...)`; `check("need/edge/chore/wake potez: nema spiska", ...)`; `check("look=skills: take_look vraca skills, pa None", ...)`; `check("look=inventory (nije ponudjen): None", ...)`; `check("posle pogleda 3 poteza bez spiska", ...)`; `check("log_turn upisuje look", ...)`.
  - `test_sims_keys.py`: `check("look skills: taster l pa read_seconds u (1.2, 2.5)", ...)`; `check("posle radnje 3-8 s: taster o", ...)`; `check("look needs: nema vracanja", ...)`.
- [ ] **Step 2: Pokreni**: `run_all.py lead turns keys prompts`. Očekivano: novi testovi `PADA`, a `prompts` (zlatni tekstovi) i dalje `prolazi`.
- [ ] **Step 3: Implementiraj** sve iz Interfaces.
- [ ] **Step 4: Pokreni**: `run_all.py lead turns keys prompts compare`. Očekivano: sve `prolazi`.

### Task 7: Povezivanje u `SimsBot`

**Files:**
- Modify: `src/sims_bot.py` (`SimsBot.__init__`, `on_state`)
- Test: `tests/sims/test_sims_keys.py` (`SimsBot` sa lažnim rukama koje imaju `start`, `start_click`, `start_keys`, `busy`, `started`)

**Interfaces:**
- Consumes: `KeyLead` (Task 5–6), `LumiLead.take_look` (Task 6).
- Produces:
  - `self.keys = KeyLead(hands)` kad igra LUMI i ruke postoje, inače `None` (tada je sve kao danas: `speed` i `hold` iz mozga).
  - Knock grana: kad postoji `self.keys`, `reply.update(self.keys.on_state(state, None, self.brain.hold()))`. Bez toga mod ne bi saznao da je pauza od `P` njegova.
  - Obična grana: umesto `reply["speed"] = ...` i `reply["hold"] = ...`, `reply.update(self.keys.on_state(state, None if light else self.brain.speed(state), self.brain.hold()))`.
  - Odmah posle `self.brain.decide(...)`, **pre** `self.actions.mark/on_state`: `look = self.brain.take_look()`, pa `self.keys.look(look)` ako postoji. Tako taster panela ide u red ruku pre klika radnje.

- [ ] **Step 1: Napiši testove koji padaju:**
  - `check("sa rukama: odgovor nema speed, ima keys", ...)`
  - `check("bez ruku: odgovor ima speed kao danas", ...)`
  - `check("knock dok LUMI ne odgovara: hold i keys u odgovoru", ...)`
  - `check("look ide u red ruku pre klika radnje", redosled poziva lažnih ruku, ["start_keys", "start_click"])`
- [ ] **Step 2: Pokreni**: `run_all.py keys`. Očekivano: `PADA`.
- [ ] **Step 3: Implementiraj** sve iz Interfaces.
- [ ] **Step 4: Pokreni sve testove**: `.venv\Scripts\python.exe tests\sims\run_all.py`. Očekivano: sve `prolazi` osim poznatih `m2` i `m3`.

### Task 8: Plan projekta, proba u igri, commit

**Files:**
- Modify: `docs/sims-plan.md`: u tabeli R2 dodaj red `R2.K` (tastatura: brzina, pauza, `W A S D`, `Enter`, paneli koje bira LUMI; „napisano i testirano, čeka probu u igri"). U „Skraćeni plan do prvog strima" dopiši da su paneli iz koraka 4 sada LUMI-jev izbor (`look`), a navike u koraku 4 su okretanje i zum kamere tasterima i bezopasne greške.

- [ ] **Step 1: Izmeni `docs/sims-plan.md`** kao gore.
- [ ] **Step 2: Napravi mod i pokreni sve testove**: `.venv\Scripts\python.exe sims_mod\build.py --install`, pa `run_all.py`. Očekivano: kao u Task 7.
- [ ] **Step 3: Proba u igri (korisnik)**: `src\sims_bot.py`, bar 30 minuta igre. Gleda se:
  - brzina se menja bez kursora;
  - kamera se pomera `W A S D`;
  - Sim van kadra se vraća `Enter`;
  - LUMI bar jednom pogleda panel, prokomentariše ga, a jezičak se posle vrati na potrebe;
  - u konzoli nema „rezerva" za tastere.
  Pauza dok LUMI ne odgovara se namerno ne izaziva u igri. Pokrivaju je testovi (Task 4, 5), a u igri se gleda samo ako se desi sama.
- [ ] **Step 4: Posle potvrde korisnika**: `git check-ignore -q .env`, pa commit spec-a, plana i koda (autor `dule63`), pa `git push`.
