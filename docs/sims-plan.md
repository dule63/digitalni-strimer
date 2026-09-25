# Plan: LUMI igra The Sims 4

Faza sa igrom. Cilj iz feedbacka asistenta: igra iz koje dobijamo informacije, i
**drugi bot koji igra** i šalje LUMI šta se dešava, dok ona komentariše i priča sa
chatom.

Status: **M0–M3 završeni, M4 radi u igri** — odluke donosi LUMI (Claude Haiku 4.5 sa njenom
ličnošću); pravila ostaju za hitne potrebe, buđenje, račune i pokvaren vodovod.
Sledi: dorade M4 i druženje (Social).

---

## Zašto Sims 4

- **Uklapa se u LUMI-in karakter** — umiljata veštačka inteligencija koja upravlja
  malim ljudima i ima užasnu procenu ljudi je šala sama po sebi.
- **Besplatna** — osnovna igra je besplatna od 2022.
- **Ogromna publika** na Twitchu, a haos (požari, drama, loše odluke) je
  zagarantovan sadržaj.
- **Ima pravi pristup igri iz koda** — Sims 4 je velikim delom napisan u Pythonu,
  a EA dozvoljava *script* modove koji vide i menjaju sve što i igra.
- **Radi na integrisanoj grafici** (Laptop Mode, niska podešavanja).

Razmatrane alternative: Rocket League, Stardew Valley, Pokémon Showdown,
PokéRogue, Dungeon Crawl Stone Soup, Minecraft, Balatro, Slay the Spire i druge.
Sims je izabran jer najbolje spaja LUMI-inu ličnost, besplatnost i pristup iz koda.

## Zašto ne gotov projekat sims4ai

[sims4ai](https://github.com/dnavaria/sims4ai) (MIT) povezuje Sims 4 sa LLM-om i
pregledan je u celosti. Bezbedan je (priča samo sa Anthropicom, sluša samo na
`127.0.0.1`, nema izvršavanja komandi), ali je nedovršen prototip:

| Problem | Posledica |
|---|---|
| Napravljen za jedan dan (april 2026), od tada nema izmena | nema podrške |
| Otvorena prijava: ceo lanac radi, ali se u igri ništa ne prikaže | nepoznat uzrok, bez odgovora autora |
| Radnje traži po imenima klasa koja po svemu sudeći ne postoje, i šalje ih bez konteksta | Sim verovatno ne izvrši radnju, samo se pojavi oblačić |
| Radnje zadaje iz pozadinske niti | Sims engine to ne podnosi dobro |
| Sim reaguje samo na komandu igrača (`ai.chat`) | nema petlje koja sama igra |
| Podrazumevano koristi port 8765 | sudara se sa našim avatarom |

**Šta preuzimamo kao ideju:** arhitekturu (mod u igri + program pored igre), način
čitanja potreba/raspoloženja/osobina, i dva teško pronađena zahteva:

1. Sims 4 od patcha 1.108 učitava samo `.pyc` fajlove kompajlirane **Pythonom 3.7**.
2. Mods folder na OneDrive-u ume da pokvari script modove.

## Temelj: API same igre, bez S4CL-a

Prvobitni plan je bio da se oslonimo na Sims 4 Community Library (S4CL), ali:

- originalni GitHub repozitorijum (ColonolNutty) je obrisan, pa zvanično
  preuzimanje ne radi;
- biblioteku sada objavljuje nov nalog **DeviantGameMods** (od aprila 2026), za
  koji se ne može potvrditi da je autorov, a deli se već kompajlirana — ne može
  se proveriti da li odgovara objavljenom kodu.

Zato mod koristi **Python API same igre direktno**. Nama treba mali deo onoga što
S4CL nudi, a S4CL-ov izvorni kod (CC BY 4.0) služi kao referenca kako se svaka
stvar ispravno radi — čita se, ne izvršava.

| Potreba | Kako (po uzoru na S4CL) | Težina |
|---|---|---|
| Aktivni Sim | `services.client_manager().get_first_client().active_sim_info` | lako |
| Potrebe (glad, energija...) | statistika po ID-ju iz `STATISTIC_COMPONENT` | lako |
| Komande u igri | `sims4.commands.Command` + `CheatOutput` | lako |
| Ponavljajući tajmer u igri | `alarms.add_alarm` | lako |
| Zadati radnju Simu | `push_super_affordance` sa ispravnim `InteractionContext` | srednje |
| Događaji | nekoliko "kukica" u funkcije igre | srednje |
| Lista mogućih radnji u blizini | petlja preko predmeta + test radnje | teško (i sa S4CL-om) |

**Sav kod koji dira igru je u jednom fajlu, `game_api.py`.** Ako patch igre nešto
pokvari, popravlja se samo on. Ako se kasnije potvrdi da je DeviantGameMods
zvanični S4CL, samo taj fajl se prebaci na S4CL.

---

## Arhitektura

Tri odvojena dela, po uzoru na Neuro-samu (sistem koji igra i sistem koji priča su
odvojeni i razmenjuju malo podataka):

```
┌────────────────────┐   stanje + moguće radnje   ┌──────────────┐   događaji    ┌──────────┐
│ Sims 4 + naš mod   │ ─────────────────────────► │  Sims bot    │ ────────────► │   LUMI   │
│ (Python 3.7)       │ ◄───────────────────────── │  (Claude)    │               │ (glas,   │
└────────────────────┘      izabrana radnja       └──────────────┘               │  chat)   │
                                                                                 └──────────┘
```

### 1. Mod u igri — `sims_mod/`

- Pokreće se kad se učita sejv; na svakih ~5 s (tajmer igre) skuplja:
  - **stanje aktivnog Sima**: ime, potrebe, raspoloženje i emocije, trenutna i
    zakazane radnje, osobine, veštine, novac, vreme i dan u igri
  - **listu radnji koje su trenutno moguće** na predmetima i Simovima u blizini —
    kao meni kad igrač klikne na predmet. Svaka stavka ima kratak ID.
- Šalje to Sims botu **iz pozadinske niti**, da igra ne zastajkuje dok čeka odgovor.
- Odgovor (izabrani ID) stavlja u red, a sledeći tik tajmera ga izvršava **u glavnom
  toku igre** — jedino mesto gde je bezbedno dirati igru.
- Javlja događaje (kukice u igri): nova emocija, veština, prijateljstvo/romansa,
  požar, smrt, posao...
- Komande u igri (Ctrl+Shift+C): `lumi.status`, `lumi.pause`, `lumi.resume`.
- Sve beleži u `mod_logs/lumi_sims.log` (pored Mods foldera) — preko njega se debaguje.
- Build skript kompajlira Pythonom 3.7 u `LumiSims.ts4script`.

### 2. Sims bot — `src/sims_bot.py`, `src/simsbot/`

- Lokalni server na `127.0.0.1:8770` (8765 je avatar).
- Za svako stanje odlučuje da li uopšte treba nova radnja:
  - Sim radi nešto dugo (spava, na poslu) i nema hitne potrebe → ne pita Claude
  - kritična potreba (ispod 20%), prekid zabave zbog hitne potrebe, buđenje →
    pravila iz M3, odmah
  - inače Claude (Haiku) dobija stanje i numerisanu listu i **bira iz liste** —
    ne može da izmisli nepostojeću radnju
- Uz izbor vraća kratku **nameru** za LUMI ("idem da kuvam, umirem od gladi").
- Stil igranja i ciljevi porodice u `persona/sims.md` (kao LUMI-ina persona,
  učitava se ponovo kad se promeni).
- Ograničenja:
  - najviše jedna odluka na ~8–10 s
  - zabranjene radnje (brisanje, varanje sa novcem, opasne radnje po Sima)
    filtriraju se u kodu, bez obzira šta Claude izabere
- Log svake odluke u `logs/sims-lumi-DATUM.jsonl` (izbor, rečenica, tokeni).

### 3. LUMI — dopuna postojećeg bota

- Novi izvor događaja: Sims bot joj šalje namere i događaje preko lokalne veze.
- Prioriteti govora:
  1. raid, sub, poklonjeni subovi
  2. veliki događaji u igri (požar, smrt, rođenje)
  3. chat
  4. obično komentarisanje igre
- Dok igra traje, **komentarisanje igre zamenjuje ćaskanje u tišini** — LUMI
  stalno ima o čemu da priča.
- Persona dobija odeljak o tome da LUMI igra Sims i da je "ona" ta koja odlučuje.

### OBS raspored

Sims preko celog ekrana (Game Capture), LUMI kao facecam u uglu. Rešava i
primedbu da LUMI "samo gleda u kameru".

---

## Faze izrade

Svaka faza se završava testom u igri, pa tek onda commitom.

| # | Cilj | Gotovo kad |
|---|---|---|
| **M0** | Priprema | Sims + OBS + LUMI zajedno ne šteka — ✅ završeno |
| **M1** | "Zdravo mod" | mod se učita, `lumi.status` ispiše potrebe aktivnog Sima, log fajl postoji — ✅ završeno (igra 1.128) |
| **M2** | Stanje → bot | Sims bot prima stanje iz igre (bez Claude-a) — ✅ završeno |
| **M3** | Radnje | bot bira prostim pravilima (gladan → jede) i **Sim to stvarno uradi** — ✅ završeno |
| **M4** | Claude igra | Claude bira radnje, trošak u granicama — ✅ radi u igri (~$0,25/h); sledi druženje |
| **M5** | LUMI komentariše | namere i događaji stižu LUMI, novi OBS raspored, test strim |
| M6 | Chat utiče (kasnije) | gledaoci predlažu radnje, imenuju Simove, glasaju o odlukama |

**M3 je ključna** — kad Sim pouzdano izvršava izabrane radnje, ostatak je poznat posao.

## Testiranje

- Sims ne može da se pokrene iz razvojnog okruženja, pa:
  - **lažna igra** (`scripts/fake_sims.py`) glumi mod i šalje izmišljena stanja i
    događaje — Sims bot i LUMI se ceo testiraju bez igre;
  - mod se testira u pravoj igri, a **log fajl** iz Mods foldera je izvor za popravke.
- Automatski testovi za Sims bota (izbor iz liste, filtriranje zabranjenih radnji,
  preskakanje odluka dok je Sim zauzet).

## Troškovi (procena)

| Stavka | Po satu |
|---|---|
| Sims bot (Haiku 4.5, izmereno ~2.100–3.000 tokena po odluci ≈ $0,0026; najviše 240 odluka na sat) | ≤ $0,65 |
| LUMI komentari | ~$0,10–0,30 |
| ElevenLabs | više govora → više karaktera |
| Simli | isto kao do sada (plaća se svaki minut) |
| Igra | besplatno |

## Rizici

| Rizik | Kako ga smanjujemo |
|---|---|
| Patch igre pokvari mod | sav kod koji dira igru je u `game_api.py`; ne ažurirati igru neposredno pred strim |
| Radnje se razlikuju po dodacima (expansion pack) | radnje se čitaju iz same igre, ne iz fiksnog spiska |
| Provera mogućih radnji troši procesor | samo predmeti u blizini, keš između tikova |
| Dugo čekanje na Claude | mreža u pozadinskoj niti; Sims ima sopstvenu autonomiju dok bot razmišlja |
| Documents je na OneDrive-u | prvo probati ovako; ako mod ne proradi, isključiti OneDrive backup za Documents |
| Laptop ne izdrži Sims + OBS + LUMI | Laptop Mode, niska podešavanja, 720p |

## Preduslovi

1. **The Sims 4** preko EA aplikacije.
2. U igri: **Options → Game Options → Other → Enable Custom Content and Mods** i
   **Script Mods Allowed**, pa restart igre.
3. **Python 3.7** — samo za kompajliranje moda (pored postojećeg 3.13):
   `winget install Python.Python.3.7`

---

## Izvori

- [sims4ai](https://github.com/dnavaria/sims4ai) — pregledan projekat, referenca
- [S4CL izvorni kod](https://github.com/DeviantGameMods/Sims4CommunityLibrary) — referenca za pozive API-ja igre (CC BY 4.0)
- [Loud Control](https://modthesims.info/d/679117/loud-control-sims-4-twitch-integration.html) — besplatna Twitch integracija za Sims 4, ideja za M6
