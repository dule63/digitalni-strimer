# Plan izrade: R2.2b + R2.2c — ruke same nalaze predmet, kamera tasterima

Grana: `r2-0-ziv-kursor` (fascikla `C:\Claude\wt-r2`). Spec: `docs/sims-plan.md`,
„Izmena posle prve probe u igri (2026-10-26)", koraci R2.2b i R2.2c. Odluka korisnika
istog dana: **bez posebne probe** — sve se uči na pravim LUMI-inim radnjama dok igra teče.

## Cilj

Prvi pokušaj svake radnje klikom ide bez kamere iz moda:
1. mod uz stanje dok ruke rade šalje **položaj kamere i tačku u koju gleda** (igra ih drži
   u modulu `camera`: `_camera_position`, `_target_position`) i **položaj mete** (za Sima
   osvežen u svakom stanju);
2. bot izračuna gde je meta na ekranu (projekcija sa naučenom žižnom daljinom);
3. ako je meta u sigurnom delu ekrana (dalje od ivica i panela) — kursor ide pravo do nje,
   igra javi šta je pod kursorom (`hover`); kad je to meta, klik; inače još do 3 tačke oko
   nje (bliže/dalje od sredine ekrana, malo naviše);
4. ako nije na ekranu — ruke drže strelice (pomeranje kamere, kao igrač) kratkim
   pritiscima u pravcu mete, posle svakog pritiska pročitaju nov položaj kamere; najviše 4
   pritiska, pa korak 3;
5. svaki pogodak uči: žižnu daljinu, da li je slika „u ogledalu" (smer x ose igre), visinu
   klika po vrsti predmeta (u metrima), brzinu i smer kamere za strelice
   (`cache/hands_world.json`, isti fajl, nova polja — staro pamćenje ostaje);
6. kad prvi pokušaj ne uspe (nema položaja, meta se ne nađe, kamera se ne pomera) — drugi
   pokušaj je današnji put: mod centrira kameru, klik oko sredine; pa mod ubacuje sam.

Postojeći deo toka (nalog `clicking`, meni, put kroz meni, potvrda, čuvar izbora, slike
promašaja) ostaje isti.

## Odluke planera

- Projekcija: kamera gleda u `_target_position` (to je sredina ekrana), gore je osa y igre,
  bez naginjanja. `x = cx ± f·X/Z`, `y = cy − f·Y/Z` (X, Y, Z u prostoru kamere). Znak ±
  („ogledalo") i `f` se uče; početno `f = 1.07 · visina prozora` (ugao ~50°, procena).
- Žižna daljina iz pogotka: samo iz vodoravnog odstupanja (kad je |X/Z| ≥ 0.05), medijana
  poslednjih 9, u granicama 0.3–3 visine prozora. Visina klika iz uspravnog odstupanja.
- Sigurni deo ekrana *(procena, ispravlja se kad igra javi da je pod kursorom interfejs)*:
  prozor uvučen 80 px (kamera se pomera već na 30 px od ivice), bez: portret dole levo
  (0–25 % širine, donjih 28 %), kontrole vremena dole u sredini (40–60 %, donjih 10 %),
  panel dole desno (72–100 %, donjih 40 %), dugmad gore desno (65–100 %, gornjih 7 %),
  panel gore levo (0–22 %, 5–30 % visine).
- Strelice umesto W/A/S/D (u igri rade isto, a strelica ne može da upiše slovo u polje).
- Prvi pokušaj sam, drugi uz kameru iz moda: ukupni rok ruku ostaje 13 s, a dva sopstvena
  pokušaja plus pomeranje kamere ne bi stali u njega.
- `camera` događaji više ne idu botu kao `pie_events` (stizali su stotine u sekundi i
  mogli da istisnu `hover`/`menu`); položaj kamere ide kao posebno polje stanja.

## Zadaci

1. **Mod** (`game_api`, `ticker`; Python 3.7): `camera_pose()`, `object_position(id)`,
   `action_target` sa `pos`; dok ruke rade stanje nosi `camera`, tekuća meta osvežen `pos`;
   `HANDS_EVENTS` bez `camera`. Lažna igra: `camera.update` postavlja `_camera_position` i
   `_target_position` kao prava. Testovi: `clicks`.
2. **Bot, račun** (`hands/view.py`, nov): `Pose`, `project`, `in_safe`, `ground_offset`,
   učenje iz pogotka (`focal_from_hit`, `lift_from_hit`, ogledalo). Testovi: nov `view`.
3. **Ruke**: `Hands.hold(taster, sekunde)` (strelice, provera prvog plana i miša). Testovi:
   `hands`.
4. **Pamćenje** (`ClickMemory`): odeljak `view` (žižna, ogledalo, visina po vrsti, brzina i
   smer strelica). Staro pamćenje se čita kao i do sada. Testovi: `pie`.
5. **Tok klika** (`PieHands.find_on_screen`, `PieHands.pan_to`, `jobs._attempt`,
   `ModEvents.camera`): prvi pokušaj sopstveni, drugi kao do sada. Lažni svet u testovima
   crta predmete projekcijom sa „pravom" žižnom i ogledalom i pomera kameru na strelice.
   Testovi: `actions`.
6. Pun `run_all.py`, opis u `sims-plan.md`, razvojna kopija moda (`lumi.reload` u igri).

## Proba u igri

Samo `src\sims_bot.py` (bez probe sveta). Gleda se: kamera više ne skače na predmet pre
klika; kursor ide pravo do predmeta gde god da je; kad predmet nije na ekranu, kamera
klizi strelicama; konzola bota i dalje broji `Radnje: N rukama, M mod`. Posle desetak
radnji `cache/hands_world.json` ima `view.focal` i visine po vrsti.

## Rizici

- Ako igra ne šalje `update_camera_information` dok se kamera ne pomeri, položaj kamere
  može biti zastareo ili ga nema → prvi pokušaj se preskače (kamera iz moda), dok se kamera
  jednom ne pomeri.
- Strelice možda pomeraju kameru drugačije (brzina, ubrzanje) — uči se po pritisku; ako se
  kamera ne pomeri dvaput zaredom, strelice se ne koriste.
- Pogrešna početna žižna daljina → prvih par radnji traje duže (više tačaka) ili ide preko
  kamere iz moda; posle se ispravi.
