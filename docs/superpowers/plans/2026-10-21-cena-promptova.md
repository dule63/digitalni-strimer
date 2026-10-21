# Plan izrade: jeftiniji LUMI pozivi i šabloni promptova

Grana: `cena-promptovi` (radna fascikla `C:\Claude\wt-cena`).

## Cilj

Claude deo strima sa ~$0,32/h na ~$0,02/h, bez gubitka kvaliteta:
prelazak sa `claude-haiku-4-5` na `claude-haiku-5-5`, keširanje persone,
čistiji spisak radnji. Svi tekstovi promptova prelaze u šablone sa
verzijama (`prompts/`), da se svaka izmena prompta meri i može vratiti.

Spec: ovaj plan + razgovor sa korisnikom 2026-10-21 (odluke: šabloni sa
verzijama po skill-u prompt-engineer, Haiku 5.5, keš, čišćenje spiska,
merenje pre/posle). Izveštaj o ceni: Haiku 5.5 je $0,10 / $0,50 po milionu
tokena (ulaz/izlaz), čitanje keša 0,1x ulaza, upis u keš (5 min) 1,25x ulaza,
najmanji keširani prefiks 512 tokena. Haiku 5.5 podrazumevano razmišlja
(adaptive thinking) i to se računa u `max_tokens`.

## Global Constraints

- Bot radi na Pythonu iz `.venv` (3.13). Komentari i docstringovi su na
  srpskom, ASCII bez dijakritika, kao u postojećem kodu.
- Testovi su skripte sa funkcijom `check(label, got, want)` u
  `tests/sims/test_sims_<ime>.py`; novi test se dodaje u `BOT_TESTS` u
  `tests/sims/run_all.py`. Pokretanje: `.venv\Scripts\python.exe tests\sims\run_all.py <imena>`.
- Testovi ne zovu pravi API i ne pomeraju pravi miš.
- Poznato stanje pre izmena: `m2` i `m3` padaju i na `main` (zastareli
  testovi). Ne popravljaju se ovde; svi ostali moraju da prolaze.
- Ne diraj `docs/sims-plan.md` (menja se na drugoj grani).
- Commit u ovoj fascikli (autor je već podešen u repou), poruka na srpskom,
  na kraju poruke red: `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
  Bez push-a.
- Tačne vrednosti: model `claude-haiku-5-5`; cene `(0.10, 0.50)`; faktor
  čitanja keša `0.1`; faktor upisa `1.25`; `thinking={"type": "disabled"}`;
  keš: `{"type": "ephemeral"}` na sistemskom bloku.

### Task 1: Zlatni testovi za sadašnje promptove

Pre bilo kakve izmene zaključaj tačan tekst koji kod danas pravi.

- Novi `tests/sims/test_sims_prompts.py`, dodaj `"prompts"` u `BOT_TESTS`.
- Fascikla `tests/sims/golden/` sa očekivanim tekstovima, napravljenim
  sadašnjim kodom:
  - `chat_reply.txt` — `Brain._build_prompt` sa 3 poruke u kontekstu
    (jedna od LUMI, `OWN_LABEL`) i ciljnom porukom;
  - `chat_reply_empty.txt` — isto, bez konteksta;
  - `chat_idle.txt` — `Brain._build_idle_prompt` (move „ask chat a question",
    tišina 95.4 s);
  - `chat_event.txt` — `Brain._build_event_prompt` („new follower: kuma");
  - `sims_turn_full.txt` — `lead.build_turn_prompt` sa stanjem u kom postoji
    svaki deo: osobine, vreme, raspoloženje, potrebe, novac, veštine,
    raspored, ukućani, „doing" + „auto", „queue" koji čeka, „happened",
    istorija poteza (jedan sa `say`, jedan bez), `why`, `notes`, i 3 opcije
    od kojih dve imaju `distance`;
  - `sims_turn_minimal.txt` — samo ime, bez opcija.
- `Brain` se pravi bez mreže (npr. `Brain(api_key="test")`; ne zove se API).
  Poruke konteksta su `SimpleNamespace(user=..., text=...)`.
- Test poredi izlaz sa fajlom bajt po bajt. Opcija `--update` ponovo piše
  fajlove (samo kad se tekst menja namerno); bez nje se samo poredi.
- Zlatni fajlovi se commituju. Gotovo kad: `run_all.py prompts` prolazi.

### Task 2: Šabloni sa verzijama u `prompts/`

- `prompts/registry.json`: `{"chat_reply": "chat_reply.v1.md", "chat_idle": "chat_idle.v1.md",
  "chat_event": "chat_event.v1.md", "sims_turn": "sims_turn.v1.md"}`.
- Svaki šablon ima isti oblik kao persona fajlovi: iznad reda `---` je opis
  za ljude (čemu služi, spisak polja `$ime`, napomena o verziji), ispod je
  sam tekst sa `string.Template` poljima (`$history`, `$user`, ...).
- `src/prompts.py`:
  - `class PromptError(Exception)`;
  - `class PromptLibrary(root: Path = REPO_ROOT / "prompts")` sa
    `render(name: str, **fields) -> str`; registar i šabloni se ponovo čitaju
    kad im se promeni vreme izmene (kao `Persona`); nepoznato ime ili polje
    koje nedostaje daje `PromptError` sa imenom šablona i polja;
  - modulski `render(name, **fields)` koji koristi jednu zajedničku biblioteku.
- `src/brain.py`: tri `_build_*` metode prave tekst preko `render`
  (`chat_reply`, `chat_idle`, `chat_event`); tekst `SPOKEN_FORMAT` prelazi u
  šablone (konstanta se briše ako više nije potrebna).
- `src/simsbot/lead.py`: `build_turn_prompt` u kodu pravi samo delove
  (blok stanja, „what just happened", istorija, napomene, spisak) i sklapa ih
  šablonom `sims_turn`. Uslovni delovi ostaju u kodu; fiksne rečenice idu u
  šablon gde god to ne lomi tačan tekst.
- `prompts/README.md`: kako radi, kako se pravi nova verzija (kopija u
  `.vN+1.md`, izmena u registru, unos u dnevnik), i tabela „Dnevnik izmena"
  sa kolonama: šablon, verzija, datum, problem, hipoteza, izmena, pre/posle
  (tokeni, ispravnost), uslov za vraćanje. Prvi unosi: v1 = „tekst prenet iz
  koda bez izmena" za sva četiri šablona.
- Testovi u `test_sims_prompts.py`: zlatni testovi iz Task 1 prolaze bez
  `--update`; polje koje nedostaje daje `PromptError`; u privremenoj
  fascikli promena registra na `v2` fajl daje novi tekst bez restarta;
  izmena šablona se vidi posle promene vremena izmene.

### Task 3: Haiku 5.5, keš i tačna cena

- `src/simsbot/lumi.py`:
  - `MODEL = "claude-haiku-5-5"`, `PRICE_PER_MTOK = (0.10, 0.50)`, nove
    konstante `CACHE_READ_FACTOR = 0.1`, `CACHE_WRITE_FACTOR = 1.25`;
  - `_call`: `system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]`,
    `thinking={"type": "disabled"}`; `MAX_TOKENS` ostaje 300;
  - `usage` postaje 4 broja: ulaz, izlaz, `cache_read_input_tokens`,
    `cache_creation_input_tokens` (preko `getattr(..., 0)` i `or 0`, da radi i
    kad polja nema); brojači `cache_read_tokens` i `cache_write_tokens`;
    `cost()` računa: ulaz × cena + izlaz × cena + čitanje × cena ulaza × 0.1 +
    upis × cena ulaza × 1.25;
  - `log_turn` upisuje `"tokens": [ulaz, izlaz, citanje, upis]`;
  - odbijen odgovor: u `take()`, pre provere `turn is None`, ako je
    `stop_reason == "refusal"`: `self._not_before = now + ERROR_BACKOFF_SECONDS`,
    poruka „LUMI je odbila ovaj potez (refusal) - nova proba za 30 s." i
    povratak `{"failed": "odbijeno"}` (bez tihog ponovnog pitanja).
- `src/brain.py`: `MODEL = "claude-haiku-5-5"`, isti keširani sistemski
  blok i `thinking={"type": "disabled"}`; brojanje keš tokena;
  `usage_summary()` po ceni Haiku 5.5 sa kešom (isti faktori).
- `scripts/preflight.py`: `CLAUDE_PER_HOUR = 0.05` (komentar: Haiku 5.5,
  LUMI u igri ~$0,02 + chat ~$0,02); probni poziv dobija i
  `thinking={"type": "disabled"}`.
- Testovi:
  - `test_sims_turns.py`: lažni klijent pamti argumente poziva i vraća
    `usage` sa keš poljima; proveri model, sistem kao lista sa
    `cache_control`, isključeno razmišljanje, zapis tokena u logu, `cost()`
    sa kešom (npr. 2000/30/1500/0 → tačan iznos), i da posle `refusal`
    nema novog pitanja pre 30 s;
  - novi `tests/sims/test_sims_chat.py` (dodaj `"chat"` u `BOT_TESTS`):
    lažni `AsyncAnthropic` (`messages.create`), `asyncio.run(brain.respond(...))`;
    proveri model, keširani sistem, isključeno razmišljanje, da se tekst
    čita iz `text` blokova i kad ispred stoji `thinking` blok, i
    `usage_summary()`.

### Task 4: Čistiji spisak radnji

- `src/simsbot/lead.py`: nova funkcija
  `tidy_options(options: list[dict], strings, sim_name: str | None) -> list[dict]`.
  Tekst opcije je isti kao u `build_turn_prompt`
  (`option.get("text") or option_text(option, strings, sim_name)`). Izbacuje:
  - tekst sa `{` ili `}` (nepopunjen deo teksta igre, npr. `Harvest …}…}`);
  - tekst koji sadrži `placeholder` (bez obzira na mala/velika slova);
  - predmet `Object Spawner` (u tekstu ili u `option["object"]`);
  - ponovljen isti tekst (ostaje prvi, najbliži).
  Redosled ostalih se ne menja.
- U `_moment` se primenjuje na `guarded.shown` pre sečenja na
  `MAX_OPTIONS_SHOWN` (ime je `name` iz `_moment`, `strings` je
  `self.player.strings`).
- Testovi u `test_sims_lead.py` sa primerima iz pravog prompta:
  dva puta „Cook: Garden Salad (Crisponix Budget Dee-Lux, fridge)" → jednom;
  „Harvest …}…} (Mushroom Plant)", „Dispose of Dead Plant (Object Spawner 37)",
  „Dig (dirtMoundGENdirt placeholder name)" izbačeni; „Harvest All
  (Mushroom Plant)" i „Dispose of Dead Plant (Mushroom Plant)" ostaju; isti
  redosled. Plus test da `_moment` šalje očišćen spisak.

### Task 5: Merenje: tokeni u logu i poređenje modela

- `src/brain.py`: `Brain(api_key, model=MODEL, log_dir: Path | None = None)`;
  kad je `log_dir` dat, svaki uspešan poziv dopisuje red u
  `log_dir/brain-YYYY-MM-DD.jsonl`: `{"ts", "model", "kind" (reply|idle|event),
  "tokens": [ulaz, izlaz, citanje, upis], "ms", "chars"}`. `src/main.py` i
  `src/replay.py` daju `LOG_DIR`.
- `src/replay.py`: opcija `--model` (podrazumevano `brain.MODEL`); na kraju
  ispiše `brain.usage_summary()`.
- `scripts/sims_dry_run.py`: opcija `--model` (podrazumevano `lumi.MODEL`) i
  `--save PUTANJA.jsonl` (po primeru: broj primera, model, `say`, `steps`,
  tokeni, ms, da li je odgovor razumljiv). Na kraju sažetak: poziva,
  prosečan ulaz/izlaz, čitanje keša ukupno, cena (`LumiPlayer.cost()`),
  % razumljivih, % `say` do 12 reči. `--prompt N` radi kao i do sada (bez API-ja).
- Novi `scripts/compare_runs.py A.jsonl B.jsonl`: za iste brojeve primera
  ispiše koliko puta se slaže prvi korak, prosečnu dužinu `say` (reči),
  % razumljivih, prosečne tokene i cenu po pozivu za oba fajla.
- Testovi: u `test_sims_chat.py` red u `brain-*.jsonl` posle poziva (privremena
  fascikla); novi deo u `test_sims_prompts.py` ili poseban test pokreće
  `compare_runs.py` na dva mala jsonl fajla iz privremene fascikle i proverava
  ispis (slaganje, dužine). Bez pravog API-ja.
