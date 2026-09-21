# Nedelja 1 — bot koji čita chat

Cilj: bot se povezuje na Twitch, sluša chat tvog kanala i loguje svaku poruku.
Bez AI-a, bez glasa, bez avatara.

---

## Mock režim — radi bez Twitch naloga

**Ako te blokira 2FA, izgubljen nalog ili bilo šta oko kredencijala, preskoči korake
1–4 i kreni odavde.** Ceo kod prve nedelje možeš da napišeš i istestiraš offline.

Twitch CLI ima ugrađen lokalni EventSub server koji ne traži nikakav token:

```bash
winget install Twitch.TwitchCLI
```

U prvom terminalu pokreni server:

```bash
twitch event websocket start-server
```

U `.env` stavi samo jedan red:

```
TWITCH_MOCK=1
```

U drugom terminalu pokreni bota:

```bash
py src/main.py
```

U trećem terminalu ubaci lažnu chat poruku:

```bash
twitch event trigger channel.chat.message --transport=websocket
```

Poruka se pojavi u konzoli bota i upiše u `logs/`. Sve što razvijaš u mock režimu
radi identično kad kasnije priključiš pravi Twitch — menjaš samo `.env`.

Jedina razlika: mock server ne pravi stvarnu pretplatu, pa se taj deo koda
(`create_subscription`) prvi put izvršava tek sa pravim kredencijalima.

---

## Postavka naloga — jedan nalog, ne dva

AI strimer ima **sopstveni Twitch nalog i sopstveni kanal**, isto kao što
Neuro-sama ima svoj kanal a ne Vedalov. Taj nalog istovremeno strimuje i čita
sopstveni chat.

To znači:

- `TWITCH_CHANNEL` = ime naloga AI strimera
- Token se izdaje **za taj isti nalog**
- **`/mod` ti ne treba** — vlasnik kanala automatski sme da čita svoj chat
- Tvoj privatni Twitch nalog nema veze sa projektom

> Klasična uputstva za Twitch botove opisuju drugu postavku: pomoćni bot nalog
> koji čita chat *tuđeg* kanala. Tamo je `/mod` obavezan. Kod nas nije, jer
> strimer i bot nisu dva različita naloga.

## Korak 1 — napravi Twitch nalog za AI strimera

Na twitch.tv se odjavi (ili otvori privatni prozor) i registruj nov nalog. To ime
je ime tvog strimera i videće ga publika, pa biraj svesno.

**Bitno:** uključi dvofaktorsku autentifikaciju (2FA) na tom nalogu — Twitch je
traži da bi nalog uopšte mogao da registruje aplikaciju.

## Korak 2 — registruj aplikaciju

Prijavljen kao **bot nalog**, idi na https://dev.twitch.tv/console/apps → Register Your Application.

| Polje | Vrednost |
|---|---|
| Name | bilo šta jedinstveno (npr. `digitalni-strimer`) |
| OAuth Redirect URLs | `http://localhost:3000` |
| Category | Chat Bot |

Sačuvaj i prepiši **Client ID**. Klikni New Secret za **Client Secret**.

Redirect mora biti tačno `http://localhost:3000` jer Twitch CLI u sledećem koraku
sluša na tom portu.

## Korak 3 — instaliraj Twitch CLI i uzmi token

Twitch CLI odrađuje OAuth za tebe, pa ne moraš da pišeš kod za autorizaciju.

```bash
winget install Twitch.TwitchCLI
```

Podesi ga (unesi Client ID i Secret iz koraka 2):

```bash
twitch configure
```

Generiši token **bot naloga** — otvoriće se browser da odobriš pristup:

```bash
twitch token -u -s "user:read:chat user:bot moderator:read:followers channel:read:subscriptions"
```

Scope-ovi: `user:read:chat` daje pravo čitanja chata, `user:bot` označava nalog kao
bota za EventSub. `moderator:read:followers` i `channel:read:subscriptions` su za
LUMI-ine reakcije na follow i sub — bez njih bot radi, samo te reakcije preskače. Ako bot kasnije bude i slao poruke u chat, dodaješ `user:write:chat`.

Zatim prebaci kredencijale iz Twitch CLI-ja u `.env` — ne prepisuješ ručno:

```bash
.venv\Scripts\python.exe scripts\import_twitch_cli.py
```

Time se upisuju `TWITCH_CLIENT_ID`, `TWITCH_CLIENT_SECRET`, `TWITCH_BOT_TOKEN` i
`TWITCH_REFRESH_TOKEN`.

**Token traje par sati, ali se sam osvežava.** Bot ga proverava pri pokretanju i
obnavlja pre isteka, pa novi upisuje u `.env`. Komandu `twitch token` ponavljaš
samo ako ti Twitch odbije refresh token (npr. ako promeniš Client Secret).

## Korak 4 — moderatorski status (preskoči)

Pri postavci sa jednim nalogom ovo **nije potrebno** — nalog čita sopstveni chat.

Trebalo bi ti samo ako bi bot ikad čitao chat *drugog* kanala. Tada bi vlasnik tog
kanala ukucao `/mod ime_bot_naloga`, inače Twitch odbija pretplatu sa greškom 403.

## Korak 5 — podesi projekat

```bash
cd C:\Claude\digitalni-strimer
py -m venv .venv
.venv\Scripts\activate
pip install -r src/requirements.txt
```

Kopiraj `.env.example` u `.env` i popuni `TWITCH_CLIENT_ID`, `TWITCH_BOT_TOKEN` i
`TWITCH_CHANNEL` (ime naloga AI strimera, bez `#`).

`.env` je u `.gitignore` i nikada ne ide u git.

## Korak 6 — pokreni

```bash
py src/main.py
```

Očekivan ispis:

```
14:32:01  Bot nalog: ime_strimera (id 123456789)
14:32:01  Kanal: ime_strimera (id 123456789)
14:32:02  Povezan na EventSub.
14:32:02  Pretplata aktivna. Slusam chat - Ctrl+C za prekid.

  <NekiGledalac> zdravo
```

Oba reda pokazuju **isto ime i isti id** — potvrda da nalog čita sopstveni chat.

Otvori kanal u browseru i napiši nešto u chat — treba da se pojavi u konzoli.

---

## Šta kod radi

| Fajl | Uloga |
|---|---|
| `src/config.py` | učitava `.env`, javlja jasnu grešku ako nešto fali |
| `src/twitch_api.py` | validacija tokena, `login` → `user_id`, kreiranje pretplate |
| `src/eventsub.py` | websocket klijent: welcome, keepalive, notification, reconnect, revocation |
| `src/main.py` | spaja sve i loguje poruke |

Svaka poruka ide u `logs/chat-YYYY-MM-DD.jsonl`, jedan JSON objekat po redu.
Taj log je vredan kasnije — na njemu testiraš selekciju poruka u fazi 2 bez
potrebe da si uživo.

Klijent se sam povezuje ponovo pri prekidu veze (eksponencijalni backoff do 60s) i
odbacuje duplikate poruka, jer Twitch ume da isporuči istu poruku više puta.

---

## Problemi na koje ćeš naleteti

**401 pri startu** — token je istekao. Pokreni `twitch token -u -s "user:read:chat user:bot moderator:read:followers channel:read:subscriptions"` ponovo.

**403 pri pretplati** — `TWITCH_CHANNEL` nije isti nalog za koji je izdat token.
Pri postavci sa jednim nalogom ta dva moraju da se poklapaju.

**Poruke se ne pojavljuju, a nema greške** — proveri da redovi „Bot nalog" i
„Kanal" pokazuju isti id.

**Ništa se ne dešava 10+ sekundi posle „Povezan na EventSub"** — pretplata nije
stigla u roku od 10 sekundi koliko Twitch daje, pa te server diskonektovao.
Pogledaj da li `create_subscription` baca grešku.

---

## Kad ovo proradi

Nedelja 2 je povezivanje LLM-a: bot bira poruku iz chata, šalje je uz persona
prompt i ispisuje odgovor u konzolu — i dalje bez glasa.
