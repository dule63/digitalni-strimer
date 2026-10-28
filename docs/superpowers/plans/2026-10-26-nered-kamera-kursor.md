# Plan izrade: nered u kući, kamera koja uči iz hovera, ljudski kursor

Grana: `r2-0-ziv-kursor` (fascikla `C:\Claude\wt-r2`). Spec: `docs/sims-plan.md`, celina
„Izmena posle prve probe u igri (2026-10-26)" (R2.2c, R2.2d) i „Skraćeni plan do prvog
strima". Odluka korisnika 2026-10-26 posle druge probe: redom nered → kamera → kursor, pa
jedna zajednička proba u igri.

## Globalna ograničenja

- Python 3.12 za bot (`.venv\Scripts\python.exe`), Python 3.7 za mod (`sims_mod/`).
- Testovi: `.venv\Scripts\python.exe tests\sims\run_all.py` — sve mora da prolazi osim starih
  `m2`/`m3` (padaju i ranije, ne dirati).
- Nema posebnih proba u igri koje pauziraju igru i klikću radi merenja: sve se uči iz LUMI-inih
  pravih radnji (korisnikova odluka 2026-10-26).
- Pogrešna radnja Sima se nikad ne izvrši; čuvar izbora u modu ostaje.
- Kursor ne drhti (odluka 2026-10-22); mirno čekanje ostaje.
- Komentari i poruke u kodu na srpskom latinicom bez dijakritika (kao postojeći kod);
  tekst koji ide LUMI-ju (napomene, persona) na engleskom.
- Commit na granu lokalno, kao `dule63 <134781227+dule63@users.noreply.github.com>` (već
  podešeno u repou), poruka završava sa `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
  **Bez pusha.**
- Nijedan podagent ne pokreće igru, EA app ni `src\sims_bot.py`.

## Task 1: LUMI zna da je kuća u neredu

**Problem (proba 2026-10-26, 19:57–20:03):** u svih 44 spiska iz igre bili su `object Repair
Sink | sinkPedC 01`, `Puddle Mop Small | Puddle Small` i 4–5 stavki `cleanup Dishes Aggregate`
(prljavi tanjiri, daska, poslužavnik — deo na trpezarijskom stolu). LUMI je birala samo po
potrebama i za 6 sati igre ništa od toga nije uradila osim jednog tanjira. Bot joj o kvaru javlja
samo kad je potrebna baš ta stvar (`lead.py`, `broken_fixture`, ~red 155). Persona čak ima
primer rečenice „Dishes. I hate it here."

**Šta se pravi:**
1. U `src/simsbot/lead.py`, uz ostale „Keep in mind" napomene, nova napomena o stanju kuće,
   izvedena iz spiska opcija (`state["options"]`, polja `action` i `object`):
   - pokvarene stvari: opcije sa rečima `repair` ili `unclog` (ne `hire`, ne `replace`) → imena
     predmeta;
   - bare: `puddle` + `mop`;
   - prljavo posuđe: `cleanup` + `dishes` (broj komada).
   Primer teksta: `"The house is a mess: the sink is broken, there is a puddle on the floor and
   4 dirty dishes are lying around. A real person deals with this today — chat notices."`
   Ime predmeta za ljude: koristi postojeće pomoćne funkcije za imena ako postoje (pogledaj kako
   `broken_fixture` / `fixture` dobija „sink"), inače reč iz tipa objekta (`sinkPedC 01` → `sink`).
2. Pamti od kad (minut igre, postojeća `game_minutes(state)`) traje nered; kad traje ≥ 180 minuta
   igre, napomena dobija dodatak `"It has been like this for N hours."`. Kad nereda nema, brojač
   se briše.
3. Kad već postoji napomena „The {fixture} is broken…" (red ~156) za istu stvar, ne ponavljati je
   u novoj napomeni (bez dupliranja).
4. `persona/sims.md`: kratko pravilo (2–3 reda) u delu gde su pravila o „Keep in mind": pokvareno
   se popravlja istog dana, bare se brišu, prljavo posuđe ne stoji — naročito pre kuvanja na pultu
   (smrad starih tanjira, `reaction SmellBad`, kvari kuvanje). Zameni primer „Dishes. I hate it
   here." drugim primerom stila koji ne odvraća od čišćenja (npr. kratak sarkastičan komentar dok
   ipak čisti).
5. Testovi u `tests/sims/test_sims_turns.py` ili `tests/sims/test_sims_lead.py` (gde već postoje
   testovi napomena): napomena se pojavi sa tačnim brojem posuđa i imenom pokvarene stvari; nema
   je kad nema nereda; dodatak o satima posle 180 min igre; nema duplikata sa „is broken".

## Task 2: kamera uči iz svakog hovera (ispravka R2.2c)

**Problem (proba 2026-10-26):** prvi pokušaj (bez kamere iz moda) je promašio svih 4 puta —
`logs/hands/bot-2026-10-26_19-25-45/*.json`: `"meta nije pod kursorom ni na jednoj od 4 tacaka
oko (804, 474)"`. `cache/hands_world.json` posle probe: `view.focal: []`, `mirror: {"1": 0,
"-1": 0}`, `pan.speed: []`. Uzrok: `PieHands.learn_from_menu` (`src/simsbot/hands/pie.py`, ~red
589) uči samo iz `pick` u meni-događaju, a meni se otvori tek u drugom pokušaju kad je mod
centrirao kameru — tada je tačka na sredini ekrana, pa `focal_from_hit`/`mirror_from_hit` nemaju
vodoravnog pomaka i vraćaju `None`. Model kamere zato nikad ništa ne nauči, a početna procena
promaši. Posle toga drugi pokušaj (kamera iz moda) često ne stigne u rok od 15 s → mod ubaci sam.

**Ključna činjenica:** svaki `hover` događaj moda već nosi tačku sveta pod kursorom:
`{"what": "hover", "target_id": ..., "pick": {"type": "PICK_OBJECT"|"PICK_TERRAIN"|..., "pos":
[x, y, z], "level": 0}}` (viđeno u `logs/sims-2026-10-26.jsonl`, polje `pie_events`). Svaki
pokret kursora preko sveta je dakle par piksel ↔ tačka, i kad hover nije meta.

**Šta se pravi:**
1. **Učenje iz hovera:** posle svakog hovera sa `pick.pos` (i poznatim pikselom kursora i
   pozom kamere iz istog trenutka) uči se ogledalo i žižna daljina istim funkcijama iz
   `hands/view.py` kao iz menija. Važi i u drugom pokušaju i u lutanju, kad god postoji poza.
   Pamćenje ide u postojeći `ClickMemory` (`view` odeljak).
2. **Ispravka nišana iz hovera (zamenjuje „4 fiksne tačke"):** kursor ode na izračunatu tačku;
   ako hover nije meta, iz `pick.pos` pod kursorom i položaja mete izračuna se pomak na ekranu i
   kursor napravi kratku ispravku ka meti. Najviše 3 ispravke. Kad model još nije naučen, pomak
   se računa lokalno: iz dva poslednja hovera (piksel ↔ tačka na podu) proceni se koliko piksela
   je metar u pravcu x i y ekrana, pa se pomeri za razliku do mete. Kad je hover meta → klik kao
   do sada. Ove ispravke su vidljive i treba da izgledaju kao čovek koji „nađe" predmet
   (u Task 3 dobijaju ljudski pokret).
3. **Dijagnostika u JSON-u promašaja** (`logs/hands/bot-*/<grupa>-<i>.json`, postojeći zapis
   `tries`): za prvi pokušaj upisati pozu kamere, `pos` mete, izračunati piksel, i za svaki hover
   piksel + `pick.type` + `pick.pos` + `target_id`. Bez toga sledeća proba opet ne bi rekla zašto.
4. **Rok:** prvi pokušaj sa ispravkama ne sme da pojede ceo rok ruku. Ako do drugog pokušaja
   ostane manje od vremena koje treba kameri iz moda (pogledaj postojeće konstante roka u
   `jobs.py`/`pie.py`), drugi pokušaj počinje odmah. Cilj: ne više od ~6 s za prvi pokušaj.
5. **Poza:** ako stanje nema `camera` ili je poza starija od poslednjeg pomeranja kamere
   (strelice), prvi pokušaj ne nagađa naslepo nego odmah radi ispravke iz hovera polazeći od
   sredine ekrana — tako hover-učenje radi i bez poze za lokalni pomak.
6. Testovi: lažni svet u postojećim testovima (`tests/sims/pie_fakes.py`, `test_sims_actions.py`,
   `test_sims_view.py`) crta predmete projekcijom sa „pravom" žižnom i ogledalom. Dodati: (a) model
   kreće sa pogrešnom žižnom (npr. 0.6× prave) i pogrešnim ogledalom — posle najviše 3 ispravke
   klik pogodi metu; (b) posle nekoliko radnji `focal` i `mirror` u pamćenju su naučeni (blizu
   prave vrednosti); (c) hover bez `pick.pos` ne ruši ništa; (d) JSON promašaja ima novu
   dijagnostiku.

## Task 3: ljudski kursor (R2.2d)

**Problem:** korisnik je dva puta rekao da je kursor robotski: uvek ide na sredinu, putanja je
jedna savršena kriva, svaki pokret traje skoro isto. Spec: `docs/sims-plan.md`, „R2.2d —
ljudski kursor":

1. **Brz pokret pa ispravke:** pokret do cilja je jedan brz zamah koji stane malo pored cilja
   (na 85–97 % puta, 3–12 px u stranu), pa 1–2 kratka, spora ispravljanja do tačke klika.
   Postojeći prelet (stane iza cilja) ostaje kao ređi slučaj.
2. **Promenljiva brzina:** svaki pokret dobija svoj tempo (0,75–1,4 puta od osnovnog); povremeno
   (oko 1 u 6) kratak zastoj od 0,1–0,3 s na pola puta; različito oklevanje pred klikom
   (0,05–0,4 s).
3. **Ne uvek u isto mesto predmeta:** klik ide u nasumičnu tačku unutar dela predmeta koji igra
   prepoznaje (uz `hover`), ne uvek u isti piksel — kad hover potvrdi metu, sledeći klik na isti
   tip predmeta ne ide u isti piksel; mali nasumičan pomak se proverava hoverom pre klika.
4. **Putanja nije savršena kriva:** brzina duž putanje ima ubrzanje i usporenje koje se razlikuje
   od pokreta do pokreta, a kriva ima blagu nepravilnost (ne drhtanje: nema visokofrekventnog
   šuma — jedna ili dve blage promene zakrivljenosti po pokretu).
5. Važi za klikove, ispravke iz Task 2, prozore i lutanje. Lutanje i dalje: mirno stoji,
   pokret sa razlogom na 20–60 s.
6. Gotovo kad: testovi proveravaju da nijedan klik ne ode van mete, da se pokreti razlikuju
   (trajanje, oblik, mesto stajanja zamaha) i da nema drhtanja (nema promene smera pokreta
   češće od zadate granice). Proba u igri: korisnik kaže da ne izgleda robotski.

Kod: `src/simsbot/hands/input.py` (`mouse_path`, `travel_seconds`, `Hands.move_to`,
`_overshoot_point`, `_travel`), `hands/pie.py` (nišan i klik), `hands/idle.py` (lutanje).
Testovi: `tests/sims/test_sims_hands.py` i postojeći testovi koji zavise od putanje.

## Posle taskova

Opis u `docs/sims-plan.md` (R2.2c, R2.2d: „napisano i testirano, čeka probu u igri") i nova
napomena o neredu kod R2.2e. Pun `run_all.py`. Proba u igri: samo `src\sims_bot.py`.
