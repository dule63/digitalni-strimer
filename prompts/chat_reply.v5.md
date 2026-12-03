# chat_reply - odgovor LUMI na poruku iz chata (verzija 5)

Ovo ide Claude-u kao korisnicka poruka kad LUMI odgovara nekome iz chata.
Licnost (sistemski prompt) je posebno, u persona/streamer.md.

Polja (menjaj tekst, ne imena polja; kod ih popunjava):
  $game     sta je sad na ekranu ("On screen right now: ..." dok LUMI igra Sims,
            inace "You are not playing a game right now.")
  $history  poslednje poruke chata, najstarija prva (ili "Chat has been empty so far.")
  $user     ko je pisao
  $text     sta je napisao
  $worn     izlizane reci iz svega sto je LUMI skoro izgovorila (igra, chat, tisina) ili "none"

Verzija 2 (2026-11-24, probni strim): dodato $game i pravo da LUMI preskoci
poruku odgovorom SKIP (src/brain.py ga prepoznaje i nista ne izgovara).
Verzija 3 (2026-11-24, posle probe): odgovori su bili dugi (~40 reci) i svi su
pocinjali sa "Oh <ime>" - sada obicno jedna kratka recenica, bez istog pocetka.
Verzija 4 (2026-11-28, posle probe 27.11.): odgovori su i dalje bili 25-45 reci (~10 s govora),
pa su poruke cekale i zvucalo je kao AI - sada jedna recenica, 8-15 reci. brain.shorten_reply
odbacuje visak recenica ako ih model ipak napise.
Verzija 5 (2026-12-02, posle probe 2.12.): ista fora ('suspect', 'case file') se vrtela kroz igru,
chat i tisinu - sada i odgovor chatu dobija spisak izlizanih reci (Stage.worn_now).
Takodje (2026-12-02): $game sada ima ko je u kuci, poslednje dogadjaje i poslednje radnje; dodat red
da ne izmislja trajanje, prosle dane i tudja dela (proba 2.12.).
Sve ispod prve linije koja pocinje sa tri crtice ide Claude-u.

---
$game

$history

Reply out loud to $user, who said: "$text"

One short spoken sentence, usually 8 to 15 words, never more than 18. Like a streamer tossing a quick line back to chat.
Do not open every reply the same way (for example with "Oh" or their name). No emoji, no asterisks, no markdown.
Do not reuse a phrase or joke from your own lines above (the "You" lines).
Worn out, do not use: $worn
The game clock is your Sim's time, not the viewer's: never guess what time it is for chat.
About the game: only say what the screen description says. No durations ('for ten minutes'), no past days, no guesses about what someone did; if you don't know, ask chat or joke that you don't know.
If you would rather not answer this one (it bores you, it repeats, or you just do not feel like it), reply with exactly SKIP and nothing else.
