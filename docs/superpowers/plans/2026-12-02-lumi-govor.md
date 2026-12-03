# LUMI govor (posle probe 2.12.) — plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** LUMI na strimu zvuči kao čovek, priča i o stvarima van igre, ima doslednu ličnost, zna šta se u igri dešava i nikad ne čita brojeve.

**Architecture:** Nov veliki fajl ličnosti (`persona/lumi.md`) se dodaje na oba sistemska prompta (chat i igra) preko `Persona(path, lore=...)`. Govor u tišini postaje kraći i pola tema je van igre. Izlizane reči i filter brojeva važe za svaki izgovoren red (igra, chat, tišina). Opis igre za chat i tišinu dobija ljude u kući, poslednje događaje i poslednje radnje.

**Tech Stack:** Python 3.15 (`.venv`), Claude Haiku 5.5, string.Template promptovi u `prompts/`, testovi kao skripte u `tests/sims/` (pokreće ih `tests/sims/run_all.py`).

**Spec:** predlog iz razgovora 2.12. (tačke A, B, C, D) sa izmenama korisnika:
- B: ne mali fajl, nego **veliki** opis LUMI: sve njene osobine, šta joj se dešava, šta voli i šta ne voli.
- D: Ervin **sme i treba da flertuje**. Ostaje samo: brojevi se nikad ne izgovaraju.
- Ruke (E) nisu u ovom planu.

## Global Constraints

- Ništa ne ide u git bez pitanja korisnika; commit kao dule63 `<134781227+dule63@users.noreply.github.com>`, pa push.
- Fajlovi zadržavaju svoje prelome redova (deo fajlova je CRLF); patch skripte čitaju i pišu bajtove.
- Heredoc u Bash alatu jede `\\`: skripte sa obrnutom kosom crtom pisati Write alatom.
- Promptovi: nova verzija = nov fajl `prompts/<ime>.vN.md` + pokazivač u `prompts/registry.json` + red u dnevniku `prompts/README.md`; zlatni testovi se osvežavaju sa `tests\sims\test_sims_prompts.py --update`.
- Pravila igre (`src/simsbot/lead.py` red prioriteta, gosti, kućni red) se ne menjaju.
- Bez vulgarnosti i seksualnog sadržaja; romansa je slatka i pristojna.
- `VOICE_MODEL=eleven_flash_v2_5` ostaje (korisnik je izabrao); ne predlaže se `eleven_v3`.

## Review Focus

1. Chat poruka stigne dok LUMI priča u tišini → šala je kratka (najviše 30 reči, ~8 s na 0.95), pa odgovor ne kasni 20 s kao 2.12. (test dužine u Task 3).
2. Ista reč u igri, pa u chatu, pa u tišini → posle trećeg puta je izlizana u sva tri (test u Task 2).
3. Rečenica sa brojem koji nije potreba ("friendship score 83", "skill 10", "level 3", "57%") → ta rečenica se ne izgovara, ostale ostaju (test u Task 1).
4. Persona fajl `persona/lumi.md` nedostaje ili je prazan → bot radi dalje sa starom personom i jednom upozori (test u Task 4).
5. Gost otišao pa došao novi → opis igre ne meša ko je sada u kući (test u Task 6).

---

### Task 1: Brojevi se nikad ne izgovaraju

**Files:**
- Create: `src/spoken.py`
- Modify: `src/simsbot/lumi.py` (`_STAT`, `tidy_say` koriste `spoken.drop_numbers`), `src/brain.py` (`_complete` posle `clean_for_speech`)
- Test: `tests/sims/test_sims_talk.py`

**Interfaces:**
- Produces: `spoken.drop_numbers(text: str) -> str` — izbacuje svaku rečenicu koja čita stat; vraća "" ako ne ostane ništa.

- [ ] **Step 1: Testovi** (u `test_sims_talk.py`, odeljak "brojevi"):

```python
check("friendship score", drop_numbers("David's got his heart on his sleeve and a 83 friendship score to prove it."), "")
check("vestina", drop_numbers("Cooking skill ten and still burnt. Iconic."), "Iconic.")
check("nivo", drop_numbers("Level 3 charisma, level 0 shame. He tries."), "He tries.")
check("procenat", drop_numbers("Fun at 57% is a cry for help. TV time."), "TV time.")
check("potreba kao do sada", drop_numbers("Fun is 26 and food is 32, cooking now. This man bores me."), "This man bores me.")
check("sat i novac ostaju", drop_numbers("Bed at 11 with 500 simoleons, like a legend."), "Bed at 11 with 500 simoleons, like a legend.")
check("chat odgovor bez brojke stata", asyncio.run(fake_brain("Fun is at 4. Rough day.").respond("a", "b", [])), "Rough day.")
```

- [ ] **Step 2:** `.venv\Scripts\python.exe tests\sims\test_sims_talk.py` → FAIL (`spoken` ne postoji).
- [ ] **Step 3:** `src/spoken.py` sa `drop_numbers`. Rečenica se izbacuje kad u njoj stoji broj (cifre ili reči one..hundred) uz: ime potrebe (hunger, food, bladder, energy, fun, social, hygiene), `friendship`, `romance`, `relationship`, `score`, `skill`, `level`, ili znak `%`. Imena veština iz `state["skills"]` nisu potrebna — "skill"/"level" + broj je dovoljno. `tidy_say` i `Brain._complete` (svaka vrsta: reply, idle, event) zovu `drop_numbers`; prazan rezultat = ništa se ne izgovara. `_STAT` iz `lumi.py` se briše.
- [ ] **Step 4:** isti test → PASS; `test_sims_turns.py` i `test_sims_chat.py` → PASS.
- [ ] **Step 5:** bez commita (commit tek posle probe, uz pitanje).

### Task 2: Izlizane reči važe za sve što izgovori

**Files:**
- Modify: `src/stage.py`, `src/brain.py`, `src/simsbot/lead.py`, `src/sims_bot.py` (`attach_stage`)
- Create: `prompts/chat_reply.v5.md` (kopija v4 + red o izlizanim rečima), registar, dnevnik
- Test: `tests/sims/test_sims_talk.py`, golden `chat_reply*.txt`

**Interfaces:**
- Produces: `Stage.worn_now() -> list[str]` — `worn_words` nad poslednjih 8 izgovorenih redova bilo koje vrste (`selector.context`, `OWN_LABEL`), imena iz opisa igre se ne broje.
- Produces: `Brain.respond(target_user, target_text, context, game="", worn=()) -> str | None`; polje `$worn` u `chat_reply.v5` ("Worn out, do not use: $worn").
- Produces: `LumiLead.worn_feed: Callable[[], list[str]] | None`; kad postoji, njen rezultat se spaja sa `worn_words(history)` u napomenu poteza. `SimsBot.attach_stage` postavlja `brain.worn_feed = stage.worn_now`.

- [ ] **Step 1: Testovi:**

```python
st = make_stage()
for kind, text in (("game", "That plate is a suspect."), ("chat", "Every suspect lies."), ("idle", "My top suspect is the fridge.")):
    st.selector.add_own(text)
check("izlizano preko igre, chata i tisine", "suspect" in st.worn_now(), True)
asyncio.run(brain.respond("dule63", "hi", [], "", ["suspect"]))
check("chat odgovor dobija izlizane reci", "do not use: suspect" in sent[-1]["messages"][0]["content"], True)
lead = new_brain(); lead.worn_feed = lambda: ["suspect"]
check("potez u igri dobija izlizane reci sa strima", any("suspect" in n for n in turn_notes(lead)), True)
```

(`turn_notes(lead)` = pomoćna funkcija u testu: jedan `lead.decide` sa slobodnim Simom i snimanje `notes` iz prompta koji ode `Recorder`-u iz `scripts/replay_turn.py`.)

- [ ] **Step 2:** test → FAIL.
- [ ] **Step 3:** Implementacija po Interfaces; `Stage._reply` i `Stage._idle_line` šalju `self.worn_now()`.
- [ ] **Step 4:** `test_sims_talk.py`, `test_sims_prompts.py --update`, pa `test_sims_prompts.py`, `test_sims_stage.py` → PASS.

### Task 3: Kraći, razgovorni govor i brzina 0.95

**Files:**
- Create: `prompts/chat_idle.v3.md`, registar, dnevnik
- Modify: `src/brain.py` (`IDLE_MAX_WORDS = 30`), `.env` (`VOICE_SPEED=0.95`), `.env.example` (komentar: preporuka 0.95)
- Test: `tests/sims/test_sims_talk.py`, golden `chat_idle.txt`

**Interfaces:**
- Consumes: `$worn` iz Task 2 (isto polje i u `chat_idle.v3`).

- [ ] **Step 1: Testovi:**

```python
check("tisina: najvise 30 reci", len(asyncio.run(fake_brain(" ".join(["word"] * 45) + ".").idle("M.", [], 1.0)).split()) <= 30, True)
check("v3 trazi 8-20 reci", "8 to 20 words" in brain._build_idle_prompt("M.", [], 1.0), True)
```

- [ ] **Step 2:** FAIL.
- [ ] **Step 3:** `chat_idle.v3` umesto "15 to 28 words" kaže: "8 to 20 words, like talking, not like a written joke: a reaction, a question to chat, a half-finished thought, a laugh. One idea." Ostala pravila iz v2 ostaju. `.env`: `VOICE_SPEED=0.95`.
- [ ] **Step 4:** PASS; `test_sims_prompts.py --update` i provera razlike u `golden/chat_idle.txt`.

### Task 4: Veliki fajl ličnosti `persona/lumi.md`

**Files:**
- Create: `persona/lumi.md`
- Modify: `src/persona.py` (`Persona(path, lore=LORE_PATH)`), `src/brain.py`, `src/simsbot/lumi.py` (oba koriste lore), `persona/streamer.md` i `persona/sims.md` (izbaciti "investigation/ranking" kao stalne fore; "Who you are" upućuje na lore)
- Test: `tests/sims/test_sims_talk.py`

**Interfaces:**
- Produces: `persona.LORE_PATH = REPO_ROOT / "persona" / "lumi.md"`; `Persona(path=PERSONA_PATH, lore: Path | None = None)`; `text()` vraća `osnova + "\n\n" + lore` (lore = sve ispod `---`), ponovo čita oba kad se promene. Lore koji ne postoji ili je prazan: samo osnova i jedno upozorenje u logu.

- [ ] **Step 1: Testovi:**

```python
p = Persona(TMP_BASE, lore=TMP_LORE)
check("lore se dodaje", p.text().endswith("Loves rain."), True)
TMP_LORE.write_text("# opis\n---\nHates mornings.\n", encoding="utf-8"); os.utime(TMP_LORE, (1, 2e9))
check("lore se cita ponovo", p.text().endswith("Hates mornings."), True)
check("lore ne postoji: radi bez njega", Persona(TMP_BASE, lore=TMP / "nema.md").text(), BASE_TEXT)
check("pravi lore: dovoljno veliki", len(Persona(lore=LORE_PATH).text()) - len(Persona().text()) > 8000, True)
check("pravi lore: ima sve delove", all(h in LORE_PATH.read_text(encoding="utf-8") for h in LORE_SECTIONS), True)
```

`LORE_SECTIONS` u testu = naslovi ispod.

- [ ] **Step 2:** FAIL.
- [ ] **Step 3: Napisati `persona/lumi.md`** (engleski ispod `---`, srpski opis iznad; oko 2.500–3.500 reči). Obavezni naslovi, svaki sa konkretnim, doslednim činjenicama:
  - `## Who LUMI is` — ime, AI strimerka, kako sebe vidi, odnos prema tome što je AI, godine "strimovanja" (izmišljene, nikad ne priznaje).
  - `## Personality` — slatka na zvuk, drska u sadržaju; vrline, mane, šta je nervira, kad je meka.
  - `## How she talks` — ritam, tipične reakcije, kako se smeje, kad ćuti, kako se ne ponavlja; zabranjene šablone ("X, so Y", "Okay chat").
  - `## Likes` i `## Dislikes` — po kategorijama: hrana i piće, muzika, filmovi i serije, igre, internet i memovi, životinje, vreme i godišnja doba, mesta, sitnice iz svakodnevice. Svaka stavka sa jednim kratkim "zašto".
  - `## Hot takes` — 15–20 malih, bezopasnih mišljenja koja brani kao da su važna.
  - `## Her life` — šta "radi" kad nije strim, njena izmišljena svakodnevica kao AI, trenutni "događaji" (npr. hobi koji uči, nešto što čeka), snovi i planovi za kanal.
  - `## Stories she tells` — 10–15 kratkih "istinitih" priča iz "godina strimovanja", za pozivanje.
  - `## Chat and viewers` — kako se odnosi prema gledaocima, lurkerima, novima, onima koji je zadirkuju; šta pamti.
  - `## Games` — igre koje "voli" i kojih se plaši, kako gleda na Sims.
  - `## Boundaries` — teme koje izbegava i kako ih skreće (politika, religija, stvarni ljudi, tuđi izgled); nikad seksualno ni vulgarno.
  - `## Consistency` — "Ovo su činjenice o tebi: ne menjaj ih; ako nešto nije ovde, izmisli malo i ostani pri tome."
- [ ] **Step 4:** testovi → PASS. **Kontrolna tačka: korisnik čita `persona/lumi.md` i menja ga pre Task 5.**

### Task 5: Pola tema u tišini van igre

**Files:**
- Modify: `persona/idle.md`, `src/idle.py` (`StageIdle.next_move`)
- Test: `tests/sims/test_sims_talk.py`

**Interfaces:**
- Consumes: `persona/lumi.md` iz Task 4 (teme se oslanjaju na njega: "a story from Stories she tells", "one of your Likes"...).
- Produces: `idle.GAME_SHARE = 0.5` — dok Sim ne spava, verovatnoća da tema bude `[game]`.

- [ ] **Step 1: Testovi:**

```python
idle = make_idle(); idle.in_game = True; idle.rng = random.Random(1)
picks = [idle.next_move() for _ in range(200)]
check("oko pola o igri", 70 <= sum(p in GAME_MOVES for p in picks) <= 130, True)
real = StageIdle(25.0); real._load()
check("bar 25 tema van igre", sum(not m.startswith(("[game] ", "[sleep] ")) for m in real._moves) >= 25, True)
check("bez obaveznih istraga i rang-listi", sum(("investigation" in m or "ranking" in m) for m in real._moves) <= 1, True)
```

- [ ] **Step 2:** FAIL.
- [ ] **Step 3:** `StageIdle.next_move` prvo bira grupu (`[game]` sa `GAME_SHARE`, inače bez oznake), pa temu u njoj (pravilo "ne ponavlja poslednje 3" ostaje). `StageIdle.rng: random.Random`. `idle.md`: ~30 tema bez oznake (muzika, hrana, filmovi, internet, njen dan, priče, pitanja chatu, "šta bi radio da", igre koje bi volela, hot takes iz lore-a), ~12 `[game]` bez istrage/rang-liste, `[sleep]` ostaje.
- [ ] **Step 4:** PASS.

### Task 6: Zna šta se dešava u igri

**Files:**
- Modify: `src/simsbot/notes.py` (`game_summary`), `src/simsbot/lead.py` (`recent_events`), `src/sims_bot.py` (`_tell_stage`), `prompts/chat_idle.v3.md` i `chat_reply.v5.md` (red o izmišljanju)
- Test: `tests/sims/test_sims_turns.py` (postojeći "opis igre" testovi), `tests/sims/test_sims_talk.py`

**Interfaces:**
- Produces: `LumiLead.recent_events: deque[str]` (maxlen 5), svaki red `"HH:MM tekst"`; puni se iz istog mesta gde i `self.happened`.
- Produces: `game_summary(state: dict, history: list[dict], events: Iterable[str] = ()) -> str` — dodaje: `In the house: David (housemate, Chat), Robin (guest, at the door).` (svi koji nisu prolaznici, sa `doing` iz reda), `Just happened: ...` (poslednja 3 događaja), `Your last moves: 19:02 Invite In (Robin), ...` (poslednje 3 radnje iz `history[*]["did"]` sa `time`).

- [ ] **Step 1: Testovi:**

```python
s = {"name": "Ervin Rogers", "doing": ["sim Chat"], "people": [
    {"name": "Robin Banks", "here": "lot", "at_door": True, "doing": "sim-stand"},
    {"name": "David Rogers", "household": True, "here": "house", "doing": "seating Sit"},
    {"name": "Milo Hu", "here": "street"}]}
out = game_summary(s, [{"say": "x", "did": ["Invite In (Robin)"], "time": "19:02"}], ["19:01 Robin is at the door."])
check("ko je u kuci", "In the house: Robin (guest, at the door), David (housemate, Sit)." in out, True)
check("prolaznik nije u kuci", "Milo" in out.split("In the house:")[1].split(".")[0], False)
check("dogadjaji", "Just happened: 19:01 Robin is at the door." in out, True)
check("poslednje radnje", "Your last moves: 19:02 Invite In (Robin)." in out, True)
check("gost otisao, novi dosao", "Robin" in game_summary(dict(s, people=[{"name": "Liberty Lee", "here": "house"}]), [], []), False)
```

Postojeći testovi u `test_sims_turns.py` se ažuriraju samo ako im se tačan tekst promeni.

- [ ] **Step 2:** FAIL.
- [ ] **Step 3:** Implementacija; v3/v5 dobijaju red: "Only say what the screen description says. No durations ('for ten minutes'), no past days, no guesses about what someone did; if you don't know, ask chat or joke that you don't know."
- [ ] **Step 4:** PASS (`test_sims_turns.py`, `test_sims_talk.py`, `test_sims_prompts.py`).

### Task 7: Flert je dozvoljen

**Files:**
- Modify: `persona/sims.md`, `persona/streamer.md`
- Test: `tests/sims/test_sims_talk.py`

- [ ] **Step 1: Test:**

```python
for path in (SIMS_PERSONA, STREAMER_PERSONA):
    text = path.read_text(encoding="utf-8")
    check(path.name + ": bez zabrane flerta", "no flirting or dating jokes" in text, False)
    check(path.name + ": flert dozvoljen", "Flirting is welcome" in text, True)
```

- [ ] **Step 2:** FAIL.
- [ ] **Step 3:** Rečenicu "Your Sim may be a teenager: no flirting or dating jokes about them, ever." zameniti sa: "Flirting is welcome: when the game offers romance, your Sim can go for it and you cheer, tease and comment like a friend watching a crush. Keep it sweet and clean, never sexual. The game decides who can date whom; never push romance between a teen and an adult." U delu "Social life" pravilo "Romance is sweet and polite" ostaje.
- [ ] **Step 4:** PASS.

### Task 8: Provera na snimku i proba

**Files:**
- Create: `scripts/speech_replay.py` (iz privremenog `voice.py`: snimljena proba → stari i novi redovi; argumenti `--log logs\sims-DATUM.jsonl --from HH:MM --turns 20 --idle 20`)

- [ ] **Step 1:** `.venv\Scripts\python.exe tests\sims\run_all.py` → sve prolazi osim poznatih m2, m3.
- [ ] **Step 2:** `.venv\Scripts\python.exe scripts\speech_replay.py --log logs\sims-2026-12-02.jsonl --from 18:00` → korisniku tabela pre/posle; proveriti ručno: nijedan stat-broj, pola tišine van igre, bez "suspect/case file" u svakom redu, nema izmišljenog trajanja.
- [ ] **Step 3:** korisnik pokreće probu 15 min (`src\sims_bot.py --stream --minutes 15`, kopija `LUMI strim`, izlaz bez čuvanja) i piše u chat.
- [ ] **Step 4:** čitanje logova (`stage-`, `chat-`, `console-`), izveštaj, pitanje za commit.
