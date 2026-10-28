# Plan: LUMI igra The Sims 4

Faza sa igrom. Prvobitna ideja je bila „drugi bot koji igra, a LUMI komentariše" —
**od toga se odustalo** (faza L, 2026-10-06): LUMI sama bira i igra, a `sims_bot.py` je
samo mesto gde ona to radi (mod, pravila kao zaštita, ruke). Na strimu je jedna LUMI
koja i odlučuje i govori (vidi „Skraćeni plan do prvog strima").

Status: **M0–M4 i S0 završeni** — LUMI (Claude Haiku 4.5 sa njenom ličnošću) bira šta
Sim radi, pravila čuvaju Sima (potrebe, računi, vodovod, kuhinja, požar, prozori), a
sve se ispisuje pravim engleskim imenima iz igre. U toku je faza **L — „LUMI vodi"**
(odluka 2026-10-06): svaki potez je LUMI-in — prvo kaže, pa uradi; pravila je samo
pitaju, napominju i na ivici opasnosti suze izbor. Koraci 0–2 su potvrđeni u igri (mod
šalje raspored, potez „rečenica + do 3 radnje", LUMI vodi). Korak 3 je napisan: LUMI
upravlja brzinom igre, igra se pauzira kad LUMI ne odgovara 60 s, a pre strima se sve
proverava komandom `scripts\preflight.py`.

U toku je faza **R — „ruke"** (odluka 2026-10-07): LUMI igra pravim mišem i
tastaturom, da igra vidi isto što i kad igra čovek. Etapa 1 su prozori koji iskaču
(spiskovi, polja za tekst, dugmići), etapa 2 obične radnje (klik na predmet, kružni
meni). Proba u igri je potvrdila da kursor, klik i čitanje ekrana rade. Dopuna
2026-10-21: na ruke prelazi sve što igrač radi mišem (predmeti, druženje,
otkazivanje, brzina, telefon), a kursor dobija živ izgled (prelet, mirno čekanje
sa retkim pokretom; izmena 2026-10-22: bez drhtanja) — vidi „Ruke za sve" niže. Glas i
avatar idu uporedo (M5). Put do prvog strima za 2–3 nedelje: „Skraćeni plan do prvog
strima" (2026-10-26). Istraživanje mogućnosti:
`docs/sims-mogucnosti.md`.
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

Svaka faza se završava testom u igri, pa tek onda commitom. M0–M4 su dokazali
osnovu; S-faze su plan „LUMI igra celu igru" (odobren 2026-09-28).

| # | Cilj | Gotovo kad |
|---|---|---|
| **M0** | Priprema | Sims + OBS + LUMI zajedno ne šteka — ✅ završeno |
| **M1** | "Zdravo mod" | mod se učita, `lumi.status` ispiše potrebe aktivnog Sima, log fajl postoji — ✅ završeno (igra 1.128) |
| **M2** | Stanje → bot | Sims bot prima stanje iz igre (bez Claude-a) — ✅ završeno |
| **M3** | Radnje | bot bira prostim pravilima (gladan → jede) i **Sim to stvarno uradi** — ✅ završeno |
| **M4** | Claude igra | Claude bira radnje, trošak u granicama — ✅ završeno (~$0,25/h) |
| **S0** | Temelj istine: `lumi.catalog` u igri + čitanje engleskih imena iz `Strings_ENG_US.package` | tačni spiskovi u `docs/sims-mogucnosti.md`; LUMI vidi prava imena radnji/recepata/placeva — ✅ završeno |
| **L** | **LUMI vodi** (spoj dela S1 i S4, pre S2): LUMI bira skoro sve — i hitno; zna raspored škole/posla; preuzima i ono što Sim sam započne; komentariše i radnje pravila. Korak 1: mod (raspored, „sam izabrao", nivo recepta, pauza kad bot nestane). Korak 2: bot i persona | dan u igri u kom LUMI donosi ~90% odluka: Sim ustane za školu, jede u normalno vreme, ne propusti školu; pravila uskaču samo na ivici opasnosti |
| **S1** | Ostatak profila Sima u stanju i promptu (osobine, odnosi, želje i strahovi, mesto) | LUMI obrazlaže izbor profilom („teen bez para → posao") |
| **R** | **Ruke** (zamenjuje S2): LUMI igra pravim mišem i tastaturom. Etapa 1: prozori koji iskaču — spiskovi (pickeri), polja za tekst, prozori događaja (etapa 1 korak 2: u botu (2026-10-22), čeka probu u igri). Etapa 2 (R2.0–R2.5): živ kursor, pa sve obične radnje mišem — kamera na predmet, klik, kružni meni, druženje, otkazivanje, brzina, telefon. Mod opisuje prozor, vidi šta je igra primila i sam predaje izbor ako ruke ne uspeju | na strimu se vidi: prozor se otvori, kursor „čita" spisak, LUMI kaže šta bira, kursor klikne; tekst se kuca slovo po slovo; svaka radnja je klik; kursor nikad ne stoji „mrtav"; igra nikad ne ostane zaglavljena |
| **S3** | Novi izvori: telefon, drugi Simovi (društvene + mixeri), panel odnosa, inventar (domaći!) | Social raste; Andrew radi domaći; zove prijatelja telefonom |
| **S4** | Slojevi odlučivanja: ciljevi + oblasti + budžet | 1 dan u igri sa ciljem koji LUMI sama izabere, trošak u granici |
| **S5** | Svet: izlasci (park, biblioteka, teretana…), posete, povratak kući, stanje „van kuće" | LUMI ode negde, radi nešto tamo, vrati se |
| **S6** | Velike odluke: posao/karijera, škola, **selidba i kupovina kuće** (`household.move_into_zone`), odmor | sa dovoljno novca LUMI izabere i useli se u drugu kuću |
| **S7** | Bezbednost i izdržljivost: filteri opasnosti, pauze između velikih odluka, 24h test | Sim preživi nedelju u igri bez intervencije |
| S8 | (opciono) Kupovina nameštaja iz kataloga (`objects.create` + postavljanje + naplata) | LUMI kupi i postavi npr. bolji krevet |
| **M5** | **Jedna LUMI igra i govori** (izmena 2026-10-26): LUMI koja bira u igri (`sims_bot.py`) dobija glas, avatar i chat iz glavnog bota; izgovara tačno ono što je odlučila. Nema drugog „komentatora". Radi se uporedo sa rukama, u posebnoj sesiji | LUMI-ine rečenice iz igre se čuju i avatar priča; odgovara na chat dok igra; komentar i odgovor na chat ne idu preko jedan drugog; OBS raspored (igra preko celog ekrana, avatar u uglu); test strim |
| M6 | Chat utiče (kasnije) | gledaoci predlažu radnje, imenuju Simove, glasaju o odlukama |

Van domašaja: Build mode (gradnja), CAS (izgled Sima), Manage Worlds UI, Gallery,
cheatovi.

## Plan: LUMI igra celu igru

Cilj: LUMI može da uradi sve što igrač može u Live modu, sama bira šta i kad, a
izbor uvek zavisi od toga **šta Sim može u tom trenutku** (uzrast, novac,
raspoloženje, veštine, vreme, mesto). Build mode i CAS ostaju van domašaja.

Oznaka **[kod]** znači da je potvrđeno u Python kodu same igre (1.128); izvori i
detalji su u `docs/sims-mogucnosti.md`.

### Ključni princip: LUMI vidi ono što igra dozvoljava

Igra sama pravi sve menije i sama testira svaku radnju (uzrast, novac, veština,
raspoloženje, osobine, vreme, odnos). Mod koristi **iste funkcije koje koristi UI**
[kod igre], pa LUMI automatski vidi samo moguće — tinejdžer neće ni videti
„Propose", Sim bez novca neće moći da kupi skupo. Uz to LUMI dobija **profil Sima**
da razume *zašto* i da planira (npr. „teen, 300 simoleona → prvo posao").

Izvori menija u igri [kod] → šta mod mora da čita:

| Izvor | Funkcija u igri | Status |
|---|---|---|
| Predmet (pie meni) | `affordance.potential_interactions(obj, ctx)` | ✅ `game_api.OptionScan` |
| Podmeni (PieMenu stavke) | AOP sa `picked_item_ids` | ✅ frižider/šporet |
| **Picker (prozor za izbor)** | redovi: `dialog.picker_rows`; odgovor: klik u prozoru (stiže kao `dialog_pick_result`) | 🔶 faza R: mod ga opisuje, ruke ga rešavaju u probi |
| Drugi Sim (društvene) | `add_potential_aops` + mixeri `fill_choices_menu_with_si_state_aops` | ❌ → S3 |
| Telefon | `sim.potential_phone_interactions(ctx)` | ❌ → S3 |
| Panel odnosa | `potential_relation_panel_interactions` | ❌ → S3 |
| Inventar Sima | radnje predmeta u inventaru (knjige, domaći) | ❌ → S3 |
| Prozori događaja | `UiDialogService.dialog_show` kuka | ✅ (sada nasumično) → faza R: LUMI bira, kursor klikne dugme |
| Unos teksta (imena) | polje na ekranu; ruke kliknu u polje i kucaju (rezerva `dialog_text_input`) | 🔶 faza R |
| Svet (putovanje) | `MapViewPickerInteraction`, `UiMapViewPicker`, `UiLotPicker` | ❌ → S5 |
| Selidba | `household.move_into_zone` (Manage Worlds nije picker) | ❌ → S6 |

### Ruke: LUMI igra pravim mišem i tastaturom (faza R)

Bot šalje prave Windows ulaze (`SendInput`), pa igra dobija isto što i od čoveka:
kursor ode do reda, klikne, tekst se kuca slovo po slovo. Da bi znao gde da klikne,
bot slika prozor igre i čita tekst sa slike (ugrađeni Windows OCR, lokalno).

**Ruke rade vidljivo, mod proverava i garantuje.** Mod zna koji je prozor otvoren i
šta u njemu piše, vidi šta je igra stvarno primila, i ako ruke ne uspeju (natpis
nije nađen, prozor ostao otvoren, igra nije u prvom planu, igrač uzeo miš) sam
preda izbor. Igra nikad ne ostaje zaglavljena i nikad se ne desi nešto što nije
izabrano.

Vrste prozora u kodu igre: `UiObjectPicker`, `UiRecipePicker`, `UiSimPicker`,
`UiCareerPicker`, `UiPurchasePicker`, `UiSellPicker`, `UiMapViewPicker` / `UiLotPicker`,
`UiOutfitPicker`, `UiItemPicker`, `UiDropdownPicker`, multi-pickeri, polja za tekst i
prozori sa dugmićima (`UiDialogOkCancel` i slični).

**Jedan postupak za sve prozore** (`src/simsbot/hands/windows.py`). Posao je spisak
natpisa koje treba kliknuti redom i teksta koji treba ukucati; postupak je uvek isti:
pogledaj ekran → nađi natpis (po potrebi skroluj) → klikni → pitaj mod da li se
prozor zatvorio → dalje. Nova vrsta prozora traži samo da mod opiše šta u njoj piše.
Ono što ruke još ne umeju rešava mod, a slika prozora ostaje u `logs/hands/`.

Tok jednog prozora (korak 2 etape 1 — u botu od 2026-10-22, čeka probu u igri):
1. Igra otvori prozor; mod ga pusti da se prikaže i botu pošalje opis: naslov, redovi
   (ime, cena, da li je dozvoljen i zašto nije), polja za tekst, dugmići.
2. Kursor **jednom uđe u prozor** (kratak pogled, bez „čitanja" svakog reda; ruke
   pamte gde je koji red). Istovremeno LUMI dobija jedan kratak poziv
   (`prompts/sims_window.v1.md`) i odgovara rečenicom o ponuđenom i brojem
   (+ tekstom za polje). Nikad ne otkazuje spisak.
3. Bot javi modu njen izbor („plan") pre klika, pa kursor ode na taj red i klikne:
   prozor je otvoren oko **5 s** (kratak spisak, dugmići, tekst) ili oko **7 s**
   (recepti i dugi spiskovi; recept traži dva klika). Ako LUMI ne stigne za 8 s, bira
   pravilo: prvi red spiska, odnosno „Cancel" za dugmiće.
4. Mod javi šta je igra primila i **pogrešan klik ne propušta**: ako klik nije
   LUMI-in izbor, igri se ne preda ništa, nego mod sam preda njen izbor.
   Ruke zakažu, stanu (igrač uzeo miš, igra nije u prvom planu) ili ne stignu — mod
   preda njen izbor; bot ga traži najkasnije posle 16 s, a mod sam preuzima na 20 s
   (rok). Nestane li bota, mod odmah preda izbor, pa igra ne stoji.
   Prozor koji igrač sam otvori mišem ostaje otvoren ~10–12 s, jer ruke čekaju
   10 s mira misa.

Potvrđeno u igri (1.128, 2026-10-07):
- kursor i klik preko `SendInput` stižu do igre; slika ekrana (GDI) radi dok je igra
  bez okvira preko celog ekrana; OCR čita font igre („OK" pročita kao „0K", što se trpi);
- obični spisak se bira **jednim klikom na red** (nema dugmeta za potvrdu);
- „Cook…" (`UiRecipePicker`) traži **dva klika**: recept se raširi, pa se bira
  veličina porcije; svaka veličina je poseban red (`RecipePickerRow.display_name`);
- prozori sa dugmićima imaju natpise („OK", „Cancel") koji se nalaze čitanjem;
- Enter ne potvrđuje ništa; tastatura ide u konzolu za cheatove ako je otvorena, pa
  ruke pre kucanja uvek kliknu u polje;
- dok je prozor otvoren igra sama stoji, a kad ga zatvori mod, igra nastavlja.

Bezbednost ruku: rade samo dok je `TS4_x64.exe` u prvom planu i samo unutar prozora
igre; staju čim igrač pomeri miš; `lumi.pause` ih isključuje. U OBS-u mora biti
uključeno „Capture Cursor".

### Ruke za sve: živ kursor i pravi klikovi (faza R, etapa 2)

Odluka 2026-10-21: osim prozora koji iskaču, igra se trenutno igra preko API-ja —
mod ubaci radnju Simu, a kursor stoji. Gledalac to primeti. Zato **sve što igrač
radi mišem rade ruke**, a mod ostaje samo rezerva. Kursor uz to mora da izgleda kao
ruka čoveka: putanja je glatka, ponekad preleti cilj, a dok se čeka stoji mirno
(izmena 2026-10-22 posle probe u igri: bez drhtanja).

**Cilj (kako znamo da je gotovo):** jedan dan u igri u kom gledalac vidi da se
svaka radnja desi klikom — kursor ode do predmeta, otvori se kružni meni, klik na
radnju — i u kom kursor nijednom ne stoji „mrtav". Log broji koliko radnji su
uradile ruke, a koliko mod; cilj je bar 9 od 10 rukama *(moja procena, korisnik
može da promeni)*.

**Nije cilj:** Build i Buy mod, CAS, igranje bez moda. Mod i dalje zna sve i
garantuje da se igra ne zaglavi.

**Neuspeh i kad „radi":** kursor koji se trza, skače ili pravilno ponavlja isti
pokret; klik na nešto što LUMI nije izabrala (pogrešna radnja koja se stvarno
izvrši); igra koja stoji jer ruke čekaju.

#### Odluke korisnika (2026-10-21)

| Pitanje | Odluka |
|---|---|
| Šta mora da se vidi | **Pravi klikovi za sve.** Igra radnju dobija od miša; mod uskače samo kad ruke ne uspeju. |
| Kako ruke nađu predmet | **Mod pomeri kameru** na predmet (kao kad igrač klikne na portret), kursor ode na sredinu i klikne; mod javi šta je pogođeno i ruke isprave. |
| Kursor dok se čeka | ~~Blago luta i drhti.~~ **Izmena 2026-10-22 posle probe u igri** (korisnik: „random se treska i pomalo pomera"): **stoji potpuno mirno**, bez drhtanja i pomeranja u mestu; na svakih 20–60 s jedan miran pokret sa razlogom (do Sima, do potrebe koja opada ili do sata) i tamo ostane. Ništa ne klikne. |
| Ljudske greške | **Preleti pa ispravi**: ponekad pređe malo preko cilja ili stane pored, pa se vrati. Klik uvek ide na pravo mesto. |
| Šta još prelazi na ruke | **Sve četiri grupe**: brzina i pauza igre, druženje sa Simovima, otkazivanje radnji, telefon i meniji (veštine, karijera). |
| Redosled | **Prvo živ kursor, pa klikovi**; korak 2 iz etape 1 (LUMI čita prozor) ulazi tamo gde se poklopi. |
| Kad ruke zakažu | **Još jedan pokušaj, pa mod**: ruke zatvore šta su otvorile i probaju još jednom; ako opet ne uspe, mod ubaci radnju, a u `logs/hands/` ostaje slika i razlog. |
| Igrač pomeri miš | **Ruke odmah stanu i same nastave posle 10 s** mira dok je igra u prvom planu. Šta je u međuvremenu trebalo kliknuti, uradi mod. |
| Ko bira u kružnom meniju | **Zavisi**: obično ruke samo izvrše LUMI-in izbor (meni se otvori, kursor „pogleda" ~1 s, klik). LUMI sama čita meni i bira kad: njenog izbora nema u meniju; druži se sa drugim Simom; prvi put otvara meni na tom predmetu; i ponekad nasumično. |

#### Kako radi

**Živ kursor** (`src/simsbot/hands/input.py`)
- *Bez drhtanja:* putanja je glatka kriva (izmena 2026-10-22 posle probe u igri;
  prvobitno je dodavano sitno odstupanje do ~2 px, što je u igri izgledalo kao
  treskanje). Ruke i dalje posle svakog svog pomeraja pamte gde su
  (`CURSOR_TOLERANCE = 6`), da bi tuđi pomeraj miša prepoznali.
- *Prelet:* kod dužih pokreta (npr. preko ~300 px) u oko trećini slučajeva kursor
  stane 5–25 px iza ili pored cilja, zastane 80–200 ms i kratkim drugim pokretom
  dođe na cilj. Klik se šalje tek kad je kursor na cilju.
- *Mirno čekanje:* dok nema posla, kursor **stoji potpuno mirno** (nema drhtanja ni
  sitnog pomeranja u mestu). Na svakih 20–60 s (nasumično) napravi jedan miran,
  spor pokret (1,4–2 puta sporiji, bez preleta) sa razlogom: do Sima (težina 0,5),
  do potrebe koja opada (0,3) ili do sata (0,2), i tamo ostane do sledećeg pokreta.
  Pokret je uvek bar 20 px. Izmena 2026-10-22 posle probe u igri.
- Lutanje drži razmak od ivica ekrana (~60 px), jer igra pomera kameru kad je kursor
  uz ivicu, i nikad ne klikne, ne skroluje i ne pritiska taster. Kursor van prozora
  igre se ne dira.

**Igrač i ruke**
- Ista provera kao danas (kursor nije tamo gde su ga ruke ostavile), ali radi i
  dok kursor čeka.
- Kad igrač pomeri miš: tekući posao staje, a radnju završava mod. Ruke zatim
  čekaju 10 s bez pomeranja miša, uz igru u prvom planu, pa nastavljaju (lutanje i
  sledeći poslovi). `lumi.pause` ih i dalje gasi potpuno.

**Klik na predmet i kružni meni**
1. Bot dobije LUMI-in potez (rečenica + do 3 radnje). Za svaku radnju bot traži
   „posao za ruke": koji predmet ili Sim, koja radnja (put kroz meni, npr.
   „Friendly… → Chat"), i šta posle (prozor, kuvanje). Zato mod uz svaku radnju
   iz spiska šalje i ID i položaj predmeta, i put kroz meni onako kako ga igra
   ispisuje (imena kategorija i stavke). Radnje idu jedna za drugom, kao kod
   igrača koji ih slaže u red.
2. Mod za to vreme **ne ubacuje radnju sam**, nego čeka ruke najduže ~15 s
   *(moja procena)*. Bot to modu javi u odgovoru na stanje („ruke rade X"), a kad
   ruke završe ili odustanu, javi ishod.
3. Mod pomeri kameru na predmet (potvrđeno u kodu igre 1.128, modul `camera`:
   `focus_on_object(object, follow)` sa `follow` uvek `False` da kamera ne ostane
   zakačena za Sima; rezerva `focus_on_position`; `focus_on_sim` postoji takođe).
   Ruke sačekaju da se slika smiri
   (poređenje dve slike ekrana) i kliknu na sredinu predmeta. Igra radi normalnom
   brzinom dok ruke klikću *(moja odluka: ni igrač ne pauzira za svaki klik)*.
4. Mod javi šta je klik pogodio (igra šalje `interactions.choices` →
   `generate_choices` → `create_pie_menu_message`, poruka `PieMenuCreate` sa
   stavkama i pogođenim predmetom; pri prelasku kursora preko predmeta verovatno
   zove `interactions.has_choices` — da se proveri u probi). Pogrešan predmet → ruke zatvore meni (klik u prazno ili Esc) i
   probaju malo pomereno.
5. Kružni meni: ruke nađu natpis čitanjem ekrana (isti OCR i isto traženje
   natpisa kao u prozorima), kursor „pogleda" ~1 s, pa klik. Za podmenije
   („Friendly…", „More Choices") se ponavlja. Ako se posle klika otvori prozor
   („Cook…"), nastavlja postojeći postupak za prozore.
6. Mod potvrdi da je radnja ušla u red radnji (izbor stiže kao `interactions.select`
   → `Client.select_interaction`, izvor radnje je „pie menu").
   Ne uđe → još jedan pokušaj od koraka 3 → pa mod ubaci radnju sam.

*Kako sada radi (R2.2, napisano i testirano, čeka probu u igri):*
1. LUMI-in odgovor sa radnjama dobije `hands: true` i rok (`hands_max_seconds`: 15 s,
   a 8 s kad je radnja zbog opasnosti — glad, WC, energija; za požar nema ruku, mod
   ubacuje odmah). Mod grupu čuva i šalje `hands_batch` (po radnji: meta, korak,
   pokušaj, razlog); dok ruke rade, mod radnju **ne** ubacuje sam. Bot čuva rok
   13 s (ili rok − 2 s) po radnji; igra sve vreme teče. `lumi.pause` odbacuje ostatak grupe.
2. Nalog `hands_job` (bot → mod): `focus`, `clicking`, `giveup` i `wait` (samo otkucaj, čim posao krene,
   da mod ne pomisli da je bot nestao dok ruke stižu na red; mod ga samo upiše kao „čuo sam bota").
   Radnje idu jedna po jedna: sledeća krene tek kad mod javi da je prethodna gotova
   (`done` / `pushed` / `failed`), i ne dok je otvoren prozor igre (njega vodi
   `WindowLead`). Tok jedne radnje (`run_click_job`): nalog `focus` (kamera) →
   ruke čekaju da se slika smiri **poređenjem slika** (do 3 mirne slike zaredom, najviše
   2,5 s) → nišan → nalog `clicking` (mod traži LUMI-inu stavku u meniju) → klik →
   put kroz meni → pogled ~1 s samo pred poslednjim klikom → klik → mod potvrdi da je
   radnja u redu **od igrača** (izvor `pie_menu`).
3. Nišan se **uči** (`cache/hands_world.json`): za svaku vrstu predmeta pamti se pomak
   klika od sredine slike koji je pogodio (i promašaji); počinje se podrazumevanim
   (0, −5, −10, +5, −15, −20 % visine), pa pogođenim pomacima te vrste, pa zbirnim.
   Ako igra javlja hover, ruke prelaze preko prvih tačaka i klikću tek tamo gde je
   igra rekla da je meta. Pamte se i: da li hover radi, da li Esc otvara meni igre
   (tada se meni zatvara klikom u prazno), najduže smirivanje slike i raspored natpisa u
   kružnom meniju (za pogađanje kad OCR ne vidi natpis).
4. Natpis u meniju: prvo obično traženje teksta, pa uz **tačan spisak natpisa iz moda**
   (svaki red sa ekrana se dodeli najsličnijem natpisu iz spiska, pa se traži onaj
   koji je LUMI-in), pa uvećani isečak oko tačke klika, pa „More Choices", pa zapamćeno
   mesto. Putanja kroz kategorije dolazi iz moda (`want.path`).
5. **Mod odbija pogrešan izbor u meniju**: dok ruke rade, `select` koji nije LUMI-ina
   stavka ne stiže do igre (u logu: `select ... ignored`), pa pogrešan klik ne izvrši ništa.
6. Neuspeh: pogrešan predmet / zid / bez menija → Esc (samo dok je meni na ekranu) pa
   drugi pokušaj malo pomereno (isti pomak se ne ponavlja); dva promašaja, ili drugi sprat,
   ili ruke stanu (igrač pomerio miš, igra nije u prvom planu) → nalog `giveup` i mod
   ubacuje radnju sam (`push_super_affordance`, kao pre ruku). U `logs/hands/bot-*/<grupa>-<i>.png`
   i `.json` ostaju slika (krstić na tačkama klika) i razlog. Ako igra primi izbor, a mod ne
   vidi radnju u redu, nema trećeg pokušaja (radnja bi ušla dvaput).
7. Ishod: konzola bota ispisuje `-> <radnja>: rukama` ili `-> <radnja>: mod (<razlog>)` i
   `Radnje: N rukama, M mod`; LUMI-ina potvrda (`krenulo`) dobija ` (mod)` kad je radnju zadao
   mod. Rok od 15 s za potvrdu igre ne važi dok mod javlja `hands_batch` te grupe.
8. `sims_bot.py` šalje `reload_mod` u prvih 5 s posle prvog stanja (mod učita noviju
   razvojnu kopiju); `--no-hands` gasi i radnje (mod ubacuje kao pre). `scripts/world_probe.py
   --front-only` dovede igru u prvi plan i izađe (0 ili 4), bez servera i bez miša.

**Kad LUMI sama čita meni**
- Mod pošalje šta piše u otvorenom meniju; LUMI kaže rečenicu i izabere jednu
  stavku. Format odgovora je isti kao za prozore (korak 2 etape 1), pa se ta dva
  posla rade zajedno.
- „Prvi put na predmetu" se pamti po vrsti predmeta i preživljava restart, u
  `cache/` *(moja odluka)*. „Ponekad nasumično" je oko jednom u deset otvaranja
  menija *(moja procena)*.
- Dok LUMI odlučuje, meni ostaje otvoren i kursor polako prelazi preko stavki.

**Ostalo što prelazi na ruke**
- *Brzina i pauza igre:* tasteri igre za pauzu i brzine 1–3 umesto današnjeg
  `set_game_speed` iz moda; mod proveri da se brzina stvarno promenila.
- *Otkazivanje:* klik na ikonicu radnje u redu radnji gore levo (gde se pojavi X).
  Mod kaže koja je po redu, ruke kliknu; mod proveri da je otkazana.
- *Druženje:* klik na drugog Sima, pa kategorija, pa radnja. Mod pomera kameru na
  tog Sima; ako se pomeri pre klika, ruke ponove.
- *Telefon i meniji:* telefon kod portreta dole levo, panel veština i karijere.
  To su dugmići interfejsa bez teksta, pa se njihovo mesto prvo izmeri u probi i
  zapiše po rezoluciji; meniji koji se otvore posle toga imaju tekst i čitaju se.

#### Redosled izrade

Svaki korak se završava probom u igri, pa commitom.

| Korak | Šta | Gotovo kad |
|---|---|---|
| **R2.0** | Živ kursor: prelet, mirno čekanje sa pokretom na 20–60 s, nastavak posle 10 s (izmena 2026-10-22: bez drhtanja) | u igri, kursor između poslova stoji mirno i povremeno ode do Sima, potrebe ili sata; prozori i dalje rade; pomeranje miša zaustavi ruke, a posle 10 s nastave — napisano i testirano, čeka probu u igri (`hands_probe.py`) |
| **R2.1** | Proba sveta (kao korak 0): pomeranje kamere iz moda, klik na sredinu ekrana, mod čuje šta je pogođeno, OCR kružnog menija, izbor stavke | za frižider, krevet i drugog Sima se zna da li i kako sve ovo radi; mere i iznenađenja zapisani ovde — napisano i testirano (`scripts/world_probe.py`), čeka probu u igri |
| **R2.2** | Klik na predmet + kružni meni u pravoj igri, sa pokušajem i rezervom | dan u igri: obične radnje idu rukama, mod uskače samo kad ruke dva puta ne uspeju; brojač `Radnje: N rukama, M mod` u konzoli bota bar 9 od 10 rukama — napisano i testirano, čeka probu u igri |
| **R2.2a** | Sitne ispravke posle prve probe: proba sveta više puta u istoj igri, neuspelo kuvanje se uvek prepoznaje | vidi „Izmena posle prve probe u igri (2026-10-26)" — napisano i testirano, čeka probu u igri |
| **R2.2b** | Ruke uče kameru u toku obične igre (bez posebne probe): gde je predmet na ekranu, tasteri kamere, interfejs | vidi isto — napisano i testirano, čeka probu u igri |
| **R2.2c** | Klik bez centriranja: predmet na ekranu → pravo do njega; van ekrana → kamera tasterima | vidi isto — druga proba (2026-10-26) je pokazala da prvi pokušaj uvek promaši (model kamere nije ništa naučio, početna žižna 1,07·H umesto ~1,6·H). Ispravka 2026-10-27 (`docs/superpowers/plans/2026-10-26-nered-kamera-kursor.md`): uči se iz svakog hovera (igra uz hover javlja tačku sveta pod kursorom), do 3 ispravke ka meti umesto 4 fiksne tačke, dijagnostika u JSON-u promašaja; bez potvrde hoverom nema klika — radnja ide modu. Napisano i testirano, čeka probu u igri |
| **R2.2d** | Ljudski kursor: brz pokret + ispravke, promenljiva brzina, zastoji | vidi isto — 2026-10-27: zamah koji stane pored cilja pa 1–2 ispravke, svoj tempo po pokretu, zastoj ~1 u 6, različito oklevanje, klik pomeren 4–14 px uz hover proveru; kad vremena nema, pokret se skrati. Napisano i testirano, čeka probu u igri |
| **R2.2e** | Sadržaj za gledaoce: manje TV-a, kuvanje koje ne propada | vidi isto — TV napisan i testiran, čeka probu u igri; kuvanje čeka proveru pulta. 2026-10-27: LUMI u „Keep in mind" dobija nered u kući (pokvareno, bare, prljavo posuđe; posle 3 sata igre i koliko dugo traje), persona traži da se to reši istog dana. Napisano i testirano, čeka probu u igri. Posle probe 2026-10-27 (Sim podigne tanjir pa ga spusti, LUMI pet puta zaredom zada isto): napomena se ne prikazuje dok je neka telesna potreba ispod 35 (potrebe pre nereda) i blaža je; tanjir koji je LUMI zadala, a posle 30 min igre je i dalje tu, znači propalo čišćenje — LUMI to saznaje, a posuđe se ne nudi 4 sata igre. Ruke: kad pomereni prvi pokušaj promaši sitan predmet (tanjir ~24 px, pomak 8–11 px), sledeća tačka je baš izračunata. Napisano i testirano, čeka probu u igri |
| **R2.3** | LUMI čita meni i prozore (spojeno sa korakom 2 etape 1) | u sva četiri slučaja LUMI komentariše ponuđeno, kursor ide na njen izbor |
| **R2.4** | Druženje, otkazivanje, brzina igre | ove radnje se na strimu vide kao klikovi i tasteri |
| **R2.5** | Telefon i meniji | poziv prijatelju i panel veština rade rukama |

#### Šta još nije provereno (rizici)

- Da li `focus_on_position` kameru pomera glatko ili je prebaci naglo. Nagli skok
  izgleda neprirodno; tada ruke pomeraju kameru same tasterima ili točkićem.
- Gde je predmet na ekranu kad je kamera na njemu: sredina slike je tačka na podu,
  a frižider je visok, pa klik verovatno ide malo iznad sredine. Meri se u R2.1.
- Da li OCR pouzdano čita kružni meni (beli tekst na providnoj pozadini, preko
  slike sveta).
- Da li igra ima uključeno pomeranje kamere uz ivicu ekrana; od toga zavisi koliko
  daleko od ivica kursor sme da luta.
- Zidovi i spratovi: posle pomeranja kamere predmet može biti iza zida ili na
  drugom spratu. U R2.1 se proverava koliko često se to dešava; dok se ne reši,
  taj klik promaši i radnju preuzme mod.
- Trošak: svako LUMI-ino čitanje menija je još jedan poziv modelu. Ako izađe
  skupo, smanjuje se „ponekad nasumično".
- Rezultati probe sveta (R2.1) su u `logs/hands/<vreme>/world/summary.txt` i
  upisuju se ovde posle probe u igri.

**Proba u igri za R2.2** (radi korisnik ili kontroler; igra u „Windowed Fullscreen",
sejv učitan, Sim kod kuće; OBS „Capture Cursor" uključen ako se snima)
1. `.venv\Scripts\python.exe tests\sims\run_all.py` (svi osim `m2`/`m3` prolaze), pa
   `.venv\Scripts\python.exe sims_mod\build.py --install`.
2. Osvežavanje moda: pokretanje `sims_bot.py` šalje `reload_mod`; u
   `Documents\Electronic Arts\The Sims 4\mod_logs\lumi_sims.log` mora da piše
   `lumi.reload: osvezeno ...` sa vremenom posle `--install`. Ako mod u igri nema
   `"reload_mod"` (stariji od R2.1), korisnik jednom ukuca `lumi.reload` (Ctrl+Shift+C)
   ili restartuje igru.
3. Kontroler (korisnika nema): `scripts\world_probe.py --front-only` → `FRONT: ok`; odmah
   zatim `src\sims_bot.py` → u konzoli „Ruke: ukljucene…". Pauziranu igru bot ne pušta
   (LUMI ne igra dok igra stoji): korisnik je pre odlaska ostavi da teče, ili se proba
   radi uz korisnika.
4. Šta se proverava:
   - **a. Jedna radnja** (uz korisnika, ne dira miš): kad LUMI izabere npr. „Have a Quick
     Meal" — kamera ode na frižider, kursor ode na njega, klik, meni, kursor ~1 s pored
     stavke, klik; Sim krene. Konzola bota: `-> <tekst>: rukama`; log moda:
     `Ruke: ... - u redu od igraca`.
   - **b. Podmeni**: radnja sa kategorijom (npr. uzina iz podmenija, „More Choices" kod
     predmeta sa mnogo radnji) — dva klika u meniju.
   - **c. Promašaj**: kad prvi klik pogodi drugi predmet — Esc, drugi pokušaj malo
     pomereno; dva promašaja → `-> <tekst>: mod (<razlog>)` i slika
     `logs\hands\bot-*\<grupa>-<i>.png`.
   - **d. Igrač**: pomeri miš dok kursor radi → `Ruke stoje: igrac koristi mis`, radnju
     odmah ubaci mod; posle 10 s mira ruke nastavljaju.
   - **e. Prozor posle klika**: ako stavka otvori prozor, posle klika preuzima tok
     prozora (LUMI-ina rečenica, klik u prozoru); radnja se ne broji kao promašaj.
   - **f. Opasnost**: glad ispod 10 → radnja ide rukama najviše 8 s, inače mod; požar →
     mod odmah, bez kursora.
   - **g. Igra**: 15–20 min običnog igranja (može i kontroler bez korisnika, korak 3).
5. Šta kontroler čita posle (bez gledanja ekrana): konzola bota — zbir svih redova
   `Radnje: N rukama, M mod` (cilj ≥ 9/10); log moda — `Ruke: grupa ... - N rukama, M mod`
   i razlozi `mod ubacio sam (...)`; `logs\hands\bot-*\*.json` — razlozi promašaja;
   `cache\hands_world.json` — naučeni pomaci po vrsti predmeta, `hover`, `esc_opens_menu`,
   `settle.max`. Nijednom u logu moda ne sme da piše da je izvršena stavka koja nije
   LUMI-ina (čuvar: `select ... ignored` je dozvoljen, to je odbijen pogrešan klik).
6. Gotovo kad: a–f se vide kako je opisano, g daje ≥ 9/10 rukama i nijednu igru koja
   stoji zbog ruku. Tek posle potvrde korisnika kontroler pravi završni commit i upisuje
   mere ovde (push po dogovoru sa korisnikom).

Odluke planera za R2.2: požar → mod odmah; ivica (glad/WC/energija) čeka ruke najviše
8 s; radnja sa prekidom (TV) ide rukama, a zabavu zaustavlja mod posle potvrde (klik na X
je R2.4); meta na drugom spratu → odmah mod, bez drugog pokušaja; socijalne radnje se ne
nude u spisku (R2.4); pomaci se pamte po tačnom tipu predmeta uz zbirni „podrazumevani"
za nepoznate tipove (posle R2.1 početni pomaci se mogu zameniti izmerenim); pauziranu
igru bot ne pušta.

#### Izmena posle prve probe u igri (2026-10-26)

**Šta je proba pokazala.** LUMI je igrala rukama: 8 od 8 radnji je urađeno klikom
(frižider, krevet, TV, tuš, kuvanje, kanali), bez ijednog promašaja i bez rezerve
moda. Dve ispravke iz pregleda su potvrđene u igri i pushovane na granu
`r2-0-ziv-kursor` (8ee3b4c, 6cf12d5). Korisniku se rezultat dopao, ali:

- **Kamera iz moda je glupa.** Mod skoči kamerom na predmet (proba sveta: „skok 0,14 s",
  ne klizi), pa kursor uvek klikne na sredinu ekrana. Igrač to ne radi: on pomeri
  kameru sam, ili predmet već vidi i samo klikne na njega.
- **Kursor je još malo robotski:** uvek ide na sredinu, putanja je jedna savršena
  kriva, a svaki pokret traje skoro isto.
- **TV je dosadan gledaocima.** Od 34 LUMI-ine radnje do sada 7 je TV (komedija,
  kanali), a 7 je „Clean Up".
- **Kuvanje koje propadne.** „Cook: BLT" je uzeo namirnice (−4 simoleona), pa ih Sim
  spustio i otišao na TV. Logovi od 24.9. do danas pokazuju obrazac: kad jelo ide na
  **šporet** (`stove MakeFood`), kuvanje uspe; kad ide na **pult**, Sim stigne do pulta
  (`counter Ico Transition`), odmah spusti namirnice (`putdownchooser`) uz reakciju na
  smrad (`reaction SmellBad`). Isto se desilo i kad je radnju zadao mod (25.9., 21.10.),
  pa nije do ruku. Bot to nije javio LUMI, jer provera „kuvanje nije uspelo" čeka da
  Sim bude besposlen, a on je odmah otišao na TV. Pretpostavka (nije provereno u igri):
  pult je zauzet ili prljav (pokvaren tanjir), pa jela sa pulta ne mogu da se spreme.
- Proba sveta se drugi put u istoj igri ne pokrene: mod pamti brojeve naredbi prve
  probe, a nova proba ponovo kreće od 1 (mod je smatra starom). Do ispravke pomaže
  `lumi.reload`.
- Ivica ekrana: kamera se pomera već kad je kursor 30 px od ivice; lutanje drži 60 px,
  pa je to u redu.

**Odluke korisnika (2026-10-26)**

| Pitanje | Odluka |
|---|---|
| Kako ruke dovode predmet na ekran | **Bez kamere ako se predmet vidi**: kursor ode pravo do njega i klikne. Ako se ne vidi, ruke pomere kameru tasterima kao igrač, pa kursor nađe predmet. Kamera iz moda ostaje samo rezerva. |
| Šta je robotski kod kursora | Uvek ide na sredinu; previše savršena putanja; ista brzina svaki put. (Pogled ~1 s u meniju nije smetao.) |
| Manje TV-a | **Uputstvo + ograničenje**: u LUMI-inoj ličnosti piše da je TV dosadan za gledaoce; uz to se TV ne nudi neko vreme posle gledanja, osim kad je zabava kritična. |
| Push | Grana `r2-0-ziv-kursor` pushovana kao rezerva, nije spojena u `main`. |

**Cilj (kako znamo da je gotovo):** jedan sat igre u kom kamera nijednom ne skoči
sama na predmet (osim kad ruke dvaput ne uspeju), kursor klikne gde god je predmet na
ekranu, a pokreti se međusobno razlikuju po brzini i obliku; TV najviše jednom u
nekoliko sati igre; nijedno kuvanje ne propadne bez da LUMI to sazna i nešto uradi.
I dalje bar 9 od 10 radnji rukama.

**Nije cilj:** okretanje i zumiranje kamere radi lepote kadra, druženje (R2.4),
telefon i meniji (R2.5).

##### R2.2a — sitne ispravke posle probe

1. **Proba sveta više puta u istoj igri:** proba broji naredbe od vremena pokretanja
   (kao bot grupe radnji), pa se nova proba nikad ne meša sa starom. Samo strana bota,
   mod se ne menja.
2. **Kuvanje koje propadne se uvek prepoznaje:** posle LUMI-inog kuvanja bot gleda red
   radnji. Ako su namirnice uzete (`fridge CreateTray`), a u roku od ~30 min igre
   *(moja procena)* nema pripreme (`MakeFood`, `cook`), ili se pojavi spuštanje
   (`putdownchooser`, `put down anywhere`), kuvanje je propalo — i kad Sim odmah ode na
   nešto drugo. LUMI dobije u „What just happened" šta se desilo i gde (pult ili
   šporet), a kuvanje se neko vreme ne nudi (postojeće `cook_blocked_until`; unapred se
   ne zna koje jelo ide na pult, pa se ne nudi nijedno). Ista provera važi i za pravila
   (`rules.cook_watch_step`). Provereno na svim starim logovima: 7 uspelih kuvanja
   prepoznato kao uspeh, 4 propala kao propala.
3. **Početak: LUMI čeka da korisnik pusti miš** (proba 2026-10-26: korisnik je posle
   pokretanja bota mišem prešao u igru, ruke su to videle kao igrača, pa je mod sam ubacio
   LUMI-in prvi potez — WC i krevet bez kursora). Ruke sada kreću u „pauzi igrača": tek posle
   10 s mira sa igrom u prvom planu bot prvi put pita LUMI (konzola: „Ruke cekaju…", pa
   „Ruke spremne - LUMI krece."). Najduže 60 s, pa LUMI kreće i bez ruku. Važi samo na
   početku; kad korisnik kasnije pomeri miš, mod i dalje odmah preuzima (odluka korisnika
   2026-10-26). Napisano i testirano, čeka probu u igri.

##### R2.2b — ruke uče kameru u toku obične igre (bez posebne probe)

**Odluka korisnika 2026-10-26:** posebna proba ne postoji. Proba sveta
(`scripts/world_probe.py`) pauzira igru i klikće predmete samo radi merenja, a to na
strimu izgleda glupo; više se ne pokreće. Sve se uči na pravim LUMI-inim radnjama u
kući, dok igra teče.

Mod već dobija od igre položaj kamere i tačku u koju gleda (`camera.update`), a zna i
položaj svakog predmeta. Iz toga bot računa gde je predmet na ekranu.

1. **Gde je predmet na ekranu:** ugao vidnog polja kreće od procene. Kod svake prave
   radnje kursor ide na izračunato mesto, igra javi šta je pod kursorom (`hover`), pa se
   razlika upiše u `cache/hands_world.json` (zajedno sa visinom klika po vrsti predmeta:
   frižider je visok, pa je klik iznad tačke na podu). Prvih nekoliko radnji kursor
   pred ciljem ispravi pravac više puta, kao igrač koji traži; posle sve manje.
2. **Tasteri kamere:** mere se kad ih ruke prvi put pritisnu za pravu radnju (koliko se
   tačka gledanja pomeri za kratak pritisak).
3. **Interfejs:** mesta panela (portret i potrebe dole, panel dole desno, paneli gore
   levo, dugmad gore desno) kreću od procene po rezoluciji i ispravljaju se kad igra
   javi da je pod kursorom interfejs, a ne predmet.
4. Dok projekcija nije naučena, rezerva je današnji put (kamera iz moda), pa igra
   nikad ne stoji.
5. Gotovo kad: posle ~10 pravih radnji izračunato mesto pogađa metu iz prvog puta u
   bar 9 od 10 slučajeva.

*Kako sada radi (R2.2b + R2.2c, napisano i testirano 2026-10-26, čeka probu u igri; plan izrade
`docs/superpowers/plans/2026-10-26-r2-2bc-kamera-rukama.md`):*
- Mod dok ruke rade šalje `camera` (položaj kamere i tačka gledanja, iz modula `camera` igre)
  i `pos` mete (za tekuću metu osvežen u svakom stanju). `camera` događaji više ne idu botu.
- Bot (`hands/view.py`) računa gde je meta: projekcija sa žižnom daljinom, „ogledalom" i
  visinom klika po vrsti predmeta iz pamćenja (`cache/hands_world.json`, odeljak `view`).
- **Učenje iz tačke klika, ne iz pogotka:** pogodak tamo gde je bot predvideo ne govori ništa
  novo, pa se uči iz `pick` — tačke sveta koju igra javi uz svaki otvoren meni. Iz para
  piksel ↔ tačka se uče žižna daljina, ogledalo i visina klika, i kad je kamera bila iz moda.
- Dok se ne zna da li je slika u ogledalu, ruke probaju i preslikanu tačku (druga po redu);
  pogodak tamo zapamti ogledalo.
- Strelice (ne W/A/S/D): kratki pritisci dok meta ne dođe u srednji deo ekrana (60 %);
  brzina i smer se mere posle svakog pritiska. Ako se kamera dvaput zaredom ne pomeri,
  strelice se preskaču, a ponovo se probaju posle 10 poslova.
- Prvi pokušaj je sopstveni; drugi je stari put (kamera iz moda); pa mod ubacuje sam.

##### R2.2c — klik bez centriranja

Tok jedne radnje (zamenjuje „nalog `focus`" iz R2.2):
1. Bot izračuna gde je meta na ekranu (R2.2b).
2. **Na ekranu i van interfejsa:** kursor ide pravo do nje. Pred ciljem igra javi šta
   je pod kursorom; ako nije meta, kursor se malo pomeri (najviše 2 ispravke), pa klik.
3. **Van ekrana ili iza interfejsa:** ruke drže taster za pomeranje kamere u pravcu
   mete, kratkim pritiscima, dok meta ne uđe u sigurni deo ekrana; pa korak 2. Kursor
   za to vreme stoji ili blago ide u pravcu mete (igrač gleda kuda ide).
4. **Drugi sprat / iza zida:** kao danas — jedan pokušaj, pa mod.
5. **Rezerva:** kad ruke dvaput ne uspeju, mod centrira kameru (kao do sada), pa još
   jedan klik; tek onda mod ubaci radnju sam.
6. Kamera se posle klika ne vraća na Sima (igrač je ostavi gde jeste); za Sima koji se
   kreće važi isto pravilo kao za predmet, uz ponovno računanje pred sam klik.

##### R2.2d — ljudski kursor

Važi i za klikove i za lutanje; drhtanje i dalje ne postoji.
1. **Brz pokret pa ispravke:** pokret do cilja je jedan brz zamah koji stane malo pored
   cilja (na 85–97 % puta, 3–12 px u stranu) *(moja procena)*, pa 1–2 kratka, spora
   ispravljanja do tačke klika. Postojeći prelet (stane iza cilja) ostaje kao ređi slučaj.
2. **Promenljiva brzina:** svaki pokret dobija svoj tempo (0,75–1,4 puta od osnovnog)
   *(moja procena)*; povremeno (oko 1 u 6) kratak zastoj od 0,1–0,3 s na pola puta, i
   različito oklevanje pred klikom (0,05–0,4 s).
3. **Ne uvek u isto mesto predmeta:** klik ide u nasumičnu tačku unutar dela predmeta
   koji igra prepoznaje (uz `hover`), ne uvek u isti piksel.
4. Gotovo kad: korisnik u igri kaže da ne izgleda robotski; testovi proveravaju da
   nijedan klik ne ode van mete i da su pokreti različiti.

##### R2.2e — sadržaj za gledaoce

1. **TV:** u `persona/sims.md` ide kratko pravilo da je TV gledaocima dosadan i da bira
   veštine, druženje, hobije i Simov cilj (Andrew: Bodybuilder → vežbanje), a TV samo
   kad nema ničeg drugog. Uz to bot ne nudi TV radnje (sve na TV-u: gledanje, kanali)
   **4 sata igre** *(moja procena)* posle LUMI-inog TV-a, osim kad je zabava ispod 15
   i nema druge zabave na spisku.
2. **Kuvanje:** uzrok se prvo proveri u igri — korisnik pogleda pult (ili `lumi.inspect
   counter`): šta stoji na njemu, ima li slobodnog mesta. Zavisno od nalaza:
   - pult zauzet/prljav → LUMI dobije u „Keep in mind" da je pult zauzet i ponudu
     „Clean Up" za taj pult/tanjir; dok je zauzet, jela sa pulta se ne nude;
   - pult nije problem → istraga dalje (kod igre za `putdownchooser` pri kuvanju), bez
     nagađanja.
3. Gotovo kad: sat igre bez propalog kuvanja koje LUMI nije primetila, i TV najviše
   jednom u 4 sata igre.

**Redosled:** R2.2a → R2.2e (ne zavisi od ruku, može uporedo) → R2.2b i R2.2c zajedno
(učenje ide uz prave klikove) → R2.2d.
Svaki korak: testovi, pa proba u igri sa korisnikom, pa commit i push na granu.

**Šta još nije provereno (rizici ove izmene)**
- Da li `camera.update` šalje i ugao kamere (zum), ili samo položaj i tačku gledanja;
  bez toga se vidno polje meri po visini kamere.
- Tasteri kamere u ovoj instalaciji igre (podešavanja mogu biti promenjena).
- Da li kretanje kamere tasterima izgleda prirodno na strimu (brzina, trzaji).
- Ograničenje TV-a ne sme da ostavi Sima bez zabave: zato izuzetak kad je zabava
  kritična.

### Skraćeni plan do prvog strima (2026-10-26)

Korisnik želi prvi strim za **2–3 nedelje**. Pun plan („ceo život Sima": izlasci,
karijera, selidba) procenjen je na 25–30 radnih dana, pa je obim za prvi strim skraćen.
Ostalo dolazi posle, kao nove epizode na strimu.

#### Odluke korisnika (2026-10-26)

| Pitanje | Odluka |
|---|---|
| Šta prvi strim ima | **Život kod kuće + ciljevi**: sve u kući rukama, druženje sa ukućanima i gostima, telefon, ciljevi koje LUMI sama bira, glas i avatar. Izlasci (S5), karijera i selidba (S6) posle prvog strima. |
| Dugoročni cilj (posle strima) | Ceo život jednog Sima (Andrew) od tinejdžera do starosti; ostali ukućani žive slobodnom voljom, LUMI reaguje samo kad je bitno. |
| Ko bira pravac života | **LUMI sama, iz profila** (aspiracija, osobine, želje); 1–3 cilja, menja ih posle velikog događaja i to najavi (S4). |
| Rezerva moda | Ostaje retka: bar 9 od 10 radnji rukama. |
| Navike igrača | Otvara panele (veštine, odnosi, karijera, želje), okreće i zumira kameru, pauzira da razmisli, **samo bezopasne greške** (klik pored, pogrešan meni pa Esc, pogrešan panel). Pogrešna radnja Sima se nikad ne izvrši. Učestalost grešaka: ~1 u 20–30 klikova *(moja procena)*. |
| Novi delovi igre | **Odmah rukama** (telefon, prozori, mapa kasnije); mod samo opisuje i čuva. |
| Trošak | Do ~$0,5/h. Navike idu po pravilima sa slučajnošću, ne preko modela. |
| Izdržljivost | Bot igra **3–4 sata** bez korisnika: igra ne zaglavi, Sim ne umre. |
| Kupovina i gradnja | Buy (S8) posle prvog strima, rukama; Build nekad kasnije. |
| Tempo i probe | Korisnik radi 3–4 dana nedeljno; **spojene probe**: 2–3 koraka sa testovima, pa jedna duža proba u igri. Commit i push tek posle potvrde u igri, kao do sada. |
| Glas i avatar (M5) | **LUMI-igrač dobija glas**: ista LUMI koja bira u igri govori, ima avatar i čita chat. Iz `src/main.py` se uzimaju samo delovi (`tts.py`, `avatar.py`, `simli.py`, chat). Radi druga sesija uporedo. |
| Ako kasnimo posle 2 nedelje | Prvo otpadaju **navike igrača** (kamera, paneli, greške); kursor i klikovi ostaju. |
| Kako znamo da izgleda realno | Korisnik gleda igru i sam procenjuje. |

#### Redosled (oko 11 radnih dana)

| # | Šta | Proba u igri | Dana *(moja procena)* |
|---|---|---|---|
| 1 | R2.2a + R2.2e: neuspelo kuvanje se prepoznaje, manje TV-a, proba sveta više puta | zajedno | 1 |
| 2 | R2.2b + R2.2c + R2.2d: proba kamere, klik bez centriranja, ljudski kursor | zajedno | 2 |
| 3 | R2.3 + R2.4: LUMI čita menije i prozore; druženje, otkazivanje, brzina igre rukama | zajedno | 2 |
| 4 | Navike igrača: paneli, pauza da razmisli, okretanje/zum kamere, bezopasne greške | sama | 1 |
| 5 | S1 + S4: ceo profil Sima u promptu; ciljevi koje LUMI bira i prati | zajedno | 1,5 |
| 6 | S3 + R2.5: ukućani i gosti, telefon (poziv prijatelju, poziv u goste) rukama | zajedno | 2 |
| 7 | S7 skraćen: proba od 3–4 sata bez korisnika, popravke | sama | 1,5 |
| — | M5 uporedo (druga sesija): jedna LUMI igra i govori, chat, OBS raspored | test strim | (2) |

Uz 3–4 radna dana nedeljno to je oko 3 nedelje. Posle prvog strima redom: S5 izlasci,
S6 karijera i selidba, starenje kroz ceo život, S8 kupovina, M6 chat utiče.

### Profil Sima (šta može sada)

Uz svako stanje mod šalje kompaktan profil; LUMI ga dobija u svakom pozivu:
uzrast/životna faza · novac · raspoloženje i jačina · potrebe · osobine i
dopadanja/nedopadanja · veštine sa nivoima · škola/posao (nivo, satnica, učinak,
ocene) · odnosi (top N Simova: prijateljstvo, romansa, status) · aspiracija i
napredak · **želje i strahovi (Wants & Fears)** — igra sama kaže šta Sim želi ·
gde je (kuća / javno mesto / tuđa kuća, svet) · vreme i dan · domaćinstvo ·
skorašnji događaji (unapređenje, upozorenje iz škole, poziv…).

### LUMI vodi, pravila čuvaju (faza L)

Probe su pokazale da je bilo obrnuto: pravila su rešavala sve hitno, a kad je Sim
slobodan, njegova slobodna volja izabere nešto pre nego što LUMI stigne na red — pa
LUMI skoro ništa nije birala. Na strimu mora da izgleda (i da bude) kao da LUMI
igra: ona odlučuje o ~90% stvari i o tome *kada* se šta radi, kao čovek koji vodi
svoj život.

- **LUMI bira skoro sve, i hitno.** Kad je potreba niska, dobija napomenu („glad
  15% — jedi uskoro") i sama odlučuje šta i kako. Pravila uskaču samo na ivici
  opasnosti i ako LUMI ne reaguje na vreme: glad ispod 10%, WC ispod 5%, energija
  ispod 5%, požar, računi koji kasne. Bez API-ja pravila rade sve, kao do sada.
- **LUMI zna raspored.** Mod šalje školu i posao (`jobs`: da li je Sim tamo, kad je
  sledeći put — `CareerBase.get_next_work_time` [kod]). Škola i posao se ne
  propuštaju: LUMI budi Sima na vreme (i ako je legao u 5), a ako ne stigne, budi
  ga pravilo. Obroci u normalno vreme, spavanje noću.
- **LUMI preuzima i ono što Sim sam započne.** Mod javlja koje je radnje Sim sam
  izabrao (`auto`: `Interaction.is_autonomous` [kod]); LUMI ga pusti ili prebaci na
  drugo, kao igrač koji klikne. Slobodna volja ostaje rezerva kad bot ne radi.
- **Sve ima njen komentar** — i ono što uradi pravilo (LUMI dobije kratko pitanje
  da to prokomentariše). U M5 se te rečenice izgovaraju na strimu.
- **Šporet po razlici veštine i recepta.** Šansa za požar zavisi od toga koliko je
  veština iznad nivoa recepta (isti nivo ~6%, +1 ~2%, +2 ~1%), pa mod uz svaki
  recept šalje potreban nivo (`Recipe.required_skill_level` [kod]).
- **Brzina kao kad igra čovek.** Potez traje ~10 s stvarnog vremena, što je na brzini 3
  skoro sat u igri. Zato LUMI drži brzinu 2 dok je Sim budan i kod kuće, a san i
  školu premota na brzini 3; mod šalje stanje na ~2,5 s.
- **Bot nestane → pauza.** Ako je bot bio povezan pa nestao duže od 60 s, mod
  pauzira igru i nastavlja je kad se bot vrati — Sim ne živi sam satima.

Trošak: više pitanja LUMI-ju, cilj ostaje ≤ ~$0,5/h.

### Odlučivanje u slojevima

Sa stotinama mogućnosti jedna lista ne može u jedan prompt. Slojevi (od dna):

0. **Sigurnosna mreža — pravila** (postoji: `src/simsbot/rules.py`): kritične potrebe,
   računi, vodovod, buđenje, filtar opasnog (elektronika, pokvarena hrana), + nova
   pravila opasnosti (bazen bez energije, meteor, kravlja biljka, vatra).
1. **Ciljevi (plan LUMI-ja)** — ređe (jednom dnevno u igri ili posle velikog događaja):
   LUMI bira 1–3 cilja iz profila (npr. „part-time posao", „Charisma 5", „najbolji
   prijatelj", „uštedi za kuću", „preseli se u Oasis Springs"). Čuvaju se, prate se.
2. **Aktivnost** — kad je Sim slobodan: meni po oblastima (Potrebe · Zabava ·
   Veštine · Druženje · Škola/posao · Novac · Kuća · Izlazak · Velike odluke), u
   svakoj top-K opcija rangiranih po ciljevima/željama/potrebama. LUMI bira
   opciju (+ stavku pickera ako je unapred poznata).
3. **Odgovori na pitanja igre** — pickeri i prozori, u kontekstu namere iz sloja 2.

Model: Haiku za slojeve 2–3; za ciljeve (retko) Haiku ili Sonnet 5 (jedan red u
kodu). Limit poziva po satu ostaje; cilj ≤ ~$0,5/h.

### Pravila ponašanja (odluke korisnika)

- **Romansa: kao u igri.** Igra sama ograničava po uzrastu (tinejdžer samo sa
  tinejdžerima, bez braka i dece) — mod ne dodaje filtar. Persona drži sve slatko i
  pristojno (bez seksualnog sadržaja), kao i LUMI na strimu.
- **Zlobne/nestašne interakcije: povremeno.** Dozvoljene, persona ih drži retkim i
  zabavnim; filtar opasnog ostaje.
- **Velike odluke (selidba, kupovina kuće, veliki trošak): LUMI sama, uz pravila** —
  mora imati novca (i rezervu za račune), najviše jedna velika odluka u nekoliko dana
  u igri, jasno najavljena u logu (a u M5 i na strimu).
- **Kupovina nameštaja (S8): poslednja, opciona faza.**
- **Realizam na strimu:** pickeri, prozori i polja za tekst se uvek vide; izbor se
  vidi (strelice ako picker prima tastaturu, inače oznaka iz igre), tekst se kuca
  slovo po slovo. Obične radnje (pie meni) idu direktno, kao sada.

### Pokrivenost — sve opcije iz igre i gde ulaze

| Oblast (osnovna igra) | Kako se radi u igri | Faza |
|---|---|---|
| Potrebe (jelo, san, WC, higijena, zabava) | predmeti + podmeniji | ✅ + S2 (recepti iz pickera) |
| Veštine (Charisma, Comedy, Cooking, Fitness, Logic, Programming, Writing, Painting, Guitar/Piano/Violin, Gardening, Fishing, Handiness, Mischief, Mixology, Photography, Rocket Science, Video Gaming…) | predmeti (kompjuter, štafelaj, šah, teleskop…), knjige | ✅ osnova + S3 (inventar/knjige) |
| Škola (domaći, ocene) i part-time posao | inventar (domaći), telefon/kompjuter → `UiCareerPicker` | S2 + S3 + S6 |
| Karijera (kad odraste), freelance, samozaposlenje | picker posla, radnje na poslu | S2 + S6 |
| Druženje: Friendly, Funny, Mean, Mischief, Romance (+ romantične granice) | meni na Simu + mixeri | S3 |
| Telefon: poziv, poruka, poziv u goste, druženje, događaji (žurka, izlazak), usluge (majstor, čistačica), plaćanje računa | `potential_phone_interactions` + `UiSimPicker` | S3 (+S2 pickeri) |
| Odnosi: prijatelji, partner, „Ask to move in", rastanak | društvene radnje, panel odnosa | S3 |
| Novac: posao, prodaja slika/knjiga/bašte/riba/kolekcionarskih predmeta, pisanje knjiga (tantijeme), aplikacije | predmeti + `UiSellPicker` | S2 + S3 |
| Hobiji i kolekcije: bašta, pecanje, kristali/metali/fosili, teleskop, mikroskop, raketa | predmeti u svetu i kući | ✅ osnova + S5 (van kuće) |
| Izlasci: park, biblioteka, teretana, bar, lounge, muzej, noćni klub, bazen, igralište, nacionalni park | `MapViewPickerInteraction` / telefon | S5 |
| Posete komšijama, dovođenje Sima | telefon + `UiSimPicker` | S3 + S5 |
| Selidba, kupovina kuće/placa, drugi svet (Oasis Springs, Newcrest) | `household.move_into_zone` | S6 |
| Odmor (vacation rental) | putna grupa | S6 |
| Aspiracije, Wants & Fears, bodovi zadovoljstva (nagrade) | profil + radnje | S1 + S4 |
| Prozori događaja (škola, posao, pozivi), provalnici i policija (2025) | prozor se vidi → LUMI odgovori posle pauze | S2 |
| Imenovanje (beba, kućni predmeti) | polje se vidi → „ruke" kucaju slovo po slovo | S2 |
| Životni tok: rođendan (torta), odrastanje, beba/infant (YA+), usvajanje (YA+), brak (YA+) | radnje + telefon | S3/S6 (kad uzrast dozvoli) |
| Duhovi, smrt | izbegava se (filtri) | S7 |
| Kupovina nameštaja (Buy mode) | `objects.create` + postavljanje | S8 (opciono) |
| Gradnja, CAS, Manage Worlds, Gallery, cheatovi | UI / varanje | van domašaja |

### Tehnički detalji po delovima

**Mod (`sims_mod/lumi_sims/`)** — sav kontakt sa igrom ostaje u `game_api.py`:
- `OptionScan` proširiti izvorima (telefon, Simovi, panel odnosa, inventar);
  svaka opcija dobija `source` i `category` (oblast).
- Picker: `picker_rows(affordance, target, ctx)` preko `picker_rows_gen`; redovi
  nose id (tag), ime (ključ teksta), cenu, `is_enable` i razlog.
- `on_dialog_shown` (postoji): umesto skrivanja/preskakanja → pusti prikaz, pročitaj
  redove (`picker_rows`, ključevi imena, `is_enable`), pošalji *pitanje* odmah, primi
  odgovor i dok je igra pauzirana, označi izbor (ako strelice ne rade), predaj izbor
  (`dialog_pick_result` / `dialog_respond`) i zatvori prozor.
- Profil: nove funkcije u `game_api.py` (veštine, karijera, odnosi, želje, lokacija).
- Svet: lista placeva (persistence zone protos, kao u `catalog()`), putovanje preko
  map-picker radnji ili komande igre; selidba preko `household.move_into_zone`.

**Bot (`src/simsbot/`)**:
- `lumi.py` (LumiPlayer): novi tipovi poziva — cilj, aktivnost, odgovor na pitanje.
- `rules.py`: nova pravila opasnosti; pravila ostaju ispod LUMI-ja.
- novo: `strings.py` (čitanje STBL iz `.package`, keš u JSON), `profile.py`,
  `goals.py` (ciljevi i napredak), `menu.py` (grupisanje u oblasti, top-K),
  `questions.py` (pitanja igre: picker, prozor, tekst — prioritet i ljudski ritam),
  `hands.py` („ruke": Windows `SendInput` — strelice, Enter, kucanje sa ljudskim
  ritmom; samo kad je Sims 4 u prvom planu).
- protokol mod↔bot: dodati `profile`, `options[].source/category/picker`,
  poruku `question` i odgovor `answer` (hitno, van 5 s ciklusa).

**Postojeći kod koji se nadograđuje (ne piše ispočetka):**
- `sims_mod/lumi_sims/game_api.py`: `OptionScan` (lista u delovima, tanjiri, oznake),
  `_menu_pairs` / `_pair_choice` (podmeniji), `push_action` / `_execute_pair`
  (izvršavanje AOP-a), `on_dialog_shown` / `describe_dialog` / `answer_dialog`
  (prozori), `catalog()` i `object_details()` (dijagnostika).
- `sims_mod/lumi_sims/ticker.py`: `Ticker.on_dialog` (postaje pitanje za LUMI),
  `_advance_scan`, tajmer po stvarnom vremenu; `bridge.py` za hitna pitanja.
- `src/simsbot/rules.py`: `_must_do`, `housekeeping`, `is_risky`, `queue_busy` —
  sigurnosna mreža ostaje ispod LUMI-ja.
- `src/simsbot/lumi.py`: `LumiPlayer` (pozadinski pozivi, limiti, log odluka) i
  `LumiBrain`; `persona/sims.md` dobija pravila ponašanja iz ovog plana.

**Testovi**: premestiti testove iz scratchpada u repo (`tests/sims/…`) i proširiti
lažnu igru (telefon, Simovi, picker prozori, putovanje). Testovi bota uvek
`--brain rules` ili lažni klijent — nikad pravi API.

### Provera (svaka faza)

1. Automatski testovi (lažna igra + bot) zeleni.
2. `build.py --install`, `lumi.reload`, restart bota.
3. Proba u igri 10–15 min; `lumi.inspect` / `lumi.catalog` za dijagnostiku.
4. Log (`mod_logs/lumi_sims.log`, `logs/sims-*.jsonl`, `logs/sims-lumi-*.jsonl`)
   pokazuje cilj faze; tek onda commit.

## Testiranje

- Sims ne može da se pokrene iz razvojnog okruženja, pa:
  - **lažna igra** (Python 3.7 moduli koji glume API igre) pokreće pravi mod iz
    `LumiSims.ts4script` — liste radnji, prozori, tajmeri, `lumi.reload`, katalog;
  - Sims bot se testira sa lažnim Claude klijentom ili `--brain rules` — testovi
    nikad ne zovu pravi API i ne pišu u pravi `logs/`;
  - mod se proverava u pravoj igri, a **log fajl** (`mod_logs/lumi_sims.log`) i
    dijagnostika (`lumi.inspect`, `lumi.catalog`) su izvor za popravke.
- Testovi su u repou (`tests/sims/`), svi jednom komandom:
  `.venv\Scripts\python.exe tests\sims\run_all.py` (mod na Pythonu 3.7 uz lažnu
  igru `fake_game.py`, bot na Pythonu iz `.venv`).
- Šta u ovoj verziji igre stvarno postoji (funkcije, polja) čita se iz koda igre:
  `py -3.7 sims_mod\tools\game_code.py` (`find`, `show`, `grep`, `dis`).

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
| „Ruke" kucaju u pogrešan prozor | tastatura samo kad je Sims 4 u prvom planu; `lumi.pause` ih gasi |
| Picker ne prima strelice | izbor označava sama igra (ponovo poslat prozor), pa potvrda |
| Prozor zaglavi igru | rezerva: pravilo odgovori posle ~20 s, i dalje vidljivo |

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
