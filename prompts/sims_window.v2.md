# sims_window - pitanje LUMI za jedan prozor igre u Sims 4 (verzija 2)

Ovo ide Claude-u kao korisnicka poruka kad igra otvori prozor (spisak, recepti,
polje za tekst, prozor sa dugmicima). Kod (src/simsbot/window_lead.py) sklapa
delove; ovde su samo razmaci izmedju njih i poslednja recenica. Odgovor je
LumiPick: jedna kratka recenica, broj stavke i (samo za polje) tekst.

Polja (menjaj tekst, ne imena polja; kod ih popunjava):
  $sim      "Your Sim: ..." - ime, vreme u igri i potrebe, u jednom redu
  $window   sta je prozor: naslov, tekst, i da li ima polje za tekst
  $options  "What it offers:" (spisak) ili "The buttons:", pa numerisane stavke
  $ask      sta se bira: "Pick one number from the list." / "Pick one button by its
            number." / "Pick a button, and write what to type in the field..."

Verzija: v1 je nov sablon (LUMI do sada nije videla prozore). Nova verzija se pravi
kao kopija u sims_window.v2.md, pa se u registry.json prebaci pokazivac (vidi README.md).
Sve ispod prve linije koja pocinje sa tri crtice ide Claude-u.


Verzija 2 (2026-12-02, posle probe 2.12.): na telefonski poziv LUMI nije rekla nista - njena recenica je
verovatno citala potrebu ("fun at zero"), pa ju je filter brojeva (src/spoken.py) izbacio celu.
Sada prompt kaze da se brojevi i nivoi ne izgovaraju.
---
$sim

$window
$options

$ask Say one short line about what is on offer, then give the number.
Never say a number, a need level, a score or a skill level in your line; react like a person.
