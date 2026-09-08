# Avatar — VSeeFace + VMC

Cilj: LUMI dobija lice koje pomera usta dok priča, sinhronizovano sa
ElevenLabs glasom iz nedelje 3. Bez lova na kompleksnost MetaHuman-a —
VSeeFace je besplatan, lagan i radi na skoro svakom računaru.

Kod je već napisan i testiran protiv sopstvenog laznog VMC primaoca
(bez VSeeFace-a) — čeka samo da instaliraš program i podesiš model.

---

## Korak 1 — instaliraj VSeeFace

Preuzmi sa https://www.vseeface.icu/ — nema instalater, raspakuješ zip i
pokreneš `VSeeFace.exe`. Windows only.

## Korak 2 — nabavi VRM model

Realan izgled na 3D VRM tržištu je manjina — većina besplatnih modela je
anime stil, jer je to VTuber ekosistem iz kog VRM format i potiče. Realno
gledaj na ovo kao „ljudske proporcije i teksture", ne fotorealizam — to je
i bio dogovor kad smo birali ovaj put.

Gde da tražiš:

- **VRoid Hub** (hub.vroid.com) — pretraži tagove, filtriraj po
  besplatnim modelima. Većina je anime, ali postoje i manje stilizovani.
- **BOOTH** (booth.pm) — veće japansko tržište, pretraga "VRM free" ili
  "3Dキャラクター". Proveri licencu svakog modela pre preuzimanja — neki
  zabranjuju striming ili javnu upotrebu.
- **VRoid Studio** (besplatan, vroid.com/studio) — praviš sopstveni model
  od nule. Sporije, ali biraš teksture i proporcije koje najviše liče na
  željeni izgled, umesto da tražiš gotov.

Preuzeti fajl je `.vrm`. Sačuvaj ga negde trajno (npr. `assets/lumi.vrm`
u ovom repozitorijumu — dodaj ga u `.gitignore` ako je velik ili licenca
ne dozvoljava distribuciju).

## Korak 3 — učitaj model u VSeeFace

Pokreni VSeeFace, na početnom ekranu izaberi svoj `.vrm` fajl. Model bi
trebalo da se pojavi i stoji nepomično (bez tvoje kamere se ne pomera,
to je očekivano — pokret ćemo mu dati programski).

## Korak 4 — uključi VMC receiver

U VSeeFace: **Settings → General Settings**, skroluj do sekcije
**"OSC/VMC receiver"** i uključi je. Podrazumevani port je **39540**.

Ovim VSeeFace prestaje da očekuje pokrete sa tvoje kamere i počinje da
sluša mrežu — tačno ono što treba, jer LUMI nema kameru, ima naš kod.

Ako meni izgleda drugačije od opisanog (VSeeFace se menja verzija po
verzija), pošalji mi snimak ekrana Settings prozora.

## Korak 5 — podesi `.env`

```
VMC_HOST=127.0.0.1
VMC_PORT=39540
```

Port mora **tačno** da se poklopi sa onim iz VSeeFace podešavanja.

## Korak 6 — testiraj bez trošenja ElevenLabs kredita

Pre nego što pustiš pravi glas, proveri da li se poruke uopšte primaju —
u terminalu:

```bash
.venv\Scripts\python.exe -c "from pythonosc.udp_client import SimpleUDPClient; c = SimpleUDPClient('127.0.0.1', 39540); c.send_message('/VMC/Ext/Blend/Val', ['A', 1.0]); c.send_message('/VMC/Ext/Blend/Apply', [])"
```

Ako VSeeFace radi i VMC receiver je uključen, **usta modela treba odmah
da se otvore** (ostaju otvorena dok ne pošalješ vrednost 0.0 — to je
očekivano, ovo je ručni test, ne pravi govor).

## Korak 7 — pravi test, sa glasom

```bash
.venv\Scripts\python.exe src\replay.py tests\sample-chat.jsonl 3
```

Gledaj VSeeFace dok LUMI priča. Usta bi trebalo da se pomeraju otprilike
u ritmu govora — ne savršen lip-sync po slovima, samo otvorenost
proporcionalna jačini glasa (isto što radi i "Simple Lip Sync" u
VTube Studio).

---

## Kalibracija — ako usta deluju pogrešno

U [src/avatar.py](../src/avatar.py) postoji konstanta:

```python
AMPLITUDE_SCALE = 4000.0
```

- **Usta se jedva pomeraju** → smanji broj (npr. 2000)
- **Usta su gotovo uvek širom otvorena** → povećaj broj (npr. 8000)

Nema univerzalno tačne vrednosti — zavisi od glasnoće TTS glasa koji si
izabrao. Menjaš, testiraš na `replay.py`, ponavljaš dok ne izgleda dobro.

## Šta ovo NE radi (još)

- Nema treptanje, izraze lica, ni pokret tela — samo usta
- Nema pravu fonemsku analizu (A/I/U/E/O po zvuku) — samo "koliko su
  otvorena", proporcionalno jačini zvuka
- Model i dalje treba da se uhvati u OBS kao izvor (virtuelna kamera iz
  VSeeFace) da bi bio deo strima — to je sledeći korak, ne ovaj
