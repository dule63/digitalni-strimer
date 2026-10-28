# Plan izrade: R2.2 — klik na predmet i kružni meni u pravoj igri

Grana: `r2-0-ziv-kursor` (fascikla `C:\Claude\wt-r2`). Faza R, etapa 2, korak R2.2.
Spec: `docs/sims-plan.md`, „Ruke za sve: živ kursor i pravi klikovi" — „Odluke
korisnika (2026-10-21)", „Klik na predmet i kružni meni", red R2.2.

Pretpostavka: urađena su oba ranija plana —
`2026-10-22-ruke-u-botu.md` (`WindowLead`, `hands/jobs.py` sa `HandsJob`,
`run_window_job`, `BotHands`, ruke u `sims_bot.py`, `--no-hands`) i
`2026-10-22-r2-1-proba-sveta.md` (`game_api`: `world_targets`, `focus_camera`,
`queue_details`, `cancel_interaction`, kuke `pick/hover/menu/select/camera`,
`world_recording`; `ticker`: kucanje dok igra stoji, `reload_mod`, režim probe;
`hands/world_probe.py`: `frame_diff`, `motion`, `menu_labels`, `submenu_labels`,
`label_hits`, `ModLink`; `scripts/world_probe.py` sa `bring_game_to_front`).
R2.1 možda još nije puštena u igri — zato je ovaj plan **prilagodljiv**: ništa
od onoga što R2.1 meri nije ugrađeno kao činjenica, nego se uči i pamti.

## Cilj

Dok radi `sims_bot.py` (mozak LUMI, ruke uključene), svaka LUMI-ina obična radnja
(do 3 po potezu, npr. „Have a Quick Meal: Cereal (fridge)", „Sleep (bed)", „Use
(toilet)", radnja na samom Simu) ide vidljivim kursorom:

1. mod pomeri kameru na metu (`focus_on_object`, `follow` False);
2. ruke sačekaju da se slika smiri (poređenje slika, ne fiksno čekanje);
3. kursor ode na metu (sredina, pa naučeni pomak za tu vrstu predmeta) i klikne;
4. mod javi šta je pogođeno i **tačan** spisak stavki menija, uz to koja stavka je
   LUMI-ina radnja i put do nje (kategorije, „More Choices");
5. ruke nađu natpis čitanjem ekrana (uz rezerve: tačan spisak iz moda, mesta oko
   tačke klika), kursor „pogleda" ~1 s, klik; podmeniji se ponavljaju;
6. mod potvrdi da je radnja ušla u red **od igrača** (`select` + nova radnja u redu
   sa izvorom `pie_menu`); ako se posle toga otvori prozor („Cook…"), preuzima
   postojeći tok prozora (`WindowLead`).

Pogrešan predmet → Esc i drugi pokušaj malo pomereno; drugi neuspeh → mod sam
ubaci radnju (`push_super_affordance`, kao danas), a u `logs/hands/` ostaju slika i
razlog. Mod dok ruke rade **ne** ubacuje radnju sam (najduže 15 s po radnji);
radnje zbog opasnosti nikad ne čekaju ruke duže od toga (požar: uopšte ne čeka).
Igra sve vreme teče (ne pauzira se za klik). Pogrešna stavka u meniju se nikad ne
izvrši: mod odbije `select` koji nije LUMI-in.

Gotovo kad (iz `sims-plan.md`): dan u igri u kom obične radnje idu rukama, a mod
uskače samo kad ruke dva puta ne uspeju; brojač u logu pokazuje bar 9 od 10 rukama
*(procena korisnika)*.

Van ovog plana: LUMI sama čita meni (R2.3), druženje kao novi izbor u spisku radnji,
otkazivanje, brzina, telefon (R2.4–R2.5). Kod radi i za metu koja je Sim (radnje na
aktivnom Simu, i na drugom Simu kad se takva radnja jednom nađe u spisku), ali
spisak radnji se ovde ne proširuje socijalnim radnjama.

## Global Constraints

- Mod (`sims_mod/lumi_sims/`) je **Python 3.7** (bez `X | None`, bez walrus-a, stil
  `%`); igru dira samo `game_api.py`; **nijedan nov modul u modu** (`reload.ORDER`).
  Kuke iz R2.1 se ne kače ponovo — samo se proširuje `_world_hook`.
- Bot: `.venv` (3.13). Testovi: `.venv\Scripts\python.exe tests\sims\run_all.py
  <imena>`; nova imena `clicks` (mod, `MOD_TESTS`), `pie` i `actions` (bot,
  `BOT_TESTS`). Pun `run_all.py` pre svakog commita; `m2` i `m3` padaju već na
  `main` — ne popravljati.
- Testovi **nikad ne zovu pravi API** (lažni klijent kao `FakeMessages`) i **nikad
  ne pomeraju pravi miš** (nikad `WinBackend`, `BotHands`, `screen.capture`,
  `bring_game_to_front` u testu; samo `hands_fakes` i lažni mod/oči).
- Ne menjaju se `hands/input.py`, `idle.py`, `screen.py`, `windows.py` (samo javni
  interfejsi: `Hands.move_to/click/press("esc")/ready/release/bounds/backend`,
  `HandsStopped`, `Eyes.look(scale)`, `View.at`, `screen.find_text`, `normalize`,
  `save_png`, `Reader`). `world_probe.py` (R2.1) se koristi, ne menja.
- Tasteri: samo `esc`, i to samo dok je meni na ekranu (ili da zatvori meni igre koji
  je taj Esc otvorio). Nikad znak sa tastature van postojećeg toka prozora.
- Tačne vrednosti (bot, `src/simsbot/hands/pie.py` i `action_lead.py`):
  `HANDS_ACTION_MAX_SECONDS = 15.0` (mod), `HANDS_GIVE_UP_SECONDS = 13.0` (bot),
  `URGENT_HANDS_SECONDS = 8.0`, `HANDS_SILENT_SECONDS = 3.0` (mod),
  `ATTEMPTS = 2`, `SETTLE_MAX_SECONDS = 2.5`, `SETTLE_STILL_FRAMES = 3`,
  `SETTLE_MIN_SECONDS = 0.3`, `HOVER_WAIT_SECONDS = 0.35`, `HOVER_POINTS = 4`,
  `MENU_WAIT_SECONDS = 1.5`, `MENU_SETTLE_SECONDS = 0.45`,
  `SUBMENU_SETTLE_SECONDS = 0.45`, `SELECT_WAIT_SECONDS = 1.5`,
  `QUEUED_WAIT_SECONDS = 2.0`, `GLANCE_SECONDS = (0.7, 1.2)`,
  `LOOSE_MATCH = 0.55`, `MORE_PAGES = 2`,
  `DEFAULT_DY = (0.0, -0.05, -0.10, 0.05, -0.15, -0.20)` (udeo visine prozora; minus =
  nagore), `PIE_RADIUS = 0.35` (udeo visine, isečak oko tačke klika).
- Komentari, docstringovi, poruke u logu: srpski, **ASCII bez dijakritika**;
  identifikatori na engleskom.
- Commit posle svakog taska (srpski), trailer
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. **Bez push-a.**

Protokol bot ↔ mod (novo; bez ovih ključeva sve radi kao danas):

| Smer | Ključ | Oblik |
|---|---|---|
| bot → mod | `actions` + `hands` | kao danas `{"batch", "actions": [...]}`, plus `"hands": true` i `"hands_max_seconds": 15` (ili 8) — mod tada ne ubacuje sam |
| bot → mod | `hands_job` | `{"batch", "index", "attempt", "do": "focus" \| "clicking" \| "giveup" \| "wait", "why"}` — ponavlja se u svakom odgovoru dok radi (to je i znak da bot živi). `wait` (attempt 0) je samo otkucaj: bot ga šalje čim posao za radnju krene, dok ruke još stižu na red; mod ga samo upisuje kao „čuo sam bota" (`heard`) i ništa drugo ne radi |
| bot → mod | `pie_seen` | najveći primljen broj događaja |
| mod → bot | `hands_batch` | `{"batch", "current", "items": [{"index", "id", "label", "status", "target": {"id", "type", "name", "level"}, "step", "attempt", "why", "interaction"}]}` |
| mod → bot | `pie_events` | događaji iz R2.1 kuka (`hover`, `menu`, `select`, `camera`) sa `n > pie_seen`, najviše 20; `menu` dobija `want` |

`status`: `waiting` → `focus` → `clicking` → `done` (u redu od igrača) |
`pushed` (mod ubacio sam) | `failed` (ni mod nije uspeo) | `skipped`.

### Task 1: Mod `game_api` — meta radnje, LUMI-ina stavka u meniju, čuvar izbora

Fajlovi: `sims_mod/lumi_sims/game_api.py`, `tests/sims/fake_game.py`, nov
`tests/sims/test_sims_clicks.py`, `tests/sims/run_all.py` (`"clicks"` u `MOD_TESTS`).

1. `hold_pairs(option_ids) -> dict` — `{id: _OFFERED_PAIRS.get(id)}`; ticker ih čuva
   uz grupu, jer nova lista radnji (posle nekoliko sekundi) zameni
   `_OFFERED_PAIRS`.
2. `action_target(option_id, pair=None) -> dict | None` — meta radnje: `pair.target`
   ako postoji, inače predmet iz prvog dela id-a (`obj_id:aff[:i]`) u
   `object_manager`; `{"id", "type": "sim" ako is_sim inače type(obj).__name__,
   "name": _thing_name, "level": getattr(obj, "level", None)}`; nema → `None`.
3. `push_held(sim_info, option_id, pair, interrupt=False)` — rezerva moda: `pair` →
   `_execute_pair(sim, pair, interrupt)`, inače `push_action(...)` (isto kao danas).
4. `stop_leisure(sim_info) -> list[str]` — javni omotač oko `_stop_leisure` (za radnju
   sa `interrupt` koju su ubacile ruke: posle potvrde zaustavi TV i slično, kao danas
   pre ubacivanja).
5. **Tražena stavka** — `want_menu_item(target_id, option_id, pair)` upiše
   `_WORLD_EVENTS["want"] = {"target_id", "option_id", "pair", "guid", "name_key",
   "choice_key"}` (`guid` iz id-a ili `pair.affordance.guid64`; `name_key`,
   `choice_key` kao u `OptionScan._scan_affordance`); `want_menu_item(None, ...)`
   briše. U `_world_hook` za `menu`, kad `want` postoji i `target_id` menija je
   `want.target_id`, za svaku stavku menija (`MenuItem.aop`) redom proveri:
   - `"aop"`: `pair` postoji, `aop.affordance.guid64 == pair.affordance.guid64`,
     `_picked_ids(aop) == _picked_ids(pair)` i ključ imena reda
     (`_loc_hash(_pair_row(...).name)`) isti;
   - `"guid"`: ista radnja (`guid64`) na istoj meti i to je **jedina** takva stavka;
   - `"name"`: ključ imena stavke (`item.loc_string.hash`) je `choice_key` ili
     `name_key` i jedina je takva.
   Prvi nivo koji da tačno jednu stavku pobeđuje → `event["want"] = {"item_id",
   "how", "path": [loc kategorija od vrha naniže..., loc stavke], "more":
   True ako je neka kategorija na putu `MORE_CATEGORY`}`; ništa → `event["want"] =
   {"item_id": None, "how": "none"}`. Svaki nivo u svom `try`.
6. **Čuvar izbora** — u `_world_hook` za `select`, **pre** originala: ako
   `_WORLD_EVENTS["guard"]` (postavlja `guard_select(item_id_or_None)`; `None` =
   isključen) nije `None` i `choice_id != guard` → original se **ne zove**, vrati
   `None`, događaj `{"what": "select", "choice_id", "ok": False, "ignored": True}`
   ide u callback (i kad snimanje nije uključeno). Isključen čuvar → kao u R2.1.
   Greška u čuvaru → log i pusti (kao `_guard_allows` za prozore).
7. `option` iz `OptionScan._scan_affordance` dobija `"obj_type"` (kao `type` iz
   tačke 2) — bot po njemu pamti pomake.
8. `fake_game.py`: `GENERATE` pokretač iz R2.1 vraća i `menu_items` sa AOP-ovima
   koji odgovaraju `FakeAOP`-ovima frižidera (uzina Chips/Fruit, `picked_item_ids`),
   kategorija „Have a Snack" (`7004`) za njih; `CLIENT.select_interaction` vraća
   `TestResult(True)` i doda radnju u red sa izvorom `PIE_MENU`.
9. Testovi (`test_sims_clicks.py`, blok `== game_api: klik ==`):
   - `action_target("101:5004:2")` → fridge `type == "object_fridge"`; nepostojeći →
     `None`; `hold_pairs` vraća par i posle `offer_pairs({})`;
   - `want_menu_item(101, "101:5004:2", par)` pa meni frižidera → `want.how ==
     "aop"`, `item_id` stavke Fruit, `path == [{"key": kategorija}, {"key": stavka}]`;
     bez para → `guid` ili `name`; meni drugog predmeta → nema `want`;
   - `guard_select(id)`: drugi `choice_id` → red se ne menja, događaj `ignored`;
     isti → radnja u redu; `guard_select(None)` → sve prolazi;
   - `push_held` sa sačuvanim parom radi i kad je `_OFFERED_PAIRS` prazan.

Gotovo kad: `run_all.py clicks world windows scan` prolazi.

### Task 2: Mod `ticker` — grupa radnji za ruke, rokovi, potvrda, rezerva

Fajlovi: `sims_mod/lumi_sims/ticker.py`, `snapshot.py` (`FEATURES` dobija
`"hands_actions"`), `tests/sims/test_sims_clicks.py`.

1. `run_batch(batch, actions, hands=False, max_seconds=HANDS_ACTION_MAX_SECONDS)`:
   bez `hands` (ili `self.bridge.connected is not True`, ili `lumi.pause`) — kao danas.
   Sa `hands`: proveri svaku radnju kao danas (`offered`, aktivan Sim) — odbijene
   odmah dobijaju ishod kao danas (`ok False`); ostale idu u `self._hands = {"batch",
   "items": [...], "max": min(max_seconds, 15.0), "pairs": game_api.hold_pairs(ids),
   "current": 0, "heard": now, "started": now}`; stavka: `{"index", "id", "label",
   "reason", "interrupt", "status": "waiting", "target": game_api.action_target(...),
   "attempt": 0, "step": None, "why": None, "interaction": None}`. Meta `None` →
   odmah `push_held` (status `pushed`, `why` „nema mete"). `_handle_reply` prosleđuje
   `reply.get("hands")` i `reply.get("hands_max_seconds")`. Uključi
   `game_api.world_recording(True)` dok grupa postoji (vrati kako je bilo posle).
   Log `"Ruke: grupa %s - %d radnji ceka kursor"`.
2. `_hands_reply(job)` (iz `_handle_reply`, `reply.get("hands_job")`): samo za tekuću
   stavku i isti `batch`; `heard = now`; `do`:
   - `focus` (jednom po `attempt`): `game_api.focus_camera(target.id)`, `status
     "focus"`, `step "focus"`, `attempt`;
   - `clicking`: `status "clicking"`, `game_api.want_menu_item(target.id, id, par)`,
     `game_api.guard_select(None)` dok `menu` događaj ne da `want.item_id` (vidi 3);
   - `giveup`: `why` iz posla → `_hands_push(item, why)`.
3. `on_world_event` (R2.1) dodatno: `menu` sa `want` za tekuću stavku u `clicking` →
   `game_api.guard_select(want.item_id)` (ili `-1` kad je `item_id None` — tada se
   ništa ne sme izabrati); `select` sa `ok` i `choice_id ==` čuvar → zapamti
   `item["selected_at"]`.
4. `_hands_tick(now)` u `_scan_tick` (posle prozora, pre `_held`), dok `_hands`
   postoji:
   - na `HANDS_SEND_EVERY_SECONDS = 0.5` pošalji `self._attach(snapshot.light())`
     (`_attach` dodaje `hands_batch` bez `pairs` i `pie_events` posle `pie_seen`);
     odgovor kroz `take_reply` → `_handle_reply`;
   - **potvrda**: tekuća u `clicking`, `selected_at` postoji i u `queue_details` je
     nova radnja (nije postojala pri `clicking`) sa `source == "pie_menu"` i istim
     `guid` (ili prva nova `pie_menu` ako se `guid` ne poklapa — log razlike) →
     `status "done"`, `interaction = id`; ako `interrupt` → `game_api.stop_leisure`;
     log `"Ruke: %s - u redu od igraca"`; `guard_select(None)`, `want_menu_item(None)`;
     sledeća stavka postaje tekuća (`started = now`);
   - **rokovi** (tekuća stavka, `waiting`/`focus`/`clicking`):
     `now - started > max` (vreme dok je otvoren prozor igre se ne broji: `started`
     se pomera za trajanje prozora) → `_hands_push(item, "istekao rok ruku")`;
     `now - heard > HANDS_SILENT_SECONDS` → isto, „bot ne javlja"; `game_api.fire_count()`
     > 0 → sve preostale `_hands_push(..., "pozar - mod odmah")`;
     `self.bridge.connected is False` → sve preostale odmah;
   - kad nijedna nije u toku → kraj grupe: `self.last_batch = {"batch", "results":
     [{"id", "label", "ok", "result", "by": "hands" | "mod"}...]}` (isti oblik kao
     danas + `by`), `self.last_action` = poslednji, log
     `"Ruke: grupa %s - %d rukama, %d mod"`, odmah pošalji stanje, `_hands = None`,
     snimanje vrati.
5. `_hands_push(item, why)`: `guard_select(None)`, `want_menu_item(None)`;
   `game_api.push_held(sim_info, id, par, interrupt)` → `status "pushed"` (ok) ili
   `"failed"`; `why`; log `"Ruke: %s - mod ubacio sam (%s): %s"`.
6. Dok `_hands` postoji, nova grupa iz odgovora: prethodne preostale stavke
   `_hands_push(..., "nova grupa")`, pa nova (ne bi trebalo da se desi — LUMI ne pita
   dok čeka potvrdu).
7. Testovi (`test_sims_clicks.py`, blok `== ticker: grupa za ruke ==`; odgovori
   kroz `T.bridge._reply`, vreme pomeranjem `started/heard`):
   - `actions` + `hands` → `PUSHED` prazno, stanje ima `hands_batch` sa tri stavke
     `waiting` i metom; bez `hands` → kao danas;
   - `hands_job focus` → `FOCUSED` jednom i kad se isti posao ponovi; `clicking` +
     meni frižidera → čuvar = LUMI-ina stavka; select te stavke → posle
     `_hands_tick` `status "done"`, `interaction`, sledeća tekuća; pogrešan select →
     ignorisan, red nepromenjen;
   - `giveup` → `PUSHED` ima radnju, `status "pushed"`; 16 s bez kraja → push
     „istekao rok"; 4 s bez `hands_job` → push „bot ne javlja"; `hands_max_seconds 8`
     → push posle 9 s; požar → sve preostale odmah;
   - otvoren prozor igre 10 s usred stavke → rok se pomera (nema push-a na 16 s od
     početka);
   - `interrupt` → posle potvrde `stop_leisure` pozvan, ne pre;
   - kraj grupe → `last_batch.results` sa `by` `hands`/`mod`, `ok` kao danas.

Gotovo kad: `run_all.py clicks world windows dialogs safety life` prolazi.

### Task 3: Bot `hands/pie.py` — pamćenje, smirena slika, klik na metu, put kroz meni

Fajlovi: nov `src/simsbot/hands/pie.py`, nov `tests/sims/test_sims_pie.py`,
`tests/sims/run_all.py` (`"pie"` u `BOT_TESTS`).

1. `class ClickMemory(path: Path)` — `cache/hands_world.json`, verzija 1:
   ```json
   {"version": 1,
    "offsets": {"object_fridge": {"-0.05": [3, 0], "0.0": [1, 2]}},
    "hover": {"seen": 0, "jobs_without": 0},
    "esc_opens_menu": false,
    "settle": {"count": 0, "max": 0.0},
    "layout": {"5": {"2": [[123.0, 0.21], ...]}}}
   ```
   - `candidates(obj_type) -> list[float]`: prvo pomaci tog tipa sa bar jednim
     uspehom, po `ok/(ok+miss)` pa po `|dy|`; zatim isto iz svih tipova zbirno
     („podrazumevano"); zatim `DEFAULT_DY` koji još nisu u spisku. Za `"sim"` isto.
   - `ok(obj_type, dy)`, `miss(obj_type, dy)`, `hover_seen(bool)` (posle 3 posla
     zaredom bez ijednog `hover` događaja → `hover_works() == False`; jedan viđen →
     `True`; inače `None`), `settled(seconds)`, `remember_label(count, index, angle,
     radius)` (najviše 5 uzoraka po mestu), `guess(count, index) -> (angle, radius) |
     None` (medijana, bar 2 uzorka).
   - Upis odmah posle svake izmene (privremeni fajl + `os.replace`); pokvaren ili
     nepostojeći fajl → prazno pamćenje + log. Bez zaključavanja (jedan bot).
2. `wait_still(grab, region, sleep, now) -> float` — uzorci `frame_diff` (R2.1) na
   `FRAME_EVERY_SECONDS = 0.05`: smireno kad je `SETTLE_STILL_FRAMES` zaredom ispod
   `max(MOVE_MIN_DIFF, 0.25 × najveća razlika do tada)` i prošlo je bar
   `SETTLE_MIN_SECONDS`; najduže `SETTLE_MAX_SECONDS`. Vraća trajanje. (Igra teče,
   Simovi se mrdaju — zato relativni prag, a ne apsolutna nula.)
3. `find_label(view, wanted, expected, strings_fallback=None) -> Match | None` —
   redom: (a) `screen.find_text(view.lines, wanted)`; (b) svaki red sa ekrana se
   dodeli **najsličnijem** natpisu iz `expected` (tačan spisak iz moda za taj nivo
   menija); uzima se red koji je dodeljen `wanted` sa sličnošću ≥ `LOOSE_MATCH`
   (`screen.find_text(..., min_score=LOOSE_MATCH)`), najbolji; (c) `None`.
4. `class PieHands(hands, eyes, grab, read_crop, events, memory, sleep, now)` —
   `events` je objekat sa `last_n()`, `since(n, what)`; `read_crop(image, scale) ->
   lines` (u botu `screen.Reader().read`). Metode:
   - `aim(job, rect, attempt) -> (x, y, dy, how)`: tačke iz `memory.candidates`; ako
     `hover_works()` nije `False`: za prvih `HOVER_POINTS` tačaka `move_to`,
     `HOVER_WAIT_SECONDS`, poslednji `hover` posle tačke; meta pogođena → ta tačka
     (`how "hover"`); posle ovoga `memory.hover_seen(...)`. Inače tačka broj
     `attempt - 1` iz spiska (drugi pokušaj = malo pomereno; `how "guess"`). Sve tačke
     unutar `hands.bounds` uvučenog 60 px.
   - `open(job, x, y) -> menu | reason`: `hands.click`, čekaj `menu` posle klika
     `MENU_WAIT_SECONDS`; nema → „klik nije otvorio meni"; `target_id` nije meta →
     `close()`, razlog „pogodjen <ime>" (`pick.type == "PICK_WALL"` → „zid";
     `pick.level != job.level` → „drugi sprat" — tada `retry=False`).
   - `choose(menu, labels) -> ok | reason`: `labels` = put (tekstovi, iz `want.path`
     kroz `strings.loc_text`). Za svaki nivo: `MENU_SETTLE_SECONDS`, `eyes.look(1)`;
     `expected` = natpisi tog nivoa (`world_probe.menu_labels` / `submenu_labels`);
     `find_label`; nema → isečak `PIE_RADIUS` oko tačke klika (`grab` + `read_crop`
     scale 2) i ponovo; nema i vidi se natpis kategorije `MORE_CATEGORY` (ili
     „More Choices") → klik na njega, najviše `MORE_PAGES` puta; nema → `memory.guess`
     za mesto (ugao, poluprečnik oko tačke klika) ako postoji — klik je bezbedan jer
     mod odbija pogrešan `select`; ništa → `close()`, razlog „natpis nije nadjen: X".
     Pre **poslednjeg** klika „pogled": kursor stane pored natpisa (`x + 30..90`,
     `y ± 6`) `GLANCE_SECONDS`, pa klik na natpis; kategorije se klikću bez pogleda,
     posle njih `SUBMENU_SETTLE_SECONDS`. Svaki nađen natpis → `memory.remember_label`.
   - `close()`: Esc samo ako se na pogledu vidi bar jedan natpis menija; posle 0,4 s
     pogled: bar dve reči od `Resume/Options/Save` → Esc još jednom i
     `esc_opens_menu = True` (od tada zatvaranje klikom u prazno: tačka
     `(sredina, sredina + 0.30 h)`).
5. Testovi (`test_sims_pie.py`, lažne oči i lažni meni na `hands_fakes.FakeBackend`):
   - pamćenje: prazno → `DEFAULT_DY`; posle `ok("object_fridge", -0.05)` frižider
     počinje sa `-0.05`, nepoznat tip takođe dobija `-0.05` pre podrazumevanih;
     pokvaren fajl → prazno, bez izuzetka; upis je trajan (novi objekat čita isto);
   - `wait_still`: 0,6 s velikih razlika pa mirno → 0,6–0,8 s; stalno sitno
     mrdanje (Simovi) ispod 25 % vrha → smireno; nikad mirno → `SETTLE_MAX_SECONDS`;
   - `aim` sa hoverom: meta pogođena na drugoj tački → ta tačka, bez klika; bez
     hovera (3 posla) → `hover_works False`, drugi pokušaj uzima drugu tačku;
   - `open`: pogrešan predmet → jedan Esc, razlog sa imenom; drugi sprat → `retry
     False`;
   - `choose`: tačan natpis; OCR „Hav a Quick Meai" → nađen preko spiska; natpis u
     „More Choices" → klik na More pa na natpis; kroz „Friendly" → dva klika, pogled
     samo pred poslednjim (~1 s po lažnom satu); natpis nigde, ali `guess` postoji →
     klik na pretpostavljeno mesto; bez svega → Esc i razlog;
   - Esc koji otvori meni igre → drugi Esc, `esc_opens_menu True`, sledeće zatvaranje
     klikom;
   - tasteri samo `esc`, nema `char`/`wheel`, svi klikovi u `bounds`.

Gotovo kad: `run_all.py pie worldprobe hands` prolazi.

### Task 4: Bot — posao jedne radnje i `ActionLead`

Fajlovi: `src/simsbot/hands/jobs.py`, nov `src/simsbot/action_lead.py`,
`src/simsbot/lead.py`, nov `tests/sims/test_sims_actions.py`, `tests/sims/run_all.py`
(`"actions"` u `BOT_TESTS`).

1. `jobs.py`:
   - `class ModEvents` (nit-sigurno): `feed(state)` iz `pie_events` (bez duplikata po
     `n`) i `hands_batch`; `last_n()`, `since(n, what)`, `item(batch, index)`;
     `command(batch, index, attempt, do, why=None)` postavlja tekući `hands_job`;
     `reply_fields() -> {"hands_job": ..., "pie_seen": n}` (prazno kad nema posla).
   - `@dataclass ClickJob(batch, index, option_id, label, target: dict, give_up_at:
     float, outcome: Outcome | None = None)`.
   - `run_click_job(job, pie: PieHands, events: ModEvents, memory, out_dir, clock)
     -> Outcome` (nit ruku):
     1. `hands.ready()` daje razlog → odmah `giveup` (razlog), `stopped=True`;
     2. za `attempt` 1..`ATTEMPTS` (i dok `clock() < give_up_at`): `command("focus")`,
        čekaj da `item.step == "focus"` i `attempt` (do 1,5 s), `wait_still`
        (`memory.settled`); za metu Sim fokus se ponavlja pred svaki pokušaj;
        `aim` → `command("clicking")` → `open` → `choose` (put iz `menu.want.path`;
        `want.item_id None` → `close`, `giveup` „radnje nema u meniju", bez drugog
        pokušaja) → čekaj `select` sa `ok` (`SELECT_WAIT_SECONDS`; `ignored` →
        razlog „pogresna stavka") → čekaj `item.status == "done"`
        (`QUEUED_WAIT_SECONDS`) → `memory.ok(type, dy)` → `Outcome(True, "rukama")`.
        Neuspeh pokušaja → `memory.miss(type, dy)` (samo za promašen predmet), dalje;
     3. posle svih: `command("giveup", why)`; slika `out_dir /
        f"{batch}-{index}.png"` (`screen.save_png`, krstić na tački klika) i
        `.json` (razlog, pokušaji, tačke, meni, natpisi sa ekrana) — samo kad nije
        `stopped`; `Outcome(False, why)`;
     4. `HandsStopped` → `giveup` sa razlogom, `stopped=True`; uvek `hands.release()`.
2. `class ActionLead(hands=None, memory=None, clock=time.monotonic)` u
   `action_lead.py` — `hands` je bilo šta sa `start_click(job, events, done)` (u
   botu `BotHands` iz Taska 5, u testu lažno):
   - `mark(result, state, urgent: bool, fire: bool) -> dict`: dobija LUMI-in odgovor
     (`{"batch", "actions", ...}`) pre slanja. Bez ruku, `fire`, ili `result` bez
     `actions` (buđenje) → nepromenjeno. Inače dodaje `"hands": True`,
     `"hands_max_seconds": URGENT_HANDS_SECONDS if urgent else 15.0` i pamti grupu
     (`batch`, radnje, `give_up` po stavci).
   - `on_state(state, messages) -> dict`: `events.feed(state)`; kad je za grupu stigao
     `hands_batch` i tekuća stavka je `waiting`, a ruke nisu zauzete i nema otvorenog
     prozora igre (`state["window"]`) → `hands.start_click(ClickJob(..., give_up_at =
     now + min(HANDS_GIVE_UP_SECONDS, max_seconds - 2)))`. Sledeća stavka tek kad
     prethodna nije u toku (mod javi `done/pushed/failed`). Vraća
     `events.reply_fields()`. Kraj grupe (`last_batch` za nju) → poruke po radnji
     `  -> <tekst>: rukama` ili `  -> <tekst>: mod (<razlog>)`, brojači
     `by_hands`/`by_mod` i `Radnje: N rukama, M mod`. Grupa nestala bez `last_batch`
     20 s → zaboravi je.
3. `lead.py` (`LumiLead`):
   - `_apply` vraća isto kao danas; `urgent = moment.kind == "edge"`, `fire =
     bool(state.get("fire"))` se pamte u `self.last_mark = (urgent, fire)` da ih
     `SimsBot` preda `ActionLead.mark`;
   - `_confirm`: dok stanje ima `hands_batch` sa `batch == pending["batch"]`, rok
     `CONFIRM_TIMEOUT_SECONDS` se ne primenjuje (ruke mogu da rade do ~45 s za tri
     radnje); poruke `krenulo`/`igra odbila` kao danas, a za `by == "mod"` uz radnju
     dodaj ` (mod)`.
4. Testovi (`test_sims_actions.py`):
   - `run_click_job` sa `hands_fakes` + lažni svet (frižider na `dy -0.05`, meni sa
     „Have a Quick Meal…" → „Cereal") + lažni mod (odgovara na `focus/clicking`,
     daje `menu` sa `want`, `select`, pa `done`): ishod `ok`; redosled komandi
     `focus, clicking`; pamćenje dobija `ok(-0.05)`; pre poslednjeg klika pogled ~1 s;
   - pogrešan predmet u oba pokušaja → dva Esc-a, `giveup`, PNG + JSON u `out_dir`;
   - igrač pomeri miš → `giveup` „igrac…", `stopped`, nema slike;
   - `give_up_at` prošao posle prvog pokušaja → nema drugog, `giveup` „nema vremena";
   - `ActionLead.mark`: `hands` i 15 s; ivica → 8 s; požar i buđenje → bez `hands`;
     bez ruku → nepromenjeno;
   - druga stavka kreće tek kad mod javi kraj prve; otvoren prozor igre odlaže
     sledeću; kraj grupe → poruke i brojač `Radnje: 2 rukama, 1 mod`;
   - `LumiLead`: sa `hands_batch` za tekuću grupu nema poruke „igra nije potvrdila"
     posle 15 s; bez njega — kao danas (`turns` testovi nepromenjeni).

Gotovo kad: `run_all.py actions pie lead turns popups` prolazi.

### Task 5: Ruke u `sims_bot.py`, slike promašaja, opis

Fajlovi: `src/simsbot/hands/jobs.py` (`BotHands`), `src/sims_bot.py`,
`scripts/world_probe.py` (samo opcija `--front-only`), `docs/sims-plan.md`,
`tests/sims/test_sims_actions.py`, `tests/sims/test_sims_turns.py`.

1. `BotHands` (iz ruke-u-botu) dobija: `memory = ClickMemory(REPO_ROOT / "cache" /
   "hands_world.json")`, `grab = lambda r=None: screen.capture(r or self._area())`,
   `PieHands(...)` sa `screen.Reader().read` kao `read_crop`, i
   `start_click(job, events, done)` → `worker.submit(lambda: run_click_job(...),
   done)` (isti radnik kao prozori i lutanje — nikad se ne preklapaju). `done` upiše
   `job.outcome`; izuzetak → `Outcome(False, "greska: ...")` + log, i
   `events.command(..., "giveup", ...)` da mod odmah preuzme.
2. `sims_bot.py`:
   - `SimsBot.__init__`: `self.actions = ActionLead(hands)` kad je mozak `LumiLead` i
     ruke postoje, inače `None`;
   - `on_state`: posle `brain.decide` — ako `result` ima `actions` i `self.actions`
     → `result = self.actions.mark(result, state, *self.brain.last_mark)`; zatim
     `reply.update(self.actions.on_state(state, messages))` (pre ili posle
     `WindowLead`, isti spisak poruka). Kucanje (`knock`) se i dalje odbija pre
     svega toga;
   - prvih 5 s posle prvog stanja koje u `features` ima `reload_mod`, odgovor nosi
     `"reload_mod": True` (mod učita noviju razvojnu kopiju ako postoji; dalje bez
     kucanja `lumi.reload`);
   - log pri startu: `Ruke: ukljucene (prozori i radnje kursorom; mod preuzima posle
     2 neuspeha ili 15 s).`; `--no-hands` gasi i radnje (kao danas — mod ubacuje).
3. `scripts/world_probe.py --front-only`: `bring_game_to_front`, ispiše
   `FRONT: ok|nije uspelo` i izađe (0/4), bez servera i bez miša — da kontroler pre
   `sims_bot.py` dovede igru napred kad korisnika nema. Metoda ostaje samo u probi.
4. Testovi: `test_sims_turns.py` — `SimsBot` sa lažnim `ActionLead` (bez pravih ruku):
   odgovor sa radnjama ima `hands`, sa `--brain rules` nema; `reload_mod` samo prvih
   5 s i samo uz feature. `test_sims_actions.py` — `BotHands` se ne pravi u testu;
   `start_click` sa lažnim radnikom zove `done` sa `giveup` pri izuzetku.
5. `docs/sims-plan.md`: u „Klik na predmet i kružni meni" upiši kako sada radi
   (tačke 1–6 po novom: grupa sa `hands`, 15 s / 8 s / požar odmah, učenje pomaka u
   `cache/hands_world.json`, smirena slika poređenjem, tačan spisak iz moda kao
   pomoć OCR-u, mod odbija pogrešan izbor u meniju, Esc pa drugi pokušaj, pa mod);
   red R2.2 u tabeli: „napisano i testirano, čeka probu u igri". Dopisuj, ne briši.

Gotovo kad: pun `run_all.py` prolazi osim `m2`/`m3`; `sims_bot.py --help` radi;
`world_probe.py --front-only` bez igre izlazi sa 4 bez pokreta miša.

## Proba u igri

Radi korisnik ili kontroler (igra u „Windowed Fullscreen", sejv učitan, Sim kod
kuće; OBS „Capture Cursor" uključen ako se snima).

1. Kontroler: `.venv\Scripts\python.exe tests\sims\run_all.py` (svi osim `m2`/`m3`
   prolaze), pa `.venv\Scripts\python.exe sims_mod\build.py --install`.
2. Osvežavanje moda: od R2.1 dovoljno je pokrenuti bot — `sims_bot.py` šalje
   `reload_mod`. U `Documents\Electronic Arts\The Sims 4\mod_logs\lumi_sims.log`
   mora da piše `lumi.reload: osvezeno ...` sa vremenom posle `--install`. Ako mod
   u igri nema `"reload_mod"` (stariji od R2.1), korisnik jednom ukuca `lumi.reload`
   (Ctrl+Shift+C) ili restartuje igru.
3. Kontroler (korisnika nema): `.venv\Scripts\python.exe scripts\world_probe.py
   --front-only` → `FRONT: ok`; odmah zatim `.venv\Scripts\python.exe src\sims_bot.py`
   → u konzoli „Ruke: ukljucene…". Ako je igra pauzirana, bot je ne pušta (LUMI ne igra
   dok igra stoji): korisnik je pre odlaska ostavi da teče, ili se proba radi uz
   korisnika.
4. Šta se proverava:
   - **a. Jedna radnja** (uz korisnika, ne dira miš): kad LUMI izabere npr. „Have a
     Quick Meal" — kamera ode na frižider, kursor ode na njega, klik, meni, kursor
     ~1 s pored stavke, klik; Sim krene. Konzola bota: `-> <tekst>: rukama`; log moda:
     `Ruke: ... - u redu od igraca`.
   - **b. Podmeni**: radnja sa kategorijom (npr. uzina iz podmenija, „More Choices"
     kod predmeta sa mnogo radnji) — dva klika u meniju.
   - **c. Promašaj**: kad prvi klik pogodi drugi predmet — Esc, drugi pokušaj malo
     pomereno; dva promašaja → `-> <tekst>: mod (<razlog>)` i slika
     `logs\hands\bot-*\<grupa>-<i>.png`.
   - **d. Igrač**: pomeri miš dok kursor radi → `Ruke stoje: igrac koristi mis`, radnju
     odmah ubaci mod; posle 10 s mira ruke nastavljaju.
   - **e. Prozor posle klika**: ako stavka otvori prozor, posle klika preuzima tok
     prozora (LUMI-ina rečenica, klik u prozoru); radnja se ne broji kao promašaj.
   - **f. Opasnost**: glad ispod 10 → radnja ide rukama najviše 8 s, inače mod; požar
     → mod odmah, bez kursora.
   - **g. Igra**: 15–20 min običnog igranja (može i kontroler bez korisnika, korak 3).
5. Šta kontroler čita posle (bez gledanja ekrana): konzola bota — zbir svih redova
   `Radnje: N rukama, M mod` (cilj ≥ 9/10); log moda — `Ruke: grupa ... - N rukama,
   M mod` i razlozi `mod ubacio sam (...)`; `logs\hands\bot-*\*.json` — razlozi
   promašaja; `cache\hands_world.json` — naučeni pomaci po vrsti predmeta,
   `hover`, `esc_opens_menu`, `settle.max`. Nijednom u logu moda ne sme da piše da je
   izvršena stavka koja nije LUMI-ina (čuvar: `select ... ignored` je dozvoljen, to
   je odbijen pogrešan klik).
6. Gotovo kad: a–f se vide kako je opisano, g daje ≥ 9/10 rukama i nijednu igru
   koja stoji zbog ruku. Tek posle potvrde korisnika kontroler pravi završni commit
   i upisuje mere u `docs/sims-plan.md` (push po dogovoru sa korisnikom).

## Otvorena pitanja

1. Požar: mod ubacuje odmah, bez kursora; ivica (glad/WC/energija) čeka ruke najviše
   8 s — *odluka planera* (zahtev je „ne duže od 15 s").
2. Radnja sa `interrupt` (prekini TV): ruke je stave u red, a zabavu i dalje
   zaustavlja mod posle potvrde; klik na X je R2.4 — *odluka planera*.
3. Meta na drugom spratu: odmah mod, bez drugog pokušaja; menjanje sprata tasterima
   ne ulazi u R2.2 — *odluka planera*.
4. Socijalne radnje na drugom Simu ne ulaze u spisak radnji (R2.4); kod ih podržava
   kad se pojave — *odluka planera*.
5. Pomaci se pamte po tačnom tipu predmeta, uz zbirni „podrazumevani" za nepoznate
   tipove — *odluka planera*; posle R2.1 početni `DEFAULT_DY` se može zameniti
   izmerenim.
6. Bot ne pušta pauziranu igru (kao danas): proba bez korisnika traži igru koja teče
   — *odluka planera*.
