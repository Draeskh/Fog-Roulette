r"""Fog Roulette - How the next character is chosen: rolling, in order, or freely.

WHAT THIS FILE IS FOR
Every gamemode has a setting Choosing Characters with three ways (PICKS):
- "roll" (dice): Roll picks a character at random. Cards cannot be clicked to select another
  character, unless Free Picking While Rolling is on.
- "order" (crossed out dice): no rolling. You begin with the first character of the list, and when
  it is completed the app goes on to the next one by itself. The order is that of the grid:
  the numbers 1, 2, 3 ... on the cards. Sorting the grid another way (three-dots menu) changes
  both, so you can play by name, in reverse order, and so on.
- "free" (arrow): no rolling, you click the character you want to play.
The round button in the lower left corner of the portrait goes from one to the next.

A completed card can be clicked too, so its win can be taken back.

THE PADLOCK (Completion Required, only in Matchpoint and Checkpoint Roulette)
kept(): it keeps the selected character until that one is completed: no roll and no Next.
held(): the cards are locked as well. That begins with the first match of a run, so until then
another character can still be clicked, if cards can be clicked at all.

This file holds one class, Picking, between Gamemode (gamemodes.py) and Roulette (roulette.py).
All gamemodes inherit from it; some add rules of their own, for example the padlock.

HOW "IN ORDER" WORKS
order_target() is the character to begin with: the first one that is not completed. It is
selected (follow_order) when In Order is switched on, when the grid is sorted another way, after
Reset, and when nobody open is selected (opened).
order_next() is the one after the selected one. go_on() selects it after a win, once the animation
is over. The Roll button reads "Next" and goes there at any time, so a character can be skipped;
after the last one it begins again with those that are still open. Only the padlock (Completion
Required, in the gamemodes that have it) blocks Next until the character is completed.
"""
from .config import HINT_TEXT
from .gamemodes import Gamemode

PICKS = [("roll", "Rolling"), ("order", "In Order"), ("free", "Free Picking")]    # key, name


class Picking(Gamemode):
    """A gamemode in which characters are rolled, played in order or picked freely."""

    def __init__(self, app):
        """Sets the default settings; load_picking replaces them with the saved ones."""
        super().__init__(app)
        self.picking = "roll"               # setting: a key of PICKS
        self.pick_and_roll = False          # setting: cards can be clicked while rolling is on
        self.go_on_job = None               # the after() id of a planned go_on
        self.came_after = None              # (list id, character that won, the one after it)
        self.completion_required = False    # setting: the padlock (not every gamemode has it)

    # ---------- Settings ----------
    def load_picking(self, data):
        """Takes over the two settings from the gamemode's saved ones (load_settings)."""
        self.picking = data["picking"] if data.get("picking") in dict(PICKS) else "roll"
        self.pick_and_roll = bool(data.get("pick_and_roll", False))

    def picking_data(self):
        """The two settings as plain data (settings_data)."""
        return {"picking": self.picking, "pick_and_roll": self.pick_and_roll}

    def picking_cards(self):
        """Their cards in Settings > Gameplay."""
        return [
            {"title": "Choosing Characters", "choice": ("picking", PICKS, self.set_picking),
             "text": "Rolling: the Roll button picks a random character. In Order: you begin with the "
                     "first character of the grid, and the next one is selected for you when it is "
                     "completed; Next skips one. Sort the grid to change the order. Free "
                     "Picking: you click the character you want. (Shortcut: the button in the lower "
                     "left corner of the portrait.)"},
            {"title": "Free Picking While Rolling", "switch": ("pick_and_roll", self.set_pick_and_roll),
             "text": "You can roll and also click a card to select a character yourself. While it is "
                     "off, only completed cards can be clicked, to take a win back."}]

    def setting_matters(self, attr):
        """Free Picking While Rolling only matters while characters are rolled."""
        return super().setting_matters(attr) and (attr != "pick_and_roll" or self.picking == "roll")

    def set_picking(self, key):
        """Changes how characters are chosen (Settings or the shortcut). Saves and redraws."""
        self.picking = key
        self.app.save_state()
        self.app.refresh_all()
        self.app.update_mode_cards()
        self.app.update_loading_hint()
        self.follow_order()

    def set_pick_and_roll(self, on):
        """Switches Free Picking While Rolling on or off (Settings)."""
        self.pick_and_roll = bool(on)
        self.app.save_state()
        self.app.update_mode_cards()
        self.app.update_loading_hint()

    def next_picking(self):
        """The shortcut on the portrait: rolling, in order, free, and rolling again."""
        if self.app.rolling:
            return
        keys = [k for k, _name in PICKS]
        key = keys[(keys.index(self.picking) + 1) % len(keys)]
        self.app.sound.play("pick_" + key)
        self.set_picking(key)

    # ---------- What is allowed ----------
    def picks_freely(self):
        """May cards be clicked to select an open character?"""
        return self.picking == "free" or (self.picking == "roll" and self.pick_and_roll)

    def hint_text(self):
        """The tip above the grid; it names clicks only while they select a character."""
        return HINT_TEXT if self.picks_freely() else HINT_TEXT.split("  \u00b7  ")[-1]

    def empty_text(self):
        """What to do while nobody is selected."""
        return {"roll": "Press Roll to pick a character", "order": "Press Next to begin",
                "free": "Click a character to pick it"}[self.picking]

    def pick_shortcut(self):
        """The picture of the shortcut in the lower left corner of the portrait."""
        return "pick_" + self.picking

    def can_roll(self):
        """Only while characters are rolled, and not while the padlock keeps the selected one."""
        return self.picking == "roll" and super().can_roll() and not self.kept()

    def kept(self):
        """Does the padlock keep the selected character, because it is not completed yet?"""
        return (self.completion_required and self.current in self.app.characters
                and not self.is_done(self.current))

    def held(self):
        """Does the padlock lock the cards too? From the first match of the run on."""
        prog = self.progress()
        begun = bool(prog["wins"] or prog["completed"] or prog["lost"]
                     or (prog["run"] and prog["run"]["matches"]))
        return begun and self.kept()

    def set_completion_required(self, on):
        """Switches Completion Required on or off (Settings or the padlock)."""
        self.completion_required = bool(on)
        if on:
            self.cancel_go_on()
        self.app.save_state()
        self.app.update_buttons()
        self.app.update_mode_cards()
        self.app.portrait.redraw()

    def can_select(self, name):
        """The selected character; without the padlock also a completed one, or any one when they
        are picked freely."""
        return name == self.current or (not self.held() and (self.picks_freely() or self.is_done(name)))

    def select_refused(self):
        """Points at the reason, with a rattle: the padlock, or how characters are chosen."""
        self.app.sound.play("locked")
        self.app.portrait.flash_shortcut("required" if self.held() else "pick")

    def roll_text(self):
        """The text of the Roll button."""
        if self.picking == "order":
            return "Next"
        return "Reroll" if self.current and self.picking == "roll" else "Roll"

    def can_press_roll(self):
        """May the Roll button be pressed?"""
        return self.can_go_on() if self.picking == "order" else self.can_roll()

    def press_roll(self):
        """The Roll button and the Space key."""
        if self.picking == "order":
            if self.can_go_on():
                self.follow_order(to=self.order_next())
        else:
            self.app.start_roll()

    # ---------- In order ----------
    def order_target(self):
        """Who begins? The first character that is not completed; None when there is none.
        While wins do not complete characters (Completion Progress off) it is the selected one,
        and also while the padlock holds."""
        if self.held():
            return self.current
        playing = self.app.play_order()
        if not self.tracks:
            return self.current if self.current in playing else next(iter(playing), None)
        return next((c for c in playing if not self.is_done(c)), None)

    def order_next(self):
        """The character after the selected one that is not completed (after the last one the
        search begins again at the first); None when there is no other."""
        if self.came_after is not None:
            # It has just won, which may have moved it to another place (Not Completed First)
            lid, won, after = self.came_after
            if (lid, won) == (self.app.active_list, self.current) and after in self.app.characters \
                    and not self.is_done(after):
                return after
        playing = self.app.play_order()
        if self.current not in playing:
            return self.order_target()
        i = playing.index(self.current) + 1
        return next((c for c in playing[i:] + playing[:i - 1] if not self.is_done(c)), None)

    def can_go_on(self):
        """In order: may Next be pressed? Not while the padlock keeps an open character."""
        return not self.kept() and self.order_next() is not None

    def select(self, name):
        """Another character (or the same one again) is selected: a planned go_on is off."""
        self.cancel_go_on()
        self.came_after = None
        super().select(name)

    def cancel_go_on(self):
        """Forgets a planned go_on, if there is one."""
        if self.go_on_job is not None:
            self.app.after_cancel(self.go_on_job)
            self.go_on_job = None

    def follow_order(self, quiet=False, to=None):
        """In order: selects the character to begin with (or `to`). Does nothing when it is
        selected already. quiet: without sound and animation (at start-up, after Reset)."""
        target = to or self.order_target()
        if self.picking != "order" or self.app.rolling or target in (None, self.current):
            return
        self.app.current = self.app.shown = target
        self.app.save_state()
        self.app.refresh_all(redraw_grid=False)
        self.app.set_highlight(target)
        if not quiet:
            self.app.sound.play("select")
            self.app.animate("select", quick=True)

    def go_on(self, seconds, to=None):
        """In order: goes on in a moment, after an animation of `seconds`: to the next character,
        or to `to`. Called after Won! and after a loss that opened characters again. A character
        that is not completed yet (it needs more wins) stays, unless `to` is given. If the step
        was undone meanwhile, or something else was opened or selected, nothing happens."""
        self.cancel_go_on()
        if self.picking != "order":
            return
        lid, played, now = self.app.active_list, self.current, self.progress()["run"]
        matches = len(now["matches"]) if now else 0

        def step():
            """The moment has come."""
            self.go_on_job = None
            run = self.progress()["run"] if self.is_open(lid) else None
            if (self.is_open(lid) and self.current == played
                    and (len(run["matches"]) if run else 0) == matches):
                target = to
                # (Without the completion progress nothing gets completed: simply the next one.)
                if to is None and (self.is_done(played) or not self.tracks):
                    target = self.order_next()
                if target in self.app.characters:
                    self.follow_order(to=target)
        self.go_on_job = self.app.after(max(600, round(seconds * 1000)), step)

    def return_to(self, lid, name):
        """In order: a step with character name was undone, so it is its turn again. The caller
        saves and redraws."""
        if self.picking == "order" and self.is_open(lid) and name in self.app.characters:
            self.app.current = self.app.shown = name

    def opened(self):
        """Opened, or Settings closed: in order, somebody has to be selected who is still open."""
        super().opened()
        self.app.update_loading_hint()
        if self.current not in self.app.characters or self.is_done(self.current):
            self.follow_order(quiet=True, to=self.order_next())
