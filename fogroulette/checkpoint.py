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
  Set Checkpoint button above the shortcuts on the portrait. A used one only comes back with Reset.
- Matchpoint Required: a character needs several wins (3) to be completed, as in Matchpoint
  Roulette. A loss then also takes the wins of characters that are only partly done: everything
  since the last checkpoint is lost. With Losses Cost Wins a loss is softer: it takes one win of
  the character, and only at 0 wins everything is lost. The small bar on the portrait shows the
  wins then, and a second one below it the way to the next checkpoint (or, with Own Checkpoints,
  how many are left). The button next to the dice goes through all three: off (grey ball), on
  (ball), and on with Losses Cost Wins ("-1").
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
from .portrait import StatsPanel


class Checkpoint(Roulette):
    """The gamemode Checkpoint Roulette: losses cost the characters since the last checkpoint."""
    key, name = "checkpoint", "Checkpoint Roulette"
    checkpoints = True
    done_is_final = True
    RESET_TEXT = "open all characters of this list again and remove its checkpoints"

    def __init__(self, app):
        """Sets the default settings; load_settings replaces them with the saved ones."""
        super().__init__(app)
        self.distance = 5                   # setting: characters from checkpoint to checkpoint
        self.cost_checkpoints = False       # setting: a loss can take a checkpoint
        self.own_checkpoints = False        # setting: the user sets them
        self.own_max = 3                    # setting: how many of those per run
        self.growing = False                # setting: each one is one character further
        self.match_required = False         # setting: several wins per character
        self.match_wins = 3                 # setting: how many
        self.losses_cost_wins = False       # setting: with that, a loss first takes a win
        self.flag_reached = False           # a checkpoint was just set: its flag lights up

    # ---------- Settings and the panel ----------
    @property
    def tracks(self):
        """Wins always complete characters here."""
        return True

    @property
    def wins_needed(self):
        """Wins that complete a character; 0 = one is enough and wins are not counted."""
        return self.match_wins if self.match_required else 0

    def load_settings(self, data):
        """Takes over the saved settings (state.json: "gamemodes" > "checkpoint")."""
        self.load_picking(data)
        for attr in ("completion_required", "cost_checkpoints", "own_checkpoints", "growing",
                     "match_required", "losses_cost_wins"):
            setattr(self, attr, bool(data.get(attr, False)))
        if self.own_checkpoints:
            self.growing = False
        for attr in ("distance", "own_max", "match_wins"):
            try:
                setattr(self, attr, max(1, min(99, int(data.get(attr, getattr(self, attr))))))
            except (TypeError, ValueError, OverflowError):
                pass

    def settings_data(self):
        """The settings as plain data for state.json."""
        return {**self.picking_data(), **{attr: getattr(self, attr) for attr in (
            "distance", "completion_required", "cost_checkpoints", "own_checkpoints", "own_max", "growing",
            "match_required", "match_wins", "losses_cost_wins")}}

    def setting_cards(self):
        """The cards in Settings > Gameplay."""
        return self.picking_cards() + [
            {"title": "Checkpoint Distance", "number": ("Characters per Checkpoint", "distance", self.change_distance),
             "text": "After this many completed characters a checkpoint is set. A loss opens every "
                     "character again that was completed since the last one. Reached checkpoints "
                     "stay when you change the number; it counts from the last checkpoint on."},
            {"title": "Matchpoint Required", "switch": ("match_required", self.set_match_required),
             "number": ("Wins per Character", "match_wins", self.change_match_wins),
             "text": "A character needs this many wins to be completed. A loss also takes the wins of "
                     "characters that are only partly done. If you lower the number, characters that "
                     "already have enough wins are completed when you close Settings. (Shortcut: the "
                     "tennis ball next to the dice on the portrait.)"},
            {"title": "Losses Cost Wins", "switch": ("losses_cost_wins", self.set_losses_cost_wins),
             "text": "With Matchpoint Required, a loss only takes one win of the character. At 0 wins "
                     "you fall back to the last checkpoint. (Shortcut: click the tennis ball on the "
                     "portrait again; it turns into \u22121.)"},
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

    def setting_matters(self, attr):
        """The distance has no effect with Own Checkpoints, their number none without."""
        return super().setting_matters(attr) and {
            "distance": not self.own_checkpoints, "own_max": self.own_checkpoints,
            "match_wins": self.match_required, "losses_cost_wins": self.match_required}.get(attr, True)

    def change_setting(self, **values):
        """Sets one or more settings, saves, and updates everything that shows them."""
        for attr, value in values.items():
            setattr(self, attr, value)
        self.app.save_state()
        self.app.refresh_all()
        self.app.update_mode_cards()

    def change_distance(self, delta):
        """Changes Checkpoint Distance by delta (+ and - in Settings); 1 to 99."""
        value = max(1, min(99, self.distance + delta))
        if value != self.distance:
            self.change_setting(distance=value)

    def change_own_max(self, delta):
        """Changes the number of own checkpoints per run by delta; 1 to 99."""
        value = max(1, min(99, self.own_max + delta))
        if value != self.own_max:
            self.change_setting(own_max=value)

    def set_match_required(self, on):
        """Switches Matchpoint Required on or off (Settings)."""
        self.change_setting(match_required=bool(on))

    def change_match_wins(self, delta):
        """Changes the wins per character of Matchpoint Required by delta; 1 to 99."""
        value = max(1, min(99, self.match_wins + delta))
        if value != self.match_wins:
            self.change_setting(match_wins=value)

    def set_losses_cost_wins(self, on):
        """Switches Losses Cost Wins on or off (Settings; for the shortcut see next_match)."""
        self.change_setting(losses_cost_wins=bool(on))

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
        """As in Roulette. "Undo Won" is grey for a character that a checkpoint made safe."""
        super().update_buttons(busy)
        if self.current is not None and self.is_done(self.current):
            self.complete_button.set_enabled(not busy and self.at_risk(self.current))

    def update_progress(self):
        """The completion bar with its flags."""
        super().update_progress()
        self.stats.set_flags(self.flags(), light_up=self.flag_reached)
        self.flag_reached = False

    # ---------- The checkpoints ----------
    @property
    def check(self):
        """The checkpoint data of the open list (config.new_check)."""
        return self.progress()["check"]

    def risk_in_play(self):
        """The characters completed since the last checkpoint, without excluded ones."""
        playing = set(self.app.characters)
        return [c for c in self.check["risk"] if c in playing]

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
        self.flag_reached = True

    def place_checkpoint(self):
        """The Set Checkpoint button (Own Checkpoints)."""
        button = self.portrait_button()
        if self.app.rolling or button is None or not button[2]:
            return
        lid, before, saved = self.app.active_list, self.snapshot(), len(self.risk_in_play())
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
        """A copy of the open list's completed characters, wins and checkpoints, for Undo."""
        prog = self.progress()
        return set(prog["completed"]), copy.deepcopy(prog["check"]), prog["run_start"], dict(prog["wins"])

    def restore(self, lid, before, name=None):
        """Undo: back to a snapshot. name: the character of the match that was undone, or None.
        Saves and redraws."""
        prog = self.progress(lid)
        if prog is not None:
            prog["completed"], prog["check"], prog["run_start"], prog["wins"] = before
        self.return_to(lid, name)
        self.app.portrait.player.stop()
        self.app.save_state()
        self.app.refresh_all()

    # ---------- What the app asks ----------
    def shortcuts(self):
        """The padlock and the "-C"; above them the flag and the steps."""
        return [("required", self.completion_required), ("cost_check", self.cost_checkpoints),
                ("flag", self.own_checkpoints), ("growing", self.growing)]

    def side_shortcut(self):
        """Next to the dice: the tennis ball of Matchpoint Required, or the "-1" with Losses Cost
        Wins."""
        cost = self.match_required and self.losses_cost_wins
        return "match", "cost" if cost else "match", self.match_required

    def next_match(self):
        """A click on that button: off, on, on with Losses Cost Wins, and off again."""
        if not self.match_required:
            sound, required, cost = "match_on", True, False
        elif not self.losses_cost_wins:
            sound, required, cost = "cost_on", True, True
        else:
            sound, required, cost = "match_off", False, False
        self.change_setting(match_required=required, losses_cost_wins=cost)
        self.app.sound.play(sound)

    def toggle_shortcut(self, kind):
        """A click on one of the shortcuts or on Set Checkpoint."""
        if self.app.rolling:
            return
        if kind == "place":
            self.place_checkpoint()
            return
        if kind == "match":
            self.next_match()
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
        """The small bar on the portrait: the way to the next checkpoint, or with Matchpoint
        Required the wins of character name."""
        return (self.shown_wins(name), self.wins_needed) if self.wins_needed else self.checkpoint_way()

    def second_bar(self):
        """Below the wins of Matchpoint Required: the way to the next checkpoint."""
        return (*self.checkpoint_way(), self.checkpoint_text()) if self.wins_needed else None

    def checkpoint_way(self):
        """(characters completed since the last checkpoint, how many it takes); with Own Checkpoints
        (how many are left, how many there were). Fewer characters than needed left: the way to
        the end of the run."""
        if self.own_checkpoints:
            return self.own_left(), self.own_max
        risk = len(self.risk_in_play())
        return min(risk, self.needed()), max(1, min(self.needed(), self.to_finish()))

    def to_finish(self):
        """Characters from the last checkpoint to the end of the run."""
        safe = len(self.done_set() - set(self.check["risk"]))
        return len(self.app.characters) - safe

    def wins_bar_text(self, have, needed):
        """The text on the small bar: checkpoint_text, or "2 / 3 Wins"."""
        return super().wins_bar_text(have, needed) if self.wins_needed else self.checkpoint_text()

    def checkpoint_text(self):
        """ "3 / 5 to Checkpoint", "1 / 2 to the End" or "2 of 3 Left"."""
        have, needed = self.checkpoint_way()
        if self.own_checkpoints:
            return f"{have} of {needed} Left"
        return f"{have} / {needed} to " + ("Checkpoint" if self.to_finish() > self.needed() else "the End")

    def portrait_button(self):
        """Set Checkpoint, above the four shortcuts; only with Own Checkpoints."""
        if not self.own_checkpoints:
            return None
        return "place", "Set\nCheckpoint", bool(self.risk_in_play() and self.own_left() and not self.all_done())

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

    def complete(self, prog, name):
        """Completes the character; with enough of them a checkpoint is set. The last character
        of the run needs none."""
        super().complete(prog, name)
        prog["check"]["risk"].append(name)
        if not self.own_checkpoints and len(self.risk_in_play()) >= self.needed() and not self.all_done():
            self.save_risk(prog["check"])

    def uncomplete(self, prog, name):
        """Opens the character again. Was it the win that set the last checkpoint, the checkpoint
        is taken back as well (only the Undo bar can do that)."""
        check = prog["check"]
        if name not in check["risk"] and check["saved"] and name in check["saved"][-1]:
            check["risk"] = check["saved"].pop() + check["risk"]
            check["reached"] -= 1
        if name in check["risk"]:
            check["risk"].remove(name)
        if not self.wins_needed and prog["wins"].get(name, 0) >= self.match_wins:
            del prog["wins"][name]           # (or it would be completed when the option comes back)
        super().uncomplete(prog, name)

    def set_a_checkpoint(self, name):
        """Did the win of this character, just counted, set a checkpoint?"""
        return self.is_done(name) and not self.at_risk(name)

    def win_sound(self, name):
        """A sound of its own for a win that sets a checkpoint."""
        return "checkpoint" if self.set_a_checkpoint(name) else super().win_sound(name)

    def celebrate(self, name):
        """The animation for a checkpoint or, without one, for a completed character; then the small
        bar moves up too."""
        if self.set_a_checkpoint(name):
            return self.app.animate("checkpoint")
        if not self.own_checkpoints and self.is_done(name):
            self.app.portrait.wins_changed(+1, second=bool(self.wins_needed))
        return super().celebrate(name)

    def win_note(self, name):
        """The Undo bar after a win that set a checkpoint."""
        return super().win_note(name) + (" \u00b7 checkpoint reached" if self.set_a_checkpoint(name) else "")

    def lose_win(self, name):
        """Lost! with Losses Cost Wins, while the character has a win: it only loses that one."""
        lid, before, wins = self.app.active_list, self.snapshot(), self.progress()["wins"]
        entry = self.app.log_game("lost", name)
        match = self.app.add_match(self, "lost", name)
        self.uncount_win(self.progress(), name)
        self.note_run_start()
        self.app.save_state()
        self.app.refresh_all()
        self.app.sound.play("lost")
        self.app.portrait.wins_changed(-1)
        self.offer_undo_lost(f" ({wins.get(name, 0)} of {self.wins_needed})", lid, name, entry, match, before)

    def offer_undo_lost(self, note, lid, name, entry, match, before):
        """The Undo bar after Lost!. note: what the loss did; before: the snapshot taken first."""
        def undo():
            """Takes the loss back, and everything it did."""
            self.app.unlog_game(entry)
            self.app.remove_match(self, lid, match)
            self.restore(lid, before, name)
        self.app.offer_undo(f"Lost with {self.app.shown_name(name)}{note}", undo)

    def lose_life(self):
        """Lost!: opens every character completed since the last checkpoint, and takes the wins of
        those that are partly done (Matchpoint Required). With nothing to lose there, Losses Cost
        Checkpoints takes the checkpoint itself. With Losses Cost Wins it only takes one win, as
        long as the character has one (lose_win). Not for a completed character: it is finished."""
        name = self.current
        if self.app.rolling or name is None or self.is_done(name):
            return
        self.cancel_go_on()
        if self.wins_needed and self.losses_cost_wins and self.progress()["wins"].get(name):
            self.lose_win(name)
            return
        lid, before, check = self.app.active_list, self.snapshot(), self.check
        entry = self.app.log_game("lost", name)
        match = self.app.add_match(self, "lost", name)
        # Excluded characters are opened as well, but nobody sees them: they do not count.
        wins, playing = self.progress()["wins"], set(self.app.characters)
        partly = {c: n for c, n in wins.items() if c not in self.completed}
        lost_wins = sum(n for c, n in partly.items() if c in playing) if self.wins_needed else 0
        took_checkpoint = bool(self.cost_checkpoints and check["saved"]
                               and not self.risk_in_play() and not lost_wins)
        gone, check["risk"] = check["risk"], []
        if took_checkpoint:
            gone = gone + check["saved"].pop()
        self.completed.difference_update(gone)
        for c in [*gone, *partly]:
            wins.pop(c, None)
        gone = [c for c in gone if c in self.app.characters]
        check["lost"] += len(gone)
        self.note_run_start()
        spots = self.app.tick_spots(gone)        # where their ticks are, before the redraw
        self.app.save_state()
        self.app.refresh_all()
        self.app.sound.play("progress_lost" if gone else "lost")
        seconds = self.app.animate("lost")
        self.app.drop_ticks(spots, safe=took_checkpoint)
        if self.wins_needed and partly.get(name):
            self.app.portrait.wins_changed(-min(partly[name], self.wins_needed))
        if gone and not took_checkpoint and not self.own_checkpoints:
            self.app.portrait.wins_changed(-len(gone), second=bool(self.wins_needed))
        note = f" \u00b7 {self.characters_text(len(gone))} open again" if gone else ""
        if lost_wins:
            note += f" \u00b7 {lost_wins} win{'' if lost_wins == 1 else 's'} gone"
        self.offer_undo_lost(note, lid, name, entry, match, before)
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
