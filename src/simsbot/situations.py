"""Katalog situacija u kuci (korak B, docs/superpowers/specs/2026-11-23-probni-strim-design.md).

Jedna situacija = jedan unos: kako se prepoznaje (stanje predmeta iz igre, vrsta predmeta ili radnja koja je
resava), mesto u kucnom redu, oblast za izvestaj pokrivenosti i napomena za LUMI. LumiLead._duty ide redom
HOUSE_ORDER; nova situacija (park, prodavnica, selidba) je nov unos ovde, ne nov kod u lead.py.

Mod salje 'house': predmete na placu cije stanje nije na spisku QUIET_STATES (bot mu ga salje). Takav predmet
je ili poznata situacija (situation_for_state) ili nepoznat - tada LUMI dobija rezervni potez.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass

from simsbot.rules import fire_action_kind, is_bills, is_risky, is_spoiled_meal, options_for_need, words

AREAS = ("potrebe", "zabava", "vestine", "kuca", "popravke", "druzenje", "telefon", "skola", "blokirano")
UNKNOWN_AREA = "nepoznato"

# Kucni posao koji nestane sa spiska kad je gotov (popravka, ciscenje): na njega se Sim vraca.
CHORE_WORDS = {"repair", "unclog", "clean", "cleanup", "mop", "dish", "dishes", "trash"}


# ---------------------------------------------------------------- prepoznavanje radnji

def is_dishes(option: dict) -> bool:
    return {"cleanup", "dishes"} <= words(option.get("action", ""))


def is_cleaning(option: dict) -> bool:
    """Ciscenje prljavog predmeta (WC, tus, lavabo, police) ili praznjenje kante; ne tanjiri (is_dishes).

    'Collect Clean Dish' je Sim koji vec nosi tanjir, a ne posao koji se zadaje.
    """
    found = words(option.get("action", ""))
    return ("clean" in found or {"empty", "trash"} <= found) and not found & {"collect", "dish", "dishes"}


def is_bed_sleep(option: dict) -> bool:
    """Pravo spavanje u krevetu ('bed sleep'), ne dremka ni lezanje."""
    return {"bed", "sleep"} <= words(option.get("action", ""))


def is_fixing(option: dict) -> bool:
    """Resava pokvareno: Sim popravi, majstor, ili zamena novim (i izgorelog posle pozara) - LUMI bira."""
    found = words(option.get("action", ""))
    return bool(found & {"repair", "unclog"}) or {"replace", "broken"} <= found or {"replace", "burnt"} <= found


def is_hire(option: dict) -> bool:
    return {"hire", "repair"} <= words(option.get("action", ""))


def is_chore(option: dict) -> bool:
    """Kucni posao koji nestane sa spiska kad je gotov (popravka, ciscenje): na njega se Sim vraca."""
    return bool(words(option.get("action", "")) & CHORE_WORDS) and not is_hire(option)


def is_puddle(option: dict) -> bool:
    """Bara ili poplava: predmet igre 'Puddle_...' ili radnja brisanja bare."""
    return str(option.get("obj_type", "")).lower().startswith("puddle") or {"puddle", "mop"} <= words(option.get("action", ""))


def is_meal_ready(option: dict) -> bool:
    """Jelo koje vec stoji (skuvano): 'generic consume food'."""
    return {"consume", "food"} <= words(option.get("action", ""))


def is_homework(option: dict) -> bool:
    return "homework" in words(option.get("action", ""))


def _thing_name(object_name: str | None) -> str:
    """'sinkPedC 01' -> 'sink': prva rec iz tipa predmeta."""
    first = next(iter(re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])", object_name or "")), "")
    return first.lower() or "object"


def _need(need: str) -> Callable[[dict], bool]:
    return lambda option: bool(options_for_need([option], need))


# ---------------------------------------------------------------- katalog

@dataclass(frozen=True)
class Situation:
    key: str                                      # "repair", "dishes", ... (kljuc poteza u LumiLead)
    area: str                                     # jedno od AREAS
    rank: int | None = None                       # mesto u kucnom redu (3..13); None = nije kucni posao
    states: tuple[str, ...] = ()                  # prefiksi imena vrednosti stanja iz igre (house[].states)
    obj_types: tuple[str, ...] = ()               # prefiksi obj_type iz igre
    solves: Callable[[dict], bool] | None = None  # radnja koja ga resava
    why: str = ""                                 # "{name} is free and ..." ({name} = ime Sima)
    note: str = ""                                # napomena za LUMI
    handled_by: str = "duty"                      # "duty" | "guard" | "window" | "later" (C, posle strima)


@dataclass(frozen=True)
class Finding:
    thing: str                     # id predmeta (prvi deo id-ja radnje)
    object: str                    # ime predmeta iz moda
    value: str                     # ime vrednosti stanja iz igre
    situation: Situation | None    # None = katalog ne zna (rezerva)
    kind: str = ""                 # vrsta predmeta (obj_type): deset istih lampi = jedan rezervni potez


REPAIR_NOTE = ("Something in the house is broken and fixing it comes before everything else. You choose how: "
               "Repair (free, takes a while; plumbing only, your Sim does it alone), the repair service "
               "(electronics, costs money, comes later) or Replace (a new one right away, costs its price; a thing "
               "burnt in a fire can only be replaced). Mind the money. One at a time, then the next, then the cleaning.")
UNKNOWN_NOTE = ("The catalog does not know this one. Look at what the game offers on it and decide; "
                "leaving it alone is fine if nothing needs doing.")

CATALOG: tuple[Situation, ...] = (
    # Kucni red (zakljucan 24.11.): tacke 3-13. Tacke 0 (guard), 1 i 2 (vrata, razgovor - korak C) nisu ovde.
    Situation("meal-eat", "potrebe", 3, solves=is_meal_ready, why="{name} just cooked and the food is ready.",
              note="The meal you cooked is ready: eat it now, all of it, and nothing else in between."),
    Situation("task-repair", "popravke", 4, solves=is_fixing, why="{name} is free again and did not finish a repair.",
              note="Back to the repair you started: finish it now."),
    # Pokvareno, zacepljeno (unclog) i izgorelo posle pozara (samo zamena). Prefiksi stanja iz izvestaja (zadatak 7).
    Situation("repair", "popravke", 5, solves=is_fixing,
              states=("Brokenness_Broken", "BrokenState_Broken", "FireState_Burn_Incinerate$",
                      "FireState_Burn_Material_Change$", "FireState_Burn_Material_Change_Replace"), why="{name} is free and something in the house is broken.",
              note=REPAIR_NOTE),
    Situation("unknown", "kuca", 6, why="Something in the house is not right: {object}, {value}.", note=UNKNOWN_NOTE),
    Situation("task", "kuca", 7, solves=is_chore, why="{name} is free again and did not finish a chore.",
              note="Back to what you started: finish it now."),
    Situation("meal-clean", "kuca", 8, solves=is_dishes, why="{name} finished eating.",
              note="The meal is done: the plate goes to the sink right now, before anything else."),
    Situation("dishes", "kuca", 9, solves=is_dishes,
              states=("DishEmpty_Empty", "Servings_Empty", "Servings_SmallEmpty", "Servings_LargeEmpty", "servings_GrandEmpty"), why="{name} is free and there are dirty dishes around.",
              note="Keeping the home clean comes next: dirty dishes go to the sink, one plate at a time, "
                   "until they are all gone."),
    # Prljavo, smece i kanta.
    Situation("cleaning", "kuca", 10, solves=is_cleaning,
              states=("Dirty_Dirty", "DirtyState_Dirty", "Trashcan_Capacity_Full", "Trashcan_Capacity_Overflowing",
                      "Trashcan_Outdoor_Knocked_Over", "Trash_Amount_Small", "Trash_Amount_Large", "Flushed_Unflushed"), why="{name} is free and parts of the home are dirty.",
              note="Tidy the home: clean what is dirty and empty the trash, one job at a time."),
    # Bare i poplave.
    Situation("puddles", "kuca", 11, obj_types=("Puddle",), solves=is_puddle,
              why="{name} is free and there is a puddle on the floor.", note="The floor is wet: mop it up."),
    Situation("homework", "skola", 12, solves=is_homework, why="It is a school day and {name}'s homework is not done.",
              note="Homework before 9 pm on a school day: do it now, once, then the evening is free."),
    Situation("bed", "potrebe", 13, solves=is_bed_sleep, why="It is {clock} at night and {name} is still up.",
              note="It is bedtime: your Sim sleeps in the bed now. Toilet or a shower first only if they need it, "
                   "then Sleep in the bed. No nap, nothing else."),
    # Sigurnosna mreza (lead.guard) i pravila iz rules.py.
    Situation("spoiled-food", "potrebe", solves=is_spoiled_meal, handled_by="guard",
              states=("Freshness_Spoiled", "InventorySpoil_Spoil"),
              note="Spoiled food is never eaten (the Sim gets sick)."),
    Situation("bills", "kuca", solves=is_bills, handled_by="guard", states=("MailboxFlag_Up", "shower_VFX_NoWater"),
              note="Bills are due at the mailbox. Unpaid bills get the power and the water cut."),
    Situation("fire", "kuca", solves=lambda option: fire_action_kind(option) is not None, handled_by="guard",
              # Pravi pozar javlja broj vatri iz igre (state['fire']); 'Burn..._Burning' imaju i svezi tanjiri (proba 26.11.).
              states=("FireAlarm_On",),
              note="FIRE in the house. Nothing else matters: put it out or call the fire department."),
    # Dogadjaji na lotu: prozori igre (window_lead.py) i korak C.
    Situation("door", "druzenje", handled_by="window"),
    Situation("mail", "kuca", handled_by="window", states=("Mailbox_HasJunkMail",)),
    Situation("burglar", "kuca", handled_by="window"),
    Situation("police", "kuca", handled_by="window"),
    # Potrebe (napomene i ivica su u lead.guard).
    Situation("hunger", "potrebe", solves=_need("hunger"), handled_by="guard"),
    Situation("bladder", "potrebe", solves=_need("bladder"), handled_by="guard"),
    Situation("energy", "potrebe", solves=_need("energy"), handled_by="guard"),
    Situation("hygiene", "potrebe", solves=_need("hygiene"), handled_by="guard"),
    Situation("fun", "zabava", solves=_need("fun"), handled_by="guard"),
    Situation("social", "druzenje", solves=_need("social"), handled_by="later"),
)

HOUSE_ORDER: tuple[str, ...] = tuple(s.key for s in sorted((s for s in CATALOG if s.rank is not None),
                                                          key=lambda s: s.rank))

# Vrednosti stanja koje su obicne (prefiksi; '$' na kraju = tacno ime). Iz izvestaja pokrivenosti sa LUMI test
# (2026-11-26, 79 stanja). Prazan spisak: bot ga ne salje, pa mod ne salje 'house'.
# Pravilo: nijedan prefiks ovde ne sme da pokrije poznato neobicno stanje iz CATALOG (test to cuva).
QUIET_STATES: tuple[str, ...] = (
    "bed_", "BookPublished_", "Brokenness_Unbroken", "Brokenness_Neutral", "BrokenState_Unbroken", "BrokenState_Repairing",
    "Consumable_", "Consuming_", "CraftingSkill_", "Dirty_Clean", "Dirty_Neutral", "DirtyState_Clean",
    "DirtyState_Neutral", "DishEmpty_NotEmpty", "DishLocation_", "displayComponent_", "door_", "EmotionEnvironment_",
    "FireAlarmState_Off", "FireState_Burn_Incinerate_Not_Burning", "FireState_Burn_Material_Change_Not_Burning",
    "Flushed_Flushed", "flushed_Flushing", "Freshness_Fresh", "Freshness_Untouched", "Freshness_Stale", "FreshChef_",
    "FrontDoor_", "Garnish_", "genericCleanupService_", "GenericFX_", "generic_ObjectInUse_", "GenericOnOff_",
    "InactiveApartmentDoor_", "IngredientQuality_", "InventorySpoil_Clean", "Klepto_", "Kelpto_",
    "lightFlickeringState_", "Lighting_", "MailboxFlag_Down", "mailbox_NoJunkMail", "Marketable_", "Masterwork_",
    "Materialistic_", "ObjectVariant_", "Quality_", "Reaction_", "Servings_Single", "Servings_Small$",
    "Servings_SmallUntouched", "Servings_Large$", "Servings_LargeUntouched", "servings_Grand$", "servings_GrandUntouched",
    "shower_VFX_Default", "shower_VFX_Cold", "StackHeight_", "Channel_Off", "TVChannel_", "object_TV_", "TheKnack_",
    "Trash_Amount_Default", "Trash_Consumable_", "Trash_Rummagable_", "Trashcan_Capacity_Empty",
    "Trashcan_Capacity_Medium", "Trashcan_Outdoor_Upright", "Upgrade_", "inventoryBool_", "roomType_",
    "statevalue_Pets_", "utilities_", "videoGameConsole_",
    # Proba 2026-11-26 (kuvanje: posuda sa sastojcima, daska, cinija; svezi tanjiri) - nije bilo u izvestaju.
    "ContentsVisible_", "LiveDragToFridge_", "experimentalCookingFX_", "FireState_Burn_Incinerate_NoAsh_Not_Burning",
    "FireState_Burn_Incinerate_Burning", "FireState_Burn_Material_Change_Burning",
)

# Blokirano sa razlogom: (delovi imena radnje, malim slovima i bez razmaka; razlog). Iz izvestaja sa LUMI test:
# igra drzi ove radnje na svakom predmetu, a za tinejdzera i odraslog u kuci ne vaze ili kvare kucu.
BLOCKED_PARTS: tuple[tuple[tuple[str, ...], str], ...] = (
    (("unlock", "locking", "lockfor"), "podesavanje zakljucavanja, ne igra"),
    (("ghost",), "radnja duha - Sim nije duh"),
    (("toddler", "infant", "caregiver", "babybirth", "deliverbaby", "sciencebaby", "pregnancy", "snugle", "carrypickup"),
     "za bebe, malu decu ili trudnocu - u kuci su tinejdzer i odrasli"),
    (("wedding", "bride"), "vencanje - van obima"),
    (("sabotage", "clogdrain", "kickover", "salvage"), "kvari sopstvenu kucu"),
    (("mailman", "servicenpc", "scenarios", "r4event", "careerproxy", "travelgroup", "ensembleinteractions",
      "aggregatesigohome", "playerringdoorbell", "setfrontdoor", "shoeremovalsign", "completeddisplay", "flushbroken",
      "getoutself"), "radnja igre ili drugih Simova, ne igraca"),
    (("vehiclebike", "bonfire", "hottub", "pool", "lunarcycle", "moonbathe", "styleinfluencer", "meltmaster",
      "tragicclown", "nude", "splash"), "van kuce, drugi paket ili osobina koju Sim nema"),
)
BLOCKED: tuple[tuple[Callable[[dict], bool], str], ...] = tuple(
    ((lambda option, parts=parts: any(part in option.get("action", "").lower().replace(" ", "").replace("-", "")
                                      for part in parts)), reason)
    for parts, reason in BLOCKED_PARTS)
DEBUG_REASON = "radnja za programere"

# Sire porodice radnji za izvestaj (posle unosa kataloga i potreba). Puni se iz izvestaja.
AREA_WORDS: tuple[tuple[str, frozenset[str]], ...] = (
    ("skola", frozenset({"homework", "school"})),
    ("vestine", frozenset({"practice", "train", "workout", "study", "research", "write", "paint", "program",
                           "exercise", "jog", "mentor", "skill", "tinker", "upgrade", "upgrades", "mirror", "analyze",
                           "garnish", "flavorize", "license", "song", "crafting", "knitting", "knack"})),
    ("kuca", frozenset({"clean", "cleanup", "repair", "mop", "trash", "unclog", "examine", "lights", "light",
                        "dish", "dishes", "replace", "pickup", "mail", "hire", "caterer", "spray"})),
    ("potrebe", frozenset({"brush", "teeth", "wash", "flush", "puke", "wake", "drink", "juice", "relax", "sit",
                           "seating", "cake", "cook"})),
    ("zabava", frozenset({"undercovers", "cry", "hide", "daydream", "stargazing", "channel", "surf", "monster",
                          "rummage", "telepathy"})),
)


def situation(key: str) -> Situation:
    return next(s for s in CATALOG if s.key == key)


def blocked_reason(option: dict, text: str | None = None) -> str | None:
    """Razlog zasto radnja nikad ne ide LUMI-ju, ili None. text: tekst IMENA RADNJE iz igre (ne opis)."""
    if text and "DEBUG" in text.upper():
        return DEBUG_REASON
    for test, reason in BLOCKED:
        if test(option):
            return reason
    return None


def area_of(option: dict) -> str:
    """Oblast za izvestaj pokrivenosti, ili 'nepoznato'."""
    if blocked_reason(option, option.get("text")) is not None:
        return "blokirano"
    if option.get("source") == "phone":
        return "telefon"
    if option.get("target") == "other" or (option.get("obj_type") == "sim" and option.get("target") != "self"):
        return "druzenje"
    for entry in CATALOG:
        if entry.solves is not None and entry.solves(option):
            return entry.area
        if entry.obj_types and any(str(option.get("obj_type", "")).startswith(p) for p in entry.obj_types):
            return entry.area
    found = words(option.get("action", ""))
    for area, family in AREA_WORDS:
        if found & family:
            return area
    return UNKNOWN_AREA


def _starts(value: str, prefixes: tuple[str, ...]) -> bool:
    """Prefiks iz igre (bez obzira na velika slova); '$' na kraju znaci tacno to ime."""
    low = value.lower()
    for prefix in prefixes:
        want = prefix.lower()
        if want.endswith("$"):
            if low == want[:-1]:
                return True
        elif low.startswith(want):
            return True
    return False


def is_quiet(value: str) -> bool:
    return _starts(value, QUIET_STATES)


def situation_for_state(value: str) -> Situation | None:
    return next((s for s in CATALOG if s.states and _starts(value, s.states)), None)


def findings(state: dict) -> list[Finding]:
    """Predmeti u neobicnom stanju iz state['house']: poznata situacija ili None (rezerva)."""
    found = []
    for row in state.get("house") or []:
        thing = str(row.get("id", ""))
        for value in row.get("states") or []:
            if is_quiet(value):
                continue
            found.append(Finding(thing, str(row.get("object", "")), value, situation_for_state(value),
                                 str(row.get("obj_type") or row.get("object", ""))))
    return found


def options_on(thing: str, options: list[dict]) -> list[dict]:
    """Radnje na predmetu (id radnje je 'predmet:radnja[:stavka]')."""
    return [o for o in options if str(o.get("id", "")).split(":")[0] == thing]



# ---------------------------------------------------------------- opasno, ali nikad bez izlaza

# Popravka elektronike je opasna (struja) dok vestina nije dovoljna. Procena (spec korak B, tacka 5).
SAFE_REPAIR_HANDINESS = 4


def safe_exits(options: list[dict], skills: dict | None) -> tuple[list[dict], list[str]]:
    """(spisak bez opasnog, imena pokvarenih predmeta bez ijednog izlaza).

    Izlazi redom: majstor na predmetu, zamena, pa bezbedna popravka (Handiness >= SAFE_REPAIR_HANDINESS) - samo
    za predmet koji nema ni majstora ni zamenu. Pokvarena hrana se nikad ne vraca.
    """
    handiness = int((skills or {}).get("Handiness", 0))
    risky_fixes = [o for o in options if is_risky(o) and is_fixing(o) and not is_spoiled_meal(o)]
    restored: list[dict] = []
    stuck: list[str] = []
    for thing in dict.fromkeys(str(o.get("id", "")).split(":")[0] for o in risky_fixes):
        on_thing = options_on(thing, options)
        if any(is_fixing(o) and not is_risky(o) for o in on_thing):
            continue        # majstor ili zamena postoje
        mine = [o for o in risky_fixes if o in on_thing]
        if handiness >= SAFE_REPAIR_HANDINESS:
            restored += mine
        else:
            name = _thing_name(mine[0].get("object"))
            if name not in stuck:
                stuck.append(name)
    shown = [o for o in options if not is_risky(o) or o in restored]
    return shown, stuck


NO_EXIT_NOTE = "The {thing} is broken and there is no safe way to fix it right now; leave it for later."
