# Plan izrade: ruke u botu — LUMI bira u prozorima, kursor klikne, mod garantuje

Grana: `r2-0-ziv-kursor` (fascikla `C:\Claude\wt-r2`). Faza R, etapa 1, korak 2
(„LUMI čita prozor"), spojeno sa R2.3 za prozore (kružni meni ostaje za R2.1/R2.2).

## Cilj

Danas ruke (`src/simsbot/hands/`) koristi samo `scripts/hands_probe.py`. Bot
(`src/sims_bot.py`) ne šalje modu `"windows": true`, pa mod prozore događaja
odgovara sam nasumično (`ticker.on_dialog` → `choose_dialog_response`), a pickere
i polja za tekst prikazuje igraču. LUMI prozore nikad ne vidi; u `lead.py` samo
`_notice` pretvori `last_dialog` u „A game window popped up…" za sledeći potez.

Posle ovog koraka, dok radi `sims_bot.py`:

- u botu žive ruke: jedan `HandsWorker` sa `Idler`-om (kursor miruje, ponekad
  miran pokret — interfejs iz popravke „kursor bez drhtanja");
- svaki prozor koji igra otvori (picker uključujući „Cook…" recept + porcija,
  polje za tekst, prozor sa dugmićima) bira LUMI jednim kratkim pozivom: jedna
  rečenica o ponuđenom + broj (+ tekst za polje);
- kursor ne „čita" redove: jednom uđe u prozor, a kad je LUMI odlučila ode na
  njen izbor i klikne; prozor je otvoren oko **5 s** (kratak spisak, dugmići,
  tekst) ili oko **7 s** (recepti i dugi spiskovi);
- ako klik pogodi nešto drugo, ili ruke zakažu/stanu/igra nije u prvom planu,
  **mod sam preda LUMI-in izbor**; mod pre klika zna njen izbor („plan") i
  pogrešan klik u prozoru ne propušta igri;
- igra nikad ne stoji: bot ima rokove, a mod poslednji rok (20 s) i odmah
  odgovara kad bot nestane;
- ruke pamte gde su videle koji red, pa do reda skroluju pravo (bez lutanja
  gore-dole) — popravka poznatog ostatka iz probe.

Obične radnje (jelo, spavanje…) i dalje ubacuje mod (`actions`); klik na predmet
je R2.1/R2.2 — van ovog plana.

## Global Constraints

- Python iz `.venv` za bot; mod (`sims_mod/lumi_sims/`) ostaje **Python 3.7**
  (bez `X | None` anotacija, bez walrus-a, stil `%`), testira se laznom igrom
  `tests/sims/fake_game.py`.
- Komentari i poruke u logu na srpskom, **ASCII bez dijakritika** (kao ostatak
  koda). Identifikatori na engleskom.
- Testovi: `.venv\Scripts\python.exe tests\sims\run_all.py <imena>`; za ovaj plan
  `windows hands popups lead turns prompts`. Pun `run_all.py` pre svakog commita;
  `m2` i `m3` padaju već na `main` — poznata polazna tačka, ne popravljati ovde.
- Testovi **nikad ne zovu pravi API** (lažni klijent kao `FakeMessages` u
  `test_sims_turns.py`) i **nikad ne pomeraju pravi miš** (nikad `WinBackend`,
  nikad `BotHands` u testu — samo lažni backend/oči).
- Drugi agent upravo menja `src/simsbot/hands/input.py`, `idle.py` i
  `tests/sims/test_sims_hands.py` (kursor bez drhtanja). Ovaj plan koristi samo
  njihove javne interfejse: `Hands(backend, rng)` (`ready()`, `watch()`,
  `release()`, `move_to`, `click`, `scroll`, `on_player`, `backend.now()/sleep()`),
  `HandsStopped`, `PLAYER_QUIET_SECONDS`, `Idler(hands, area).step`,
  `HandsWorker(idle=...)`. `input.py`/`idle.py` se ovde **ne menjaju**. Pre izmene
  `test_sims_hands.py` proveri (`git log --oneline -5`) da je commit „kursor bez
  drhtanja" već u grani.
- Trošak: **jedan** LUMI poziv po prozoru, `claude-haiku-5-5`, isti keširani
  sistemski blok (persona) kao potez, `max_tokens` 150, bez razmišljanja. Nov
  prompt je šablon sa verzijom u `prompts/` + zlatni test + red u dnevniku
  `prompts/README.md`.
- Commit posle svakog taska (poruka na srpskom), trailer:
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. **Bez push-a.**

### Task 1: Mod — LUMI-in plan za prozor, ispravka pogrešnog klika, rok kad bot nestane

Fajlovi: `sims_mod/lumi_sims/ticker.py`, `sims_mod/lumi_sims/game_api.py`,
`tests/sims/test_sims_windows.py`.

Postojeće (ne menja se): odgovor bota sa `"windows": true` čini da mod prozor
prikaže i čeka (`_shows_window`); stanje nosi `window` (opis + `events` +
`open_seconds`, šalje se na 1 s i dok igra stoji); odgovor `"window": {"id",
"response", "picks", "text"}` znači „mod, predaj ovo" (`_window_command`); posle
zatvaranja stanje nosi `last_dialog` (`chosen`, `picks`, `typed`, `by`, `events`,
`open_seconds`, `at`).

Novo:

1. **Plan** — nov ključ u odgovoru bota `"window_plan": {"id", "response",
   "picks", "text"}` (isti oblik kao `window`; `response` je `"ok"`, `"cancel"`
   ili broj odgovora). `_handle_reply` ga prosledi u `Ticker._plan_window(plan)`:
   ako je `plan["id"]` otvoren prozor, sačuvaj `window["plan"] = plan` (tačno kako
   je stigao, zbog poređenja u botu) i razrešen odgovor
   `window["plan_response"]` (isto preslikavanje `ok`/`cancel` kao u
   `_window_command`); log `"Prozor %s: LUMI-in plan %s"`. Drugi id → log i
   preskoči. `_attach` u `snap["window"]` dodaje `plan=window.get("plan")` (potvrda
   botu), `_finish_window` u `last_dialog` dodaje `plan`.
2. **Čuvar klika** — `game_api._dialog_call` prvo sklopi događaj iz argumenata
   (isti kod kao sada, bez `ok`), pa pozove `_DIALOG_EVENTS["guard"]` ako postoji:
   `guard(event) -> bool`. `False` → original se **ne zove**, `callback(dict(event,
   ok=False, ignored=True))`, vrati `False`. Inače kao danas (original, pa
   `callback` sa `ok`). Greška u čuvaru → log i ponašanje kao da je vratio `True`.
   `on_dialog_events(callback, guard=None)` upisuje oba u `_DIALOG_EVENTS` pre
   kačenja (kao `callback` danas, da `lumi.reload` menja ponašanje bez restarta);
   `ticker._hook_dialogs` prosleđuje `_on_dialog_guard` (nalazi novi `TICKER` kroz
   `sys.modules`, kao `_on_dialog_event`).
3. `Ticker.guard_dialog_call(event)`: `True` (pusti) ako nema otvorenog prozora,
   id se ne poklapa, nema plana, ili `self._answering` (mod sam predaje). Inače
   poređenje sa planom:
   - `pick`: `list(event["picks"]) != plan["picks"]` → razlika;
   - `text`: `plan["text"]` ima to ime polja i vrednost se razlikuje → razlika;
   - `respond`: `int(event["response"]) != window["plan_response"]` → razlika;
   - `pick_defs` i ostalo: pusti (odluka planera — takvi prozori još nemaju plan
     sa `picks`).
   Na razliku: `window["events"].append({"what": "guard", "got": event})`, log
   `"Prozor %s: klik nije LUMI-in izbor (%s) - mod predaje plan"`, pa
   `self._answer(window, plan_response, plan["picks"], plan["text"], "ispravka klika")`
   i vrati `False`. Tako se u igru nikad ne upiše ništa što LUMI nije izabrala
   (i kad igrač sam klikne dok plan postoji — kao u dogovoru „šta je trebalo
   kliknuti, uradi mod").
4. **Rokovi** — `_open_window` pamti `window["test"] = True` ako je prozor iz
   `lumi.window` (vrednost `self.test_window` pre brisanja). Nova konstanta
   `WINDOW_BOT_MAX_SECONDS = 20.0`. U `_window_tick`:
   - `limit = WINDOW_MAX_SECONDS if window["test"] else WINDOW_BOT_MAX_SECONDS`;
     istekao → ako postoji plan `self._answer(window, plan_response, picks, text,
     "istekao rok - LUMI-in izbor")`, inače `_answer_by_rule` (kao danas);
   - ne-probni prozor i `self.bridge.connected is False` → isto odmah (razlog
     `"bot nestao"`). Ako `_answer` ne uspe, prozor ostaje igraču (`self._window =
     None`, kao `_answer_by_rule`).
5. Docstring na vrhu `ticker.py` („Prozore igre sa izborom … mod odmah odgovara
   sam") dopuni: uz bot sa rukama prozor čeka LUMI i ruke, mod čuva plan i rok.

Testovi (`tests/sims/test_sims_windows.py`, nov blok posle „bot nalozi"):

- plan stigne → sledeće stanje ima `window["plan"] == plan`; plan za drugi id se
  preskače;
- `SERVICE.dialog_pick_result(id, [3])` uz plan `picks [5]` → igra dobija `[5]`
  i `accepted` True, `last_dialog["by"] == "mod"`, u `events` postoje `ignored`
  i `guard`; `last_dialog["plan"] == plan`;
- tačan klik (`[5]` pa `respond OK`) → prolazi kao danas, `by == "player"`, nema
  `ignored`;
- klik na Cancel uz plan `ok/[5]` → mod preda `[5]` + OK;
- polje za tekst: igra dobije tekst iz plana, ne otkucan pogrešan;
- bez plana sve kao danas (postojeći testovi nepromenjeni);
- ne-probni prozor (`school_dialog` uz `"windows": true`): `opened -= 21` sa planom
  → odgovoren planom, u logu „istekao rok - LUMI-in izbor"; bez plana → pravilo;
  probni prozor i dalje čeka 90 s;
- `T.bridge.connected = False` dok je ne-probni prozor otvoren → odgovoren na
  sledećem otkucaju.

Gotovo kad: `run_all.py windows dialogs reload` prolazi; ostali mod testovi
nepromenjeni.

### Task 2: Ruke pamte gde je red; kratak pogled umesto čitanja

Fajlovi: `src/simsbot/hands/windows.py`, nov `tests/sims/hands_fakes.py`,
`tests/sims/test_sims_hands.py`.

1. Premesti iz `test_sims_hands.py` u `tests/sims/hands_fakes.py` (bez izmena):
   `GAME`, `CHAR`, `line`, `Clock`, `FakeBackend`, `FakePicker`,
   `text_window_image`, `FakeTextWindow`, `FakeEyes`, `setup`, `RECIPES`, `SIZES`;
   `test_sims_hands.py` ih uvozi (`from hands_fakes import ...`, uz
   `sys.path.insert(0, str(Path(__file__).parent))`). Ovo radi tek kad je commit
   „kursor bez drhtanja" u grani.
2. `WindowHands` (jedna instanca po prozoru) dobija:
   - `self.offset = 0` — zarezi točkića skrolovani nadole od otvaranja prozora;
   - `self.seen: dict[int, int] = {}` — redni broj reda u `rows` → `offset` na
     kom je poslednji put viđen;
   - `_remember(view, rows)` — za `_visible_rows(view, rows)` upiše
     `seen[index] = self.offset`; zove se posle **svakog** `_look` u `browse`,
     `glance` i `_locate`;
   - `_scroll(notches) -> View` — `hands.scroll(notches)`, `SETTLE_SECONDS`,
     novi pogled; `offset -= notches` (scroll(-3) = nadole = +3) **samo ako se tekst
     promenio** (`_texts` pre/posle), inače je kraj spiska i offset ostaje. Svi
     skrolovi u `browse` i `_locate` idu kroz `_scroll`.
3. `_locate(target, rows)` redom:
   1. pogled + `_remember`; nađen → mesto;
   2. `wanted` = indeks `target.below or target.text` u `rows` (po
      `screen.normalize`); ako je u `seen` i `seen[wanted] != offset`: skroluj
      **pravo** ka tom offsetu (koraci po `SCROLL_NOTCHES`, poslednji korak ostatak,
      znak po smeru), posle svakog koraka `pick`; nađen → mesto. Ne nađe na
      zapamćenom mestu → korak 3;
   3. današnje traženje (pogled `scale=2`, pa skrol na stranu po indeksu).
4. Nova `glance(rows) -> int`: jedan pogled + `_remember`; ako se vidi bar jedan
   red, kursor jednom (`hands.move_to`) ode pored srednjeg vidljivog reda
   (`x + rng.randint(20, 120)`, `y + rng.randint(-4, 6)`); bez reda (dugmići) — bez
   pokreta. Ništa ne klikće, ne skroluje. Vraća broj viđenih redova. Ovo bot
   koristi umesto `browse` (korisnik: kursor ne mora da prelazi preko redova).
   `browse` ostaje za `hands_probe.py`.
5. `solve`: pre svakog klika `if self.is_closed(): return Outcome(True, "zatvoren
   pre klika", self.steps)` — da kursor ne klikne u svet kad je mod već predao.

Testovi (`test_sims_hands.py`, nov blok „== spisak: pamti gde je red =="):

- `browse(RECIPES, ...)` do kraja spiska, pa `solve` za „Garden Salad"/„Single
  Serving": svi skrolovi posle `browse` su nagore (`+`), njihov zbir je jednak
  zbiru skrolova nadole u `browse` (± jedan korak zbog kraja spiska), nema
  skrola nadole, nema pogleda `scale=2` (`FakeEyes` neka beleži `scale`);
- red viđen u sredini (`seen` na offsetu 3) se nađe posle tačno jednog
  usmerenog skrola;
- `glance`: tačno jedan pogled, najviše jedan `move_to`, nema `down/up/wheel`;
  kod `FakeTextWindow` (bez redova) nema pokreta;
- `solve` sa `is_closed` koji je odmah `True` → nema nijednog `down`.
- svi postojeći testovi prozora prolaze.

Gotovo kad: `run_all.py hands` prolazi.

### Task 3: LUMI-in odgovor za prozor — poziv, šablon, zlatni test

Fajlovi: `src/simsbot/lumi.py`, nov `src/simsbot/window_lead.py` (samo čiste
funkcije u ovom tasku), `prompts/sims_window.v1.md`, `prompts/registry.json`,
`prompts/README.md`, `tests/sims/test_sims_prompts.py`, `tests/sims/golden/`.

1. `lumi.py`:
   - `class LumiPick(BaseModel)`: `say: str` („What LUMI says out loud about what
     the window offers. One short line, at most 12 words. Empty string when it is
     not worth a comment."), `choice: int` („Number of the option to pick."),
     `text: str` („Only when the window has a text field: what to type, at most 3
     words. Otherwise empty string.").
   - Konstante: `WINDOW_MAX_TOKENS = 150`, `WINDOW_RESULT_MAX_AGE_SECONDS = 10.0`.
   - `ThreadPoolExecutor(max_workers=2)` — prozor ne čeka iza poteza.
   - `_call(system, prompt, shown, game_time, output_format=LumiTurn,
     max_tokens=MAX_TOKENS)`; sve ostalo isto (isti keširani sistemski blok).
   - Zajednički deo `take()` (fatal/retry/brojanje tokena/refusal/nerazumljiv/
     zakasnio) izdvoj u `_settle(result, now, messages, asked_at, max_age)`; `take()`
     se ponaša **potpuno isto** (testovi `turns` nepromenjeni).
   - `can_ask_window(now)`: klijent postoji, nema `_window_future`,
     `now >= self._not_before`, ispod `MAX_CALLS_PER_HOUR` (deli `_recent_calls`);
     **ne** gleda `MIN_SECONDS_BETWEEN_CALLS` i ne menja `_asked_at` poteza.
   - `ask_window(prompt, shown, game_time, now)` i `take_window(now, messages)` —
     isto kao `ask/take`, sa `_window_future`, `_window_asked_at`, `LumiPick`,
     `WINDOW_MAX_TOKENS`, rok `WINDOW_RESULT_MAX_AGE_SECONDS`.
   - `log_turn`: `steps` = `turn.steps` ako postoji, inače `[turn.choice]`.
2. `window_lead.py` (čiste funkcije, bez niti):
   - `@dataclass class Choice: number: int; label: str; clicks: list[Target];
     response: str | int; picks: list[int] | None; prompt_text: str` — jedna
     stavka koju LUMI vidi, sa onim što ruke kliknu i što mod predaje.
   - `offer(window, strings) -> list[Choice]`:
     - `picker`: redovi sa `enabled` i čitljivim imenom (`loc_text(name)` ili
       `sim` ili `loc_text({"key": def})`, kao `hands_probe._plan`), najviše
       `MAX_WINDOW_OPTIONS = 80`; recept (`serving`) → `clicks=[Target(name),
       Target(serving, below=name)]`, `prompt_text` „Garden Salad - Single Serving,
       3 simoleons"; običan red → `[Target(name)]`; `response="ok"`,
       `picks=[row["id"]]`. Pickeri sa `min_selectable > 1` → prazna lista
       (odluka planera: višestruki izbor još ne).
     - `choice`: svaki `choices[]` sa čitljivim `label` → `[Target(label,
       button=True)]`, `response=id`, `picks=None`.
     - `text`: isto kao `choice` (dugmići), tekst ide posebno.
   - `rows_for_hands(window, strings) -> list[str]` — imena redova bez ponavljanja,
     redom (kao `names` u `hands_probe._plan`).
   - `fallback(window, choices) -> Choice | None` (odluka planera): `picker` → prva
     stavka; `choice`/`text` → dugme `cancel_id` ako postoji, inače prvo; nema
     stavki → `None` (mod predaje `cancel`).
   - `clean_text(text) -> str`: samo `[A-Za-z0-9 '-]`, `strip`, najviše
     `TEXT_MAX_CHARS = 24`; prazno → `"LUMI"`.
   - `build_window_prompt(state, window, choices, strings) -> str` →
     `render("sims_window", sim=..., window=..., options=..., ask=...)`:
     - `sim`: `Your Sim: <ime>. Time in game: <hh:mm>, day <d>. Needs: hunger 60, ...`
       (delovi koji postoje u stanju);
     - `window`: `A window popped up in the game: "<naslov>".` + ` It says: "<tekst>"`
       (tekst skraćen na 300 znakova; bez naslova `A window popped up in the game.`);
       za `text` dodaj ` It has a text field.`;
     - `options`: `What it offers:` / `The buttons:` + `1. <prompt_text>` po redu;
     - `ask`: picker `Pick one number from the list.`; dugmići `Pick one button by
       its number.`; tekst `Pick a button, and write what to type in the field: a
       short name, at most 3 words.`
3. `prompts/sims_window.v1.md` — zaglavlje kao `sims_turn.v1.md` (čemu služi, polja
   `$sim $window $options $ask`, napomena o verziji), ispod `---`:

   ```
   $sim

   $window
   $options

   $ask Say one short line about what is on offer, then give the number.
   ```
   `registry.json`: `"sims_window": "sims_window.v1.md"`. `README.md` dnevnik: red
   `sims_window | v1 | 2026-10-22 | LUMI nije videla prozore (mod je birao
   nasumicno) | jedna kratka recenica + broj po prozoru, isti kesirani sistem |
   nov sablon | - | -`.
4. `test_sims_prompts.py`: zlatni `sims_window_recipes.txt` (Cook… sa 2 recepta ×
   2 porcije i cenama), `sims_window_buttons.txt` (događaj iz škole, 2 dugmeta),
   `sims_window_text.txt` (polje + OK/Cancel); provera registra sada očekuje pet
   šablona. Napravi sa `--update`, pa pogledaj tekst u gitu.
5. U `test_sims_turns.py` dodaj kratak blok: `ask_window`/`take_window` sa lažnim
   klijentom (odgovor `LumiPick`) → `output_format.__name__ == "LumiPick"`,
   `max_tokens == 150`, isti `system` blok kao potez sa `cache_control`; prozor se
   pita i kad je potez upravo pitan (nema 8 s razmaka); greška mreže postavi
   `_not_before` pa `can_ask_window` vraća `False`.

Gotovo kad: `run_all.py prompts turns lead` prolazi.

### Task 4: `WindowLead` — tok jednog prozora u botu

Fajlovi: `src/simsbot/window_lead.py`, nov `src/simsbot/hands/jobs.py` (samo
`HandsJob` u ovom tasku), `src/simsbot/lead.py`, nov
`tests/sims/test_sims_popups.py`, `tests/sims/run_all.py` (`"popups"` u
`BOT_TESTS`).

1. `jobs.py`:
   ```python
   @dataclass
   class HandsJob:
       window_id: int
       rows: list[str]                 # natpisi redova, za glance i skrol
       opened: float                   # monotonic: kad je mod otvorio prozor
       move_at: float                  # kursor ne krece ka izboru pre ovoga
       give_up_at: float               # dokle se ceka odluka (go)
       is_closed: Callable[[], bool]
       task: Task | None = None        # puni WindowLead kad je plan potvrdjen
       go: threading.Event = field(default_factory=threading.Event)
       outcome: Outcome | None = None  # puni nit ruku na kraju
   ```
2. `window_lead.py` konstante: `SHORT_OPEN_SECONDS = 5.0`, `LONG_OPEN_SECONDS = 7.0`
   (picker sa `serving` ili više od `SHORT_LIST_ROWS = 12` stavki),
   `MOVE_LEAD_SECONDS = 1.5`, `ANSWER_MAX_SECONDS = 8.0`, `PLAN_ACK_MAX_SECONDS = 3.0`,
   `HANDS_MAX_SECONDS = 16.0`, `CLOSE_CONFIRM_SECONDS = 3.0`,
   `COMMAND_REPEAT_SECONDS = 2.0`.
3. `class WindowLead(lead: LumiLead, hands=None, clock=time.monotonic)` — `hands`
   je bilo šta sa `start(job: HandsJob)` (u testu lažno, u botu `BotHands` iz
   Taska 5). Jedan prozor u isto vreme (mod i tako prati samo jedan). Metoda
   `on_state(state, messages) -> dict` vraća polja za odgovor modu:
   - **uvek** `{"windows": True}` (mod ga čita na svakom odgovoru —
     `visible_windows` bi inače pao);
   - nov `state["window"]` (id koji još nije viđen): `opened = now -
     window["open_seconds"]`, `open_for` 5 ili 7 s, `choices = offer(...)`;
     `messages`: `PROZOR <id> (<type>, <kind>): "<naslov>" - <n> izbora`. Ako
     `player.can_ask_window(now)` i ima izbora → `ask_window(build_window_prompt
     (...))`; inače odmah odluka po `fallback` (poruka „LUMI nije dostupna -
     prozor bira pravilo: <label>"). Ako `hands` postoji i ima izbora sa
     klikovima → `hands.start(HandsJob(id, rows_for_hands(...), opened,
     move_at=opened + open_for - MOVE_LEAD_SECONDS, give_up_at=opened +
     HANDS_MAX_SECONDS, is_closed=...))` odmah (ruke u međuvremenu uđu u prozor);
   - čeka se LUMI: `take_window`; odgovor → `choice` u opsegu → ta stavka, inače
     `fallback` (poruka „LUMI je izabrala nepostojeci broj"); `failed` ili
     `now - opened > ANSWER_MAX_SECONDS` → `fallback`. Posle odluke: poruke
     `LUMI: "<say>"` (posle `tidy_say`) i `  -> prozor: <label>` (+ ` / tekst
     "<x>"`), `player.log_turn(result, "window", say, [label], note)`,
     `lead.note_window(state, say, did)` (vidi tačku 4); plan = `{"id", "response",
     "picks", "text"}` (`text` = `{inputs[0]["name"]: clean_text(...)}` samo za
     `text` prozor); `Task(clicks=choice.clicks, typing=[Typing(text)] ako je tekst,
     rows=...)`;
   - plan se šalje kao `"window_plan"` u svakom odgovoru dok
     `state["window"].get("plan") != plan`; kad se poklopi → `job.task = task;
     job.go.set()`;
   - `"window": plan` (mod predaje) — šalje se najviše na
     `COMMAND_REPEAT_SECONDS`, dok prozor ne nestane, kad god važi jedno:
     nema `hands` ili nema posla za ruke → u `opened + open_for`;
     plan nije potvrđen `PLAN_ACK_MAX_SECONDS` posle odluke;
     `job.outcome` postoji i nije `ok` (ruke stale, natpis nije nađen…);
     `job.outcome.ok` a `last_dialog` za taj id ne stigne za
     `CLOSE_CONFIRM_SECONDS`;
     `now > opened + HANDS_MAX_SECONDS`.
     Dok ruke rade (`job.go` postavljen, `job.outcome is None`) komanda se šalje
     **samo** posle `HANDS_MAX_SECONDS` — da mod ne zatvori prozor ispod kursora.
     Nema izbora uopšte → odmah `{"id", "response": "cancel"}`.
   - `state["last_dialog"]["id"] == id` → kraj: `by == "mod"` → „mod predao
     LUMI-in izbor" (+ razlog ruku ako ga ima), u `events` postoji `ignored` →
     „ruke promasile - mod ispravio na LUMI-in izbor", `by == "player"` → „ruke:
     igra primila LUMI-in izbor", `by == "game"` → „prozor nestao sam". Brojači
     `by_hands`/`by_mod` i poruka `Prozori: N rukama, M mod`. Prozor je nestao iz
     stanja a `last_dialog` ne stiže 5 s → zaboravi ga. `is_closed()` za posao
     vraća `True` od kada `last_dialog` za taj id stigne ili `window` nestane iz
     stanja (zaštićeno `threading.Lock`).
4. `lead.py` (`LumiLead`):
   - `self.window_ids: set` — id prozora koje je rešavao `WindowLead`; u `_notice`
     takav `last_dialog` **ne** dodaje „A game window popped up…" (LUMI je već
     rekla svoje — inače bi to bio još jedan poziv „event");
   - `note_window(state, say, did)` → `history.append({"time": sat, "say": say,
     "did": did})`, `did` npr. `picked "Mac and Cheese - Single Serving" in the
     window "Cook..."`; `WindowLead` ubacuje id u `window_ids` pri otvaranju;
   - u `_decide` se novi potez ne pita dok `state.get("window")` postoji (uslov
     pored `self.pending`/`quiet_until`); odgovor na već postavljeno pitanje se
     primenjuje kao i do sada.
5. Testovi `tests/sims/test_sims_popups.py` (bot, `.venv`; lažni Claude kao u
   `test_sims_turns.py` sa `LumiPick`; lažne ruke koje samo pamte `HandsJob`;
   sat pod kontrolom testa):
   - recepti: tačno **jedan** poziv; `window_plan` sa `picks` porcije; posle
     potvrde plana `job.go` postavljen, `job.task.clicks == [Target(recept),
     Target(porcija, below=recept)]`, `job.move_at == opened + 7.0 - 1.5`;
     kratak spisak → `opened + 5.0 - 1.5`;
   - `job.outcome = Outcome(True, ...)` + `last_dialog by player` → poruka „ruke",
     brojač rukama 1, istorija LUMI-ja ima red, `_notice` ne dodaje dogadjaj;
   - ruke stale (`Outcome(False, stopped=True)`) → sledeći odgovor ima
     `window == plan`; ponavlja se najranije posle 2 s;
   - plan nepotvrđen 3 s → `window == plan`;
   - dok ruke rade nema `window` pre 16 s, posle ima;
   - bez ruku (`hands=None`): nema `window` pre `opened + 5`, posle ima;
   - LUMI ne odgovori 8 s / `failed` / broj van opsega → `fallback` (prvi red;
     za dugmiće Cancel), poruka sa razlogom;
   - `last_dialog` sa `ignored` → „mod ispravio";
   - `text` prozor: tekst prolazi `clean_text`, plan nosi `{"lumi_text": ...}`,
     `job.task.typing` ima isti tekst;
   - svaki odgovor ima `windows: True`; `LumiLead.decide` ne postavlja novo
     pitanje dok stanje ima `window`.

Gotovo kad: `run_all.py popups lead turns prompts` prolazi.

### Task 5: Ruke u `sims_bot.py` + posao za ruke + dokumentacija

Fajlovi: `src/simsbot/hands/jobs.py`, `src/sims_bot.py`, `scripts/hands_probe.py`
(samo docstring), `docs/sims-plan.md`, `tests/sims/test_sims_popups.py`,
`tests/sims/test_sims_turns.py`.

1. `jobs.run_window_job(job, hands, eyes, clock) -> Outcome` (nit ruku):
   1. dok `hands.watch()` (igrač drži miš) — čekaj (`hands.backend.sleep(0.2)`)
      najduže do `job.give_up_at - MOVE_LEAD_SECONDS`; posle toga ili ako
      `hands.ready()` daje drugi razlog (igra nije u prvom planu) →
      `Outcome(False, razlog, stopped=True)`;
   2. sačekaj do `job.opened + SETTLE_SECONDS` (`SETTLE_SECONDS = 1.3`, prozor
      se otvara uz animaciju);
   3. `solver = WindowHands(hands, eyes, job.is_closed, clock)`; `solver.glance
      (job.rows)`;
   4. čekaj `job.go` (provera na 0.1 s preko `backend.sleep`) do `job.give_up_at`;
      nije stigao → `Outcome(False, "nema odluke na vreme")`, bez klika;
   5. sačekaj do `job.move_at`; `job.is_closed()` → `Outcome(True, "zatvoren pre
      klika")`; inače `solver.solve(job.task)`; `HandsStopped` → `Outcome(False,
      str, stopped=True)`; uvek `hands.release()`.
2. `class BotHands(out_dir: Path, idle: bool = True)` (jedino mesto sa
   `WinBackend` u botu; **nikad u testovima**): `Hands(WinBackend())` sa
   `on_player` koji loguje kao proba („Ruke stoje: igrac koristi mis" / „Ruke
   nastavljaju posle 10 s mira"); `windows.Eyes()`; `HandsWorker(idle=Idler(hands,
   self._area).step if idle else None)`; `_area` kao `Probe._area` (keš 5 s).
   `start(job)` → `worker.submit(lambda: run_window_job(job, ...), done)`; `done`
   upisuje `job.outcome` (izuzetak → `Outcome(False, "greska: ...")`, log). Ishod
   koji nije `ok` i nije `stopped` → poslednja slika i razlog u
   `out_dir / f"{window_id}.png|.json"` (`screen.save_png`), `out_dir =
   LOG_DIR / "hands" / "bot-<datum_vreme>"`.
3. `sims_bot.py`:
   - `SimsBot.__init__(..., hands=None)`; `self.windows = WindowLead(self.brain,
     hands) if isinstance(self.brain, LumiLead) else None`. `SimsBot` sam nikad
     ne pravi `BotHands`.
   - `on_state`: `window_reply = self.windows.on_state(state, messages)` (poruke u
     isti spisak kao `decide`), `reply.update(window_reply)` posle `result`. Sa
     `--brain rules` odgovor je kao danas (bez `windows`).
   - `main()`: nova opcija `--no-hands` („LUMI bira u prozorima, mod predaje bez
     kursora"); bez nje, kad je mozak LUMI i `sys.platform == "win32"`, pravi
     `BotHands(...)` i daje ga `SimsBot`-u. Log pri startu: `Ruke: ukljucene
     (kursor miruje, prozore bira LUMI, klikce kursor).` ili `Ruke: iskljucene
     (--no-hands) - prozore bira LUMI, predaje mod.`; docstring dopuni
     (`hands_probe.py` i `sims_bot.py` ne mogu zajedno — isti port 8770).
4. Testovi:
   - `test_sims_popups.py`: `run_window_job` sa `hands_fakes` (`FakePicker`,
     `FakeBackend`, `FakeEyes`, `Clock`): `go` postavljen ranije → prvi `down`
     tek posle `move_at` (vreme lažnog sata), ishod `ok`, igra dobila tačan
     red/porciju; `go` nikad → nema `down`, ishod nije `ok`; igra nije u prvom
     planu → `stopped`, nema `down`; igrač pomerio miš pa miruje 10 s → ruke
     nastave i kliknu; `job.is_closed()` pre `move_at` → nema `down`.
   - `test_sims_turns.py`: `SimsBot(..., "rules")` nema `windows` u odgovoru;
     posle zamene mozga sa LumiLead i `bot.windows = WindowLead(bot.brain, None,
     clock=...)` odgovor ima `windows: True` i, sa prozorom u stanju, `window_plan`.
5. Dokumentacija:
   - `docs/sims-plan.md`, „Tok jednog prozora": koraci po novom (kursor jednom uđe
     u prozor, LUMI rečenica + izbor, klik oko 5 s / 7 s, mod zna plan pre klika i
     pogrešan klik ne propušta, rok 20 s, bot nestao → mod odmah); oznaka u tabeli
     faza „etapa 1 korak 2: u botu (2026-10-22), čeka probu u igri". Isti fajl
     menja i popravka „kursor bez drhtanja" — dopisuj, ne briši njihove redove.
   - `scripts/hands_probe.py` docstring: jedna rečenica da bot sada ima ruke, a
     proba ostaje za merenje i slike.

Gotovo kad: pun `run_all.py` prolazi osim poznatih `m2`/`m3`; `sims_bot.py
--help` pokazuje `--no-hands`; pokretanje bota bez igre ne baca grešku i kursor
miruje (nema klika).

## Proba u igri

Radi korisnik (kontroler vodi); Sims u borderless fullscreen-u (GDI slika),
OBS „Capture Cursor" uključen.

1. **Mod mora ponovo da se napravi** (menjaju se `game_api.py` i `ticker.py`):
   `.venv\Scripts\python.exe sims_mod\build.py --install`. Ako je igra otvorena:
   konzola (Ctrl+Shift+C) → `lumi.reload`. Restart igre nije potreban: `reload.py`
   osvežava `log, game_api, snapshot, bridge, ticker, commands`, a kuke na
   `UiDialogService` nalaze novi `_dialog_call` i čuvar pri svakom pozivu
   (`TICKER.start()` → `_hook_dialogs()` upiše novi `callback`/`guard`). Restart
   bi trebao samo da se menjaju `__init__.py` ili `reload.py`. U
   `mod_logs/lumi_sims.log` mora pisati `lumi.reload: osvezeno log, game_api, ...`.
2. Ugasi `hands_probe.py` ako radi. Pokreni bot:
   `.venv\Scripts\python.exe src\sims_bot.py` → u konzoli „Igra LUMI
   (claude-haiku-5-5)…" i „Ruke: ukljucene…". Učitaj sejv, ne diraj miš.
3. Šta se proverava (konzola bota, ekran, log moda):
   - **a. Spisak:** `lumi.window picker`, zatvori konzolu tastaturom
     (Ctrl+Shift+C, ne mišem). Posle 5 s prozor; za ~2 s u konzoli bota
     `LUMI: "…"` i `-> prozor: <red>`; kursor jednom uđe u spisak, pa ode na taj
     red i klikne; prozor se zatvori oko 5 s od otvaranja. Bot: „ruke: igra
     primila LUMI-in izbor"; mod: `Prozor igre ZATVOREN (player)` sa tim redom,
     `otvoren` 4–6,5 s.
   - **b. Dugmići:** `lumi.window ok` — isto, klik na dugme koje je LUMI rekla.
   - **c. Tekst:** `lumi.window text` — kursor klikne u polje, LUMI-in tekst se
     kuca slovo po slovo, klik OK; u logu moda `tekst {'lumi_text': '<njen tekst>'}`.
   - **d. Recepti:** klikni frižider → „Cook…" pa pusti miš. Pošto je igrač
     upravo koristio miš, ruke čekaju 10 s mira: LUMI komentariše za ~2 s, klik na
     recept pa na porciju oko 10–12 s (ili mod preda posle 16 s ako miš nije
     miran). Recept + porcija moraju biti oni koje je LUMI rekla. U ovom koraku to
     je jedini način da se otvori pravi recept-picker (LUMI-ine radnje kuvanja idu
     bez prozora).
   - **e. Rezerva:** u `lumi.window picker` pomeri miš posle LUMI-ine rečenice →
     „Ruke stoje: igrac koristi mis", pa „mod predao LUMI-in izbor"; prozor zatvoren
     njenim izborom. Ponovi sa Alt+Tab iz igre → mod predaje odmah.
   - **f. Bot nestao:** dok je prozor događaja otvoren, Ctrl+C u botu → mod
     odgovori za nekoliko sekundi (`bot nestao` u logu moda), igra ne stoji.
   - **g. Igra:** 15–20 min običnog igranja; prozori događaja (škola, posao,
     pozivi) svaki dobije LUMI-inu rečenicu i klik.
4. Logovi: brojač `Prozori: N rukama, M mod` u konzoli bota;
   `logs/sims-lumi-*.jsonl` ima `"kind": "window"` jednom po prozoru, `tokens`
   sa `cache_read` > 0 posle prvog poziva; slike promašaja u
   `logs/hands/bot-*/`. Ako se kod **tačnog** klika na porciju u logu moda pojavi
   „klik nije LUMI-in izbor", uporedi `got` i plan u logu — to znači da igra za
   recept šalje drugačije `picks`, i čuvar treba da poredi po tome (popravka u
   `guard_dialog_call`).
5. Gotovo kad: a, b, c urade ruke i prozor je otvoren 4–7 s; d bira tačan recept i
   porciju; e i f se završe LUMI-inim izborom bez zastoja; jedan LUMI poziv po
   prozoru. Tek posle potvrde korisnika kontroler pravi završni commit (push po
   dogovoru sa korisnikom, ne implementer).

## Otvorena pitanja

1. Prozor koji igrač sam otvori mišem (npr. „Cook…" u probi d) ostaje otvoren
   ~10–12 s, jer ruke posle igračevog pokreta čekaju 10 s mira. Odluka planera:
   ruke čekaju (vidi se klik), mod preuzima tek na 16 s. Alternativa: mod odmah
   preda LUMI-in izbor kad igrač drži miš. Pitati korisnika posle probe.
2. Kad LUMI ne odgovori na vreme, prozor bira pravilo (picker: prvi red; dugmići:
   Cancel ako postoji) — odluka planera, isto što radi mod danas za događaje.
3. LUMI ne nudi „Cancel" u pickerima (uvek nešto izabere) i ne rešava višestruke
   pickere (`min_selectable > 1` → mod/pravilo) — odluka planera za ovaj korak.
