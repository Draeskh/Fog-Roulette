"""Fog Roulette - Playing: rolling, completing, lives and resetting.

This file holds GameMixin, the "game rules" part of the main window. It answers the big
buttons under the portrait: Roll / Reroll, Won! / Undo Won, Lost! and Reset. Won! and Lost!
also write the game into the history (history.py) and into the run's save file (saves.py).

What is a mixin? The main window class FogRoulette (app.py) is built from several "mixin"
classes, each holding the methods of one area (this one, grid.py, settings.py, ...). A mixin
is never used alone. Python puts all of them together into one class, so `self` here is the
one main window, and the methods below can call methods from the other files (for example
self.refresh_all() from grid.py or self.ask() from dialogs.py) and use attributes that
app.py creates (self.characters, self.rolling, self.portrait, self.sound ...).

Main parts, in order:
1. Rolling: start_roll() picks the winner first, then roll_tick() flips through a series
   of characters, slowing down, and finish_roll() lands on the winner.
2. Won!: complete_action(), mark_completed() (logs the win and, with Completion Progress
   on, completes the character), undo_completed() / undo_win(), and the Congratulations
   pop-up (show_all_done) when every character is completed. (The method names come from
   the time the button was called Completed.)
3. Lives: lose_life() (the Lost! button), the Game lost pop-up (show_game_lost), the menu
   of the lives counter, and switching lives / completion tracking on and off (also from
   the little heart and trophy buttons on the portrait, toggle_shortcut).
4. Resetting: reset_progress() asks first, reset_run() does it.
5. toggle_completed(): double-click or right-click menu on a card in the grid.
6. The run history: note_run_start, end_run (a run was won, lost or reset) and forget_run
   (the step that ended it was undone). The Statistics window shows them (history.py).
7. The Undo bar: offer_undo shows it after Won!, Exclude (lists.py) and Lost!, undo_last runs
   the offered step backwards (the Undo button or Ctrl+Z), hide_undo removes it.

Important ideas:
- tkinter's after(ms, func, *args) asks tkinter to call func once, ms milliseconds later.
  It returns at once, and the window stays responsive in the meantime. The roll animation
  is a chain of after() calls: each step schedules the next one. Never use time.sleep() for
  this: the whole window would freeze.
- Because after() runs later, the situation may have changed by then (the user may have
  undone a completion, or switched to another list). So the pop-ups check again whether
  they still apply before they appear.
- self.ask() (dialogs.py) shows a modal dialog and only returns when it is closed. While it
  is open, tkinter keeps running other events and timers.
- self.current is the selected character of the active list (stored per list);
  self.shown is what the big portrait shows right now. They differ only while rolling.
- Almost every change ends with self.save_state() (state.py) to write state.json, and with
  self.refresh_all() / self.update_buttons() (grid.py) to update what is on screen.
"""
import random
import time
import tkinter as tk
from .config import HISTORY_MAX
from .theme import ACCENT, ACCENT2, GOLD, GREEN, GREEN_DARK, hue_colors, px


class GameMixin:
    """Part of the FogRoulette window class: playing: rolling, completing, lives and resetting.

    All methods run on the main thread (called by buttons, keys and after() timers).
    """

    def start_roll(self):
        """Starts a roll: called by the Roll / Reroll button and the Space key.

        Picks the final character right away, builds the list of characters the animation
        flips through, and starts the animation (roll_tick). While it runs, self.rolling is
        True, which makes most other actions do nothing and greys out the buttons.
        """
        # Space can be pressed while the button is greyed out, so check here too.
        if self.rolling or not self.roll_button.enabled:
            return
        # Every card must be visible for the animation, so a search is cleared first.
        self.clear_search()
        # Only characters that are not completed can be rolled. (is_done is always False while
        # completion tracking is switched off, so then every character can be rolled.)
        open_chars = [c for c in self.characters if not self.is_done(c)]
        if not open_chars:
            if self.characters:
                self.ask("All Done", "Every character is completed!\nUse Reset to start over.")
            return
        # A reroll should give a different character than the selected one, if possible.
        pool = [c for c in open_chars if c != self.current] or open_chars
        final = random.choice(pool)
        # Only one choice: no point in an animation.
        if len(open_chars) == 1:
            self.finish_roll(final)
            return

        # The sequence of characters the animation flips through
        # 24-32 steps: long enough to feel like a roulette, about 4 seconds in total
        # (see the delays in roll_tick).
        steps = random.randint(24, 32)
        sequence, prev = [], self.current
        for _ in range(steps - 1):
            # Never the same character twice in a row, so every step visibly changes.
            prev = random.choice([c for c in open_chars if c != prev])
            sequence.append(prev)
        sequence.append(final)

        self.rolling = True
        self.set_hover(None)      # remove the hover frame from the grid during the roll
        self.update_buttons()     # greys out the buttons and shows "Rolling..."
        self.roll_tick(sequence, 0)

    def roll_tick(self, sequence, i):
        """Shows step i of the roll animation and schedules the next step.

        sequence: the characters to flip through (the last one is the winner).
        i: the index of the step to show now.
        It calls itself again through after(), each time with a longer delay, until the
        last step; then it calls finish_roll().
        """
        name = sequence[i]
        self.shown = name
        # The frame colours move around the colour wheel by 0.09 (about 32 degrees) per step.
        self.theme = hue_colors((i * 0.09) % 1.0)
        self.portrait.show(name, "rolling", self.theme)
        self.set_highlight(name)
        # The tick sound has 12 versions (0-11), from high to lower pitch (sound.py). The
        # pitch goes down as the roll goes on, which adds to the feeling of slowing down.
        self.sound.play("roll_tick", min(11, int(11 * i / max(len(sequence) - 1, 1))))
        if i < len(sequence) - 1:
            # Starts fast and slows down towards the end
            # The delay grows with the square of the progress: 40 ms at the start, 370 ms at
            # the end. Squaring keeps it fast for long and makes it slow down near the end.
            delay = int(40 + 330 * (i / (len(sequence) - 1)) ** 2)
            self.after(delay, self.roll_tick, sequence, i + 1)
        else:
            # A short pause on the winner before it "lands".
            self.after(220, self.finish_roll, name)

    def finish_roll(self, name):
        """Ends a roll on the character name: selects it, saves, and celebrates.

        Called by roll_tick after the last step (or directly by start_roll when only one
        character was left). Plays the "land" sound and shoots confetti from the portrait.
        """
        self.rolling = False
        self.current = self.shown = name
        if self.roll_history:
            self.log_game("rolled", name)        # Rolling History (Settings > Statistics)
        self.save_state()
        # The grid itself has not changed, only the highlight: skip the slow full redraw.
        self.refresh_all(redraw_grid=False)
        self.set_highlight(name)
        self.sound.play("roll_result")
        self.portrait.burst([ACCENT, ACCENT2, GOLD, "#ffffff", "#ff5fa2"])

    def complete_action(self):
        """The Won! button under the portrait.

        With Completion Progress on and the selected character already completed, the
        button reads "Undo Won" and takes the win back (undo_completed). Otherwise it is
        Won! (mark_completed).
        """
        if (self.completion_enabled and self.current is not None
                and self.current in self.completed):
            self.undo_completed()
        else:
            self.mark_completed()

    def undo_completed(self):
        """The "Undo Won" button: takes back the selected character's win.

        Called by complete_action (and by a double-click on a completed card). Marks the
        character as not completed and removes its newest win on this list from the history.
        """
        if (self.rolling or not self.completion_enabled or self.current is None
                or self.current not in self.completed):
            return
        self.undo_win(self.active_list, self.current, self.newest_game(self.active_list,
                                                                     self.current, "won"))

    def undo_win(self, lid, name, entry):
        """Takes back a win of character name on list lid: the history entry (entry, made by
        log_game; may be None), the completed mark and a run that the win had finished.
        Used by "Undo Won" and by the Undo bar after Won!. Saves and redraws."""
        self.hide_undo()
        self.unlog_game(entry)
        self.remove_match(lid, char=name)
        lst = self.lists.get(lid)
        if lst is not None and name in lst["completed"]:
            lst["completed"].discard(name)
            self.forget_run(lid, "won")     # a "won" run just recorded is taken back
        self.save_state()
        self.refresh_all()

    def newest_game(self, lid, name, result):
        """The newest history entry of character name with this result on list lid, or None."""
        for g in reversed(self.games):
            if g.get("lid") == lid and g["char"] == name and g["result"] == result:
                return g
        return None

    def mark_completed(self):
        """Won!: the selected character won a game.

        Called by the Won! button (through complete_action), the Enter key and a double-click
        on a card. It always writes a win into the history (when the history is on). With
        Completion Progress on it also marks the character as completed, and when this was
        the last open character the run is won and the Congratulations pop-up appears a
        little later. Saves, redraws, plays the "complete" sound with green confetti and
        offers Undo.
        """
        name = self.current
        if self.rolling or name is None:
            return
        if self.completion_enabled and name in self.completed:
            return                           # already won (the button says "Undo Won")
        lid = self.active_list
        entry = self.log_game("won", name)
        self.add_match("won", name)          # into the run's save file (saves.py)
        won_all = False
        if self.completion_enabled:
            self.completed.add(name)
            self.note_run_start()
            won_all = bool(self.characters) and len(self.done_set()) == len(self.characters)
            if won_all:
                self.end_run("won")          # (saved by the save_state below)
        self.save_state()
        self.refresh_all()
        self.sound.play("won")
        self.portrait.burst([GREEN, GREEN_DARK, "#a7f3d0", GOLD, "#ffffff"])
        self.offer_undo(f"Won with {self.shown_name(name)}",
                        lambda: self.undo_win(lid, name, entry))
        if won_all:
            # Remember which list this was: by the time the pop-up is due, the user may
            # have switched to another list. The 900 ms let the confetti play first.
            self.after(900, lambda: self.show_all_done(lid))

    def show_all_done(self, lid):
        """Only if it is still true (it may have been undone in the meantime).

        Shows the Congratulations pop-up. lid is the id of the list that was completed;
        the pop-up is skipped if another list is active now, or if completion tracking was
        switched off, or if a character is no longer completed. Called by mark_completed
        through after().
        """
        if (lid == self.active_list and self.characters and self.completion_enabled
                and len(self.done_set()) == len(self.characters)):
            self.sound.play("all_done")              # the small fanfare (sound.py)
            self.ask("Congratulations", "You completed every character!")

    @property
    def lost(self):
        """How many lives have been lost on the active list (each list counts its own).

        A property: read it like a variable (self.lost), without brackets.
        """
        return self.cur_list["lost"]

    def lives_left(self):
        """How many lives are left on the active list (never below 0)."""
        # max(0, ...) matters: lives_max can be lowered in Settings below what was lost.
        return max(0, self.lives_max - self.lost)

    def refresh_lives(self):
        """Updates the lives counter under the buttons. Called by update_buttons (grid.py)."""
        # getattr with a default: in case this runs before app.py has built the panel
        # (then there is nothing to update yet) - no crash.
        panel = getattr(self, "lives_panel", None)
        if panel is None:
            return
        panel.set_lives(self.lives_left(), self.lives_max, self.lives_enabled)

    def lose_life(self):
        """Lost!: the selected character lost a game.

        Always writes a loss into the history (when the history is on). With Lives on it
        also takes one life from the open list; when the last life is gone the run is lost
        and the Game lost pop-up appears a moment later (show_game_lost). Needs a selected
        character, and with Lives on at least one life left. Saves, updates the buttons,
        plays a sound and offers Undo.
        """
        name = self.current
        if self.rolling or name is None:
            return
        if self.lives_enabled and self.lives_left() <= 0:
            return
        lid = self.active_list
        entry = self.log_game("lost", name)
        match = self.add_match("lost", name)  # into the run's save file (saves.py)
        took_life = self.lives_enabled
        if took_life:
            self.cur_list["lost"] += 1
            self.note_run_start()
            if self.lives_left() == 0:
                self.end_run("lost")
        self.save_state()
        self.update_buttons()
        self.sound.play("lost")
        self.offer_undo(f"Lost with {self.shown_name(name)}",
                        lambda: self.undo_lost(lid, entry, took_life, match))
        if took_life and self.lives_left() == 0:
            # Remember the list (it may change before the pop-up). The 350 ms let the sound
            # and the counter update be seen before the pop-up covers the window.
            self.after(350, lambda: self.show_game_lost(lid))

    def show_game_lost(self, lid):
        """Pop-up when the last life is gone: reset the run or just dismiss it.

        lid: the id of the list whose lives ran out. Called by lose_life through after().
        It checks again first: nothing is shown if lives were switched off, another list
        is active, a life was restored meanwhile, or this pop-up is already open.
        """
        if (not self.lives_enabled or lid != self.active_list or self.lives_left() > 0
                or self.lost_dialog_open):
            return
        if self.rolling:                         # a roll was started right away: show it after
            self.after(400, lambda: self.show_game_lost(lid))
            return
        # lost_dialog_open (set to False in app.py) stops a second copy of this pop-up.
        # try/finally makes sure the flag is cleared again even if the dialog fails.
        self.lost_dialog_open = True
        self.sound.play("game_lost")                 # the dark sting (sound.py)
        try:
            reset = self.ask("Game Lost",
                             f"You have no lives left on \u201c{self.cur_list['name']}\u201d.\n"
                             "The run is over. Reset it to start again, or dismiss this message.",
                             ok="Reset", cancel="Dismiss", danger=True)
        finally:
            self.lost_dialog_open = False
        # The dialog may have stayed open for a long time: only reset if the same list is
        # still active, so a different list is never reset by mistake.
        if reset and lid == self.active_list:
            self.reset_run()

    def undo_lost(self, lid, entry=None, took_life=True, match=None):
        """Undo of Lost!: removes the loss from the history (entry, made by log_game) and from
        the run's save file (match, made by add_match) and, if
        the loss took a life (took_life), gives it back on list lid - the list it was lost
        on, even if another list is open now. Saves and updates the buttons."""
        self.unlog_game(entry)
        if match is not None:
            self.remove_match(lid, match)
        lst = self.lists.get(lid)
        if took_life and lst is not None and lst["lost"] > 0:
            lst["lost"] -= 1
            self.forget_run(lid, "lost")     # a "lost" run in the history is taken back
        self.save_state()
        self.update_buttons()

    # ---------- The Undo bar (after Won!, Lost! and Exclude) ----------
    def offer_undo(self, text, action):
        """Shows the Undo bar over the bottom of the grid with text, for self.undo_seconds
        (Settings > Gameplay > Undo; 6 by default). Does nothing while Undo is switched off.

        action: called (without arguments) if the user clicks Undo or presses Ctrl+Z while
        the bar is shown. A new offer replaces the old one (only the last step can be undone).
        """
        if not self.undo_enabled:
            return
        self.undo_action = action
        bar = self.undo_bar
        if bar is None:
            return
        try:
            bar.show(text)
            # Bottom centre of the grid area, 16 px above its lower edge.
            bar.place(relx=0.5, rely=1.0, anchor="s", y=-px(16))
            # On a Canvas, .lift() means "raise a drawn item", so the widget version is used:
            # it puts the bar above the grid canvas.
            tk.Misc.lift(bar)
        except tk.TclError:
            return
        if self.undo_job is not None:
            self.after_cancel(self.undo_job)
        self.undo_job = self.after(int(self.undo_seconds * 1000), self.hide_undo)

    def hide_undo(self):
        """Hides the Undo bar; the step can no longer be undone."""
        self.undo_action = None
        if self.undo_job is not None:
            try:
                self.after_cancel(self.undo_job)
            except (tk.TclError, ValueError):
                pass
            self.undo_job = None
        try:
            if self.undo_bar is not None:
                self.undo_bar.place_forget()
        except tk.TclError:
            pass

    def undo_last(self, event=None):
        """The Undo button or Ctrl+Z: undoes the step the bar offers (if any) and hides it.

        Ignored while rolling. event: given by the Ctrl+Z key binding, not used.
        """
        action = self.undo_action
        if action is None or self.rolling:
            return
        self.hide_undo()
        action()
        self.sound.play("undo")

    # ---------- The run history (shown in the Statistics window, history.py) ----------
    def note_run_start(self):
        """Remembers when the open list's run began: at the first Won! or Lost! after a
        reset (or ever). Does nothing while a run is already going on."""
        if self.cur_list.get("run_start") is None:
            self.cur_list["run_start"] = time.time()

    def end_run(self, result):
        """Writes the open list's run into the history: result is "won" (all completed),
        "lost" (no lives left) or "reset" (given up). The list's run is over afterwards, so
        the next Won! or Lost! starts a new one. The caller saves. Nothing is written while
        the history is switched off.

        Each entry holds: lid and list (the list's id and name), result, done and total
        (completed / characters in play), lost and lives (lives lost / lives at the start,
        lives None when lives were off), start and end (seconds since 1970).
        """
        lst = self.cur_list
        now = time.time()
        # The start must be read before it is cleared, or every run would last 0 minutes.
        start = lst.get("run_start") or now
        lst["run_start"] = None
        if lst["run"] and result != "reset":         # also in its save file (Reset: close_run)
            lst["run"]["result"], lst["run"]["end"] = result, now
        if not self.history_enabled:
            return
        self.runs.append({
            "lid": self.active_list, "list": lst["name"], "result": result,
            "done": len(self.done_set()), "total": len(self.characters),
            "lost": lst["lost"], "lives": self.lives_max if self.lives_enabled else None,
            "start": start, "end": now})
        if sum(1 for r in self.runs if r.get("lid") == self.active_list) > HISTORY_MAX:
            self.runs = self.cap_per_list(self.runs, HISTORY_MAX)   # this list's oldest go
        self.save_history(self.active_list)
        self.refresh_history_window()

    def forget_run(self, lid, result):
        """Takes back the newest history entry if it is a `result` of list lid - used when the
        step that ended the run is undone (Undo completed, Undo/Restore a life). The run
        then goes on: its start time comes back, and its save file is open again."""
        run = self.lists[lid]["run"] if lid in self.lists else None
        if run and run["result"] == result:
            run["result"] = run["end"] = None
        if self.runs and self.runs[-1].get("lid") == lid and self.runs[-1]["result"] == result:
            entry = self.runs.pop()
            if lid in self.lists:
                self.lists[lid]["run_start"] = entry.get("start")
            self.save_history(lid)
            self.refresh_history_window()

    def restore_life(self):
        """Gives back one life (menu of the lives counter: "Restore a Life")."""
        if self.lost > 0:
            self.cur_list["lost"] -= 1
            self.forget_run(self.active_list, "lost")
            self.save_state()
            self.update_buttons()

    def reset_lives(self):
        """Gives back all lives of the active list (menu of the lives counter)."""
        self.cur_list["lost"] = 0
        run = self.cur_list["run"]
        if run and run["result"] == "lost":          # it goes on
            run["result"] = run["end"] = None
        self.save_state()
        self.update_buttons()

    def open_lives_menu(self, x, y):
        """Click on the lives counter: take back a mistaken Lost! or start over.

        x, y: screen position for the menu (just below the counter). Called by the
        LivesPanel in widgets.py.
        """
        if self.rolling or not self.lives_enabled:
            return
        menu = self.make_menu()
        menu.add_command(label="Restore a Life", command=self.restore_life,
                         state="normal" if self.lost > 0 else "disabled")
        menu.add_command(label=f"Reset Lives ({self.lives_max})", command=self.reset_lives,
                         state="normal" if self.lost > 0 else "disabled")
        self.popup_menu(menu, x, y)

    def set_lives_enabled(self, on):
        """Switches the lives feature on or off (Settings switch or the heart on the portrait).

        Saves, updates the buttons, the Settings card and the portrait (whose heart button
        shows the on/off state).
        """
        self.lives_enabled = bool(on)
        self.save_state()
        self.update_buttons()
        self.update_lives_card()
        self.portrait.redraw()

    def set_completion_enabled(self, on):
        """Switches completion tracking on or off (Settings switch or the trophy button).

        The completed characters are kept while it is off; they are only hidden and not
        counted (is_done is False then). Saves and redraws everything plus the Settings card.
        """
        self.completion_enabled = bool(on)
        self.save_state()
        self.refresh_all()
        self.update_completion_card()

    def toggle_shortcut(self, kind):
        """The little heart / trophy buttons on the portrait.

        kind: "lives" for the heart; anything else means the trophy (completion). Called by
        the portrait widget (widgets.py) when one of the two is clicked. Plays an on/off sound.
        """
        if self.rolling:
            return
        if kind == "lives":
            self.set_lives_enabled(not self.lives_enabled)
            self.sound.play("lives_on" if self.lives_enabled else "lives_off")
        else:
            self.set_completion_enabled(not self.completion_enabled)
            self.sound.play("trophy_on" if self.completion_enabled else "trophy_off")

    def change_lives_max(self, delta):
        """Changes the number of lives by delta (+1 or -1): the + and - buttons in Settings.

        The number stays between 1 and 99. It is one setting for all lists.
        """
        value = max(1, min(99, self.lives_max + delta))
        if value != self.lives_max:
            self.lives_max = value
            self.save_state()
            self.update_buttons()
            self.update_lives_card()

    def can_reset(self):
        """True if Reset has something to do: completed characters or lost lives.

        Used by update_buttons (grid.py) to enable or grey out the Reset button.
        """
        return ((self.completion_enabled and bool(self.done_set()))
                or (self.lives_enabled and self.lost > 0))

    def reset_run(self):
        """Progress of the current list back to zero (completed characters and lives).

        Completed characters are only cleared while completion tracking is on, so switching
        it off keeps the progress safe. Called after the user confirmed (reset_progress or
        the Game lost pop-up). Saves, redraws and plays the reset sound. A pending Undo is
        dropped, because it would no longer make sense after a reset.
        """
        self.hide_undo()
        if self.cur_list.get("run_start") is not None:
            self.end_run("reset")            # a run given up before it was won or lost
        self.close_run(self.active_list)     # its save file becomes a past run (saves.py)
        self.cur_list["run_start"] = None
        self.cur_list["lost"] = 0
        if self.completion_enabled:
            self.completed.clear()
        self.save_state()
        self.refresh_all()
        self.sound.play("reset")

    def reset_progress(self):
        """The Reset button: asks for confirmation, then calls reset_run.

        The question names exactly what will be reset (it depends on which features are on).
        """
        if self.rolling or not self.can_reset():
            return
        parts = []
        if self.completion_enabled:
            parts.append("mark all characters of this list as not completed")
        if self.lives_enabled:
            parts.append("restore its lives")
        # danger=True: red OK button, and Enter does not confirm (see ask in dialogs.py).
        if self.ask("Reset Progress",
                    f"Set the progress of \u201c{self.cur_list['name']}\u201d back to zero?\n"
                    "This will " + " and ".join(parts) + ".",
                    ok="Reset", cancel="Cancel", danger=True):
            self.reset_run()

    def toggle_completed(self, name):
        """Selects the character name and presses Won! (or "Undo Won") for it.

        Called by a double-click on a grid card and by "Won!" / "Undo Won" in the card's
        right-click menu (grid.py). It uses the same method as the button (complete_action),
        so both ways behave exactly alike: the history entry, the sound, the confetti and the
        Congratulations pop-up after the last character.
        """
        if self.rolling or name not in self.characters:
            return
        self.current = self.shown = name
        self.complete_action()
