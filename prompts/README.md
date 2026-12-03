# Sabloni promptova

Tekst koji LUMI dobija na svaki poziv (chat odgovor, idle, reakcija na dogadjaj,
potez u Sims-u) zivi ovde, u fajlovima sa verzijom, a ne u kodu. Licnost je
posebno: `persona/streamer.md`.

## Kako radi

- `registry.json` kaze koji fajl je trenutna verzija svakog sablona:
  `{"chat_reply": "chat_reply.v1.md", ...}`.
- Sablon ima isti oblik kao persona fajl: iznad reda `---` je opis za ljude
  (cemu sluzi, spisak polja, napomena o verziji), ispod je sam tekst. Tekst ima
  polja `$ime` (Python `string.Template`), npr. `$history`, `$user`.
- Kod zove `render("chat_reply", history=..., user=..., text=...)` iz
  `src/prompts.py`. Nepoznato ime sablona ili polje koje nedostaje daje
  `PromptError` sa imenom sablona i polja. Visak polja se ignorise.
- Registar i sabloni se ponovo citaju kad im se promeni vreme izmene, kao
  persona: tekst se dorajuje dok bot radi, bez restartovanja.
- Fajlovi se citaju sa `\r\n` pretvorenim u `\n`, pa checkout na Windowsu
  (`core.autocrlf`) ne moze da promeni tekst koji ide Claude-u. Bez razmaka na
  pocetku i kraju teksta (`strip`), kao kod persone.
- Znak `$` u tekstu pisi kao `$$`.
- Delovi koji se ne pojave svaki put (npr. "What just happened:" u Sims
  potezu) sklapa kod i ubacuje ih kao polje; vidi opis u zaglavlju sablona.

## Nova verzija sablona

1. Kopiraj fajl: `chat_idle.v1.md` -> `chat_idle.v2.md`. Izmeni tekst ispod `---`
   (ne menjaj imena polja ako kod ne trazi druga).
2. U `registry.json` prebaci pokazivac: `"chat_idle": "chat_idle.v2.md"`.
3. Upisi red u dnevnik ispod. Stara verzija ostaje u repou, pa je vracanje
   promena jednog reda u registru.
4. Zlatni testovi (`tests/sims/golden/`) cuvaju tacan tekst. Kad se tekst menja
   namerno: `.venv\Scripts\python.exe tests\sims\test_sims_prompts.py --update`,
   pa pogledaj razliku u gitu pre commit-a.

## Dnevnik izmena

Svaka izmena teksta dobija red: sta nije valjalo, sta mislimo da ce pomoci,
sta je menjano, kako je bilo pre i posle, i kada se vraca na staru verziju.

| sablon | verzija | datum | problem | hipoteza | izmena | pre/posle (tokeni, ispravnost) | uslov za vracanje |
|---|---|---|---|---|---|---|---|
| chat_reply | v1 | 2026-10-21 | - | - | tekst prenet iz koda bez izmena | - | - |
| chat_idle | v1 | 2026-10-21 | - | - | tekst prenet iz koda bez izmena | - | - |
| chat_event | v1 | 2026-10-21 | - | - | tekst prenet iz koda bez izmena | - | - |
| sims_turn | v1 | 2026-10-21 | - | - | tekst prenet iz koda bez izmena | - | - |
| chat_idle | v2 | 2026-12-01 | pricala bez znanja o igri, poenta odsecena na 22 reci | ekran + ranije fore + do 35 reci daju salu o onome sto se vidi | polja game i earlier | - | ako sale budu preduge za chat |
| sims_window | v1 | 2026-10-22 | LUMI nije videla prozore (mod je birao nasumicno) | jedna kratka recenica + broj po prozoru, isti kesirani sistem | nov sablon | - | - |
| chat_reply | v5 | 2026-12-02 | ista fora se vrtela kroz igru, chat i tisinu | spisak izlizanih reci iz svega izgovorenog je razbija | polje worn | - | ako odgovori postanu ukoceni ili cudni |
| chat_idle | v3 | 2026-12-02 | sale od 40-60 reci, pisane, odgovor chatu kasnio ~20 s | kratko i razgovorno (8-20 reci) zvuci kao covek i ne blokira chat | 8-20 reci, jedna ideja; IDLE_MAX_WORDS 30 | - | ako sale postanu prazne ili bez poente |
| sims_window | v2 | 2026-12-02 | na telefonski poziv nije rekla nista (recenica sa brojem izbacena) | izricito pravilo bez brojeva cuva recenicu | red: Never say a number... | - | ako recenice uz prozore postanu prazne |
| sims_turn | v3 | 2026-12-03 | recenice sa brojem iz igre izbacivane, LUMI cutala | izricit poslednji red cuva recenicu | red: Your line never contains a number... | - | ako recenice postanu neodredjene |
