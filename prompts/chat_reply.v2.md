# chat_reply - odgovor LUMI na poruku iz chata (verzija 2)

Ovo ide Claude-u kao korisnicka poruka kad LUMI odgovara nekome iz chata.
Licnost (sistemski prompt) je posebno, u persona/streamer.md.

Polja (menjaj tekst, ne imena polja; kod ih popunjava):
  $game     sta je sad na ekranu ("On screen right now: ..." dok LUMI igra Sims,
            inace "You are not playing a game right now.")
  $history  poslednje poruke chata, najstarija prva (ili "Chat has been empty so far.")
  $user     ko je pisao
  $text     sta je napisao

Verzija 2 (2026-11-24, probni strim): dodato $game i pravo da LUMI preskoci
poruku odgovorom SKIP (src/brain.py ga prepoznaje i nista ne izgovara).
Sve ispod prve linije koja pocinje sa tri crtice ide Claude-u.

---
$game

$history

Reply out loud to $user, who said: "$text"

One or two short spoken sentences. No emoji, no asterisks, no markdown.
If you would rather not answer this one (it bores you, it repeats, or you just do not feel like it), reply with exactly SKIP and nothing else.
