# Plan: LUMI igra The Sims 4

Faza sa igrom. Cilj iz feedbacka asistenta: igra iz koje dobijamo informacije, i
**drugi bot koji igra** i šalje LUMI šta se dešava, dok ona komentariše i priča sa
chatom.

Status: **plan — izrada nije počela.**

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

## Temelj: Sims 4 Community Library (S4CL)

Najkorišćenija biblioteka za Sims 4 modove (CC BY 4.0, poslednja verzija 3.21 iz
jula 2026). U njenom kodu provereno je da ima sve što nam treba:

| Potreba | S4CL |
|---|---|
| Zadati radnju Simu | `CommonSimInteractionUtils.queue_interaction` |
| Proveriti da li je radnja trenutno moguća | `CommonSimInteractionUtils.test_interaction` |
| Radnje dostupne na predmetu | `CommonObjectInteractionUtils` |
| Ponavljajući tajmer u igri | `CommonAlarmUtils.schedule_alarm(should_repeat=True)` |
| Potrebe (glad, energija, zabava...) | `CommonSimMotiveUtils` |
| Otkazati radnju | `CommonSimInteractionUtils.cancel_interaction` |
| Događaji | radnja počela/otkazana/ishod, nova emocija (buff), nivo veštine, nova veza, trudnoća, smrt, učitavanje sejva |

S4CL se ne sme pakovati u naš mod — igrač je instalira posebno.
Njen GitHub repozitorijum trenutno vraća 404, ali se biblioteka i dalje objavljuje
(npr. Nexus Mods). Skida se samo sa proverenog izvora.

---

## Arhitektura

Tri odvojena dela, po uzoru na Neuro-samu (sistem koji igra i sistem koji priča su
odvojeni i razmenjuju malo podataka):

```
┌────────────────────┐   stanje + moguće radnje   ┌──────────────┐   događaji    ┌──────────┐
│ Sims 4 + naš mod   │ ─────────────────────────► │  Sims bot    │ ────────────► │   LUMI   │
│ (Python 3.7, S4CL) │ ◄───────────────────────── │  (Claude)    │               │ (glas,   │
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
- Javlja događaje preko S4CL: nova emocija, veština, prijateljstvo/romansa,
  požar, smrt, posao...
- Komande u igri (Ctrl+Shift+C): `lumi.status`, `lumi.pause`, `lumi.resume`.
- Sve beleži u log fajl u Mods folderu — preko njega se debaguje.
- Build skript kompajlira Pythonom 3.7 u `LumiSims.ts4script`.

### 2. Sims bot — `src/sims/`

- Lokalni server na `127.0.0.1:8770` (8765 je avatar).
- Za svako stanje odlučuje da li uopšte treba nova radnja:
  - Sim radi nešto dugo (spava, na poslu) i nema hitne potrebe → ne pita Claude
  - inače Claude (Haiku) dobija stanje i numerisanu listu i **bira iz liste** —
    ne može da izmisli nepostojeću radnju
- Uz izbor vraća kratku **nameru** za LUMI ("idem da kuvam, umirem od gladi").
- Stil igranja i ciljevi porodice u `persona/sims.md` (kao LUMI-ina persona,
  učitava se ponovo kad se promeni).
- Ograničenja:
  - najviše jedna odluka na ~8–10 s
  - zabranjene radnje (brisanje, varanje sa novcem, opasne radnje po Sima)
    filtriraju se u kodu, bez obzira šta Claude izabere
- Log svake odluke u `logs/` (JSONL, kao chat).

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
| **M0** | Priprema | Sims 4 + S4CL rade; Sims + OBS + LUMI zajedno ne šteka |
| **M1** | "Zdravo mod" | mod se učita, `lumi.status` ispiše potrebe aktivnog Sima, log fajl postoji |
| **M2** | Stanje → bot | Sims bot prima stanje i listu mogućih radnji (bez Claude-a) |
| **M3** | Radnje | bot bira prostim pravilima (gladan → jede) i **Sim to stvarno uradi** |
| **M4** | Claude igra | Claude bira radnje, trošak u granicama |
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
| Sims bot (Haiku, ~2.500 tokena po odluci, ~360 odluka) | ~$1 |
| LUMI komentari | ~$0,10–0,30 |
| ElevenLabs | više govora → više karaktera |
| Simli | isto kao do sada (plaća se svaki minut) |
| Igra i S4CL | besplatno |

## Rizici

| Rizik | Kako ga smanjujemo |
|---|---|
| Patch igre pokvari mod | S4CL se brzo ažurira; ne ažurirati igru neposredno pred strim |
| Radnje se razlikuju po dodacima (expansion pack) | radnje se čitaju iz same igre, ne iz fiksnog spiska |
| Provera mogućih radnji troši procesor | samo predmeti u blizini, keš između tikova |
| Dugo čekanje na Claude | mreža u pozadinskoj niti; Sims ima sopstvenu autonomiju dok bot razmišlja |
| Documents je na OneDrive-u | prvo probati ovako; ako mod ne proradi, isključiti OneDrive backup za Documents |
| Laptop ne izdrži Sims + OBS + LUMI | Laptop Mode, niska podešavanja, 720p |

## Preduslovi

1. **The Sims 4** preko EA aplikacije.
2. U igri: **Options → Game Options → Other → Enable Custom Content and Mods** i
   **Script Mods Allowed**, pa restart igre.
3. **S4CL** sa proverenog izvora, u Mods folder.
4. **Python 3.7** — samo za kompajliranje moda (pored postojećeg 3.13).

---

## Izvori

- [sims4ai](https://github.com/dnavaria/sims4ai) — pregledan projekat, referenca
- [S4CL izvorni kod (mirror)](https://github.com/DeviantGameMods/Sims4CommunityLibrary)
- [S4CL na Nexus Mods](https://www.nexusmods.com/thesims4/mods/287)
- [Loud Control](https://modthesims.info/d/679117/loud-control-sims-4-twitch-integration.html) — besplatna Twitch integracija za Sims 4, ideja za M6
