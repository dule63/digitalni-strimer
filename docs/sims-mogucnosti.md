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

Popunjava se iz `mod_logs/lumi_catalog.json` (komanda `lumi.catalog` u igri):
paketi, broj radnji u igri, karijere, veštine, aspiracije, osobine, mesta, recepti,
lot osobine, Andrewov telefon (šta nudi i šta je blokirano) i placevi u svetu.
