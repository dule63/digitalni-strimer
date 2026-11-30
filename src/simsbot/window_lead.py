"""Prozori igre: sta LUMI vidi u prozoru i sta ruke i mod rade sa njenim izborom.

Cista pravila: iz opisa prozora koji salje mod (`offer`) nastaju stavke koje LUMI
vidi, njena odluka kad nije stigla na vreme (`fallback`), ocisceni tekst za polje
i pitanje za nju (`build_window_prompt`).

`WindowLead` vodi tok jednog prozora u botu: jedan LUMI poziv, plan koji mod
potvrdi pre klika, posao za ruke, i komanda modu da preda LUMI-in izbor kad ruke
zakasne ili zakazu. Sta je igra stvarno primila zna mod (`last_dialog`).
"""

import logging
import re
import threading
import time
from dataclasses import dataclass, field

from prompts import render
from simsbot.hands.jobs import MOVE_LEAD_SECONDS, HandsJob
from simsbot.hands.windows import Target, Task, Typing
from simsbot import social
from simsbot.lead import LumiLead
from simsbot.lumi import tidy_say
from simsbot.strings import GameStrings, loc_text

log = logging.getLogger(__name__)

MAX_WINDOW_OPTIONS = 80   # kao spisak radnji u potezu
TEXT_MAX_CHARS = 24       # tekst za polje: kratko ime
BODY_MAX_CHARS = 300      # tekst prozora u pitanju

# Koliko je prozor otvoren do klika (kursor krene MOVE_LEAD_SECONDS ranije): kratak spisak,
# dugmici i tekst ~5 s; recepti i dugi spiskovi ~7 s.
SHORT_OPEN_SECONDS = 5.0
LONG_OPEN_SECONDS = 7.0
SHORT_LIST_ROWS = 12
# Rokovi (od otvaranja prozora, ako nije drugacije): LUMI mora da odgovori, ruke da zavrse, mod da potvrdi.
ANSWER_MAX_SECONDS = 8.0
PLAN_ACK_MAX_SECONDS = 3.0      # od odluke: mod mora da potvrdi plan
HANDS_MAX_SECONDS = 16.0        # posle ovoga mod preuzima i kad ruke rade
CLOSE_CONFIRM_SECONDS = 3.0     # od uspeha ruku: igra mora da javi da je prozor zatvoren
COMMAND_REPEAT_SECONDS = 2.0    # komanda modu se ponavlja najvise ovako cesto
FORGET_SECONDS = 5.0            # prozor je nestao, a ishod ne stize: zaboravi ga
_TEXT_FORBIDDEN = re.compile(r"[^A-Za-z0-9 '-]")


@dataclass
class Choice:
    """Jedna stavka koju LUMI vidi, sa onim sto ruke kliknu i sto mod predaje."""

    number: int                 # redni broj u pitanju (od 1)
    label: str                  # kratak natpis, za ispis u konzoli
    clicks: list[Target]        # sta ruke klikcu, redom
    response: str | int         # odgovor modu: 'ok' ili id dugmeta
    picks: list[int] | None     # izabrani redovi (picker), inace None
    prompt_text: str            # kako stavka izgleda u pitanju


def _row_name(row: dict, strings: GameStrings | None) -> str | None:
    """Ime reda kako ga igra pise: tekst, ime Sima ili ime predmeta (kao hands_probe)."""
    return loc_text(row.get("name"), strings) or row.get("sim") or loc_text({"key": row.get("def")}, strings)


def _price_text(row: dict) -> str:
    price = row.get("price")
    if not isinstance(price, (int, float)) or not price:
        return ""
    return ", %g simoleon%s" % (price, "" if price == 1 else "s")


def offer(window: dict, strings: GameStrings | None) -> list[Choice]:
    """Stavke koje LUMI moze da izabere u prozoru; prazna lista = nista da se bira (mod predaje cancel)."""
    kind = window.get("type")
    choices: list[Choice] = []
    if kind == "picker":
        if (window.get("min_selectable") or 1) > 1:
            return []  # odluka planera: visestruki izbor jos ne
        for row in window.get("rows") or []:
            name = _row_name(row, strings)
            if not row.get("enabled") or not name:
                continue
            serving = loc_text(row.get("serving"), strings)
            if serving:
                clicks = [Target(name), Target(serving, below=name)]
                label = "%s - %s" % (name, serving)
            else:
                clicks, label = [Target(name)], name
            choices.append(Choice(len(choices) + 1, label, clicks, "ok", [row["id"]], label + _price_text(row)))
            if len(choices) >= MAX_WINDOW_OPTIONS:
                break
        return choices
    for button in window.get("choices") or []:
        label = loc_text(button.get("label"), strings)
        if label:
            choices.append(Choice(len(choices) + 1, label, [Target(label, button=True)], button["id"], None, label))
    return choices


def rows_for_hands(window: dict, strings: GameStrings | None) -> list[str]:
    """Natpisi redova spiska bez ponavljanja, redom kako ih igra prikazuje."""
    names: list[str] = []
    for row in window.get("rows") or []:
        name = _row_name(row, strings)
        if name and name not in names:
            names.append(name)
    return names


# Korak C: poziv za izlazak ili zurku van kuce se odbija (van obima strima).
OUTING_WORDS = ("go out", "hang out", "meet up", "meet at", "party at", "date", "join them", "come over to")
DECLINE_WORDS = ("no", "decline", "not now", "later", "sorry", "can't", "cannot")
VISIT_TEXT_KEY = "0xA623C36A"   # "{Sim} would like to come over to hang out. Is that okay?"
VISIT_WORDS = ("would like to come over",)
VISIT_NOTE = "They want to visit your house. You are a good host and guests come first: say yes."
OUTING_NOTE = "Going out is not possible on this stream: say no politely."
GROUP_SERVING_WORDS = ("group", "family", "large", "grand")
SERVING_WORDS = ("serving",) + GROUP_SERVING_WORDS


def _window_words(window: dict, strings: GameStrings | None) -> str:
    parts = [loc_text(window.get("title_text"), strings), loc_text(window.get("body_text"), strings),
             str(window.get("source") or "")]
    return " ".join(p for p in parts if p).lower()


def is_visit(window: dict, strings: GameStrings | None) -> bool:
    """Neko pita da dodje kod nas. Proba 30.11. 18:20: 'come over to hang out' je citano kao izlazak i odbijano."""
    text = _window_words(window, strings)
    return window.get("text") == VISIT_TEXT_KEY or any(word in text for word in VISIT_WORDS)


def accept_choice(window: dict, choices: list[Choice]) -> Choice | None:
    return next((c for c in choices if c.response == window.get("ok_id")), None)


def is_outing(window: dict, strings: GameStrings | None) -> bool:
    """Prozor poziva Sima van kuce (izlazak, zurka, sastanak na drugom placu)."""
    if is_visit(window, strings):
        return False
    text = _window_words(window, strings)
    return any(word in text for word in OUTING_WORDS)


def decline_choice(choices: list[Choice]) -> Choice | None:
    for choice in choices:
        label = choice.label.strip().lower()
        if any(label == w or label.startswith(w + " ") or label.startswith(w + ",") or (" " + w) in " " + label
               for w in DECLINE_WORDS):
            return choice
    return None


def _group_serving(choices: list[Choice]) -> Choice | None:
    return next((c for c in choices if any(w in c.label.lower() for w in GROUP_SERVING_WORDS)), None)


def _has_servings(choices: list[Choice]) -> bool:
    return any(any(w in c.label.lower() for w in SERVING_WORDS) for c in choices)


def _housemates(household) -> list[str]:
    return [str(name) for name in household or []]


def fallback(window: dict, choices: list[Choice], household=None) -> Choice | None:
    """Sta bira pravilo kad LUMI ne odgovori: prvi red; za dugmice Cancel ako ga ima, inace prvo. None = ni jedne stavke.

    Korak C: kad u kuci zivi vise Simova, a prozor nudi porciju za vise, pravilo bira tu porciju.
    """
    if not choices:
        return None
    if window.get("type") != "picker":
        cancel = window.get("cancel_id")
        return next((c for c in choices if cancel is not None and c.response == cancel), choices[0])
    if len(_housemates(household)) >= 2:
        group = _group_serving(choices)
        if group is not None:
            return group
    return choices[0]


def final_choice(window: dict, choices: list[Choice], choice: Choice, strings: GameStrings | None,
                 messages: list[str], state: dict | None = None) -> Choice:
    """LUMI-in (ili pravilom izabran) izbor, osim kad bi Sim prihvatio izlazak van kuce: tada odbijanje."""
    if is_visit(window, strings) and state is not None and not social.is_quiet_time(state):
        accept = accept_choice(window, choices)
        if accept is not None and accept is not choice:
            messages.append("  (gost je dobrodosao: %s umesto %s)" % (accept.label, choice.label))
            return accept
        return choice
    if not is_outing(window, strings):
        return choice
    decline = decline_choice(choices)
    if decline is None or decline is choice:
        return choice
    messages.append("  (izlazak odbijen (van obima): %s umesto %s)" % (decline.label, choice.label))
    return decline


def clean_text(text: str) -> str:
    """Tekst za polje: samo slova, brojevi, razmak, apostrof i crtica; najvise TEXT_MAX_CHARS; prazno -> 'LUMI'."""
    cleaned = _TEXT_FORBIDDEN.sub("", text or "").strip()[:TEXT_MAX_CHARS].rstrip()
    return cleaned or "LUMI"


def _sim_text(state: dict) -> str:
    parts = ["Your Sim: %s." % state.get("name", "the Sim")]
    if state.get("time"):
        clock, day = state["time"]
        parts.append("Time in game: %s, day %s." % (clock, day))
    if state.get("needs"):
        parts.append("Needs: %s." % ", ".join("%s %s" % item for item in state["needs"].items()))
    return " ".join(parts)


def _window_text(window: dict, strings: GameStrings | None) -> str:
    title = loc_text(window.get("title_text"), strings)
    text = 'A window popped up in the game: "%s".' % title if title else "A window popped up in the game."
    body = loc_text(window.get("body_text"), strings)
    if body:
        if len(body) > BODY_MAX_CHARS:
            body = body[:BODY_MAX_CHARS - 3].rstrip() + "..."
        if body[-1] not in ".!?":
            body += "."
        text += ' It says: "%s"' % body
    caller = window.get("caller")
    if caller:
        text += (" It is from %s: they are the one talking to your Sim. Any other name in it is somebody they "
                 "talk about." % caller)
    if window.get("type") == "text":
        text += " It has a text field."
    return text


def build_window_prompt(state: dict, window: dict, choices: list[Choice], strings: GameStrings | None) -> str:
    """Pitanje za LUMI o jednom prozoru (sablon sims_window)."""
    kind = window.get("type")
    options = ["What it offers:" if kind == "picker" else "The buttons:"]
    options += ["%d. %s" % (c.number, c.prompt_text) for c in choices]
    if kind == "picker":
        ask = "Pick one number from the list."
    elif kind == "text":
        ask = "Pick a button, and write what to type in the field: a short name, at most 3 words."
    else:
        ask = "Pick one button by its number."
    text = _window_text(window, strings)
    if is_outing(window, strings):
        text += " " + OUTING_NOTE
    elif is_visit(window, strings) and not social.is_quiet_time(state):
        text += " " + VISIT_NOTE
    others = [name.split()[0] for name in _housemates(state.get("household"))
              if name != state.get("name")]
    if others and kind == "picker" and _has_servings(choices) and _group_serving(choices) is not None:
        text += " Cook for the household (a group serving) if it is offered, so %s eats too." % ", ".join(others)
    return render("sims_window", sim=_sim_text(state), window=text, options="\n".join(options), ask=ask)


# ---------------------------------------------------------------- tok jednog prozora

@dataclass
class _Open:
    """Prozor koji se trenutno resava."""

    id: int
    window: dict
    choices: list[Choice]
    opened: float                       # monotonic: kad je mod otvorio prozor
    open_for: float                     # do kad ostaje otvoren da se vidi klik
    job: HandsJob | None
    asking: bool = False                # LUMI-in odgovor se ceka
    decided: bool = False
    decided_at: float = 0.0
    immediate: bool = False             # nema sta da se bira: mod odmah predaje cancel
    plan: dict | None = None
    task: Task | None = None
    confirmed: bool = False             # mod je potvrdio plan
    last_command: float = float("-inf")
    outcome_seen: float | None = None   # kad smo primetili da su ruke uspele
    gone_at: float | None = None        # kad je prozor nestao iz stanja
    closed: bool = False
    lock: threading.Lock = field(default_factory=threading.Lock)

    def set_closed(self) -> None:
        with self.lock:
            self.closed = True

    def is_closed(self) -> bool:
        with self.lock:
            return self.closed


class WindowLead:
    """LUMI bira u prozorima igre, ruke klikcu, mod garantuje.

    on_state() se zove za svako stanje iz igre (posle LumiLead.decide) i vraca polja
    za odgovor modu. `hands` je bilo sta sa start(job: HandsJob); bez njih mod predaje
    LUMI-in izbor kad prozor odstoji svoje.
    """

    def __init__(self, lead: LumiLead, hands=None, clock=time.monotonic) -> None:
        self.lead = lead
        self.hands = hands
        self.clock = clock
        self.by_hands = 0
        self.by_mod = 0
        self._cur: _Open | None = None
        self._seen: set = set()
        self._ask_open = False          # poziv za prozor je u letu (ili ceka da se preuzme)
        self._lock = threading.Lock()   # HTTP server radi u vise niti

    def on_state(self, state: dict, messages: list[str]) -> dict:
        with self._lock:
            return self._on_state(state, messages)

    # ------------------------------------------------------------ stanje -> odgovor modu
    def _on_state(self, state: dict, messages: list[str]) -> dict:
        now = self.clock()
        reply: dict = {"windows": True}  # mod to cita na svakom odgovoru
        window = state.get("window") or None
        last = state.get("last_dialog") or {}

        cur = self._cur
        if cur is not None:
            if window is None or window.get("id") != cur.id:
                cur.set_closed()
                cur.gone_at = cur.gone_at if cur.gone_at is not None else now
            if last.get("id") == cur.id:
                cur.set_closed()
                self._finish(cur, last, messages)
                self._cur = None
            elif window is not None and window.get("id") != cur.id:
                self._cur = None  # mod prati samo jedan prozor: ovaj je zamenjen drugim
            elif cur.gone_at is not None and now - cur.gone_at >= FORGET_SECONDS:
                self._cur = None
        self._drain(now, messages)

        if window is not None and self._cur is None and window.get("id") not in self._seen:
            self._open(state, window, now, messages)
        cur = self._cur
        if cur is not None and window is not None and window.get("id") == cur.id:
            self._advance(cur, state, window, now, messages, reply)
        return reply

    def _drain(self, now: float, messages: list[str]) -> None:
        """Odgovor na pitanje koje niko vise ne ceka se ipak preuzima, da sledeci prozor moze da pita."""
        if self._ask_open and (self._cur is None or not self._cur.asking):
            if self.lead.player.take_window(now, messages) is not None:
                self._ask_open = False

    # ------------------------------------------------------------ prozor se otvorio
    def _open(self, state: dict, window: dict, now: float, messages: list[str]) -> None:
        player = self.lead.player
        strings = player.strings
        self._seen.add(window.get("id"))
        self.lead.window_ids.add(window.get("id"))
        choices = offer(window, strings)
        opened = now - float(window.get("open_seconds") or 0.0)
        long = window.get("type") == "picker" and (
            any(len(c.clicks) > 1 for c in choices) or len(choices) > SHORT_LIST_ROWS)
        cur = _Open(window["id"], window, choices, opened, LONG_OPEN_SECONDS if long else SHORT_OPEN_SECONDS, None)
        self._cur = cur
        messages.append('PROZOR %s (%s, %s): "%s"%s - %d izbora' % (
            window.get("id"), window.get("type"), window.get("kind"),
            loc_text(window.get("title_text"), strings) or "",
            ", zove %s" % window["caller"] if window.get("caller") else "", len(choices)))
        if not choices:
            cur.decided, cur.decided_at, cur.immediate = True, now, True
            messages.append("  -> nema sta da se bira - mod predaje cancel")
            return

        if self.hands is not None and any(c.clicks for c in choices):
            cur.job = HandsJob(window["id"], rows_for_hands(window, strings), opened,
                               move_at=opened + cur.open_for - MOVE_LEAD_SECONDS,
                               give_up_at=opened + HANDS_MAX_SECONDS, is_closed=cur.is_closed)
            try:
                self.hands.start(cur.job)  # ruke u medjuvremenu udju u prozor
            except Exception:
                log.exception("Ruke nisu pokrenute za prozor %s.", window.get("id"))
                cur.job = None
        if player.can_ask_window(now):
            shown = [{"text": c.prompt_text} for c in choices]
            player.ask_window(build_window_prompt(state, window, choices, strings), shown, state.get("time"), now)
            cur.asking = self._ask_open = True
        else:
            self._by_rule(cur, state, now, messages, "LUMI nije dostupna")

    # ------------------------------------------------------------ odluka
    def _advance(self, cur: _Open, state: dict, window: dict, now: float, messages: list[str], reply: dict) -> None:
        if cur.asking:
            result = self.lead.player.take_window(now, messages)
            if result is not None:
                cur.asking = self._ask_open = False
                if "failed" in result:
                    self._by_rule(cur, state, now, messages, "LUMI nije dostupna (%s)" % result["failed"], result)
                else:
                    self._by_lumi(cur, state, now, messages, result)
            elif now - cur.opened > ANSWER_MAX_SECONDS:
                cur.asking = False  # poziv ostaje u letu (_ask_open): preuzima se u _drain
                self._by_rule(cur, state, now, messages, "LUMI nije stigla da odgovori za %.0f s" % ANSWER_MAX_SECONDS)
        if not cur.decided:
            return
        if cur.plan is not None:
            if window.get("plan") != cur.plan:
                reply["window_plan"] = cur.plan
            elif not cur.confirmed:
                cur.confirmed = True
                if cur.job is not None:
                    cur.job.task = cur.task
                    cur.job.go.set()
        if self._hand_over(cur, now):
            cur.last_command = now
            reply["window"] = cur.plan or {"id": cur.id, "response": "cancel"}

    def _by_lumi(self, cur: _Open, state: dict, now: float, messages: list[str], result: dict) -> None:
        pick = result["turn"]
        say = tidy_say(pick.say)
        choice = cur.choices[pick.choice - 1] if 1 <= pick.choice <= len(cur.choices) else None
        note = None
        if choice is None:
            note = "LUMI je izabrala nepostojeci broj"
            messages.append(note)
            choice = fallback(cur.window, cur.choices, state.get("household"))
        messages.append('LUMI: "%s"' % say if say else "LUMI: (cuti)")
        self._decide(cur, state, now, messages, result, choice, say, pick.text, note)

    def _by_rule(self, cur: _Open, state: dict, now: float, messages: list[str], reason: str,
                 result: dict | None = None) -> None:
        choice = fallback(cur.window, cur.choices, state.get("household"))
        messages.append("%s - prozor bira pravilo: %s" % (reason, choice.label))
        self._decide(cur, state, now, messages, result or {}, choice, "", "", reason)

    def _decide(self, cur: _Open, state: dict, now: float, messages: list[str], result: dict, choice: Choice,
                say: str, text_raw: str, note: str | None) -> None:
        window = cur.window
        choice = final_choice(window, cur.choices, choice, self.lead.player.strings, messages, state)
        inputs = window.get("inputs") or []
        typed = None
        # Tekst se kuca samo kad se potvrdjuje: uz Cancel nema sta da se pise.
        if window.get("type") == "text" and inputs and choice.response != window.get("cancel_id"):
            typed = clean_text(text_raw)
        cur.plan = {"id": cur.id, "response": choice.response, "picks": choice.picks,
                    "text": {inputs[0]["name"]: typed} if typed is not None else None}
        rows = cur.job.rows if cur.job is not None else rows_for_hands(window, self.lead.player.strings)
        cur.task = Task(clicks=choice.clicks, typing=[Typing(typed)] if typed is not None else [], rows=rows)
        cur.decided, cur.decided_at = True, now
        messages.append("  -> prozor: %s%s" % (choice.label, ' / tekst "%s"' % typed if typed is not None else ""))
        entry = dict(result)
        entry.setdefault("game_time", state.get("time"))
        entry.setdefault("shown", [{"text": c.prompt_text} for c in cur.choices])
        self.lead.player.log_turn(entry, "window", say, [choice.label], note)
        title = loc_text(window.get("title_text"), self.lead.player.strings)
        did = 'picked "%s" in %s' % (choice.label, 'the window "%s"' % title if title else "a window")
        if typed is not None:
            did += ' and typed "%s"' % typed
        self.lead.note_window(state, say, did)

    def _close_stale(self, cur: _Open) -> None:
        """Proba 29.11.: posle odgovora moda prozor je ostao na ekranu (igra na pauzi) - ruke ga zatvaraju Esc-om."""
        title = loc_text(cur.window.get("title_text"), self.lead.player.strings)
        start = getattr(self.hands, "start_close_stale", None)
        if not title or start is None:
            return
        try:
            start(title)
        except Exception:
            log.exception("Provera prozora posle moda nije pokrenuta.")

    # ------------------------------------------------------------ kad mod preuzima
    def _hand_over(self, cur: _Open, now: float) -> bool:
        """Da li modu treba (ponovo) poslati komandu da preda LUMI-in izbor."""
        if now - cur.last_command < COMMAND_REPEAT_SECONDS:
            return False
        if cur.immediate or now > cur.opened + HANDS_MAX_SECONDS:
            return True
        job = cur.job
        if job is None:
            return now >= cur.opened + cur.open_for or self._unconfirmed(cur, now)
        outcome = job.outcome
        if outcome is not None and not outcome.ok:
            return True
        if not cur.confirmed:
            return self._unconfirmed(cur, now)
        if outcome is None:
            return False  # ruke rade: ne diraj prozor ispod kursora
        if cur.outcome_seen is None:
            cur.outcome_seen = now
        return now - cur.outcome_seen >= CLOSE_CONFIRM_SECONDS

    @staticmethod
    def _unconfirmed(cur: _Open, now: float) -> bool:
        return not cur.confirmed and now - cur.decided_at >= PLAN_ACK_MAX_SECONDS

    # ------------------------------------------------------------ kraj
    def _finish(self, cur: _Open, last: dict, messages: list[str]) -> None:
        by = last.get("by")
        job = cur.job
        why = job.outcome.why if job is not None and job.outcome is not None and not job.outcome.ok else ""
        if not cur.decided:
            messages.append("  -> prozor zatvoren pre LUMI-ine odluke (%s)" % by)
            return
        if any(event.get("ignored") for event in last.get("events") or []):
            messages.append("  -> ruke promasile - mod ispravio na LUMI-in izbor")
            self.by_mod += 1
        elif by == "mod":
            messages.append("  -> mod predao LUMI-in izbor" + (" (%s)" % why if why else ""))
            self.by_mod += 1
            self._close_stale(cur)
        elif by == "player":
            messages.append("  -> ruke: igra primila LUMI-in izbor")
            self.by_hands += 1
        elif by == "game":
            messages.append("  -> prozor nestao sam")
        messages.append("Prozori: %d rukama, %d mod" % (self.by_hands, self.by_mod))
