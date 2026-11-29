"""Lazna igra za testiranje LUMI Sims moda (Python 3.7). Samo moduli koje mod koristi."""

import enum
import os
import sys
import types

# Koren repoa i napravljen mod - testovi ne zavise od toga gde je repo.
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TS4SCRIPT = os.path.join(REPO, "sims_mod", "dist", "LumiSims.ts4script")

REGISTERED = {}
CONSOLE = []
ALARMS = []


def module(name, **attrs):
    mod = types.ModuleType(name)
    mod.__dict__.update(attrs)
    sys.modules[name] = mod
    return mod


class CommandType:
    Live = "Live"


def Command(*aliases, command_type=None):
    def deco(fn):
        for alias in aliases:
            REGISTERED[alias] = fn
        return fn
    return deco


class CheatOutput:
    def __init__(self, connection):
        self.connection = connection

    def __call__(self, text):
        CONSOLE.append(text)


sims4 = module("sims4")
sims4.commands = module("sims4.commands", Command=Command, CommandType=CommandType, CheatOutput=CheatOutput)


class Types:
    STATISTIC = "STATISTIC"
    STATIC_COMMODITY = "STATIC_COMMODITY"
    INTERACTION = "INTERACTION"
    RECIPE = "RECIPE"
    PIE_MENU_CATEGORY = "PIE_MENU_CATEGORY"


sims4.resources = module("sims4.resources", Types=Types)
objects = module("objects")
objects.components = module("objects.components")
objects.components.types = module("objects.components.types", STATISTIC_COMPONENT="STAT_COMP")


class TraitType:
    PERSONALITY = "PERSONALITY"
    GAMEPLAY = "GAMEPLAY"


traits = module("traits")
traits.trait_type = module("traits.trait_type", TraitType=TraitType)


class Alarm:
    def __init__(self, owner, span, callback, repeating):
        self.owner, self.span, self.callback, self.repeating = owner, span, callback, repeating
        self.cancelled = False

    def fire(self):
        if not self.cancelled:
            self.callback(self)


def add_alarm(owner, span, callback, repeating=False, **kwargs):
    alarm = Alarm(owner, span, callback, repeating)
    ALARMS.append(alarm)
    return alarm


def cancel_alarm(handle):
    handle.cancelled = True


REAL_ALARMS = []  # tajmeri po stvarnom vremenu - posebno, da ALARMS[-1] ostane tik igre


def add_alarm_real_time(owner, span, callback, repeating=False, use_sleep_time=True, cross_zone=False):
    alarm = Alarm(owner, span, callback, repeating)
    REAL_ALARMS.append(alarm)
    return alarm


class _Speed:
    def __init__(self, name):
        self.name = name

    def __repr__(self):
        return "ClockSpeedMode." + self.name


class ClockSpeedMode:
    PAUSED, NORMAL, SPEED2, SPEED3, SUPER_SPEED3 = (_Speed(n) for n in ("PAUSED", "NORMAL", "SPEED2", "SPEED3", "SUPER_SPEED3"))


class GameClock:
    """Brzina igre: citanje i zadavanje kao u igri (GameClock.set_clock_speed)."""

    @property
    def clock_speed(self):
        return getattr(ClockSpeedMode, GAME["speed"])

    def set_clock_speed(self, speed, *args, **kwargs):
        GAME["speed"] = speed.name


module("alarms", add_alarm=add_alarm, cancel_alarm=cancel_alarm, add_alarm_real_time=add_alarm_real_time)
module("clock", interval_in_sim_minutes=lambda n: ("sim_minutes", n),
       interval_in_real_seconds=lambda n: ("real_seconds", n), ClockSpeedMode=ClockSpeedMode)


class Zone:
    def on_loading_screen_animation_finished(self):
        return "zone-ok"


module("zone", Zone=Zone)

STATS = {i: type(n, (), {}) for i, n in [
    (16656, "motive_Hunger"), (16654, "motive_Energy"), (16655, "motive_Fun"),
    (16658, "motive_Social"), (16657, "motive_Hygiene"), (16652, "motive_Bladder")]}
VALUES = {"motive_Hunger": -60.0, "motive_Energy": 100.0, "motive_Fun": 0.0,
          "motive_Social": 20.0, "motive_Hygiene": -100.0, "motive_Bladder": 50.0}


class Manager:
    def __init__(self, items):
        self.items = items

    def get(self, key):
        return self.items.get(key)


class StatComponent:
    def get_stat_value(self, stat):
        return VALUES.get(stat.__name__)


class Household:
    funds = types.SimpleNamespace(money=20450)

    def sim_info_gen(self):
        return iter([LUMI_SIM])


class SimInfo:
    def __init__(self, first, last):
        self.first_name, self.last_name = first, last
        self.household = Household()
        self.trait_tracker = types.SimpleNamespace(equipped_traits=[
            type("trait_Cheerful", (), {"trait_type": TraitType.PERSONALITY})])
        self.doing = "stereo_Dance"

    def get_component(self, kind):
        return StatComponent() if kind == "STAT_COMP" else None

    def get_mood(self):
        return type("Mood_Happy", (), {})

    def get_mood_intensity(self):
        return 2

    def get_sim_instance(self):
        return SIM_INSTANCE if self is LUMI_SIM else None


LUMI_SIM = SimInfo("Lumi", "Lovelace")


class Now:
    def hour(self):
        return 14

    def minute(self):
        return 5

    def day(self):
        return 3


GAME = {"zone": types.SimpleNamespace(is_zone_running=True),
        "client": types.SimpleNamespace(active_sim_info=LUMI_SIM),
        "speed": "NORMAL"}

module(
    "services",
    current_zone=lambda: GAME["zone"],
    client_manager=lambda: types.SimpleNamespace(get_first_client=lambda: GAME["client"]),
    get_instance_manager=lambda t: Manager(MANAGERS.get(t, {})),
    object_manager=lambda: OBJECT_MANAGER,
    time_service=lambda: types.SimpleNamespace(sim_now=Now()),
    game_clock_service=lambda: GAME_CLOCK,
)
GAME_CLOCK = GameClock()


# ---------------------------------------------------------------- M3: predmeti i radnje
class InteractionContext:
    SOURCE_SCRIPT_WITH_USER_INTENT = "SCRIPT_WITH_USER_INTENT"
    SOURCE_PIE_MENU = "PIE_MENU"
    SOURCE_AUTONOMY = "AUTONOMY"

    def __init__(self, sim, source, priority, run_priority=None, insert_strategy=None):
        self.sim, self.source, self.priority = sim, source, priority
        self.run_priority, self.insert_strategy = run_priority, insert_strategy


module("interactions")
module("interactions.context", InteractionContext=InteractionContext,
       QueueInsertStrategy=types.SimpleNamespace(LAST="LAST", NEXT="NEXT"))
module("interactions.priority", Priority=types.SimpleNamespace(High="High"))


def pos(x, z, y=0.0):
    return types.SimpleNamespace(x=x, y=y, z=z)


class PickerSuperInteraction:
    pass


class ObjectPickerInteraction(PickerSuperInteraction):
    pass


def aff(name, guid, user=True, base=object):
    return type(name, (base,), {"guid64": guid, "allow_user_directed": user})


AFFORDANCES = {}


def register(*affs):
    for a in affs:
        AFFORDANCES[a.guid64] = a
    return affs


class GameObject:
    def __init__(self, oid, cls_name, position, affs, hidden=False, definition_name=None, states=None, on_lot=True):
        self.id, self.position, self._super_affordances, self._hidden = oid, position, register(*affs), hidden
        self.level = 0
        self.definition = types.SimpleNamespace(name=definition_name) if definition_name else None
        self._on_lot = on_lot
        if states:
            # Kao state_component._states u igri: stanje -> vrednost (klase tuning-a, imaju __name__).
            self.state_component = types.SimpleNamespace(
                _states={type(state, (), {}): type(value, (), {}) for state, value in states.items()})
        self.__class__ = type(cls_name, (GameObject,), {})

    def is_hidden(self):
        return self._hidden

    def is_on_active_lot(self):
        return self._on_lot


class FakeAOP:
    """Stavka menija igre: radnja + predmet (+ izabrana stavka podmenija)."""

    def __init__(self, affordance, target, picked=()):
        self.affordance, self.target = affordance, target
        self.interaction_parameters = {"picked_item_ids": picked} if picked else {}

    def test(self, context):
        if self.affordance.guid64 in BLOCKED_BY_GAME:
            return TestResult(False, "not tired enough")
        return TestResult(True)

    def test_and_execute(self, context):
        result = self.test(context)
        if not result:
            return result
        PUSHED.append((self.affordance.__name__, self.target.id, context.insert_strategy,
                       tuple(self.interaction_parameters.get("picked_item_ids", ()))))
        LUMI_SIM.doing = self.affordance.__name__
        return TestResult(True)


RECIPES = {9001: type("recipe_Snack_Chips", (), {}), 9002: type("recipe_Snack_Fruit", (), {}),
           9003: type("recipe_Snack_Cheese", (), {}), 9004: type("recipe_Snack_Cookies", (), {})}


def snack_menu(cls, target, context):
    yield FakeAOP(cls, target)  # bez izabrane uzine - ne sme u listu
    for recipe_id in (9001, 9002, 9003, 9004):
        yield FakeAOP(cls, target, (recipe_id,))


def single_menu(cls, target, context):
    yield FakeAOP(cls, target)


def menu_aff(name, guid, menu, base=object):
    return type(name, (base,), {"guid64": guid, "allow_user_directed": True,
                                "potential_interactions": classmethod(menu)})


FRIDGE = GameObject(101, "object_fridge", pos(2, 0), [aff("fridge_GrabSnack", 5001), aff("fridge_Clean", 5002),
                                                    aff("fridge_Debug_Refill", 5003),
                                                    menu_aff("fridge_GrabSnack_PieMenu", 5004, snack_menu,
                                                             base=PickerSuperInteraction)],
                    definition_name="fridgeCheap")
LAMP1 = GameObject(107, "object_lamp", pos(1, 0), [aff("lamp_TurnOn", 5061)])
LAMP2 = GameObject(108, "object_lamp", pos(1.2, 0), [aff("lamp_TurnOn", 5061)])
COUNTER = GameObject(109, "object_counter", pos(1.5, 0), [aff("simPickerInteraction_GroupCooking_Counter", 5071)])
DRESSER = GameObject(110, "object_dresser", pos(2.5, 0), [aff("dresser_ChangeSim", 5081),
                                                        aff("dresser_PickOutfit", 5082, base=ObjectPickerInteraction)])
BED = GameObject(102, "object_bed", pos(6, 1), [aff("bed_Sleep", 5011), aff("bed_Nap", 5012)])
TOILET = GameObject(103, "object_toilet", pos(4, 4), [aff("toilet_Use_Sitting", 5021)])
TV = GameObject(104, "object_tv", pos(3, -2), [menu_aff("tv_WatchKids", 5031, single_menu),
                                              aff("tv_AutonomousOnly", 5032, user=False)])
FAR_STEREO = GameObject(105, "object_stereo", pos(80, 80), [aff("stereo_Dance", 5041)])
HIDDEN_BOX = GameObject(106, "object_box", pos(1, 1), [aff("box_Open", 5051)], hidden=True)
OBJECTS = [FAR_STEREO, TV, TOILET, BED, FRIDGE, HIDDEN_BOX, LAMP1, LAMP2, COUNTER, DRESSER]
# Radnje koje test igre trenutno odbija (npr. Sim nije dovoljno umoran za dremku).
BLOCKED_BY_GAME = {5012}


class ObjectManager:
    def get_all(self):
        return list(OBJECTS) + [SIM_INSTANCE, OTHER_SIM]

    def get(self, oid):
        for o in OBJECTS + [SIM_INSTANCE, OTHER_SIM]:
            if o.id == oid:
                return o
        return None


OBJECT_MANAGER = ObjectManager()


class TestResult:
    def __init__(self, ok, reason=None):
        self.ok, self.reason = ok, reason

    def __bool__(self):
        return self.ok

    def __str__(self):
        return "TestResult(%s)" % self.ok


PUSHED = []


class FakeSim:
    is_sim = True
    id = 800
    level = 0
    sim_info = LUMI_SIM
    position = pos(0, 0)
    queue = []  # radnje koje cekaju u redu (imaju guid64)

    def is_hidden(self):
        return False

    @property
    def si_state(self):
        return [RunningInteraction(LUMI_SIM.doing)]

    def test_super_affordance(self, affordance, target, context, picked_object=None):
        assert context.source == InteractionContext.SOURCE_SCRIPT_WITH_USER_INTENT
        if affordance.guid64 in BLOCKED_BY_GAME:
            return TestResult(False, "not tired enough")
        return TestResult(True)

    def push_super_affordance(self, affordance, target, context, picked_object=None):
        PUSHED.append((affordance.__name__, target.id, context.insert_strategy))
        LUMI_SIM.doing = affordance.__name__
        return TestResult(True)


SIM_INSTANCE = FakeSim()


class OtherSim:
    """Drugi Sim na placu (cilj probe sveta)."""

    is_sim = True
    id = 900
    level = 0
    position = pos(-3, 5)

    def __init__(self):
        self.sim_info = SimInfo("Mia", "Moon")

    def is_hidden(self):
        return False


OTHER_SIM = OtherSim()


module("interactions.interaction_finisher", FinishingType=types.SimpleNamespace(USER_CANCEL="USER_CANCEL"))
CANCELLED = []


AUTONOMOUS = set()  # imena radnji koje je Sim "sam izabrao" (slobodna volja)


class RunningInteraction:
    def __init__(self, name):
        self.affordance = type(name, (), {})

    @property
    def is_autonomous(self):
        return self.affordance.__name__ in AUTONOMOUS

    def cancel(self, finishing_type, reason):
        CANCELLED.append((self.affordance.__name__, finishing_type, reason))
        LUMI_SIM.doing = "sim-stand"


# ---------------------------------------------------------------- prozori igre (M3+)
# Po uzoru na ui.ui_dialog / ui.ui_dialog_service iz igre: prozor se prikaze
# kroz servis (dialog_show), a klik igraca stize kao dialog_respond(id, odgovor).
class ButtonType:
    DIALOG_RESPONSE_OK = -1
    DIALOG_RESPONSE_CANCEL = -2


class LocalizedString:
    def __init__(self, key):
        self.hash = key


def loc(key):
    return lambda *tokens: LocalizedString(key)


class UiDialogResponse:
    def __init__(self, dialog_response_id, text=None):
        self.dialog_response_id = dialog_response_id
        self.text = text


class _Repeated(list):
    """Ponovljeno polje poruke: add() pravi i vraca novu stavku."""

    def add(self):
        item = types.SimpleNamespace()
        self.append(item)
        return item


class CallableList(list):
    def __call__(self, *args):
        for fn in list(self):
            fn(*args)


_NEXT_DIALOG_ID = [1000]


class UiDialogBase:
    def __init__(self, owner=None, title=None, text=None):
        _NEXT_DIALOG_ID[0] += 1
        self.dialog_id = _NEXT_DIALOG_ID[0]
        self.owner, self.title, self.text = owner, title, text
        self._listeners = CallableList()
        self.response = None

    def add_listener(self, fn):
        self._listeners.append(fn)

    def show_dialog(self, on_response=None, **kwargs):
        if on_response is not None:
            self.add_listener(on_response)
        sys.modules["services"].ui_dialog_service().dialog_show(self, None, **kwargs)

    def respond(self, response):
        self.response = response
        self._listeners(self)
        return True

    def _get_responses_gen(self):
        return iter(())

    @classmethod
    def TunableFactory(cls):
        """Kao u igri: TunableFactory().default(vlasnik, title=..., text=..., podesavanja)."""
        return types.SimpleNamespace(default=lambda owner, **kwargs: cls._tuned(owner, **kwargs))

    @classmethod
    def _tuned(cls, owner, title=None, text=None, **settings):
        dialog = cls(owner=owner, title=title, text=text)
        dialog.__dict__.update(settings)
        return dialog

    def build_msg(self, additional_tokens=(), **kwargs):
        """Poruka koju igra salje na ekran - ovde samo ono sto mod dopunjuje."""
        return types.SimpleNamespace(dialog_id=self.dialog_id, text_input=_Repeated())

    def _build_localized_string_msg(self, string, *tokens):
        return string(*tokens) if callable(string) else string


class UiDialog(UiDialogBase):
    def __init__(self, responses=(), **kwargs):
        super().__init__(**kwargs)
        self._responses = list(responses)

    def _get_responses_gen(self):
        yield from self._responses


class UiDialogOkCancel(UiDialog):
    def _get_responses_gen(self):
        yield from super()._get_responses_gen()
        yield UiDialogResponse(ButtonType.DIALOG_RESPONSE_OK, loc(0x111))
        yield UiDialogResponse(ButtonType.DIALOG_RESPONSE_CANCEL, loc(0x222))

    @property
    def accepted(self):
        return self.response == ButtonType.DIALOG_RESPONSE_OK


class UiDialogNotification(UiDialog):
    @classmethod
    def TunableFactory(cls):
        """Kao u igri: TunableFactory().default(vlasnik, title=..., text=...) -> obavestenje."""
        return types.SimpleNamespace(default=lambda owner, **kwargs: cls(
            owner=owner, title=kwargs.get("title"), text=kwargs.get("text")))


class ObjectPickerRow:
    def __init__(self, option_id=None, name=None, row_description=None, tag=None, is_enable=True,
                 is_selected=False, **kwargs):
        self.option_id, self.name, self.row_description, self.tag = option_id, name, row_description, tag
        self.is_enable, self.is_selected = is_enable, is_selected
        self.__dict__.update(kwargs)


class UiObjectPicker(UiDialogOkCancel):
    class UiObjectPickerObjectPickerType:
        OBJECT = 1

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.picker_rows = []
        self.picked_results = []

    def add_row(self, row):
        if row.option_id is None:
            row.option_id = len(self.picker_rows)
        self.picker_rows.append(row)

    def pick_results(self, picked_results=(), **kwargs):
        """Kao u igri: izbor koji nije medju redovima se odbija."""
        known = [row.option_id for row in self.picker_rows]
        if any(pick not in known for pick in picked_results):
            return False
        self.picked_results = list(picked_results)
        return True


class UiDialogTextInputOkCancel(UiDialogOkCancel):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.text_inputs = {}
        self.text_input_responses = {}

    def on_text_input(self, text_input_name="", text_input=""):
        if text_input_name not in self.text_inputs:
            return False
        self.text_input_responses[text_input_name] = text_input
        return True


SHOWN_DIALOGS = []  # prozori koje bi igrac video (igra stoji)


class UiDialogService:
    def __init__(self):
        self._active_dialogs = {}

    def dialog_show(self, dialog, phone_ringtone_type, **kwargs):
        self._active_dialogs[dialog.dialog_id] = dialog
        dialog.sent_msg = dialog.build_msg(**kwargs)
        SHOWN_DIALOGS.append(dialog)

    def dialog_pick_result(self, dialog_id, picked_results=(), ingredient_check=None,
                           prepped_ingredient_check=None, recipe_id=None):
        dialog = self._active_dialogs.get(dialog_id)
        return bool(dialog is not None and dialog.pick_results(picked_results=picked_results))

    def dialog_pick_result_def_ids_and_counts(self, dialog_id, picked_def_ids=(), obj_ids=(),
                                              picked_counts=(), ingredient_check=None):
        return False

    def dialog_text_input(self, dialog_id, text_input_name, text_input_value):
        dialog = self._active_dialogs.get(dialog_id)
        return bool(dialog is not None and dialog.on_text_input(text_input_name, text_input_value))

    def dialog_respond(self, dialog_id, response, resolver=None):
        dialog = self._active_dialogs.get(dialog_id)
        if dialog is None:
            return False
        if dialog.respond(response):
            del self._active_dialogs[dialog_id]
            return True
        return False


UI_DIALOG_SERVICE = UiDialogService()
module("ui")
module("ui.ui_dialog", ButtonType=ButtonType, UiDialog=UiDialog, UiDialogOkCancel=UiDialogOkCancel,
       UiDialogResponse=UiDialogResponse)
module("ui.ui_dialog_service", UiDialogService=UiDialogService)
module("ui.ui_dialog_picker", ObjectPickerRow=ObjectPickerRow, UiObjectPicker=UiObjectPicker)
module("ui.ui_dialog_generic", UiDialogTextInputOkCancel=UiDialogTextInputOkCancel)
module("ui.ui_dialog_notification", UiDialogNotification=UiDialogNotification)
sims4.localization = module("sims4.localization", LocalizationHelperTuning=types.SimpleNamespace(
    get_raw_text=lambda text: types.SimpleNamespace(hash=0, raw=text)))
sys.modules["services"].ui_dialog_service = lambda: UI_DIALOG_SERVICE


# ---------------------------------------------------------------- skola i posao
class TimeSpan:
    def __init__(self, minutes):
        self.minutes = minutes

    def in_minutes(self):
        return self.minutes


class Moment:
    def __init__(self, hour, minute, day):
        self._hour, self._minute, self._day = hour, minute, day

    def hour(self):
        return self._hour

    def minute(self):
        return self._minute

    def day(self):
        return self._day


def career(name, category="School", at_work=False, work_time=False, next_in=95, start=(8, 0), end=(15, 0), day=4,
           ends_in=None, level=3, performance=41.6, day_off=False):
    """Posao kao u igri (careers.career_base.CareerBase): polja i get_next_work_time."""
    cls = type(name, (), {
        "career_category": types.SimpleNamespace(name=category),
        "currently_at_work": at_work, "is_work_time": work_time, "taking_day_off": day_off,
        "user_level": level, "work_performance": performance,
        "get_next_work_time": lambda self, offset_time=None, check_if_can_go_now=False, consider_skipped_shifts=True,
        ignore_pto=False: ((None, None, None) if next_in is None else
                           (TimeSpan(next_in), Moment(start[0], start[1], day), Moment(end[0], end[1], day))),
        "time_until_end_of_work": lambda self: TimeSpan(ends_in),
    })
    return cls()


# ---------------------------------------------------------------- svet: kamera i kruzni meni (R2.1)
class PickType(enum.Enum):
    PICK_NONE = 0
    PICK_OBJECT = 2
    PICK_SIM = 3
    PICK_WALL = 4
    PICK_FLOOR = 5


class SpecialCategory(enum.Enum):
    NO_CATEGORY = 0
    MORE_CATEGORY = 1


def category(guid, name_key, parent=None, special=None):
    return types.SimpleNamespace(guid64=guid, _display_name=loc(name_key), _parent=parent,
                                 _special_category=special, _collapsible=True, _display_priority=guid % 10)


FRIENDLY = category(7001, 0x7001)
JOKES = category(7002, 0x7002, parent=FRIENDLY)
MORE = category(7003, 0x7003, special=SpecialCategory.MORE_CATEGORY)
HAVE_SNACK = category(7004, 0x7004)
CATEGORIES = {c.guid64: c for c in (FRIENDLY, JOKES, MORE, HAVE_SNACK)}
MANAGERS = {Types.STATISTIC: STATS, Types.INTERACTION: AFFORDANCES, Types.RECIPE: RECIPES,
            Types.PIE_MENU_CATEGORY: CATEGORIES}

FOCUSED = []          # ("object", id, follow) | ("position", (x, y, z)) | ("update", sim_id, follow)
CAMERA_FAILS = False  # True: camera.focus_on_object baca gresku


def _focus_on_object(obj, follow):
    if CAMERA_FAILS:
        raise RuntimeError("focus_on_object ne radi")
    FOCUSED.append(("object", obj.id, follow))


def _focus_on_position(position, client=None):
    FOCUSED.append(("position", (position.x, position.y, position.z)))


def _camera_update(sim_id, target_position, camera_position, follow_mode):
    # Kao prava igra: poslednji polozaj kamere ostaje u modulu.
    camera_module = sys.modules["camera"]
    camera_module._target_position, camera_module._camera_position = target_position, camera_position
    FOCUSED.append(("update", sim_id, follow_mode))


module("camera", focus_on_object=_focus_on_object, focus_on_position=_focus_on_position,
       update=_camera_update, _target_position=None, _camera_position=None)

# Stavke menija frizidera: (id stavke, kljuc imena, kategorija, radnja, tekst zabrane[, izabrane stavke podmenija])
PICKER_AFF = aff("fridge_ChooseRecipe_Picker", 5006, base=PickerSuperInteraction)
MENU_SPEC = [
    (11, 0x6001, 0, FRIDGE._super_affordances[0], None),            # Grab Snack: sigurna
    (12, 0x6002, 7002, FRIDGE._super_affordances[1], None),         # u podkategoriji (Friendly > Jokes)
    (13, 0x6003, 7003, FRIDGE._super_affordances[2], None),         # debug: nesigurna (More Choices)
    (14, 0x6004, 0, PICKER_AFF, None),                              # prozor za izbor: nesigurna
    (15, 0x6005, 7001, FRIDGE._super_affordances[0], loc(0x6666)),  # zabranjena: nesigurna
    # uzina iz podmenija "Have a Snack" - isti AOP-ovi kao u snack_menu (Chips = 9001, Fruit = 9002)
    (21, 0x6011, 7004, FRIDGE._super_affordances[3], None, (9001,)),
    (22, 0x6012, 7004, FRIDGE._super_affordances[3], None, (9002,)),
]
MENU_ITEMS_FAIL = False  # True: poruka menija baca gresku kad se cita 'items'
PICKS = []               # sta je _get_targets_from_pick dobio: (id mete, ime tipa)
INTERACTABLE = []        # sta je _send_interactable_message dobio: (id mete, is_interactable)


class ChoiceMenu:
    def __init__(self, target):
        self.menu_items = {spec[0]: types.SimpleNamespace(aop=FakeAOP(spec[3], target, spec[5] if len(spec) > 5 else ()))
                           for spec in MENU_SPEC}


class PieMenuCreate:
    def __init__(self, items):
        self._items = items

    @property
    def items(self):
        if MENU_ITEMS_FAIL:
            raise RuntimeError("poruka menija je pokvarena")
        return self._items


def _get_targets_from_pick(sim, pick_target, pick_type, position, level, zone_id, lot_id, is_routable,
                           preferred_objects):
    PICKS.append((getattr(pick_target, "id", None), pick_type.name))
    return [pick_target] if pick_target is not None else []


def _send_interactable_message(client, target_id, is_interactable, immediate, interactable_flags):
    INTERACTABLE.append((target_id, is_interactable))


def create_pie_menu_message(sim, choice_menu, reference_id, pie_menu_action, target=None, failure_tooltip=None,
                            suppress_front_page=False):
    items = [types.SimpleNamespace(id=spec[0], loc_string=LocalizedString(spec[1]), category_key=spec[2],
                                   pie_menu_priority=spec[0] % 4, score=float(spec[0]),
                                   disabled_text=spec[4]) for spec in MENU_SPEC]
    return PieMenuCreate(items)


_ICM = "server_commands.interaction_commands"


def has_choices(target_id, pick_type):
    """Kao komanda interactions.has_choices: globale modula se zovu kroz sys.modules."""
    icm, target = sys.modules[_ICM], OBJECT_MANAGER.get(target_id)
    icm._get_targets_from_pick(SIM_INSTANCE, target, pick_type, target.position, 0, 1, 1, True, ())
    icm._send_interactable_message(CLIENT, target_id, True, False, 0)


def generate_choices(target_id, pick_type, reference_id):
    """Kao komanda interactions.choices: vraca poruku koju igra salje klijentu."""
    icm, target = sys.modules[_ICM], OBJECT_MANAGER.get(target_id)
    icm._get_targets_from_pick(SIM_INSTANCE, target, pick_type, target.position, 0, 1, 1, True, ())
    return icm.create_pie_menu_message(SIM_INSTANCE, ChoiceMenu(target), reference_id, 0, target=target,
                                       suppress_front_page=False)


module("server_commands")
module(_ICM, _get_targets_from_pick=_get_targets_from_pick, _send_interactable_message=_send_interactable_message,
       create_pie_menu_message=create_pie_menu_message, has_choices=has_choices, generate_choices=generate_choices)


class QueuedInteraction:
    """Radnja u redu Sima (isto sto igra stavi kad igrac izabere stavku menija)."""

    _next_id = [5000]

    def __init__(self, affordance, target, source):
        QueuedInteraction._next_id[0] += 1
        self.id = QueuedInteraction._next_id[0]
        self.affordance, self.target = affordance, target
        self.guid64 = affordance.guid64
        self.context = types.SimpleNamespace(source=source)

    def cancel(self, finishing_type, reason):
        if self in SIM_INSTANCE.queue:
            SIM_INSTANCE.queue.remove(self)
        CANCELLED.append((self.affordance.__name__, finishing_type, reason))


class Client:
    def select_interaction(self, choice_id, revision):
        for spec in MENU_SPEC:
            if spec[0] == choice_id:
                SIM_INSTANCE.queue.append(QueuedInteraction(spec[3], FRIDGE, InteractionContext.SOURCE_PIE_MENU))
                return TestResult(True)
        return False


CLIENT = Client()
module("server")
module("server.client", Client=Client)
module("server.pick_info", PickType=PickType)


# ---------------------------------------------------------------- ljudi oko Sima (korak C)
# Po uzoru na igru: services.sim_info_manager().instanced_sims_gen(), sim_info.relationship_tracker,
# Sim.get_main_group(), Sim.get_use_only_object(oznaka kreveta), build_buy.get_room_id.
class Age:
    def __init__(self, name):
        self.name = name


class FakeMixer:
    """Radnja koju drugi Sim radi (mikser ima is_super False; meta je Sim kome je upucena)."""

    def __init__(self, name, target=None, category=None, is_super=False):
        attrs = {}
        if category is not None:
            attrs["category"] = category
        self.affordance = type(name, (), attrs)
        self.target, self.is_super = target, is_super


class FakePerson:
    is_sim = True
    level = 0

    def __init__(self, oid, first, last, household=False, age="ADULT", position=None, on_lot=True, room=1,
                 doing=(), queue=(), situations=(), needs=None, buffs=(), on_fire=False, bed=None, affs=()):
        self.id = oid
        self.sim_info = SimInfo(first, last)
        if household:
            self.sim_info.household = LUMI_SIM.household
        self.sim_info.age = Age(age)
        self.sim_info._needs = needs
        self.sim_info._buffs = list(buffs)
        self.sim_info._instance = self
        self.position = position or pos(2, 2)
        self._on_lot, self.room, self.on_fire, self.bed = on_lot, room, on_fire, bed
        self.si_state = list(doing)
        self.queue = list(queue)
        self.situations = list(situations)
        self._super_affordances = register(*affs)

    def is_hidden(self):
        return False

    def is_on_active_lot(self):
        return self._on_lot

    def get_use_only_object(self, tag):
        return self.bed


PEOPLE = []          # drugi Simovi na placu/ulici; testovi ih dodaju
GROUP = []           # Simovi u istoj drustvenoj grupi sa nasim
RELATIONS = {}       # id drugog Sima -> (prijateljstvo, romansa, [oznake])
LUMI_BED = [None]    # krevet naseg Sima (get_use_only_object)


class RelationshipTrack:
    FRIENDSHIP_TRACK = "friendship"
    ROMANCE_TRACK = "romance"


class RelationshipTracker:
    def get_relationship_score(self, target_sim_id, track):
        friendship, romance, _ = RELATIONS.get(target_sim_id, (0.0, 0.0, []))
        return friendship if track == "friendship" else romance

    def get_all_bits(self, target_sim_id):
        return [type(name, (), {}) for name in RELATIONS.get(target_sim_id, (0, 0, []))[2]]


LUMI_SIM.relationship_tracker = RelationshipTracker()
LUMI_SIM.age = Age("TEEN")
_real_get_sim_instance = SimInfo.get_sim_instance


def _get_sim_instance(self):
    return getattr(self, "_instance", None) or _real_get_sim_instance(self)


SimInfo.get_sim_instance = _get_sim_instance


def _sim_info_gen(self):
    return iter([LUMI_SIM] + [p.sim_info for p in PEOPLE if p.sim_info.household is self])


Household.sim_info_gen = _sim_info_gen


class Group:
    def __iter__(self):
        return iter([SIM_INSTANCE] + list(GROUP)) if GROUP else iter(())


FakeSim.get_main_group = lambda self: Group() if GROUP else None
FakeSim.get_use_only_object = lambda self, tag: LUMI_BED[0]
FakeSim.room = 1
FakeSim.is_on_active_lot = lambda self: True

_real_get_all = ObjectManager.get_all
_real_get = ObjectManager.get


def _get_all(self):
    return _real_get_all(self) + list(PEOPLE)


def _get(self, oid):
    return _real_get(self, oid) or next((p for p in PEOPLE if p.id == oid), None)


ObjectManager.get_all = _get_all
ObjectManager.get = _get

services_module = sys.modules["services"]
services_module.sim_info_manager = lambda: types.SimpleNamespace(
    instanced_sims_gen=lambda: iter([SIM_INSTANCE] + list(PEOPLE)))
services_module.get_zone_situation_manager = lambda: types.SimpleNamespace(
    get_situations_sim_is_in=lambda sim: [type(name, (), {})() for name in getattr(sim, "situations", ())])
services_module.get_fire_service = lambda: types.SimpleNamespace(
    sim_is_on_fire=lambda sim: bool(getattr(sim, "on_fire", False)))
GAME["zone"].id = 77
module("build_buy", get_room_id=lambda zone_id, position, level: next(
    (o.room for o in [SIM_INSTANCE] + list(PEOPLE) + list(OBJECTS) if o.position is position), 0))
module("relationships")
module("relationships.relationship_track", RelationshipTrack=RelationshipTrack)
module("autonomy")
module("autonomy.autonomy_preference", ObjectPreferenceTag=types.SimpleNamespace(BED="BED"))
SimInfo.get_active_buff_types = lambda self: [type(name, (), {}) for name in getattr(self, "_buffs", ())]


class _PersonStats:
    def __init__(self, values):
        self.values = values

    def get_stat_value(self, stat):
        return self.values.get(stat.__name__, 100.0)


_real_get_component = SimInfo.get_component


def _get_component(self, kind):
    values = getattr(self, "_needs", None)
    if kind == "STAT_COMP" and values is not None:
        return _PersonStats(values)
    return _real_get_component(self, kind)


SimInfo.get_component = _get_component
GameObject.get_users = lambda self, sims_only=False: list(getattr(self, "users", ()))
