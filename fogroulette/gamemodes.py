r"""Fog Roulette - Gamemodes: what a gamemode is, and the drop-down that switches between them.

WHAT THIS FILE IS FOR
A gamemode is a set of rules for playing: the buttons and bars under the main portrait, what
they do, its settings, and its own progress and Statistics. The app always has one open
gamemode (self.mode); the drop-down above the portrait changes it. Roulette (roulette.py) is
the first one, Matchpoint Roulette (matchpoint.py) the second, Checkpoint
Roulette (checkpoint.py) the third.

What a gamemode owns, and what it does not:
- its own: the panel under the portrait, the shortcut buttons on the portrait, what Space,
  Enter and a double-click do, its settings, and per list its progress (completed characters,
  lives, the run), its selected character, its save files and its Statistics;
- shared by all gamemodes: the characters, the lists with their members and excluded
  characters, the roll animation and the Undo bar (game.py), the sounds and the window.

THE PARTS
1. Gamemode: the base class. Every gamemode is a class that inherits from it. There is one
   object per gamemode (app.modes, by key), made at start-up. `self.app` is the main window.
2. ModesMixin: one piece of the main window class FogRoulette (app.py): the drop-down
   (open_mode_menu) and changing the gamemode (switch_mode).

HOW TO ADD A GAMEMODE
1. Make a new file with a class that inherits from Picking (picking.py: a Gamemode
   in which characters are rolled, played in order or picked freely; or from Roulette, to change only
   some of its rules). Give it a `key` (used in the saved files: never change it later) and a
   `name` (shown in the drop-down, and the name of its folders).
2. Fill in the methods below that say "each gamemode".
3. Add the class to GAMEMODES in app.py. The drop-down, the saves and statistics folders and
   backups then include it by themselves.

WHERE THE DATA IS
In memory each list's dict has "progress": {gamemode key: progress} (config.progress_of). On
disk: saves\<gamemode>\... (saves.py), statistics\<gamemode>\... (history.py), the settings of
every gamemode in state.json under "gamemodes", the open one under "gamemode" (state.py).
"""
import tkinter as tk
from .config import HINT_TEXT, progress_of
from .theme import px
from .widgets import fit_text


class Gamemode:
    """The base of every gamemode. One object per gamemode, for the whole run of the app.

    app: the main window (FogRoulette). panel: the frame with the gamemode's buttons and bars,
    made once by build(); only the panel of the open gamemode is shown.
    """
    key = ""            # used in saved files; must never change
    name = ""           # shown to the user
    wins_needed = 0     # wins that complete a character, when the gamemode counts them; else 0
    checkpoints = False # does it use the checkpoints (progress()["check"], checkpoint.py)?

    def __init__(self, app):
        """Called once at start-up, before the settings are read and the window is built."""
        self.app = app
        self.panel = None

    # ---------- Progress ----------
    def progress(self, lid=None):
        """This gamemode's progress on list lid (None = the open list): see
        config.new_progress. None when the list no longer exists."""
        lst = self.app.lists.get(lid or self.app.active_list)
        return None if lst is None else progress_of(lst, self.key)

    @property
    def completed(self):
        """The set of characters completed in this gamemode on the open list."""
        return self.progress()["completed"]

    @property
    def current(self):
        """The character selected in this gamemode on the open list, or None."""
        return self.progress()["current"]

    def select(self, name):
        """Makes name (or None) the selected character of the open list. app.current = name
        comes here; the caller saves and redraws."""
        self.progress()["current"] = name

    def is_open(self, lid):
        """True while this gamemode is open together with list lid. Pop-ups that appear a
        moment later check it, because the user may have switched meanwhile."""
        return self.app.mode is self and self.app.active_list == lid

    def is_done(self, name):
        """Each gamemode: is this character shown as completed (and no longer rolled)?"""
        return name in self.completed

    def done_set(self):
        """Completed characters that are in play (excluded ones don't count)."""
        return self.completed & set(self.app.characters)

    def run_lives(self):
        """Each gamemode: how many lives a run starts with, or None without lives. Written into
        the save file with every match (saves.py)."""
        return None

    def run_notes(self):
        """Each gamemode: more facts about the open list's run, added to its entry in the
        Statistics when it ends (end_run in roulette.py)."""
        return {}

    def risk_shown(self, name):
        """Each gamemode: is this completed character not safe yet? Its card gets an orange tick
        instead of a green one (checkpoint.py)."""
        return False

    @property
    def tracks(self):
        """Each gamemode: do wins complete characters right now? False: nothing counts as
        completed, and the grid cannot be sorted by it."""
        return True

    def opened(self):
        """Each gamemode: called when it is opened, when another list is opened in it, at
        start-up, and when the Settings window closes. For changes that wait until then."""

    # ---------- Settings ----------
    def load_settings(self, data):
        """Each gamemode: takes over its saved settings (data: a dict made by settings_data;
        may be empty or damaged, then the defaults stay)."""

    def settings_data(self):
        """Each gamemode: its settings as plain data for state.json."""
        return {}

    def setting_cards(self):
        """Each gamemode: its cards in Settings > Gameplay, top to bottom, as a list of dicts:
        title and text; switch=(attribute, set method) for an On/Off button; number=(label,
        attribute, change method) for a number with - and +; choice=(attribute, [(value, name)], set
        method) for a row of buttons, one of them chosen. The methods get the new state
        (True/False, the value) or the change (+1/-1). settings.py builds the cards (mode_card)."""
        return []

    # ---------- The panel under the portrait ----------
    def setting_matters(self, attr):
        """Each gamemode: False while the setting attr has no effect because of another one; its
        number or button is dimmed then."""
        return True

    def build(self, parent):
        """Each gamemode: makes its buttons and bars inside the frame parent (called once)."""

    def update_buttons(self, busy):
        """Each gamemode: sets the texts and states of its buttons. busy: a roll is running."""

    def update_progress(self):
        """Each gamemode: brings its bars up to date."""

    def can_roll(self):
        """Each gamemode: may a roll start now? (Space works even while a button is grey.)"""
        return bool(self.app.characters)

    def can_select(self, name):
        """Each gamemode: may the user select character name now (a click on its card, or Won! in
        the card menu)?"""
        return True

    def hint_text(self):
        """Each gamemode: the small tip above the grid."""
        return HINT_TEXT

    def pick_shortcut(self):
        """Each gamemode: the picture (shortcut_img) of the button in the lower left corner of the
        portrait that changes how characters are chosen (next_picking), or None."""
        return None

    def follow_order(self, quiet=False, to=None):
        """Each gamemode: characters played in order: selects the one whose turn it is. Called
        when the grid is sorted another way (picking.py)."""

    def side_shortcut(self):
        """Each gamemode: (kind, picture for shortcut_img, on) of one more button, to the right of
        that one, or None. A click calls toggle_shortcut(kind)."""
        return None

    def next_picking(self):
        """Each gamemode: a click on that button."""

    def select_refused(self):
        """Each gamemode: called after a click that can_select did not allow, to show why."""

    # ---------- The portrait ----------
    def shortcuts(self):
        """Each gamemode: the little round buttons in the lower right corner of the portrait, as
        [(kind, on)] from right to left. kind: a picture of shortcut_img (graphics.py)."""
        return []

    def toggle_shortcut(self, kind):
        """Each gamemode: a click on one of the shortcuts."""

    def status_text(self, done):
        """Each gamemode: the text below the name of the selected character. done: is_done."""
        return "Completed" if done else "Not completed yet"

    def empty_text(self):
        """Each gamemode: that text while no character is selected."""
        return "Press Roll to pick a character"

    def wins_bar(self, name):
        """Each gamemode: (wins, wins needed) of a character for the small bar under the status
        text, or None for no bar at all. name is None while nobody is selected."""
        return None

    def wins_bar_text(self, have, needed):
        """Each gamemode: the text on that small bar."""
        return f"{have} / {needed}  {'Win' if needed == 1 else 'Wins'}"

    def second_bar(self):
        """Each gamemode: (value, maximum, text) of one more bar below that one, or None."""
        return None

    def portrait_button(self):
        """Each gamemode: (kind, text, enabled) of a button above the shortcuts in the lower right
        corner, or None; the text may have two lines. A click calls toggle_shortcut(kind)."""
        return None

    def card_badge(self, name):
        """Each gamemode: a short text for the corner of a character's card, or None."""
        return None

    # ---------- Keys and the grid ----------
    def on_space(self):
        """Each gamemode: the Space key."""

    def on_enter(self):
        """Each gamemode: the Enter key."""

    def on_double_click(self, name):
        """Each gamemode: a double-click on the card of character name."""

    def add_card_entries(self, menu, name):
        """Each gamemode: adds its entries to the top of a card's right-click menu."""


class ModesMixin:
    """Part of the FogRoulette window class: the gamemode drop-down and switching."""

    def open_mode_menu(self):
        """The drop-down above the portrait: every gamemode, a check mark on the open one."""
        if self.rolling:
            return
        self.open_dropdown(self.mode_button, [
            (mode.name, lambda k=key: self.switch_mode(k), mode is self.mode, "")
            for key, mode in self.modes.items()])

    def switch_mode(self, key):
        """Opens another gamemode: its panel, its progress on the open list and its selected
        character. The list stays open. Ignored while rolling. Saves and redraws."""
        if self.rolling or key not in self.modes or self.modes[key] is self.mode:
            return
        self.mode = self.modes[key]
        self.show_mode_panel()
        self.rebuild_active()                    # the pick may have been excluded meanwhile
        self.shown = self.current
        self.save_state()
        self.refresh_all()
        self.sound.play("gamemode")
        self.mode.opened()

    def show_mode_panel(self):
        """Shows the panel of the open gamemode under the portrait and its name on the
        drop-down. The panel is packed before the portrait, so a large portrait can never push
        it out of the window."""
        for mode in self.modes.values():
            if mode is not self.mode:
                mode.panel.pack_forget()
        self.mode.panel.pack(side="bottom", fill="x", before=self.portrait)
        self.update_mode_button()

    def update_mode_button(self):
        """The name on the drop-down, and grey while rolling. Called by update_buttons."""
        try:
            self.mode_button.set_text(fit_text(self.mode.name, self.f_list, px(330)) + "  \u25be")
            self.mode_button.set_enabled(not self.rolling)
        except tk.TclError:
            pass
