# Digitalni Strimer

AI VTuber za Twitch — virtuelni lik koji ide uživo, čita chat i odgovara glasom, gradi ličnost kroz vreme, a kasnije komentariše i igra igre.

## Status

Faza 0 — istraživanje završeno, implementacija još nije počela.

## Plan

Detaljan plan razvoja sa istraživanjem, tehničkim specifikacijama i procenom troškova nalazi se u [docs/plan.html](docs/plan.html) (otvori u browseru).

Sažetak faza:

| Faza | Cilj | Status |
|---|---|---|
| 0 | Istraživanje postojećih AI strimera | Završeno |
| 1 | MVP — bot čita Twitch chat i odgovara glasom, bez igre | Nije početo |
| 2 | Strimerska ponašanja — idle ćaskanje, event reakcije, memorija | Nije početo |
| 3 | Komentarisanje igre preko snimka ekrana | Nije početo |
| 4 | Stvarno igranje igre (opciono) | Nije početo |

## Arhitektura (planirana)

```
Twitch chat → filter/selekcija → LLM (persona) → TTS → avatar/lip-sync → OBS → gledaoci
```

Ključna odluka preuzeta iz analize Neuro-sama: chat-persona i modul za igranje su **dva odvojena sistema** koja razmenjuju minimalan skup podataka, a ne jedan monolitni prompt.

## Planirani stek

- **Twitch** — EventSub + Helix API (poseban bot nalog)
- **LLM** — Claude API (Haiku za obim, Sonnet za važne trenutke)
- **TTS** — ElevenLabs (cloud) ili Coqui/XTTS (self-hosted)
- **Avatar** — Live2D + VTube Studio websocket API
- **Streaming** — OBS Studio + obs-websocket v5
- **Orkestracija** — Python (asyncio)

## Struktura repozitorijuma

```
docs/       plan i istraživanje
src/        izvorni kod (prazno do faze 1)
```

## Podešavanje

Još nema koda za pokretanje. Kada faza 1 počne, tajne (Twitch OAuth token, API ključevi) idu u `.env` po uzoru na `.env.example` — nikada u git.
