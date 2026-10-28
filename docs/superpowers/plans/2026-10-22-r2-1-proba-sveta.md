# Plan izrade: R2.1 — proba sveta (kamera, klik na predmet, kružni meni)

Grana: `r2-0-ziv-kursor` (fascikla `C:\Claude\wt-r2`). Faza R, etapa 2, korak R2.1.
Spec: `docs/sims-plan.md`, „Ruke za sve: živ kursor i pravi klikovi", pododeljci
„Klik na predmet i kružni meni", red R2.1 i „Šta još nije provereno (rizici)".

Gradi se na već urađenom (commitovano): `0800c07` (mod: LUMI-in plan za prozor,
čuvar pogrešnog klika, rok kad bot nestane) i `ddfc09a` (ruke pamte redove,
`glance`; zajednički lažni ekran u `tests/sims/hands_fakes.py`).

## Cilj

Jedna proba, kao korak 0 faze R, koja u pravoj igri odgovori — sa sačuvanim
dokazima (slike, JSON, kratak `summary.txt`) — na šest pitanja:

1. Može li mod da pomeri kameru na predmet/Sima i da li se kamera kreće **glatko**
   ili **skoči**.
2. Gde je predmet na ekranu posle toga (sredina? iznad sredine za visok frižider?).
3. Kad ruke kliknu tu, šta igra kaže da je pogođeno (mod čuje zahtev klijenta za
   kružni meni).
4. Koje stavke menija je igra vratila (tačna imena i redosled, kategorije kao
   „Friendly…", „More Choices") i da li ih OCR nalazi na ekranu i gde.
5. Klik na stavku pokreće radnju (mod je vidi u redu radnji, izvor „pie menu",
   dakle od igrača).
6. Pogrešan meni se zatvara (Esc ili klik u prazno).

Uz to: zidovi i spratovi (pogađa li klik zid, je li predmet na drugom spratu) i da
li igra pomera kameru kad je kursor uz ivicu ekrana.

Ciljevi: frižider, krevet, WC šolja, drugi Sim (ako je na placu), aktivni Sim.

Probu pokreće kontroler iz terminala u Claude aplikaciji dok je igra otvorena, a
korisnik **nije za računarom**. Zato proba sama dovodi igru u prvi plan, odbija da
krene ako igra/mod nisu spremni, nikad ne kuca u konzolu za cheatove i igru
ostavlja pauziranu i nepromenjenu (sve radnje koje pokrene otkaže).

Šta je potvrđeno u kodu igre (1.128, `py -3.7 sims_mod\tools\game_code.py`):

- `camera.pyc`: `focus_on_object(object, follow)`, `focus_on_sim(sim, follow, client)`
  (obe šalju isto: `FocusCamera(id, follow_mode)`), `focus_on_position(pos, client)`,
  `focus_on_object_from_position(obj_position, camera_position, client)`,
  `cancel_focus(object)`, `walls_up_override(walls_up, lot_id)`,
  `update(sim_id, target_position, camera_position, follow_mode)` — ovo zove komanda
  klijenta `update.camera.information` (klijent javlja gde mu je kamera).
- `server_commands/interaction_commands.pyc`:
  - `interactions.choices` → `generate_choices(target_id, pick_type, x, y, z, lot_id,
    level, control, alt, shift, reference_id, referred_object_id, preferred_object_id,
    is_routable, _connection)`; unutra kao **globale modula** (može da se zakači)
    zove `_get_targets_from_pick(sim, pick_target, pick_type, position, level,
    zone_id, lot_id, is_routable, preferred_objects)` i
    `create_pie_menu_message(sim, choice_menu, reference_id, pie_menu_action,
    target=..., suppress_front_page=...)` → poruka `PieMenuCreate` sa `items`
    (`id` = aop_id, `loc_string`, `category_key`, `score`, `pie_menu_priority`…),
    pa `Distributor.add_event(MSG_PIE_MENU_CREATE, msg)`;
  - `interactions.has_choices` → `has_choices(...)` zove isti `_get_targets_from_pick`
    i `_send_interactable_message(client, target_id, is_interactable, immediate,
    interactable_flags)` (verovatno pri prelasku kursora preko predmeta — proba to
    proverava);
  - `interactions.select` → `select_choice(choice_id, reference_id, _connection)` →
    `server.client.Client.select_interaction(self, choice_id, revision)` →
    `ChoiceMenu.select`.
- `server/pick_info.pyc` `PickType`: `PICK_NONE, PICK_UNKNOWN, PICK_OBJECT, PICK_SIM,
  PICK_WALL, PICK_FLOOR, PICK_TERRAIN, PICK_STAIRS, PICK_ROOF, PICK_MISC,
  PICK_PORTRAIT, …, PICK_CEILING`.
- `interactions/pie_menu_category.pyc` `PieMenuCategory` (menadžer
  `Types.PIE_MENU_CATEGORY`): `_display_name`, `_parent`, `_collapsible`,
  `_special_category` (`NO_CATEGORY`/`MORE_CATEGORY`), `_display_priority`.
  Kategorije otvara klijent sam (nema poziva serveru), pa server vraća sve stavke
  odjednom, svaku sa svojim `category_key`.
- `interactions/context.pyc` `InteractionContext.SOURCE_PIE_MENU`, `SOURCE_AUTONOMY`,
  `SOURCE_SCRIPT`, `SOURCE_SCRIPT_WITH_USER_INTENT`, …

## Global Constraints

- Mod (`sims_mod/lumi_sims/`) je **Python 3.7** (bez `X | None`, bez walrus-a, stil
  `%`); igru dira samo `game_api.py`; odgovor bota obrađuje `ticker.py`; stanje
  slaže `snapshot.py`; komande u `commands.py`. **Nijedan nov modul u modu**:
  `reload.ORDER` (u `reload.py`, čija izmena traži restart igre) ne bi znao za
  njega, pa bi `lumi.reload` pao na importu.
- Kuke se kače jednom (`_lumi_hook = True` na omotaču), a šta rade nalaze pri
  svakom pozivu kroz `sys.modules` (kao `on_dialog_events`), da `lumi.reload` menja
  ponašanje bez restarta. Greška u kuki se loguje i **nikad** ne menja rezultat
  originalne funkcije igre; greška originala se ne guta.
- Bot/proba: Python iz `.venv` (3.13). Testovi:
  `.venv\Scripts\python.exe tests\sims\run_all.py <imena>`; nova imena `world` (mod,
  `MOD_TESTS`) i `worldprobe` (bot, `BOT_TESTS`). Pun `run_all.py` pre svakog
  commita; `m2` i `m3` padaju već na `main` — poznata polazna tačka, ne popravljati.
- Testovi **nikad ne zovu pravi API** i **nikad ne pomeraju pravi miš** (nikad
  `WinBackend`, nikad `bring_game_to_front`, nikad `screen.capture` u testu — samo
  `hands_fakes.FakeBackend`, lažne oči i lažni mod).
- Ne menjaju se `src/simsbot/hands/input.py`, `idle.py`, `windows.py`, `screen.py`
  (samo se koriste: `Hands(backend, rng)`, `move_to(x, y, slowness, overshoot)`,
  `click`, `press("esc")`, `ready()`, `release()`, `bounds`, `HandsStopped`,
  `windows.Eyes().look(scale)`, `View.at`, `screen.find_text`, `screen.save_png`,
  `screen.capture`, `screen.is_blank`, `screen.find_game_window`).
- Port `8770` (`simsbot.DEFAULT_PORT`); proba ne radi uz `sims_bot.py` ni
  `hands_probe.py`.
- Proba nikad ne šalje znak sa tastature (`type_text`, `char`) i nikad ne skroluje;
  jedini taster je `esc`, i to samo dok je meni na ekranu (ili da zatvori meni igre
  koji je taj Esc otvorio).
- Komentari, docstringovi i poruke u logu na srpskom, **ASCII bez dijakritika**;
  identifikatori na engleskom.
- Commit posle svakog taska (poruka na srpskom), na kraju
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. **Bez push-a.**

Protokol bot ↔ mod (novo, sve opciono — stari bot i stari mod rade kao do sada):

| Smer | Ključ | Oblik |
|---|---|---|
| mod → bot (svako stanje) | `features` | `["world", "reload_mod", "knock"]` (`snapshot.FEATURES`) |
| mod → bot (dok igra stoji) | `knock` | `true` u lakom stanju (`snapshot.light`), na `KNOCK_EVERY_SECONDS = 5.0` |
| mod → bot (u probi) | `world` | vidi Task 2, tačka 4 |
| bot → mod | `world` | `{"cmd": n, "do": "start"|"focus"|"cancel"|"end", "target": id, "id": id, "seen": m}` |
| bot → mod | `reload_mod` | `true` → mod učita noviju razvojnu kopiju ako postoji |

### Task 1: Mod `game_api` — kamera, ciljevi, kuke za klik i meni, red radnji

Fajlovi: `sims_mod/lumi_sims/game_api.py`, `tests/sims/fake_game.py`, nov
`tests/sims/test_sims_world.py`, `tests/sims/run_all.py` (`"world"` u `MOD_TESTS`).

Nov odeljak na kraju `game_api.py`: `# ---- svet: kamera i kruzni meni (faza R, R2.1)`.

1. **Ciljevi** — `world_targets(sim_info) -> list[dict]`. Iz `_nearby_objects(sim)`
   (radijus `SEARCH_RADIUS`) za svaku vrstu iz
   `WORLD_TARGET_WORDS = (("fridge", ("fridge",)), ("bed", ("bed",)), ("toilet", ("toilet",)))`
   uzmi **najbliži** predmet čiji `name_words(type(obj).__name__ + " " + object_name(obj))`
   sadrži reč (npr. `object_bedDouble` → `bed`; `bedside` je druga reč). Zatim
   najbliži drugi Sim (`obj.is_sim`, nije aktivni, nije skriven) kao `"sim"` i
   aktivni Sim kao `"self"`. Svaki red: `{"kind", "id", "name", "name_key"
   (object_name_key ili None), "pos": [x, y, z], "level": getattr(obj, "level",
   None), "distance"}`; ime Sima je `sim_name(obj.sim_info)`. Pomoćne:
   `_xyz(v) -> [round(v.x, 2), round(v.y, 2), round(v.z, 2)]`,
   `_thing_name(obj)` (Sim → ime, inače `object_name`).
2. **Kamera** — `focus_camera(target_id) -> (ok, how)`: predmet iz
   `services.object_manager().get(target_id)` (Simovi su tu takođe); nema ga →
   `(False, "nema predmeta %s")`. `import camera`; `camera.focus_on_object(obj, False)`
   → `(True, "focus_on_object")`; izuzetak → `camera.focus_on_position(obj.position,
   services.client_manager().get_first_client())` → `(True, "focus_on_position")`;
   i to pukne → `(False, str(exc))`. `follow` je uvek `False` (kamera ne sme da ostane
   zakačena za Sima).
3. **Red radnji sa izvorom** — `queue_details(sim_info) -> list[dict]`: za
   `tuple(sim.queue)` (`"state": "queued"`) i `tuple(sim.si_state)` (`"running"`):
   `{"id": item.id, "name": _clean_name(aff.__name__), "guid": aff.guid64,
   "source": _source_name(item.context.source), "target_id": id mete ili None,
   "state"}`. `_source_name` traži među atributima `InteractionContext` čije ime počinje
   sa `SOURCE_` onaj sa istom vrednošću i vraća ga malim slovima bez prefiksa
   (`SOURCE_PIE_MENU` → `"pie_menu"`), inače `str(source)`. Svaka stavka u svom
   `try` (pokvarena se preskače).
   `cancel_interaction(sim_info, interaction_id) -> (ok, result)`: nađe po `id` u redu
   ili u `si_state`, `cancel(FinishingType.USER_CANCEL, "LUMI proba sveta")` →
   `(True, ime)`; nema → `(False, "nema radnje %s")`.
4. **Kuke** — `_WORLD_EVENTS = {"callback": None, "active": False, "pick": None}`;
   `world_recording(on)` postavlja `active`; `on_world_events(callback)` upiše
   `callback` i jednom zakači (svaka u svom `try` + log, nedostatak modula nije
   greška):
   - `camera.update` (funkcija modula `camera`);
   - `server_commands.interaction_commands._get_targets_from_pick`,
     `._send_interactable_message`, `.create_pie_menu_message` (globale modula);
   - `server.client.Client.select_interaction` (metoda klase).
   Omotač: `getattr(sys.modules.get(__name__), "_world_hook")(kind, original, args,
   kwargs)`. `_world_hook` uvek prvo zove original (rezultat se vraća
   nepromenjen); ako `callback` nije `None` i `active`, sklopi događaj u `try`
   (greška → `log.exception("Dogadjaj sveta nije zabelezen.")`) i pozove
   `callback(event)`:
   - `pick` — ne pravi događaj, samo `_WORLD_EVENTS["pick"] = _pick_info(...)`:
     `{"type": pick_type.name, "target_id", "target": _thing_name, "pos": _xyz(position),
     "level"}` (argumenti po mestu, rezerva iz `kwargs` po imenima iz potpisa iznad;
     meta je `pick_target`);
   - `hover` — `{"what": "hover", "target_id", "target", "interactable": bool,
     "pick": poslednji pick}` pa `pick = None`;
   - `menu` — iz vraćene poruke i `choice_menu`: `{"what": "menu", "ref":
     reference_id, "target_id", "target", "pick", "count": len(items), "items": [...],
     "categories": {...}}`; najviše `WORLD_MAX_MENU_ITEMS = 80` stavki, svaka
     `{"id": item.id, "name": _loc_text(item.loc_string), "cat": category_key ili None
     (0 → None), "priority": pie_menu_priority, "score", "disabled": ima disabled_text,
     "aff": ime radnje, "guid": guid64, "safe": bool}`. Radnja se nalazi u
     `choice_menu.menu_items.get(item.id).aop.affordance`. `safe = _allowed(aff) and not
     getattr(aff, "immediate", False) and not disabled`. `categories[str(key)] =
     {"name": _loc_text(cat._display_name), "parent": str(roditelj.guid64) ili None,
     "special": ime `_special_category` ili None, "collapsible", "priority"}` za svaku
     kategoriju stavki i njene roditelje (najviše 4 nivoa), iz
     `services.get_instance_manager(Types.PIE_MENU_CATEGORY).get(key)`; `pick = None`;
   - `select` — `{"what": "select", "choice_id", "ref": revision, "ok": bool(rezultat),
     "result": str(rezultat)[:80]}`;
   - `camera` — `{"what": "camera", "target": _xyz(target_position), "camera":
     _xyz(camera_position), "follow": bool(follow_mode)}`.
   Brojeve (`n`) dodeljuje ticker (Task 2), ne `game_api`.
5. `fake_game.py` (sve nove stvari; postojeći testovi moraju da prođu):
   - `Types.PIE_MENU_CATEGORY`; `get_instance_manager` preko rečnika
     `MANAGERS = {STATISTIC: STATS, INTERACTION: AFFORDANCES, RECIPE: RECIPES,
     PIE_MENU_CATEGORY: CATEGORIES}` (isto ponašanje kao sada za postojeće);
   - `CATEGORIES`: `7001` „Friendly" (`_display_name = lambda *a: loc(0x7001)`, bez
     roditelja), `7002` „Jokes" sa roditeljem 7001, `7003` „More Choices"
     (`_special_category = MORE_CATEGORY`);
   - modul `camera` (`focus_on_object`, `focus_on_position`, `update`) koji upisuje u
     `FOCUSED`; prekidač `CAMERA_FAILS` da `focus_on_object` baci grešku;
   - modul `server_commands.interaction_commands` sa `_get_targets_from_pick`,
     `_send_interactable_message`, `create_pie_menu_message` (vraća poruku sa `items`
     od `SimpleNamespace(id, loc_string, category_key, pie_menu_priority, score)`) i
     pokretačima za testove `has_choices(target_id, pick_type)` i
     `generate_choices(target_id, pick_type, reference_id)` koji globale zovu **kroz
     `sys.modules[...]`** (kao prava igra);
   - `server.client.Client` sa `select_interaction(choice_id, revision)` koji u
     `FakeSim.queue` doda `QueuedInteraction(id, affordance, target, source)`
     (ima `guid64`, `context.source`, `cancel()` koja ga skine iz reda i upiše u
     `CANCELLED`); `CLIENT` instanca; `server.pick_info.PickType` sa `.name`;
   - `InteractionContext.SOURCE_PIE_MENU = "PIE_MENU"`, `SOURCE_AUTONOMY`; drugi Sim
     `OTHER_SIM` (`is_sim`, `sim_info`, `id = 900`, `level = 0`); predmeti dobiju
     `level = 0`; jedna „debug" i jedna „picker" stavka u meniju frižidera (moraju
     ispasti `safe: False`).
6. Testovi `test_sims_world.py`, prvi blok `== game_api: svet ==` (postavka kao u
   `test_sims_windows.py`: kopija `dist/LumiSims.ts4script` u privremeni `Mods`):
   - `world_targets` vraća `fridge 101`, `bed 102`, `toilet 103`, `sim 900`, `self`
     sa `pos` i `level`;
   - `focus_camera(101)` → `FOCUSED == [("object", 101, False)]`; nepostojeći id →
     `False`; `CAMERA_FAILS` → `focus_on_position`, `ok` True;
   - kuke zakačene (`_lumi_hook`), drugi `on_world_events` ne kači ponovo;
   - `world_recording(False)` → pokretači ne daju događaje; `True` → `has_choices`
     daje `hover` sa `pick.type == "PICK_OBJECT"`; `generate_choices` daje `menu`
     (imena kao `{"key": "0x..."}`, kategorije sa roditeljem i `special
     "MORE_CATEGORY"`, `safe` False za debug/picker); `CLIENT.select_interaction`
     daje `select` sa `ok` True; `camera.update` daje `camera`;
   - poruka čiji `items` baca grešku → original vraća svoju poruku nepromenjenu, u
     logu „Dogadjaj sveta nije zabelezen";
   - `queue_details` posle select-a ima `source == "pie_menu"`; `cancel_interaction`
     ga skida (`CANCELLED`), nepostojeći id → `False`.

Gotovo kad: `run_all.py world windows dialogs reload scan` prolazi.

### Task 2: Mod `ticker`/`snapshot`/`commands` — režim probe, kucanje dok igra stoji, `reload_mod`

Fajlovi: `sims_mod/lumi_sims/ticker.py`, `snapshot.py`, `commands.py`,
`src/sims_bot.py` (samo početak `on_state`), `tests/sims/test_sims_world.py`,
`tests/sims/test_sims_turns.py`.

1. `snapshot.py`: `FEATURES = ("world", "reload_mod", "knock")`; `build()` na
   početku stavlja `snap["features"] = list(FEATURES)`; nova `light(knock=False)` →
   `{"errors": [], "features", "game_running", "name" (ako ima aktivnog Sima),
   "speed", "time"}` + `"knock": True` kad se traži. Ako neki postojeći test poredi
   celo stanje, dopiši mu `features`.
2. **Kucanje dok igra stoji** (bez ovoga pauzirana igra ne šalje ništa, pa proba ne
   može da se poveže): u `_scan_tick`, posle provere `enabled` i probnog prozora, a
   pre `_held`: ako nema `_held`, nema režima probe, `game_api.game_speed() ==
   "PAUSED"` i prošlo je `KNOCK_EVERY_SECONDS = 5.0` od poslednjeg kucanja i od
   `_last_sent` → `self.bridge.offer(self._attach(snapshot.light(knock=True)))`.
   Odgovor na kucanje (`self.bridge.take_reply()` u istoj grani) obrađuje se
   **samo** za `world` i `reload_mod` (sve ostalo — radnje, brzina, `hold` — se ne
   izvršava dok igra stoji; log jednom „Odgovor dok igra stoji - izvrsavam samo
   proba/reload").
   `src/sims_bot.py` `SimsBot.on_state`: prvi red — ako `state.get("knock")`, vrati
   `{"ok": True, "action": None, "want_options": False}` bez poziva `brain.decide`
   (LUMI ne troši pozive dok igra stoji). Ostatak `on_state` ne dirati.
3. **Režim probe** — `self._world = None` u `__init__`; `_handle_reply` dodaje
   `self._world_reply(reply.get("world"))` i `if reply.get("reload_mod"):
   self._want_reload()`. Konstante: `WORLD_SEND_EVERY_SECONDS = 0.5`,
   `WORLD_IDLE_SECONDS = 15.0`, `WORLD_MAX_EVENTS = 40`, `WORLD_EVENTS_PER_STATE = 20`.
   `_world_reply(command)`: `None` → ništa; inače `_world_seen_at = now`,
   `_world_ack = max(_world_ack, command.get("seen", 0))`; komanda se izvršava
   **jednom po broju** (`cmd > self._world_last_cmd`), ishod u `self._world_done =
   {"cmd", "do", "ok", "result"}`:
   - `start`: već radi → ok „vec radi"; inače `speed = game_api.pause_game()`
     (`speed_before` = ime ili `"PAUSED"`), `targets = world_targets`, `at_start` =
     skup id-jeva iz `queue_details`, `started = []`, `game_api.world_recording(True)`,
     log `"Proba sveta: pocinje (igra pauzirana, bila %s), ciljeva %d"`;
   - `focus`: `game_api.focus_camera(command["target"])`;
   - `cancel`: samo ako je `command["id"]` u `started` →
     `game_api.cancel_interaction`; inače odbij „nije pokrenuto u probi" (mod nikad ne
     otkazuje radnju koju proba nije pokrenula);
   - `end`: `_world_end("kraj probe")`.
   Bez `start`, `focus`/`cancel` se odbijaju („proba nije pocela").
4. **Stanje u probi** — `_attach` dodaje `snap["world"]` dok je `_world` aktivan:
   `{"active": True, "done": _world_done, "speed_before", "targets", "queue":
   queue_details, "started", "events": [događaji sa n > _world_ack, najviše
   WORLD_EVENTS_PER_STATE], "loaded_at": LOADED_AT}`. `on_world_event(event)`
   (callback kuka, preko `_on_world_event` → `sys.modules[__name__].TICKER`) dodeli
   `n` (rastući broj) i čuva poslednjih `WORLD_MAX_EVENTS` (`collections.deque`);
   beleži uvek dok je `world_recording` uključen (i za `lumi.world on`).
   `_hook_world()` (`game_api.on_world_events(_on_world_event)` u `try` + log) zove
   se u `start()` i `install()` kao `_hook_dialogs()`.
   `_world_tick(now)` u `_scan_tick` (pre `_held`, posle prozora): idle duže od
   `WORLD_IDLE_SECONDS` → `_world_end("bot nestao")`; inače na
   `WORLD_SEND_EVERY_SECONDS`: `take_reply` → `_handle_reply`; svaki id iz
   `queue_details` koji nije u `at_start` i ima `source == "pie_menu"` doda u
   `started` (najviše 20); pošalji `self._attach(snapshot.light())`.
   `_world_end(why)`: otkaže sve iz `started` što je još u redu, `focus_camera`
   aktivnog Sima, `world_recording(False)` (osim ako je `lumi.world on`), pošalje
   poslednje stanje sa `world = {"active": False, "done", "why"}`, pa `_world =
   None`. **Igra ostaje pauzirana.** Log `"Proba sveta: kraj (%s), otkazano %d"`.
5. **`reload_mod`** — u `ticker.py` na nivou modula `LOADED_AT = time.time()`.
   `_want_reload()`: `folder = reload.dev_folder()`; ako postoji i
   `reload._dev_time(folder) > LOADED_AT + 1.0` → `self._reload_due = True` i log
   `"reload_mod: nova razvojna kopija - ucitavam"`; inače jednom log „nema novije
   kopije". Na početku `_scan_tick`: `if self._reload_due: self._reload_due = False;
   reload.reload_all(); return` (`from . import reload` u funkciji). Posle učitavanja
   nov `LOADED_AT` sprečava ponavljanje.
6. Docstring `ticker.py` dopuni: dok igra stoji mod kuca na 5 s (lako stanje); bot sa
   `world` vodi probu sveta; `reload_mod`.
7. `commands.py`:
   - `lumi.camera [fridge|bed|toilet|sim|me]` (podrazumevano `me`) → cilj iz
     `world_targets`, `focus_camera`, ispis `LUMI: kamera na <ime> (<id>) - <how>` ili
     razlog;
   - `lumi.world [on|off]` → uključi/isključi beleženje (`TICKER.world_manual`); bez
     argumenta ispiše poslednji `pick`/`menu`/`select` (meni: broj stavki i prvih 12
     imena kao ključevi) i ceo JSON u log.
8. Testovi (`test_sims_world.py`, blok `== ticker: proba sveta ==`; igra pauzirana
   preko `fg.GAME_CLOCK`; odgovor se podmeće u `T.bridge._reply`):
   - pauzirano → `_scan_tick` šalje lako stanje sa `knock` i `features`; ponovo pre
     5 s ne šalje; ne kuca uz `lumi.pause` ni uz `_held`;
   - odgovor na kucanje sa `actions` → nijedna radnja nije zadata; sa
     `world start` → `_world` aktivan, igra pauzirana, stanje ima `targets`;
   - ista `focus` komanda dva puta → `FOCUSED` ima jedan red;
   - `events` u stanju samo posle `seen`, najviše 20;
   - select iz menija → `started` ima id → `cancel` → `CANCELLED`; `cancel` za radnju
     koja je bila u redu pre `start` → odbijeno;
   - `end` → otkazano ostalo iz `started`, kamera na aktivnom Simu, poslednje stanje
     `active: False`, igra i dalje `PAUSED`; 16 s bez `world` u odgovoru → isti kraj sa
     „bot nestao";
   - `reload_mod` uz razvojnu kopiju novijeg datuma (`os.utime` na sad + 5 s, kopija
     kao u `test_sims_reload.py`) → posle `_scan_tick` u logu `lumi.reload: osvezeno` i
     `sys.modules["lumi_sims.ticker"].TICKER is not T`; uz stariju kopiju → nema
     učitavanja;
   - `lumi.camera fridge` ispis sadrži `101`; `lumi.world on` pa `generate_choices` →
     `lumi.world` ispisuje broj stavki;
   - `test_sims_turns.py`: `SimsBot(..., "rules")` sa `{"state": {"knock": True}}` →
     odgovor bez poziva mozga (brojač `decide` nepromenjen).

Gotovo kad: `run_all.py world windows dialogs reload safety life turns` prolazi.

### Task 3: Bot — čiste funkcije probe i veza sa modom

Fajlovi: nov `src/simsbot/hands/world_probe.py` (u ovom tasku bez toka probe), nov
`tests/sims/test_sims_worldprobe.py`, `tests/sims/run_all.py` (`"worldprobe"` u
`BOT_TESTS`).

1. Konstante (tačne vrednosti):
   ```python
   CAMERA_WATCH_SECONDS = 3.0      # koliko se gleda kamera posle komande
   FRAME_EVERY_SECONDS = 0.05
   NOISE_FRAMES = 3                # slike pre komande, za sum mirne slike
   MOVE_MIN_DIFF = 2.0             # srednja razlika sivog (0-255) ispod ovoga je mirno
   MOVE_NOISE_FACTOR = 3.0
   JUMP_MAX_SECONDS = 0.15
   SMOOTH_MIN_SECONDS = 0.30
   STILL_FRAMES_TO_SETTLE = 4
   HOVER_DY = (0.0, -0.05, -0.10, -0.15, -0.20, 0.05)   # udeo visine prozora; minus = nagore
   HOVER_DX = (0.0, -0.04, 0.04)                          # udeo sirine
   HOVER_WAIT_SECONDS = 0.35
   HOVER_PROBE_POINTS = 4          # toliko tacaka bez ijednog 'hover' = igra ne javlja hover
   MENU_WAIT_SECONDS = 2.0
   MENU_SETTLE_SECONDS = 0.6
   SUBMENU_SETTLE_SECONDS = 0.5
   SELECT_WAIT_SECONDS = 2.0
   DONE_WAIT_SECONDS = 3.0
   EDGE_OFFSETS_PX = (30, 10, 2)   # od dalje ka ivici
   EDGE_HOLD_SECONDS = 1.5
   EMPTY_DY = 0.30                 # rezerva za "klik u prazno": ispod sredine
   CLOSE_METHODS = ("esc", "empty")  # naizmenicno po ciljevima
   TARGET_ORDER = ("fridge", "bed", "toilet", "sim", "self")
   TARGET_MAX_SECONDS = 45.0
   RUN_MAX_SECONDS = 360.0
   GAME_MENU_WORDS = ("Resume", "Options", "Save")  # bar dve = Esc je otvorio meni igre
   ```
2. Čiste funkcije:
   - `frame_diff(a, b) -> float` — srednja apsolutna razlika sivog na `[::4, ::4]`;
   - `@dataclass Motion(kind: str, seconds: float, moving_frames: int, noise: float,
     peak: float)` i `motion(samples: list[tuple[float, float]], noise: float) ->
     Motion` — `samples` su `(vreme, razlika)`; prag `max(MOVE_MIN_DIFF, noise *
     MOVE_NOISE_FACTOR)`; nema pokretnih → `"still"`; raspon od prve do poslednje
     pokretne ≤ `JUMP_MAX_SECONDS` → `"jump"`; ≥ `SMOOTH_MIN_SECONDS` i bar 3 pokretne
     → `"smooth"`; inače `"unclear"`;
   - `hover_points(rect) -> list[tuple[float, float, int, int]]` — `(dx, dy, x, y)`,
     prvo srednja kolona (`dx = 0`) po `HOVER_DY`, pa leva, pa desna; sve unutar
     `rect` uvučenog 60 px;
   - `best_point(points_hit) -> (dx, dy, x, y) | None` — najbliža sredini;
   - `@dataclass Label(text: str, item_ids: list[int], category: str | None)`;
     `menu_labels(menu, strings) -> list[Label]` — prvi nivo: stavke bez kategorije
     (ime kroz `strings.loc_text(item["name"], strings)`) i, bez ponavljanja, ime
     **najvišeg** pretka kategorije za stavke koje imaju kategoriju (stavka bez
     čitljivog imena se preskače); `submenu_labels(menu, category, strings)` — deca te
     kategorije (stavke i podkategorije);
   - `choose_item(menu, strings, inside_category: bool) -> (list[str], dict) | None` —
     put natpisa (`["Friendly", "Chat"]` ili `["Grab a Snack"]`) i stavka; samo
     `safe` stavke; `inside_category` → prvo „Friendly" ako postoji, pa prva
     kategorija sa sigurnom stavkom; inače prva sigurna na prvom nivou, pa iz
     kategorije;
   - `label_hits(view, labels) -> dict[str, list]` — za svaki natpis
     `screen.find_text` → `[x, y, score, procitano]` (mesto na ekranu, `View.at`);
   - `summary_text(report) -> str` — tekst iz „Pokretanje probe" niže.
3. `class ModLink(clock=time.monotonic, sleep=time.sleep)` — nit servera ↔ nit probe
   (`threading.Lock`):
   - `on_state(payload) -> dict` za `StateServer`: pamti stanje i vreme; dopuni spisak
     događaja iz `state["world"]["events"]` (po `n`, bez ponavljanja), pamti `done`;
     odgovor uvek `{"ok": True, "action": None, "want_options": False, "windows":
     True}` + `world` (tekuća komanda dok njen `done` ne stigne, posle toga ista
     komanda bez promene broja — mod je ne ponavlja, a zna da je proba živa) sa
     `seen` = najveći primljen `n`; `reload_mod: True` prvih 5 s posle prvog stanja
     koje u `features` ima `"reload_mod"`; `window: {"id", "response": "cancel"}`
     kad je zatražen `close_window(id)` (jednom);
   - `state()`, `connected_for()`, `send(do, **fields) -> int` (broj komande),
     `wait_done(cmd, timeout) -> dict | None`, `events(after=0, what=None)`,
     `last_n()`, `wait_event(what, after, timeout) -> dict | None`,
     `close_window(id)`. Čekanja idu kroz ubačene `clock`/`sleep` (u testu lažni sat).
4. Testovi (`test_sims_worldprobe.py`, `.venv`):
   - `motion`: jedan skok (jedna slika 40) → `jump`; 10 slika po 6 kroz 0,5 s →
     `smooth` 0,45–0,5 s; sve ispod praga → `still`; visok sum podiže prag;
   - `hover_points(GAME)`: 18 tačaka, prva je sredina, sve u prozoru;
   - `menu_labels` sa kategorijama Friendly/Jokes(dete)/More Choices i lažnim
     `strings` (objekat sa `.strings = {ključ: tekst}`): prvi nivo = stavke bez
     kategorije + „Friendly" + „More Choices", bez „Jokes"; `submenu_labels(Friendly)`
     ima „Jokes"; `choose_item(..., True)` → `["Friendly", <stavka>]`; nesigurne se
     nikad ne biraju; meni bez sigurnih → `None`;
   - `ModLink`: komanda ide u odgovor dok `done` za nju ne stigne; `seen` raste;
     događaji bez duplikata; `reload_mod` samo uz feature i samo prvih 5 s;
     `close_window` jednom;
   - `summary_text` za ručno složen izveštaj: prvi red `R2.1 proba sveta: GOTOVO`,
     tabela ima red po cilju.

Gotovo kad: `run_all.py worldprobe hands` prolazi.

### Task 4: Tok probe, `scripts/world_probe.py`, prvi plan i opis

Fajlovi: `src/simsbot/hands/world_probe.py` (klasa `WorldProbe`), nov
`scripts/world_probe.py`, `tests/sims/test_sims_worldprobe.py`, `docs/sims-plan.md`,
`scripts/hands_probe.py` (samo docstring, jedna rečenica: proba sveta je u
`world_probe.py`).

1. `class WorldProbe(hands, eyes, grab, link, out_dir: Path, strings, refocus)` —
   `grab(region: Rect | None) -> np.ndarray` (slika bez OCR-a; `None` = ceo prozor),
   `refocus() -> bool` (vrati igru u prvi plan). Sva čekanja i vreme preko
   `hands.backend.sleep/now` (u testu lažni sat). `run(kinds=TARGET_ORDER,
   max_seconds=RUN_MAX_SECONDS) -> dict`:
   1. `link.send("start")` → `wait_done`; nije ok → status `NIJE POKRENUTO`.
      `rect` = `eyes.look().rect` (jedan pogled, slika `00-start.png`), `hands.bounds =
      rect`.
   2. **Ivica**: kamera na aktivnog Sima (`focus`, sačekaj smirenje). Za svaki pomak
      iz `EDGE_OFFSETS_PX`: kursor (`move_to(..., overshoot=False)`) na
      `(rect.x + rect.w - 1 - pomak, rect.y + rect.h // 2)`, `EDGE_HOLD_SECONDS` uzorci
      središnjeg dela slike (`grab` srednjih 50 % × 50 %), `motion`; kursor nazad na
      sredinu; ako se kamera pomerila → ponovo `focus` na aktivnog Sima.
      `edge = {pomak: kind}`, `safe_margin_px` = najmanji pomak bez pokreta veći od
      svih pomaka sa pokretom (ili `">30"`).
   3. **Za svaki cilj** (iz `state.world.targets`, redom `kinds`; nema ga → red
      „nema na placu"; najviše `TARGET_MAX_SECONDS`, cela proba najviše
      `max_seconds`):
      - *kamera*: `NOISE_FRAMES` slika (sum), `focus`, uzorci na
        `FRAME_EVERY_SECONDS` do `CAMERA_WATCH_SECONDS` ili `STILL_FRAMES_TO_SETTLE`
        mirnih posle pokreta → `motion`; `NN-<kind>-cam-first.png`/`-cam-last.png`;
        `camera` događaji od komande (broj, poslednja tačka mete i udaljenost od
        `pos` cilja);
      - *hover*: ako `hover_works` nije `False`, za svaku tačku `hover_points`:
        `move_to`, `HOVER_WAIT_SECONDS`, poslednji `hover` posle tačke → `{dx, dy, x,
        y, target_id, target, pick}`; posle prvih `HOVER_PROBE_POINTS` tačaka bez
        ijednog `hover` događaja u celoj probi → `hover_works = False`. Slika
        `NN-<kind>-hover.png` sa krstićima na pogođenim tačkama;
      - *tačka klika*: `best_point` od pogođenih; bez hovera — **traženje klikom** po
        srednjoj koloni (`HOVER_DY` redom): klik, `menu` događaj; pogođen cilj → to je
        tačka (meni ostaje otvoren za sledeći korak); drugo/ništa → Esc (samo ako je
        `menu` stigao) i provera da je zatvoren; najviše 5 klikova; ništa → klik na
        sredinu radi zapisa;
      - *klik*: `hands.click`, `wait_event("menu")` → `pick` (tip, meta, sprat),
        `hit = menu.target_id == cilj.id`; `NN-<kind>-click.png` sa krstićem;
      - *meni*: `MENU_SETTLE_SECONDS`, `eyes.look(1)`; nađeno < pola natpisa →
        `eyes.look(2)` i uzmi bolji; `NN-<kind>-menu.png` (krstići na nađenim) +
        `.json` (stavke sa servera redom, natpisi, nađeno/gde, uglovi natpisa oko
        tačke klika);
      - *izbor* (samo uz `hit`): `choose_item(menu, strings, inside_category=(kind ==
        "sim"))`; klik na kategoriju → `SUBMENU_SETTLE_SECONDS` → pogled → klik na
        stavku; `wait_event("select")` (`choice_id == item.id`?), čekaj do 2 s da se id
        pojavi u `state.world.started`, zapiši `source` iz `queue`;
        `NN-<kind>-queued.png`; `send("cancel", id=...)` → proveri da ga nema u redu.
        Natpis nije nađen → Esc (beleži se i kao zatvaranje). Stanje ima `window`
        (otvorio se prozor) → `link.close_window(id)` i napomena;
      - *zatvaranje*: ponovo klik na istu tačku (novi `menu`), pa metoda
        `CLOSE_METHODS[i % 2]`: `esc` → `hands.press("esc")`; `empty` → klik na tačku iz
        hovera bez mete ili sa `pick.type` `PICK_FLOOR`/`PICK_TERRAIN`, inače
        `(sredina, sredina + EMPTY_DY * h)`. Posle 0,5 s pogled: `closed` = nijedan
        ranije nađen natpis se ne vidi; `new_menu` = stigao nov `menu` (npr. „Go Here")
        → Esc i napomena; nov `select` → napomena i `cancel`; u slici bar dve reči iz
        `GAME_MENU_WORDS` → Esc još jednom i napomena „Esc je otvorio meni igre";
        `NN-<kind>-close.png`.
   4. `HandsStopped`: „igrac…" → status `PREKINUTO (igrac je uzeo mis)`, kraj;
      „…prvom planu…" → `refocus()` jednom pa ponovi cilj, opet → `PREKINUTO`.
   5. `finally`: ako je meni možda otvoren i pogled nađe natpise → jedan Esc;
      `send("end")` + `wait_done`; `hands.release()`; upiši `world.json` (ceo izveštaj)
      i `summary.txt` (`summary_text`).
2. `scripts/world_probe.py` (CLI; jedino mesto sa `WinBackend`, `screen.capture` i
   dovođenjem u prvi plan):
   - opcije: `--targets fridge,bed,toilet,sim,self`, `--max-seconds 360`,
     `--no-front` (ne dovodi igru napred, odbrojava 5 s — za ručno pokretanje),
     `--port` (skriveno);
   - `out_dir = LOG_DIR / "hands" / <YYYY-MM-DD_HH-MM-SS> / "world"`; **svaki** izlaz
     upiše `summary.txt` (bar prvi red) i kao poslednji red na stdout
     `SUMMARY: <putanja>`;
   - redom, sa izlaznim kodom: nema prozora igre (`screen.find_game_window()`) →
     `NIJE POKRENUTO: igra nije pokrenuta` (2); port zauzet → `NIJE POKRENUTO: port
     8770 zauzet - ugasi sims_bot.py / hands_probe.py` (2); nijedno stanje za 30 s →
     `NIJE POKRENUTO: mod ne salje stanje (sejv nije ucitan, lumi.pause, ili stara
     verzija moda dok igra stoji)` (2); stanje bez `"world"` u `features` →
     `NIJE POKRENUTO: u igri je stara verzija moda - build.py --install, pa u igri
     lumi.reload (ili restart igre)` (3); nema `game_running`/`name` → sejv nije
     učitan (2); otvoren prozor igre duže od 10 s → (2); igra nije dovedena u prvi
     plan ili je slika jednobojna (`screen.is_blank`) → (4); `PREKINUTO` → (5);
     `GOTOVO` → (0);
   - `bring_game_to_front(hwnd, tries=3) -> bool` (samo u ovom skriptu): već napred →
     `True`; `IsIconic` → `ShowWindow(hwnd, 9)`; `AllowSetForegroundWindow(-1)`; **Alt
     trik**: `WinBackend().key(0x38, True)` (levi Alt, scan kod), `SetForegroundWindow
     (hwnd)`, `BringWindowToTop(hwnd)`, `key(0x38, False)`; provera 0,5 s; ako nije —
     `AttachThreadInput(GetCurrentThreadId(), nit prozora u prvom planu, True)`,
     `SetForegroundWindow`, `BringWindowToTop`, `AttachThreadInput(..., False)`;
     provera do 3 s (`win.is_game_exe(win.exe_of_window(GetForegroundWindow()))`);
     ponovi do `tries` puta sa 1 s razmaka. Alt ide prozoru koji je tada napred
     (terminal), nikad igri. Posle uspeha 2 s pauze (prelaz celog ekrana);
   - `Hands(WinBackend())` sa `on_player` koji loguje; `windows.Eyes()`; `grab =
     lambda r=None: screen.capture(r or rect)`; `refocus = lambda: bring_game_to_front
     (hwnd)`; `StateServer(port, link.on_state)`; posle `run` ispiše `summary.txt`.
3. Testovi (`test_sims_worldprobe.py`, blok `== tok probe ==`): `FakeBackend` +
   `Clock` iz `hands_fakes` sa lažnim svetom koji ima `click/key/wheel/char/lines/
   image` i lažnim modom sa istim metodama kao `ModLink` (sinhrono): frižider 101 se
   pogađa za `dy ∈ [-0.17, -0.03]` (sredina ga promaši), krevet na sredini, Sim 900;
   `grab` daje pokretne slike 0,5 s posle `focus`, pa mirne; klik na cilj → `menu`
   događaj i natpisi na ekranu; klik na natpis → `select` + id u `started`; Esc
   zatvara meni.
   - pun prolaz → `GOTOVO`; frižider: kamera `smooth`, najbolja tačka `dy == -0.05`,
     `hit`, izbor u redu sa `source pie_menu` i otkazan; krevet: zatvaranje „empty"
     ok; Sim: izbor kroz „Friendly";
   - pritisnuti tasteri su samo `esc` (scan `0x01`), nema `char` ni `wheel`; svi
     klikovi i pokreti u `bounds`; poslednja komanda je `end`; postoje
     `summary.txt` (prvi red `R2.1 proba sveta: GOTOVO`) i `world.json`;
   - igrač pomeri miš (`drift_at`) → `PREKINUTO`, `end` ipak poslat;
   - lažni mod bez `hover` događaja → traženje klikom nađe frižider, promašeni meniji
     zatvoreni Esc-om;
   - Esc otvara „meni igre" (natpisi Resume/Options/Save) → još jedan Esc i napomena;
   - `scripts\world_probe.py --help` radi (poziv u podprocesu).
4. `docs/sims-plan.md`: red R2.1 u tabeli dobija „napisano i testirano
   (`scripts/world_probe.py`), čeka probu u igri"; u „Klik na predmet i kružni meni"
   tačka 3–4 dopuniti potvrđenim imenima iz koda igre (`focus_on_object`, `follow`
   False; `interactions.choices` → `create_pie_menu_message`; `interactions.select`
   → `Client.select_interaction`; `interactions.has_choices` pri prelasku kursora — da
   se proveri); u „Šta još nije provereno" jedan red: rezultati probe su u
   `logs/hands/<vreme>/world/summary.txt` i upisuju se ovde posle probe. Dopisuj, ne
   briši tuđe redove.

Gotovo kad: pun `run_all.py` prolazi osim poznatih `m2`/`m3`;
`.venv\Scripts\python.exe scripts\world_probe.py --help` radi; pokretanje bez igre
završi kodom 2 i upiše `summary.txt` „igra nije pokrenuta" (bez ijednog pokreta miša).

## Pokretanje probe

**Jednom, pre nego što korisnik ode** (korisnik je jedini koji može da kuca u igri):

1. Kontroler: `.venv\Scripts\python.exe tests\sims\run_all.py world worldprobe`, pa
   `.venv\Scripts\python.exe sims_mod\build.py --install`.
2. Korisnik u igri (sejv učitan, igra u „Windowed Fullscreen" kao u probi koraka 0):
   Ctrl+Shift+C → `lumi.reload` → Enter → Ctrl+Shift+C (konzolu zatvoriti
   tastaturom). Umesto toga može restart igre: pri pokretanju mod sam učita noviju
   razvojnu kopiju. **Ovaj put se kucanje ne može izbeći**: današnji mod ne razume
   nijedno polje odgovora koje bi ga osvežilo, a sam se osvežava samo pri pokretanju
   igre. Od ove verzije proba šalje `reload_mod`, pa sledeće izmene moda stižu bez
   kucanja (dok god je u igri bar ova verzija).
3. Korisnik ostavi Sima na kućnom placu (frižider, krevet, WC; drugi Sim nije
   obavezan); igra sme da bude pauzirana ili da teče. Ugasiti `sims_bot.py` i
   `hands_probe.py`.

**Kontroler, dok korisnika nema:**

```
.venv\Scripts\python.exe scripts\world_probe.py
```

Proba sama: proveri da igra radi, sačeka stanje moda (≤ 30 s), proveri verziju
moda (stara → kod 3 i poruka šta korisnik treba da ukuca), dovede igru u prvi plan,
pauzira je, prođe kroz ivicu i ciljeve, otkaže sve što je pokrenula, vrati kameru na
aktivnog Sima i ostavi igru **pauziranu**. Traje oko **3 min** (≈ 15 s priprema,
≈ 15 s ivica, ≈ 25–35 s po cilju), najviše 6 min. Za to vreme niko ne sme da dira
miš — pomeren miš prekida probu (kod 5).

Rezultati: `logs\hands\<vreme>\world\` — `summary.txt`, `world.json`, slike
`00-start.png`, `00-edge-<px>.png`, `NN-<cilj>-cam-first|cam-last|hover|click|menu|
queued|close.png` (+ `-menu.json`). Poslednji red na stdout je `SUMMARY: <putanja>`.

`summary.txt` (ASCII, kratko, čita ga kontroler):

```
R2.1 proba sveta: GOTOVO | PREKINUTO (<razlog>) | NIJE POKRENUTO (<razlog>)
vreme 2026-10-22 14:05:11, trajanje 171 s, prozor 1920x1080, mod features world,reload_mod,knock
igra: pauzirana (pre probe NORMAL), ostaje pauzirana; pokrenuto 4, otkazano 4
kamera: glatko 4/5 (0.55-0.90 s), skok 0/5, mirno 1/5; dogadjaji kamere od klijenta: 7
ivica: 30 px mirno, 10 px mirno, 2 px POMERA -> EDGE_MARGIN_PX >= 10
hover (has_choices pri prelasku): DA
cilj   | kamera      | sredina | najbolja dy (px) | klik pogodio            | meni srv/OCR | izbor                          | zatvaranje
fridge | glatko 0.62 | ne      | -0.05 (-54)      | fridge PICK_OBJECT sp.0 | 11 / 9 (s1)  | "Grab a Snack" u redu (pie_menu), otkazano | esc: zatvoren
bed    | ...
meni fridge (server redom): Cook... [kat], Grab a Snack, Have Quick Meal, ...
NAPOMENE:
- toilet: klik pogodio PICK_WALL (zid) - predmet iza zida
- Esc je otvorio meni igre jednom (drugi Esc ga zatvorio)
```

## Šta proba odlučuje za R2.2

| Mera | Ako je… | R2.2 radi… |
|---|---|---|
| Kamera (`motion`) | glatko | mod pomera kameru (`focus_on_object`, `follow` False); ruke čekaju izmereno vreme smirenja (najduže iz probe + 0,3 s) ili poređenje slika |
| | skok | mod pravi glatko sam: niz `focus_on_position` po putanji (~8 koraka za 0,8 s); tasteri za kameru otpadaju (rizik konzole) |
| | mirno (ne pomera) | ruke ne mogu na predmet van ekrana → R2.2 klikće samo vidljivo, ostalo mod; tražiti drugi put (`focus_on_object_from_position`) |
| Položaj na ekranu (`best_point`, hover raspon) | sredina pogađa | klik na sredinu |
| | pomak po vrsti | tabela `CLICK_OFFSET[vrsta] = dy` (udeo visine) u rukama; nepoznata vrsta → sredina pa ova kolona tačaka |
| Hover (`has_choices`) | igra javlja metu pod kursorom | ruke pre klika pređu preko tačke i klikću tek kad mod kaže da je meta prava — pogrešnih menija skoro nema |
| | ne javlja | klik pa provera `menu.target_id`; pogrešan → zatvori i pomeri |
| Klik pogodio (`pick`) | meta tačna u većini | ishod klika se uvek proverava po `menu.target_id` |
| | zid / drugi sprat često | mod pre klika bira ugao kamere (`focus_on_object_from_position`) ili takve predmete prepušta modu; `walls_up_override` se proba u R2.2 |
| Meni (server) | imena i kategorije | mod uz svaku radnju iz spiska šalje put kroz meni (`kategorija → stavka`) iz istih podataka (`PieMenuCategory._display_name`, `_parent`, `MORE_CATEGORY`) |
| OCR menija | ≥ 90 % na `scale=1` | ruke traže natpis kao u prozorima |
| | slabije | `scale=2` ili isečak oko tačke klika; ako ni to — mod preda radnju posle prvog promašaja |
| Izbor (`select` + `source pie_menu`) | radi | potvrda ruku = `select` događaj + nova radnja u redu od igrača |
| | `select` se ne vidi | potvrda samo po redu radnji |
| Zatvaranje | Esc pouzdan | ruke zatvaraju Esc-om, samo dok je meni na ekranu |
| | Esc otvara meni igre / klik u prazno otvara „Go Here" | jedini način je onaj koji je radio u probi |
| Ivica | pomera na N px | `idle.EDGE_MARGIN_PX` ≥ N + 20 (danas 60) i ruke nikad ne staju bliže ivici |
| Vremena (meni, podmeni) | izmerena | `MENU_SETTLE_SECONDS` u R2.2 = izmereno + rezerva |

## Otvorena pitanja

1. Igra posle probe ostaje pauzirana i kad je pre probe tekla — *odluka planera*
   (korisnika nema, bez bota bi Sim živeo sam). Kontroler to javlja korisniku.
2. Mod dok igra stoji „kuca" na 5 s lakim stanjem, a `sims_bot.py` na kucanje ne zove
   LUMI — *odluka planera*; bez toga proba ne može da se poveže sa pauziranom igrom.
3. Kuke za meni beleže samo u probi ili uz `lumi.world on` — *odluka planera*; R2.2
   ih uključuje stalno.
4. Proba bira samo „sigurne" stavke (prolaze `_allowed`, nisu `immediate`, nisu
   isključene) i odmah ih otkazuje dok igra stoji — *odluka planera*.
5. Prvi `lumi.reload` mora da ukuca korisnik (ili restart igre) — ne može drugačije;
   proba staru verziju prepozna i stane sa kodom 3.
