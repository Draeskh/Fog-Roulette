"""Fog Roulette - Playing, for every gamemode: the roll animation and the Undo bar.

This file holds GameMixin, one of the pieces the main window class FogRoulette (app.py) is
built from. `self` here is the main window, and the methods can call methods from the other
files (for example self.refresh_all() from grid.py or self.ask() from dialogs.py) and use
attributes that app.py creates (self.characters, self.rolling, self.portrait, self.sound ...).
What Won!, Lost! and the other buttons do belongs to the open gamemode, self.mode
(gamemodes.py; Roulette is in roulette.py).

Main parts, in order:
1. Rolling: start_roll() picks the winner first, then roll_tick() flips through a series
   of characters, slowing down, and finish_roll() lands on the winner. animate() plays the
   animation for a selected or completed character that is chosen in Settings.
2. The Undo bar: offer_undo shows it after Won!, Exclude (lists.py) and Lost!, undo_last runs
   the offered step backwards (the Undo button or Ctrl+Z), hide_undo removes it.

Important ideas:
- tkinter's after(ms, func, *args) asks tkinter to call func once, ms milliseconds later.
  It returns at once, and the window stays responsive in the meantime. The roll animation
  is a chain of after() calls: each step schedules the next one. Never use time.sleep() for
  this: the whole window would freeze.
- The list and the gamemode cannot be changed during a roll (their buttons are grey).
- self.current is the selected character of the active list in the open gamemode;
  self.shown is what the big portrait shows right now. They differ only while rolling.
"""
import random
import tkinter as tk
from .animations import CONFETTI_SECONDS, QUICK
from .theme import hue_colors, px


class GameMixin:
    """Part of the FogRoulette window class: the roll animation and the Undo bar.

    All methods run on the main thread (called by buttons, keys and after() timers).
    """

    def start_roll(self):
        """Starts a roll: called by the Roll / Reroll button and the Space key.

        Picks the final character right away, builds the list of characters the animation
        flips through, and starts the animation (roll_tick). While it runs, self.rolling is
        True, which makes most other actions do nothing and greys out the buttons.
        """
        # Space can be pressed while the button is greyed out, so check here too.
        if self.rolling or not self.mode.can_roll():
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
        for i in range(steps - 1):
            # Never the same character twice in a row, so every step visibly changes; the last
            # one before the winner is not the winner either (with only two that cannot be avoided).
            choice = [c for c in open_chars if c != prev]
            if i == steps - 2:
                choice = [c for c in choice if c != final] or choice
            prev = random.choice(choice)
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
        character was left). Plays the "land" sound and the chosen animation.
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
        self.animate("select")

    def animate(self, moment, quick=False):
        """Plays the animation the user chose in Settings > Appearance > Animations on the
        portrait. moment: "select" (a roll ended or a card was clicked), "complete", "lost" or
        "checkpoint".
        quick: the short version for a click. Returns its length in seconds (0 = no animation).

        "Confetti (Legacy)" is as it was in earlier versions: none after a click on a card.
        """
        key = getattr(self, f"{moment}_animation")
        if key == "off" or (key == "confetti" and quick):
            return 0
        if key == "confetti":
            self.portrait.burst(moment)
            return CONFETTI_SECONDS
        return self.portrait.animate(key, QUICK if quick else 1.0)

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
