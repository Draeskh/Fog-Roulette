r"""Fog Roulette - The gamemode "Roulette": the basic idea of the app.

WHAT THIS FILE IS FOR
Roll a character, play it, press Won! or Lost!. With Completion Progress on, a win completes
the character: it is ticked off and no longer rolled, until every character is completed.
With Lives on, every loss costs a life, and the run is over when none is left.

This file holds one class, Roulette. It is a Gamemode (gamemodes.py explains what that is and
which methods the app calls); how the next character is chosen is in picking.py. There is one object of it, app.modes["roulette"]. `self` is the
gamemode here, and `self.app` is the main window: self.app.ask() is a message box
(dialogs.py), self.app.save_state() saves (state.py), and so on.

Matchpoint Roulette (matchpoint.py) inherits from Roulette and changes some of its rules. The
counting of several wins per character (wins_needed) is here, because Checkpoint Roulette
(checkpoint.py) can use it as well. Small methods they replace are complete, uncomplete, win_sound,
celebrate, win_note, loss_takes_win and tracks.

MAIN PARTS (in the order they appear)
1. Settings (Lives, Completion Progress) with their cards in the Settings window, and the panel: the four buttons, the lives counter
   and the completion bar under the portrait.
2. The questions the app asks every gamemode: is_done, can_roll, shortcuts, the keys, the
   card menu.
3. Won!: complete_action(), mark_completed() (logs the win and, with Completion Progress
   on, completes the character), undo_completed() / undo_win(), and the Congratulations
   pop-up (show_all_done) when every character is completed. (The method names come from
   the time the button was called Completed.)
4. Lives: lose_life() (the Lost! button), the Game Lost pop-up (show_game_lost) and undo_lost.
5. The run for the Statistics: note_run_start, end_run (a run was won, lost or reset) and
   forget_run (the step that ended it was undone).
6. The menu of the lives counter, and switching lives / completion tracking on and off (also
   from the little heart and trophy buttons on the portrait, toggle_shortcut).
7. Resetting: reset_progress() asks first, reset_run() does it.
8. toggle_completed(): double-click or right-click menu on a card in the grid.

IMPORTANT IDEAS
- Pop-ups appear a moment after the click (after()). By then the user may have undone the
  step, or switched to another list or gamemode, so they check again (is_open in gamemodes.py).
- Progress is kept per list. self.progress(lid) is the one of a certain list; an Undo uses the
  list the step was made on, even when another one is open now.
- Almost every change ends with self.app.save_state() and with refresh_all() / update_buttons()
  (grid.py) to update what is on screen.
"""
import time
import tkinter as tk
from .config import HISTORY_MAX, new_check
from .picking import Picking
from .theme import BG, px
from .portrait import StatsPanel
from .widgets import LivesPanel, RoundButton


class Roulette(Picking):
    """The gamemode Roulette: a win completes a character, a loss costs a life."""
    key, name = "roulette", "Roulette"
    RESET_TEXT = "mark all characters of this list as not completed"     # what Reset does
    done_is_final = False    # True: a completed character cannot lose any more (Lost! is grey)

    def __init__(self, app):
        """Sets the default settings; load_settings replaces them with the saved ones."""
        super().__init__(app)
        self.last_enter = 0.0               # when Enter was pressed last (on_enter)
        self.done_job = None                # the after() id of a planned Congratulations pop-up
        self.lives_enabled = False          # setting: count lives
        self.lives_max = 3                  # setting: how many lives a list starts with
        self.completion_enabled = True      # setting: progress bar; Won! also completes
        self.lost_dialog_open = False       # the Game Lost pop-up is open right now

    # ---------- 1. Settings and the panel ----------
    def load_settings(self, data):
        """Takes over the saved settings (state.json: "gamemodes" > "roulette")."""
        self.load_picking(data)
        self.lives_enabled = bool(data.get("lives_enabled", False))
        self.completion_enabled = bool(data.get("completion_enabled", True))
        try:
            self.lives_max = max(1, min(99, int(data.get("lives_max", 3))))   # 1..99 lives
        except (TypeError, ValueError):
            pass

    @property
    def tracks(self):
        """Wins complete characters while Completion Progress is on."""
        return self.completion_enabled

    def setting_cards(self):
        """The cards in Settings > Gameplay: Lives and Completion Progress."""
        return self.picking_cards() + [self.lives_card(), {
            "title": "Completion Progress", "switch": ("completion_enabled", self.set_completion_enabled),
            "text": "Track which characters you have completed: Won! also ticks the character off, "
                    "and the progress bar under the buttons is active. While it is off the bar is "
                    "greyed out, Won! only records the win, and every character can be rolled. "
                    "(Shortcut: the trophy on the portrait.)"}]

    def lives_card(self, loss="Lost! also takes one life."):
        """The Lives card. loss: the sentence that says when a life is lost."""
        return {"title": "Lives", "switch": ("lives_enabled", self.set_lives_enabled),
                "number": ("Lives per List", "lives_max", self.change_lives_max),
                "text": f"Count lives while you play: the counter under the buttons is active and {loss} "
                        "Every list has its own lives; Reset gives them back. Click the counter to "
                        "restore a life. (Shortcut: the heart on the portrait.)"}

    def settings_data(self):
        """The settings as plain data for state.json."""
        return {"lives_enabled": self.lives_enabled, "lives_max": self.lives_max,
                "completion_enabled": self.completion_enabled, **self.picking_data()}

    def build(self, parent):
        """Makes the panel, top to bottom: the 2x2 buttons, the lives counter and the completion
        bar. Lives and completion are always shown; they are greyed out while switched off."""
        self.build_buttons(parent)
        self.lives_panel = LivesPanel(parent, self)
        self.lives_panel.pack(fill="x", pady=(px(14), 0))
        self.stats = StatsPanel(parent)
        self.stats.pack(fill="x", pady=(px(14), 0))

    def build_buttons(self, parent):
        """The four buttons: Roll, Won!, Lost! and Reset."""
        btns = tk.Frame(parent, bg=BG)
        btns.pack(fill="x", pady=(px(14), 0))
        # Two equal columns and rows: uniform= makes the grid give them exactly the same size.
        for i in range(2):
            btns.columnconfigure(i, weight=1, uniform="col")
            btns.rowconfigure(i, weight=1, uniform="row")
        # Half the space between two buttons; each button gets it on its inner side.
        gap = px(5)
        self.roll_button = RoundButton(btns, "Roll", self.press_roll, "primary", height=px(48))
        self.roll_button.grid(row=0, column=0, sticky="nsew", padx=(0, gap), pady=(0, gap))
        self.complete_button = RoundButton(btns, "Won!", self.complete_action, "success",
                                           height=px(48))
        self.complete_button.grid(row=0, column=1, sticky="nsew", padx=(gap, 0), pady=(0, gap))
        self.lost_button = RoundButton(btns, "Lost!", self.lose_life, "lost", height=px(48))
        self.lost_button.grid(row=1, column=0, sticky="nsew", padx=(0, gap), pady=(gap, 0))
        self.reset_button = RoundButton(btns, "Reset", self.reset_progress, "danger", height=px(48))
        self.reset_button.grid(row=1, column=1, sticky="nsew", padx=(gap, 0), pady=(gap, 0))

    def setting_matters(self, attr):
        """The number of lives only matters while Lives are on."""
        return super().setting_matters(attr) and (attr != "lives_max" or self.lives_enabled)

    def update_buttons(self, busy):
        """Sets the text and the state of the four buttons and refreshes the lives counter.

        busy: a roll is running, then every button is grey, so nothing can change under the
        animation.
        """
        self.roll_button.set_text("Rolling..." if busy else self.roll_text())
        self.roll_button.set_enabled(self.can_press_roll() and not busy)
        done = self.current is not None and self.is_done(self.current)
        # Won! logs a win (and completes the character while Completion Progress is on); on a
        # completed character the same button takes the win back, with a different colour.
        # Both Won! and Lost! need a selected character; Lost! also needs a life left while
        # Lives are on. They work with Lives and Completion Progress switched off.
        picked = not busy and self.current is not None
        self.complete_button.set_text("Undo Won" if done else "Won!")
        self.complete_button.set_kind("neutral" if done else "success")
        self.complete_button.set_enabled(picked)
        self.lost_button.set_enabled(picked and (not self.lives_enabled or self.lives_left() > 0)
                                     and not (done and self.done_is_final))
        self.reset_button.set_enabled(not busy and self.can_reset())
        self.refresh_lives()

    def update_progress(self):
        """Feeds the completion bar (StatsPanel in portrait.py): on/off and "done / total"."""
        self.stats.set_enabled(self.completion_enabled)
        self.stats.set_progress(len(self.done_set()), len(self.playing))

    # ---------- 2. What the app asks ----------
    def is_done(self, name):
        """Shown as completed (always false while the completion progress is switched off).

        Used by the grid, the portrait and Roll to decide how a character is drawn and whether
        it can still be picked. The completed marks stay saved while the setting is off.
        """
        return self.tracks and name in self.completed

    def run_lives(self):
        """How many lives a run starts with; None while Lives are off."""
        return self.lives_max if self.lives_enabled else None

    def shortcuts(self):
        """The trophy (completion) on the right and the heart (lives) to its left."""
        return [("completion", self.completion_enabled), ("lives", self.lives_enabled)]

    def on_space(self):
        """Space: Roll / Reroll, or Next."""
        self.last_enter = 0.0                # (Enter was let go)
        self.press_roll()

    def on_enter(self):
        """Enter: Won! (never takes a win back). Windows repeats a key that is held down; those
        repeats are ignored (the first comes after up to a second), or holding Enter would add win
        after win."""
        now = time.monotonic()
        held, self.last_enter = now - self.last_enter < 1.1, now
        if not held:
            self.mark_completed()

    def on_double_click(self, name):
        """A double-click on a card: Won! or "Undo Won" for it."""
        self.toggle_completed(name)

    def add_card_entries(self, menu, name):
        """The card menu starts with Won! or "Undo Won", and "Undo Last Win" for a character that
        has only some of its wins."""
        menu.add_command(label="Undo Won" if self.is_done(name) else "Won!",
                         state="normal" if self.can_select(name) else "disabled",
                         command=lambda: self.toggle_completed(name))
        if self.wins_needed and not self.is_done(name) and self.progress()["wins"].get(name):
            menu.add_command(label="Undo Last Win", command=lambda: self.undo_last_win(name))

    def undo_last_win(self, name):
        """Takes back the last win of a character that is not completed yet (card menu)."""
        if self.app.rolling or not self.progress()["wins"].get(name):
            return
        lid = self.list_id
        self.undo_win(lid, name, self.newest_game(lid, name, "won"))

    def shown_wins(self, name):
        """With several wins per character (wins_needed): the wins to show for this one. A completed
        one always has all it needs, also when the number was changed afterwards."""
        prog = self.progress()
        if name in prog["completed"]:
            return self.wins_needed
        return min(prog["wins"].get(name, 0), self.wins_needed)

    def card_badge(self, name):
        """"2/3" on the card of a character with some, but not all, of its wins."""
        wins = self.shown_wins(name) if self.wins_needed else 0
        return f"{wins}/{self.wins_needed}" if wins and not self.is_done(name) else None

    def opened(self):
        """What a newly opened gamemode does: see complete_ready, and opened in picking.py."""
        self.complete_ready()
        super().opened()

    def complete_ready(self):
        """Completes the characters of the open list that have enough wins since the wins needed
        were lowered. When these were the last ones, the run is won."""
        prog = self.progress()
        ready = [c for c, n in prog["wins"].items()
                 if self.wins_needed and n >= self.wins_needed and c not in prog["completed"]]
        if not ready:
            return
        for name in ready:
            self.complete(prog, name)
        if self.all_done() and prog["run_start"] is not None:
            self.end_run("won")
            lid = self.list_id
            self.app.after(900, lambda: self.show_all_done(lid))
        self.app.save_state()
        self.app.refresh_all()

    # ---------- 3. Won! ----------
    def complete_action(self):
        """The Won! button under the portrait.

        With Completion Progress on and the selected character already completed, the
        button reads "Undo Won" and takes the win back (undo_completed). Otherwise it is
        Won! (mark_completed).
        """
        if (self.tracks and self.current is not None
                and self.current in self.completed):
            self.undo_completed()
        else:
            self.mark_completed()

    def undo_completed(self):
        """The "Undo Won" button: takes back the selected character's win.

        Called by complete_action (and by a double-click on a completed card). Marks the
        character as not completed and removes its newest win on this list from the history.
        """
        if (self.app.rolling or not self.tracks or self.current is None
                or self.current not in self.completed):
            return
        lid, name = self.list_id, self.current
        self.undo_win(lid, name, self.newest_game(lid, name, "won"))

    def undo_win(self, lid, name, entry):
        """Takes back a win of character name on list lid: the history entry (entry, made by
        log_game; may be None), the completed mark and a run that the win had finished.
        Used by "Undo Won" and by the Undo bar after Won!. Saves and redraws."""
        self.app.hide_undo()
        self.app.unlog_game(entry)
        self.app.remove_match(self, lid, char=name)
        self.match_undone("won", name)
        prog = self.progress(lid)
        if prog is not None and self.uncount_win(prog, name):
            self.forget_run(lid, "won")     # a "won" run just recorded is taken back
        self.return_to(lid, name)
        self.app.save_state()
        self.app.refresh_all()

    def count_win(self, prog, name):
        """A win of character name counts for the progress prog. It completes the character; in a
        gamemode with several wins per character (wins_needed) only the last one does."""
        if self.wins_needed:
            prog["wins"][name] = prog["wins"].get(name, 0) + 1
            if prog["wins"][name] < self.wins_needed:
                return
        self.complete(prog, name)

    def uncount_win(self, prog, name):
        """The opposite of count_win. True when the character was completed before."""
        done = name in prog["completed"]
        if not self.wins_needed:             # one win is enough: the wins do not matter
            self.uncomplete(prog, name)
            return done
        wins = prog["wins"].pop(name, 0)
        if done:
            # The number may have been changed since: a completed one counts as having all it
            # needs (shown_wins), so one win back leaves it with one win missing.
            wins = self.wins_needed
            self.uncomplete(prog, name)
        if wins > 1:
            prog["wins"][name] = wins - 1
        return done

    def complete(self, prog, name):
        """Character name is completed (checkpoint.py does more here)."""
        prog["completed"].add(name)

    def uncomplete(self, prog, name):
        """Character name is open again."""
        prog["completed"].discard(name)


    def newest_game(self, lid, name, result):
        """The newest history entry of character name with this result on list lid, or None."""
        for g in reversed(self.app.games):
            if g["mode"] == self.key and g.get("lid") == lid and g["char"] == name and g["result"] == result:
                return g
        return None

    def mark_completed(self):
        """Won!: the selected character won a game.

        Called by the Won! button (through complete_action), the Enter key and a double-click
        on a card. It always writes a win into the history (when the history is on). With
        Completion Progress on it also marks the character as completed, and when this was
        the last open character the run is won and the Congratulations pop-up appears a
        little later. Saves, redraws, plays the "complete" sound and the animation, and
        offers Undo.
        """
        name = self.current
        if self.app.rolling or name is None:
            return
        if self.tracks and name in self.completed:
            return                           # already won (the button says "Undo Won")
        lid = self.list_id
        entry = self.app.log_game("won", name)
        self.app.add_match(self, "won", name)          # into the run's save file (saves.py)
        self.match_played("won", name)
        won_all = False
        after = self.order_next() if self.picking == "order" else None      # (before the win counts)
        if self.tracks:
            self.count_win(self.progress(), name)
            self.note_run_start()
            won_all = name in self.completed and self.all_done()
            if won_all:
                self.end_run("won")          # (saved by the save_state below)
        self.app.save_state()
        self.app.refresh_all()
        self.app.sound.play(self.win_sound(name))
        seconds = self.celebrate(name)
        self.app.offer_undo(f"Won with {self.app.shown_name(name)}{self.win_note(name)}",
                        lambda: self.undo_win(lid, name, entry))
        self.came_after = (lid, name, after) if self.tracks and self.is_done(name) else None
        self.go_on(seconds)
        if won_all:
            # Remember which list this was: by the time the pop-up is due, the user may
            # have switched to another list. The animation plays first.
            # (Only once, also when the win was undone and entered again quickly.)
            if self.done_job is not None:
                self.app.after_cancel(self.done_job)
            self.done_job = self.app.after(max(900, round(seconds * 1000)), lambda: self.show_all_done(lid))

    def celebrate(self, name):
        """What the portrait shows after a win: the animation for a completed character. A win that
        is only a part of what it needs moves the small bar. Returns the length in seconds."""
        if self.wins_needed and not self.is_done(name):
            self.app.portrait.wins_changed(+1)
            return 0
        return self.app.animate("complete")

    def win_sound(self, name):
        """The sound of a win that was just counted: "won", or "partial_win" when it was only a part
        of what completes the character."""
        return "partial_win" if self.wins_needed and not self.is_done(name) else "won"

    def win_note(self, name):
        """More about a win for the Undo bar, after the character's name: " (2 of 3)"."""
        return f" ({self.shown_wins(name)} of {self.wins_needed})" if self.wins_needed else ""

    def all_done(self):
        """True when every character in play is completed (and there is at least one)."""
        return bool(self.playing) and len(self.done_set()) == len(self.playing)

    def show_all_done(self, lid):
        """Only if it is still true (it may have been undone in the meantime).

        Shows the Congratulations pop-up. lid is the id of the list that was completed;
        the pop-up is skipped if another list is active now, or if completion tracking was
        switched off, or if a character is no longer completed. Called by mark_completed
        through after().
        """
        self.done_job = None
        if self.is_open(lid) and self.tracks and self.all_done():
            self.app.sound.play("all_done")              # the small fanfare (sound.py)
            self.app.ask("Congratulations", "You completed every character!")

    # ---------- 4. Lives ----------
    @property
    def lost(self):
        """How many lives have been lost on the active list (each list counts its own).

        A property: read it like a variable (self.lost), without brackets.
        """
        return self.progress()["lost"]

    def lives_left(self):
        """How many lives are left on the active list (never below 0)."""
        # max(0, ...) matters: lives_max can be lowered in Settings below what was lost.
        return max(0, self.lives_max - self.lost)

    def refresh_lives(self):
        """Updates the lives counter under the buttons. Called by update_buttons."""
        self.lives_panel.set_lives(self.lives_left(), self.lives_max, self.lives_enabled)

    def lose_life(self):
        """Lost!: the selected character lost a game.

        Always writes a loss into the history (when the history is on). With Lives on it
        also takes one life from the open list; when the last life is gone the run is lost
        and the Game lost pop-up appears a moment later (show_game_lost). Needs a selected
        character, and with Lives on at least one life left. Saves, updates the buttons,
        plays a sound and offers Undo.
        """
        name = self.current
        if self.app.rolling or name is None:
            return
        if self.lives_enabled and self.lives_left() <= 0:
            return
        if self.done_is_final and self.is_done(name):
            return
        self.cancel_go_on()
        lid = self.list_id
        entry = self.app.log_game("lost", name)
        match = self.app.add_match(self, "lost", name)  # into the run's save file (saves.py)
        self.match_played("lost", name)
        took_win = self.loss_takes_win(name)
        if took_win:
            self.uncount_win(self.progress(), name)
        took_life = self.lives_enabled and not took_win
        if took_life:
            self.progress()["lost"] += 1
            self.note_run_start()
            if self.lives_left() == 0:
                self.end_run("lost")
        self.app.save_state()
        self.app.refresh_all() if took_win else self.app.update_buttons()
        self.app.sound.play("lost")
        seconds = 0
        if took_win:
            self.app.portrait.wins_changed(-1)          # the win drains out of the wins bar
        else:
            seconds = self.app.animate("lost")
        self.app.offer_undo(f"Lost with {self.app.shown_name(name)}",
                        lambda: self.undo_lost(lid, entry, took_life, match, took_win and name))
        if took_life and self.lives_left() == 0:
            # Remember the list (it may change before the pop-up). The sound, the
            # counter and the animation come first, before the pop-up covers the window.
            self.app.after(max(350, round(seconds * 1000)), lambda: self.show_game_lost(lid))

    def loss_takes_win(self, name):
        """Does a loss with character name take one of its wins instead of a life? Never in
        Roulette (matchpoint.py: Losses Cost Wins)."""
        return False

    def show_game_lost(self, lid):
        """Pop-up when the last life is gone: reset the run or just dismiss it.

        lid: the id of the list whose lives ran out. Called by lose_life through after().
        It checks again first: nothing is shown if lives were switched off, another list
        is active, a life was restored meanwhile, or this pop-up is already open.
        """
        if (not self.lives_enabled or not self.is_open(lid) or self.lives_left() > 0
                or self.lost_dialog_open):
            return
        if self.app.rolling:                         # a roll was started right away: show it after
            self.app.after(400, lambda: self.show_game_lost(lid))
            return
        # lost_dialog_open (set to False in __init__) stops a second copy of this pop-up.
        # try/finally makes sure the flag is cleared again even if the dialog fails.
        self.lost_dialog_open = True
        self.app.sound.play("game_lost")                 # the dark sting (sound.py)
        try:
            reset = self.app.ask("Game Lost",
                             f"You have no lives left on \u201c{self.play_list['name']}\u201d.\n"
                             "The run is over. Reset it to start again, or dismiss this message.",
                             ok="Reset", cancel="Dismiss", danger=True)
        finally:
            self.lost_dialog_open = False
        # The dialog may have stayed open for a long time: only reset if the same list is
        # still active, so a different list is never reset by mistake.
        if reset and self.is_open(lid):
            self.reset_run()

    def undo_lost(self, lid, entry=None, took_life=True, match=None, win_of=None):
        """Undo of Lost!: removes the loss from the history (entry, made by log_game) and from
        the run's save file (match, made by add_match) and, if
        the loss took a life (took_life), gives it back on list lid - the list it was lost
        on, even if another list is open now. win_of: the character that lost a win instead, or
        None. Saves and updates the buttons."""
        self.app.unlog_game(entry)
        if match is not None:
            self.app.remove_match(self, lid, match)
            self.match_undone("lost", None)
        prog = self.progress(lid)
        if took_life and prog is not None and prog["lost"] > 0:
            prog["lost"] -= 1
            self.forget_run(lid, "lost")     # a "lost" run in the history is taken back
        if win_of and prog is not None:
            self.count_win(prog, win_of)
        self.app.portrait.player.stop()      # (the animation of the loss, if it still runs)
        self.app.save_state()
        self.app.refresh_all() if win_of else self.app.update_buttons()

    # ---------- 5. The run (shown in the Statistics window, history.py) ----------
    def note_run_start(self):
        """Remembers when the open list's run began: at the first Won! or Lost! after a
        reset (or ever). Does nothing while a run is already going on."""
        if self.progress()["run_start"] is None:
            self.progress()["run_start"] = time.time()

    def end_run(self, result):
        """Writes the open list's run into the history: result is "won" (all completed),
        "lost" (no lives left) or "reset" (given up). The list's run is over afterwards, so
        the next Won! or Lost! starts a new one. The caller saves. Nothing is written while
        the history is switched off.

        Each entry holds: mode (this gamemode's key), lid and list (the list's id and name),
        result, done and total (completed / characters in play), lost and lives (lives lost / lives at the start,
        lives None when lives were off), start and end (seconds since 1970), and what run_notes
        adds (checkpoint.py: checkpoints, reopened).
        """
        prog, lid = self.progress(), self.list_id
        now = time.time()
        # The start must be read before it is cleared, or every run would last 0 minutes.
        start = prog["run_start"] or now
        prog["run_start"] = None
        if prog["run"] and result != "reset":         # also in its save file (Reset: close_run)
            prog["run"]["result"], prog["run"]["end"] = result, now
        if not self.app.history_enabled:
            return
        self.app.runs.append({
            "mode": self.key, "lid": lid, "list": self.play_list["name"], "result": result,
            "done": len(self.done_set()), "total": len(self.playing),
            "lost": prog["lost"], "lives": self.run_lives(),
            "start": start, "end": now, **self.run_notes()})
        if len(self.app.history_runs(lid, self.key)) > HISTORY_MAX:
            self.app.runs = self.app.cap_per_list(self.app.runs, HISTORY_MAX)   # this list's oldest go
        self.app.save_history(lid, self.key)
        self.app.refresh_history_window()

    def forget_run(self, lid, result):
        """The step that ended the run of list lid with `result` ("won" or "lost") was undone
        (Undo Won, Undo, Restore a Life): the run goes on. Its start time comes back, its save
        file is open again, and its entry leaves the history. Does nothing when this run did not
        end that way; the entry of an earlier run stays."""
        prog = self.progress(lid)
        run = prog["run"] if prog else None
        if not run or run["result"] != result:
            return
        ended, prog["run_start"] = run["end"], run["start"]
        run["result"] = run["end"] = None
        # end_run wrote the same time into both. The newest run in memory may belong to another
        # gamemode or list: look for the newest one of this list.
        mine = self.app.history_runs(lid, self.key)
        if mine and mine[-1]["result"] == result and mine[-1]["end"] == ended:
            entry = mine[-1]
            prog["run_start"] = entry.get("start") or run["start"]
            self.app.runs = [r for r in self.app.runs if r is not entry]
            self.app.save_history(lid, self.key)
            self.app.refresh_history_window()

    # ---------- 6. The lives menu and the switches ----------
    def restore_life(self):
        """Gives back one life (menu of the lives counter: "Restore a Life")."""
        if self.lost > 0:
            self.progress()["lost"] -= 1
            self.forget_run(self.list_id, "lost")
            self.app.save_state()
            self.app.update_buttons()

    def reset_lives(self):
        """Gives back all lives of the active list (menu of the lives counter)."""
        self.progress()["lost"] = 0
        run = self.progress()["run"]
        if run and run["result"] == "lost":          # it goes on
            run["result"] = run["end"] = None
        self.app.save_state()
        self.app.update_buttons()

    def open_lives_menu(self, x, y):
        """Click on the lives counter: take back a mistaken Lost! or start over.

        x, y: screen position for the menu (just below the counter). Called by the
        LivesPanel in widgets.py.
        """
        if self.app.rolling or not self.lives_enabled:
            return
        menu = self.app.make_menu()
        menu.add_command(label="Restore a Life", command=self.restore_life,
                         state="normal" if self.lost > 0 else "disabled")
        menu.add_command(label=f"Reset Lives ({self.lives_max})", command=self.reset_lives,
                         state="normal" if self.lost > 0 else "disabled")
        self.app.popup_menu(menu, x, y)

    def set_lives_enabled(self, on):
        """Switches the lives feature on or off (Settings switch or the heart on the portrait).

        Saves, updates the buttons, the Settings card and the portrait (whose heart button
        shows the on/off state).
        """
        self.lives_enabled = bool(on)
        self.app.save_state()
        self.app.update_buttons()
        self.app.update_mode_cards()
        self.app.portrait.redraw()

    def set_completion_enabled(self, on):
        """Switches completion tracking on or off (Settings switch or the trophy button).

        The completed characters are kept while it is off; they are only hidden and not
        counted (is_done is False then). Saves and redraws everything plus the Settings card.
        """
        self.completion_enabled = bool(on)
        self.app.save_state()
        self.app.refresh_all()
        self.app.update_mode_cards()

    def toggle_shortcut(self, kind):
        """The little heart / trophy buttons on the portrait.

        kind: "lives" for the heart; anything else means the trophy (completion). Called by
        the portrait widget (portrait.py) when one of the two is clicked. Plays an on/off sound.
        """
        if self.app.rolling:
            return
        if kind == "lives":
            self.set_lives_enabled(not self.lives_enabled)
            self.app.sound.play("lives_on" if self.lives_enabled else "lives_off")
        else:
            self.set_completion_enabled(not self.completion_enabled)
            self.app.sound.play("trophy_on" if self.completion_enabled else "trophy_off")

    def change_lives_max(self, delta):
        """Changes the number of lives by delta (+1 or -1): the + and - buttons in Settings.

        The number stays between 1 and 99. It is one setting for all lists.
        """
        value = max(1, min(99, self.lives_max + delta))
        if value != self.lives_max:
            self.lives_max = value
            self.app.save_state()
            self.app.update_buttons()
            self.app.update_mode_cards()

    # ---------- 7. Resetting ----------
    def can_reset(self):
        """True if Reset has something to do: completed characters or lost lives.

        A character with some of its wins counts too (matchpoint.py). Used by update_buttons to enable or grey out the Reset button.
        """
        return ((self.tracks and bool(self.done_set() or self.progress()["wins"]))
                or (self.lives_enabled and self.lost > 0))

    def reset_run(self):
        """Progress of the current list back to zero (completed characters and lives).

        Completed characters are only cleared while completion tracking is on, so switching
        it off keeps the progress safe. Called after the user confirmed (reset_progress or
        the Game lost pop-up). Saves, redraws and plays the reset sound. A pending Undo is
        dropped, because it would no longer make sense after a reset.
        """
        self.app.hide_undo()
        if self.progress()["run_start"] is not None:
            self.end_run("reset")            # a run given up before it was won or lost
        self.app.close_run(self, self.list_id)     # its save file becomes a past run (saves.py)
        self.progress()["run_start"] = None
        self.progress()["lost"] = 0
        if self.tracks:
            self.completed.clear()
            self.progress()["wins"].clear()
            self.progress()["check"] = new_check()
        if self.picking == "order":              # it begins with the first character again
            self.app.current = self.app.shown = None
        self.app.save_state()
        self.app.refresh_all()
        self.app.sound.play("reset")
        self.follow_order(quiet=True)

    def reset_progress(self):
        """The Reset button: asks for confirmation, then calls reset_run.

        The question names exactly what will be reset (it depends on which features are on).
        """
        if self.app.rolling or not self.can_reset():
            return
        parts = []
        if self.tracks:
            parts.append(self.RESET_TEXT)
        if self.lives_enabled:
            parts.append("restore its lives")
        # danger=True: red OK button, and Enter does not confirm (see ask in dialogs.py).
        if self.app.ask("Reset Progress",
                    f"Set the progress of \u201c{self.play_list['name']}\u201d back to zero?\n"
                    "This will " + " and ".join(parts) + "." + self.app.other_games_note(self.progress()),
                    ok="Reset", cancel="Cancel", danger=True):
            self.reset_run()

    # ---------- 8. The grid ----------
    def toggle_completed(self, name):
        """Selects the character name and presses Won! (or "Undo Won") for it.

        Called by a double-click on a grid card and by "Won!" / "Undo Won" in the card's
        right-click menu. It uses the same method as the button (complete_action),
        so both ways behave exactly alike: the history entry, the sound, the animation and the
        Congratulations pop-up after the last character.
        """
        if self.app.rolling or name not in self.playing or not self.can_select(name):
            return
        self.app.current = self.app.shown = name
        self.complete_action()
