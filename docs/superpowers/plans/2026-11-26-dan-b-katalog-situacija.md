# Dan B — Ništa u kući bez odgovora — plan izrade

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Bot zna šta u kući nije u redu iz stanja predmeta koje vodi sama igra, svaka situacija je jedan unos u katalogu (`src/simsbot/situations.py`), za nepoznato postoji rezerva, a izveštaj pokrivenosti sa sejva `LUMI test` pokazuje 0 nepoznatih.

**Architecture:** Mod uz listu radnji šalje `house`: predmete na placu čije stanje (`state_component`) nije na spisku običnih stanja. Taj spisak (`quiet_states`) šalje bot iz kataloga, pa je katalog jedini izvor istine. Predmet u neobičnom stanju se uvek pregleda, bez obzira na vrstu, broj i udaljenost. `LumiLead._duty` prolazi kroz `situations.HOUSE_ORDER` umesto ručno pisanih grana. Nepoznato stanje daje potez na mestu 6. Opasna popravka se i dalje ne nudi, ali pokvaren predmet nikad ne ostaje bez izlaza. Komanda `lumi.coverage` u modu samo čita igru i upisuje sve radnje i sva stanja u JSON, a skripta `scripts/coverage_report.py` od toga pravi izveštaj za korisnika. Usput se popravljaju tri stvari iz proba: lažni tekst „DEBUG“, radnje za zaključavanje TV-a i tanjir koji se zadaje tri puta.

**Tech Stack:** Python 3.15 (`.venv`, bot), Python 3.7 (mod i testovi moda uz `tests/sims/fake_game.py`), postojeći `GameStrings`, `OptionScan` i `LumiLead`.

**Spec:** `docs/superpowers/specs/2026-11-23-probni-strim-design.md` (odeljci „B — Ništa u kući bez odgovora“, „Kućni red“, „Sejv za strim i sejv za testove“).

## Global Constraints

- **Kućni red se ne menja:** 0 sigurnosna mreža (`guard`) → 3 skuvano jelo → 4 započeta popravka → 5 pokvareno → 6 nepoznato (rezerva) → 7 započeto čišćenje → 8 tanjir od jela → 9 prljavo posuđe → 10 prljavo i smeće → 11 bare → 12 domaći → 13 krevet od 23h → 14 slobodan izbor. Tačke 1 i 2 (vrata, razgovor) dolaze u koraku C. Svi postojeći testovi reda u `tests/sims/test_sims_lead.py` moraju da prođu **bez izmene**.
- Kućni poslovi (3–13) samo dok je svaka telesna potreba na `TASK_NEED_FLOOR` (20) ili više, a glad na 35 ili više, kao i do sada.
- **LUMI odlučuje.** Katalog samo kaže zašto je na potezu, šta je na spisku i šta treba da zna. Nova pravila ne idu iznad kućnog reda.
- Stanje kuće se prepoznaje **po imenima stanja i vrstama predmeta iz igre** (`Broken...`, `Puddle_...`), a ne po engleskoj reči u imenu radnje, kad god igra to daje. Postojeće provere po rečima (`is_fixing`, `is_dishes`...) ostaju kao `solves` u unosu kataloga.
- Nova situacija (park, prodavnica, selidba) = **jedan nov unos** u `CATALOG`, bez novog koda u `lead.py`.
- **Bez posebnih proba:** `lumi.coverage` samo čita (ne pauzira igru, ne klikće, ne zadaje radnje) i radi u delovima od ~15 ms kao `OptionScan`.
- Opasna popravka (struja) se ne nudi dok veština nije dovoljna, ali pokvaren predmet nikad ne ostane bez izbora i bez napomene.
- Testovi su u `tests/sims/`, u stilu `check(label, got, want)`, i vraćaju kod 1 kad nešto padne. Nov test se upisuje u `BOT_TESTS` ili `MOD_TESTS` u `tests/sims/run_all.py`. Nikad pravi API, pravi miš ni prava igra.
- Svi testovi: `.venv\Scripts\python.exe tests\sims\run_all.py`. Prolaze pre početka i posle svakog zadatka, osim starih `m2` i `m3`, za koje se zna da padaju.
- **Commit tek posle potvrde u igri** (odluka korisnika). Zadaci se ne commituju pojedinačno. Kad korisnik potvrdi probu, agent prvo sam pročita logove probe, javi šta pokazuju i pita „Da li da commitujem?“. Commit ide kao `dule63 <134781227+dule63@users.noreply.github.com>` uz `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`, pa odmah push na `origin/probni-strim`. Pre commita treba proveriti `git check-ignore -q .env`.
- Jedan završni pregled koda za celu granu, ne po zadatku (odluka korisnika).
- Agent ne pokreće EA app ni Sims. Probu u igri radi korisnik.

## Review Focus

1. **Dva ista predmeta, a pokvaren je dalji** (dva šporeta, dva WC-a). Danas `seen_types` pregleda samo bliži. Pokvareni mora da bude na spisku i u potezu za popravku. → test u zadatku 3.
2. **Stanje koje katalog ne zna, a ne nestaje** (ukras sa čudnim stanjem, predmet koji se ne može popraviti). LUMI za njega dobija rezervni potez **jednom**, ne na svakom stanju. Kuća ne staje u petlji, a upozorenje u logu stoji jednom. → test u zadatku 4.
3. **Pokvaren TV, Handiness 1, majstora nema na spisku, a novca za zamenu nema.** Nema opasne popravke, nema večnog „chore“ poteza nad praznim spiskom. Dolazi jedna napomena da sada nema bezbednog načina, a log javlja „bez izlaza“. → test u zadatku 5.
4. **Mod nije dobio `quiet_states`** (bot još nije odgovorio, stari bot ili izgubljen odgovor). Mod tada ne šalje `house`, a bot radi kao danas po radnjama. Rezerva se ne pali na stotine običnih stanja. → test u zadatku 3.
5. **Predmet nestane između dva tika** (tanjir sklonjen, bara obrisana): unos u `house` postoji, a radnji na njemu više nema. Rezerva i popravka ga preskaču bez greške i bez poteza sa praznim spiskom. → test u zadatku 4.

---

### Task 0: Sejv `LUMI test` i `LUMI strim` (uputstvo za korisnika)

Uputstvo treba da postoji pre probe u zadatku 7. Po specifikaciji je trebalo da bude gotovo do 26.11.

**Files:**
- Create: `docs/sejv-za-strim.md`

- [ ] **Step 1: Agent piše uputstvo korak po korak**, za nekoga ko nikad nije igrao Sims: nova igra → Willow Creek → nov Sim „Create a Sim“ (tinejdžer sličan Andrewu, plus jedan odrasli ukućanin preko „Add a Sim“) → useljenje u namešten plac („Move In“ na gotovu kuću koja se plaća iz početnog novca) → meni `Esc` → „Save As“ `LUMI strim` → ponovo „Save As“ `LUMI test`. Na kraju: „od sada se igra samo `LUMI test`; `LUMI strim` se ne učitava do strima“. Svaki korak ima tačan naziv dugmeta na engleskom, kako piše u igri.
- [ ] **Step 2: Korisnik napravi oba sejva** i javi agentu ime Sima i ukućanina.

---

### Task 1: Tanjir koji se zadaje tri puta (zaustavljanje zabave u modu)

**Uzrok iz logova 26.11.** (`mod_logs/lumi_sims.log` 12:49–12:50 i `logs/sims-lumi-2026-11-26.jsonl` redovi 3–5):
- Prvi put mod ubaci `cleanup Dishes Aggregate`, a `_stop_leisure` otkaže samo ono što radi (`si_state`). `tv-watch-sports` ostaje u redu ispred tanjira i krene prvi.
- Drugi put ruke stave tanjir u red, pa `stop_leisure` otkaže i `tv-watch-sports` i **sam `cleanup Dishes Aggregate`**: `ESSENTIAL_WORDS` u modu nema `cleanup` ni `dish`.
- Uz to se reči porede kao deo teksta, pa `eat` čuva `seating`. To je slučajno dobro (Sim ne ustaje usred jela), ali se nigde ne vidi.

**Files:**
- Modify: `sims_mod/lumi_sims/game_api.py` (`ESSENTIAL_WORDS`, `_stop_leisure`, `stop_leisure`, `push_action`, `_execute_pair`)
- Modify: `sims_mod/lumi_sims/ticker.py:827-833` (poziv `stop_leisure` posle radnje iz ruku)
- Test: `tests/sims/test_sims_clicks.py` (dopuna kod postojećeg testa `stop_leisure`, red ~99)

**Interfaces:**
- Produces: `game_api.stop_leisure(sim_info, keep=None) -> list[str]`, gde je `keep` guid64 radnje koja se upravo zadaje. Ta radnja se nikad ne otkazuje.
- Produces: `game_api._stop_leisure(sim, keep=None) -> list[str]` otkazuje zabavu i u `si_state` i u `sim.queue`.
- Produces: `ESSENTIAL_WORDS` postaje skup **celih reči**, a poredi se sa `name_words(name)`. Sadrži postojeće reči, plus `cleanup, dish, dishes, clean, repair, unclog, mop, puddle, trash, collect, consume, food, seating, sit`.

- [ ] **Step 1: Napiši testove koji padaju** (lažna igra: Sim gleda TV, sledeći TV čeka u redu, tanjir je upravo stavljen u red)

```python
check("tanjir u redu se ne otkazuje sam", "cleanup Dishes Aggregate" not in game_api.stop_leisure(SIM_INFO, keep=PLATE_GUID), True)
check("TV koji ceka u redu se otkazuje", "tv-watch-sports" in game_api.stop_leisure(SIM_INFO, keep=PLATE_GUID), True)
check("sedenje uz jelo ostaje (cela rec, ne 'eat' u 'seating')", "seating Sit" in game_api.stop_leisure(SIM_INFO), False)
```
Za ovo lažna igra (`fake_game.FakeSim`) dobija `queue` sa `RunningInteraction`, ako ga već nema, i radnju sa `guid64`.

- [ ] **Step 2: Pokreni test i proveri da pada**
Run: `.venv\Scripts\python.exe tests\sims\run_all.py clicks`
Expected: `clicks PADA` sa „tanjir u redu se ne otkazuje sam“ i „TV koji ceka u redu“.

- [ ] **Step 3: Implementiraj.** `push_action` i `_execute_pair` prosleđuju `keep=affordance.guid64`. U `ticker.py` je to `guid` iz istog bloka (red ~815).
- [ ] **Step 4: Testovi prolaze**
Run: `.venv\Scripts\python.exe tests\sims\run_all.py clicks scan life`
Expected: sve `prolazi`.

---

### Task 2: Katalog situacija (`src/simsbot/situations.py`)

Čisti podaci i male funkcije, bez stanja i bez `LumiLead`-a. Predikati `is_dishes`, `is_cleaning`, `is_fixing`, `is_hire`, `is_bed_sleep` i `is_chore` **prelaze** ovde iz `lead.py`. `lead.py` ih uvozi pod istim imenom, pa `lead.is_hire` u starim testovima i dalje radi i nema kružnog uvoza.

**Files:**
- Create: `src/simsbot/situations.py`
- Modify: `src/simsbot/lead.py` (predikati se brišu i uvoze iz `situations`)
- Modify: `src/simsbot/strings.py` (`_readable`)
- Test: `tests/sims/test_sims_situations.py` (nov; upisati `"situations"` u `BOT_TESTS`)

**Interfaces:**
- Produces:
  ```python
  @dataclass(frozen=True)
  class Situation:
      key: str                                    # "repair", "dishes", ... (kljuc poteza u LumiLead)
      area: str                                   # jedno od AREAS
      rank: int | None = None                     # mesto u kucnom redu (3..13); None = nije kucni posao
      states: tuple[str, ...] = ()                # prefiksi imena vrednosti stanja iz igre (house[].states)
      obj_types: tuple[str, ...] = ()             # prefiksi obj_type iz igre
      solves: Callable[[dict], bool] | None = None  # radnja koja ga resava
      why: str = ""                               # "{name} is free and ..." ({name} = ime Sima)
      note: str = ""                              # napomena za LUMI
      handled_by: str = "duty"                    # "duty" | "guard" | "window" | "later" (C, posle strima)

  @dataclass(frozen=True)
  class Finding:
      thing: str                 # id predmeta (prvi deo id-ja radnje)
      object: str                # ime predmeta iz moda
      value: str                 # ime vrednosti stanja iz igre
      situation: Situation | None   # None = katalog ne zna (rezerva)
  ```
- Produces: `AREAS = ("potrebe", "zabava", "vestine", "kuca", "popravke", "druzenje", "telefon", "skola", "blokirano")`
- Produces: `CATALOG: tuple[Situation, ...]`, `HOUSE_ORDER: tuple[str, ...]` (ključevi po `rank`, sa ključevima za stanje: `"meal-eat"`, `"task-repair"`, `"repair"`, `"unknown"`, `"task"`, `"meal-clean"`, `"dishes"`, `"cleaning"`, `"puddles"`, `"homework"`, `"bed"`)
- Produces: `QUIET_STATES: tuple[str, ...]` (prefiksi vrednosti stanja koje su obične; puni se iz izveštaja u zadatku 7)
- Produces: `blocked_reason(option: dict, text: str | None = None) -> str | None`, `area_of(option: dict) -> str` (`"nepoznato"` kad nijedno pravilo ne važi), `situation_for_state(value: str) -> Situation | None`, `is_quiet(value: str) -> bool`, `findings(state: dict) -> list[Finding]`, `options_on(thing: str, options: list[dict]) -> list[dict]`

**Unosi koji moraju postojati za 1.12.** (spisak iz specifikacije, „Šta katalog mora da pokrije“): `repair` (pokvareno: popravka, majstor, zamena; i začepljen WC/umivaonik, i izgorelo posle požara), `dishes`, `cleaning` (prljavo, smeće i kanta), `puddles` (`obj_types=("Puddle",)`, i poplava), `homework` (rank 12: školski dan, pre 21h, jednom dnevno, po radnji `homework`), `bed` (rank 13), `meal-eat`, `meal-clean`, `spoiled-food` (`handled_by="guard"`, opasno), `bills` (`handled_by="guard"`), `fire` (`handled_by="guard"`), `door`, `mail`, `burglar` i `police` (`handled_by="window"`, ili `"later"` za C), plus po jedan unos za svaku potrebu (oblast `potrebe`). Tačne prefikse `states` (npr. ime vrednosti za „pokvaren“) izvođač uzima iz izveštaja u zadatku 7. Do tada unos `repair` radi kao danas, po `solves=is_fixing`.

**Blokirano sa razlogom** (spisak u `situations.BLOCKED`):
- radnje `television_Unlocking_UnlockFor_*` (u logu od 26.11.: `ActiveSim`, `Employees`, `Everyone`, `Household`): „podešavanje zaključavanja, ne igra“;
- svaka radnja čiji tekst iz igre sadrži `DEBUG`: „radnja za programere“.

**„Mop (\*\* DEBUG \*\*)“ nije debug radnja.** Radnja je pravo brisanje bare (`Puddle Mop Small`, `name_key` 0xB14F53FC = „Mop“). Ime predmeta bare u igri je `** DEBUG **` (`object_key` 0xACCC0AD7). Zato se popravlja tekst, a radnja ostaje: `_readable` u `strings.py` vraća `None` za tekst koji sadrži `DEBUG`, pa se ime predmeta piše tehnički.

- [ ] **Step 1: Napiši testove koji padaju**

```python
check("bara se brise, ime bez DEBUG", option_text(MOP, strings_with({0xB14F53FC: "Mop", 0xACCC0AD7: "** DEBUG **"})), "Mop (Puddle Small)")
check("TV zakljucavanje je blokirano", situations.blocked_reason(TV_UNLOCK) is not None, True)
check("debug tekst je blokiran", situations.blocked_reason(TV, text="Fix Me (** DEBUG **)") is not None, True)
check("obicna radnja nije blokirana", situations.blocked_reason(TV), None)
check("red iz specifikacije", situations.HOUSE_ORDER,
      ("meal-eat", "task-repair", "repair", "unknown", "task", "meal-clean", "dishes", "cleaning", "puddles", "homework", "bed"))
check("svaki unos ima poznatu oblast", all(s.area in situations.AREAS for s in situations.CATALOG), True)
check("kljucevi su jedinstveni", len({s.key for s in situations.CATALOG}), len(situations.CATALOG))
check("oblast za bare", situations.area_of(MOP), "kuca")
check("nepoznata radnja", situations.area_of({"action": "zzz Qwerty", "object": "x", "kind": ""}), "nepoznato")
check("nalaz iz stanja: poznato", [(f.thing, f.situation and f.situation.key) for f in situations.findings(HOUSE_BROKEN)], [("30", "repair")])
check("nalaz iz stanja: nepoznato", [f.situation for f in situations.findings(HOUSE_ODD)], [None])
check("obicno stanje nije nalaz", situations.findings(HOUSE_QUIET), [])
check("radnje na predmetu", ids(situations.options_on("30", [FIX_STOVE_FAR, TV])), ["30:1"])
```
`HOUSE_*` su stanja sa poljem `"house": [{"id": "30", "object": "stoveMinorLOW 02", "states": ["<vrednost>"]}]`. Vrednost za „pokvaren“ do zadatka 7 je izmišljena (`"Test_Broken"`, u `states` unosa `repair`). `"Test_Ok"` je u `QUIET_STATES`. Kad zadatak 7 donese prave vrednosti, obe se menjaju zajedno sa testom. `strings_with(table)` je pomoćna funkcija testa: objekat sa `.strings = table` i `.get()` kao u `GameStrings`.

`_thing_name` takođe prelazi iz `lead.py` u `situations.py` (treba ga `safe_exits` iz zadatka 5). Svih 11 ključeva iz `HOUSE_ORDER` su unosi u `CATALOG` sa `rank` od 3 do 13. `HOUSE_ORDER` je `tuple(s.key for s in sorted(CATALOG, key=rank) if s.rank is not None)`.

- [ ] **Step 2: Pokreni test i proveri da pada**
Run: `.venv\Scripts\python.exe tests\sims\run_all.py situations`
Expected: `situations PADA` (modul ne postoji).
- [ ] **Step 3: Implementiraj `situations.py`**, prebaci predikate i popravi `_readable`.
- [ ] **Step 4: U `LumiLead._moment` blokirane radnje izlaze sa spiska** pre `guard`. `blocked_reason` dobija sirov tekst **imena radnje** iz igre (`self.player.strings.get(o.get("name_key"))`, ili `None` bez tekstova), a ne `self.describe(o)`: posle popravke `_readable` u opisu više nema „DEBUG“, a „DEBUG“ u imenu predmeta nije razlog za blokadu.
- [ ] **Step 5: Testovi prolaze**
Run: `.venv\Scripts\python.exe tests\sims\run_all.py situations strings lead turns prompts`
Expected: sve `prolazi`, bez izmene starih testova u `test_sims_lead.py`.

---

### Task 3: Stanje kuće iz igre (`house`) i predmet u neobičnom stanju se uvek pregleda

**Izvor u igri** (pročitano sa `sims_mod/tools/game_code.py`, `objects/components/state.pyc`): `StateComponent._states` (stanje → trenutna vrednost; isto već čita `food_tags`), `ObjectState.values` (sve moguće vrednosti, za izveštaj) i `_state_reset_values`. Ime vrednosti je `value.__name__`. „Neobično“ znači vrednost koja **nije** na spisku `quiet_states` koji šalje bot. Tako odluku donosi katalog, a ne mod.

**Files:**
- Modify: `sims_mod/lumi_sims/game_api.py` (`state_values`, `unusual_states`, `lot_objects`, `OptionScan.__init__`, `OptionScan._scan`)
- Modify: `sims_mod/lumi_sims/ticker.py` (`_handle_reply` čuva `quiet_states`; `snap["house"]` ide uz `snap["options"]`)
- Modify: `src/sims_bot.py:165` (u odgovor ide `reply["quiet_states"] = list(situations.QUIET_STATES)`)
- Modify: `tests/sims/fake_game.py` (`GameObject(..., states=None, on_lot=True)` → `state_component._states`, `is_on_active_lot()`)
- Test: `tests/sims/test_sims_scan.py` (dopuna)

**Interfaces:**
- Produces: `game_api.state_values(obj) -> list[str]` (imena trenutnih vrednosti, prazno kad predmet nema stanja ili čitanje pukne)
- Produces: `game_api.unusual_states(obj, quiet: tuple[str, ...]) -> list[str]` (vrednosti koje ne počinju nijednim prefiksom iz `quiet`)
- Produces: `OptionScan(sim_info, quiet=None)`. `quiet=None` znači da mod nema spisak, pa `house` ostaje prazan i ponašanje je kao danas. Posle `step()` postoji `OptionScan.house: list[dict]`, svaki red oblika `{"id": "<obj.id>", "object": <object_name>, "obj_type": <tip>, "states": [...], "distance": float}`.
- Produces: stanje moda dobija `"house": [...]` uz `"options"`, i `"house_quiet": <broj prefiksa koje mod ima>` (da bot u logu vidi da je spisak stigao).
- Consumes: `situations.QUIET_STATES` (zadatak 2).

**Redosled pregleda u `_scan`:** prvo se prođu svi predmeti na placu (`is_on_active_lot()`), najviše ~20 po koraku generatora. Predmeti sa neobičnim stanjem idu na početak spiska za pregled, i kad su dalje od `SEARCH_RADIUS`. Za njih ne važe `seen_types` ni `MAX_OBJECTS`. Posle njih ide postojeći pregled okoline, nepromenjen.

- [ ] **Step 1: Napiši testove koji padaju** (lažna igra: dva šporeta iste klase, bliži običan, dalji sa stanjem `Test_Broken` i radnjom `Repair`)

```python
check("bez spiska obicnih stanja: nema house", house_of(scan(quiet=None)), [])
check("dalji pokvaren sporet je u house", [h["id"] for h in house_of(scan(quiet=("Test_Ok",)))], [str(FAR_STOVE_ID)])
check("radnje daljeg sporeta su na spisku", any(o["id"].startswith("%d:" % FAR_STOVE_ID) for o in options_of(scan(quiet=("Test_Ok",)))), True)
check("obicno stanje nije u house", [h["id"] for h in house_of(scan(quiet=("Test_Ok", "Test_Broken")))], [])
check("pokvaren predmet van 25 m se ipak pregleda", any(o["id"].startswith("%d:" % FAR_AWAY_ID) for o in options_of(scan(quiet=("Test_Ok",)))), True)
check("vise od 80 predmeta: pokvaren ostaje", any(o["id"].startswith("%d:" % FAR_STOVE_ID) for o in options_of(scan_with_decor(100))), True)
```
- [ ] **Step 2: Pokreni i proveri da pada**
Run: `.venv\Scripts\python.exe tests\sims\run_all.py scan`
Expected: `scan PADA` na novim proverama.
- [ ] **Step 3: Implementiraj mod deo i odgovor bota.**
- [ ] **Step 4: Testovi prolaze**
Run: `.venv\Scripts\python.exe tests\sims\run_all.py scan clicks names life`
Expected: sve `prolazi`. Stari testovi `scan` pokazuju da je deo bez neobičnih stanja isti, uključujući ograničenje 15 ms po koraku.

---

### Task 4: `_duty` iz kataloga i rezerva za nepoznato (mesto 6)

**Files:**
- Modify: `src/simsbot/lead.py` (`_duty`, `_moment`, `_mark`, `LumiLead.__init__`)
- Test: `tests/sims/test_sims_lead.py` (samo dopuna na kraju; stari testovi se ne menjaju)

**Interfaces:**
- Consumes: `situations.HOUSE_ORDER`, `situations.CATALOG`, `situations.findings`, `situations.options_on` (zadatak 2); `state["house"]` (zadatak 3).
- Produces: `LumiLead._duty(shown, name, minutes, state) -> tuple[str, list[dict], str, str] | None`. Potpis je isti, a ključ rezerve je `"unknown:<thing>:<value>"`.
- Produces: `LumiLead.unknown_asked: set[tuple[str, str]]`, parovi `(thing, value)` za koje je LUMI već dobila rezervni potez. Par se briše kad nestane iz `house`.
- Produces: `LumiLead._finders: dict[str, Callable[..., tuple | None]]`, ključ iz `HOUSE_ORDER` → metoda. Za stanje i redosled koraka postoje posebne metode: `meal-eat`, `task-repair`, `task`, `meal-clean`, `unknown`, `homework`, `bed`.
- Produces: `LumiLead.homework_day: int | None`, dan igre (`state["time"][1]`) kad je domaći već zadat. Domaći (mesto 12) važi kad `state["jobs"]` ima posao sa `category == "School"` i `day_off` je `False`, kad je sat pre 21 i kad domaći tog dana još nije zadat. Na spisku su radnje sa rečju `homework`. U koraku B to je samo ono što igra nudi na predmetima, a radnja na sopstvenom Simu dolazi u koraku C. Kad takve radnje nema, mesto 12 se preskače. Svi ostali unosi idu kroz jednu opštu metodu `_find_entry(situation, ...)`: radnje iz `shown` koje prolaze `situation.solves`, uz to radnje na predmetima iz `findings` za tu situaciju, pa `situation.why` i `situation.note`. Zato nov unos ne traži nov kod.

**Rezerva:** `Moment("chore", ...)` sa `must=False`. Tekst je `why = "Something in the house is not right: {object}, {value}."`, a spisak čine sve radnje sa tog predmeta iz `state["options"]` (pre `tidy_options`, bez blokiranih). Napomena: „The catalog does not know this one. Look at what the game offers on it and decide; leaving it alone is fine if nothing needs doing.“ U `messages` i u log (`log.warning`) jednom po paru ide „katalogu fali unos: {object} / {value}“. Predmet bez ijedne radnje se preskače, ali upozorenje ostaje.

- [ ] **Step 1: Napiši testove koji padaju**

```python
check("ceo kucni red iz kataloga", order_walk(), ["meal-eat", "task-repair", "repair", "unknown", "task", "meal-clean", "dishes", "cleaning", "puddles", "homework", "bed"])
check("nepoznato posle popravki, pre tanjira", moment_for(house=[ODD_LAMP], options=[PLATE, LAMP_TOUCH]).key, "unknown:44:Test_Weird")
check("rezerva nije prinudna", moment_for(house=[ODD_LAMP], options=[LAMP_TOUCH]).must, False)
check("rezerva se pita jednom", second_moment_key(house=[ODD_LAMP], options=[PLATE, LAMP_TOUCH]), "dishes")
check("predmet nestao: nema poteza sa praznim spiskom", moment_for(house=[ODD_LAMP], options=[TV]).kind != "chore", True)
check("pokvaren dalji sporet iz house ide u popravku", ids(moment_for(house=[BROKEN_FAR], options=[FIX_STOVE_FAR, TV]).shown), ["30:1"])
check("domaci na skolski dan pre 21h", moment_for(options=[HOMEWORK, TV], time=["17:00", 2], jobs=[school()]).key, "homework")
check("domaci jednom dnevno", second_moment_key(options=[HOMEWORK, TV], time=["17:00", 2], jobs=[school()]), None)
check("domaci posle 21h ne", moment_for(options=[HOMEWORK, TV], time=["21:30", 2], jobs=[school()]).kind, "free")
```
`moment_for(house=(), options=..., **state_fields)` pravi `LumiLead` sa lažnim igračem kao postojeći testovi u fajlu i vraća `_moment(...)` za `state(...)`. `second_moment_key` posle prvog poteza pozove `_mark` (kao da je LUMI odgovorila) i vrati ključ sledećeg poteza, ili `None`. `order_walk()` napravi stanje u kome važi svaka situacija, uzme ključ poteza, ukloni radnje te situacije sa spiska i ponovi. Rezultat je redosled ključeva.

- [ ] **Step 2: Pokreni i proveri da pada**
Run: `.venv\Scripts\python.exe tests\sims\run_all.py lead`
Expected: `lead PADA` samo na novim proverama.
- [ ] **Step 3: Implementiraj** `_finders` i rezervu. Grane iz sadašnjeg `_duty` (`lead.py:886-940`) postaju metode bez izmene ponašanja. `_mark` za ključ `"unknown:..."` upisuje par u `unknown_asked`.
- [ ] **Step 4: Testovi prolaze**
Run: `.venv\Scripts\python.exe tests\sims\run_all.py lead turns prompts rules situations`
Expected: sve `prolazi`.

---

### Task 5: Opasno ostaje zaštićeno, ali nikad bez izlaza

**Files:**
- Modify: `src/simsbot/situations.py` (`safe_exits`, `SAFE_REPAIR_HANDINESS`)
- Modify: `src/simsbot/lead.py` (`guard` koristi `safe_exits` umesto golog `is_risky` filtera; napomena jednom po predmetu)
- Test: `tests/sims/test_sims_situations.py`, `tests/sims/test_sims_lead.py` (dopuna)

**Interfaces:**
- Produces: `situations.SAFE_REPAIR_HANDINESS = 4` *(procena; veština `"Handiness"` iz `state["skills"]`)*
- Produces: `situations.safe_exits(options: list[dict], skills: dict | None) -> tuple[list[dict], list[str]]`, odnosno (spisak bez opasnog, imena pokvarenih predmeta bez ijednog izlaza). Opasna popravka elektronike se vraća na spisak samo za predmet koji nema majstora ni zamenu, i samo kad je Handiness ≥ `SAFE_REPAIR_HANDINESS`. Pokvarena hrana se nikad ne vraća.
- Consumes: `is_risky`, `is_fixing`, `is_hire` (`rules.py`, `situations.py`).

**Redosled izlaza** (kao u specifikaciji): majstor na predmetu → zamena → bezbedna popravka (veština dovoljna). Majstor preko telefona dolazi u koraku C kroz unos u katalogu. Kad izlaza nema: napomena „The {thing} is broken and there is no safe way to fix it right now; leave it for later.“ jednom za predmet, uz `log.warning("pokvaren predmet bez izlaza: ...")`. Unos `repair` za taj predmet ne pravi potez sa praznim spiskom.

- [ ] **Step 1: Napiši testove koji padaju**

```python
check("samo opasna popravka, Handiness 1: nema je, a TV je bez izlaza", situations.safe_exits([FIX_TV], {"Handiness": 1}), ([], ["tv"]))
check("opasna + majstor: majstor ostaje, opasne nema", ids(situations.safe_exits([FIX_TV, HIRE_TV], {"Handiness": 1})[0]), ["1:12"])
check("Handiness 4: popravka je bezbedna", ids(situations.safe_exits([FIX_TV], {"Handiness": 4})[0]), ["1:11"])
check("pokvarena hrana nikad", situations.safe_exits([SPOILED], {"Handiness": 10})[0], [])
check("bez izlaza: jedna napomena, nema poteza za popravku", no_exit_moment(), (1, False))
```
`no_exit_moment()` prođe dva poteza sa pokvarenim TV-om (samo `FIX_TV`, Handiness 1, bez majstora i zamene) i vrati (koliko puta se napomena „no safe way“ pojavila u oba poteza zajedno, da li je neki potez imao ključ `"repair"`).
- [ ] **Step 2: Pokreni i proveri da pada**
Run: `.venv\Scripts\python.exe tests\sims\run_all.py situations lead`
Expected: `PADA` na novim proverama.
- [ ] **Step 3: Implementiraj.**
- [ ] **Step 4: Testovi prolaze**
Run: `.venv\Scripts\python.exe tests\sims\run_all.py situations lead rules turns`
Expected: sve `prolazi`.

---

### Task 6: Izveštaj pokrivenosti (`lumi.coverage` u modu, `scripts/coverage_report.py` u botu)

**Files:**
- Modify: `sims_mod/lumi_sims/game_api.py` (`CoverageScan`, generator u delovima kao `OptionScan`)
- Modify: `sims_mod/lumi_sims/commands.py` (`lumi.coverage`)
- Modify: `sims_mod/lumi_sims/ticker.py` (dok `CoverageScan` traje, ticker zove `step()` uz listu radnji; kad je gotovo, upiše fajl)
- Create: `scripts/coverage_report.py`
- Test: `tests/sims/test_sims_coverage.py` (mod, lažna igra; upisati `"coverage"` u `MOD_TESTS`), `tests/sims/test_sims_situations.py` (bot deo)

**Interfaces:**
- Produces: `mod_logs/lumi_coverage.json` sa ključevima:
  - `"objects"`: jedan red po radnji na svakom predmetu na placu, `{"action", "object", "obj_type", "kind", "name_key", "object_key", "mod_blocked": <razlog ili null>}`. Svaka vrsta predmeta jednom, a predmeti sa neobičnim stanjem svaki posebno.
  - `"sims"`: radnje na drugim Simovima na placu i na sopstvenom Simu (`super_affordances`), sa `"target": "self" | "other"`.
  - `"phone"`: radnje telefona (`sim.potential_phone_interactions`), kao u postojećem `catalog().phone`.
  - `"states"`: `{"<ime stanja>": {"now": [vrednosti viđene na placu], "all": [ObjectState.values]}}`.
  - `"stats"`: broj predmeta, radnji, trajanje i najduži korak u ms.
- Produces: `CoverageScan(sim_info)` sa `step(budget_seconds) -> bool` i `.data -> dict`. Ne zove `test_super_affordance`, `push_*` ni pauzu.
- Produces: `game_api.blocked_reason(affordance) -> str | None`, jedno od `"not user directed"`, `"cheat/debug"`, `"blocked word: <rec>"`, `"blocked phrase: <deo>"` ili `"picker window"`. `_allowed(affordance)` postaje `blocked_reason(affordance) is None`, a postojeći izuzetak za zbirne radnje ostaje.
- Produces: `scripts/coverage_report.py [putanja do json]`. Bez argumenta čita `Documents\Electronic Arts\The Sims 4\mod_logs\lumi_coverage.json`. Piše `docs/pokrivenost.md` i vraća kod 1 kad ima nepoznatih radnji ili stanja.
- Consumes: `situations.area_of`, `situations.blocked_reason`, `situations.is_quiet`, `situations.situation_for_state`.

**Izgled `docs/pokrivenost.md`** (za korisnika, srpski): na vrhu datum, sejv, broj radnji po oblasti i **„Nepoznato: N radnji, M stanja“**. Zatim tabela nepoznatih (radnja, predmet, tekst iz igre), pa blokirane sa razlogom (i ono što blokira mod), pa sva stanja koja igra zna, svako sa oznakom „obično“, ime unosa u katalogu ili „nepoznato“. Na kraju ide spisak pokvarenih predmeta bez izlaza iz zadatka 5, ako ih ima.

- [ ] **Step 1: Napiši testove koji padaju**

```python
# mod (py -3.7, lazna igra)
check("coverage ne pauzira i ne zadaje", (fg.PAUSED, fg.PUSHED), (False, []))
check("sve radnje predmeta su u izvestaju", sorted(r["action"] for r in data["objects"] if r["obj_type"] == "object_stoveMinor"),
      ["stoveMinor Cook", "stoveMinor Debug Break", "stoveMinor Repair"])
check("blokirano u modu ima razlog", next(r for r in data["objects"] if "Debug" in r["action"])["mod_blocked"], "blocked word: debug")
check("sva moguca stanja", data["states"]["Test_State"]["all"], ["Test_Ok", "Test_Broken"])
check("korak ne prelazi 15 ms (uz rezervu)", data["stats"]["max_step_ms"] <= 30, True)
# bot
check("izvestaj broji nepoznato", report_counts(SAMPLE_JSON)["nepoznato"], 1)
check("izlazni kod sa nepoznatim", run_report(SAMPLE_JSON).returncode, 1)
```
- [ ] **Step 2: Pokreni i proveri da pada**
Run: `.venv\Scripts\python.exe tests\sims\run_all.py coverage situations`
Expected: `PADA`.
- [ ] **Step 3: Implementiraj mod deo i skriptu.**
- [ ] **Step 4: Svi testovi**
Run: `.venv\Scripts\python.exe tests\sims\run_all.py`
Expected: `SVE PROLAZI`, osim poznatih `m2` i `m3`.

---

### Task 7: Proba na `LUMI test`, izveštaj do 0 nepoznatih, pa commit

**Files:** `src/simsbot/situations.py` (unosi i `QUIET_STATES` iz izveštaja), `docs/pokrivenost.md`.

- [ ] **Step 1: Mod u igru.** Agent pokrene `.venv\Scripts\python.exe sims_mod\build.py --install` dok je igra zatvorena. Ako je igra otvorena, korisnik u igri otvori konzolu (`Ctrl+Shift+C`), upiše `lumi.reload` i pritisne `Enter`.
- [ ] **Step 2: Korisnik učita `LUMI test` i pokrene bota** (agent pripremi komandu):
  `.venv\Scripts\python.exe src\sims_bot.py --fake-chat tests\sample-chat.jsonl`
- [ ] **Step 3: Izveštaj, prvi put.** Posle par minuta igre korisnik upiše u konzolu `lumi.coverage` i pritisne `Enter`. Igra ne staje. Agent pokrene `.venv\Scripts\python.exe scripts\coverage_report.py` i pročita `docs/pokrivenost.md`.
- [ ] **Step 4: Katalog do 0 nepoznatih.** Za svaku nepoznatu radnju ili stanje: novo pravilo oblasti, novo obično stanje u `QUIET_STATES`, nov unos u `CATALOG` ili blokada sa razlogom. Prefiksi se grupišu (npr. sva stanja svetla jednim prefiksom). Za svaki nov unos sa `rank` ide test u `test_sims_situations.py`. Vrednost „pokvaren“ iz igre zamenjuje `Test_Broken` iz zadataka 2–4 u unosu `repair`. Agent ponovo pokrene skriptu (fajl se ne pravi ponovo u igri) i ponavlja dok skripta ne vrati kod 0. Novi `QUIET_STATES` stiže do moda kad se bot ponovo pokrene.
- [ ] **Step 5: Šta korisnik proverava u igri (oko 30 min, bez diranja):**
  1. Tanjir posle jela ode u sudoperu **iz prvog puta**, i kad Sim gleda TV (zadatak 1).
  2. Na spisku i u govoru nema „DEBUG“ ni „Unlock For…“ (`logs/sims-lumi-*.jsonl`, polje `did`).
  3. Ako se nešto pokvari: popravka, majstor ili zamena stiže kao potez. Korisnik sme da izazove kvar ako zna kako, ali ne mora.
  4. U `logs/sims-*.jsonl` stanja imaju `house_quiet` > 0, a `house` je prazan dok je kuća u redu.
  5. Nijednom „katalogu fali unos“ u izlazu bota. Ako se pojavi, situacija ide u katalog (Step 4).
- [ ] **Step 6: Logovi pa pitanje.** Agent pročita `logs/stage-*.jsonl`, `logs/sims-lumi-*.jsonl`, `logs/sims-*.jsonl`, izlaz bota i `mod_logs/lumi_sims.log` iz probe, javi korisniku šta pokazuju i šta je pokriveno samo testovima, pa pita: „Da li da commitujem?“
- [ ] **Step 7: Commit i push tek posle jasnog „da“**

```bash
git check-ignore -q .env && git add src scripts sims_mod tests docs/sejv-za-strim.md docs/pokrivenost.md docs/superpowers/plans/2026-11-26-dan-b-katalog-situacija.md
git -c user.name=dule63 -c user.email=134781227+dule63@users.noreply.github.com commit -m "Dan B: katalog situacija iz stanja igre, rezerva za nepoznato, izvestaj pokrivenosti" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
git push origin probni-strim
```
U poruci commita napisati šta je potvrđeno u igri, a šta je pokriveno samo testovima.
