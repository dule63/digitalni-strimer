# Avatar — Simli

LUMI dobija lice koje priča. Glas iz ElevenLabs-a ide u Simli, Simli vraća
video lica sinhronizovan sa tim glasom, a OBS ga prikazuje na strimu.

```
Claude → ElevenLabs (16 kHz) → Python ──zvuk──► Simli
                                  │                │
                          podaci za sobu     LiveKit soba
                                  ▼                │
                   http://127.0.0.1:8765/ ◄────────┘  video + zvuk
                                  ▼
                        OBS Browser Source → Twitch
```

Python drži Simli sesiju i šalje zvuk. Stranica samo ulazi u LiveKit sobu i
prikazuje lice. Zvuk koji gledalac čuje dolazi iz Simlija, pa su usta i glas
uvek sinhronizovani.

---

## Podešavanje

U `.env`:

```
SIMLI_API_KEY=ključ iz Simli dashboard-a
SIMLI_FACE_ID=ID avatara
```

Ostale vrednosti (`SIMLI_MAX_SESSION_LENGTH`, `SIMLI_MAX_IDLE_TIME`,
`AVATAR_SERVER_PORT`) imaju razumne podrazumevane vrednosti u `.env.example`.

**Zamena avatara** — kad napraviš novi avatar u Simliju, menjaš samo
`SIMLI_FACE_ID`. Kod se ne dira.

**Slika dok avatar nije aktivan** (opciono) — sačuvaj LUMI sliku kao
`web/lumi.png`. Prikazuje se dok Simli sesija ne krene. Ne ide u git.

---

## Proba — prvo ovo

Bez Twitch-a i bez Claude-a: LUMI izgovori jednu rečenicu, ćuti minut, pa
izgovori drugu.

```bash
.venv\Scripts\python.exe scripts\simli_spike.py
```

Zatim u Chrome-u otvori adresu koju skript ispiše (sa `?debug` na kraju — u
uglu se vidi status). Ako se pojavi dugme **Klikni za zvuk**, klikni ga —
Chrome ne pušta zvuk bez klika. OBS nema to ograničenje.

Gledaj:

- da li se lice pojavi pre prve rečenice
- da li usta prate glas
- da li lice ostane tokom minuta tišine

Na kraju skript ispiše koliko je minuta sesija bila otvorena.

---

## Sa botom

```bash
.venv\Scripts\python.exe src\replay.py tests\sample-chat.jsonl 3
```

```bash
.venv\Scripts\python.exe src\main.py
```

Oba ispišu adresu avatar stranice. **Simli sesija se otvara tek kad je stranica
otvorena** — u OBS-u ili browseru. Dok je nigde nema, ne troše se minuti, a glas
ide kroz lokalne zvučnike.

---

## OBS

1. **Sources → + → Browser**
2. Uključi **Local file** i izaberi `web\avatar.html` iz foldera projekta.
   Stranica se tako otvara i kad bot još ne radi, i sama se poveže čim ga
   pokreneš — redosled bot/OBS nije bitan.
   (Ako si promenio `AVATAR_SERVER_PORT`, umesto lokalnog fajla stavi URL
   `http://127.0.0.1:<port>/` — tada bot mora da radi pre OBS-a, ili klikni
   **Refresh** u izvoru.)
3. Širina **512**, visina **512** — Trinity 1 je tačno te veličine; drugačiji
   odnos stranica seče lice
4. Uključi **Control audio via OBS** — bez ovoga gledaoci ne čuju LUMI
5. Isključi **Shutdown source when not visible** — inače se sesija gasi kad
   prebaciš scenu

Da čuješ LUMI dok strimuješ: **Advanced Audio Properties → Audio Monitoring →
Monitor and Output** za taj izvor.

---

## Kako sesija radi

- Otvara se kad je stranica otvorena, gasi se 20 s posle zatvaranja stranice
- Pri pokretanju šalje kratku tišinu — to pokreće video, pa se lice vidi i pre
  prve rečenice
- Ako Simli prekine sesiju, bot otvara novu i stranica sama ulazi u novu sobu
- Loš ključ ili face ID gase avatar do restarta; glas tada ide kroz zvučnike
- Svaka sesija ispiše `session_id` — navedi ga kad pišeš Simli podršci

## Ograničenja

- **Tišina se naplaćuje** (provereno testom, septembar 2026) — Simli skida
  minute za celo vreme otvorene sesije, ne samo dok LUMI priča. Trošak avatara
  je zato praktično jednak trajanju strima. Zato stranicu ne ostavljaj otvorenu
  kad nisi uživo.
- Dok ćuti, avatar samo trepće (otprilike na 10 s) i minimalno pomera glavu
- **512x512** — Trinity 1 ne može više; Trinity 2 (720p+) je najavljen
- Dok chat ćuti, Simli računa neaktivnost. Posle `SIMLI_MAX_IDLE_TIME` sekundi
  bez govora sesija se gasi i otvara nova. Ćaskanje kad je chat tih (Faza 2) to
  rešava.
