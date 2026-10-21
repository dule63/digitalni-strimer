# sims_turn - pitanje LUMI za jedan potez u Sims 4 (verzija 1)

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
  $why       zasto je LUMI na potezu
  $notes     "Keep in mind:" sa stavkama, pocinje novim redom; prazno ako nema napomena
  $options   numerisana lista radnji, ili recenica da liste nema

Razmaci su deo teksta: $happened i $history nose svoje prazne redove, pa izmedju
$state i "Why you are up" uvek ostane tacno jedan prazan red.

Verzija: v1 je tekst preneat iz koda bez izmena. Nova verzija se pravi kao
kopija u sims_turn.v2.md, pa se u registry.json prebaci pokazivac (vidi README.md).
Sve ispod prve linije koja pocinje sa tri crtice ide Claude-u.

---
$state
$happened$history
Why you are up: $why$notes

$options

Say your line, then give the steps.
