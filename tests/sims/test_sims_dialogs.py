"""Prozori igre sa izborom: mod odgovara umesto igraca (lazna igra, Python 3.7).

    py -3.7 test_sims_dialogs.py
"""

import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fake_game as fg  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ok = True


def check(label, got, want):
    global ok
    passed = got == want
    ok = ok and passed
    print("  %s %s: %r%s" % ("OK  " if passed else "FAIL", label, got, "" if passed else " (ocekivano %r)" % (want,)))


root = tempfile.mkdtemp()
sims = os.path.join(root, "The Sims 4")
mods = os.path.join(sims, "Mods")
os.makedirs(mods)
script = os.path.join(mods, "LumiSims.ts4script")
shutil.copy(os.path.join(REPO, "sims_mod", "dist", "LumiSims.ts4script"), script)
sys.path.insert(0, script)

import lumi_sims  # noqa: E402,F401
from lumi_sims import ticker  # noqa: E402

ticker.TICKER.bridge.url = "http://127.0.0.1:18771/v1/state"  # ne pricaj sa pravim botom
LOG = os.path.join(sims, "mod_logs", "lumi_sims.log")


def log_text():
    return open(LOG, encoding="utf-8").read()


class CareerEvent_School_BathroomCash:
    """Kao dogadjaj u skoli koji ceka odgovor igraca."""

    def __init__(self):
        self.answers = []

    def on_response(self, dialog):
        self.answers.append(dialog.response)


def school_dialog():
    event = CareerEvent_School_BathroomCash()
    dialog = fg.UiDialog(
        responses=[fg.UiDialogResponse(11, fg.loc(0xAAA)), fg.UiDialogResponse(12, fg.loc(0xBBB))],
        owner=fg.LUMI_SIM, title=fg.loc(0x1234ABCD), text=fg.loc(0x5678))
    return event, dialog


print("\n== kuka postoji odmah po ucitavanju moda (pre sejva) ==")
hook = fg.UiDialogService.dialog_show
check("dialog_show zakacen", getattr(hook, "_lumi_hook", False), True)

fg.Zone().on_loading_screen_animation_finished()
check("start ne kaci dvaput", fg.UiDialogService.dialog_show is hook, True)
ticker.TICKER.start()
check("ni drugi start", fg.UiDialogService.dialog_show is hook, True)

print("\n== dogadjaj u skoli: dva odgovora ==")
event, dialog = school_dialog()
dialog.show_dialog(on_response=event.on_response)
check("prozor nije prikazan (igra ne staje)", fg.SHOWN_DIALOGS, [])
check("dogadjaj dobio odgovor", len(event.answers) == 1 and event.answers[0] in (11, 12), True)
check("prozor nije ostao otvoren", fg.UI_DIALOG_SERVICE._active_dialogs, {})
last = ticker.TICKER.last_dialog
check("izbor javljen botu", last["chosen"], event.answers[0])
check("ponudjeni odgovori", [c["id"] for c in last["choices"]], [11, 12])
check("tekst odgovora (kljuc)", [c["text"] for c in last["choices"]], ["0x00000AAA", "0x00000BBB"])
check("naslov (kljuc)", last["title"], "0x1234ABCD")
check("ko je otvorio", last["source"], ["CareerEvent_School_BathroomCash.on_response"])
check("vlasnik", last["owner"], "Lumi Lovelace")
check("u logu", "Prozor igre ODGOVOREN: izabrano %d od [11, 12]" % event.answers[0] in log_text(), True)

print("\n== nasumicno medju izborima ==")
picked = set()
for _ in range(40):
    e, d = school_dialog()
    d.show_dialog(on_response=e.on_response)
    picked.add(e.answers[0])
check("oba odgovora se biraju", picked, {11, 12})

print("\n== OK/Cancel: bira Cancel (ne prihvata pozive i putovanja) ==")
answers = []
d = fg.UiDialogOkCancel(owner=fg.LUMI_SIM)
d.show_dialog(on_response=lambda dlg: answers.append(dlg.accepted))
check("odbijeno", answers, [False])
check("izbor", ticker.TICKER.last_dialog["chosen"], fg.ButtonType.DIALOG_RESPONSE_CANCEL)

print("\n== ne dira obavestenja i birace ==")
n = fg.UiDialogNotification(responses=[fg.UiDialogResponse(1)])
n.show_dialog()
p = fg.UiObjectPicker()
p.show_dialog()
check("oba prikazana igracu", fg.SHOWN_DIALOGS, [n, p])
check("razlog u logu", "Prozor igre prikazan igracu (vrsta prozora (Picker))" in log_text(), True)
fg.SHOWN_DIALOGS.clear()
fg.UI_DIALOG_SERVICE._active_dialogs.clear()

print("\n== lumi.pause: igrac bira sam ==")
fg.REGISTERED["lumi.pause"](_connection=1)
e, d = school_dialog()
d.show_dialog(on_response=e.on_response)
check("prikazan igracu", fg.SHOWN_DIALOGS, [d])
check("bez odgovora", e.answers, [])
fg.UI_DIALOG_SERVICE.dialog_respond(d.dialog_id, 12)  # igrac klikne
check("klik igraca stize", e.answers, [12])
fg.REGISTERED["lumi.resume"](_connection=1)
fg.SHOWN_DIALOGS.clear()
e, d = school_dialog()
d.show_dialog(on_response=e.on_response)
check("posle lumi.resume opet sam", (fg.SHOWN_DIALOGS, len(e.answers)), ([], 1))

print("\n== glavni meni (nema sejva): ne dira ==")
zone = fg.GAME["zone"]
fg.GAME["zone"] = None
e, d = school_dialog()
d.show_dialog(on_response=e.on_response)
check("prikazan", fg.SHOWN_DIALOGS, [d])
fg.GAME["zone"] = zone
fg.SHOWN_DIALOGS.clear()

print("\n== greska u modu: prozor se prikaze kao inace ==")


class BrokenDialog(fg.UiDialog):
    def _get_responses_gen(self):
        raise RuntimeError("patch igre promenio prozore")


b = BrokenDialog(owner=fg.LUMI_SIM)
b.show_dialog()
check("prikazan igracu", fg.SHOWN_DIALOGS, [b])
check("greska u logu", "Prozor igre nije obradjen - prikazuje se igracu." in log_text(), True)

print("\n== stanje za bota ==")
from lumi_sims import snapshot  # noqa: E402

sent = []
ticker.TICKER.bridge.offer = sent.append
ticker.TICKER._last_sent = 0.0
ticker.TICKER._tick()
check("last_dialog u stanju", sent and "last_dialog" in sent[-1], True)
check("ima vreme odgovora", isinstance(sent[-1]["last_dialog"].get("at"), float), True)

print("\n" + ("SVE PROLAZI" if ok else "IMA PADOVA"))
sys.exit(0 if ok else 1)
