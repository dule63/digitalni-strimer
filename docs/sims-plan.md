# Plan: LUMI igra The Sims 4

Faza sa igrom. Cilj iz feedbacka asistenta: igra iz koje dobijamo informacije, i
**drugi bot koji igra** i šalje LUMI šta se dešava, dok ona komentariše i priča sa
chatom.

Status: **M0–M4 i S0 završeni** — LUMI (Claude Haiku 4.5 sa njenom ličnošću) bira šta
Sim radi, pravila čuvaju Sima (potrebe, računi, vodovod, kuhinja, požar, prozori), a
sve se ispisuje pravim engleskim imenima iz igre. U toku je faza **L — „LUMI vodi"**
(odluka 2026-10-06): svaki potez je LUMI-in — prvo kaže, pa uradi; pravila je samo
pitaju, napominju i na ivici opasnosti suze izbor. Koraci 0–2 su potvrđeni u igri (mod
šalje raspored, potez „rečenica + do 3 radnje", LUMI vodi). Korak 3 je napisan: LUMI
upravlja brzinom igre, igra se pauzira kad LUMI ne odgovara 60 s, a pre strima se sve
proverava komandom `scripts\preflight.py`. Sledi glas i avatar (spajanje sa
`src/main.py`). Istraživanje mogućnosti: `docs/sims-mogucnosti.md`.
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
| **S2** | **Pickeri i polja za tekst, vidljivo**: provera u igri (spike) → pitanje LUMI dok se picker vidi → vidljiv izbor (strelice ili oznaka) → predaja i zatvaranje; „ruke" kucaju imena; rezerva; prozori događaja takođe vidljivi | na strimu se vidi: picker se otvori, LUMI izabere recept / Sima / posao, prozor se zatvori; ime se ukuca slovo po slovo |
| **S3** | Novi izvori: telefon, drugi Simovi (društvene + mixeri), panel odnosa, inventar (domaći!) | Social raste; Andrew radi domaći; zove prijatelja telefonom |
| **S4** | Slojevi odlučivanja: ciljevi + oblasti + budžet | 1 dan u igri sa ciljem koji LUMI sama izabere, trošak u granici |
| **S5** | Svet: izlasci (park, biblioteka, teretana…), posete, povratak kući, stanje „van kuće" | LUMI ode negde, radi nešto tamo, vrati se |
| **S6** | Velike odluke: posao/karijera, škola, **selidba i kupovina kuće** (`household.move_into_zone`), odmor | sa dovoljno novca LUMI izabere i useli se u drugu kuću |
| **S7** | Bezbednost i izdržljivost: filteri opasnosti, pauze između velikih odluka, 24h test | Sim preživi nedelju u igri bez intervencije |
| S8 | (opciono) Kupovina nameštaja iz kataloga (`objects.create` + postavljanje + naplata) | LUMI kupi i postavi npr. bolji krevet |
| **M5** | LUMI komentariše | namere, izbori iz pickera i događaji stižu LUMI; novi OBS raspored; test strim |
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
| **Picker (prozor za izbor)** | redovi: `PickerSuperInteractionMixin.picker_rows_gen`; odgovor: `UiDialogService.dialog_pick_result` | ❌ → S2 |
| Drugi Sim (društvene) | `add_potential_aops` + mixeri `fill_choices_menu_with_si_state_aops` | ❌ → S3 |
| Telefon | `sim.potential_phone_interactions(ctx)` | ❌ → S3 |
| Panel odnosa | `potential_relation_panel_interactions` | ❌ → S3 |
| Inventar Sima | radnje predmeta u inventaru (knjige, domaći) | ❌ → S3 |
| Prozori događaja | `UiDialogService.dialog_show` kuka | ✅ (sada nasumično) → S2 LUMI bira |
| Unos teksta (imena) | polje na ekranu; „ruke" kucaju (rezerva `dialog_text_input`) | ❌ → S2 |
| Svet (putovanje) | `MapViewPickerInteraction`, `UiMapViewPicker`, `UiLotPicker` | ❌ → S5 |
| Selidba | `household.move_into_zone` (Manage Worlds nije picker) | ❌ → S6 |

### Pickeri i polja za tekst — vidljivo, kao da igra čovek

Picker = igra pita igrača da izabere. Vrste u kodu igre: `UiSimPicker` (Sim),
`UiObjectPicker` (predmet), `UiRecipePicker` (recept), `UiPurchasePicker`
(kupovina), `UiSellPicker`, `UiCareerPicker` (posao), `UiMapViewPicker` /
`UiLotPicker` (plac), `UiOutfitPicker`, `UiItemPicker`, `UiDropdownPicker`,
multi-pickeri (lista gostiju), unos teksta (imenovanje).

**Pravilo za strim: prozor se uvek vidi.** Gledaoci vide da se picker otvorio, LUMI
„pročita" opcije, razmisli (u M5 i naglas: „grilled cheese ili salata… grilled
cheese, očigledno"), izabere jednu i prozor se zatvori — kao igrač. Ništa se ne
skriva (i sadašnje automatsko odgovaranje na prozore postaje vidljivo).

Tok jednog pickera:
1. Igra otvori picker → mod ga **pusti da se prikaže** i istovremeno pošalje botu
   *pitanje*: redovi (pravo ime, cena, da li je dozvoljen i zašto) + šta LUMI trenutno
   radi (namera). Pitanje ide odmah, van 5 s ciklusa.
2. LUMI bira (Haiku) u kontekstu namere i profila. Ljudski ritam: najmanje ~2 s,
   duže što je više opcija (≈ vreme čitanja).
3. **Izbor se vidi na ekranu** — jedan od dva načina, zavisno od provere u igri:
   - **Strelice** (ako picker prima tastaturu): „ruke" pritiskaju strelicu red po
     red do izabranog, pa Enter — kao čovek.
   - **Oznaka iz igre** (ako ne prima): mod ponovo pošalje isti prozor sa izabranim
     redom obeleženim, kratka pauza (~0,7 s), pa izbor.
4. Mod predaje izbor igri kao što to radi UI (`dialog_pick_result` /
   `dialog_respond`), a igra zatvara prozor na ekranu (`dialog_respond` šalje
   klijentu `UiDialogCloseRequest` [kod]; za pick se zatvaranje proverava u spike-u).
5. Rezerva: bot/LUMI ne odgovori za ~20 s → pravilo izabere (kao sada), i dalje
   vidljivo sa pauzom — igra nikad ne ostaje zaglavljena.

**Polje za tekst (npr. ime bebe):** polje se otvori na ekranu, LUMI smisli ime, a
„ruke" ga **ukucaju slovo po slovo** pravim pritiscima tastera: nejednak ritam,
kratke pauze, retko greška pa brisanje — pa Enter. Kucanje se radi samo ako je
prozor igre u fokusu (inače nikad — da ne kuca u drugi program); ako fokusa nema,
rezerva je unos iz igre (`dialog_text_input`) pa zatvaranje.

**„Ruke" (novi deo bota):** tastatura za prozor igre preko Windows `SendInput`
(ctypes, bez novih biblioteka): strelice, Enter, kucanje. Uvek proverava da je
prozor Sims 4 u prvom planu; `lumi.pause` ih isključuje.

**Lista stavki unapred** (`PickerSuperInteractionMixin.picker_rows_gen`) ostaje za
*planiranje*: LUMI zna koga može da pozove ili šta može da skuva pre nego što izabere
radnju. Sam izbor se ipak dešava vidljivo, kad se picker otvori.

Obične radnje (frižider, TV, krevet) ostaju kao sada (bez otvaranja pie menija);
kamera se može okrenuti ka predmetu (`objects.focus_camera_on_object` [kod]) — S7/M5.

**Obavezna provera u igri na početku S2 (spike):**
- da li picker prima strelice/Tab/Enter (ti otvoriš picker i probaš — 1 minut);
- da li ponovno slanje prozora sa obeleženim redom menja oznaku na ekranu;
- da li se posle `dialog_pick_result` prozor zatvara ili ga treba zatvoriti
  (`dialog_cancel` → `UiDialogCloseRequest`);
- šta radi dok je igra pauzirana zbog prozora (`dialog_show` ume da pauzira igru
  [kod]) — mod mora da primi LUMI-in odgovor i tada (tajmer po stvarnom vremenu ili
  pozadinska nit);
- kucanje preko `SendInput` u polje za ime.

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
