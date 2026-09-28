# Istraživanje: šta sve LUMI može da radi u The Sims 4

Ulaz za plan Sims bota. Cilj: LUMI kao igrač bira sama šta radi, bez ograničenja na
kućne aktivnosti — od „pojedi užinu" do „kupi drugu kuću i preseli se".

Izvori, tim redom pouzdanosti:
- **[kod]** Python kod same igre (`Data/Simulation/Gameplay/*.zip`, igra 1.128) — šta
  igra stvarno ume;
- **[log]** naši logovi iz igre (M3/M4) — šta je mod već video i uradio;
- **[viki]** The Sims Wiki — kako to izgleda igraču i koja su pravila.

Tačni spiskovi sadržaja (karijere, veštine, aspiracije, mesta, recepti, telefon)
dolaze iz ove instalacije komandom `lumi.catalog` — vidi Dodatak.

---

## 0. Šta je instalirano

- **Samo osnovna igra** (besplatna od 2022), verzija 1.128. U `Delta/` postoje folderi
  EP01–EP21, GP01–GP12, SP… ali to su samo zakrpe; paketi nisu instalirani (nema
  EP/GP/SP foldera u korenu instalacije).
- Kod igre sadrži sisteme **svih** paketa (konji, kraljevstva, biznisi…) [kod], ali
  sadržaj (predmeti, karijere, svetovi) postoji samo za osnovnu igru. Igra sama zna
  šta je dostupno: `sims4.common.get_available_packs()` [kod].
- Svetovi osnovne igre: **Willow Creek** (tu živi Andrew), **Oasis Springs**,
  **Newcrest** (prazan svet za gradnju) [viki].
- Andrew je **tinejdžer** koji živi sam, ide u srednju školu
  (`career_Teen_HighSchool`) i ima osobine Lazy i PracticeMakesPerfect [log]. To
  najviše određuje šta sme (vidi 3.1).

---

## 1. Nivoi igre — šta igrač radi i gde

Igra ima četiri sloja. Svaki sloj ima svoje „menije", a meni u igri je uvek spisak
radnji koje igra sama generiše i testira. To je isti princip koji mod već koristi.

### Nivo A — Sim („ruke", Live mode)

| # | Šta | Primeri | Kako meni nastaje u igri [kod] | Kod nas |
|---|---|---|---|---|
| A1 | Radnje na predmetima | tuš, frižider, TV, krevet, kompjuter, ogledalo, šah | `potential_interactions` na predmetu (pie meni) | ✅ radi (lista u delovima) |
| A2 | Podmeni u meniju | vrsta užine, recept, TV kanal | isti AOP nosi izabranu stavku | ✅ radi (frižider, šporet) |
| A3 | Prozor za izbor (picker) | izbor recepta, Sima, posla, putovanja, kupovine | igra šalje prozor; izbor se vraća kao `ui.dialog.pick_result` / `picked_item_ids` | ❌ pickere sada preskačemo |
| A4 | Druženje sa Simom na lotu | Friendly / Funny / Mean / Mischief / Romance | `add_potential_aops` + društveni „mixeri" iz `fill_choices_menu_with_si_state_aops` | ❌ Simove sada preskačemo |
| A5 | Lične radnje: telefon | poziv, poruka, poziv u goste, izlazak, posao, računi, usluge (majstor, čistačica), selidba | `sim.potential_phone_interactions(context)` — isto što pravi UI telefona | ❌ još ne |
| A6 | Panel odnosa | pozovi baš tog prijatelja, pozovi ga u goste | `potential_relation_panel_interactions` | ❌ još ne |
| A7 | Inventar Sima | knjige, domaći zadatak, pokloni, ulovljene ribe | predmeti u inventaru imaju svoje radnje | ❌ još ne |
| A8 | Prozori igre (događaji) | škola, posao, pozivi | UI dialog sa odgovorima | ✅ mod odgovara sam (nasumično / Cancel) |

**Razmera:** mod je u ovoj kući video **75 vrsta predmeta i 160 različitih radnji**
[log]. Najbogatiji je kompjuter (32 radnje: igrice, programiranje, pisanje, donacije,
posao). To je samo jedna kuća u jednom svetu.

### Nivo B — Domaćinstvo i kuća

| # | Šta | Kako u igri | Iz koda | Napomena |
|---|---|---|---|---|
| B1 | Novac | posao, prodaja slika/knjiga/bašte/ribe, računi | ✅ normalne radnje (A1/A5) | računi se već plaćaju sami |
| B2 | Kupovina predmeta (Buy mode) | katalog u posebnom režimu | `objects.create…` + postavljanje + naplata [kod] | UI režim; iz koda moguće, ali pravimo sami |
| B3 | Gradnja (Build mode) | zidovi, sobe, krov | samo UI alat | praktično nedostupno botu |
| B4 | Članovi domaćinstva | useljenje, spajanje, rastanak | `household.merge_with_neighbor`, `household.transfer_sims`, `household.split` [kod] | romansa/brak samo YA+ |
| B5 | Usluge | majstor, čistačica, baštovan, dadilja | `service_npc.request_service` [kod], telefon (A5) | koštaju novac |

### Nivo C — Svet

| # | Šta | Kako u igri | Iz koda [kod] | Napomena |
|---|---|---|---|---|
| C1 | **Izlazak na javno mesto** | telefon ili mapa → izbor placa → ekran za učitavanje | `sims.travel_to_specific_location`, putne radnje sa telefona | mod se posle učitavanja sam ponovo povezuje (`on_zone_ready`) |
| C2 | Poseta prijatelju / dovođenje Sima | telefon → „Visit", „Invite over" | `sims.travel_to_friend`, `sims.travel_to_target_sim`, `sims.summon_sim_to_zone` | pozivi ne rade 23–7h [viki] |
| C3 | **Selidba: kupovina druge kuće ili placa** | telefon → Household → Move, ili Manage Worlds | `household.move_into_zone`, `household.move_in_move_out` | treba dovoljno novca za plac |
| C4 | Drugi svet | isto kao C1/C3 | isto | Willow Creek, Oasis Springs, Newcrest |
| C5 | Odmor | „Vacation rental" plac | `travel_groups.create_vacation` | tinejdžer bez odraslog? proveriti |
| C6 | Priča komšiluka i scenariji | „Neighborhood stories", „Scenarios" | `scenarios.*` | sporedno |

**Javna mesta u osnovnoj igri [viki]:** Bar, Gym (teretana), Library (biblioteka),
Lounge, Museum (muzej), Nightclub, Park, Playground (igralište), Pool (bazen),
National park, Vacation rental, Wedding venue, Neighborhood amenities, plus skrivena
mesta (Forgotten Grotto, Sylvan Glade) i „Generic". Tačan spisak placeva u ovom sejvu
daje `lumi.catalog`.

### Nivo D — Igra (van Live moda)

| Šta | Iz koda | Za bota |
|---|---|---|
| CAS — pravljenje/izgled Sima | pravljenje Simova filterima (`filter.create_sims_from_filter`), izmena u CAS-u je UI | uglavnom ne |
| Manage Worlds, Gallery, podešavanja (starenje, autonomija) | delimično komandama | ne u toku strima |
| Cheatovi (novac, veštine, potrebe) | postoje (`sims.modify_funds`, `stats.*`) | **ne** — to je varanje, ne igra |

---

## 2. Napredak — šta se otključava („leveli")

- **Veštine (osnovna igra)** [viki]: Charisma, Comedy, Cooking, Gourmet Cooking (posle
  Cooking 5), Fishing, Fitness, Gardening, Guitar, Handiness, Logic, Mischief,
  Mixology, Painting, Photography, Piano, Programming, Rocket Science, Video Gaming,
  Violin, Writing. Deca: Creativity, Mental, Motor, Social. Mala deca: Communication,
  Imagination, Movement, Potty, Thinking. Nivoi 1–10 (neke 1–5). Viši nivo otključava
  nove radnje, recepte i bolje ishode. Na primer, Handiness smanjuje rizik od struje
  pri popravci, a Cooking smanjuje rizik od požara.
- **Karijere**: odrasle (YA+) imaju 10 nivoa sa granama. Tinejdžer ima samo
  **srednju školu i part-time poslove** (Babysitter, Barista, Fast Food Employee,
  Manual Laborer, Retail Employee) [viki]. Posao se nalazi preko telefona ili
  kompjutera („Find a Job"), a to je picker (A3). Andrew je već dobio **upozorenje
  da loše stoji u školi** [log]. Domaći zadatak je u inventaru (A7).
- **Aspiracije** (životni ciljevi sa etapama) i **bodovi zadovoljstva**
  (`aspirations.*`, `whims.*` = Wants & Fears) [kod].
- **Odnosi**: prijateljstvo i romansa (−100…100), statusi (poznanik → prijatelj →
  najbolji prijatelj; simpatija → partner), `relationship.*` [kod].
- **Životni tok**: beba → infant → toddler → dete → tinejdžer → mlada odrasla osoba →
  odrasla → starija; torta za rođendan, starenje po opciji [viki].
- **Emocije i osobine** menjaju dostupne radnje. Na primer, „Flirty" otključava
  flertovanje, a osobina Lazy blokira pranje posle jela. To je viđeno u logu kao
  „Actor has trait trait_Lazy in black list" [log].

---

## 3. Ograničenja

### 3.1 Pravila igre

| Ograničenje | Primer | Posledica za LUMI |
|---|---|---|
| **Uzrast** | tinejdžer ne može brak, dete, pun posao, usvajanje; ne umire od emocija [viki] | velike životne odluke čekaju da Andrew odraste (YA) |
| Novac | kupovina kuće, predmeta, usluge | treba zarada: posao, prodaja |
| Veština | radnja traži nivo | LUMI vidi samo ono što igra dozvoli (test radnje) |
| Raspoloženje | Flirty, Angry… menjaju meni | isto — lista je uvek „sada" |
| Vreme | pozivi i „Invite to hang out" ne rade 23–7h [viki]; škola i posao imaju satnicu | potrebni i ciljevi kroz vreme, ne samo „šta sada" |
| Odnos | romansa traži dovoljno prijateljstva | druženje je preduslov |
| Osobine | Lazy, Hates Children… | igra sama izbacuje radnje |
| Predmet | mora da postoji i radi (struja, voda, ispravan) | računi i popravke (već rešeno za vodu) |
| Lokacija | neke radnje samo na javnim mestima | izlazak (C1) otvara nove radnje |
| Paketi | samo osnovna igra | npr. restorani, fakultet, kućni ljubimci ne postoje |

**Opasno po Sima** [viki]: glad, požar (kuvanje sa niskom veštinom), struja (popravka
elektronike), utapanje (bazen), meteor (teleskop), kravlja biljka. Za odrasle još smrt
od smeha, besa i sramote, a za starije od starosti i prenaprezanja. Pravilo iz persone
„nikad okrutna" mora da se sprovede i u kodu: opasne radnje se filtriraju, kao što sada
filtriramo popravku elektronike i pokvarenu hranu.

### 3.2 Tehnička ograničenja (naš mod)

| Ograničenje | Stanje | Rešenje |
|---|---|---|
| **Pickeri (A3)** — prozor za izbor Sima, recepta, posla, placa, predmeta | preskačemo ih | igra prima izbor kao `picked_item_ids` / `ui.dialog.pick_result` [kod]; mod treba da ponudi stavke pickera kao podmeni, kao kod frižidera |
| **Drugi Simovi (A4)** | preskačemo ih | isti put kao UI: AOP-ovi + mixeri na Simu [kod] |
| **Telefon, panel odnosa, inventar (A5–A7)** | nema | `potential_phone_interactions`, `potential_relation_panel_interactions` [kod] |
| **UI režimi** (Build/Buy/CAS/Manage Worlds) | nisu Live mode | selidba i putovanje imaju komande [kod]; gradnja ostaje van domašaja |
| **Putovanje/selidba** | ekran za učitavanje | mod se sam ponovo kači; bot mora da zna novi plac i nove Simove |
| **Veličina izbora** | 50–80 radnji sada; sa telefonom, Simovima i pickerima biće stotine | hijerarhijski izbor (prvo oblast, pa radnja) — trošak i kvalitet odluke |
| **Dugoročni ciljevi** | LUMI sada bira samo „šta sad" | cilj/plan (posao, veština, odnos, selidba) iznad pojedinačnih radnji |
| **Nazivi na engleskom** | Python vidi samo tehnička imena i ključeve tekstova | `Strings_ENG_US.package` postoji u instalaciji — prava imena i tekst prozora mogu da se pročitaju |
| **Vidljivost za strim** | M5 | LUMI izgovara odluke; OBS prikaz |

---

## 4. Zaključak za plan

1. **Sve što igrač može da klikne u Live modu, mod može da ponudi LUMI**, jer igra
   pravi menije kroz iste Python funkcije: predmeti, podmeniji, telefon, drugi Simovi,
   panel odnosa i inventar. To pokriva praktično sve osim gradnje i CAS-a.
2. **Pickeri su ključ** za „velike" stvari: posao, poziv baš određenog Sima, izbor
   recepta, izlazak na određeni plac, selidba. Svi rade na istom principu (izbor se
   šalje igri), pa jedan dobar mehanizam otključava mnogo toga.
3. **Selidba i putovanje postoje u kodu igre** (`household.move_into_zone`,
   `sims.travel_to_specific_location`), ne samo u ekranima.
4. **Najveće ograničenje nije tehničko, nego Andrewov uzrast i novac.** Tinejdžer
   bez posla ne može da kupi kuću niti da zasnuje porodicu. Plan treba da razmisli o
   tome (odrastanje, posao, novo domaćinstvo, ili drugi Sim).
5. Sa stotinama mogućnosti, LUMI mora da bira **u slojevima**: cilj → oblast → radnja,
   uz pravila za bezbednost i održavanje (potrebe, računi, popravke) ispod svega.

---

## Dodatak — tačni spiskovi iz ove instalacije

Iz `mod_logs/lumi_catalog.json` (komanda `lumi.catalog` u igri, 2026-09-28, bez
grešaka). Ponovo pokrenuti posle zakrpe igre.

**Paketi:** samo `BASE_GAME`.

**Veličina igre (broj podešavanja):** 8.242 radnje (interakcije) · 1.927 predmeta ·
2.310 recepata (sa varijantama) · 693 osobine · 642 aspiracije u 38 staza · 638
želja/strahova · 4.691 raspoloženja (buff) · 315 situacija · 294 događaja (drama
node) · 46 karijera u 70 staza · 18 vrsta mesta · 18 lot osobina.

**Karijere:**
- odrasli: Astronaut, Athletic, Business, Criminal, Culinary, Entertainer, Painter,
  SecretAgent, StyleInfluencer, TechGuru, Writer; Freelancer (Artist, Programmer,
  Writer, bez agencije); part-time: Babysitter, Barista, FastFood, ManualLabor,
  Retail;
- tinejdžer: **HighSchool** (Andrew) + part-time Babysitter, Barista, FastFood,
  ManualLabor, Retail;
- dete: GradeSchool; ostalo su NPC poslovi (poštar, policija, majstor, Grim Reaper…).

**Veštine (sa najvišim nivoom):** Charisma, Comedy, Fishing, Gardening, Gourmet i
Homestyle Cooking, Guitar, Handiness, Logic, Mischief, Painting, Piano, Programming,
Rocket Science, Video Gaming, Violin, Writing, Bartending (= Mixology), Fitness (10);
Photography (5); u podešavanjima i FlowerArranging, Knitting, Papercraft, Archery,
DivingBoard (verovatno bez predmeta u osnovnoj igri — proveriti na terenu). Dete:
Creativity, Mental, Motor, Social; malo dete: Communication, Imagination, Movement,
Potty, Thinking; infant: motorika i društvenost (skrivene).

**Aspiracije (staze):** Athletic, Creativity (A–C), Deviance (A, B, Heartbreaker),
Family (A, B), Food (A, B, Grilled Cheese), Fortune (A, B), Knowledge (A–C), Love
(A, B), Nature (A–C), Popularity (A–C, Friendly Neighbor), Sticky Fingers; dečije
(Mental, Motor, Social) i izazovi (Positivity, događaji).

**Vrste mesta:** residential, park, ForestPark (nacionalni park), Playground, pool,
beach, gym, library, museum, bar, lounge, club (noćni klub), generic,
VisitorsAllowed, wedding, rentable_vacation, skrivena: HiddenCave (Forgotten
Grotto), HiddenGlade (Sylvan Glade).

**Lot osobine:** BurglarTime, ClothingOptional, Convivial, FreshAir, GreatAcoustics,
HighSpeedInternet, Homey, NaturalLight, NoTrespassing, OffTheGrid, ScienceLair,
Teen Hang Out (+ skrivene za struju/bojler i događaje).

**Svet (sejv):** 59 placeva u 3 sveta (Willow Creek, Oasis Springs, Newcrest), svaki
sa imenom, opisom na engleskom i brojem soba/kupatila; **50 je praznih**
(`household_id = 0`) — kandidati za selidbu. Andrew živi u **Crick Cabana** (Willow
Creek, 2 spavaće sobe, 1 kupatilo). Javna mesta npr. Willow Creek Archive, Movers &
Shakers, The Blue Velvet, Municipal Muses, Magnolia Blossom, Sylvan Glade, Forgotten
Grotto. Cena placa nije u ovim podacima (S6).

**Andrewov telefon (109 radnji):**
- dozvoljeno sada (11): plaćanje računa (`phone_PayBills`), pozovi na događaj
  (`phone_Picker_InviteTo_NEW` — picker), organizuj događaj (`phone_PlanEvent`),
  igrice, slobodan dan u školi, fotografija/selfi, iseljenje (`phone_MoveOut`),
  policija (provalnik), vatrogasci;
- blokirano po uzrastu (igra sama): izlazak na sastanak za odrasle, pregovori o
  povišici, dečiji posao;
- blokirano jer **struja nije plaćena**: pregledanje weba, traženje posla
  (`phone_JoinCareer`), usluge i usvajanje — računi su opet neplaćeni;
- pickeri bez izbora: poziv u goste, ćaskanje, poruka, šaljivi poziv —
  „This picker SI has no valid choices": **Andrew ne poznaje nikoga** (zato je
  Social stalno 0).

**Simovi u blizini (instancirani):** Mortimer Goth, Katie Goth, Nancy Landgraab, Rez
Ely, Zach Guzman, Carlo McClellan — mete za upoznavanje (S3).

**Pouka za plan:** testovi igre već sprovode „šta Sim može sada" (uzrast, struja,
posao, poznanici) i daju razlog na engleskom — LUMI može da dobije i razlog zašto
nešto ne može (npr. „prvo plati struju", „prvo upoznaj nekoga").
