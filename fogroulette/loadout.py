"""Fog Roulette - The gamemode "Loadout Randomizer": a character with four perks and two add-ons.

WHAT THIS FILE IS FOR
Roll All picks a whole loadout; Roll Character, Roll Add-Ons and Roll Perks only that part of it. The
character is the big portrait, the perks are the four small cards
below it, the add-ons the two cards next to it. Won! and Lost! count for the character as in Roulette,
with Lives, Completion Progress and (Matchpoint Required) several wins per character.

THREE SLOTS, THREE LISTS
SLOTS says which resource types each slot takes at first; Settings can change it. Every slot has a
list of its own (self.slot_lists). The grid shows the list of one of them, self.focus: a click on a
card of the loadout changes it (set_focus). The list menu, Excluded, the search and the card menu then
all work on that list. The progress, the Statistics and "who is in play" always belong to the list of
the character slot; that is what list_id and playing (gamemodes.py) are for.

WHAT CAN BE PICKED (choices, fits)
The character is rolled first, then the small cards. An add-on has to belong to that character
(assign.py), unless Add-Ons by Character is off (addon_tags): then every add-on can come. A perk has to
belong to it or to nobody. Not what is excluded, not the same one more often than allowed
(perk_copies, addon_copies), and with No Perk / Add-On Repetition nothing that has won in this run
already. That setting has three states (no_perk_repeat, no_addon_repeat; the crossed out R and the
dice on the portrait): 0 off; 1 what won is used up; 2 Reroll Allowed: only once its character is
completed, so with Matchpoint Required it can come again until then (without, 2 works like 1);
3 Per Character: once for every character, so others can still get it. With Losses Use Them Up
(losses_deplete, on at first) a loss counts there like a win.
A place for which nothing is left stays empty.

THE STATE OF A LOADOUT (self.loadouts[list id], saved in state.json with the settings)
    perks, addons  the ids in the places, None = empty. (The character is the progress's "current".)
    locks          the keys of locked places: "main", "perks0" ... "addons1"
    rolled         the parts that were rolled for this loadout: "main", "perks", "addons". Rolling
                   one of them again is a reroll; the first time it is not.
    rerolls        how many were used for this loadout
    played         a match was played with it: the next roll begins a new loadout. After Roll Perks,
                   for example, the add-ons stay if they can still be picked, else their places are empty.
    wins, lost     [[character, [perks and add-ons]], ...]: what won and what lost in this run

MAIN PARTS
1. Settings. 2. Slots, lists and what is in play. 3. The state above. 4. Rolling. 5. Matches: what
happens to it with Won!, Lost!, Undo and Reset. 6. What the portrait shows and its clicks.
"""
import random
import tkinter as tk

from .config import ALL_LISTS, HINT_TEXT
from .roulette import Roulette
from .theme import BG, hue_colors, px
from .widgets import RoundButton

PLACES = {"perks": 4, "addons": 2}          # the small cards of each slot
PARTS = ("main", *PLACES)                   # what can be rolled for itself; Roll All: all of them
REPEATS = [(0, "Off"), (1, "On"), (2, "Reroll Allowed"), (3, "Per Character")]
COPIES = [(1, "Off"), (2, "Double"), (3, "Triple"), (4, "Quadruple")]


class Loadout(Roulette):
    """The gamemode Loadout Randomizer."""
    key, name = "loadout", "Loadout Randomizer"
    SLOTS = [("main", "Character", ("characters",)), ("perks", "Perks", ("perks",)),
             ("addons", "Add-Ons", ("addons",))]
    MIN_HEIGHT = 920
    SWITCHES = ("match_required", "losses_cost_wins", "completion_required", "limit_rerolls")   # all off at first
    REPEAT = {"perks": "no_perk_repeat", "addons": "no_addon_repeat"}   # 0 to 3, see the top
    NUMBERS = {"match_wins": 3, "max_rerolls": 3, "perk_copies": 1, "addon_copies": 1}

    def __init__(self, app):
        """Sets the default settings; load_settings replaces them with the saved ones."""
        super().__init__(app)
        for attr in self.SWITCHES:
            setattr(self, attr, False)
        for attr, value in self.NUMBERS.items():
            setattr(self, attr, value)
        self.no_perk_repeat = self.no_addon_repeat = 0
        self.addon_tags = True               # only add-ons with the tag of the character
        self.losses_deplete = True           # Per Character: a loss uses things up like a win
        self.rolling_parts = ()              # while rolling: which button was pressed
        self.focus = "main"                  # the slot whose list the grid shows
        self.slot_lists = {}                 # slot -> list id
        self.loadouts = {}                   # list id -> its loadout (see the top of the file)
        self.rolled = None                   # while rolling: what the small cards show

    # ---------- 1. Settings ----------
    def load_settings(self, data):
        """Takes over the saved settings (state.json: "gamemodes" > "loadout")."""
        super().load_settings(data)
        self.picking, self.pick_and_roll = "roll", False
        for attr in self.SWITCHES:
            setattr(self, attr, bool(data.get(attr, False)))
        for attr, first in self.NUMBERS.items():
            value = data.get(attr)
            most = {"perk_copies": 4, "addon_copies": 2}.get(attr, 99)
            good = isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= most
            setattr(self, attr, value if good else first)
        self.addon_tags = bool(data.get("addon_tags", True))
        self.losses_deplete = bool(data.get("losses_deplete", True))
        for attr in self.REPEAT.values():            # (True in 0.2.10, which only knew on and off)
            value = data.get(attr)
            setattr(self, attr, int(value) if isinstance(value, int) and 0 <= value <= 3 else 0)
        self.focus = "main"
        lists = data.get("slot_lists") if isinstance(data.get("slot_lists"), dict) else {}
        self.slot_lists = {s: lid for s, lid in lists.items() if isinstance(lid, str)}
        saved = data.get("loadouts") if isinstance(data.get("loadouts"), dict) else {}
        self.loadouts = {lid: self.checked(d) for lid, d in saved.items() if isinstance(d, dict)}

    def settings_data(self):
        """The settings, the lists of the slots and the loadouts as plain data for state.json."""
        return {**super().settings_data(), **{a: getattr(self, a) for a in (*self.SWITCHES, *self.NUMBERS,
                                                                            *self.REPEAT.values(), "addon_tags",
                                                                            "losses_deplete")},
                "slot_lists": dict(self.slot_lists),
                "loadouts": {lid: {**d, "perks": list(d["perks"]), "addons": list(d["addons"]),
                                   "locks": sorted(d["locks"]), "rolled": sorted(d["rolled"]),
                                   **{k: [[c, list(i)] for c, i in d[k]] for k in ("wins", "lost")}}
                             for lid, d in self.loadouts.items() if lid in self.app.lists}}

    def setting_cards(self):
        """The cards in Settings > Gameplay."""
        return [
            {"title": "Limited Rerolls", "switch": ("limit_rerolls", lambda on: self.set_option("limit_rerolls", on)),
             "number": ("Rerolls per Loadout", "max_rerolls", lambda n: self.change_number("max_rerolls", n)),
             "text": "How often you can reroll before you have to play, whichever button you use. The first "
                     "roll of each part is free. Won! or Lost! gives all rerolls back. Locked cards never "
                     "change."},
            {"title": "Same Perk More Than Once", "choice": (
                "perk_copies", COPIES, lambda n: self.set_option("perk_copies", n)),
             "text": "How often one perk can be in a loadout. Off: every perk only once."},
            {"title": "Same Add-On More Than Once", "choice": (
                "addon_copies", COPIES[:2], lambda n: self.set_option("addon_copies", n)),
             "text": "The same for add-ons."},
            {"title": "No Perk Repetition", "choice": (
                "no_perk_repeat", REPEATS, lambda n: self.set_option("no_perk_repeat", n)),
             "text": "On: perks you won with are not picked again until you press Reset. Reroll Allowed, for "
                     "Matchpoint Required: they can come again until the character is completed. "
                     "Per Character: a character never gets a perk again that it has played with, but others "
                     "can. ("
                     "Shortcut: the crossed out R above the heart and the trophy.)"},
            {"title": "No Add-On Repetition", "choice": (
                "no_addon_repeat", REPEATS, lambda n: self.set_option("no_addon_repeat", n)),
             "text": "The same for add-ons. (Shortcut: the crossed out R next to them.)"},
            {"title": "Losses Use Them Up", "switch": (
                "losses_deplete", lambda on: self.set_option("losses_deplete", on)),
             "text": "For Per Character: Lost! uses up the perks and add-ons of the character as well, so "
                     "every match brings new ones. Off: only Won! does."},
            {"title": "Add-Ons by Character", "switch": ("addon_tags", self.set_addon_tags),
             "text": "On: only add-ons with the tag of the rolled character are picked. Off: every add-on "
                     "can be picked for every character."},
            {"title": "Matchpoint Required", "switch": (
                "match_required", lambda on: self.set_option("match_required", on)),
             "number": ("Wins per Character", "match_wins", lambda n: self.change_number("match_wins", n)),
             "text": "A character needs several wins to be completed. (Shortcut: the ball on the portrait. "
                     "Off, on, and on with Losses Cost Wins.)"},
            {"title": "Losses Cost Wins", "switch": (
                "losses_cost_wins", lambda on: self.set_option("losses_cost_wins", on)),
             "text": "With Matchpoint Required: Lost! takes one win away from the character. At 0 wins, it "
                     "costs a life instead, if Lives are on."},
            {"title": "Completion Required", "switch": ("completion_required", self.set_completion_required),
             "text": "The character stays until it is completed; a reroll only changes the perks and add-ons. "
                     "(Shortcut: the padlock in the lower left corner of the portrait.)"},
            self.lives_card(),
            {"title": "Completion Progress", "switch": ("completion_enabled", self.set_completion_enabled),
             "text": "Track which characters you have completed: Won! also ticks the character off, and it is "
                     "not rolled again. (Shortcut: the trophy on the portrait.)"}]

    def build_buttons(self, parent):
        """Four rows: Roll All and Roll Character, Roll Add-Ons and Roll Perks, Won! and Lost!, and Reset
        over the whole width. A little lower than in the other gamemodes, because there are more."""
        btns = tk.Frame(parent, bg=BG)
        btns.pack(fill="x", pady=(px(14), 0))
        for i in range(2):
            btns.columnconfigure(i, weight=1, uniform="col")
        gap = px(4)

        def button(text, command, kind, row, column, span=1):
            """One button in the grid; half the gap to the next one is on each side."""
            made = RoundButton(btns, text, command, kind, height=px(42))
            made.grid(row=row, column=column, columnspan=span, sticky="nsew", pady=(gap if row else 0, gap if row < 3 else 0),
                      padx=(gap if column else 0, 0 if column or span == 2 else gap))
            return made
        self.roll_button = button("Roll All", self.press_roll, "primary", 0, 0)
        self.part_buttons = {
            part: (button(text, lambda p=part: self.roll_parts((p,)), "neutral", row, column), text)
            for part, text, row, column in (("main", "Roll Character", 0, 1), ("addons", "Roll Add-Ons", 1, 0),
                                            ("perks", "Roll Perks", 1, 1))}
        self.complete_button = button("Won!", self.complete_action, "success", 2, 0)
        self.lost_button = button("Lost!", self.lose_life, "lost", 2, 1)
        self.reset_button = button("Reset", self.reset_progress, "danger", 3, 0, 2)

    def update_buttons(self, busy):
        """As in Roulette, and the buttons for one part. The one that was pressed says "Rolling..."."""
        super().update_buttons(busy)
        if busy and self.rolling_parts != PARTS:
            self.roll_button.set_text("Roll All")
        for part, (button, text) in self.part_buttons.items():
            button.set_text("Rolling..." if busy and self.rolling_parts == (part,) else text)
            button.set_enabled(not busy and self.can_roll((part,)))

    def setting_matters(self, attr):
        """Dims what another setting switches off."""
        needs = {"max_rerolls": self.limit_rerolls, "match_wins": self.match_required,
                 "losses_cost_wins": self.match_required,
                 "losses_deplete": 3 in (self.no_perk_repeat, self.no_addon_repeat)}
        return super().setting_matters(attr) and needs.get(attr, True)

    def set_option(self, attr, value):
        """Changes one setting, saves and redraws."""
        setattr(self, attr, value)
        self.app.save_state()
        self.app.refresh_all()
        self.app.update_mode_cards()

    def set_addon_tags(self, on):
        """Add-Ons by Character: switched on again, add-ons of others leave the present loadout."""
        self.addon_tags = bool(on)
        self.resources_changed()
        self.set_option("addon_tags", self.addon_tags)

    def change_number(self, attr, delta):
        """The + and - buttons of a number in Settings; 1 to 99."""
        self.set_option(attr, max(1, min(99, getattr(self, attr) + delta)))

    @property
    def wins_needed(self):
        """Wins that complete a character; 0 while one is enough."""
        return self.match_wins if self.match_required else 0

    @property
    def tracks(self):
        """Do wins count? With several wins per character always, else with Completion Progress."""
        return self.completion_enabled or self.match_required

    # ---------- 2. Slots, lists and what is in play ----------
    def types(self, slot=None):
        """The resource types of a slot; None: of the one in the grid."""
        return super().types(slot or self.focus)

    def slot_list(self, slot):
        """The id of the list of a slot. When it is gone or does not fit any more: the All list of
        the slot's type."""
        lid = self.slot_lists.get(slot)
        if lid in self.app.lists and self.app.list_usable(lid, self.types(slot)):
            return lid
        kinds = self.types(slot)
        return next(lid for lid, (kind, _name) in ALL_LISTS.items() if kind in kinds)

    @property
    def list_id(self):
        """The list of the character slot: the progress belongs to it."""
        return self.app.active_list if self.focus == "main" else self.slot_list("main")

    @property
    def playing(self):
        """The characters in play, whatever the grid shows."""
        if self.focus == "main":
            return self.app.characters
        return self.app.play_pool(self.list_id, self.types("main"))

    def list_opened(self, lid):
        """The list in the grid is the one of the slot in focus."""
        self.slot_lists[self.focus] = lid

    def entered(self):
        """Begins with the characters; the list that was open becomes theirs."""
        self.focus = "main"

    def set_focus(self, slot):
        """Shows the list of this slot in the grid."""
        app = self.app
        if app.rolling or slot == self.focus:
            return
        main = self.list_id
        self.focus = slot
        self.slot_lists["main"] = main
        app.active_list = self.slot_list(slot)
        app.clear_search()
        app.rebuild_active()
        app.shown = self.current
        app.save_state()
        app.refresh_all()
        app.grid_canvas.yview_moveto(0)
        app.update_loading_hint()
        app.refresh_archive_window()
        app.refresh_lists_card()
        app.sound.play("select")

    def used(self, slot, character):
        """What can't be picked again for this slot with this character, because it has won in this
        run. With Reroll Allowed only what won with characters that are completed, with Per Character
        only what won (or, with Losses Use Them Up, lost) with this one."""
        state = getattr(self, self.REPEAT[slot])
        if not state:
            return set()
        if state == 3:
            played = self.data()["wins"] + (self.data()["lost"] if self.losses_deplete else [])
            return {i for char, items in played if char == character for i in items}
        every = state == 1 or not self.match_required
        return {i for char, items in self.data()["wins"] if every or char in self.completed for i in items}

    def is_done(self, name):
        """A completed character; also a perk or add-on that is used up, so its card is ticked."""
        if self.focus != "main" and name in self.app.characters:
            return name in self.used(self.focus, self.current)
        return super().is_done(name)

    def fits(self, slot, resource, character):
        """May this resource be in the slot with this character? An add-on has to have its tag
        (or can be any, with Add-Ons by Character off); a perk only must not belong to another one."""
        app = self.app
        if slot == "addons" and not self.addon_tags:
            return True
        return app.belongs_to(resource, character) and (slot != "addons" or bool(app.owners.get(resource)))

    def nothing_fits(self, slot):
        """Is there no add-on in play for the character on the portrait? Its places say so then."""
        app, pool = self.app, self.app.play_pool(self.slot_list(slot), self.types(slot))
        return slot == "addons" and not app.rolling and self.current is not None and not any(
            self.fits(slot, c, self.current) for c in pool)

    def choices(self, slot, character):
        """What can be picked for a place of this slot with this character."""
        used = self.used(slot, character)
        return [c for c in self.app.play_pool(self.slot_list(slot), self.types(slot))
                if c not in used and self.fits(slot, c, character)]

    def resources_changed(self):
        """Takes out what is not in play any more or belongs to another character."""
        if self.app.rolling:
            return
        data = self.data()
        for slot in PLACES:
            ids = set(self.app.play_pool(self.slot_list(slot), self.types(slot)))
            for i, now in enumerate(data[slot]):
                if now is not None and (now not in ids or not self.fits(slot, now, self.current)):
                    data[slot][i] = None
                    data["locks"].discard(f"{slot}{i}")
        if self.current is None:
            data["locks"].discard("main")

    # ---------- 3. The state of a loadout ----------
    @staticmethod
    def checked(saved):
        """A loadout made from saved data, whatever state it is in."""
        def ids(value, n):
            """n ids or None."""
            value = value if isinstance(value, list) else []
            return ([v if isinstance(v, str) else None for v in value] + [None] * n)[:n]
        keys = {"main"} | {f"{s}{i}" for s, n in PLACES.items() for i in range(n)}
        locks = saved.get("locks") if isinstance(saved.get("locks"), list) else []
        rolled = saved.get("rolled") if isinstance(saved.get("rolled"), list) else PARTS

        def matches(value):
            """The good entries of wins or lost."""
            return [[w[0], [i for i in w[1] if isinstance(i, str)]] for w in (value if isinstance(value, list) else [])
                    if isinstance(w, list) and len(w) == 2 and isinstance(w[0], str) and isinstance(w[1], list)]
        used = saved.get("rerolls")
        return {**{s: ids(saved.get(s), n) for s, n in PLACES.items()},
                "locks": {k for k in locks if isinstance(k, str) and k in keys},
                "rerolls": used if isinstance(used, int) and used > 0 else 0,
                "played": bool(saved.get("played", False)),
                "rolled": {p for p in PARTS if p in rolled},
                "wins": matches(saved.get("wins")), "lost": matches(saved.get("lost"))}

    def data(self, lid=None):
        """The loadout of a list (None = the one that is played)."""
        lid = lid or self.list_id
        if lid not in self.loadouts:
            self.loadouts[lid] = self.checked({})
        return self.loadouts[lid]

    def swap_resource(self, old, new):
        """Id old is new now (None: gone)."""
        for data in self.loadouts.values():
            for slot in PLACES:
                data[slot] = [new if i == old else i for i in data[slot]]
            for key in ("wins", "lost"):
                data[key] = [[new if c == old else c, [new if i == old else i for i in items if new or i != old]]
                             for c, items in data[key] if new or c != old]

    # ---------- 4. Rolling ----------
    def is_reroll(self, parts=PARTS):
        """Would rolling these parts change something that was rolled for a loadout that was not
        played yet?"""
        data = self.data()
        return self.current is not None and not data["played"] and any(p in data["rolled"] for p in parts)

    def rerolls_left(self):
        """How many rerolls this loadout has left; None when they are not limited."""
        return max(0, self.max_rerolls - self.data()["rerolls"]) if self.limit_rerolls else None

    def character_stays(self):
        """Is the character kept: by its lock or by Completion Required? Never a completed one."""
        return self.current in self.playing and not self.is_done(self.current) and (
            "main" in self.data()["locks"] or self.kept())

    def can_roll(self, parts=PARTS):
        """Is there a card in these parts that may change, and a reroll left? Perks and add-ons alone
        need a character that is not completed, and Roll Character another one to change to."""
        if not self.playing or (self.is_reroll(parts) and self.rerolls_left() == 0):
            return False
        locks, stays = self.data()["locks"], self.character_stays()
        if parts == ("main",):
            return not stays and any(c != self.current and not self.is_open_done(c) for c in self.playing)
        slots = [s for s in PLACES if s in parts
                 and any(f"{s}{i}" not in locks for i in range(PLACES[s]))]
        if "main" in parts:
            return not stays or bool(slots)
        return self.current in self.playing and not self.is_open_done(self.current) and any(
            self.choices(s, self.current) for s in slots)

    def roll_text(self):
        """The text of the Roll All button, with the rerolls that are left."""
        if not self.is_reroll():
            return "Roll All"
        left = self.rerolls_left()
        return "Reroll All" if left is None else f"Reroll All ({left})"

    def draw(self, character, parts=PARTS):
        """Picks the perks and add-ons for a character: {slot: [ids or None]}. Locked places keep
        theirs as long as it still fits. Where possible a place gets another one than before.

        A slot that is not in parts keeps what can still be picked for the character. Only the add-ons
        go with another character, unless every add-on fits everyone (Add-Ons by Character off)."""
        data, out = self.data(), {}
        for slot, n in PLACES.items():
            can = self.choices(slot, character)
            if slot not in parts:
                gone = slot == "addons" and self.addon_tags and character != self.current
                out[slot] = [now if now in can and (not gone or f"{slot}{i}" in data["locks"]) else None
                             for i, now in enumerate(data[slot])]
                continue
            most = self.perk_copies if slot == "perks" else self.addon_copies
            row = [data[slot][i] if f"{slot}{i}" in data["locks"] and data[slot][i] in can else None
                   for i in range(n)]
            for i in range(n):
                if row[i] is None:
                    left = [c for c in can if row.count(c) < most]
                    fresh = [c for c in left if c not in data[slot]]
                    row[i] = random.choice(fresh or left) if left else None
            out[slot] = row
        return out

    def press_roll(self):
        """The Roll All button and the Space key."""
        self.roll_parts(PARTS)

    def roll_parts(self, parts):
        """The four Roll buttons: picks the character, then the perks and add-ons for it, and plays the
        animation in the same order. parts: which of them (PARTS)."""
        app = self.app
        if app.rolling or not self.can_roll(parts):
            return
        data, stays = self.data(), "main" not in parts or self.character_stays()
        final, sequence = self.current, []
        if not stays:
            open_chars = [c for c in self.playing if not self.is_open_done(c)]
            if not open_chars:
                app.ask("All Done", "Every character is completed!\nUse Reset to start over.")
                return
            final = random.choice([c for c in open_chars if c != self.current] or open_chars)
            sequence = open_chars
        app.clear_search()
        again = self.is_reroll(parts)
        picks = self.draw(final, parts)
        fixed = {f"{s}{i}" for s, n in PLACES.items() for i in range(n) if s not in parts
                 or (f"{s}{i}" in data["locks"] and picks[s][i] == data[s][i] and picks[s][i])}
        pools = {s: self.choices(s, final) for s in PLACES}
        app.rolling, self.rolling_parts = True, parts
        app.set_hover(None)
        # The small cards are empty until the character is known, but for those that stay.
        self.rolled = {s: [picks[s][i] if f"{s}{i}" in fixed else None for i in range(n)]
                       for s, n in PLACES.items()}
        app.update_buttons()

        def land():
            """The end of the roll, when everything that was rolled has stopped."""
            self.land(final, bool(sequence), picks, again, parts)

        def small_cards():
            """The second part, once the character is there."""
            if parts == ("main",):
                land()
            else:
                self.tick_cards(0, 16, final, picks, pools, fixed, land)
        if sequence:
            self.tick(0, random.randint(20, 26), final, sequence, small_cards)
        else:
            small_cards()

    def is_open_done(self, name):
        """Is this character completed? (is_done also answers for the perks in the grid.)"""
        return self.tracks and name in self.completed

    def tick(self, i, steps, final, sequence, then):
        """One step of the first part of a roll, like roll_tick in game.py: the character flips
        through sequence. then: called when it has landed on final."""
        app, last = self.app, i >= steps - 1
        others = [c for c in sequence if c != app.shown] or sequence
        self.show_step(i, final if last else random.choice(others), int(11 * i / (steps - 1)))
        if not last:
            app.after(int(40 + 330 * (i / (steps - 1)) ** 2), lambda: self.tick(i + 1, steps, final, sequence, then))
        else:
            if self.rolling_parts != ("main",):      # (else the sound of the end comes right away)
                app.sound.play("select")
            app.after(330, then)

    def show_step(self, i, name, pitch):
        """Draws one step of a roll with its colour and its sound (pitch: 0 to 11)."""
        app = self.app
        app.shown = name
        app.theme = hue_colors((i * 0.09) % 1.0)
        app.portrait.show(name, "rolling", app.theme)
        app.set_highlight(name)
        app.sound.play("roll_tick", pitch)

    def tick_cards(self, i, steps, final, picks, pools, fixed, then):
        """One step of the second part: the small cards flip and stop one after the other near the
        end, the perks from left to right, then the add-ons. then: called at the end."""
        app, last = self.app, i >= steps - 1
        keys = [key for key in (f"{s}{k}" for s, n in PLACES.items() for k in range(n)) if key not in fixed]
        for s, n in PLACES.items():
            for k in range(n):
                key = f"{s}{k}"
                if key in fixed or i >= steps - len(keys) + keys.index(key):
                    self.rolled[s][k] = picks[s][k]
                elif pools[s]:
                    self.rolled[s][k] = random.choice(pools[s])
        self.show_step(i, final, int(11 * i / (steps - 1)))
        if not last:
            app.after(int(50 + 200 * (i / (steps - 1)) ** 2),
                      lambda: self.tick_cards(i + 1, steps, final, picks, pools, fixed, then))
        else:
            app.after(220, then)

    def land(self, final, rolled_character, picks, again, parts):
        """The roll is over: the loadout is the new one, or these parts of it are."""
        app, data = self.app, self.data()
        new = self.current is None or data["played"]       # the first roll after a match
        app.rolling, self.rolled, self.rolling_parts = False, None, ()
        app.current = app.shown = final
        rolled = set(parts) | (set() if new else data["rolled"])
        data.update(picks, played=False, rerolls=0 if new else data["rerolls"] + int(again),
                    # (What is empty now can be rolled for the first time again.)
                    rolled={p for p in rolled if p == "main" or any(picks[p])})
        data["locks"] = {k for k in data["locks"] if k == "main" or data[k[:-1]][int(k[-1])]}
        if rolled_character:
            data["locks"].discard("main")            # it was for the character before
            if app.roll_history:
                app.log_game("rolled", final)
        app.save_state()
        app.refresh_all(redraw_grid=False)
        app.set_highlight(final)
        app.sound.play("roll_result")
        app.animate("select")

    # ---------- 5. Matches ----------
    def match_played(self, result, name):
        """After Won! or Lost! the next roll is a new loadout. Remembers what it was played with (used
        says what follows from that)."""
        data = self.data()
        data["played"] = True
        data["wins" if result == "won" else "lost"].append([name, [i for s in PLACES for i in data[s] if i]])

    def match_undone(self, result, name):
        """The match does not count any more: the loadout can be played again. name: None for the
        last one, whoever it was."""
        data = self.data()
        data["played"] = False
        matches = data["wins" if result == "won" else "lost"]
        for i in range(len(matches) - 1, -1, -1):
            if name in (None, matches[i][0]):
                del matches[i]
                return

    def loss_takes_win(self, name):
        """With Losses Cost Wins, a loss takes a win as long as the character has one."""
        return bool(self.wins_needed and self.losses_cost_wins and self.progress()["wins"].get(name, 0) > 0)

    def can_reset(self):
        """Also when only perks and add-ons are used up."""
        data = self.data()
        lost = self.losses_deplete and 3 in (self.no_perk_repeat, self.no_addon_repeat) and data["lost"]
        return super().can_reset() or bool(data["wins"] or lost)

    def reset_progress(self):
        """The Reset button: asks first. It also gives back the perks and add-ons that were used up."""
        if self.app.rolling or not self.can_reset():
            return
        if self.app.ask("Reset Progress",
                        f"Set the progress of \u201c{self.play_list['name']}\u201d back to zero?\nThis makes all "
                        "its characters, perks and add-ons available again"
                        + (" and restores its lives." if self.lives_enabled else ".")
                        + self.app.other_games_note(self.progress()),
                        ok="Reset", cancel="Cancel", danger=True):
            self.reset_run()

    def reset_run(self):
        """As in Roulette; the locks are opened, and the next roll is a new loadout."""
        self.data().update(wins=[], lost=[], rerolls=0, played=True, locks=set())
        super().reset_run()

    # ---------- 6. The portrait ----------
    def cards(self):
        """The small cards: {slot: [(id or None, locked, key)]}."""
        data = self.data()
        now = self.rolled or data
        return {s: [(now[s][i], f"{s}{i}" in data["locks"], f"{s}{i}") for i in range(n)]
                for s, n in PLACES.items()}

    def main_locked(self):
        """Is the lock of the character closed?"""
        return "main" in self.data()["locks"]

    def pick_shortcut(self):
        """There is only rolling here, so no shortcut for it."""
        return None

    def shortcuts(self):
        """The trophy and the heart on the right; on the left the ball (or "-1") and the padlock."""
        return [("completion", self.completion_enabled), ("lives", self.lives_enabled),
                ("required", self.completion_required),
                ("cost" if self.match_required and self.losses_cost_wins else "match", self.match_required)]

    def repeat_shortcut(self, slot):
        """The repetition button of the perks or add-ons, (kind, picture, on): a crossed out R, or the
        dice for Reroll Allowed, which only matters with Matchpoint Required, or "1x" for Per Character
        (chosen in Settings; a click switches it off)."""
        state = getattr(self, self.REPEAT[slot])
        if state == 3:
            return f"repeat:{slot}", "once", True
        return f"repeat:{slot}", "reroll" if state == 2 and self.match_required else "norepeat", bool(state)

    def toggle_shortcut(self, kind):
        """A click on the portrait. "focus:<slot>": show its list; "lock:<place>": its little lock;
        "repeat:<slot>": Off, No Repetition, Reroll Allowed (with Matchpoint Required); else a shortcut."""
        if self.app.rolling:
            return
        what, _, key = kind.partition(":")
        if what == "focus":
            self.set_focus(key)
        elif what == "repeat":
            attr = self.REPEAT[key]
            state = {0: 1, 1: 2}.get(getattr(self, attr), 0)
            if state == 2 and not self.match_required:
                state = 0
            self.set_option(attr, state)
            self.app.sound.play(("repeat_free", "repeat_none", "repeat_reroll")[state])
        elif what == "lock":
            data = self.data()
            locks = data["locks"]
            if (self.current if key == "main" else data[key[:-1]][int(key[-1])]) is None:
                return                               # nothing there to lock
            locks.symmetric_difference_update({key})
            self.app.save_state()
            self.app.update_buttons()
            self.app.portrait.redraw()
            self.app.sound.play("lock_on" if key in locks else "lock_off")
        elif kind == "required":
            self.set_completion_required(not self.completion_required)
            self.app.sound.play("lock_on" if self.completion_required else "lock_off")
        elif kind in ("match", "cost"):              # off, on, on with Losses Cost Wins, off
            if not self.match_required:
                sound, self.match_required, self.losses_cost_wins = "match_on", True, False
            elif not self.losses_cost_wins:
                sound, self.losses_cost_wins = "cost_on", True
            else:
                sound, self.match_required, self.losses_cost_wins = "match_off", False, False
            self.set_option("match_required", self.match_required)
            self.app.sound.play(sound)
        else:
            super().toggle_shortcut(kind)

    def wins_bar(self, name):
        """The small bar with the wins, with Matchpoint Required."""
        return (self.shown_wins(name), self.wins_needed) if self.wins_needed else None

    def empty_text(self):
        """While there is no loadout yet."""
        return "Press Roll to get a loadout"

    def hint_text(self):
        """The tip above the grid: whose list it is."""
        name = {key: name for key, name, _types in self.SLOTS}[self.focus]
        return f"Shown: {name}  \u00b7  " + HINT_TEXT.split("  \u00b7  ")[-1]
