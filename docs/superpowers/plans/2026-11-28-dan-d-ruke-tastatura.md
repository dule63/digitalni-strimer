# Dan D — Ruke bez promašaja, tastatura i popravke iz proba 28.11. — plan izrade

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ruke klikću samo stavku koja je potvrđena na ekranu, meni nikad ne ostaje otvoren, igra ne nudi radnje koje posle odbije, upoznavanje sa prolaznikom stvarno uspe (pa telefon ima koga da pozove), LUMI ne isteruje gosta i ne kasni u školu, a brzina, pauza, kamera i paneli idu tasterima.

**Architecture:** Promašaji se rešavaju u `hands/pie.py` (zatvaranje menija sa proverom, potvrda natpisa neposredno pre klika, natpisi sa brojem) i `hands/jobs.py` (bez drugog pokušaja kad menija nema ili natpis nije nađen). Mod (`ticker.py`, `game_api.py`) ne ubacuje radnju koje nema u meniju igre, ne javlja lažno „odbijeno“ za radnju koju su ruke već uradile i drži ponuđene radnje još 20 s, da prolaznik ne „nestane“ sa spiska. LUMI-ino ponašanje se sužava u `lead.py`, po uzoru na `fun_first`. Tastatura ide po planu `docs/superpowers/plans/2026-10-28-tastatura.md` uz izmene u zadacima 7–9 ovde: kretanje kamere se meri iz hovera, a ne iz položaja kamere iz moda.

**Tech Stack:** Python 3.15 (`.venv`, bot), Python 3.7 (mod i testovi moda uz `tests/sims/fake_game.py` i `tests/sims/pie_fakes.py`), Windows `SendInput` (`hands/input.py`).

**Spec:** `docs/superpowers/specs/2026-11-23-probni-strim-design.md` (odeljak „D — Ruke bez promašaja, kursor, tastatura“; „Kućni red“; „Kako izgleda uspeh“). Tastatura: `docs/superpowers/specs/2026-10-28-tastatura-design.md` i plan `docs/superpowers/plans/2026-10-28-tastatura.md`.

## Šta je ušlo iz prethodnog chata (probe 27. i 28.11.)

| Iz probe | Zadatak |
|---|---|
| Meni ostaje otvoren, ruke probaju još jednom pa odustanu (Snuggle, „Pay Bills“, „Sit on Ground“ posle menija) | 1 |
| „pogrešna stavka“ (Ask to Leave, Repair Sink), „izbor nije stigao do igre“, natpisi „Pan Fried Tilapia (6)“, „Spaghetti (25)“ | 2 |
| Igra ponudi pa odbije (prazno sanduče, „Pay Bills“ bez računa, „Clean“ na čistom WC-u, Carry Hug); lažno „igra odbila“ posle zamene šporeta | 3 |
| Upoznavanje ne uspe („radnja nije bila u ponuđenoj listi“, igra prekine) → Ervin nikog ne zna → telefon nema koga da pozove | 4 |
| Gost isteran u 20:50, kašnjenje u školu (kuvanje 11 min pre škole), „starving“ a priča sa Davidom, „Katalogu fali unos: Puddle_State_Inside“ | 5 |
| „ELEVENLABS_API_KEY nije ispravan“ kad je kredit potrošen | 6 |
| Kursor luta po 4 tačke, „strelice isključene“, „meta nije nađena“, klik u teren; Sim van kadra (dan B) | 8 |
| Brzina i pauza tasterom (tastatura, 28.10.) | 7 |
| Paneli `O R L J G I Y`, uvek uz komentar (odluka 26.11.) | 9 |
| Ikonica telefona rukama (odluka 26.11.) | 10 |
| Nepotvrđeno iz dana C: telefon, gost u kući, ispraćaj, izlazak, Call to Meal, novi `lumi.coverage` | 11 (proba) |

## Odluke za potvrdu pre izrade

Ovo su moji predlozi. Izvođač radi po njima dok korisnik ne kaže drugačije.

1. **Raspored.** Dan D je kasnio za dan C. Zadaci 1–6 i 11 su obavezni pre generalne probe (E). Zadaci 7–9 (tastatura) idu odmah posle njih, a ako ne stanu, 30.11. Zadatak 10 (ikonica telefona) je 30.11. ili posle strima, kako stoji u specifikaciji. Generalna proba (E) se ne preskače.
2. **Položaj kamere iz moda ne prati tastere.** Igra ga osvežava samo kad klijent pošalje `update_camera_information` (`server_commands/camera_commands.pyc`). Zato se pomeraj kamere posle `W A S D` i uspeh `Enter` mere iz hovera (tačka sveta pod kursorom), a ne iz `camera_pose()`.
3. **Zapamćeno mesto natpisa se više ne klikće naslepo.** Ono služi samo kao mesto gde se čita uvećano. Pravilo iz specifikacije glasi „nikad ne klikće u prazno“.
4. **Radnju koje nema u meniju igre mod ne ubacuje sam.** Tako je nastao „fantomski“ Snuggle. Bot je posle toga skriva sa spiska `MENU_MISSING_GAME_MINUTES = 120` minuta igre *(procena)*.
5. **Gost odlazi zbog potrebe samo kad je energija ispod 20.** Glad, WC i higijena se rešavaju dok je gost tu. Ostaju i kasni sat (od 22h) i škola za manje od 2 h, kao do sada *(procena)*.
6. **Pred školu nema kuvanja:** ako škola počinje za manje od `SCHOOL_PREP_MINUTES = 60` minuta igre, na spisku je samo brza hrana *(procena)*.
7. **Commit:** dan C još nije commitovan. Posle probe iz zadatka 11 pitam da li ide jedan commit („Dan C i D“) ili dva.

## Global Constraints

- **Kućni red se ne menja** (0 sigurnosna mreža → 1 vrata → 2 razgovor → 3–12 kućni poslovi → 13 krevet → 14 slobodan izbor). Nova pravila samo sužavaju spisak ili dodaju napomenu. Stari testovi reda u `test_sims_lead.py` i `test_sims_situations.py` prolaze bez izmene.
- **LUMI odlučuje ~90%.** Pravila su sigurnosna mreža: glad < 10%, WC < 5%, energija < 5%, požar, računi, škola.
- **Ruke rade sve što čovek radi mišem i tastaturom**, a mod je samo rezerva. Mera za generalnu probu: **0 klikova na pogrešnu stavku** i ≥ 9/10 radnji rukama. Sve što igra ima na tasteru ide tasterom.
- **Nijedan klik mišem bez potvrde:** na predmet tek posle hovera koji je javio metu, a na stavku menija tek kad je natpis pročitan na tom mestu posle poslednjeg pomeranja menija. Esc se ne pritiska ako bi mogao da otvori meni igre (`ClickMemory.esc_opens_menu`) ni dok je otvoren prozor igre.
- **Bez posebnih proba:** ruke uče tokom prave igre, a `world_probe.py` se ne pokreće.
- Tasteri igre (US scan kodovi): pauza `p`; brzine `1` = `NORMAL`, `2` = `SPEED2`, `3` = `SPEED3`; kamera `w a s d`; kamera na Sima `enter`; paneli `o` potrebe, `r` odnosi, `l` veštine, `j` karijera, `g` aspiracija, `i` inventar, `y` osobine.
- Komentari i docstringovi su na srpskom, ASCII bez dijakritika. Docstringovi `LumiTurn`/`LumiPick` i opisi polja su kratki i na engleskom (lekcija od 27.11.).
- Testovi su u `tests/sims/test_sims_<ime>.py`, u stilu `check(label, got, want)`. Nov fajl se upisuje u `BOT_TESTS` ili `MOD_TESTS` u `tests/sims/run_all.py`. Testovi nikad ne zovu pravi API i ne pomeraju pravi miš ni tastaturu. Svi testovi: `.venv\Scripts\python.exe tests\sims\run_all.py`. Poznato je da padaju samo `m2` (zastareo) i `m3` (zaostali test-bot na portu 18770).
- Agent ne pokreće EA app ni Sims. Mod se instalira sa `.venv\Scripts\python.exe sims_mod\build.py --install`. Ako je igra otvorena, u konzoli igre (`Ctrl+Shift+C`) se upiše `lumi.reload`.
- **Zadaci se ne commituju pojedinačno.** Posle probe agent pročita logove (`logs/stage-*.jsonl`, `logs/sims-lumi-*.jsonl`, `logs/brain-*.jsonl`, `logs/hands/bot-*`, log moda i izlaz bota), javi šta pokazuju, pa pita „Da li da commitujem?“. Commit ide kao `dule63 <134781227+dule63@users.noreply.github.com>`, a poslednji red poruke je `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Pre toga `git check-ignore -q .env`, a posle commita odmah `git push`.

## Review Focus

1. **Meni treba zatvoriti dok je otvoren prozor igre ili kad Esc otvara meni igre.** Esc ne sme da zatvori prozor ni da otvori Options. Tada se meni zatvara klikom u prazno, a dok je prozor otvoren ne radi se ništa. → test u zadatku 1.
2. **Dve stavke se razlikuju samo brojem u zagradi** (isti recept u dva menija, „Spaghetti (8)“ i „Spaghetti (25)“). Natpis bez broja tada nije jednoznačan, pa se traži ceo natpis, a ako ga nema, nema klika. → test u zadatku 2.
3. **Prolaznik je otišao sa placa dok traju 20 s „pamćenja“ ponude.** Mod ne sme da zada radnju sa Simom koji više nije na placu. Ishod je „osoba je otišla“ i to nije greška. → test u zadatku 4.
4. **Gost je u kući, škola je za 50 minuta, a Ervin je gladan.** Brza hrana, bez kuvanja. Ispraćaj je dozvoljen zbog škole, a sigurnosna mreža za školu i dalje važi. → test u zadatku 5.
5. **LUMI izabere panel dok je otvoren prozor igre, za vreme požara ili u hitnom potezu.** Taster panela se tada ne pritiska, jer bi pisao u prozor ili smetao spasavanju. → test u zadatku 9.

---

### Task 1: Meni nikad ne ostaje otvoren

**Files:**
- Modify: `src/simsbot/hands/pie.py` (`PieHands.close`, `PieHands.open`, `PieHands.choose`)
- Modify: `src/simsbot/hands/jobs.py` (`_attempt`, `run_click_job`)
- Test: `tests/sims/test_sims_pie.py`, `tests/sims/test_sims_actions.py` (lažni meni iz `tests/sims/pie_fakes.py`)

**Interfaces:**
- Produces:
  - `PieHands.close() -> bool` (isti potpis). Ako je meni i dalje vidljiv posle Esc ili klika u prazno, ide jedan klik u prazno (`_dismiss(True)`), pa novi pogled. Ako je i dalje vidljiv, natpisi se pamte u `self.left_open: list[str]` i vraća se `False`.
  - `PieHands.open(job, x, y)`: pre klika na predmet, ako `left_open` nije prazan, prvo `close()`. Ako ni to ne uspe, vraća `Failure("meni je ostao na ekranu", retry=False)` i ne klikće.
  - `Failure("natpis nije nadjen: ...")` iz `choose` dobija `retry=False`. Isti meni neće imati drugačije stavke, a drugi pokušaj je ono što je korisnik video kao zaglavljivanje.
  - U `_attempt` svako `pie.close()` koje vrati `False` daje `Failure("meni je ostao na ekranu", retry=False)`.

- [ ] **Step 1: Napiši testove koji padaju**
  - `check("stavke nema u meniju: jedan pokusaj, meni zatvoren", (broj_pokusaja, meni_vidljiv), (1, False))`
  - `check("natpis nije nadjen: jedan pokusaj, meni zatvoren", (broj_pokusaja, meni_vidljiv), (1, False))`
  - `check("Esc nije zatvorio meni: klik u prazno pa nov pogled", redosled, ["esc", "klik_u_prazno", "pogled"])`
  - `check("meni ostao i posle klika u prazno: posao staje bez klika na predmet", (outcome.why, klikova_na_predmet_posle), ("meni je ostao na ekranu", 0))`
  - `check("sledeci posao: stari meni vidljiv -> prvo zatvaranje, pa klik na predmet", redosled[:2], ["esc", "klik_predmet"])`
  - `check("prozor igre otvoren: close ne pritiska Esc ni klik", dogadjaji_ulaza, [])`
  - `check("esc_opens_menu: zatvaranje samo klikom u prazno", "esc" in dogadjaji_ulaza, False)`
- [ ] **Step 2: Pokreni**: `.venv\Scripts\python.exe tests\sims\run_all.py pie actions`. Očekivano: `PADA`.
- [ ] **Step 3: Implementiraj** sve iz Interfaces.
- [ ] **Step 4: Pokreni**: `run_all.py pie actions hands clicks`. Očekivano: sve `prolazi`.

### Task 2: Klik samo na natpis potvrđen na tom mestu

**Files:**
- Modify: `src/simsbot/hands/pie.py` (`find_label`, `PieHands._locate`, `PieHands.choose`, nova `strip_count`, nova `PieHands._confirm_spot`)
- Test: `tests/sims/test_sims_pie.py`

**Interfaces:**
- Produces:
  - `strip_count(text: str) -> str`: skida broj u zagradi sa kraja natpisa, regex `r"\s*\(\s*[§$]?\s*\d+\s*\)\s*$"`. „Pan Fried Tilapia (6)“ daje „Pan Fried Tilapia“, a „Mac and Cheese“ ostaje isto.
  - `find_label`: kad traženi natpis nije nađen ceo, traži se i `strip_count(wanted)` naspram `strip_count` svakog natpisa iz `expected`. To važi samo ako na tom nivou menija nijedna druga stavka nema isti `strip_count` (Review Focus 2).
  - `LABEL_CONFIRM_PX = 40` *(procena)*. `PieHands._confirm_spot(text: str, spot: tuple[int, int], current) -> tuple[int, int] | None`: posle pogleda (`_glance`), a pre svakog klika u meniju (kategorija, „More Choices“ i stavka), natpis se ponovo čita u isečku oko `spot` (`_crop_view` sa centrom u `spot`). Ako je nađen najviše `LABEL_CONFIRM_PX` od `spot`, vraća tačku iz tog čitanja, a ako nije, `None`.
  - `choose`: kad `_confirm_spot` vrati `None`, ceo nivo se čita još jednom (`_locate`) i potvrđuje se još jednom. Ako ni tada nema potvrde, `close()` i `Failure("natpis se pomerio", retry=False)`.
  - `_locate`: zapamćeno mesto (`memory.guess`) je samo centar uvećanog čitanja (`read_crop(image, 3)`). Ako ni tamo natpis nije pročitan, vraća `None`. Klik na zapamćeno mesto bez čitanja se briše.

- [ ] **Step 1: Napiši testove koji padaju**
  - `check("strip_count: Pan Fried Tilapia (6)", strip_count("Pan Fried Tilapia (6)"), "Pan Fried Tilapia")`
  - `check("strip_count: bez broja ne menja", strip_count("Mac and Cheese"), "Mac and Cheese")`
  - `check("natpis sa brojem nadjen kad ekran pokazuje samo ime", find_label(view_sa("Pan Fried Tilapia"), "Pan Fried Tilapia (6)", ["Pan Fried Tilapia (6)", "Mac and Cheese (4)"]) is not None, True)`
  - `check("dve stavke se razlikuju samo brojem: bez broja nema pogotka", find_label(view_sa("Spaghetti"), "Spaghetti (25)", ["Spaghetti (8)", "Spaghetti (25)"]), None)`
  - `check("meni se pomerio 80 px posle citanja: klik ide na novo mesto", poslednji_klik, novo_mesto)` (lažni meni pomeri natpise između prvog i drugog čitanja)
  - `check("natpis nije procitan ni uvecano: nema klika na zapamceno mesto", klikovi_u_meniju, [])`
  - `check("kategorija pa stavka: svaki klik posle potvrde", broj_potvrda, 2)`
- [ ] **Step 2: Pokreni**: `run_all.py pie`. Očekivano: `PADA`.
- [ ] **Step 3: Implementiraj** sve iz Interfaces.
- [ ] **Step 4: Pokreni**: `run_all.py pie actions windows popups`. Očekivano: sve `prolazi`.

### Task 3: Bez radnji koje igra ponudi pa odbije, bez lažnog „igra odbila“

**Files:**
- Modify: `sims_mod/lumi_sims/ticker.py` (giveup u obradi `hands_job`; dodavanje radnje koju je igra prihvatila, a nije stigla u red)
- Modify: `sims_mod/lumi_sims/game_api.py` (nova `object_exists`)
- Modify: `src/simsbot/lead.py` (`_confirm`, sužavanje spiska u `_decide`)
- Test: `tests/sims/test_sims_clicks.py` (mod), `tests/sims/test_sims_lead.py`

**Interfaces:**
- Produces:
  - Mod: nalog `giveup` sa razlogom `"radnje nema u meniju"` → `_hands_reject(item, "nije u meniju igre")`, bez `push`.
  - `game_api.object_exists(object_id) -> bool`.
  - Mod: kad su ruke izabrale stavku i igra je prihvatila izbor (`select ok`), a radnja nije stigla u red, mod pre nego što je sam doda proveri da li meta još postoji (`object_exists`). Ako je nestala (zamena predmeta pravi nov predmet) ili je interakcija iz izbora već završena, ishod je `ok=True, by="hands", result="uradjeno odmah"` i nema `push`.
  - Bot: `MENU_MISSING_GAME_MINUTES = 120`. `LumiLead.menu_missing: dict[str, int]` (id radnje → minut igre). U `_confirm` ishod `"nije u meniju igre"` upisuje id. Ako `pending` danas pamti samo natpise, dodaje mu se i `ids`. Spisak u `_decide` izbacuje id-jeve iz `menu_missing` mlađe od `MENU_MISSING_GAME_MINUTES`, a LUMI dobija napomenu `"<natpis> is not in the game's menu right now."`.

- [ ] **Step 1: Napiši testove koji padaju**
  - mod: `check("giveup 'radnje nema u meniju': nema push, ishod 'nije u meniju igre'", (pushed, result), (False, "nije u meniju igre"))`
  - mod: `check("zamena sporeta: predmet nestao -> ok rukama, bez push", (ok, by, pushed), (True, "hands", False))`
  - mod: `check("prihvaceno, predmet postoji, nije u redu: mod dodaje kao danas", pushed, True)`
  - bot: `check("'nije u meniju igre': radnje nema na spisku 120 min", id in ids_na_spisku_posle_60_min, False)`
  - bot: `check("posle 120 min radnja se vraca", id in ids_na_spisku_posle_121_min, True)`
  - bot: `check("_confirm: ok rukama -> 'krenulo', ne 'igra odbila'", poruka, "  -> Replace: krenulo")`
- [ ] **Step 2: Pokreni**: `run_all.py clicks lead`. Očekivano: `PADA`.
- [ ] **Step 3: Implementiraj** sve iz Interfaces.
- [ ] **Step 4: Pokreni**: `run_all.py clicks lead life safety turns`. Očekivano: sve `prolazi`.

### Task 4: Upoznavanje sa prolaznikom stvarno uspe

**Files:**
- Modify: `sims_mod/lumi_sims/ticker.py` (`self.offered`, `execute`, `_hands_begin`)
- Modify: `sims_mod/lumi_sims/game_api.py` (`_OFFERED_PAIRS` čuva parove prethodne ponude)
- Modify: `src/simsbot/lead.py` (`social_done` posle neuspeha; kratak rok ruku za radnju sa prolaznikom)
- Test: `tests/sims/test_sims_people.py` (mod), `tests/sims/test_sims_social.py`, `tests/sims/test_sims_lead.py`

**Interfaces:**
- Produces:
  - Mod: `OFFER_GRACE_SECONDS = 20.0`. Radnja koja je bila ponuđena, a u novom punom stanju je nema, važi još 20 s, sa sačuvanim parom. Važi samo dok je Sim kome je namenjena još na placu (`sim_info.get_sim_instance()` nije `None`). Ako nije, ishod je `"osoba je otisla"`.
  - Bot: radnja sa osobom koja je prolaznik (`social.py`, isto pravilo kao unos `passerby` iz dana C) dobija `one_try=True` i rok ruku `INTRO_HANDS_SECONDS = 6.0` *(procena)*, a posle toga radi mod. Prolaznik ne čeka drugi pokušaj ruku.
  - Bot: kad ishod društvene radnje nije `ok`, `_confirm` briše njen `social_done[(osoba, radnja)]`. Neuspelo upoznavanje tako ne blokira istu radnju 3 sata igre.

- [ ] **Step 1: Napiši testove koji padaju**
  - mod: `check("prolaznik nestao sa spiska, 10 s kasnije: radnja zadata", ok, True)`
  - mod: `check("posle 20 s: 'radnja nije bila u ponudjenoj listi'", result, "radnja nije bila u ponudjenoj listi")`
  - mod: `check("prolaznik otisao sa placa: bez push, 'osoba je otisla'", (pushed, result), (False, "osoba je otisla"))`
  - bot: `check("upoznavanje sa prolaznikom: jedan pokusaj ruku, rok 6 s", (job.one_try, rok), (True, 6.0))`
  - bot: `check("neuspelo upoznavanje: ista radnja odmah ponovo na spisku", "Friendly Introduction" in natpisi, True)`
  - bot: `check("uspelo upoznavanje: ista radnja ceka 3 sata", "Friendly Introduction" in natpisi, False)`
- [ ] **Step 2: Pokreni**: `run_all.py people social lead`. Očekivano: `PADA`.
- [ ] **Step 3: Implementiraj** sve iz Interfaces.
- [ ] **Step 4: Pokreni**: `run_all.py people social lead clicks turns`. Očekivano: sve `prolazi`.

### Task 5: LUMI u kući — gost ostaje, škola na vreme, glad pre priče, barica u katalogu

**Files:**
- Modify: `src/simsbot/lead.py` (`_find_guest_leave`, nova `without_guest_leave`, nova `need_first`, nova `school_food`, grupni obrok uz gosta)
- Modify: `src/simsbot/situations.py` (unos `puddles` prepoznaje `Puddle_State_Inside`)
- Test: `tests/sims/test_sims_lead.py`, `tests/sims/test_sims_situations.py`, `tests/sims/test_sims_coverage.py`

**Interfaces:**
- Produces:
  - `GUEST_LEAVE_NEEDS = {"energy": 20}`. U `_find_guest_leave` je `low` tačno samo za potrebe iz `GUEST_LEAVE_NEEDS`, ispod te vrednosti. Kasni sat i škola ostaju kao do sada.
  - `without_guest_leave(shown: list[dict], may_leave: bool) -> list[dict]`: dok je gost u kući, a ispraćaj nije na redu, iz slobodnog poteza ispadaju radnje ispraćaja (`entry.solves` unosa `guest-leave`).
  - Grupni obrok: pravilo iz dana C („samo grupni obrok dok je ukućanin kod kuće i budan“) važi i dok je gost u kući.
  - `SCHOOL_PREP_MINUTES = 60`. `school_food(shown: list[dict], state: dict) -> list[dict]`: kad je `next_shift(state)[1] <= SCHOOL_PREP_MINUTES`, ispadaju radnje kuvanja (`COOK_TASK_WORDS`). Brza hrana ostaje (`Quick Meal`, `Grab`, gotovo jelo).
  - `need_first(shown: list[dict], needs: dict) -> tuple[list[dict], list[str]]`: isto kao `fun_first`, za glad ispod `TASK_FLOOR_BY_NEED["hunger"]` (35). Hrana ide prva, a druženje ispada, osim kad je i Social ispod `LOW_BELOW`. Napomena je `"Hunger is low ({value}): talking will not fill your stomach - eat something."`. Zove se u slobodnom potezu pre `fun_first`.
  - Katalog: `Puddle_State_Inside` se dodaje u unos `puddles` (isto polje kojim unos danas prepoznaje predmet ili stanje).

- [ ] **Step 1: Napiši testove koji padaju**
  - `check("gost, 20:50, glad 30: nema ispracaja", moment_kind_ili_None, "free")` i `check("... Ask to Leave nije na spisku", "Ask to Leave" in natpisi, False)`
  - `check("gost, energija 15: ispracaj", moment.key.startswith("guest-leave:"), True)`
  - `check("gost u kuci, gladan: kuva se grupni obrok", sve_kuvanje_grupno, True)`
  - `check("skola za 11 min: nema kuvanja, ima brze hrane", (ima_cook, ima_quick), (False, True))`
  - `check("gost + skola za 50 min + glad 30: brza hrana, ispracaj dozvoljen", (ima_cook, ispracaj_ponudjen), (False, True))` (Review Focus 4)
  - `check("glad 31, David u sobi: prvo hrana, bez druzenja", (prva_je_hrana, ima_druzenja), (True, False))`
  - `check("glad 31 i Social 15: druzenje ostaje", ima_druzenja, True)`
  - `check("Puddle_State_Inside -> puddles", situations.classify(...).key, "puddles")` (isti oblik kao postojeći testovi kataloga)
  - `check("kucni red nepromenjen", situations.HOUSE_ORDER, <isti kao u testu dana C>)`
- [ ] **Step 2: Pokreni**: `run_all.py lead situations coverage`. Očekivano: `PADA`.
- [ ] **Step 3: Implementiraj** sve iz Interfaces.
- [ ] **Step 4: Pokreni**: `run_all.py lead situations coverage social turns prompts`. Očekivano: sve `prolazi`.

### Task 6: Glas — tačna poruka kad nestane kredita

**Files:**
- Modify: `src/tts.py` (obrada odgovora 401, brojač znakova)
- Test: `tests/sims/test_sims_stage.py` (uz postojeće testove glasa)

**Interfaces:**
- Produces:
  - Odgovor 401 čije telo sadrži `quota_exceeded` daje `VoiceError("ElevenLabs kredit je potrosen.")`. Ostali odgovori 401 daju poruku o ključu, kao do sada.
  - `USAGE_LOG_SECONDS = 600`: jednom na 10 min ide red u log `"Glas: %d znakova za %d min (~%d na sat, model %s)"`, iz postojećeg `characters_sent`.

- [ ] **Step 1: Napiši testove koji padaju**
  - `check("401 quota_exceeded: poruka o kreditu", str(err), "ElevenLabs kredit je potrosen.")`
  - `check("401 bez quota: poruka o kljucu", str(err), "ELEVENLABS_API_KEY nije ispravan.")`
  - `check("posle 10 min: jedan red o potrosnji", broj_redova, 1)`
- [ ] **Step 2: Pokreni**: `run_all.py stage`. Očekivano: `PADA`.
- [ ] **Step 3: Implementiraj** sve iz Interfaces.
- [ ] **Step 4: Pokreni**: `run_all.py stage chat`. Očekivano: sve `prolazi`.

### Task 7: Tasteri u rukama, brzina i pauza tasterom

**Files:** kao Task 1, 4 i 5 plana `docs/superpowers/plans/2026-10-28-tastatura.md`. Fajlovi: `hands/input.py`, `hands/jobs.py`, `sims_mod/lumi_sims/ticker.py`, `game_api.py`, novi `src/simsbot/key_lead.py`, novi `tests/sims/test_sims_keys.py` (dodaj `"keys"` u `BOT_TESTS`) i `tests/sims/test_sims_life.py`.

**Interfaces:** tačno kao u tim zadacima (`KEYS`, `Hands.tap`, `BotHands.start_keys`, `BotHands.busy`, polje stanja `held`, `KeyLead.on_state`). Razlike:
- Radi se u `C:\Claude\wt-strim`, grana `probni-strim`, Python 3.15 iz `.venv`. Rečenica o drugoj sesiji na `wt-r2` ne važi.
- Prekidač korisnika (dan A, `OPERATOR_STOP`) ima prednost: dok je igra zaustavljena prekidačem, `KeyLead` ne pritiska ništa i ne broji neuspehe.

- [ ] **Step 1: Napiši testove** iz Step 1 zadataka 1, 4 i 5 tog plana, i dodaj `check("prekidac korisnika: nijedan taster, nijedan neuspeh", (pritisnuto, neuspeha), ([], 0))`.
- [ ] **Step 2: Pokreni**: `run_all.py hands life keys`. Očekivano: `PADA`.
- [ ] **Step 3: Implementiraj** po Interfaces tih zadataka i razlikama iznad, pa poveži u `SimsBot` po Task 7 tog plana (samo brzina i pauza, paneli su zadatak 9 ovde).
- [ ] **Step 4: Pokreni**: `run_all.py hands life keys world safety stage`. Očekivano: sve `prolazi`.

### Task 8: Kamera — `Enter` na Sima i `W A S D`, mereno iz hovera

**Files:**
- Modify: `src/simsbot/hands/pie.py` (`PAN_KEYS`, `PAN_WITH_ARROWS` → `PAN_WITH_KEYS`, `pan_to`, nova `ground_under_cursor`, nova `center_on_sim`, `ClickMemory` odeljak `enter`)
- Modify: `src/simsbot/hands/idle.py` (`SimFollow.step`)
- Modify: `tests/sims/pie_fakes.py`, `tests/sims/test_sims_actions.py`, `tests/sims/test_sims_hands.py`, `tests/sims/test_sims_pie.py`

**Interfaces:**
- Consumes: `Hands.tap` (zadatak 7).
- Produces:
  - `PAN_KEYS = {("forward", 1): "w", ("forward", -1): "s", ("right", 1): "d", ("right", -1): "a"}`. Naučeni `pan_sign`, `pan_speed` i `dead` ostaju važeći.
  - `PieHands.ground_under_cursor(seconds: float = HOVER_WAIT_SECONDS) -> tuple[float, float, float] | None`: kursor se malo pomeri (`NUDGE_PX = (6, 15)`, ljudski pokret kroz `move_to`, `precise=False`) i vraća `pick.pos` poslednjeg hovera, ili `None` ako hovera nema.
  - `pan_to`: pomeraj posle pritiska meri se kao razlika `ground_under_cursor()` pre i posle (umesto `camera_pose()`). Ako hovera nema ni pre ni posle, kretanje je nepoznato: posle tog pritiska nema novih pritisaka i ide rezerva kao danas (fokus iz moda).
  - `PAN_WITH_KEYS = True` tek kad testovi ovog zadatka prolaze.
  - `center_on_sim(sim_id, pos) -> bool`, `FOLLOW_ENTER_METERS = 6.0`, `ENTER_NEAR_METERS = 2.0` i `ClickMemory.enter_works/enter_moved/enter_retry`, kao Task 3 plana tastature. Uspeh se računa ovako: posle `Enter` kursor ode blizu centra prozora, pa hover javi `target_id == sim_id` ili `pick.pos` bliže od `ENTER_NEAR_METERS` do Sima.
  - `SimFollow.step`: kad je Sim van kadra i dalje od `FOLLOW_ENTER_METERS`, ide `Enter`. Inače ide `W A S D`, a kad ni to ne uspe, `focus_sim` iz moda kao danas (rešava „Sim van kadra“ iz dana B).

- [ ] **Step 1: Napiši testove koji padaju**
  - `check("kamera se pomera W A S D, ne strelicama", skup_scan_kodova <= {KEYS[k][0] for k in "wasd"}, True)`
  - `check("poza moda zastarela, hover pokazuje pomeraj: pritisak se racuna kao uspeo", memory.pan_works(), True)`
  - `check("nema hovera posle W: nema drugog pritiska, rezerva fokus", (pritisaka, fokus_trazen), (1, True))`
  - `check("Sim daleko van kadra: Enter, bez W A S D", (enter, wasd), (True, 0))`
  - `check("Enter, hover na Simu: uspeh", center_on_sim(...), True)`
  - `check("Enter ne radi 3 puta: preskace se, W A S D odmah", ...)`
  - `check("stari hands_world.json bez 'enter': enter_works() je True", ...)`
  - `check("prvi pokusaj sa kamerom tasterom: nema 'strelice iskljucene' u razlogu", "strelice" in record.get("view", ""), False)`
  - `check("kursor: backend.move samo u Hands._travel", fajlovi_sa_backend_move_van_travel, [])`. Provera iz specifikacije („da li se ljudska putanja koristi u svim pokretima“) urađena je 28.11.: lutanje, pokret ka predmetu, meni i prozor idu kroz `Hands.move_to` → `_travel` → `mouse_path`. Ovaj test to čuva (čita izvorni kod `src/simsbot/hands/*.py`).
- [ ] **Step 2: Pokreni**: `run_all.py actions pie hands`. Očekivano: `PADA`.
- [ ] **Step 3: Implementiraj** sve iz Interfaces.
- [ ] **Step 4: Pokreni**: `run_all.py actions pie hands view`. Očekivano: sve `prolazi`.

### Task 9: Paneli tasterima, uvek uz komentar

**Files:** kao Task 6 i 7 plana tastature: `src/simsbot/lumi.py`, `src/simsbot/lead.py`, `src/simsbot/key_lead.py`, `src/sims_bot.py`, `persona/sims.md`; testovi `test_sims_turns.py`, `test_sims_lead.py`, `test_sims_keys.py`, `test_sims_prompts.py` (zlatni tekstovi).

**Interfaces:** kao Task 6 i 7 plana tastature (`LumiTurn.look`, `PANEL_DATA`, `LOOK_KINDS`, `offered_panels`, `take_look`, `PANEL_KEYS`, `KeyLead.look`, povratak na `o` posle `PANEL_BACK_SECONDS = (3.0, 8.0)`). Izmene po odluci korisnika od 26.11.:
- `PANEL_DATA` dobija `"aspiration": "goals"` i `"relationships": "people"`, prema poljima stanja iz dana C (izvođač proveri tačna imena u `snapshot.py`).
- `panel_words(state: dict, panel: str) -> set[str]`: reči koje se vide u panelu (imena veština, imena ljudi, aspiracija i etapa, imena potreba, posao ili škola, osobine), normalizovane malim slovima. U `_apply`: ako je `look` izabran, a `say` ne sadrži nijednu reč iz `panel_words`, pogled se odbacuje (`"  -> pogled odbacen: recenica ne pominje panel"`) i panel se ne otvara u tom potezu.
- `suggested_panel(before: dict, after: dict) -> str | None`: veća veština → `"skills"`, prijateljstvo pomereno za ≥ 10 → `"relationships"`, nova etapa ili cilj aspiracije → `"aspiration"`, posao ili škola → `"career"`. Predložen panel se nudi i pre `LOOK_GAP_TURNS`, uz napomenu `"Something just changed in <panel>: a good moment to glance at it."`.
- Persona: panel otprilike jednom u 3–5 mirnih poteza, i rečenica je uvek o onome što u njemu piše.
- Panel se ne otvara dok je otvoren prozor igre, za vreme požara ni u potezu koji nije u `LOOK_KINDS` (Review Focus 5).

- [ ] **Step 1: Napiši testove** iz Step 1 zadataka 6 i 7 plana tastature, plus:
  - `check("look skills, say pominje 'Cooking': panel ide", take_look(), "skills")`
  - `check("look skills, say ne pominje nista iz panela: nema panela", take_look(), None)`
  - `check("nova veština: skills ponudjen i posle 1 poteza", "skills" in asked["panels"], True)`
  - `check("prozor igre otvoren: taster panela se ne pritiska", pritisnuto, [])`
  - `check("pozar: nema spiska panela", asked["panels"], [])`
- [ ] **Step 2: Pokreni**: `run_all.py lead turns keys prompts`. Očekivano: novi testovi `PADA`, `prompts` prolazi (ili se zlatni tekstovi osveže samo za novi red o panelima).
- [ ] **Step 3: Implementiraj** sve iz Interfaces.
- [ ] **Step 4: Pokreni sve**: `.venv\Scripts\python.exe tests\sims\run_all.py`. Očekivano: sve `prolazi` osim `m2` i `m3`.

### Task 10: Ikonica telefona rukama (30.11. ili posle strima, ako ne stane)

**Files:**
- Create: `src/simsbot/hands/phone.py` (`PhoneIcon`)
- Modify: `src/simsbot/action_lead.py` (radnja `phone:` ide rukama kad je ikonica poznata), `sims_mod/lumi_sims/ticker.py` (`_hands_begin`: radnja `phone:` čeka ruke umesto `mod-phone`, kad bot to javi)
- Test: `tests/sims/test_sims_phone_icon.py` (dodaj `"phone_icon"` u `BOT_TESTS`)

**Interfaces:**
- Produces:
  - `PhoneIcon(path: Path = REPO_ROOT / "cache" / "phone_icon.png")`. `find(image) -> tuple[int, int] | None` traži sačuvanu sliku u donjoj levoj četvrtini prozora igre: normalizovana korelacija, prag `PHONE_MATCH = 0.8` *(procena)*, numpy. Postoji i `learn(image, spot) -> None`.
  - Učenje: dok slike nema, ruke ne klikću ikonicu. Kad mod sledeći put sam otvori telefon (`mod-phone`), meni-događaj javlja tačku menija telefona, i `learn` sačuva isečak 48×48 ispod te tačke. Kad slika postoji: klik na `find(...)`, pa čekanje meni-događaja telefona `MENU_WAIT_SECONDS`. Ako ga nema, radnju preuzima mod, bez drugog klika naslepo.
- [ ] **Step 1: Napiši testove koji padaju**: `check("nadjena ikonica na pomerenoj slici", find(...), (x, y))`; `check("nema slike: nema klika, mod-phone", ...)`; `check("klik nije otvorio meni telefona: mod preuzima, bez drugog klika", (klikova, by), (1, "mod-phone"))`.
- [ ] **Step 2: Pokreni**: `run_all.py phone_icon`. Očekivano: `PADA`.
- [ ] **Step 3: Implementiraj** sve iz Interfaces.
- [ ] **Step 4: Pokreni sve testove**. Očekivano: kao u zadatku 9.

### Task 11: Proba u igri, pokrivenost, pitanje za commit

**Files:**
- Modify: `docs/pokrivenost.md` (samo iz `lumi.coverage` ove probe)

- [ ] **Step 1: Napravi i instaliraj mod, pokreni sve testove**: `.venv\Scripts\python.exe sims_mod\build.py --install`, pa `run_all.py`. Očekivano: sve `prolazi` osim `m2` i `m3`.
- [ ] **Step 2: Uputstvo korisniku** (sejv `LUMI test`, bez chata i glasa, da se ne troše krediti), komanda za korisnika:
  ```powershell
  cd C:\Claude\wt-strim; .venv\Scripts\python.exe src\sims_bot.py
  ```
  Bar 30 minuta. Posle nekoliko minuta korisnik u konzoli igre (`Ctrl+Shift+C`) upiše `lumi.coverage` i pritisne `Enter`. Korisnik ne treba da traži „Invite Over“ u telefonu: to radi LUMI.
- [ ] **Step 3: Pročitaj logove i uporedi sa merama.** Uspeh je:
  - ≥ 9/10 radnji rukama u izlazu bota;
  - 0 „pogresna stavka“, 0 „meni je ostao na ekranu“, 0 „Katalogu fali unos“;
  - nijedno „igra odbila“ za radnju koju su ruke uradile;
  - bar jedno uspelo upoznavanje, a posle njega telefon nudi „Chat With“, „Send Text“ i „Invite Over“;
  - gost ostaje dok ga ne isprati kasni sat, škola ili energija;
  - u školu na vreme;
  - brzina tasterom, bez reda „rezerva“ za tastere (ako je zadatak 7 urađen);
  - `Enter` vraća Sima u kadar (ako je zadatak 8 urađen);
  - bar jedan panel sa komentarom koji pominje šta u njemu piše (ako je zadatak 9 urađen);
  - novi `lumi.coverage` sa 0 nepoznatih.

  Iz dana C proveri i ovo: telefon, gost u kući, ispraćaj, izlazak, Call to Meal.
- [ ] **Step 4: Javi korisniku** šta je potvrđeno u igri, šta je samo testirano i šta se nije desilo. Ponudi popravke za ono što ne valja. Pitaj „Da li da commitujem?“ i da li ide jedan ili dva commita (odluka 7).
- [ ] **Step 5: Tek posle jasnog „da“**: `git check-ignore -q .env`, pa commit kao `dule63` (poruka na srpskom, poslednji red `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`), pa `git push origin probni-strim`. Upiši stanje u memoriju projekta.
