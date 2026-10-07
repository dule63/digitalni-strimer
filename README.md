# Digitalni Strimer

AI VTuber za Twitch — virtuelni lik koji ide uživo, čita chat i odgovara glasom, gradi ličnost kroz vreme, a kasnije komentariše i igra igre.

## Status

Radi uživo: bot čita Twitch chat, odgovara kao LUMI preko Claude-a, govori
ElevenLabs glasom, a lice (Simli) se prikazuje u OBS-u. Kad je chat tih, LUMI
sama započinje teme ([persona/idle.md](persona/idle.md)), a reaguje i na
follow, sub, poklonjene subove i raid.

Podešavanje: [docs/nedelja-1.md](docs/nedelja-1.md) (Twitch) ·
[docs/avatar-simli.md](docs/avatar-simli.md) (avatar)

## Postavka naloga

AI strimer ima sopstveni Twitch nalog i kanal, i čita sopstveni chat.
Nije potreban odvojen bot nalog niti `/mod` status.

## Plan

Detaljan plan razvoja sa istraživanjem, tehničkim specifikacijama i procenom troškova nalazi se u [docs/plan.html](docs/plan.html) (otvori u browseru).

Sažetak faza:

| Faza | Cilj | Status |
|---|---|---|
| 0 | Istraživanje postojećih AI strimera | Završeno |
| 1 | MVP — bot čita Twitch chat i odgovara glasom, bez igre | Završeno |
| 2 | Strimerska ponašanja — idle ćaskanje, event reakcije, memorija | U toku (idle ćaskanje i reakcije na follow/sub/raid gotovi) |
| 3–4 | Igra: LUMI igra The Sims 4 preko posebnog Sims bota i komentariše | Planirano — [docs/sims-plan.md](docs/sims-plan.md) |

## Arhitektura (planirana)

```
Twitch chat → filter/selekcija → LLM (persona) → TTS → avatar/lip-sync → OBS → gledaoci
```

Ključna odluka preuzeta iz analize Neuro-sama: chat-persona i modul za igranje su **dva odvojena sistema** koja razmenjuju minimalan skup podataka, a ne jedan monolitni prompt.

## Planirani stek

- **Twitch** — EventSub + Helix API
- **LLM** — Claude API (Haiku za obim, Sonnet za važne trenutke)
- **TTS** — ElevenLabs Flash v2.5, PCM 16 kHz
- **Avatar** — Simli Trinity (LiveKit), lokalna stranica kao OBS Browser Source
- **Streaming** — OBS Studio + obs-websocket v5
- **Orkestracija** — Python (asyncio)

## Struktura repozitorijuma

```
docs/       plan, uputstva po nedeljama
src/        izvorni kod
scripts/    probni skriptovi (npr. proba avatara)
web/        avatar stranica za OBS
persona/    licnost strimera kao tekst (system prompt)
logs/       dnevni JSONL log chata i odgovora (ne ide u git)
```

## Komande

```bash
.venv\Scripts\python.exe src\main.py
```

Bot uzivo: čita chat, bira poruke i odgovara. Bez `ANTHROPIC_API_KEY` samo sluša i loguje.

```bash
.venv\Scripts\python.exe src\replay.py
```

Pušta snimljeni chat iz `logs/` kroz personu i ispisuje odgovore — za doradu ličnosti bez strimovanja. Ako je `ELEVENLABS_API_KEY` postavljen, i izgovara ih; ako je i `SIMLI_*` podešen, kroz avatar.

```bash
.venv\Scripts\python.exe scripts\simli_spike.py
```

Proba avatara bez Twitch-a i Claude-a — vidi [docs/avatar-simli.md](docs/avatar-simli.md).

```bash
.venv\Scripts\python.exe src\sims_bot.py
```

Sims bot: veza između igre The Sims 4 i LUMI, koja igra sama — prvo kaže, pa uradi. Vidi [docs/sims-plan.md](docs/sims-plan.md) i [sims_mod/README.md](sims_mod/README.md).

```bash
.venv\Scripts\python.exe scripts\hands_probe.py
```

Proba „ruku" (umesto Sims bota): prozore igre rešava pravim mišem i tastaturom, kao što će ih rešavati LUMI. Slike i nalazi idu u `logs\hands\`.

```bash
.venv\Scripts\python.exe scripts\preflight.py --hours 3
```

Provera pre strima: Claude, ElevenLabs, Twitch, Simli, igra i mod, i da li kredita ima za zadato trajanje. Ispiše `SPREMNO` ili spisak onoga što treba ispraviti. Ništa ne menja i ne ispisuje ključeve.

## Podešavanje

Puno uputstvo je u [docs/nedelja-1.md](docs/nedelja-1.md). Ukratko:

```bash
py -m venv .venv
.venv\Scripts\activate
pip install -r src/requirements.txt
copy .env.example .env
py src/main.py
```

Tajne (Twitch OAuth token, API ključevi) idu u `.env` po uzoru na `.env.example` — nikada u git.
