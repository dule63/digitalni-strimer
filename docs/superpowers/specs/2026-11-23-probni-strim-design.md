# Dizajn: probni strim 1.12.2026 — LUMI sama igra Sims i priča sa chatom

Grana: `probni-strim` (fascikla `C:\Claude\wt-strim`, napravljena iz `main` 731453e).
Dogovoreno sa korisnikom 23.11.2026. Ovaj dokument zamenjuje „Skraćeni plan do prvog
strima" iz `docs/sims-plan.md` (26.10.) tamo gde se razlikuju; dizajn tastature
(`docs/superpowers/specs/2026-10-28-tastatura-design.md`) ostaje važeći i ulazi kao
korak D.

## Zašto

Korisnik 1.12.2026 pravi prvi probni strim: LUMI javno na Twitchu, sa pravim chatom,
oko 2 sata, sama igra The Sims 4. Gledalac mora da poveruje da igra čovek, a LUMI mora
da bude strimer: chat joj je preči od igre. Do sada su igra (`src/sims_bot.py`) i chat
sa glasom i avatarom (`src/main.py`) dva odvojena programa, druženja nema, a pravila za
kuću prepoznaju samo situacije koje je neko unapred predvideo. Kad se jednom pokvarilo
nešto što kod nije znao da popravi, korisnik je to doživeo kao dokaz loše iskodiranog
igranja. To se na strimu ne sme desiti.

## Kako izgleda uspeh (reči korisnika)

- Igra izgleda „smooth", kao da je igra pravi čovek: kursor ne ide pikselski ravno i
  istom brzinom, i nikad ne klikće u prazno gde opcija ne postoji.
- LUMI priča sa chatom kad u chatu postoji tema; ako joj se tema ne sviđa, može da je
  iskulira i priča o igri. Prvo chat, pa igra.
- Pokriveno je **apsolutno sve** što se tiče života u kući i društvenog života, tako da
  na strimu ne nastane situacija na koju bot nema odgovor.
- Kod je napravljen tako da se kasnije lako dodaju nove stvari na postojeće (park,
  prodavnica, selidba...) bez prepravljanja onoga što radi.
- 2 sata korisnik ništa ne dira, igra ne zaglavi, Sim ne umre.

## Ciljevi za 1.12.

1. **Jedna LUMI igra, govori i čita chat** (ranije M5): ista LUMI koja bira u igri
   govori glasom, ima avatar i odgovara chatu.
2. **Ništa u kući bez odgovora:** katalog situacija koji čita stanje iz igre, plus
   rezerva za nepoznato, plus izveštaj pokrivenosti.
3. **Društveni život kod kuće:** ukućani, gosti, prolaznici ispred kuće, sopstveni Sim
   (radnje na sebi), telefon; uz to lakša verzija ciljeva (aspiracija i želje).
4. **Ruke bez promašaja:** klik samo na stavku koja stvarno postoji tamo gde se klikne;
   provera da kursor izgleda ljudski.
5. **Tastatura** po dizajnu od 28.10. (W A S D, brzina 1/2/3/P, `Enter` na Sima).
6. **Bezbednost strima:** prekidač za korisnika, sačuvana igra pre strima, generalna
   proba sa lažnim chatom.

## Van obima (odluke korisnika 26.10., potvrđene 23.11.)

Izlasci iz kuće (park, prodavnica, posete), posao i karijera, selidba, kupovina i
gradnja (Buy/Build), CAS, mapa. Dolaze posle prvog strima, kao nova epizoda — i za njih
katalog iz cilja 2 mora da bude spreman (nova situacija = novi unos, ne nova arhitektura).

## Anti-ciljevi

- Situacija u kući na koju bot ne reaguje ili je rešava pogrešno (pokvaren predmet koji
  stoji, gost koga niko ne pozdravi, Social na 0).
- Klik u prazno, klik na pogrešnu stavku, Esc koji otvori meni igre.
- Druga LUMI koja samo prepričava šta je bot uradio (korisnik je to izričito odbio).
- Gledalac u chatu čeka odgovor dok LUMI priča o igri; ili LUMI odgovara na svaku poruku.
- Igra koja stane, zaglavi ili se pauzira zato što nešto nije uspelo. Jedini dogovoreni
  izuzetak je postojeća pauza kad LUMI (model) ne odgovara duže od 60 s (odluka korisnika
  6.10.); vidi „Kad nešto otkaže".
- Posebna proba koja pauzira igru i klikće samo da bi merila (pravilo korisnika;
  `world_probe.py` se ne koristi).
- Novo pravilo koje se stavi iznad reda kućnih poslova koji je korisnik zadao.

## Stalna pravila projekta (važe za sve korake)

- **LUMI odlučuje ~90%**, pravila su samo sigurnosna mreža (glad < 10%, WC < 5%,
  energija < 5%, požar, računi, škola kao poslednja rezerva).
- **Red u kući** je zaključan u odeljku „Kućni red" ispod (dogovoreno 24.11.). Nove
  situacije se ubacuju **ispod** njega, osim ako korisnik ne kaže drugačije. Uz to ide
  test da stariji red i dalje važi.
- **Ruke rade sve što čovek radi mišem i tastaturom**; mod je samo rezerva (cilj ≥ 9/10
  radnji rukama). Sve što igra ima na tasteru ide tasterom.
- Testovi u `tests/sims/` (`.venv\Scripts\python.exe tests\sims\run_all.py`), nikad pravi
  API ni pravi miš u testovima. Kod igre se čita sa `sims_mod/tools/game_code.py` (`py -3.7`).
- Bot i igru korisnik pokreće sam (agent ne sme da pokreće EA app ni Sims).
- Commit samo onoga što je korisnik potvrdio u igri (kao `dule63`, lokalna git
  konfiguracija), push odmah posle. Za ono što je samo testirano to se kaže jasno.
- Trošak igre ostaje ~$0,5/h; chat ima svoj trošak kao do sada.

## Raspored (odluka korisnika: radi svaki dan osim 25.11.)

| Dan | Korak | Proba u igri |
|---|---|---|
| pon 23.11. | Ovaj dizajn, plan izrade, grana | — |
| uto 24.11. | **A** — jedna LUMI: chat, glas, avatar u botu igre; prekidač | da (sa lažnim chatom) |
| sre 25.11. | — (korisnik ne radi) | — |
| čet 26.11. | **B** — katalog situacija, stanje iz igre, rezerva, izveštaj pokrivenosti | da |
| pet 27.11. | **C** — društveni život: Simovi, sopstveni Sim, gosti, telefon | da |
| sub 28.11. | **D** — ruke bez promašaja, provera kursora, tastatura | da |
| ned 29.11. | **E** — generalna proba 2 h sa lažnim chatom i OBS-om; popravke | da (2 h) |
| pon 30.11. | Popravke posle generalne probe, sačuvana igra, rezerva vremena | kratka |
| uto 1.12. | **Probni strim** | — |

Redosled po važnosti, ako nešto kasni (odluka korisnika 23.11.): A → B → C → D (prvo
promašaji, pa tastatura sa panelima, pa ikonica telefona). Navike igrača (okretanje i zum
kamere, bezopasne greške) dolaze tek ako ostane vremena i prve otpadaju. Paneli tasterima
više nisu navika nego obavezan deo koraka D (odluka korisnika 26.11.). Korak E se ne preskače.

## Kućni red (zaključan 24.11.)

Važi kad je Sim slobodan. Kućni poslovi (tačke 3–12) se rade samo dok je svaka potreba
iznad poda (20%, glad 35%), kao i do sada. Kod je u `LumiLead._duty` (`src/simsbot/lead.py`),
a od koraka B se čita iz kataloga situacija. Za svaku tačku postoji test koji čuva redosled.

| # | Šta | Poreklo |
|---|---|---|
| 0 | Sigurnosna mreža, uvek prva: požar, potreba na samoj ivici (glad < 10%, WC < 5%, energija < 5%), polazak u školu | ranije |
| 1 | Gost na vratima: otvori i pozdravi | korisnik 24.11. |
| 2 | Neko započne razgovor sa Simom: odgovori (prihvati ili se ljubazno izvini); ako jede, odgovara sedeći i ne ustaje od jela | korisnik 24.11. |
| 3 | Skuvano jelo se pojede | 28.10. |
| 4 | Započeta popravka se završi | 28.10. |
| 5 | Sve pokvareno se popravi (popravka, majstor ili zamena) | 28.10. |
| 6 | Nepoznato stanje u kući (rezerva kataloga) | 24.11. |
| 7 | Započeto čišćenje se završi | 28.10. |
| 8 | Tanjir od jela u sudoperu | 28.10. |
| 9 | Prljavo posuđe | 28.10. |
| 10 | Prljavo i smeće | 28.10. |
| 11 | Bare | 28.10. |
| 12 | Domaći zadatak na školski dan, pre 21h, jednom dnevno | 24.11. (predlog prihvaćen) |
| 13 | Krevet od 23h kad je energija < 80%, bez dremki noću | 28.10. |
| 14 | Slobodan izbor: LUMI, ciljevi, zabava, druženje | — |

**Pravila protiv glupih situacija (prihvaćeno 24.11.):**
- **Razgovor koji traje se ne prekida zbog kućnog posla.** Između dve društvene radnje
  Sim je za igru „slobodan", ali za kućni red nije. LUMI prvo završi razgovor na prirodan
  način (pozdrav, „moram da idem"), pa tek onda ide dalje.
- **Dok je gost u kući** (Sim koji nije iz domaćinstva), kućni poslovi 3–12 čekaju da ode.
  Sigurnosna mreža važi i dalje. Kasno uveče, pred školu ili kad Simu padne potreba, LUMI
  ispraća gosta.
- **Noću Sim ne popravlja umoran.** To već radi pod energije od 20%, pa se ne menja.

**Život sa odraslim ukućaninom (korisnik 24.11.: „pokrij sve glupe situacije").**
Ukućanin živi slobodnom voljom igre, a bot nikad ne upravlja njime direktno. Ovo su moji
predlozi i izvođač ih pokriva testovima:
- **Ukućanin nije gost.** Pravilo „gost u kući" ne važi za njega, inače se kućni posao
  nikad ne bi uradio. Razgovor sa ukućaninom se ne prekida usred rečenice, ali kad kućni
  posao čeka, LUMI dobije napomenu i posle nekoliko razmena završi razgovor. Ako ukućanin
  stalno započinje razgovore, tačka 2 postaje „odgovori kratko" posle trećeg puta u istom
  satu igre *(moja procena)*, da kuća ne stoji.
- **Isti posao se ne radi dvaput.** Ako ukućanin već popravlja, čisti, pere sudove ili
  briše baru na nekom predmetu, taj predmet se skida sa reda za našeg Sima, a mod javlja ko
  šta radi. Kad ukućanin završi, predmet se proverava iz stanja igre.
- **Zauzet predmet.** Ako je predmet zauzet (tuš, WC, šporet, kompjuter, ukućanin u
  krevetu), Sim ne staje u red i ne čeka pored njega. Bira drugi isti predmet ako postoji,
  inače nešto drugo, pa se vrati. Izuzetak je potreba na ivici, kad sme da sačeka.
- **Svoj krevet.** Sim spava samo u svom krevetu (igra zna čiji je krevet), nikad u
  ukućaninovom. Dremka na kauču je dozvoljena danju.
- **Hrana koju je skuvao ukućanin.** Ako na stolu ili pultu stoji sveže jelo (nije
  pokvareno) kad je Sim gladan, Sim jede to umesto da kuva novo. Kad naš Sim kuva za
  obrok, bira porciju za više osoba ako igra nudi, da ima i za ukućanina.
- **Tišina dok ukućanin spava.** Noću, dok ukućanin spava, Sim ne pali glasne stvari
  (TV, muzika, instrument, igrica sa zvukom) u istoj sobi. LUMI dobija napomenu, a pravilo
  ih skida sa spiska za tu sobu.
- **Ukućanin u nevolji.** Ako ukućaninu potreba padne na ivicu, ako gori ili ako je
  bolestan, LUMI to primeti i prokomentariše, a naš Sim pomaže onim što može: skuva
  obrok za više osoba, ugasi vatru ili pozove pomoć. Ukućaninom se ne upravlja.
- **Odnos sa ukućaninom.** Romansu tinejdžer–odrasli igra ne dozvoljava. Zle i nestašne
  radnje prema ukućaninu su ređe nego prema drugima, i nikad kad je odnos već loš, da se
  kuća ne pretvori u svađu.
- **Zajednički novac.** Novac je zajednički za domaćinstvo. Zamena predmeta i majstor
  paze na rezervu za račune, kao i do sada.
- **Jutro pred školu.** Kad su oba Sima budna, kupatilo je zauzeto. Sim ipak kreće u
  školu na vreme (sigurnosna mreža): preskače tuš ako mora, ali nikad WC na ivici.

---

## A — Jedna LUMI: chat, glas i avatar u botu igre

**Šta postoji:** `src/main.py` (`Pipeline`) ima ceo chat: Twitch EventSub, `MessageSelector`
(bira najzanimljiviju poruku, spaja poruke istog gledaoca, hladi se između odgovora),
`Brain` (odgovor, reakcija na follow/sub/raid, sama započne kad je tišina), `Voice`
(ElevenLabs), `Avatar` (Simli → OBS), `safety.py`. `src/sims_bot.py` ima LUMI-jeve poteze u
igri: svaki potez ima rečenicu `say` i do tri radnje (`LumiTurn` u `simsbot/lumi.py`).

**Kako (odluka korisnika 26.10.):** LUMI-igrač dobija glas. Bot igre postaje jedini
program na strimu; iz `main.py` uzima delove (selektor, mozak za chat, glas, avatar,
Twitch), ne pokreće se drugi proces koji prepričava.

**Ponašanje:**
- **Jedan glas, jedan red za govor.** Sve što LUMI izgovara ide kroz isti red:
  odgovor chatu > reakcija na follow/sub/raid > rečenica iz poteza u igri > sama započne.
  Dok LUMI priča, ništa drugo ne počinje; rečenica iz igre koja je zakasnila (radnja je
  već prošla) se baca umesto da se izgovori kasno.
- **Prvo chat.** Kad selektor ima poruku, LUMI odgovara pre sledeće rečenice o igri.
  Poruka ne čeka duže od ~15 s *(izmena 24.11. posle probe: sa ≤ 5 s LUMI je odgovarala
  „instant“ i na svaku poruku)*. LUMI poruku prvo „pročita“ (3–7 s, duža duže), a posle
  odgovora chatu pravi pauzu od 8–15 s; tada se poruke skupljaju i bira se najzanimljivija.
  Rečenice o igri smeju i u toj pauzi. Odgovor je obično jedna kratka rečenica; glas na
  brzini 0.9 (`VOICE_SPEED` u `.env`).
- **Sama bira temu.** Mozak za chat sme da odluči da poruku preskoči (tema joj se ne
  sviđa, dosadna je, ponavlja se) i tada ne kaže ništa o njoj — sledeća rečenica je o
  igri. Bezbednosni filter (`safety.py`) ostaje ispred svega.
- **Zna šta se dešava u igri.** Odgovor chatu dobija kratak opis igre (ko je Sim, šta
  sad radi, raspoloženje, poslednje 2–3 rečenice iz igre), a potez u igri dobija poslednjih
  nekoliko poruka iz chata, da LUMI može da kaže „chat kaže da kuvam, pa kuvam".
  Chat ne upravlja igrom (to je M6, posle strima); LUMI ga sme poslušati kad joj se sviđa.
- **Igra ne staje dok LUMI priča.** Pauzu tasterom `P` LUMI sme da napravi sama za duži
  odgovor, ali ne mora *(moja odluka: ne po pravilu, retko, i nastavi čim završi)*.
- **Tišina:** ako u chatu nema ničega, LUMI priča o igri; „sama započne" iz `main.py` se
  koristi samo kad ni igra nema šta da kaže.

**Prekidač za korisnika (dodatak koji je korisnik prihvatio):**
- Globalna prečica *(moja odluka: `Ctrl+Alt+P`)* odmah zaustavi ruke i pauzira igru; LUMI
  kaže nešto prirodno („čekaj, da pogledam nešto"). Druga prečica *(`Ctrl+Alt+R`)* pusti
  ruke i igru dalje. Prečice ne smeju da se poklope sa prečicama igre ni OBS-a.
- Postojeće pravilo ostaje: kad korisnik pomeri miš, ruke staju i nastavljaju posle 10 s mira.
- Prekidač radi i kad Sims nije u prvom planu.

**Kad nešto otkaže** *(moje odluke, na osnovu ranijih odluka korisnika)*:
- Model za igru ne odgovara: kao danas — pravila čuvaju Sima, a posle 60 s bez odgovora
  igra se pauzira (`HOLD_TEXT`, `hold()` u `lead.py`) i nastavlja čim LUMI odgovori. Ako
  glas radi, LUMI to pokrije kratkom unapred spremljenom rečenicom (bez poziva modela).
- Odgovor chatu ne uspe: poruka se preskače, igra i govor teku dalje.
- Glas ili avatar otkažu: rečenica se samo upiše u log, igra teče dalje; bot pokušava
  ponovo da se poveže u pozadini.

**Provera:** lažni chat iz snimljenih poruka (`src/replay.py`, `tests/sample-chat.jsonl`)
tokom prave igre; u logu se vidi redosled govora i vreme čekanja svake poruke.

## B — Ništa u kući bez odgovora

**Problem danas:** mod (`OptionScan` u `sims_mod/lumi_sims/game_api.py`) pita igru za sve
radnje na predmetima u krugu od 25 m — taj spisak je opšti. Ali bot prepoznaje šta je hitno
po **rečima u imenu radnje** (`is_fixing`, `is_cleaning`, `is_dishes`, „puddle"... u
`src/simsbot/rules.py` i `lead.py`). Svaka situacija koju niko nije predvideo nema pravilo;
popravka elektronike se pritom skida kao opasna (`is_risky`). Uz to pregled uzima **samo
jedan predmet svake vrste** (`seen_types`): ako su u kući dva ista šporeta, a pokvaren je
dalji, on se ne vidi.

**Kako:**
1. **Stanje kuće iz igre, ne iz imena radnje.** Mod uz stanje šalje spisak predmeta u
   neobičnom stanju koje igra sama vodi: pokvaren, prljav, gori/izgoreo, poplava/bara,
   pokvarena hrana, smeće puno, račun stigao, neko na vratima, provalnik, požar... Tačne
   izvore (stanja predmeta, statistike, servisi igre) izvođač nalazi u kodu igre.
2. **Predmet u neobičnom stanju se uvek pregleda**, i kad je iste vrste kao neki već
   pregledan predmet; ograničenje od 80 predmeta ga ne izbacuje.
3. **Katalog situacija** (novi modul bota, npr. `src/simsbot/situations.py`): jedna
   situacija = jedan unos sa: kako se prepoznaje (stanje iz tačke 1), mesto u redu prioriteta,
   koje radnje je rešavaju (po vrsti radnje/predmeta iz igre, ne po engleskoj reči kad god
   je to moguće), napomena za LUMI, šta je opasno. `_duty` čita katalog umesto ručno
   pisanih grana, a **red iz „Stalnih pravila" ostaje isti** (test to čuva).
   Isti oblik kasnije nose park, prodavnica, selidba — novi unos, ne nov kod.
4. **Rezerva za nepoznato.** Ako mod javi predmet u neobičnom stanju koji katalog ne zna,
   LUMI dobija potez „nešto u kući nije u redu: <predmet>, <stanje>" sa svim radnjama koje
   igra nudi na tom predmetu, i sama bira. Mesto u redu: odmah posle popravki *(moja odluka)*.
   U log ide upozorenje da katalogu fali unos.
5. **Opasno ostaje zaštićeno, ali nikad bez izlaza:** ako je jedina popravka opasna
   (struja), mora da postoji drugi put — majstor (telefon ili predmet), zamena, ili
   bezbedna popravka kad je veština dovoljna. Pokvaren predmet nikad ne ostaje bez izbora.
6. **Izveštaj pokrivenosti** (dodatak koji je korisnik prihvatio): komanda u modu i
   skripta u botu koja na sačuvanoj igri za strim izvuče **sve radnje na svim predmetima,
   na Simovima i na telefonu** (danas `lumi.catalog` već ima delove) i za svaku kaže u koju
   oblast kataloga spada (potrebe, zabava, veštine, kuća, popravke, druženje, telefon,
   škola, blokirano-sa-razlogom) ili „nepoznato". Uz to spisak svih stanja predmeta koja
   igra zna i da li ih katalog pokriva. Cilj pre generalne probe: **0 nepoznatih** za
   stvari u kući i društvo; svaka blokirana radnja ima razlog. Izveštaj je fajl koji
   korisnik može da pročita. Izveštaj se pravi iz prave igre, ali tokom obične igre
   (ne pauzira igru i ne klikće — pravilo „bez posebnih proba").

**Šta katalog mora da pokrije za 1.12.** (spisak ne zamenjuje izveštaj — izveštaj je mera):
- Potrebe: jelo (kuvanje, užina, obrok iz frižidera, jelo koje stoji), san (krevet, dremka),
  WC, higijena (tuš, kada, pranje ruku, zubi), zabava, društvo.
- Kuća: popravka, zamena, majstor; posuđe; čišćenje predmeta; smeće i kanta; bare i
  poplave; začepljen WC/umivaonik; pokvarena hrana; računi (poštansko sanduče/telefon);
  požar (bežanje, aparat, vatrogasci) i izgoreli predmeti; svetla po potrebi ne.
- Škola: domaći zadatak (radnja na sopstvenom Simu, ne iz ekrana inventara), buđenje i
  odlazak na vreme (postoji).
- Veštine i zabava na predmetima u kući (postoji opšte; katalog ih samo razvrstava).
- Događaji na lotu: neko na vratima / gost stigao, poštar, provalnik, policija, prozori
  događaja (postoje u `window_lead.py`).

## Sejv za strim i sejv za testove

**Odluka korisnika (23.11.):** pravi se nov Sim sličan Andrewu, u novom sejvu koji služi
**samo za strim** i na kome se ništa ne testira, da se ne pokvari. Korisnik nikad nije
igrao Sims, pa su detalji ispod *moj predlog* i izvođač ih piše kao kratko uputstvo
korak po korak (`docs/sejv-za-strim.md`):
- Nova igra u Willow Creeku, novo domaćinstvo: tinejdžer sličan Andrewu + bar jedan
  odrasli ukućanin (igra ne dozvoljava domaćinstvo bez odraslog), da postoji druženje kod
  kuće od prvog minuta. Useliti u namešten plac (igra nudi gotove kuće).
- Odmah posle useljenja „Save As" **dva puta**: `LUMI strim` (ne dira se) i `LUMI test`
  (na njemu se radi sve testiranje i generalna proba). Tako test liči na strim, a strim
  ostaje čist. Stari Andrewov sejv može da ostane za brze probe.
- Gotovo do četvrtka 26.11. (izveštaj pokrivenosti i probe se rade na `LUMI test`).
- Pre strima: rezerva sejva `LUMI strim` (korak E), igra počinje van školskog vremena.

## C — Društveni život kod kuće

**Problem danas:** `_nearby_objects` preskače sve Simove, pa nema ni jedne društvene radnje;
nema radnji na sopstvenom Simu; telefon nije napravljen (Social stoji na 0).

**Kako:**
- **Radnje na drugim Simovima** (ukućani i gosti na lotu): mod ih skuplja kao i za predmete
  — sve što igra nudi u kružnom meniju Sima, po kategorijama igre (Friendly, Funny,
  Romance, Mean, Mischief, i šta još igra pokaže). LUMI bira; ruke kliknu Sima, otvore
  kategoriju i kliknu stavku.
- **Radnje na sopstvenom Simu** (klik na svog Sima): domaći, vežbanje, razmišljanje i
  ostalo što igra nudi, osim onoga što otvara ekrane igre (već blokirano).
- **Telefon:** poziv/poruka prijatelju (razgovor), poziv u goste, majstor i druge usluge
  koje igra nudi u kući, plaćanje računa ako ga telefon nudi. Pozivi koji vode van kuće
  („izađi sa...") su van obima. Prozori za izbor Sima idu kroz postojeći `WindowLead`.
- **„Kod kuće" uključuje i prostor ispred kuće (odluka korisnika 23.11.):** trotoar i ulica
  ispred placa, prolaznici, poštansko sanduče, dočekivanje gostiju na vratima. Sim sme da
  izađe ispred kuće da priča sa prolaznicima.
- **Društvo mora biti pokriveno kao kućni poslovi (odluka korisnika 23.11.):** svaka
  društvena situacija je unos u katalogu iz koraka B, sa istom rezervom za nepoznato i
  istim izveštajem pokrivenosti. Za 1.12. najmanje:
  - neko kuca/zvoni ili čeka na vratima (dobrodošlica komšija, poznanik, gost na poziv):
    pozdravi, pusti unutra ili ne;
  - prolaznik ispred kuće: izađi i upoznaj ga ili ne;
  - gost u kući: druženje, ponuda hrane/pića ako igra nudi, ispraćaj;
  - drugi Sim započne razgovor sa našim Simom (i kad je naš zauzet): prihvati, nastavi,
    ili se izvini;
  - drugi Sim je zao, flertuje, svađa se ili je ljut na našeg Sima: LUMI odluči kako odgovara;
  - dolazni poziv ili poruka na telefonu, poziv na žurku ili izlazak: odgovori (izlaske
    za sada odbije ljubazno, jer su van obima), prozori idu kroz `WindowLead`;
  - promena odnosa (novi prijatelj, simpatija, svađa) postaje tema za LUMI-jev komentar;
  - Social nizak: LUMI sama bira s kim (ukućanin, poziv prijatelju, poziv u goste,
    prolaznik).
- **Gosti:** pozdrav kad dođu, druženje, ispraćaj („Ask to leave" / „Say goodbye") kad je
  kasno ili Sim mora da spava/ide u školu *(moja odluka: LUMI bira, pravilo samo kasno noću)*.
- **Ponašanje (odluke korisnika ranije):** romansa kao u igri, persona drži sve slatko i
  pristojno; zlobne i nestašne radnje povremeno i zabavno.
- **Mesto u redu:** društvo je potreba kao i ostale (napomena kad je nisko, pravilo samo
  na ivici); ne ide iznad kućnog reda.
- **Ostali ukućani** žive slobodnom voljom; LUMI vodi Andrewa i reaguje na druge kad je
  bitno (odluka 26.10.).
- Profil Sima u promptu dobija **odnose** (top nekoliko Simova: prijateljstvo, romansa) —
  potrebno da LUMI zna s kim se druži.

### C2 — Ciljevi, lakša verzija (odluka korisnika 23.11.)

- Mod šalje **aspiraciju** Sima (ime, trenutna etapa i šta u njoj fali) i **trenutne želje**
  (Wants) koje igra sama izbacuje.
- Na početku igre (i posle velikog događaja) LUMI izabere 1–2 cilja iz toga i **najavi ih**
  na strimu; cilj se čuva u fajlu da preživi restart bota.
- U slobodnom potezu LUMI dobija cilj i želje kao napomenu i s vremena na vreme ih spomene.
  Cilj nikad ne ide ispred kućnog reda ni potreba.
- Pravo praćenje napretka kroz dane i nedelje (ranije S4) ide posle strima.
- Radi se na kraju dana C; ako ne stane, prebacuje se na 30.11. *(moja odluka)*.

## D — Ruke bez promašaja, kursor, tastatura

**Promašaji (prioritet u ovom koraku):**
- Poznat uzrok iz logova 28.10.: posle skoka kursora ruke kliknu na mesto gde je stavka
  bila pre, pa igra javi pogrešnu stavku; Esc zatim otvori Options. Pravilo: **klik na
  stavku menija ide tek kad je ta stavka potvrđena na ekranu na tom mestu** (oči/OCR ili
  hover), posle poslednjeg pomeranja menija; ako nije potvrđena, meni se pročita ponovo.
  Esc se ne pritiska ako bi mogao da otvori meni igre (`esc_opens_menu` postoji).
- Podmeni sa oznakom tipa „… (4)" mora da se pročita i otvori.
- Mera: u generalnoj probi **0 klikova na pogrešnu stavku** i ≥ 9/10 radnji rukama.

**Kursor:** humanizacija iz R2.2d postoji (zamah pa 1–2 ispravke, promenljiv tempo,
zastoj usput, oklevanje pred klik, ne isti piksel). Korisnik je video kursor koji ide
pikselski i stalnom brzinom. Izvođač prvo proveri da li se ta putanja zaista koristi u
svim pokretima (lutanje, ka predmetu, u meniju, u prozoru), pa popravi pokrete koji je
zaobilaze. Ocenu daje korisnik gledajući igru.

**Tastatura:** po `docs/superpowers/specs/2026-10-28-tastatura-design.md` i planu
`docs/superpowers/plans/2026-10-28-tastatura.md` (prebačeni na ovu granu): kamera `W A S D`,
brzina `1 2 3` i pauza `P` tasterom uz proveru iz stanja i rezervu moda, `Enter` na Sima.
Okretanje i zum kamere spadaju u navike igrača — samo ako ostane vremena.

**Paneli tasterima — obavezan deo koraka D (odluka korisnika 26.11.).** Izvode se po odeljku
„Paneli“ iz dizajna tastature: `O` potrebe, `R` odnosi, `L` veštine, `J` karijera,
`G` aspiracija, `I` inventar, `Y` osobine. Panel se uvek otvara tasterom, nikad klikom na
jezičak (taster ne može da promaši). Odnosi i aspiracija stižu iz koraka C, pa su `R` i `G`
od tada na spisku. Izmena u odnosu na dizajn od 28.10.: panel se **koristi aktivno i uvek
komentariše**.
- LUMI otvara panel otprilike jednom u 3–5 mirnih poteza (`free`, `own`, `long`, `event`),
  nikad u hitnom potezu ni za vreme požara *(moja procena)*.
- Kad je panel otvoren, LUMI-in `say` mora da kaže nešto što u panelu stvarno piše (veština
  koja raste, odnos sa nekim, cilj iz aspiracije, šta joj se ne sviđa u potrebama). Ako
  odgovor to nema, panel se ne otvara u tom potezu.
- Događaj iz igre sam predloži panel: nov nivo veštine → `L`, promena odnosa → `R`, cilj ili
  etapa aspiracije → `G`, posao ili škola → `J`.
- Posle 3–8 s ruke vrate jezičak na potrebe tasterom `O`, kao igrač.

**Ikonica telefona rukama (odluka korisnika 26.11.):** u koraku C radnju telefona ubacuje mod.
U koraku D, posle promašaja i tastature, ruke uče ikonicu telefona dole levo: traže je po
sačuvanoj slici, kliknu i proveravaju da se otvorio baš meni telefona (mod to vidi). Ako
meni nije otvoren, radnju preuzima mod, bez drugog klika naslepo. Ako ne stane 28.11.,
radi se 30.11.

## E — Generalna proba i spremnost za strim

- 29.11.: 2 sata prave igre na sačuvanoj igri za strim, sa lažnim chatom, glasom,
  avatarom i OBS rasporedom, bez korisnika za tastaturom. Meri se: zastoji, klikovi na
  pogrešnu stavku, udeo rukama, vreme čekanja poruka u chatu, situacije koje su završile
  u rezervi za nepoznato, trošak.
- **Sačuvana igra pre strima** (dodatak koji je korisnik prihvatio): skripta koja kopira
  sejv iz `Documents\Electronic Arts\The Sims 4\saves` u rezervnu fasciklu sa datumom i
  ume da ga vrati. Strim kreće od poznatog sejva.
- Kontrolna lista pre strima (fajl u `docs/`): mod instaliran i učitan, `.env` ključevi,
  OBS scena, prekidač radi, sejv sačuvan, izveštaj pokrivenosti bez nepoznatih.

## Šta je prepušteno izvođaču

- Tačna raspodela između `sims_bot.py`, `simsbot/*`, `hands/*` i moda; kako se `Pipeline`
  iz `main.py` deli (izdvajanje u modul koji koriste oba programa ili uvoz).
- Izvori stanja predmeta u kodu igre, oblik unosa u katalogu, imena polja u protokolu.
- Tačni rokovi, procenti i pragovi označeni kao procena.
- Tekst uputstva u personi (`persona/sims.md`, `persona/streamer.md`) za chat + igru.
- Testovi i proširenja lažne igre (`tests/sims/fake_game.py`): Simovi, telefon, stanja.

## Rizici i nepoznato

- Prolaznici i komšije u novom sejvu dolaze kad igra odluči; za probu društvenih situacija
  na `LUMI test` možda treba sačekati ili pozvati nekoga telefonom.
- Socijalne radnje u igri su podmeniji sa „mikserima" — kako ih mod čita i kako ruke
  klikću kategoriju pa stavku, nije još viđeno u ovom kodu.
- Da li se stanja predmeta (pokvaren, prljav) mogu pouzdano pročitati za sve predmete.
- Spajanje dva programa u jedan: glas i avatar rade u asinhronoj petlji, bot igre ima
  svoje niti — red za govor ne sme da zakoči igru.
- Push: 28.10. push nije prolazio (prijavljen drugi GitHub nalog na ovoj mašini); kasnije
  je PR #1 spojen. Proveriti pre prvog commita koda.
- 7 radnih dana za 5 koraka; ako kasni, važi redosled po važnosti iznad.

## Kako se radi

Plan izrade (superpowers:writing-plans) iz ovog dokumenta, pa korak po korak: testovi,
proba u igri na kraju svakog dana (`src\sims_bot.py`), commit i push tek posle potvrde
korisnika. Jedan završni pregled koda na kraju grane (odluka korisnika: bez pregleda po
zadatku). Grana se spaja u `main` posle generalne probe.
