# Popravke posle prvog strima (3.12.) — plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ispraviti osam stvari koje nisu valjale na prvom strimu od 2 h (3.12. 22:28–00:29). Na sledećem strimu Ervin treba da bude čist i zabavljen, LUMI reaguje na požar i ne ponavlja se, odgovori nisu odsečeni, avatar ne nestaje, popravke ne zapinju, a kvar u kući se popravlja pre gostiju i pre gladi.

**Architecture:** Skoro sve izmene su u bot kodu: `src/simsbot/lead.py` (red poteza), `src/simsbot/situations.py` (katalog), `src/worn.py`, `src/brain.py`, `src/simli.py` i `src/speech.py`. Mod (`sims_mod/`) se ne menja. Hitnu grupu radnji mod već čuva od vrata kad bot pošalje rok od 10 s (`HANDS_URGENT_SECONDS`). Novi testovi su u jednom fajlu `tests/sims/test_sims_strim1.py`, osim testova za govor i avatar koji idu u postojeći `tests/sims/test_sims_stage.py`.

**Tech Stack:** Python 3.15 (`.venv`), Claude Haiku 5.5, testovi kao skripte sa `check(label, got, want)` u `tests/sims/`, pokreću se preko `tests/sims/run_all.py`.

**Spec:** Nema posebnog speca. Izvor su pregled logova strima 3.12. (`logs/console-2026-12-03_22-28-46.log`, `logs/sims-2026-12-03.jsonl`, `logs/sims-lumi-2026-12-03.jsonl`, `logs/chat-2026-12-03.jsonl`, `logs/stage-2026-12-03.jsonl`) i odluke korisnika iz razgovora 4.12.:

1. Gosti su pojeli potrebe. Bilo je 12× „Invite In“ i 5× „Ask to Leave“. Kucanje je prekidalo tuš (`prekinuto (neko je na vratima)`), zabava je bila 0–15 od 22:42 do 00:26, higijena je padala na 0, a Ervin je često bio „Stressed“ ili „Uncomfortable“.
2. Požar u 23:54 (šporet, Ervin se zapalio, higijena 0) prošao je bez ijedne LUMI rečenice o njemu.
3. Ponavljanje: „crime scene“ 6×, „like it owes him money“ 6×, „Rise and shine, Ervin“ 7×, „lost umbrella“ 3× za 2 min, 15 odgovora počinje sa „Ha,“.
4. Odsečeni odgovori: „Gypsy song?“ i „Partizan Belgrade, Minoolt?“. Prva rečenica je kratko pitanje, druga je preko 22 reči, pa je izbačena.
5. Simli zatvara sesiju posle 3600 s („CLOSING REASON: MAX“). U 23:28 lice je nestalo na oko 4 s, a u 00:29 oproštaj je išao kroz lokalne zvučnike.
6. Popravke zapinju: LUMI ponovo bira popravku koja već traje. WC: „radnje nema u meniju“, pa „neko vreme se ne nudi“. Lavabo: igra odbila („does not have the <Unavailable> state“).
7. Sitnica: kad treba da prekine razgovor sa ukućaninom, LUMI kaže „Goodbye“ Davidu, a igra to odbija („No user found running … BeAffectionate“).
8. Kvarovi: frižider se pokvario u 23:47, bara je rasla do velike, šporet je izgoreo u 23:54. Ništa od toga nije rešeno oko 25 sati u igri, dok korisnik nije pauzirao i popravio sam u 00:03. Tri uzroka: (a) dok je gost u kući, tačke 3–12 kućnog reda čekaju (`GUEST_WAITS`); (b) kad je bilo koja potreba ispod poda (glad < 35), kućni red se ceo preskače; (c) majstor preko telefona je zaključan ceo dan igre za celu kuću (`phone_hired_at`). **Odluka korisnika:** kvar koji blokira potrebu, izgorelo posle požara i velika bara su hitni. Idu ispred gostiju i ispred gladi. Samo sigurnosna mreža (ivica potrebe) i sam požar idu pre njih.

## Global Constraints

- Ništa ne ide u git bez pitanja korisnika. Commit kao dule63 `<134781227+dule63@users.noreply.github.com>`, pa push na `probni-strim`.
- Fajlovi zadržavaju svoje prelome redova (deo fajlova je CRLF). Patch skripte čitaju i pišu bajtove. Python iz Git Bash-a piše CRLF.
- Heredoc u Bash alatu jede `\\`, pa skripte sa obrnutom kosom crtom treba pisati Write alatom.
- Testovi se ne pišu u scratchpad. Novi test fajl ide u `tests/sims/` i u `BOT_TESTS` u `tests/sims/run_all.py`.
- Red prioriteta se menja **samo** ovako (odluka korisnika 4.12.): ivica potrebe / požar → **hitan kvar** → vrata → razgovor → gost → kućni red → slobodno. „Gost ide pre ukućana“ ostaje. Ostali kućni red (pokvareno, prljavo, pa zabava i krevet) se ne pomera.
- Popravka elektronike rukom Sima ostaje zabranjena (`rules.is_risky`). Za nju je izlaz majstor ili zamena.
- Promptovi se ne menjaju. Ako zlatni testovi (`tests\sims\test_sims_prompts.py`) padnu samo zbog novih napomena iz ovog plana, osvežavaju se sa `--update`, a razlika se navodi u izveštaju.
- `VOICE_MODEL` i `SIMLI_MAX_SESSION_LENGTH=3600` ostaju kakvi jesu.

## Review Focus

1. Gost kuca dok Ervin piški sa bešikom 12 → WC se ne prekida, a vrata dolaze posle (test u Task 1).
2. Frižider se pokvario dok je gost unutra i Ervin je gladan (glad 25) → sledeći potez je hitna popravka preko majstora, ne razgovor sa gostom (test u Task 8).
3. Majstor je već pozvan za WC, a frižider se pokvari 10 min igre kasnije → majstor se nudi za frižider (test u Task 8).
4. Mala bara dok je gost unutra → nije hitno, čeka gosta. Velika bara → hitno (test u Task 8).
5. Ista fraza od dve reči u 2 od poslednjih 60 rečenica → na spisku izlizanih, čak i kad je izgovorena pre 30 min (test u Task 3).

---

### Task 0: Pre početka — nekomitovan rad za kraj strima

Na grani su nekomitovane izmene za kraj strima: `src/obs.py`, `tests/sims/test_sims_kraj.py`, `src/sims_bot.py`, `src/stage.py`, `scripts/preflight.py`, `.env.example` i `tests/sims/run_all.py`. Sve su radile na strimu 3.12.

- [ ] **Step 1:** Pokreni `.venv\Scripts\python.exe tests\sims\run_all.py kraj stage`. Očekivano: oba testa prolaze.
- [ ] **Step 2:** Pitaj korisnika da li da se ovo komituje pre plana, kao poseban commit „Kraj strima: OBS gasi strim, oproštaj“. Bez odobrenja se ne komituje. Ako korisnik kaže ne, plan se radi preko tih izmena i one ulaze u commit Task 8.

### Task 1: Gosti ne jedu potrebe

**Files:**
- Modify: `src/simsbot/lead.py` (konstante pri vrhu; `_guest_came`; `_find_door`; `_apply` gde se postavlja `self.last_mark`; `_notice_people`)
- Create: `tests/sims/test_sims_strim1.py`. Pomoćne funkcije `check`, `state`, `new_brain`, `person_c`, `on_person`, `moment_c` i `mark_c` prepisati iz `tests/sims/test_sims_lead.py` (redovi 15–64, 628–640, 744–790).
- Modify: `tests/sims/run_all.py` (dodati `"strim1"` u `BOT_TESTS`)

**Interfaces:**
- Produces: `EMERGENCY_NEED_BELOW: dict[str, int] = {"hygiene": 15, "bladder": 20, "hunger": 20, "energy": 15}`
- Produces: `urgent_choice(chosen: list[dict], needs: dict) -> bool` (modul `simsbot.lead`). Vraća True ako bar jedna izabrana radnja popravlja potrebu (`options_for_need([o], need)`) koja je ispod `EMERGENCY_NEED_BELOW[need]`.
- Produces: `GUEST_REST_GAME_MINUTES = 120` i `LumiLead.guest_left_at: int | None`
- Produces: `GUEST_REST_NOTE = "A guest just left and {name} needs a break: you may send this visitor away politely, or let them in."`

- [ ] **Step 1: Napiši testove koji padaju** (`== Task 1: gosti ==`):

```python
check("tus sa higijenom 10 je hitan", lead.urgent_choice([SHOWER], dict(NEEDS, hygiene=10)), True)
check("tus sa higijenom 40 nije hitan", lead.urgent_choice([SHOWER], dict(NEEDS, hygiene=40)), False)
check("WC sa besikom 12 je hitan", lead.urgent_choice([TOILET], dict(NEEDS, bladder=12)), True)
check("TV nikad nije hitan", lead.urgent_choice([TV], dict(NEEDS, fun=0)), False)
# _guest_came: hitan izbor se ne baca kad neko zazvoni
b = new_brain()
asked = lead.Moment("free", "x", [SHOWER], [], key="h")
b.last_chosen = [SHOWER]
check("zvono ne baca hitan tus", b._guest_came(asked, state(needs={"hygiene": 10}, people=[MIA_AT_DOOR], time=["15:00", 2])), False)
check("zvono baca obican tus", b._guest_came(asked, state(needs={"hygiene": 60}, people=[MIA_AT_DOOR], time=["15:00", 2])), True)
# odmor posle gosta
b = new_brain(); b.guest_left_at = lead.game_minutes(state(time=["15:00", 2])) - 30
m = moment_c([GREET_MIA, GOODBYE_MIA], people=[MIA_AT_DOOR], time=["15:00", 2], brain=b)
check("30 min posle gosta: sme da ga posalje", GOODBYE_MIA["id"] in ids(m.shown), True)
b.guest_left_at -= 200
m = moment_c([GREET_MIA, GOODBYE_MIA], people=[MIA_AT_DOOR], time=["15:00", 2], brain=b)
check("posle 230 min: samo doček", GOODBYE_MIA["id"] in ids(m.shown), False)
```

- [ ] **Step 2:** Pokreni `.venv\Scripts\python.exe tests\sims\test_sims_strim1.py`. Očekivano: FAIL, jer `urgent_choice` ne postoji.
- [ ] **Step 3: Implementacija u `src/simsbot/lead.py`:**
  - `urgent_choice` kao gore.
  - `LumiLead.last_chosen: list[dict]` čuva izabrane radnje poslednjeg odgovora. Postavlja se u `_apply` pored `self.last_mark`.
  - `self.last_mark = (moment.kind == "edge" or urgent_choice(chosen, state.get("needs") or {}), bool(state.get("fire")))`. Tada `ActionLead.mark` šalje rok od 10 s, a mod tu grupu ne prekida za vrata.
  - `_guest_came` vraća False i kad je `urgent_choice(self.last_chosen, state.get("needs") or {})`.
  - `_notice_people`: kad skup gostiju unutra (`social.guests(state)`, bez `at_door`) postane prazan, upisuje `self.guest_left_at = game_minutes(state)`.
  - `_find_door`: ako je `guest_left_at` mlađi od `GUEST_REST_GAME_MINUTES`, ili je higijena < 20, ili zabava < 10, onda je `todo` ceo spisak (i doček i ispraćaj), a uz napomenu ide `GUEST_REST_NOTE`. Inače ostaje sadašnje pravilo: danju samo doček.
- [ ] **Step 4:** Pokreni `tests\sims\test_sims_strim1.py` i `tests\sims\test_sims_lead.py`. Očekivano: oba prolaze. Stari test „vrata ne prekidaju tus“ mora i dalje da prolazi.
- [ ] **Step 5:** Commit ide tek na kraju plana (Task 8), po pravilu korisnika.

### Task 2: LUMI reaguje na požar

**Files:**
- Modify: `src/simsbot/lead.py` (`_notice` oko reda 2497; `_moment` odmah posle grane `if guarded.forced:`)
- Test: `tests/sims/test_sims_strim1.py`

**Interfaces:**
- Produces: `LumiLead.loud: list[str]`, važni događaji koji dobijaju svoj potez pre kućnog reda.
- Produces: `LOUD_NOTE = "Your line must be about this, said like you just saw it happen; no steps needed unless something is still burning."`

- [ ] **Step 1: Testovi koji padaju:**

```python
b = new_brain()
b._notice(state(fire=0), ["sim-stand"], [], False, 1000.0, [])
b._notice(state(fire=1), ["sim-stand"], [], False, 1001.0, [])
check("pozar krenuo: glasan dogadjaj", any("fire" in e.lower() for e in b.loud), True)
b2 = new_brain(); b2._notice(state(), ["sim-stand"], [], False, 1000.0, [])
b2._notice(state(), ["fire OnFire"], [], False, 1001.0, [])
check("Sim se zapalio: glasan dogadjaj", any("caught fire" in e for e in b2.loud), True)
b._notice(state(fire=0), ["sim-stand"], [], False, 1002.0, [])
m = b._moment(state(fire=0, options=[TV]), ["sim-stand"], [], False, 1003.0)
check("posle pozara: potez je dogadjaj", (m.kind, lead.LOUD_NOTE in m.notes), ("event", True))
b._mark(m, state(fire=0, options=[TV]), 1003.0)
check("glasan dogadjaj se trosi", b.loud, [])
```

- [ ] **Step 2:** Pokreni test. Očekivano: FAIL (`loud` ne postoji).
- [ ] **Step 3: Implementacija.**
  - U `_notice`, kad `fire` pređe iz False u True, dodaje se `"A fire broke out in the house!"` u `self.loud` i u `self.happened`. Kad prvi put stigne `on_fire(doing, queue)`, dodaje se `"{ime} caught fire!"`.
  - Postojeće „The fire is out.“ ide i u `self.loud`.
  - U `_moment`, posle `guarded.forced` grane: ako je `self.loud` neprazno i Sim nije u požaru, vraća `Moment("event", why_event(" ".join(self.loud)), shown, notes + [LOUD_NOTE], must=False, key="loud")`.
  - `_mark` prazni `self.loud` kad je `moment.key == "loud"`.
- [ ] **Step 4:** Pokreni `test_sims_strim1.py` i `test_sims_lead.py`. Očekivano: oba prolaze.

### Task 3: Izlizane fraze, ne samo reči

**Files:**
- Modify: `src/worn.py`, `src/stage.py` (`_log_spoken`, `worn_now`), `src/brain.py` (`_complete` za `idle`), `src/simsbot/lead.py` (deo gde se slaže `worn` za potez, oko reda 1282)
- Test: `tests/sims/test_sims_stage.py` (nov odeljak `== izlizane fraze ==`)

**Interfaces:**
- Produces: `PHRASE_LINES = 60`, `PHRASE_TIMES = 2`, `PHRASE_MAX = 12`, `OPENER_LINES = 10`, `OPENER_TIMES = 3`
- Produces: `worn_phrases(lines: Iterable[str], names: Iterable[str] = ()) -> list[str]`. Vraća fraze od 2–3 reči (mala slova), svaka se broji jednom po rečenici, i izlizana je ako je u ≥ `PHRASE_TIMES` od poslednjih `PHRASE_LINES` rečenica. Fraza čije su sve reči u `COMMON` ili u `STOP = {"the","a","an","and","of","to","in","on","is","it","i","you","he","she","at","for","with","my","his","her"}` ne broji se, a ne broje se ni fraze sa imenima. Ako je fraza od 2 reči deo vraćene fraze od 3 reči, ne vraća se. Najviše `PHRASE_MAX`, duže pre kraćih.
- Produces: `worn_openers(lines: Iterable[str]) -> list[str]`. Prva reč (bez interpunkcije) koja počinje ≥ `OPENER_TIMES` od poslednjih `OPENER_LINES` rečenica.
- Produces: `has_worn_phrase(text: str, phrases: Iterable[str]) -> bool`
- Produces: `Stage.worn_now()` vraća reči + fraze pod navodnicima + `f'starting with "{w}"'` za svaku izlizanu prvu reč. `Stage` čuva `self._spoken: deque[str](maxlen=PHRASE_LINES)` sa svim izgovorenim redovima osim `canned`.

- [ ] **Step 1: Testovi koji padaju:**

```python
from worn import worn_phrases, worn_openers, has_worn_phrase  # noqa: E402
lines = ["His outfit is a crime scene."] + ["Filler line number %d about tea." % i for i in range(40)] + ["The kitchen is a crime scene again."]
check("fraza posle 40 recenica jos je izlizana", "crime scene" in worn_phrases(lines), True)
got = worn_phrases(["it owes him money now", "like it owes him money"])
check("duza fraza je tu", "owes him money" in got, True)
check("bez dela duze fraze", "him money" in got, False)
check("samo obicne reci se ne broje", worn_phrases(["and the house", "and the house"]), [])
check("ime se ne broji", worn_phrases(["Ervin Rogers sleeps", "Ervin Rogers eats"], ["Ervin Rogers"]), [])
check("prva rec Ha", worn_openers(["Ha, one.", "Ha, two.", "Ha, three.", "Okay four."]), ["Ha"])
check("prepoznaje izlizanu frazu", has_worn_phrase("What a crime scene, honestly.", ["crime scene"]), True)
```

- [ ] **Step 2:** Pokreni `tests\sims\test_sims_stage.py`. Očekivano: FAIL (ImportError).
- [ ] **Step 3: Implementacija.**
  - Prvo `worn.py`.
  - `Stage._log_spoken` dodaje tekst u `self._spoken` (osim kad je `kind == "canned"`), a `worn_now` spaja reči, fraze i prve reči kao gore.
  - U `brain._complete`, za `kind == "idle"`: ako `has_worn_phrase(text, worn)` važi za fraze iz `worn` (stavke pod navodnicima), red se ne izgovara (`return None`, log `idle-worn`), pa sledeća tišina daje novi red.
  - Chat odgovori i potezi u igri se ne bacaju, oni dobijaju samo spisak.
  - U `lead.py` potez u igri već spaja `worn_feed()`, pa fraze stižu same. Proveri da napomena „Worn out in your recent lines…“ prikazuje i fraze.
- [ ] **Step 4:** Pokreni `test_sims_stage.py`, `test_sims_lead.py` i `test_sims_prompts.py`. Očekivano: sva tri prolaze (zlatne osvežiti po Global Constraints).

### Task 4: Odgovor nije samo odsečeno pitanje

**Files:**
- Modify: `src/brain.py` (`shorten_reply`, `_log_call`)
- Test: `tests/sims/test_sims_stage.py` (uz postojeće `shorten_reply` testove, red ~555)

**Interfaces:**
- Produces: `REPLY_MIN_WORDS = 6`, `REPLY_SLACK_WORDS = 12`
- `shorten_reply(text, max_words=REPLY_MAX_WORDS, keep_first=True) -> str` zadržava isti potpis. Novo pravilo: ako zadržani tekst ima manje od `REPLY_MIN_WORDS` reči i postoji sledeća rečenica, sledeća se zadržava ako ukupno nije preko `max_words + REPLY_SLACK_WORDS`.
- `_log_call(kind, usage, ms, chars, raw: str | None = None)`: kad je tekst skraćen, log dobija `"raw": raw[:300]`.

- [ ] **Step 1: Testovi koji padaju:**

```python
long_answer = "Honestly I only know one by heart and I hum it badly every single time the kettle starts to whistle at night."
check("kratko pitanje + odgovor ostaju", shorten_reply("Gypsy song? " + long_answer), "Gypsy song? " + long_answer)
check("predugo i tada se sece", shorten_reply("Gypsy song? " + long_answer + " " + long_answer), "Gypsy song? " + long_answer)
check("stari slucaj ostaje", shorten_reply("Hi there. Welcome in!"), "Hi there. Welcome in!")
```

- [ ] **Step 2:** Pokreni test. Očekivano: FAIL na prvom.
- [ ] **Step 3:** Implementiraj pravilo, a u `_complete` prosledi `raw=` kad se `text` promenio posle `shorten_reply`.
- [ ] **Step 4:** Pokreni `test_sims_stage.py`. Očekivano: prolazi, uključujući stare testove „prva rečenica se nikad ne seče“ i „dve kratke ostaju“.

### Task 5: Avatar se obnavlja u tišini, oproštaj ide kroz lice

**Files:**
- Modify: `src/simli.py` (`SimliSession`: novi nadzor sesije pored `_close_when_viewer_leaves`), `src/speech.py` (`deliver`)
- Test: `tests/sims/test_sims_stage.py` (odeljak `== avatar ==`)

**Interfaces:**
- Produces: `RENEW_BEFORE_SECONDS = 240`, `RENEW_QUIET_SECONDS = 2.0`, `AVATAR_RETRY_SECONDS = 8.0` (u `speech.py`)
- Produces: `should_renew(age: float, max_length: int, quiet_for: float) -> bool`, čista funkcija u `simli.py`. Vraća True kad je `age >= max_length - RENEW_BEFORE_SECONDS` i `quiet_for >= RENEW_QUIET_SECONDS`.
- Produces: `SimliSession._last_audio_at: float` (ažurira se u `send_audio`) i `SimliSession._renew_when_old(ws)`. Svake sekunde proverava `should_renew(...)` (tišina = `not self.speaking`, a od `_last_audio_at` je prošlo ≥ 2 s), pa zatvara `ws` uz log `"Simli sesija #%d se obnavlja u tisini (pre isteka od %d s)."`. Postojeća petlja `run()` otvara novu sesiju.

- [ ] **Step 1: Testovi koji padaju:**

```python
from simli import should_renew  # noqa: E402
check("mlada sesija se ne obnavlja", should_renew(600, 3600, 30), False)
check("stara, ali LUMI prica", should_renew(3400, 3600, 0.5), False)
check("stara i tisina: obnovi", should_renew(3400, 3600, 3.0), True)
```

Za `deliver`: lažni avatar čiji `send_audio` prvi put vraća False, a `wait_until_ready` vraća True. Lažni `voice.play_pcm` se tada **ne** zove, a `send_audio` je pozvan dvaput.

- [ ] **Step 2:** Pokreni test. Očekivano: FAIL (ImportError).
- [ ] **Step 3: Implementacija.**
  - `_renew_when_old` se pokreće u `_session` kao drugi zadatak pored `watcher` i otkazuje se u `finally`.
  - `deliver`: kad `send_audio` vrati False i `avatar.viewer_present.is_set()`, prvo `await avatar.wait_until_ready(AVATAR_RETRY_SECONDS)`, pa još jedan `send_audio`. Tek onda zvučnici.
- [ ] **Step 4:** Pokreni `test_sims_stage.py`. Očekivano: prolazi.

### Task 6: Popravka koja već traje se ne bira ponovo

**Files:**
- Modify: `src/simsbot/lead.py` (`_confirm` na `krenulo`; nov filter u `_moment` pored `_without_hopeless`)
- Test: `tests/sims/test_sims_strim1.py`

**Interfaces:**
- Produces: `REPAIR_STARTED_GAME_MINUTES = 30` i `LumiLead.repair_started: dict[str, int]` (id radnje → minut igre)
- Produces: `LumiLead._without_running_repairs(shown: list[dict], doing: list[str], queue: list[str], minutes: int | None) -> list[dict]`. Izbacuje `is_fixing` radnju ako se njen `action` nalazi u `doing` ili `queue`, ili ako je njen `id` u `repair_started` mlađi od 30 min igre. Situacija `task-repair` (nedovršena popravka) i dalje radi posle tih 30 min.

- [ ] **Step 1: Testovi koji padaju:**

```python
FIX_WC = {"id": "810:34928:0", "action": "object Repair Toilet", "object": "toiletC 02", "distance": 2.0}
b = new_brain()
check("popravka u toku se ne nudi", FIX_WC["id"] in ids(b._without_running_repairs([FIX_WC, TV], ["object Repair Toilet"], [], 600)), False)
b.repair_started[FIX_WC["id"]] = 590
check("upravo krenula: ne nudi se", FIX_WC["id"] in ids(b._without_running_repairs([FIX_WC, TV], ["sim-stand"], [], 600)), False)
check("posle 40 min: nudi se", FIX_WC["id"] in ids(b._without_running_repairs([FIX_WC, TV], ["sim-stand"], [], 630)), True)
```

- [ ] **Step 2:** Pokreni test. Očekivano: FAIL.
- [ ] **Step 3:** Implementiraj. U `_confirm`, na `outcome.get("ok")` za radnju koja je `is_fixing`, upiši `self.repair_started[id] = game_minutes(state)`. Filter se poziva u `_moment` odmah posle `_without_hopeless`.
- [ ] **Step 4:** Pokreni `test_sims_strim1.py` i `test_sims_lead.py`. Očekivano: oba prolaze.

### Task 7: Bez „Goodbye“ ukućaninu

**Files:**
- Modify: `src/simsbot/lead.py` (`_talk_moment`, red ~1966)
- Test: `tests/sims/test_sims_strim1.py`

**Interfaces:**
- Produces: `HOUSEMATE_WRAP_NOTE = "Leave the chat with {names} by simply going to do this; no goodbye needed, you live together."`
- Kad je razgovor sa ukućaninom gotov (`waiting and housemate and self.talk_turns >= TALK_WRAP_EXCHANGES`), `_talk_moment` više ne nudi oproštaj. Vraća `Moment("chore", why, todo, notes + [note, HOUSEMATE_WRAP_NOTE], must=True, key=key)` iz `self._duty(...)` (posao koji čeka). Gost i dalje dobija oproštaj kao i do sada.

- [ ] **Step 1: Test koji pada:**

```python
DIRTY_WC = {"id": "103:8", "action": "toilet Clean", "object": "toiletC 02", "distance": 3.0}
b = new_brain(); b.talk_turns = lead.TALK_WRAP_EXCHANGES
m = moment_c([CHAT_DAVID, GOODBYE_DAVID, DIRTY_WC], people=[DAVID_TALKING], talk={"with": ["901"], "incoming": []}, brain=b)
check("kraj razgovora sa Davidom: posao, ne Goodbye", (m.key, GOODBYE_DAVID["id"] in ids(m.shown)), ("cleaning", False))
```

- [ ] **Step 2:** Pokreni test. Očekivano: FAIL (vraća oproštaj).
- [ ] **Step 3:** Implementiraj.
- [ ] **Step 4:** Pokreni `test_sims_strim1.py` i `test_sims_lead.py` (stari testovi za `talk-turn` prate novo ponašanje samo za ukućane). Očekivano: oba prolaze.

### Task 8: Hitan kvar ide pre gostiju i gladi

**Files:**
- Modify: `src/simsbot/situations.py` (nove funkcije pored `is_puddle`)
- Modify: `src/simsbot/lead.py`: `_moment` (nova grana posle `guarded.forced`, pre `FIRST_ORDER`); `_find_repair` (majstor po predmetu); `mess_note` i `guard` (tekst za hitno); zamena `phone_hired_at` sa `phone_hired`
- Test: `tests/sims/test_sims_strim1.py`

**Interfaces:**
- Produces u `situations.py`:
  - `EMERGENCY_THINGS = ("fridge", "stove", "oven", "cooker", "toilet", "shower", "bathtub", "tub")`
  - `is_emergency_fix(option: dict) -> bool`: `is_fixing(option)` ili radnja „Hire Repair Service“ na predmetu, kad ime predmeta (`object`, mala slova) sadrži nešto iz `EMERGENCY_THINGS`. Uvek True za zamenu izgorelog (`{"replace","burnt"} <= words`).
  - `is_big_puddle(option: dict) -> bool`: `is_puddle(option)` i `"large"` u radnji ili predmetu.
- Produces u `lead.py`:
  - `EMERGENCY_NOTE = "This cannot wait, not for guests and not for food: fix it now. Repair if it is plumbing, the repair service (phone or the object's Hire Repair Service) for electronics, Replace for anything burnt. Mop a big puddle. Say out loud what broke."`
  - `LumiLead._emergency_moment(shown: list[dict], name: str, minutes: int | None, state: dict) -> Moment | None`. Ponuda: `is_emergency_fix` i `is_big_puddle` iz `shown`. Ako u `shown` nema bezbednog izlaza za pokvareni hitan predmet, onda telefon (Services) za predmete iz `situations.phone_exits` koji su hitni i nisu u `phone_hired` mlađem od `HIRE_WAIT_GAME_MINUTES`. Vraća `Moment("chore", f"{the thing} is broken and {name} cannot live without it.", todo, notes + [EMERGENCY_NOTE], must=True, key="emergency:" + _thing_id(todo[0]), interrupt=True)`, ili None.
  - `LumiLead.phone_hired: dict[str, int]` (ime predmeta → minut igre) menja `phone_hired_at`. Upisuje se tamo gde se sada upisuje `phone_hired_at`, za predmet iz napomene.
  - `mess_note(mess, minutes=0, urgent=False)`: kad je `urgent`, umesto „Sort it out today once your Sim's needs are fine“ piše „Fix it now.“. `guard` šalje `urgent=True` kad postoji `is_emergency_fix` ili `is_big_puddle` u opcijama.

- [ ] **Step 1: Testovi koji padaju** (`== Task 8: hitni kvarovi ==`):

```python
FIX_FRIDGE = {"id": "791:34935:0", "action": "object Repair Fridge", "object": "fridgeLOW 01", "distance": 3.0}
HIRE_FRIDGE = {"id": "791:40000:0", "action": "object Hire Repair Service", "object": "fridgeLOW 01", "distance": 3.0}
BURNT = {"id": "792:1:0", "action": "fire ReplaceBurntObject", "object": "stoveMinorLOW 01", "distance": 2.0}
PUDDLE_L = {"id": "793:1", "action": "Puddle Mop Large", "object": "Puddle Large", "obj_type": "Puddle", "distance": 2.0}
PUDDLE_S = {"id": "794:1", "action": "Puddle Mop Small", "object": "Puddle Small", "obj_type": "Puddle", "distance": 2.0}
guest_in = dict(people=[MIA_INSIDE], time=["15:00", 2])
m = moment_c([FIX_FRIDGE, HIRE_FRIDGE, CHAT_MIA], needs={"hunger": 25}, **guest_in)
check("frizider + gost + glad 25: hitno, majstor", (str(m.key).startswith("emergency"), HIRE_FRIDGE["id"] in ids(m.shown), FIX_FRIDGE["id"] in ids(m.shown)), (True, True, False))
check("izgoreo sporet: hitno", str(moment_c([BURNT, CHAT_MIA], **guest_in).key).startswith("emergency"), True)
check("velika bara: hitno", str(moment_c([PUDDLE_L, CHAT_MIA], **guest_in).key).startswith("emergency"), True)
check("mala bara uz gosta: nije hitno", str(moment_c([PUDDLE_S, CHAT_MIA], **guest_in).key).startswith("emergency"), False)
check("ivica pre hitnog", moment_c([FIX_FRIDGE, HIRE_FRIDGE, TOILET], needs={"bladder": 3}).kind, "edge")
check("vrata posle hitnog", str(moment_c([HIRE_FRIDGE, GREET_MIA], people=[MIA_AT_DOOR], time=["15:00", 2]).key).startswith("emergency"), True)
# majstor po predmetu: WC je zvan malopre, frizider sme
b = new_brain(); now = lead.game_minutes(state(time=["15:00", 2]))
b.phone_hired = {"toilet": now - 10}
m = moment_c([FIX_FRIDGE, PHONE_SERVICES], time=["15:00", 2], brain=b)
check("frizider posle majstora za WC: telefon se nudi", PHONE_SERVICES["id"] in ids(m.shown), True)
b.phone_hired = {"fridge": now - 10}
m = moment_c([FIX_FRIDGE, PHONE_SERVICES], time=["15:00", 2], brain=b)
check("majstor za frizider vec zvan: ne zove se ponovo", m is None or PHONE_SERVICES["id"] not in ids(m.shown), True)
check("napomena o neredu: hitno", "Fix it now." in (lead.mess_note({"broken": ["fridge"], "puddles": 0, "dishes": 0}, 0, urgent=True) or ""), True)
```

(Ključ u `phone_hired` je `situations._thing_name(object)`: `"fridgeLOW 01"` → `"fridge"`, `"toiletC 02"` → `"toilet"`.)

- [ ] **Step 2:** Pokreni test. Očekivano: FAIL.
- [ ] **Step 3: Implementacija.**
  - Prvo `situations.py`, pa `phone_hired` (jedino mesto upisa je sada `lead.py:2219`, a čitanja su u `_find_repair`), pa `_emergency_moment`.
  - `_emergency_moment` se poziva u `_moment` posle `guarded.forced` grane i pre `_forget_talk`/`FIRST_ORDER`, kad je `idle or can_switch or eating`. Ne gleda goste (`_chore_keys`), `low` ni `_enjoying`.
  - Na kraju `mess_note`/`guard`.
- [ ] **Step 4:** Pokreni ceo paket: `.venv\Scripts\python.exe tests\sims\run_all.py`. Očekivano: sve prolazi osim starih `m2`/`m3`, koji su padali i pre (vidi memoriju dana C). Zlatne promptove osvežiti samo ako je razlika nova napomena.
- [ ] **Step 5: Proba u igri.** Ovo radi korisnik, na `LUMI test` sa lažnim chatom, 20–30 min. Proverava se:
  - pokvaren predmet (Build mode → slomiti frižider ili dozvoliti da se pokvari) dok je gost unutra: popravka ili majstor u roku od jednog poteza;
  - kucanje dok se Ervin tušira sa higijenom ispod 15: tuš se ne prekida;
  - posle 60 min nema praznog lica.

  Posle probe se čitaju logovi **počev od kuće** (kvarovi, bare, požar i pauze kroz vreme), pa tek onda brojke.
- [ ] **Step 6: Commit (tek kad korisnik odobri):**

```bash
git add src/simsbot/lead.py src/simsbot/situations.py src/worn.py src/stage.py src/brain.py src/simli.py src/speech.py tests/sims/test_sims_strim1.py tests/sims/test_sims_stage.py tests/sims/test_sims_lead.py tests/sims/run_all.py docs/superpowers/plans/2026-12-04-posle-prvog-strima.md
git commit -m "Popravke posle prvog strima 3.12: hitni kvarovi, gosti, pozar, fraze, avatar"
git push
```
