# Dan C — Društveni život kod kuće (i lakši ciljevi) — plan izrade

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** LUMI-in Sim se druži kod kuće kao pravi igrač: otvara vrata gostima, odgovara kad ga neko zapriča, priča sa ukućaninom, gostima i prolaznicima, koristi telefon, ispraća goste, živi uz ukućanina bez glupih situacija i ima 1–2 cilja iz aspiracije i želja igre. Svaka društvena situacija je unos u katalogu, a izveštaj pokrivenosti i dalje pokazuje 0 nepoznatih.

**Architecture:** Mod uz stanje šalje `people` (Simovi na placu i ispred kuće, sa odnosom prema našem Simu) i `talk` (s kim naš Sim sada priča i šta mu drugi rade). `OptionScan` pregleda i Simove: društvene radnje igre (mikseri iz `potential_pie_menu_sub_interactions_gen`, isto kao meni igre) sa kategorijom, radnje na sopstvenom Simu i radnje telefona. Uz radnje predmeta ide ko ih koristi (`used_by`), soba (`room`) i čiji je krevet (`bed_owner`). U botu nov modul `social.py` drži čiste funkcije (ko je gost, ko je na vratima, vrsta društvene radnje, sužavanje spiska po osobi, pravila za ukućanina). `LumiLead` pre kućnog reda prolazi `situations.FIRST_ORDER` (vrata, razgovor, ispraćaj), a dok je gost u kući preskače tačke 3–12. Ciljevi se čuvaju u `cache/lumi_life.json` kroz `memory.py`.

**Tech Stack:** Python 3.15 (`.venv`, bot), Python 3.7 (mod i testovi moda uz `tests/sims/fake_game.py`), postojeći `OptionScan`, `LumiLead`, `WindowLead`, `PieClicker` (`hands/pie.py`) i katalog `situations.py`.

**Spec:** `docs/superpowers/specs/2026-11-23-probni-strim-design.md` (odeljci „C — Društveni život kod kuće“, „C2 — Ciljevi, lakša verzija“, „Kućni red“ sa pravilima protiv glupih situacija i životom sa odraslim ukućaninom).

## Odluke za potvrdu pre izrade

Specifikacija ih ne zaključava. Ovo su moji predlozi; izvođač radi po njima dok korisnik ne kaže drugačije.

1. **Telefon u danu C ide preko moda.** Ruke danas ne znaju da kliknu ikonicu telefona (nema natpisa za oči, a mod ne javlja njen položaj). Radnju telefona ubacuje mod, a u logu stoji `"by": "mod-phone"`, da se ne meša sa merom ≥ 9/10 rukama. Prozori koje telefon otvori (izbor Sima, usluge) idu rukama kroz postojeći `WindowLead`. Ruke za ikonicu telefona idu u dan D, ako ostane vremena.
2. **Društvo na ivici:** kad je Social ispod `SOCIAL_EDGE_BELOW = 10`, LUMI dobija prinudan potez sa društvenim radnjama. *(procena)*
3. **Zle i nestašne radnje prema ukućaninu** su na spisku samo u svakom trećem slobodnom potezu (`MEAN_HOUSEMATE_EVERY = 3`), a nikad kad je prijateljstvo ispod 0. Prema drugima su uvek na spisku, a persona ih drži povremenim. *(procena)*
4. **Ispraćaj gosta** je prinudan samo od 0 do 6h. Od 22h, kad škola počinje za manje od 2 h ili kad Simu padne potreba ispod poda, LUMI dobija neprinudan potez sa radnjama za ispraćaj. *(procena)*

## Global Constraints

- **Kućni red se ne menja:** 0 sigurnosna mreža (`guard`) → 1 gost na vratima → 2 neko započne razgovor → 3 skuvano jelo → 4 započeta popravka → 5 pokvareno → 6 nepoznato → 7 započeto čišćenje → 8 tanjir od jela → 9 prljavo posuđe → 10 prljavo i smeće → 11 bare → 12 domaći → 13 krevet od 23h → 14 slobodan izbor. Tačke 1 i 2 važe i kad je potreba ispod poda. Sigurnosna mreža je uvek ispred njih.
- Stari testovi reda u `tests/sims/test_sims_lead.py` prolaze **bez izmene**. Jedina dozvoljena izmena su dve provere iz dana B koje porede ceo `HOUSE_ORDER` (`test_sims_situations.py` „red iz specifikacije“ i `test_sims_lead.py` „ceo kucni red iz kataloga“): na početak im se dodaju `"door", "talk"`, kako stoji u tabeli specifikacije.
- **Razgovor koji traje se ne prekida zbog kućnog posla.** **Dok je gost u kući** (Sim van domaćinstva, na placu, nije služba), tačke 3–12 čekaju. Ukućanin nije gost.
- **Ukućaninom bot nikad ne upravlja.** Radnje se zadaju samo našem Simu, a mod nikad ne zove `push_*` za drugog Sima.
- **LUMI odlučuje.** Pravila samo sužavaju spisak, dodaju napomenu ili postaju prinudna tamo gde to specifikacija kaže. Nova pravila ne idu iznad kućnog reda.
- Izlasci van kuće su van obima: radnje i pozivi koji vode van placa se blokiraju sa razlogom ili odbijaju u prozoru.
- Nova društvena situacija = **jedan nov unos** u `situations.CATALOG` (i metoda u `_finders` samo kad unos ima svoje stanje).
- **Bez posebnih proba:** mod samo čita, u delovima od ~15 ms kao `OptionScan`.
- Testovi su u `tests/sims/`, u stilu `check(label, got, want)`. Nov test fajl se upisuje u `BOT_TESTS` ili `MOD_TESTS` u `tests/sims/run_all.py`. Nikad pravi API, pravi miš ni prava igra. Svi testovi: `.venv\Scripts\python.exe tests\sims\run_all.py` (poznato padaju samo `m2` i `m3`).
- Trošak igre ostaje ~$0,5/h: spisak za LUMI ostaje do `MAX_OPTIONS_SHOWN = 80`, a društvene radnje se sužavaju po osobi (zadatak 4).
- **Commit tek posle potvrde u igri.** Zadaci se ne commituju pojedinačno. Posle probe agent pročita logove, javi šta pokazuju i šta je samo testirano, pa pita „Da li da commitujem?“. Commit ide kao `dule63 <134781227+dule63@users.noreply.github.com>` uz `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`, pa odmah push na `origin/probni-strim`. Pre toga ide provera `git check-ignore -q .env`.
- Jedan završni pregled koda za celu granu (odluka korisnika). Agent ne pokreće EA app ni Sims.
- Ako dan kasni, zadatak 10 (ciljevi) prelazi na 30.11. (odluka iz specifikacije). Zadaci 1–9 i 11 su obavezni za 27.11.

## Review Focus

1. **Služba na placu nije gost** (sobarica, majstor, poštar, dostava, vatrogasci). Kad bi se brojala kao gost, kućni poslovi bi stali dok je majstor tu. → test u zadatku 4.
2. **Ukućanin stalno započinje razgovor.** Kuća ne sme da stoji: posle trećeg puta u istom satu igre odgovor je kratak (oproštaj prvi na spisku, potez nije prinudan), a posle 4 razmene uz kućni posao koji čeka dolazi prinudan oproštaj. → testovi u zadatku 5.
3. **Poziv za izlazak ili žurku van kuće, a LUMI izabere „da“.** Sim bi otišao sa placa. Rezerva zamenjuje izbor odbijanjem i to piše u log. → test u zadatku 7.
4. **Dva Sima sa po 40 društvenih radnji izguraju kuću sa spiska** (granica 80). Popravka ili tanjir nestanu sa spiska slobodnog poteza. → test u zadatku 4 (`tidy_social`) i u zadatku 5.
5. **Gost ostane do 2 ujutru, a Sim ima školu.** Ispraćaj postaje prinudan noću i ponavlja se tek posle 60 min igre, ne na svakom stanju. → test u zadatku 5.

---

### Task 1: Mod — ljudi na placu i razgovor (`people`, `talk`)

**Izvori u igri** (proveriti sa `py -3.7 sims_mod\tools\game_code.py show ...` pre pisanja):
- Simovi: `services.sim_info_manager().instanced_sims_gen()`.
- Odnos: `sim_info.relationship_tracker.get_relationship_score(target_id, track)` za prijateljstvo i romansu (track iz `RelationshipTrackTuning`) i `get_all_bits(target_id)` za oznake (Friend, Crush…).
- Grupa razgovora: `sim.get_main_group()` i njeni članovi.
- Krevet: `household.object_preference_tracker.get_restricted_object(sim_id, ObjectPreferenceTag.BED, ...)`.
- Soba: `build_buy.get_room_id(zone_id, position, level)`.
- Služba: imena situacija iz `services.get_zone_situation_manager().get_situations_sim_is_in(sim)`.

**Files:**
- Create: `sims_mod/lumi_sims/people.py`
- Modify: `sims_mod/lumi_sims/snapshot.py` (`build()` dodaje `people`, `talk`; `FEATURES` dobija `"people"`)
- Modify: `tests/sims/fake_game.py` (`FakePerson`, umesto jednog `OtherSim`)
- Test: `tests/sims/test_sims_people.py` (nov; upisati `"people"` u `MOD_TESTS`)

**Interfaces:**
- Produces: `people.people(sim_info) -> list[dict]`, jedan red po drugom Simu na placu ili unutar `game_api.SEARCH_RADIUS`:
  `{"id": "901", "name": "David Rogers", "household": bool, "age": "TEEN"|"YOUNGADULT"|"ADULT"|"ELDER"|..., "here": "house"|"lot"|"street", "distance": float, "doing": str|None, "asleep": bool, "room": int|None, "at_door": bool, "service": bool, "with_us": bool, "friendship": float, "romance": float, "bits": [str], "trouble": ["hunger"|"energy"|"bladder"|"fire"|"sick"], "bed": "<obj id>"|None}`.
  - `here`: `"house"` u sobi kuće (`room` nije `None`/0), `"lot"` na placu van kuće, `"street"` van placa (trotoar).
  - `at_door`: nije iz domaćinstva i trenutna radnja ima reč `doorbell`, `knock` ili `ring`, ili je u situaciji posete koja čeka na ulaznim vratima.
  - `service`: neka od njegovih situacija ima u imenu `service`, `maid`, `repair`, `mail`, `delivery`, `firefight`, `police`, `butler`, `nanny` ili `gardener`.
  - `trouble` za druge Simove koristi iste ivice kao naš (`EDGE_BELOW` iz bota: glad < 10, WC < 20, energija < 5): `"fire"` kad gori, `"sick"` kad ima buff sa rečju `Sick` ili `Illness`.
- Produces: `people.talk(sim_info) -> dict` oblika `{"with": [ids u istoj grupi], "incoming": [{"from": id, "action": ime miksera, "category": "<guid64 kategorije>"|None}]}`. `incoming` su mikseri drugih Simova čija je meta naš Sim (radnje u njihovom `si_state` i redu).
- Produces: `people.categories(keys) -> dict` (isto što i `game_api._menu_categories`, uz ponovnu upotrebu te funkcije). Stanje dobija `"categories": {...}` za sve kategorije iz `options` i `talk`.
- Produces: `people.room_of(obj) -> int | None`, `people.bed_owners() -> dict[str, str]` (id kreveta → id Sima).

- [ ] **Step 1: Napiši testove koji padaju** (lažna igra: David iz domaćinstva u kuhinji, Mia gošća na vratima, sobarica na placu, prolaznik na ulici, David priča sa našim Simom i radi mu „Hug“)

```python
check("svi ljudi, bez naseg Sima", sorted(p["name"] for p in rows), ["David Rogers", "Maid Jones", "Mia Moon", "Walker Lee"])
check("ukucanin", by_name["David Rogers"]["household"], True)
check("gost na vratima", (by_name["Mia Moon"]["at_door"], by_name["Mia Moon"]["household"]), (True, False))
check("sobarica je sluzba", by_name["Maid Jones"]["service"], True)
check("prolaznik je na ulici", by_name["Walker Lee"]["here"], "street")
check("odnos", (by_name["David Rogers"]["friendship"], by_name["David Rogers"]["bits"]), (35.0, ["Friend"]))
check("David je u razgovoru sa nama", people.talk(SIM_INFO)["with"], ["901"])
check("David nam radi zagrljaj", [i["action"] for i in people.talk(SIM_INFO)["incoming"]], ["mixer social Hug targeted Friendly MiddleScore"])
check("Davidov krevet", by_name["David Rogers"]["bed"], str(TWIN_BED_ID))
check("pukne odnos: ostala polja stizu", broken_relationship_row()["name"], "David Rogers")
check("stanje ima people i talk", {"people", "talk", "categories"} <= set(snapshot.build()), True)
```
- [ ] **Step 2: Pokreni i proveri da pada**
Run: `.venv\Scripts\python.exe tests\sims\run_all.py people`
Expected: `people PADA` (modul ne postoji).
- [ ] **Step 3: Implementiraj `people.py` i polja u `snapshot.build()`.** Svako polje reda se čita u svom `try`, pa greška jednog ne briše red (kao `_field`).
- [ ] **Step 4: Testovi prolaze**
Run: `.venv\Scripts\python.exe tests\sims\run_all.py people life scan`
Expected: sve `prolazi`.

---

### Task 2: Mod — radnje na Simovima, na sopstvenom Simu i na telefonu

**Izvor u igri:** `ChoiceMenu.add_potential_aops` (u `interactions/choices.pyc`) za svaku radnju zove `affordance.potential_pie_menu_sub_interactions_gen(target, context, ...)`. Tako meni igre dobija miksere (Friendly → Chat…), i to i od društvenih radnji koje same nisu `allow_user_directed`. Mod radi isto. Kategorija miksera je `affordance.get_pie_menu_category(...)` (ili `category`), pa ide `guid64` kao u meni-događaju.

**Files:**
- Modify: `sims_mod/lumi_sims/game_api.py` (`_nearby_objects`, `OptionScan._scan`, `_scan_affordance`, nov `_scan_person`, `_scan_self`, `_scan_phone`, `PHONE_PICKERS_ALLOWED`, `CoverageScan._run`)
- Modify: `sims_mod/lumi_sims/ticker.py` (radnja telefona: `by = "mod-phone"`, bez naloga rukama)
- Modify: `tests/sims/fake_game.py` (društvena radnja sa `potential_pie_menu_sub_interactions_gen`, telefon `potential_phone_interactions`)
- Test: `tests/sims/test_sims_scan.py`, `tests/sims/test_sims_coverage.py` (dopuna)

**Interfaces:**
- Produces: nova polja reda u `options`:
  - `"target": "other"|"self"`, za radnje na Simu. Radnja telefona ima `"source": "phone"`, kao u izveštaju.
  - `"person": "<id Sima>"` za `target == "other"`.
  - `"category": "<guid64>"|None` za miksere.
  - `"used_by": [id Sima]` na predmetu koji drugi Sim sada koristi (`obj.get_users()` bez našeg Sima).
  - `"room": int|None` (`people.room_of`).
  - `"bed_owner": "<id Sima>"|None`, samo za krevete (`people.bed_owners()`).
- Produces: `MAX_SOCIALS_PER_PERSON = 40` (najviše miksera po Simu u listi; kategorije ravnomerno, ne prvih 40). Drugi Simovi se pregledaju **svaki posebno** (ne važi `seen_types`), ne broje se u `MAX_OBJECTS` i idu posle predmeta u neobičnom stanju, a pre okoline.
- Produces: `PHONE_PICKERS_ALLOWED = ("phone_Picker_Chat", "phone_Picker_Text", "phone_Picker_Invite_Over", "phone_Picker_PrankCall", "phone_PickServices_Start_Services")`. Te radnje prolaze uprkos `"picker window"`, jer prozor rešava `WindowLead`. Tačna imena (sa `_`) izvođač proverava u `lumi_coverage.json`.
- Produces: `CoverageScan` u `"sims"` beleži i miksere sa `"category"` (izveštaj pokrivenosti ih broji u `druzenje`).
- Consumes: `people.room_of`, `people.bed_owners`, `people.categories` (zadatak 1).

- [ ] **Step 1: Napiši testove koji padaju**

```python
check("mikser na Davidu je na spisku", any(o["action"].startswith("mixer social Chat") and o["person"] == "901" for o in opts), True)
check("mikser ima kategoriju", next(o for o in opts if o["action"].startswith("mixer social Chat"))["category"], str(FRIENDLY_GUID))
check("drustvena radnja bez allow_user_directed daje miksere, a sama nije na spisku", any(o["action"] == "social Friendly Super" for o in opts), False)
check("radnja na sebi", any(o["target"] == "self" and o["action"] == "sim Daydream" for o in opts), True)
check("domaci na sebi (iz inventara, bez ekrana inventara)", any(o["target"] == "self" and "homework" in o["action"].lower() for o in opts), True)
check("telefon: Chat (prozor za izbor) je na spisku", any(o.get("source") == "phone" and "Picker Chat" in o["action"] for o in opts), True)
check("telefon: Vacation picker nije", any("Vacation" in o["action"] for o in opts), False)
check("dva Sima iste klase: oba pregledana", {o["person"] for o in opts if o.get("target") == "other"}, {"901", "902"})
check("najvise 40 miksera po Simu", max(Counter(o["person"] for o in opts if o.get("target") == "other").values()) <= 40, True)
check("tus koji koristi David", next(o for o in opts if o["object"].startswith("Shower"))["used_by"], ["901"])
check("Davidov krevet", next(o for o in opts if o["object"].startswith("bedTwin"))["bed_owner"], "901")
check("predmet u neobicnom stanju se pregleda pre Simova", first_object_kind(opts), "stove")
check("korak ne prelazi 15 ms (uz rezervu)", scan_stats["max_step_ms"] <= 30, True)
```
- [ ] **Step 2: Pokreni i proveri da pada**
Run: `.venv\Scripts\python.exe tests\sims\run_all.py scan coverage`
Expected: `PADA` na novim proverama.
- [ ] **Step 3: Implementiraj.** `_scan_affordance` za mikser pravi id `"<sim id>:<guid super radnje>:<index>"`, a par (AOP miksera) ide u `self.pairs` kao i stavke podmenija. Zato `push_action` i `want_menu_item` rade bez izmene. Kad je u `ticker.py` meta radnje telefon, ruke se preskaču i mod zadaje radnju (odluka 1).
- [ ] **Step 4: Testovi prolaze**
Run: `.venv\Scripts\python.exe tests\sims\run_all.py scan coverage clicks world life people`
Expected: sve `prolazi`.

---

### Task 3: Katalog — društvo, telefon i blokade

**Files:**
- Modify: `src/simsbot/situations.py`
- Test: `tests/sims/test_sims_situations.py` (dopuna; dve stare provere celog reda dobijaju `"door", "talk"` na početak)

**Interfaces:**
- Produces: unosi u `CATALOG`:
  - `Situation("door", "druzenje", 1, solves=is_greeting, why="Someone is at the door: {person}.", note=DOOR_NOTE)`, gde `handled_by` postaje `"duty"`.
  - `Situation("talk", "druzenje", 2, why="{person} started talking to {name}.", note=TALK_NOTE)`.
  - `Situation("guest-leave", "druzenje", why="It is getting late and {person} is still here.", note=GUEST_LEAVE_NOTE, solves=is_goodbye)`.
  - `Situation("passerby", "druzenje", handled_by="event")`, `Situation("social", "druzenje", solves=is_social_need, handled_by="guard", note=SOCIAL_NOTE)` (umesto `"later"`).
  - `Situation("phone-call", "telefon", handled_by="window")`, `Situation("outing", "telefon", handled_by="window", note=OUTING_NOTE)`.
- Produces: `FIRST_ORDER = ("door", "talk", "guest-leave")`. `HOUSE_ORDER` ostaje izračunat po `rank` i sada počinje sa `"door", "talk"`.
- Produces: `is_greeting(option)`: radnja na Simu (`target == "other"`) sa rečima iz `{"greet", "welcome", "invite", "answer", "door", "goaway"}`. Unutra je i „Go Away“, jer LUMI sme i da ne pusti gosta.
- Produces: `is_goodbye(option)`: reči iz `{"goodbye", "leave", "goaway"}` ili `ask toLeaveLot`.
- Produces: `is_social_need(option)`: `target == "other"` ili radnja telefona iz `PHONE_SOCIAL = ("picker chat", "picker text", "picker invite over")`.
- Produces: `is_phone_service(option)`: `phone PickServices Start Services`. `safe_exits` je broji kao majstora za pokvaren predmet bez drugog izlaza (dopuna dana B: „majstor preko telefona“).
- Produces: `bills` dobija `solves = is_bills or "phone PayBills"`. `fire` prepoznaje `fire ExtinguishSim` (`rules.fire_action_kind` vraća `"extinguish"`).
- Produces: dopuna `BLOCKED_PARTS`, svaki sa razlogom:
  - telefon van obima: `takepto`, `playhooky`, `quitcareer`, `retire`, `joincareer`, `moveout`, `splithousehold`, `customcareer`, `burnmoney`, `donate`, `cancelmaid`, `cancelrepair`, `cancelgardener`, `cancelnanny`, `freelancer`, `liveevents`, `planevent`, `callovereventnpc`, `askondate`, `joinvacation`, `lifestyleremoval`, `noblecareer`, `hireagent`, `negotiatewithagent`, `startadoption`, `chatdepression`;
  - Sim: `callovertogether`, `addcaregiver`, `removecaregiver`, `dishcollectionfromsim`, `sitonground` (ne blokira se, ide u `zabava`) i `getouttarget`.
  Tačan spisak izvođač proverava u izveštaju (zadatak 11).
- Produces: `area_of` za mikser vraća `"druzenje"`, a za radnju na sebi radi po rečima kao za predmete.

- [ ] **Step 1: Napiši testove koji padaju**

```python
check("red iz specifikacije", situations.HOUSE_ORDER, ("door", "talk", "meal-eat", "task-repair", "repair", "unknown", "task", "meal-clean", "dishes", "cleaning", "puddles", "homework", "bed"))
check("prvo vrata, razgovor, ispracaj", situations.FIRST_ORDER, ("door", "talk", "guest-leave"))
check("pozdrav na vratima", situations.is_greeting(GREET_MIA), True)
check("odlazak je ispracaj", situations.is_goodbye(ASK_TO_LEAVE), True)
check("telefon: chat je za drustvo", situations.is_social_need(PHONE_CHAT), True)
check("telefon: godisnji odmor blokiran", situations.blocked_reason(PHONE_TAKE_PTO) is not None, True)
check("telefon: izlazak blokiran", situations.blocked_reason(PHONE_ASK_ON_DATE) is not None, True)
check("pokvaren TV bez izlaza: telefon-majstor je izlaz", ids(situations.safe_exits([FIX_TV, PHONE_SERVICES], {"Handiness": 1})[0]), [PHONE_SERVICES["id"]])
check("racuni preko telefona", situations.situation("bills").solves(PHONE_PAY_BILLS), True)
check("gasenje Sima je pozar", rules.fire_action_kind(EXTINGUISH_DAVID), "extinguish")
check("mikser je druzenje", situations.area_of(CHAT_DAVID), "druzenje")
```
- [ ] **Step 2: Pokreni i proveri da pada**
Run: `.venv\Scripts\python.exe tests\sims\run_all.py situations rules`
Expected: `PADA` na novim proverama.
- [ ] **Step 3: Implementiraj.** Tekstovi napomena (engleski, kratko):
  - `DOOR_NOTE`: „Someone is at the door. Greet them; you decide whether to let them in or send them away.“
  - `TALK_NOTE`: „Answer them: keep talking, or excuse yourself politely.“
  - `GUEST_LEAVE_NOTE`: „It is time for the guest to go home: say goodbye in a nice way.“
  - `SOCIAL_NOTE`: „Social is low: pick who to spend time with (housemate, a call or text to a friend, inviting someone over, someone walking past).“
  - `OUTING_NOTE`: „Going out is not possible on this stream: say no politely.“
- [ ] **Step 4: Testovi prolaze**
Run: `.venv\Scripts\python.exe tests\sims\run_all.py situations rules lead turns`
Expected: sve `prolazi` (u `lead` samo dopunjena provera celog reda).

---

### Task 4: `social.py` — čiste funkcije za ljude i društvene radnje

**Files:**
- Create: `src/simsbot/social.py`
- Test: `tests/sims/test_sims_social.py` (nov; upisati `"social"` u `BOT_TESTS`)

**Interfaces:**
- Produces:
  ```python
  def guests(state: dict) -> list[dict]          # people: not household, not service, here in ("house", "lot")
  def at_door(state: dict) -> list[dict]         # people: at_door and not household
  def passersby(state: dict) -> list[dict]       # people: here == "street", not household, not service
  def person(state: dict, pid: str) -> dict | None
  def kind_of(option: dict, state: dict, strings) -> str | None   # top-level category name in lower case: "friendly", "funny", "romance", "mean", "mischief", ... (from state["categories"] chain); None if not a mixer
  def tidy_social(options: list[dict], state: dict, strings, per_person: int = SOCIAL_PER_PERSON, turn: int = 0) -> list[dict]
  def housemate_filter(options: list[dict], state: dict, strings, free_turn: int) -> tuple[list[dict], list[str]]   # (spisak, napomene)
  ```
- Produces: `MEAN_HOUSEMATE_EVERY = 3` (odluka 3), `LOUD_WORDS = {"tv", "television", "stereo", "radio", "guitar", "piano", "violin", "instrument", "dance", "videogame", "console"}`, `QUIET_FROM_HOUR = 22`, `QUIET_TO_HOUR = 7`.
- Produces: `SOCIAL_PER_PERSON = 8`, `SOCIAL_SHARE = {"friendly": 3, "funny": 2, "romance": 1, "mean": 1, "mischief": 1}`. Ostale kategorije pune prazna mesta. Izbor unutar kategorije se okreće sa `turn` (deterministički), da LUMI ne vidi uvek iste miksere. Radnje koje nisu mikseri (Greet, Ask to Leave, radnje na sebi, telefon) uvek ostaju.
- Produces: `housemate_filter` skida:
  - radnje na predmetu sa `used_by` (zauzet; „isti posao se ne radi dvaput“);
  - krevete sa `bed_owner` drugog Sima;
  - glasne radnje (`is_loud`: TV, stereo, radio, instrument, ples, konzola) u sobi gde ukućanin spava, od 22 do 7h;
  - romansu kad su starosti tinejdžer i odrasli/stariji;
  - zle i nestašne radnje prema Simu sa prijateljstvom < 0, a prema ukućaninu i van svakog `MEAN_HOUSEMATE_EVERY`-og slobodnog poteza.

  Za svako skidanje vraća jednu napomenu, npr. „The shower is in use by David; do something else and come back.“
- Consumes: `state["people"]`, `state["categories"]`, polja radnji iz zadatka 2; `strings.loc_text`.

- [ ] **Step 1: Napiši testove koji padaju**

```python
check("sobarica nije gost", [p["name"] for p in social.guests(state(people=[MAID, DAVID]))], [])
check("gosca u kuci je gost", [p["name"] for p in social.guests(state(people=[MIA_INSIDE, DAVID]))], ["Mia Moon"])
check("ukucanin nikad nije gost", social.guests(state(people=[DAVID])), [])
check("prolaznik", [p["name"] for p in social.passersby(state(people=[WALKER]))], ["Walker Lee"])
check("vrsta miksera", social.kind_of(HUG_DAVID, STATE_CATS, STRINGS), "friendly")
check("najvise 8 po osobi", len([o for o in social.tidy_social(MIXERS_80, STATE_CATS, STRINGS) if o.get("person") == "901"]), 8)
check("kucni posao ostaje uz 80 miksera", REPAIR_STOVE in social.tidy_social(MIXERS_80 + [REPAIR_STOVE], STATE_CATS, STRINGS), True)
check("raspodela po kategorijama", Counter(social.kind_of(o, STATE_CATS, STRINGS) for o in social.tidy_social(MIXERS_80, STATE_CATS, STRINGS) if o.get("person") == "901")["friendly"], 3)
check("drugi potez, drugi mikseri", ids(social.tidy_social(MIXERS_80, STATE_CATS, STRINGS, turn=0)) != ids(social.tidy_social(MIXERS_80, STATE_CATS, STRINGS, turn=1)), True)
check("zauzet tus ispada, uz napomenu", social.housemate_filter([SHOWER_USED, TV], STATE_CATS, STRINGS, 1), ([TV], ["The shower is in use by David; do something else and come back."]))
check("tudji krevet ispada", ids(social.housemate_filter([BED_DAVID, BED_FREE], STATE_CATS, STRINGS, 1)[0]), [BED_FREE["id"]])
check("TV nocu dok David spava u istoj sobi", ids(social.housemate_filter([TV_SAME_ROOM, BOOK], night_state_david_asleep(), STRINGS, 1)[0]), [BOOK["id"]])
check("TV nocu u drugoj sobi ostaje", TV_OTHER_ROOM in social.housemate_filter([TV_OTHER_ROOM], night_state_david_asleep(), STRINGS, 1)[0], True)
check("zlo prema ukucaninu samo svaki treci", [MEAN_DAVID in social.housemate_filter([MEAN_DAVID], STATE_CATS, STRINGS, t)[0] for t in (1, 2, 3)], [False, False, True])
check("zlo nikad kad je odnos los", MEAN_ENEMY in social.housemate_filter([MEAN_ENEMY], STATE_CATS, STRINGS, 3)[0], False)
check("romansa tinejdzer-odrasli ispada", social.housemate_filter([FLIRT_DAVID], STATE_CATS, STRINGS, 3)[0], [])
```
- [ ] **Step 2: Pokreni i proveri da pada**
Run: `.venv\Scripts\python.exe tests\sims\run_all.py social`
Expected: `social PADA` (modul ne postoji).
- [ ] **Step 3: Implementiraj `social.py`.**
- [ ] **Step 4: Testovi prolaze**
Run: `.venv\Scripts\python.exe tests\sims\run_all.py social situations`
Expected: sve `prolazi`.

---

### Task 5: `LumiLead` — vrata, razgovor, gost, ispraćaj, prolaznik, Social

**Files:**
- Modify: `src/simsbot/lead.py` (`_moment`, `_duty`, `_finders`, `_notice`, `_mark`, `_need_notes`, `LumiLead.__init__`)
- Test: `tests/sims/test_sims_lead.py` (samo dopuna na kraju)

**Interfaces:**
- Consumes: `social.*` (zadatak 4), `situations.FIRST_ORDER` i nove unose (zadatak 3).
- Produces: `LumiLead._duty(shown, name, minutes, state=None, keys=None)`. `keys=None` znači `HOUSE_ORDER` kao do sada. `_moment` zove:
  1. `_duty(..., keys=FIRST_ORDER)` posle `guard` i pre provere `low`/započetog posla, kad je Sim `idle`, `can_switch` ili radi posao iz `TASK_WORDS`;
  2. `_duty(..., keys=HOUSE_ORDER bez "door", "talk")`, ali bez ključeva sa `rank` 3–12 dok `social.guests(state)` nije prazno.
- Produces: nove metode `_finders`: `"door"`, `"talk"`, `"guest-leave"`.
  - **`door`:** za svaku osobu iz `social.at_door` vraća radnje `is_greeting` na njoj. Ključ je `"door:<id>:<dan>"`, potez je prinudan, a `interrupt=True` važi samo kad Sim radi posao (ne jelo, WC ni tuš: `is_interruptible`).
  - **`talk`:** osoba je u `talk.with`, a LUMI je nije sama zapričala. Poslednji LUMI-in potez nije imao radnju sa `person == id`, ili je osoba u `talk.incoming`. Spisak čine `tidy_social` radnje na njoj, plus `is_goodbye`. Ključ je `"talk:<id>:<sat igre>"`. Kad Sim jede (`doing` ima `eat`/`consume`), na spisku su samo mikseri, potez nema `interrupt` i napomena je „Answer while sitting; keep eating.“. Posle `TALK_SHORT_AFTER = 3` puta u istom satu igre od iste osobe potez nije prinudan, oproštaj ide prvi, a napomena je „Answer briefly.“
  - **`guest-leave`:** postoji gost i (sat ≥ 22 ili < 6, ili škola za < 120 min, ili neka telesna potreba ispod poda). Radnje su `is_goodbye` na gostu. Potez je prinudan samo od 0 do 6h. Ključ je `"guest-leave:<id>"`, a ponovo se pita tek posle `GUEST_LEAVE_REPEAT_GAME_MINUTES = 60`.
- Produces: **razgovor koji traje:** kad `talk.with` nije prazno, a Sim između dva miksera nema svoj mikser u redu, dolazi `Moment("talk")` (kind `"talk"`, nije prinudan) sa `tidy_social` radnjama na sagovornicima. Dok traje, `_duty` za tačke 3–12 se ne pita. Ako bi neka od njih važila, LUMI dobija napomenu „A chore is waiting: wrap up the conversation in a few exchanges.“ Posle `TALK_WRAP_EXCHANGES = 4` takvih poteza sa ukućaninom potez postaje prinudan, sa `is_goodbye` radnjama ili jednom „završnom“ druželjubivom radnjom kad oproštaja nema (`self.talk_turns`).
- Produces: **događaji** (u `self.happened`, svaki jednom):
  - „{person} is walking past the house.“ (prolaznik, jednom po osobi dnevno);
  - „{person} was {kind} to {name}.“ za `talk.incoming` sa vrstom `mean`, `romance` ili `mischief` (jednom po osobi i vrsti na sat igre);
  - „{name} and {person} are now {bit}.“ kad se u `people[].bits` pojavi nova oznaka;
  - „{person} is {trouble}.“ kad se `people[].trouble` pojavi.
- Produces: **gost u kući:** slobodan potez dobija napomenu „A guest is here: spend time with them, offer food or a drink if the game has it; chores wait until they leave.“
- Produces: **Social:** `"social"` ulazi u `NOTED_NEEDS` (napomena `SOCIAL_NOTE` ispod `LOW_BELOW`). Ispod `SOCIAL_EDGE_BELOW = 10` dolazi `Moment("need", ..., must=True)` sa `is_social_need` radnjama, ako ih ima (odluka 2).
- Produces: slobodan potez (`Moment("free")`) dobija spisak kroz `social.tidy_social(..., turn=self.free_turns)`. `self.free_turns` raste sa svakim slobodnim potezom.

- [ ] **Step 1: Napiši testove koji padaju**

```python
check("vrata pre skuvanog jela", moment_for(people=[MIA_AT_DOOR], options=[GREET_MIA, EAT_MEAL], meal_step="eat").key, "door:902:2")
check("vrata i kad je glad ispod poda", moment_for(people=[MIA_AT_DOOR], options=[GREET_MIA, FRIDGE], needs={"hunger": 25}).key, "door:902:2")
check("sigurnosna mreza ispred vrata", moment_for(people=[MIA_AT_DOOR], options=[GREET_MIA, TOILET], needs={"bladder": 3}).kind, "edge")
check("vrata ne prekidaju tus", moment_for(people=[MIA_AT_DOOR], options=[GREET_MIA], doing=["Shower TakeShower Passive"]), None)
check("razgovor: David je zapricao", moment_for(people=[DAVID_TALKING], talk={"with": ["901"], "incoming": []}, options=[CHAT_DAVID, PLATE]).key, "talk:901:17")
check("razgovor dok jede: samo mikseri, bez prekida", (lambda m: (m.interrupt, all(o.get("category") for o in m.shown)))(moment_for(people=[DAVID_TALKING], talk={"with": ["901"]}, options=[CHAT_DAVID, GOODBYE_DAVID], doing=["Food Eat Passive"])), (False, True))
check("treci put u satu: kratko, nije prinudno", (lambda m: (m.must, m.shown[0]["id"]))(third_talk_moment()), (False, GOODBYE_DAVID["id"]))
check("razgovor traje: tanjir ceka", moment_for(people=[DAVID_TALKING], talk={"with": ["901"]}, options=[CHAT_DAVID, PLATE], doing=["sim Chat"], meal_step="clean").kind, "talk")
check("posle 4 razmene uz posao: prinudan oprostaj", wrap_after_exchanges(4), (True, [GOODBYE_DAVID["id"]]))
check("gost u kuci: tanjir ceka", moment_for(people=[MIA_INSIDE], options=[PLATE, CHAT_MIA], meal_step="clean").kind, "free")
check("gost u kuci: popravka ceka", moment_for(people=[MIA_INSIDE], options=[FIX_STOVE, CHAT_MIA]).kind, "free")
check("sobarica u kuci: tanjir se radi", moment_for(people=[MAID], options=[PLATE], meal_step="clean").key, "meal-clean")
check("ispracaj u 1h je prinudan", (lambda m: (m.key, m.must))(moment_for(people=[MIA_INSIDE], options=[GOODBYE_MIA, CHAT_MIA], time=["01:00", 3])), ("guest-leave:902", True))
check("ispracaj u 22h nije prinudan", moment_for(people=[MIA_INSIDE], options=[GOODBYE_MIA, CHAT_MIA], time=["22:10", 3]).must, False)
check("ispracaj se ne pita na svakom stanju", second_moment_key(people=[MIA_INSIDE], options=[GOODBYE_MIA, CHAT_MIA], time=["01:00", 3]), "free")
check("prolaznik je dogadjaj jednom", events_after_two_states(people=[WALKER]), ["Walker Lee is walking past the house."])
check("zlo prema nama je dogadjaj", events_after_two_states(people=[DAVID_TALKING], talk={"with": ["901"], "incoming": [MEAN_FROM_DAVID]}), ["David was mean to Ervin."])
check("nov prijatelj je dogadjaj", relationship_event(["Friend"], ["Friend", "GoodFriends"]), ["Ervin and David are now GoodFriends."])
check("Social na ivici: prinudno druzenje", (lambda m: (m.kind, m.must))(moment_for(options=[CHAT_DAVID, PHONE_CHAT, TV], needs={"social": 5})), ("need", True))
check("80 miksera: popravka ostaje na slobodnom spisku", FIX_STOVE["id"] in ids(moment_for(people=[MIA_INSIDE, DAVID], options=MIXERS_80 + [FIX_STOVE]).shown), True)
```
`moment_for` dobija polja `people`, `talk`, `categories` (podrazumevano prazno), `third_talk_moment` tri puta u istom satu igre pita `talk` za Davida, `wrap_after_exchanges(n)` vraća `(must, ids)` posle `n` poteza `talk` sa tanjirom koji čeka, `events_after_two_states` vraća `self.happened` posle dva ista stanja, `relationship_event(before, after)` posle dva stanja sa tim oznakama.
- [ ] **Step 2: Pokreni i proveri da pada**
Run: `.venv\Scripts\python.exe tests\sims\run_all.py lead`
Expected: `lead PADA` samo na novim proverama.
- [ ] **Step 3: Implementiraj.**
- [ ] **Step 4: Testovi prolaze**
Run: `.venv\Scripts\python.exe tests\sims\run_all.py lead turns prompts rules situations social`
Expected: sve `prolazi`, a stari testovi reda u `lead` nisu menjani.

---

### Task 6: `LumiLead` — život sa ukućaninom

**Files:**
- Create: `src/simsbot/memory.py`
- Modify: `src/simsbot/lead.py` (`_moment` zove `social.housemate_filter` posle `guard`; `_find_bed`; hrana; jutro)
- Modify: `src/sims_bot.py` (pravi `LifeMemory(REPO_ROOT / "cache" / "lumi_life.json")` i daje ga `LumiLead`-u)
- Test: `tests/sims/test_sims_lead.py` (dopuna), `tests/sims/test_sims_social.py` (`LifeMemory`)

**Interfaces:**
- Produces: `memory.LifeMemory(path: Path)` sa `.own_bed: str | None`, `.goals: list[dict]`, `.goals_day: int | None` i `save()`. Upis ide preko `.tmp` i `os.replace`, kao `ClickMemory`. Pokvaren fajl se kopira u `.bad` i počinje se prazno.
- Produces: `LumiLead(player, clock=..., memory: LifeMemory | None = None)`. `None` znači memoriju samo u radu, pa se stari testovi ne menjaju.
- Produces, pravila po specifikaciji („Život sa odraslim ukućaninom“):
  - **Svoj krevet:** kad neki krevet ima `bed_owner` našeg Sima, samo on je u potezu `bed` (i u slobodnom spisku od 23h). Kad nijedan nije naš, krevet u kome je Sim prvi put zaspao upisuje se u `memory.own_bed` i od tada važi kao njegov, dok postoji. Tuđ krevet nikad nije na spisku. Dremka na kauču danju ostaje.
  - **Zauzet predmet / isti posao:** `housemate_filter` iz zadatka 4. Izuzetak je `guard.forced` (potreba na ivici): tada zauzet WC ili tuš ostaje, pa Sim sme da sačeka.
  - **Hrana koju je skuvao ukućanin:** kad postoji sveže jelo (`is_meal_ready` i nije `spoiled`), a glad je ispod `FOOD_HUNGER_BELOW`, kuvanje i užina skidaju se sa spiska, uz napomenu „There is fresh food David made: eat that.“
  - **Ukućanin u nevolji:** `fire` na osobi ulazi u `guard` kao požar: `Guard(shown=[fire ExtinguishSim na toj osobi] + radnje telefona za vatrogasce, forced="{person} is on fire: put them out now.")`. `hunger` daje napomenu „David is starving: cook a group meal if you can.“ `sick` i ostalo su samo događaj (zadatak 5).
  - **Jutro pred školu:** ostaje postojeća sigurnosna mreža. Zauzet tuš se preskače, a WC na ivici čeka.

- [ ] **Step 1: Napiši testove koji padaju**

```python
check("samo moj krevet", ids(moment_for(options=[BED_MINE, BED_FREE, BED_DAVID], time=["23:30", 2], needs={"energy": 60}).shown), [BED_MINE["id"]])
check("bez vlasnika: prvi krevet se pamti", remembered_bed_after_sleep(BED_FREE), BED_FREE["id"].split(":")[0])
check("zapamcen krevet vazi posle restarta", ids(moment_with_memory(own_bed="40", options=[BED_FREE_40, BED_OTHER_41], time=["23:30", 2], needs={"energy": 60}).shown), [BED_FREE_40["id"]])
check("tudji krevet nikad", BED_DAVID["id"] in ids(moment_for(options=[BED_DAVID, TV]).shown), False)
check("zauzet WC na ivici ostaje", TOILET_USED["id"] in ids(moment_for(options=[TOILET_USED], needs={"bladder": 3}).shown), True)
check("Davidovo jelo umesto kuvanja", ids(moment_for(options=[COOK_MAC, SERVE_DAVIDS_MEAL], needs={"hunger": 40}, time=["18:00", 2]).shown), [SERVE_DAVIDS_MEAL["id"]])
check("pokvareno Davidovo jelo ne", SERVE_SPOILED["id"] in ids(moment_for(options=[COOK_MAC, SERVE_SPOILED], needs={"hunger": 40}, time=["18:00", 2]).shown), False)
check("David gori: gasi ga", (lambda m: (m.kind, ids(m.shown)))(moment_for(people=[DAVID_ON_FIRE], options=[EXTINGUISH_DAVID, TV])), ("edge", [EXTINGUISH_DAVID["id"]]))
check("skola za 20 min, tus zauzet: polazak ostaje", school_moment_with_busy_shower().key, "school")
check("memorija: pokvaren fajl", LifeMemory(broken_file()).own_bed, None)
```
- [ ] **Step 2: Pokreni i proveri da pada**
Run: `.venv\Scripts\python.exe tests\sims\run_all.py lead social`
Expected: `PADA` na novim proverama.
- [ ] **Step 3: Implementiraj.**
- [ ] **Step 4: Testovi prolaze**
Run: `.venv\Scripts\python.exe tests\sims\run_all.py lead social turns rules prompts`
Expected: sve `prolazi`.

---

### Task 7: Prozori — izbor Sima, izlasci se odbijaju, porcija za više

**Files:**
- Modify: `src/simsbot/window_lead.py` (`build_window_prompt`, `fallback`, `_decide`)
- Test: `tests/sims/test_sims_popups.py` (dopuna)

**Interfaces:**
- Produces: `window_lead.is_outing(window: dict, strings) -> bool`: naslov, tekst ili izvor prozora ima nešto od `OUTING_WORDS = ("go out", "hang out", "meet up", "meet at", "party at", "date", "join them", "come over to")` ili poziv koji vodi na drugi plac.
- Produces: `window_lead.decline_choice(choices: list[Choice]) -> Choice | None`, po rečima `{"no", "decline", "not now", "later", "sorry", "can't"}`.
- Produces: kad je `is_outing`, pitanje dobija `OUTING_NOTE`. Ako LUMI izabere nešto drugo, a `decline_choice` postoji, bira se odbijanje, a u `messages` ide „izlazak odbijen (van obima)“. Ruke klikću odbijanje.
- Produces: kad u kući žive bar dva Sima (`state["household"]`), a prozor ima redove za porciju (reči `serving`, `group`, `family`, `large`, `grand`), pitanje dobija „Cook for the household (a group serving) if it is offered, so {other} eats too.“, a `fallback` bira grupnu porciju.
- Produces: prozor za izbor Sima (telefon Chat, Text, Invite Over) radi kao svaki `picker`. Redovi su imena Simova, a LUMI bira. Test samo potvrđuje da `offer()` daje imena iz `tokens`.

- [ ] **Step 1: Napiši testove koji padaju**

```python
check("poziv na izlazak je prepoznat", window_lead.is_outing(HANGOUT_INVITE, STRINGS), True)
check("obican prozor nije izlazak", window_lead.is_outing(COOK_WINDOW, STRINGS), False)
check("LUMI kaze da: ipak se odbija", decided_choice(HANGOUT_INVITE, lumi_pick="Sure"), "No thanks")
check("bez dugmeta za odbijanje: LUMI-in izbor", decided_choice(INVITE_ONLY_OK, lumi_pick="OK"), "OK")
check("porcija za vise kad je dvoje u kuci", fallback_row(SERVING_WINDOW, household=["David Rogers", "Ervin Rogers"]), "Group Serving")
check("sam u kuci: bez napomene o porciji", "group serving" in window_prompt(SERVING_WINDOW, household=["Ervin Rogers"]).lower(), False)
check("izbor Sima u telefonu", [c.text for c in window_lead.offer(SIM_PICKER_CHAT, STRINGS)], ["David Rogers", "Mia Moon"])
```
- [ ] **Step 2: Pokreni i proveri da pada**
Run: `.venv\Scripts\python.exe tests\sims\run_all.py popups`
Expected: `popups PADA` na novim proverama.
- [ ] **Step 3: Implementiraj.** Tačan naslov prozora za poziv na izlazak izvođač ne zna unapred. Prvi pravi prozor iz probe (zadatak 11) dopunjava `OUTING_WORDS` i test.
- [ ] **Step 4: Testovi prolaze**
Run: `.venv\Scripts\python.exe tests\sims\run_all.py popups turns prompts`
Expected: sve `prolazi`.

---

### Task 8: Ruke — klik na Sima, na sopstvenog Sima, kategorija pa stavka

Ruke već znaju metu `"sim"` (`SIM_LIFT` u `hands/pie.py`, kamera prati Sima u `jobs.py`). Za put kroz meni koriste `want.path` (kategorije pa stavka, `_find_wanted` u modu). Ovaj zadatak potvrđuje da to radi za miksere i za sopstvenog Sima, i popravlja samo ono što testovi pokažu.

**Files:**
- Modify (samo ako test padne): `src/simsbot/hands/jobs.py`, `src/simsbot/hands/pie.py`, `sims_mod/lumi_sims/game_api.py` (`_find_wanted`, `action_target`)
- Modify: `tests/sims/pie_fakes.py` (meni Sima: „Friendly“ → „Chat“, „More Choices“ na drugoj strani)
- Test: `tests/sims/test_sims_pie.py`, `tests/sims/test_sims_world.py` (dopuna)

**Interfaces:**
- Consumes: id miksera iz zadatka 2 i `pair` u `_OFFERED_PAIRS`.
- Produces: nema novih imena. Ponašanje: radnja na drugom Simu pravi klik na Sima, pa na kategoriju, pa na stavku. Radnja na sebi pravi klik na sopstvenog Sima. Radnja telefona ne pravi nalog rukama (odluka 1).

- [ ] **Step 1: Napiši testove koji padaju (ili prolaze odmah, pa se samo zadržavaju)**

```python
# mod (py -3.7)
check("put do miksera", game_api._find_wanted(WANT_CHAT, MENU_ITEMS_SIM, CHOICE_MENU_SIM, {})["path"], [FRIENDLY_LOC, CHAT_LOC])
check("meta radnje na sebi je nas Sim", game_api.action_target("%d:%d" % (ACTIVE_SIM_ID, DAYDREAM_GUID))["type"], "sim")
# bot
check("klikovi: Sim, Friendly, Chat", clicked_labels(run_job(CHAT_JOB, sim_menu())), ["Friendly", "Chat"])
check("Chat na drugoj strani: More Choices pa Chat", clicked_labels(run_job(CHAT_JOB, sim_menu(page2=True))), ["Friendly", "More Choices", "Chat"])
check("Sim se pomerio: drugi pokusaj, bez klika naslepo", run_job(CHAT_JOB, sim_walks_away()).how != "guess", True)
check("radnja telefona ne ide rukama", hands_job_for(PHONE_CHAT), None)
```
- [ ] **Step 2: Pokreni**
Run: `.venv\Scripts\python.exe tests\sims\run_all.py pie world hands actions`
Expected: nove provere `PADA` ili `prolazi`. Ako prolaze, zadatak se svodi na testove.
- [ ] **Step 3: Popravi samo ono što pada.**
- [ ] **Step 4: Testovi prolaze**
Run: `.venv\Scripts\python.exe tests\sims\run_all.py pie world hands actions clicks`
Expected: sve `prolazi`.

---

### Task 9: Pitanje za LUMI i persona — odnosi, ljudi u kući, razgovor

**Files:**
- Modify: `src/simsbot/lead.py` (`build_turn_prompt`)
- Modify: `src/simsbot/strings.py` (`option_text` za mikser: „Chat (David)“, za telefon: „Phone: Chat…“)
- Modify: `persona/sims.md`
- Test: `tests/sims/test_sims_prompts.py` (dopuna)

**Interfaces:**
- Produces: blok u pitanju posle potreba, najviše 6 redova:
  ```
  People here: David (housemate, kitchen, cooking; Friend, friendship 35), Mia (guest, at the door; friendship 5).
  Talking with: David.
  ```
  Bez ljudi nema bloka. Profil Sima dobija red „Relationships: David (Friend, 35), Mia (5)“, najviše 5 Simova po `friendship + romance`.
- Produces: `option_text` za mikser je „<radnja> (<ime osobe>)“, sa kategorijom kad je ima: „Chat (David, Friendly)“. Za telefon je „Phone: <radnja>“. Za sebe je „<radnja> (self)“.
- Produces: `persona/sims.md` dobija odeljak „Social life“ (engleski, 6–8 redova):
  - chat i ljudi u kući su deo igre;
  - gosta pozdravi;
  - razgovor završi lepo;
  - romansa slatka i pristojna;
  - zle i nestašne stvari retko i zabavno, nikad okrutno;
  - izlasci su van strima, pa ih ljubazno odbije;
  - promene u odnosima prokomentariše.

- [ ] **Step 1: Napiši testove koji padaju**

```python
check("ljudi u pitanju", "People here: David (housemate" in prompt_with(people=[DAVID]), True)
check("bez ljudi bez bloka", "People here" in prompt_with(people=[]), False)
check("razgovor u pitanju", "Talking with: David." in prompt_with(people=[DAVID_TALKING], talk={"with": ["901"]}), True)
check("tekst miksera", option_text(CHAT_DAVID_WITH_CAT, STRINGS, state=STATE_CATS), "Chat (David, Friendly)")
check("tekst telefona", option_text(PHONE_CHAT, STRINGS), "Phone: Chat")
check("odnosi u profilu, najvise 5", line_starting(prompt_with(people=SEVEN_PEOPLE), "Relationships:").count("("), 5)
check("persona ima drustvo", "Social life" in PERSONA_TEXT, True)
```
- [ ] **Step 2: Pokreni i proveri da pada**
Run: `.venv\Scripts\python.exe tests\sims\run_all.py prompts strings`
Expected: `PADA` na novim proverama.
- [ ] **Step 3: Implementiraj.** Pitanje se sa ljudima produžava najviše ~120 tokena. Persona je u kešu, pa trošak ostaje u granici.
- [ ] **Step 4: Testovi prolaze**
Run: `.venv\Scripts\python.exe tests\sims\run_all.py prompts strings turns lead`
Expected: sve `prolazi`.

---

### Task 10: C2 — ciljevi, lakša verzija (ako ne stane 27.11., prelazi na 30.11.)

**Izvori u igri:** `sim_info.primary_aspiration` (aspiracija), `sim_info.aspiration_tracker` (`active_track`, trenutna etapa i njeni ciljevi, sa podatkom da li su ispunjeni), `sim_info.whim_tracker.slots_gen()` (trenutne želje). Imena i tekstovi idu kao `{"key", "tokens"}` (`game_api._loc_text`).

**Files:**
- Modify: `sims_mod/lumi_sims/people.py` (`aspiration`, `wants`), `sims_mod/lumi_sims/snapshot.py`
- Modify: `src/simsbot/memory.py` (ciljevi), `src/simsbot/lead.py` (potez `goals`, napomena u slobodnom potezu)
- Test: `tests/sims/test_sims_people.py`, `tests/sims/test_sims_lead.py` (dopuna)

**Interfaces:**
- Produces (mod): `state["aspiration"] = {"name": loc, "milestone": loc, "objectives": [{"text": loc, "done": bool}]} | None`, `state["wants"] = [loc]`.
- Produces (bot): `GOAL_ID_PREFIX = "goal:"`. Pseudo-radnje `{"id": "goal:<n>", "text": "<tekst cilja>"}` prave se kao `wake_options()` i nikad ne idu modu.
- Produces: `Moment("goals", why, goal_options, notes, must=False, key="goals:<dan>")` dolazi kad je Sim slobodan, nema posla iz reda i nijedna potreba nije niska, i to:
  - kad `memory.goals` nema nijedan neispunjen cilj;
  - kad se promeni etapa aspiracije;
  - jednom dnevno igre, ako su sve izabrane želje nestale.

  Napomena: „Pick one or two goals for the next days from these and announce them to chat in one sentence.“ Izabrani (najviše 2) idu u `memory.goals` sa `{"text", "from": "aspiration"|"want", "day"}` i `save()`. LUMI-in `say` je najava.
- Produces: slobodan potez dobija napomenu „Your goals: X; Y. Wants right now: A, B. Mention them now and then; they never come before the house or your needs.“

- [ ] **Step 1: Napiši testove koji padaju**

```python
check("mod: aspiracija i etapa", (asp["name"]["key"], [o["done"] for o in asp["objectives"]]), (ASP_KEY, [True, False]))
check("mod: zelje", len(snapshot.build()["wants"]), 2)
check("potez za ciljeve kad ih nema", moment_for(aspiration=ASP, wants=WANTS, options=[TV]).kind, "goals")
check("ciljevi ne idu pre tanjira", moment_for(aspiration=ASP, wants=WANTS, options=[PLATE, TV], meal_step="clean").key, "meal-clean")
check("izbor se cuva", goals_after_pick(["goal:0", "goal:2"]), [ASP_OBJ_1_TEXT, WANT_2_TEXT])
check("ne vise od 2", len(goals_after_pick(["goal:0", "goal:1", "goal:2"])), 2)
check("pseudo-radnja ne ide modu", command_after_pick(["goal:0"]), None)
check("napomena u slobodnom potezu", any(n.startswith("Your goals:") for n in moment_with_goals().notes), True)
check("cilj prezivi restart", LifeMemory(saved_file()).goals[0]["text"], ASP_OBJ_1_TEXT)
```
- [ ] **Step 2: Pokreni i proveri da pada**
Run: `.venv\Scripts\python.exe tests\sims\run_all.py people lead`
Expected: `PADA` na novim proverama.
- [ ] **Step 3: Implementiraj.**
- [ ] **Step 4: Testovi prolaze**
Run: `.venv\Scripts\python.exe tests\sims\run_all.py`
Expected: `SVE PROLAZI`, osim poznatih `m2` i `m3`.

---

### Task 11: Proba na `LUMI test`, izveštaj do 0 nepoznatih, pa commit

**Files:** `src/simsbot/situations.py` (blokade i oblasti iz izveštaja), `src/simsbot/window_lead.py` (`OUTING_WORDS` iz pravog prozora), `docs/pokrivenost.md`.

- [ ] **Step 1: Mod u igru.** Dok je igra zatvorena, agent pokrene `.venv\Scripts\python.exe sims_mod\build.py --install`. Ako je igra otvorena: konzola `Ctrl+Shift+C`, upiše se `lumi.reload`, pa `Enter`.
- [ ] **Step 2: Korisnik učita `LUMI test` i pokrene bota:**
  `.venv\Scripts\python.exe src\sims_bot.py --fake-chat tests\sample-chat.jsonl`
- [ ] **Step 3: Izveštaj.** Posle par minuta igre korisnik u konzoli upiše `lumi.coverage` i pritisne `Enter`. Agent pokrene `.venv\Scripts\python.exe scripts\coverage_report.py` i radi isto kao u danu B: svaka nepoznata društvena radnja ili radnja telefona dobija oblast, blokadu sa razlogom ili unos. Ponavlja dok skripta ne vrati kod 0.
- [ ] **Step 4: Šta korisnik gleda u igri (oko 45 min, bez diranja).** Uputstvo za nekoga ko nikad nije igrao Sims:
  1. **David i Ervin pričaju** (odmah, jer su obojica kod kuće): Ervin odgovara kad ga David zapriča, razgovor se završi lepo, a ne usred rečenice zbog tanjira.
  2. **Telefon:** kad Social padne, LUMI sama zove, piše poruku ili poziva nekoga u goste. Ako za 30 minuta niko ne dođe, korisnik sme jednom da pomogne: klikne ikonicu telefona dole levo (pored slike Sima), pa `Social` → `Invite Over...` → izabere bilo koga → `OK`. Od tog trenutka ponovo ništa ne dira.
  3. **Gost na vratima:** Ervin izađe i pozdravi ga. Dok je gost u kući, tanjiri i čišćenje čekaju. Kasno uveče LUMI ispraća gosta.
  4. **Prolaznik ispred kuće** (dolazi kad igra odluči): LUMI ga spomene i sama odluči da li će izaći da ga upozna.
  5. **Noću:** Ervin spava uvek u **istom** krevetu (kvar iz probe 26.11.). Dok David spava, Ervin ne pali TV u toj sobi.
  6. U izlazu bota nema „katalogu fali unos“, a u `logs/sims-lumi-*.jsonl` društvene radnje su u `did` sa imenom osobe.
  7. Ako LUMI dobije poziv za izlazak, odbija ga (izlaz bota: „izlazak odbijen“).
  8. Ako je zadatak 10 urađen: na početku LUMI najavi 1–2 cilja, a posle restarta bota cilj je i dalje isti (`cache/lumi_life.json`).
- [ ] **Step 5: Logovi pa pitanje.** Agent pročita `logs/stage-*.jsonl`, `logs/sims-lumi-*.jsonl`, `logs/sims-*.jsonl` (polja `people`, `talk`), izlaz bota, `logs/hands/` i `mod_logs/lumi_sims.log` iz probe. Javi korisniku:
  - šta logovi pokazuju;
  - koliko je društvenih radnji urađeno rukama, a koliko modom (posebno telefon);
  - šta je pokriveno samo testovima (npr. požar na ukućaninu, poziv za izlazak, ako se nisu desili).

  Zatim pita: „Da li da commitujem?“
- [ ] **Step 6: Commit i push tek posle jasnog „da“**

```bash
git check-ignore -q .env && git add src scripts sims_mod tests persona docs/pokrivenost.md docs/superpowers/plans/2026-11-27-dan-c-drustveni-zivot.md
git -c user.name=dule63 -c user.email=134781227+dule63@users.noreply.github.com commit -m "Dan C: drustveni zivot kod kuce (gosti, razgovor, telefon, ukucanin) i ciljevi" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
git push origin probni-strim
```
U poruci commita napisati šta je potvrđeno u igri, a šta je pokriveno samo testovima. `cache/` se ne commituje (proveriti `git check-ignore -q cache/lumi_life.json`, pa ga po potrebi dodati u `.gitignore`).
