"""Vidljivi prozori (faza R): prozor se prikaze i ceka ruke, mod vidi sta je kliknuto
i ume sam da preda odgovor (lazna igra, Python 3.7).

    py -3.7 test_sims_windows.py
"""

import os
import shutil
import sys
import tempfile
import time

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
from lumi_sims import game_api, ticker  # noqa: E402

T = ticker.TICKER
T.bridge.url = "http://127.0.0.1:18771/v1/state"  # ne pricaj sa pravim botom
SENT = []
T.bridge.offer = SENT.append
LOG = os.path.join(sims, "mod_logs", "lumi_sims.log")
OK, CANCEL = fg.ButtonType.DIALOG_RESPONSE_OK, fg.ButtonType.DIALOG_RESPONSE_CANCEL
SERVICE = fg.UI_DIALOG_SERVICE


def log_text():
    return open(LOG, encoding="utf-8").read()


def open_test(kind):
    """lumi.window <vrsta>, pa otkucaj posle isteka cekanja."""
    fg.SHOWN_DIALOGS.clear()
    fg.CONSOLE.clear()
    fg.REGISTERED["lumi.window"](kind, _connection=1)
    waiting = fg.SHOWN_DIALOGS == [] and T._test_due is not None
    T._test_due = (time.monotonic() - 0.1, T._test_due[1])
    T._scan_tick()
    return waiting


def school_dialog():
    answers = []
    dialog = fg.UiDialog(
        responses=[fg.UiDialogResponse(11, fg.loc(0xAAA)), fg.UiDialogResponse(12, fg.loc(0xBBB))],
        owner=fg.LUMI_SIM, title=fg.loc(0x1234ABCD), text=fg.loc(0x5678))
    dialog.add_listener(lambda d: answers.append(d.response))
    return answers, dialog


fg.Zone().on_loading_screen_animation_finished()

print("\n== kuke za odgovore postoje ==")
for name in ("dialog_pick_result", "dialog_text_input", "dialog_respond"):
    check(name + " zakacen", getattr(getattr(fg.UiDialogService, name), "_lumi_hook", False), True)
hook = fg.UiDialogService.dialog_respond
T.start()
check("start ne kaci dvaput", fg.UiDialogService.dialog_respond is hook, True)

print("\n== lumi.window picker: prozor se otvara malo kasnije i ostaje otvoren ==")
SENT.clear()
check("ceka da igrac zatvori konzolu", open_test("picker"), True)
check("poruka u konzoli", "se otvara za 5 s" in fg.CONSOLE[-1], True)
check("prikazan", len(fg.SHOWN_DIALOGS), 1)
picker = fg.SHOWN_DIALOGS[0]
check("ostao otvoren", picker.dialog_id in SERVICE._active_dialogs, True)
window = T._window["info"]
check("vrsta", window["type"], "picker")
check("naslov i tekst", (window["title_text"], window["body_text"]),
      ({"tokens": ["LUMI test"]}, {"tokens": ["Pick one of these."]}))
check("redovi", [r["name"]["tokens"][0] for r in window["rows"]], list(game_api.TEST_WINDOW_ROWS))
check("brojevi redova", [r["id"] for r in window["rows"]], list(range(8)))
check("svi dozvoljeni", all(r["enabled"] for r in window["rows"]), True)
check("dugmici", [c["id"] for c in window["choices"]], [OK, CANCEL])
check("koliko se bira", (window["min_selectable"], window["max_selectable"]), (1, 1))

print("\n== stanje sa prozorom ide botu i dok igra stoji ==")
check("poslato odmah, na istom otkucaju", len(SENT), 1)
check("prozor u stanju", SENT[0]["window"]["id"], picker.dialog_id)
check("jos nema dogadjaja", SENT[0]["window"]["events"], [])
T._scan_tick()
check("ne salje na svaki otkucaj", len(SENT), 1)
T._window_sent -= 2
T._scan_tick()
check("opet posle sekunde", len(SENT), 2)

print("\n== klik u prozoru (ruke ili igrac): mod vidi sta je igra primila ==")
SERVICE.dialog_pick_result(picker.dialog_id, [2])
check("izbor zabelezen", [(e["what"], e["picks"], e["by"]) for e in T._window["events"]], [("pick", [2], "player")])
SERVICE.dialog_respond(picker.dialog_id, OK)
check("prozor zatvoren", (T._window, picker.dialog_id in SERVICE._active_dialogs), (None, False))
last = T.last_dialog
check("ishod", (last["chosen"], last["picks"], last["by"]), (OK, [2], "player"))
check("igra dobila izbor", picker.picked_results, [2])
check("u logu", "Prozor igre ZATVOREN (player): odgovor %s, izbor [2]" % OK in log_text(), True)
SENT.clear()
T._last_sent = 0.0
T._tick()
check("ishod u sledecem stanju", (SENT[-1]["last_dialog"]["picks"], "window" in SENT[-1]), ([2], False))

print("\n== bot nalozi: mod sam preda izbor ==")
open_test("picker")
picker = fg.SHOWN_DIALOGS[0]
T._handle_reply({"windows": True, "window": {"id": picker.dialog_id, "response": "ok", "picks": [5]}})
check("zatvoren", T._window, None)
check("ishod", (T.last_dialog["chosen"], T.last_dialog["picks"], T.last_dialog["by"]), (OK, [5], "mod"))
check("igra dobila izbor", (picker.picked_results, picker.accepted), ([5], True))

print("\n== LUMI-in plan: mod ga pamti i ne pusta pogresan klik ==")
open_test("picker")
picker = fg.SHOWN_DIALOGS[0]
plan = {"id": picker.dialog_id, "response": "ok", "picks": [5]}
T._handle_reply({"windows": True, "window_plan": {"id": 424242, "response": "ok", "picks": [1]}})
check("plan za drugi prozor se preskace", "plan" in T._window, False)
T._handle_reply({"windows": True, "window_plan": plan})
check("plan sacuvan kako je stigao", T._window["plan"], plan)
check("razresen odgovor", T._window["plan_response"], OK)
SENT.clear()
T._window_sent -= 2
T._scan_tick()
check("plan u stanju", SENT[-1]["window"]["plan"], plan)
SERVICE.dialog_pick_result(picker.dialog_id, [3])
check("igra dobija LUMI-in izbor", (picker.picked_results, picker.accepted), ([5], True))
check("zatvoren, predao mod", (T._window, T.last_dialog["by"]), (None, "mod"))
events = T.last_dialog["events"]
check("ignorisan klik i ispravka u dogadjajima", ([e["picks"] for e in events if e.get("ignored")],
                                                  [e["got"]["picks"] for e in events if e["what"] == "guard"]),
      ([[3]], [[3]]))
check("plan u ishodu", T.last_dialog["plan"], plan)
check("u logu", "klik nije LUMI-in izbor" in log_text(), True)

open_test("picker")
picker = fg.SHOWN_DIALOGS[0]
T._handle_reply({"windows": True, "window_plan": {"id": picker.dialog_id, "response": "ok", "picks": [5]}})
SERVICE.dialog_pick_result(picker.dialog_id, [5])
SERVICE.dialog_respond(picker.dialog_id, OK)
check("tacan klik prolazi", (picker.picked_results, T.last_dialog["by"]), ([5], "player"))
check("nema ignorisanih", [e for e in T.last_dialog["events"] if e.get("ignored") or e["what"] == "guard"], [])

open_test("picker")
picker = fg.SHOWN_DIALOGS[0]
T._handle_reply({"windows": True, "window_plan": {"id": picker.dialog_id, "response": "ok", "picks": [5]}})
SERVICE.dialog_respond(picker.dialog_id, CANCEL)
check("Cancel uz plan ok: mod preda izbor i OK", (picker.picked_results, picker.accepted, T.last_dialog["chosen"],
                                                  T.last_dialog["by"]), ([5], True, OK, "mod"))

open_test("text")
text = fg.SHOWN_DIALOGS[0]
T._handle_reply({"windows": True, "window_plan": {"id": text.dialog_id, "response": "ok",
                                                  "text": {game_api.TEST_INPUT_NAME: "Iz plana"}}})
SERVICE.dialog_text_input(text.dialog_id, game_api.TEST_INPUT_NAME, "Pogresno")
check("igra dobije tekst iz plana", (text.text_input_responses, T.last_dialog["typed"], T.last_dialog["by"]),
      ({game_api.TEST_INPUT_NAME: "Iz plana"}, {game_api.TEST_INPUT_NAME: "Iz plana"}, "mod"))

print("\n== izbor koji ne postoji: igra odbija, prozor ostaje ==")
open_test("picker")
picker = fg.SHOWN_DIALOGS[0]
T._handle_reply({"windows": True, "window": {"id": picker.dialog_id, "response": "ok", "picks": [99]}})
check("i dalje otvoren", T._window is not None and picker.dialog_id in SERVICE._active_dialogs, True)
check("zabelezeno", T._window["events"][-1]["what"], "answer_failed")
T._handle_reply({"windows": True, "window": {"id": 424242, "response": "ok", "picks": [1]}})
check("nalog za drugi prozor se preskace", T._window is not None, True)
T._handle_reply({"windows": True, "window": {"id": picker.dialog_id, "response": "cancel"}})
check("odustajanje", (T._window, T.last_dialog["chosen"], picker.accepted), (None, CANCEL, False))

print("\n== lumi.window text: polje za tekst ==")
open_test("text")
text = fg.SHOWN_DIALOGS[0]
check("vrsta", T._window["info"]["type"], "text")
check("polje", T._window["info"]["inputs"], [{"name": game_api.TEST_INPUT_NAME}])
check("polje u poruci za ekran", [f.text_input_name for f in text.sent_msg.text_input], [game_api.TEST_INPUT_NAME])
SERVICE.dialog_text_input(text.dialog_id, game_api.TEST_INPUT_NAME, "Moja knjiga")
SERVICE.dialog_respond(text.dialog_id, OK)
check("ukucano stiglo", (T.last_dialog["typed"], T.last_dialog["by"]),
      ({game_api.TEST_INPUT_NAME: "Moja knjiga"}, "player"))
check("prozor dobio tekst", text.text_input_responses, {game_api.TEST_INPUT_NAME: "Moja knjiga"})
open_test("text")
text = fg.SHOWN_DIALOGS[0]
T._handle_reply({"windows": True, "window": {"id": text.dialog_id, "response": "ok",
                                             "text": {game_api.TEST_INPUT_NAME: "Druga"}}})
check("mod preda tekst", (T.last_dialog["typed"], T.last_dialog["by"], text.accepted),
      ({game_api.TEST_INPUT_NAME: "Druga"}, "mod", True))

print("\n== lumi.window ok: dugmici ==")
open_test("ok")
plain = fg.SHOWN_DIALOGS[0]
check("vrsta", T._window["info"]["type"], "choice")
check("tekst", T._window["info"]["body_text"], {"tokens": ["This window is a test for the hands of LUMI."]})
SERVICE.dialog_respond(plain.dialog_id, OK)
check("ishod", (T.last_dialog["chosen"], T.last_dialog["by"], plain.accepted), (OK, "player", True))

print("\n== niko ne odgovori: posle roka mod odustaje (Cancel) ==")
open_test("picker")
picker = fg.SHOWN_DIALOGS[0]
T._window["opened"] -= ticker.WINDOW_MAX_SECONDS + 1
T._scan_tick()
check("zatvoren", (T._window, picker.dialog_id in SERVICE._active_dialogs), (None, False))
check("ishod", (T.last_dialog["chosen"], T.last_dialog["by"]), (CANCEL, "mod"))
check("u logu", "istekao rok" in log_text(), True)

print("\n== prozor nestane bez odgovora (igra ga sama zatvori) ==")
open_test("ok")
plain = fg.SHOWN_DIALOGS[0]
del SERVICE._active_dialogs[plain.dialog_id]
T._scan_tick()
check("prestaje da se prati", (T._window, T.last_dialog["by"], T.last_dialog["chosen"]), (None, "game", None))

print("\n== obican bot (bez 'windows'): prozori dogadjaja kao do sada ==")
fg.SHOWN_DIALOGS.clear()
T.bridge.connected = True
T._handle_reply({"want_options": True})
answers, dialog = school_dialog()
dialog.show_dialog()
check("nije prikazan, mod odgovorio", (fg.SHOWN_DIALOGS, len(answers)), ([], 1))

print("\n== bot sa rukama ('windows'): prozor dogadjaja se prikaze i ceka ==")
T._handle_reply({"windows": True})
answers, dialog = school_dialog()
dialog.show_dialog()
check("prikazan, bez odgovora", (fg.SHOWN_DIALOGS, answers), ([dialog], []))
info = T._window["info"]
check("vrsta i izbori", (info["type"], [c["id"] for c in info["choices"]]), ("choice", [11, 12]))
check("tekst odgovora (kljuc)", [c["label"] for c in info["choices"]], [{"key": "0x00000AAA"}, {"key": "0x00000BBB"}])
check("naslov", info["title_text"], {"key": "0x1234ABCD"})

print("\n== recepti: velicine porcija i razlog zabrane ==")
T._handle_reply({"windows": True, "window": {"id": dialog.dialog_id, "response": 12}})
recipes = fg.UiObjectPicker(owner=fg.LUMI_SIM, title=fg.loc(0x847A4379))
recipes.add_row(fg.ObjectPickerRow(name=fg.LocalizedString(0xD0BACDFF), display_name=fg.LocalizedString(0x1111),
                                   price=3, linked_option_ids=[1, 2], visible_as_subrow=True))
recipes.add_row(fg.ObjectPickerRow(name=fg.LocalizedString(0xD0BACDFF), display_name=fg.LocalizedString(0x2222),
                                   price=9, visible_as_subrow=True))
recipes.add_row(fg.ObjectPickerRow(name=fg.LocalizedString(0x53368121), is_enable=False, price=3,
                                   row_tooltip=fg.loc(0x7777)))
recipes.show_dialog()
rows = T._window["info"]["rows"]
check("isti recept, dve velicine", [(r["name"]["key"], r.get("serving"), r.get("price")) for r in rows[:2]],
      [("0xD0BACDFF", {"key": "0x00001111"}, 3), ("0xD0BACDFF", {"key": "0x00002222"}, 9)])
check("povezani redovi i podredovi", (rows[0].get("linked"), rows[0].get("subrow"), rows[2].get("subrow")), ([1, 2], True, None))
check("zabranjen red nosi razlog", (rows[2]["enabled"], rows[2].get("why")), (False, {"key": "0x00007777"}))
check("dozvoljen red nema razlog", "why" in rows[0], False)
T._handle_reply({"windows": True, "window": {"id": recipes.dialog_id, "response": "ok", "picks": [1]}})
check("izbor velicine stize igri", (recipes.picked_results, T.last_dialog["picks"]), ([1], [1]))
fg.SHOWN_DIALOGS.clear()
answers, dialog = school_dialog()
dialog.show_dialog()

print("\n== drugi prozor dok je prvi otvoren: po starom ==")
answers2, dialog2 = school_dialog()
dialog2.show_dialog()
check("drugi odgovoren odmah", (len(answers2), fg.SHOWN_DIALOGS), (1, [dialog]))
check("prvi i dalje ceka", T._window["info"]["id"], dialog.dialog_id)
T._handle_reply({"windows": True, "window": {"id": dialog.dialog_id, "response": 12}})
check("prvi resen", (answers, T._window), ([12], None))

print("\n== obavestenja se ne prate ==")
fg.SHOWN_DIALOGS.clear()
note = fg.UiDialogNotification(responses=[fg.UiDialogResponse(1)])
note.show_dialog()
check("prikazano, ne ceka", (fg.SHOWN_DIALOGS, T._window), ([note], None))

print("\n== bot nestao ili lumi.pause: prozor ide po starom / igracu ==")
T.bridge.connected = False
answers, dialog = school_dialog()
dialog.show_dialog()
check("bez bota mod odgovara sam", len(answers), 1)
T.bridge.connected = True
fg.REGISTERED["lumi.pause"](_connection=1)
fg.SHOWN_DIALOGS.clear()
answers, dialog = school_dialog()
dialog.show_dialog()
check("lumi.pause: prikazan igracu, ne prati se", (fg.SHOWN_DIALOGS, answers, T._window), ([dialog], [], None))
fg.REGISTERED["lumi.resume"](_connection=1)

print("\n== rokovi: bot ne stize, bot nestaje ==")
T.bridge.connected = True
T._handle_reply({"windows": True})
answers, dialog = school_dialog()
dialog.show_dialog()
plan = {"id": dialog.dialog_id, "response": 12}
T._handle_reply({"windows": True, "window_plan": plan})
T._window["opened"] -= ticker.WINDOW_BOT_MAX_SECONDS + 1
T._scan_tick()
check("posle 20 s odgovoren planom", (answers, T._window, T.last_dialog["by"]), ([12], None, "mod"))
check("u logu", "istekao rok - LUMI-in izbor" in log_text(), True)
answers, dialog = school_dialog()
dialog.show_dialog()
T._window["opened"] -= ticker.WINDOW_BOT_MAX_SECONDS + 1
T._scan_tick()
check("bez plana po pravilu", (len(answers), T._window), (1, None))
answers, dialog = school_dialog()
dialog.show_dialog()
T._held = "lumi"   # prekidac korisnika: bot drzi igru
T._window["opened"] -= ticker.WINDOW_BOT_MAX_SECONDS + 1
T._scan_tick()
check("za vreme pauze prozor ceka (rok stoji)", (answers, T._window is not None), ([], True))
T._held = None
T._scan_tick()
check("posle pauze rok opet vazi", (len(answers), T._window), (1, None))
open_test("picker")
picker = fg.SHOWN_DIALOGS[0]
T._window["opened"] -= ticker.WINDOW_BOT_MAX_SECONDS + 1
T._scan_tick()
check("probni prozor i dalje ceka (90 s)", T._window is not None, True)
T._handle_reply({"windows": True, "window": {"id": picker.dialog_id, "response": "cancel"}})
answers, dialog = school_dialog()
dialog.show_dialog()
T._handle_reply({"windows": True, "window_plan": {"id": dialog.dialog_id, "response": 11}})
T.bridge.connected = False
T._scan_tick()
check("bot nestao: odgovoren na sledecem otkucaju", (answers, T._window), ([11], None))
check("razlog u logu", "bot nestao - LUMI-in izbor" in log_text(), True)
open_test("ok")
T._scan_tick()
check("probni prozor ne zavisi od bota", T._window is not None, True)
T.bridge.connected = True
SERVICE.dialog_respond(fg.SHOWN_DIALOGS[0].dialog_id, OK)

print("\n== zavrsna ispravka: recepti, klik bez plana pod rukama, greske ==")
T.bridge.connected = True
T._handle_reply({"windows": True})
open_test("picker")
picker = fg.SHOWN_DIALOGS[0]
T._handle_reply({"windows": True, "window_plan": {"id": picker.dialog_id, "response": "ok", "picks": [5]}})
result = SERVICE.dialog_pick_result(picker.dialog_id, [], recipe_id=77)
check("M5: izbor recepta (prazan izbor + recipe_id) prolazi", (result, T._window is not None,
                                                            [e for e in T._window["events"] if e.get("ignored")]),
      (True, True, []))
check("M5: recipe_id u dogadjaju", T._window["events"][-1].get("recipe_id"), 77)
T._handle_reply({"windows": True, "window_plan": {"id": picker.dialog_id, "response": "ok", "picks": [5],
                                                  "recipe_id": 5}})
result = SERVICE.dialog_pick_result(picker.dialog_id, [], recipe_id=77)
check("M5: drugi recept od onog u planu se ne pusta", (result, T._window, picker.picked_results), (False, None, [5]))

open_test("picker")
picker = fg.SHOWN_DIALOGS[0]
T._hands = {"stub": True}  # ruke rade
result = SERVICE.dialog_pick_result(picker.dialog_id, [3])
check("ruke rade, plana nema: klik se ne pusta", (result, picker.picked_results, T._window is not None,
                                                  [e.get("ignored") for e in T._window["events"]]),
      (False, [], True, [True]))
T._hands = None
check("bez grupe i bez plana klik prolazi kao pre", (SERVICE.dialog_pick_result(picker.dialog_id, [3]),
                                                     picker.picked_results), (True, [3]))
SERVICE.dialog_respond(picker.dialog_id, CANCEL)

open_test("picker")
picker = fg.SHOWN_DIALOGS[0]
T._handle_reply({"windows": True, "window_plan": {"id": picker.dialog_id, "response": "ok", "picks": [5]}})
real_answer = game_api.answer_window


def failing_answer(*args, **kwargs):
    raise RuntimeError("odgovor puca")


game_api.answer_window = failing_answer
result = SERVICE.dialog_pick_result(picker.dialog_id, [3])
game_api.answer_window = real_answer
check("m5: greska pri ispravci klika - klik se odbija", (result, picker.picked_results, T._window), (False, [], None))
check("m5: u logu", "Cuvar klika u prozoru nije uspeo - klik se odbija" in log_text(), True)
SERVICE._active_dialogs.pop(picker.dialog_id, None)

answers, dialog = school_dialog()
dialog.show_dialog()
check("prozor za bota otvoren", T._window is not None, True)


def boom():
    raise RuntimeError("tik puca")


T._window_tick = boom
T._scan_tick()
del T._window_tick
check("m6: greska u obradi prozora - mod preda izbor", (len(answers), T._window), (1, None))
answers, dialog = school_dialog()
dialog.show_dialog()
T.start()
check("m8: promena zone zatvara otvoren prozor", (len(answers), T._window), (1, None))
T.stop()

print("\n== pogresna vrsta ==")
fg.CONSOLE.clear()
fg.REGISTERED["lumi.window"]("nesto", _connection=1)
check("uputstvo", fg.CONSOLE[-1], "LUMI: lumi.window picker | text | ok")

print("\n" + ("SVE PROLAZI" if ok else "IMA PADOVA"))
sys.exit(0 if ok else 1)
