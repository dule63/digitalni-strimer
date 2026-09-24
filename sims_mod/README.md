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

U igri moraju biti uključeni **Options → Game Options → Other → Enable Custom
Content and Mods** i **Script Mods Allowed**.

## Komande u igri

Ctrl+Shift+C otvara konzolu:

| Komanda | Šta radi |
|---|---|
| `lumi.ping` | proveri da li je mod učitan i gde piše log |
| `lumi.status` | ispiše stanje aktivnog Sima: potrebe, raspoloženje, radnju, novac... |
| `lumi.bot` | da li je Sims bot povezan i koliko je stanja poslato |
| `lumi.pause` / `lumi.resume` | zaustavi / nastavi slanje botu |

## Sims bot

Dok se igra, mod na svakih ~5 s šalje stanje Sims botu na `127.0.0.1:8770`
(iz pozadinske niti - igra ne čeka). Bot se pokreće posebno, pre ili posle igre:

```bash
.venv\Scripts\python.exe src\sims_bot.py
```

Dok je igra pauzirana, vreme u igri stoji, pa ni mod ne šalje ništa.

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

Pozivi API-ja igre su prilagođeni iz
[Sims 4 Community Library](https://github.com/DeviantGameMods/Sims4CommunityLibrary)
(CC BY 4.0, autor ColonolNutty).
