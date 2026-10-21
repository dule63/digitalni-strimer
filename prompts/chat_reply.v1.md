# chat_reply - odgovor LUMI na poruku iz chata (verzija 1)

Ovo ide Claude-u kao korisnicka poruka kad LUMI odgovara nekome iz chata.
Licnost (sistemski prompt) je posebno, u persona/streamer.md.

Polja (menjaj tekst, ne imena polja; kod ih popunjava):
  $history  poslednje poruke chata, najstarija prva (ili "Chat has been empty so far.")
  $user     ko je pisao
  $text     sta je napisao

Verzija: v1 je tekst preneat iz koda bez izmena. Nova verzija se pravi kao
kopija u chat_reply.v2.md, pa se u registry.json prebaci pokazivac (vidi README.md).
Sve ispod prve linije koja pocinje sa tri crtice ide Claude-u.

---
$history

Reply out loud to $user, who said: "$text"

One or two short spoken sentences. No emoji, no asterisks, no markdown.
