r"""Fog Roulette - The gamemode "Checkpoint Roulette": a loss throws you back to the checkpoint.

WHAT THIS FILE IS FOR
There are no lives. A win completes a character, as in Roulette (roulette.py). Every fifth
completed character sets a checkpoint: everything completed so far is safe. A loss opens every
character again that was completed since the last checkpoint. The run is won when all characters
are completed; it cannot be lost, only reset.

This file holds one class, Checkpoint. It inherits from Roulette, so everything that is not
written here works as described there. The object is app.modes["checkpoint"].

THE RULES
- Which characters count for a checkpoint is decided by the order in which they are completed.
- You may roll again or choose another character at any time, as in the other gamemodes, unless
  the padlock is on (Completion Required).
- Only characters completed since the last checkpoint can be opened with "Undo Won". The Undo
  bar can also take back the win that set a checkpoint, and everything a loss did.
- The last characters do not need a checkpoint: with the last one the run is won.

ITS OPTIONS (Settings > Gameplay; the switches are also on the portrait)
- Checkpoint Distance: 1 to 99 characters. Changed during a run, the new number counts from the
  last checkpoint on; reached ones stay.
- Completion Required (padlock): no other character, also after a loss, until this one won.
- Losses Cost Checkpoints ("-C"): a loss right after a checkpoint, with nothing else to lose,
  takes the checkpoint itself and opens its characters.
- Own Checkpoints (flag): none are set for you. You have a few per run (3) and set them with the
  Set Checkpoint button on the portrait. A used one only comes back with Reset.
- Growing Distance (steps): every checkpoint is one character further than the one before.
  It cannot be combined with Own Checkpoints; switching one on switches the other off.

WHERE THE DATA IS
In the progress of the list, progress()["check"] (config.new_check), and in the save file of the
run (saves.py). "completed" is a set as in every gamemode; "check" says in which order and behind
which checkpoint: "saved" is a list with one list of characters per checkpoint, "risk" the
characters completed since the last one.
"""
import copy
from .config import new_check
from .roulette import Roulette
from .theme import px
from .widgets import StatsPanel


class Checkpoint(Roulette):
    """The gamemode Checkpoint Roulette: losses cost the characters since the last checkpoint."""
    key, name = "checkpoint", "Checkpoint Roulette"
    checkpoints = True
    RESET_TEXT = "open all characters of this list again and remove its checkpoints"

    def __init__(self, app):
        """Sets the default settings; load_settings replaces them with the saved ones."""
        super().__init__(app)
        self.distance = 5                   # setting: characters from checkpoint to checkpoint
        self.completion_required = False    # setting: stay on the character after a loss too
        self.cost_checkpoints = False       # setting: a loss can take a checkpoint
        self.own_checkpoints = False        # setting: the user sets them
        self.own_max = 3                    # setting: how many of those per run
        self.growing = False                # setting: each one is one character further

    # ---------- Settings and the panel ----------
    @property
    def tracks(self):
        """Wins always complete characters here."""
        return True

    def load_settings(self, data):
        """Takes over the saved settings (state.json: "gamemodes" > "checkpoint")."""
        self.load_picking(data)
        for attr in ("completion_required", "cost_checkpoints", "own_checkpoints", "growing"):
            setattr(self, attr, bool(data.get(attr, False)))
        if self.own_checkpoints:
            self.growing = False
        for attr in ("distance", "own_max"):
            try:
                setattr(self, attr, max(1, min(99, int(data.get(attr, getattr(self, attr))))))
            except (TypeError, ValueError, OverflowError):
                pass

    def settings_data(self):
        """The settings as plain data for state.json."""
        return {**self.picking_data(), **{attr: getattr(self, attr) for attr in (
            "distance", "completion_required", "cost_checkpoints", "own_checkpoints", "own_max", "growing")}}

    def setting_cards(self):
        """The cards in Settings > Gameplay."""
        return self.picking_cards() + [
            {"title": "Checkpoint Distance", "number": ("Characters per Checkpoint", "distance", self.change_distance),
             "text": "After this many completed characters a checkpoint is set. A loss opens every "
                     "character again that was completed since the last one. Reached checkpoints "
                     "stay when you change the number; it counts from the last checkpoint on."},
            {"title": "Completion Required", "switch": ("completion_required", self.set_completion_required),
             "text": "You stay on the selected character until you win with it, also after a loss. "
                     "While it is off you can roll again at any time. (Shortcut: the padlock on the portrait.)"},
            {"title": "Losses Cost Checkpoints", "switch": ("cost_checkpoints", self.set_cost_checkpoints),
             "text": "A loss right after a checkpoint, with nothing else to lose, throws you back to "
                     "the checkpoint before it. (Shortcut: the \u2212C on the portrait.)"},
            {"title": "Own Checkpoints", "switch": ("own_checkpoints", self.set_own_checkpoints),
             "number": ("Checkpoints per Run", "own_max", self.change_own_max),
             "text": "No checkpoints are set for you. Set them yourself with the button on the "
                     "portrait: everything completed so far is safe then. A used checkpoint only "
                     "comes back with Reset. Switches Growing Distance off. (Shortcut: the flag on "
                     "the portrait.)"},
            {"title": "Growing Distance", "switch": ("growing", self.set_growing),
             "text": "Every checkpoint is one character further than the one before: 5, 6, 7 ... "
                     "Switches Own Checkpoints off. (Shortcut: the steps on the portrait.)"}]

    def change_setting(self, **values):
        """Sets one or more settings, saves, and updates everything that shows them."""
        for attr, value in values.items():
            setattr(self, attr, value)
        self.app.save_state()
        self.app.refresh_all()
        self.app.update_mode_cards()

    def change_distance(self, delta):
        """Changes Checkpoint Distance by delta (+ and - in Settings); 1 to 99."""
        self.change_setting(distance=max(1, min(99, self.distance + delta)))

    def change_own_max(self, delta):
        """Changes the number of own checkpoints per run by delta; 1 to 99."""
        self.change_setting(own_max=max(1, min(99, self.own_max + delta)))

    def set_completion_required(self, on):
        """Switches Completion Required on or off (Settings or the padlock)."""
        self.change_setting(completion_required=bool(on))

    def set_cost_checkpoints(self, on):
        """Switches Losses Cost Checkpoints on or off (Settings or the "-C")."""
        self.change_setting(cost_checkpoints=bool(on))

    def set_own_checkpoints(self, on):
        """Switches Own Checkpoints on or off (Settings or the flag); on: no Growing Distance."""
        self.change_setting(own_checkpoints=bool(on), growing=self.growing and not on)

    def set_growing(self, on):
        """Switches Growing Distance on or off (Settings or the steps); on: no Own Checkpoints."""
        self.change_setting(growing=bool(on), own_checkpoints=self.own_checkpoints and not on)

    def build(self, parent):
        """Makes the panel: the same buttons and completion bar as in Roulette, without lives."""
        self.build_buttons(parent)
        self.stats = StatsPanel(parent, extra=px(12))
        self.stats.pack(fill="x", pady=(px(14), 0))

    def refresh_lives(self):
        """There are no lives here."""

    def update_buttons(self, busy):
        """As in Roulette. Lost! is grey for a completed character, and "Undo Won" for one that a
        checkpoint made safe."""
        super().update_buttons(busy)
        if self.current is not None and self.is_done(self.current):
            self.lost_button.set_enabled(False)
            self.complete_button.set_enabled(not busy and self.at_risk(self.current))

    def update_progress(self):
        """The completion bar with its flags."""
        super().update_progress()
        self.stats.set_flags(self.flags())

    # ---------- The checkpoints ----------
    @property
    def check(self):
        """The checkpoint data of the open list (config.new_check)."""
        return self.progress()["check"]

    def at_risk(self, name):
        """Would a loss open this completed character again?"""
        return name in self.check["risk"]

    def risk_shown(self, name):
        """The orange tick on a card. Once the run is won nothing is at risk any more."""
        return self.at_risk(name) and not self.all_done()

    def needed(self, n=None):
        """How many characters checkpoint number n (0 = the first; None = the next) needs."""
        n = len(self.check["saved"]) if n is None else n
        return self.distance + (n if self.growing else 0)

    def own_left(self):
        """How many own checkpoints are left in this run."""
        return max(0, self.own_max - self.check["placed"])

    def flags(self):
        """The flags on the completion bar: [(completed characters, reached?)]. Excluded
        characters do not count, as in the bar itself."""
        playing, total, at, out = set(self.app.characters), len(self.app.characters), 0, []
        for group in self.check["saved"]:
            at += len(playing & set(group))
            out.append((at, True))
        n = len(out)
        while not self.own_checkpoints:
            at, n = at + self.needed(n), n + 1
            if at >= total:                      # (the end of the run needs no flag)
                break
            out.append((at, False))
        return out

    def save_risk(self, check):
        """Sets a checkpoint: everything at risk is safe."""
        check["saved"].append(check["risk"])
        check["risk"] = []
        check["reached"] += 1

    def place_checkpoint(self):
        """The Set Checkpoint button (Own Checkpoints)."""
        button = self.portrait_button()
        if self.app.rolling or button is None or not button[2]:
            return
        lid, before, saved = self.app.active_list, self.snapshot(), len(self.check["risk"])
        self.save_risk(self.check)
        self.check["placed"] += 1
        self.app.save_state()
        self.app.refresh_all()
        self.app.sound.play("checkpoint")
        self.app.animate("checkpoint")
        self.app.offer_undo(f"Checkpoint set ({self.characters_text(saved)} safe)",
                            lambda: self.restore(lid, before))

    @staticmethod
    def characters_text(n):
        """ "1 character", "4 characters"."""
        return f"{n} character" + ("" if n == 1 else "s")

    def snapshot(self):
        """A copy of the open list's completed characters and checkpoints, for Undo."""
        prog = self.progress()
        return set(prog["completed"]), copy.deepcopy(prog["check"]), prog["run_start"]

    def restore(self, lid, before, name=None):
        """Undo: back to a snapshot. name: the character of the match that was undone, or None.
        Saves and redraws."""
        prog = self.progress(lid)
        if prog is not None:
            prog["completed"], prog["check"], prog["run_start"] = before
        self.return_to(lid, name)
        self.app.portrait.player.stop()
        self.app.save_state()
        self.app.refresh_all()

    # ---------- What the app asks ----------
    def locked(self):
        """The padlock: with Completion Required the selected character stays until it won, from
        the first roll or match of the run on."""
        prog, name = self.progress(), self.current
        begun = self.check["rolled"] or bool(prog["run"] and prog["run"]["matches"])
        return bool(self.completion_required and begun and name in self.app.characters
                    and not self.is_done(name))

    def can_roll(self):
        """With the padlock, not before the selected character won."""
        return super().can_roll() and not self.locked()

    def can_select(self, name):
        """With the padlock, no other character before the selected one won. In order, a completed
        one can still be clicked to take its win back; Next returns to the one whose turn it is."""
        if name == self.current or (self.picking == "order" and self.is_done(name)):
            return True
        return not self.locked() and super().can_select(name)

    def order_target(self):
        """In order: the padlock comes first."""
        return self.current if self.locked() else super().order_target()

    def select_refused(self):
        """Points at the reason: the padlock, or how characters are chosen."""
        if self.picking == "order" or not self.locked():
            super().select_refused()
            return
        self.app.sound.play("locked")
        self.app.portrait.flash_shortcut("required")

    def rolled(self, name):
        """A roll ended: the run has begun, so the padlock holds."""
        self.check["rolled"] = True

    def shortcuts(self):
        """The padlock and the "-C"; above them the flag and the steps."""
        return [("required", self.completion_required), ("cost_check", self.cost_checkpoints),
                ("flag", self.own_checkpoints), ("growing", self.growing)]

    def toggle_shortcut(self, kind):
        """A click on one of the shortcuts or on Set Checkpoint."""
        if self.app.rolling:
            return
        if kind == "place":
            self.place_checkpoint()
            return
        attr, setter, sound = {
            "required": ("completion_required", self.set_completion_required, "lock"),
            "cost_check": ("cost_checkpoints", self.set_cost_checkpoints, "cost"),
            "flag": ("own_checkpoints", self.set_own_checkpoints, "flag"),
            "growing": ("growing", self.set_growing, "growing")}[kind]
        setter(not getattr(self, attr))
        self.app.sound.play(sound + ("_on" if getattr(self, attr) else "_off"))

    def status_text(self, done):
        """Under the name: completed, and safe or not."""
        if done:
            return "At Risk" if self.current and self.risk_shown(self.current) else "Completed"
        return "Not completed yet"

    def wins_bar(self, name):
        """The small bar on the portrait: characters completed since the last checkpoint and how
        many it takes; with Own Checkpoints how many are left. Fewer characters than needed
        left: the way to the end of the run."""
        if self.own_checkpoints:
            return self.own_left(), self.own_max
        risk = len(self.done_set() & set(self.check["risk"]))
        return min(risk, self.needed()), max(1, min(self.needed(), self.to_finish()))

    def to_finish(self):
        """Characters from the last checkpoint to the end of the run."""
        safe = len(self.done_set() - set(self.check["risk"]))
        return len(self.app.characters) - safe

    def wins_bar_text(self, have, needed):
        """ "3 / 5 to Checkpoint", "1 / 2 to the End" or "2 of 3 Left"."""
        if self.own_checkpoints:
            return f"{have} of {needed} Left"
        return f"{have} / {needed} to " + ("Checkpoint" if self.to_finish() > self.needed() else "the End")

    def portrait_button(self):
        """Set Checkpoint, next to the small bar; only with Own Checkpoints."""
        if not self.own_checkpoints:
            return None
        return "place", "Set Checkpoint", bool(self.check["risk"] and self.own_left() and not self.all_done())

    def on_double_click(self, name):
        """As in Roulette, but a safe character stays completed."""
        if self.is_done(name) and not self.at_risk(name):
            self.app.sound.play("locked")
        else:
            super().on_double_click(name)

    def add_card_entries(self, menu, name):
        """Won! / "Undo Won"; grey for a safe character."""
        super().add_card_entries(menu, name)
        if self.is_done(name) and not self.at_risk(name):
            menu.entryconfigure("end", state="disabled")

    # ---------- Counting ----------
    def undo_completed(self):
        """The "Undo Won" button: only for a character that is still at risk."""
        if self.current is not None and self.at_risk(self.current):
            super().undo_completed()

    def count_win(self, prog, name):
        """Completes the character; with enough of them a checkpoint is set. The last character
        of the run needs none."""
        check = prog["check"]
        prog["completed"].add(name)
        check["risk"].append(name)
        if not self.own_checkpoints and len(check["risk"]) >= self.needed() and not self.all_done():
            self.save_risk(check)

    def uncount_win(self, prog, name):
        """Opens the character again. Was it the win that set the last checkpoint, the checkpoint
        is taken back as well (only the Undo bar can do that)."""
        check = prog["check"]
        if name not in check["risk"] and check["saved"] and name in check["saved"][-1]:
            check["risk"] = check["saved"].pop() + check["risk"]
            check["reached"] -= 1
        if name in check["risk"]:
            check["risk"].remove(name)
        return super().uncount_win(prog, name)

    def set_a_checkpoint(self, name):
        """Did the win of this character, just counted, set a checkpoint?"""
        return self.is_done(name) and not self.at_risk(name)

    def win_sound(self, name):
        """A sound of its own for a win that sets a checkpoint."""
        return "checkpoint" if self.set_a_checkpoint(name) else "won"

    def celebrate(self, name):
        """The animation for a checkpoint or, without one, for a completed character; then the small
        bar moves up too."""
        if self.set_a_checkpoint(name):
            return self.app.animate("checkpoint")
        if not self.own_checkpoints:
            self.app.portrait.wins_changed(+1)
        return super().celebrate(name)

    def win_note(self, name):
        """The Undo bar after a win that set a checkpoint."""
        return " \u00b7 checkpoint reached" if self.set_a_checkpoint(name) else ""

    def lose_life(self):
        """Lost!: opens every character completed since the last checkpoint. With nothing to lose
        there, Losses Cost Checkpoints takes the checkpoint itself. Not for a completed
        character: it is finished."""
        name = self.current
        if self.app.rolling or name is None or self.is_done(name):
            return
        lid, before, check = self.app.active_list, self.snapshot(), self.check
        entry = self.app.log_game("lost", name)
        match = self.app.add_match(self, "lost", name)
        gone, check["risk"] = check["risk"], []
        took_checkpoint = not gone and self.cost_checkpoints and bool(check["saved"])
        if took_checkpoint:
            gone = check["saved"].pop()
        self.completed.difference_update(gone)
        check["lost"] += len(gone)
        self.note_run_start()
        spots = self.app.tick_spots(gone)        # where their ticks are, before the redraw
        self.app.save_state()
        self.app.refresh_all()
        self.app.sound.play("progress_lost" if gone else "lost")
        seconds = self.app.animate("lost")
        self.app.drop_ticks(spots, safe=took_checkpoint)
        if gone and not took_checkpoint and not self.own_checkpoints:
            self.app.portrait.wins_changed(-len(gone))
        note = f" \u00b7 {self.characters_text(len(gone))} open again" if gone else ""

        def undo():
            """Takes the loss back, and everything it opened."""
            self.app.unlog_game(entry)
            self.app.remove_match(self, lid, match)
            self.restore(lid, before, name)
        self.app.offer_undo(f"Lost with {self.app.shown_name(name)}{note}", undo)
        # In order: back to the first of the characters that are open again (not with the padlock)
        back = next((c for c in self.app.play_order() if c in gone), None)
        if back and not self.completion_required:
            self.go_on(seconds, to=back)

    # ---------- The run ----------
    def run_notes(self):
        """For the Statistics: checkpoints reached and characters lost in this run."""
        return {"checkpoints": self.check["reached"], "reopened": self.check["lost"]}

    def can_reset(self):
        """True once something was completed or played."""
        return bool(self.completed or self.progress()["run"] or self.check != new_check())

    def reset_run(self):
        """As in Roulette, with the checkpoints. The selected character is let go too, so the new
        run can begin with any one."""
        self.app.current = self.app.shown = None
        super().reset_run()
