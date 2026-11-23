# Dizajn: sve što ima prečicu u igri ide tastaturom (2026-10-28)

Grana: `r2-0-ziv-kursor` (fascikla `C:\Claude\wt-r2`). Dogovoreno sa korisnikom
2026-10-28. Deo je puta do prvog strima (`docs/sims-plan.md`, „Skraćeni plan do
prvog strima").

## Zašto

Strim mora da izgleda kao da igru igra čovek. Gledalac ne vidi tastaturu, pa
radnja urađena tasterom uvek izgleda prirodno: na ekranu se vidi samo njen
ishod (kamera krene, otvori se panel, ubrza se vreme). Kursor je jedini deo
koji može da oda mašinu. Zato se kursor koristi samo tamo gde igra nema prečicu.

Pravilo korisnika: **sve što u igri može tasterom MORA da ide tasterom.** LUMI i
dalje bira sve poteze i radnje. Menja se samo način na koji se izabrana radnja
izvede u igri.

## Ciljevi (za prvi strim)

1. **Brzina i pauza igre tasterima.** Danas brzinu nevidljivo menja mod
   (`game_api.set_game_speed`, zove ga `ticker._set_speed` po `reply["speed"]`
   iz `lead.speed()`). Ubuduće ruke pritiskaju `1`, `2`, `3`, a za pauzu `P`.
   Odluka *koja* brzina ostaje ista kao danas (`AWAKE_SPEED`, `AWAY_SPEED`).
   - Pauza dok LUMI ne odgovara (`LUMI_DOWN_PAUSE_SECONDS`) takođe ide tasterom
     `P`, a nastavak tasterom brzine, jer je bot živ i ruke rade.
   - **Tuđa pauza se ne dira** *(moja odluka)*. Bot pritiska taster brzine samo
     kad igra već teče, kao što danas `set_game_speed` ne dira pauziranu igru.
     Pauziranu igru nastavlja samo ako ju je pauzirao on sam (LUMI ne odgovara) i
     ako je i dalje pauzirana. Ako ju je igrač u međuvremenu sam pustio, bot je
     ostavlja na miru (kao današnji `_hold_ignored`). Pauza koju je napravio
     igrač, ekran igre ili mod (bot nestao) ostaje dok je ne skine onaj ko ju je
     napravio. `P` se ne koristi kao prekidač naslepo: pre pritiska se proveri
     `speed` iz stanja.
2. **Kamera tasterima `W A S D`** umesto današnjih strelica (`PAN_KEYS` u
   `hands/pie.py`). Mehanika merenja i kratkih pritisaka iz R2.2c ostaje ista,
   menjaju se samo tasteri.
3. **Okretanje (`,` `.`) i zum (`Z` / `X`) kamere:** u ovom poslu se dodaju
   samo tasteri u `KEYS` i metode ruku *(moja odluka)*. Pravila kada i koliko
   često (navike igrača) ostaju u koraku 4 skraćenog plana, kao i to da zum menja
   naučenu brzinu kamere i vidno polje (`view.py`, `hands_world.json`). Ovde se
   okretanje i zum ne koriste za traženje mete.
4. **`Enter` za kameru na Sima** *(moja odluka)*: `SimFollow` (`hands/idle.py`)
   pritisne `Enter` kad je Sim van ekrana ili daleko od sredine, a za mali
   pomak i dalje kratko pomera kameru tasterima `W A S D`. Klik na predmet ostaje
   kao u R2.2c (pomeranje `W A S D`). Rezerva u kojoj mod centrira kameru na
   predmet ostaje, jer `Enter` ume samo na Sima. Ako `Enter` kameru prebaci
   naglo umesto da je preleti, to je ono što bi video i čovek koji pritisne
   `Enter`, pa se i dalje koristi.
5. **Paneli tasterima**, kao deo LUMI-jevog poteza (vidi „Paneli").

## Paneli

Paneli dole desno su jezičci istog okvira:

| Taster | Panel |
|---|---|
| `O` | potrebe (osnovni, na njemu se stoji) |
| `R` | odnosi |
| `L` | veštine |
| `J` | karijera |
| `G` | aspiracija |
| `I` | inventar |
| `Y` | osobine (Simology) |

**Kako izgleda na strimu (odluka korisnika):** panel se otvori, LUMI ga kratko
prokomentariše (nekad i bez komentara), pa izabere šta Sim radi na osnovu onoga
što piše u panelu. Ako postoji nešto preče (posuđe, hrana, popravka, sve što je u
kodu već prioritet), radi se to, a panel je bio samo pogled.

**Ko odlučuje (odluka korisnika):** LUMI sama, uglavnom kad je Sim slobodan i
bira šta dalje, ne usred hitnih stvari, otprilike jednom na nekoliko poteza.

**Kako (predlog koji je korisnik prihvatio):** nema posebnog poziva modela za
„pogledaj panel". LUMI u svakom potezu dobija podatke iz panela koje mod šalje
(danas veštine, osobine i posao; odnosi i aspiracija stižu sa S1). U istom
odgovoru u kom bira korake, ona kaže i koji panel da se otvori. Redosled na
ekranu je: taster panela → kratka pauza (čovek čita) → LUMI izgovori `say` →
radnja (kursor ili taster). Trošak se ne menja (~$0,02/h za LUMI).

**Moje odluke (Claude), korisnik ih nije posebno birao:**
- U `LumiTurn` se dodaje polje, npr. `look`: ime panela ili prazno. Prazno je
  podrazumevano.
- Kad je `look` zadat, `say` može da se odnosi na panel („Cooking's only at 3,
  time to practise."). Persona dobija kratko uputstvo za to.
- Posle radnje se panel ne „zatvara": nekoliko sekundi posle (procena 3–8 s,
  slučajno) ruke vrate jezičak na potrebe tasterom `O`, kao igrač.
- `look` se nudi samo u mirnim trenucima: `moment.kind` `free`, `own`, `long`
  i `event`. Ne nudi se (polje se ignoriše) za `edge`, `need`, `chore` (hitan
  kućni posao, `must=True`) i `wake`, za vreme požara i kad je panel otvoren u
  poslednja 3 poteza. Granica od 3 poteza je moja procena. U slobodnom potezu
  LUMI i posle pogleda na panel može da izabere kućni posao sa spiska, kao što
  je korisnik tražio.
- **Paneli bez podataka se ne nude dok podaci ne stignu.** Mod danas šalje
  veštine (`skills`), osobine (`traits`) i posao (`jobs`), ali ne šalje odnose ni
  aspiraciju. Zato se `R` i `G` uključuju tek kada korak 5 skraćenog plana (S1,
  ceo profil Sima u promptu) doda te podatke. Do tada LUMI bira između `L`, `J`,
  `Y` i `O`. Inače bi komentarisala panel o kome ništa ne zna.
- `I` (inventar) ostaje na spisku, ali se ne nudi dok mod blokira radnje sa
  inventarom (`BLOCKED_WORDS` sadrži `inventory`, jer ekrani igre zaustavljaju
  igru). Ako se pokaže da sam panel inventara ne zaustavlja igru, nudi se.

## Šta ostaje kursor

Klik na predmet ili Sima, kružni meni, izbor društvene radnje, otkazivanje radnje
(X u redu radnji gore levo), telefon, dugmad u prozorima. Za ove radnje igra
nema prečicu.

## Šta ostaje u modu

- Pauza kad **bot nestane** (`ticker` posle `BOT_LOST_PAUSE_SECONDS`): tada nema
  ko da pritisne taster.
- Rezerva kad taster ne deluje (vidi „Provera i rezerva").
- Ubrzanje igre kad svi spavaju (`SUPER_SPEED3`) igra pravi sama; bot ga ne dira
  (kao danas).

## Provera i rezerva

Bez posebnih proba u igri (pravilo korisnika: učenje i merenje samo tokom prave
igre, nikad pauza igre radi merenja; `world_probe.py` se ne koristi).

- **Brzina / pauza:** mod već šalje `speed` u stanju. Posle pritiska bot čeka
  sledeće stanje i proveri da li je brzina ona koja je tražena. Ako dva pritiska
  zaredom ne deluju, brzinu zada mod (današnji put), a tasteri se probaju
  ponovo posle nekog vremena (kao `pan_works` za strelice).
- **Kamera / `Enter`:** isto kao danas za strelice: položaj kamere iz moda pre i
  posle pritiska. Ako ne deluje, rezerva je centriranje iz moda.
- **Paneli:** ishod tastera paneli bot možda ne može da pročita iz moda
  (interfejs igre je odvojen od Python dela igre). Ako mod ne može da javi koji je
  jezičak otvoren, provera ide očima bota (snimak ekrana dela dole desno), ili se
  ne proverava: pogrešan panel je bezopasan, a LUMI-jeva odluka ne zavisi od njega.
- Igra nikad ne sme da stane zato što taster nije delovao.

## Kako pritisci izgledaju

- Ruke već imaju `press` i `hold` (`hands/input.py`, Windows `SendInput` sa scan
  kodovima). Tabela `KEYS` se proširuje slovima, brojevima i potrebnim
  znakovima (`W A S D`, `Z X`, `,` `.`, `P`, `1 2 3`, `O R L J G I Y`).
- Korisnik igra na **engleskom (US) rasporedu**, pa se scan kodovi uzimaju za
  njega. Drugi rasporedi nisu cilj.
- Taster se pritiska samo kad je Sims 4 u prvom planu (kao danas, `_check_focus`).
- Pre pritiska je kratko, slučajno oklevanje kao kod čoveka. Kursor za vreme
  pritiska stoji ili nastavlja mirno čekanje; ne skače.
- Brzina igre se ne menja na svaku sitnicu: posle promene ostaje bar nekoliko
  sekundi, da ne treperi.

## Van obima (posle prvog strima)

Mapa i putovanja (`M`), spratovi i zidovi (`Page Up/Down`, `Home/End`), prelazak
na drugog Sima (`Space`), kupovina i gradnja (`F1`/`F2`/`F3`), visina kamere
(`Q`/`E`), snimak ekrana i video (`C`/`V`), režim kamere (`Tab`).

## Anti-ciljevi

- Kursor koji uradi nešto što je moglo tasterom.
- Mod koji tiho promeni brzinu, pauzira ili pomeri kameru dok ruke rade i taster
  bi uspeo.
- Panel koji se otvara bez veze sa potezom, prečesto ili usred hitnog posla.
- Igra koja stane ili se zaglavi zato što taster nije delovao.
- Posebna proba koja pauzira igru i pritiska tastere samo da bi ih izmerila.

## Rizici i nepoznato

- **Prečice su iz neslužbenih vodiča** (tutorialtactic.com, magicgameworld.com),
  koji se delimično razlikuju. Službeni EA spisak nije nađen. Svaki taster se
  potvrđuje tokom prave igre; ako ne deluje, važi rezerva.
- Da li mod može da pročita koji je jezičak panela otvoren.
- Da li `Enter` kamerom „leti" do Sima ili skoči (skok izgleda neprirodno).
- Da li panel inventara zaustavlja igru.

## Šta je prepušteno izvođaču

Raspodela posla između `lead.py`, `action_lead.py`, `hands/*` i moda; tačni
rokovi i trajanje pritisaka; kako se tasteri uklapaju u red poslova ruku
(`BotHands`); tekst uputstva u personi; testovi (u `tests/sims`, bez pravog
API-ja i pravog miša/tastature).

## Kako se radi

Kao do sada: plan izrade, testovi, pa jedna duža proba u igri sa
`src\sims_bot.py`. Commit i push tek kad korisnik u igri potvrdi da radi.
