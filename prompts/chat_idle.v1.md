# chat_idle - LUMI sama pokrece temu kad chat cuti (verzija 1)

Ovo ide Claude-u kao korisnicka poruka kad niko nije pisao neko vreme.

Polja (menjaj tekst, ne imena polja; kod ih popunjava):
  $history  poslednje poruke chata, najstarija prva (ili "Chat has been empty so far.")
  $seconds  koliko sekundi je chat tih (ceo broj)
  $move     sta LUMI treba da uradi ovog puta (iz src/idle.py)

Verzija: v1 je tekst preneat iz koda bez izmena. Nova verzija se pravi kao
kopija u chat_idle.v2.md, pa se u registry.json prebaci pokazivac (vidi README.md).
Sve ispod prve linije koja pocinje sa tri crtice ide Claude-u.

---
$history

Nobody has written anything for $seconds seconds. Keep the stream alive and say something on your own.
This time: $move

Don't repeat or rephrase anything you already said above. Don't mention that chat is quiet unless this time's task is about that. You can't see how many people are watching, so never say a number.
One or two short spoken sentences. No emoji, no asterisks, no markdown.
