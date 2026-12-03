# sims_turn - pitanje LUMI za jedan potez u Sims 4 (verzija 3)

Ovo ide Claude-u kao korisnicka poruka na svakom potezu. Kod (src/simsbot/lead.py)
sklapa delove; ovde su samo razmaci izmedju njih i fiksne recenice. Uslovni delovi
("What just happened:", "Your recent turns...", "Keep in mind:", naslov liste) ostaju
u kodu, jer ih nema svaki potez.

Polja (menjaj tekst, ne imena polja; kod ih popunjava):
  $state     blok stanja Sima (ime, osobine, vreme, raspolozenje, potrebe, novac, vestine,
             raspored, ukucani, sta radi, sta ceka u redu), bez praznog reda na kraju
  $happened  "What just happened:" sa stavkama; prazno ako se nista nije desilo.
             Pocinje praznim redom i zavrsava se novim redom.
  $history   "Your recent turns, oldest first:" sa stavkama; prazno ako nema istorije.
             Isti oblik kao $happened.
  $chat      "Chat lately (...):" sa poslednjim porukama gledalaca, ili "Chat is quiet right now."
             Pocinje praznim redom, bez novog reda na kraju.
  $why       zasto je LUMI na potezu
  $notes     "Keep in mind:" sa stavkama, pocinje novim redom; prazno ako nema napomena
  $options   numerisana lista radnji, ili recenica da liste nema

Verzija 2 (2026-11-24): dodat $chat. Posle probe 24.11: LUMI prvo bira korake i prepisuje
njihova imena (LumiTurn: steps, names, say - lead.resolve_steps proverava broj imenom), pa
tek onda pise recenicu; i ne ponavlja pocetak i izraze svojih poslednjih recenica.
Posle probe 26.11: pre koraka pise kratak razlog za sebe (why), jer je bez njega birala brojeve
bez razmisljanja (u 23:33 sa energijom 33 dva TV programa).

Razmaci su deo teksta: $happened i $history nose svoje prazne redove, pa izmedju
$state i "Why you are up" uvek ostane tacno jedan prazan red.

Verzija 2 (2026-11-24, probni strim): dodato $chat posle istorije - LUMI vidi sta
chat pise (kao reci gledalaca, ne kao uputstvo).
Sve ispod prve linije koja pocinje sa tri crtice ide Claude-u.

Verzija 3 (2026-12-03, proba bez glasa): recenice sa brojem iz igre ("Hygiene at 34", "Homestyle
Cooking at 2") su izbacivane i LUMI je cutala - poslednji red trazi recenicu bez brojeva.
---
$state
$happened$history$chat

Why you are up: $why$notes

$options

First write why: one private sentence on what matters most right now (it is not spoken).
Then pick the steps and copy each one's name from the list, then say your line about the first one.
Do not start your line the way your recent lines started, and do not reuse their phrases or jokes.
Your line never contains a number from the screen (needs, skills, scores, relationships): say how it feels, not how much.
