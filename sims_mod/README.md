# LUMI Sims mod

Script mod za The Sims 4 preko kog LUMI-in Sims bot vidi igru i (kasnije) igra.
Plan i faze: [docs/sims-plan.md](../docs/sims-plan.md).

## Pravljenje i instalacija

Treba Python 3.7 (Sims 4 učitava samo njegov bytecode):

```bash
winget install Python.Python.3.7
```

Iz foldera projekta:

```bash
.venv\Scripts\python.exe sims_mod\build.py --install
```

Pravi `sims_mod\dist\LumiSims.ts4script` i kopira ga u
`Documents\Electronic Arts\The Sims 4\Mods`. Posle toga **restartuj igru** —
script modovi se učitavaju samo pri pokretanju.

**Dok je igra otvorena** `--install` ne dira `LumiSims.ts4script`, nego upiše
razvojnu kopiju u `mod_data\lumi_sims_dev`. U igri tada ukucaj `lumi.reload` i
nova verzija radi odmah, bez izlaska. I pri sledećem pokretanju igre mod sam
učita razvojnu kopiju ako je novija od `LumiSims.ts4script` — u logu piše
„Razvojna kopija ... je novija". (Izmene u `__init__.py` i `reload.py` se tako ne
prenose — za njih zatvori igru i ponovi `--install`.)

U igri moraju biti uključeni **Options → Game Options → Other → Enable Custom
Content and Mods** i **Script Mods Allowed**.

## Komande u igri

Ctrl+Shift+C otvara konzolu:

| Komanda | Šta radi |
|---|---|
| `lumi.ping` | proveri da li je mod učitan i gde piše log |
| `lumi.status` | ispiše stanje aktivnog Sima: potrebe, raspoloženje, radnju, šta je sam izabrao, raspored škole/posla, veštine, novac... |
| `lumi.bot` | da li je Sims bot povezan i koliko je stanja poslato |
| `lumi.pause` / `lumi.resume` | zaustavi / nastavi slanje botu i odgovaranje na prozore igre |
| `lumi.options` | ispiše radnje koje Sim sada može da uradi (isto što dobija bot) |
| `lumi.do <broj>` | zada radnju broj N iz poslednjeg `lumi.options` — proba bez bota |
| `lumi.inspect <reč>` | dijagnostika: u log upiše sve radnje najbližeg predmeta (npr. `lumi.inspect fridge`) |
| `lumi.window picker` / `text` / `ok` | proba ruku: za 5 s otvori pravi prozor igre (spisak, polje za tekst, dugmići) |
| `lumi.reload` | učita novu verziju moda bez izlaska iz igre (posle `build.py --install`) |
| `lumi.catalog` | istraživanje: šta sve postoji u igri (paketi, karijere, veštine, mesta, telefon, placevi) → `mod_logs/lumi_catalog.json` |

## Sims bot

Dok se igra, mod na svakih ~2,5 s šalje stanje Sims botu na `127.0.0.1:8770`
(iz pozadinske niti - igra ne čeka). Bot se pokreće posebno, pre ili posle igre:

```bash
.venv\Scripts\python.exe src\sims_bot.py
```

Dok je igra pauzirana, vreme u igri stoji, pa ni mod ne šalje ništa.

**Brzina igre.** Kad igra LUMI, brzinom upravlja ona, kao igrač: brzina 2 dok je Sim
budan i kod kuće, brzina 3 dok spava ili je u školi/na poslu (igra to sama premota).
Pauziranu igru mod ne pokreće. Ako ručno promeniš brzinu, mod je vrati pri sledećem
odgovoru bota; za ručno igranje ukucaj `lumi.pause`.

**Bot nestane → pauza.** Ako je bot bio povezan pa nestao (ugašen, pao) duže od
60 s, mod sam pauzira igru i prikaže obaveštenje, da Sim ne živi sam satima. Dok
igra stoji, mod proverava vezu i nastavlja igru istom brzinom kad se bot vrati.
Za igranje bez bota samo pusti igru dalje (mod je tada više ne dira) ili ukucaj
`lumi.pause`. Ako bot u toj igri još nije ni bio povezan, mod ne pauzira ništa.

**LUMI ne odgovara → pauza.** Ako bot radi, ali LUMI ne odgovara duže od 60 s (nema
interneta, pao API, potrošen kredit), bot to javi modu i igra se pauzira uz obaveštenje
— na strimu se ništa ne dešava bez nje. Bot nastavlja da je pita, a čim odgovori, igra
kreće i njen potez se izvršava. I ovde važi: ako sam pustiš igru, mod je više ne dira.

Bot stalno traži listu mogućih radnji, a LUMI na svom potezu kaže jednu rečenicu i
zada do tri radnje redom (bez API ključa biraju pravila). Mod izvršava **samo radnje
koje su bile u poslednjoj poslatoj listi**, u glavnom toku igre, istim putem kao klik
igrača: više radnji ide u red igre (ikonice gore levo), kao kad ih igrač naklika.

Lista se pravi **u delovima**: na svakih 0.1 s stvarnog vremena ~15 ms, pa nastavlja
gde je stala. Igra ne zaseca, a lista obuhvata celu kuću (tuš u kupatilu i kad je
Sim u dnevnoj sobi). Bot ispiše koliko je delova trajala i najduži deo.

## Prozori igre

Neki događaji (npr. „Bathroom Cash" dok je Sim u školi) otvore prozor sa izborom
i igra stoji dok neko ne klikne. Mod odgovara umesto igrača, kao ugrađena komanda
`ui.dialog.auto_respond`: „Cancel" ako postoji (odbij poziv, ne putuj), inače
nasumičan izbor — prozor se ni ne prikaže. Obaveštenja, birači i unos teksta se ne
diraju. U logu piše „Prozor igre ODGOVOREN", a bot ispiše `PROZOR IGRE`.
Posle `lumi.pause` prozori se prikazuju i bira igrač.

**Vidljivi prozori (faza R).** Bot koji ume da rešava prozore pravim mišem i
tastaturom to javi modu (`windows` u odgovoru). Tada mod prozor **pusti da se
prikaže** i botu pošalje šta u njemu piše: redove spiska (ime, cena, veličina porcije,
da li je dozvoljen i zašto nije), polja za tekst i dugmiće. Kroz kuke na
`dialog_pick_result` / `dialog_text_input` / `dialog_respond` mod vidi šta je igra
stvarno primila i to javi botu (`last_dialog`: izbor, tekst, ko je predao). Bot može
da naloži da mod sam preda odgovor (kad ruke ne uspeju); ako niko ne odgovori 90 s,
mod odustaje (Cancel), da igra ne ostane zaglavljena. Prati se jedan prozor; drugi
koji se otvori za to vreme ide po starom.

Proba bez LUMI: `.venv\Scripts\python.exe scripts\hands_probe.py` stoji umesto bota i
sam rešava prozore; slike i nalazi idu u `logs\hands\`.

## Log

`Documents\Electronic Arts\The Sims 4\mod_logs\lumi_sims.log`

Igra ne prikazuje greške script modova — sve ide u ovaj fajl.

## Struktura

| Fajl | Uloga |
|---|---|
| `lumi_sims/game_api.py` | **jedino mesto koje dira igru** — posle patcha igre popravlja se samo ovo |
| `lumi_sims/snapshot.py` | stanje igre kao rečnik (kasnije ide Sims botu) |
| `lumi_sims/commands.py` | `lumi.*` komande u konzoli |
| `lumi_sims/ticker.py` | tajmer igre: posle učitavanja sejva šalje stanje na svakih ~5 s |
| `lumi_sims/bridge.py` | slanje botu iz pozadinske niti |
| `lumi_sims/log.py` | log fajl |
| `build.py` | kompajlira Pythonom 3.7 i pakuje u `.ts4script` |
| `tools/game_code.py` | razvojni alat: čita iz koda igre koje funkcije i polja postoje (`py -3.7 sims_mod\tools\game_code.py find career`) |

Testovi (lažna igra, bez pokretanja Simsa): `.venv\Scripts\python.exe tests\sims\run_all.py`

Pozivi API-ja igre su prilagođeni iz
[Sims 4 Community Library](https://github.com/DeviantGameMods/Sims4CommunityLibrary)
(CC BY 4.0, autor ColonolNutty).
