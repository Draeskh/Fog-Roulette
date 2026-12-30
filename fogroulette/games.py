"""Fog Roulette - Games: the drop-down in the upper left corner that shows only one game.

WHAT THIS FILE IS FOR
The resource file of a location can say which game it belongs to ("game": "Dead by Daylight", see
resources.py). Every game found that way is an entry in the drop-down, after All Games. With a game
chosen, only its resources are in play, and only lists with something of it are offered. Two spellings
that only differ in capitals, spaces or signs are the same game (plain in resources.py).

A game is only a view. The lists, their excluded characters and their progress stay the same ones, so
a character that was completed is completed in All Games too.

HOW IT CONNECTS
- scan_folder (locations.py) calls read_games after every scan.
- What asks in_game: play_pool and all_files (state.py), the list menu and the Excluded window (lists.py)
  and the Excluded button (grid.py). list_usable (resource_window.py) asks list_in_game.
- The choice is saved in state.json ("game"). While no location of that game can be read it is
  kept, and everything is shown.
"""
import tkinter as tk

from .resources import plain
from .theme import px
from .widgets import fit_text


class GamesMixin:
    """Part of the FogRoulette window class: which game is shown."""

    def read_games(self):
        """Collects the games of all locations that are read right now: self.game_names {key: name} in
        alphabetical order, self.game_locs {key: {location ids}}."""
        names, self.game_locs = {}, {}
        for loc_id, info in self.loc_info.items():
            name = " ".join(str(info.extras.get("game") or "").split())
            if name and info.state == "ok" and loc_id not in self.disabled_locs:
                key = plain(name) or name
                names.setdefault(key, name)
                self.game_locs.setdefault(key, set()).add(loc_id)
        self.game_names = dict(sorted(names.items(), key=lambda item: item[1].casefold()))

    @property
    def open_game(self):
        """The key of the game that is shown; "" for All Games."""
        return self.game if self.game in self.game_names else ""

    def in_game(self, ids, game=None):
        """Those of these ids that belong to a game (None: the one that is shown)."""
        game = self.open_game if game is None else game
        if not game:
            return list(ids)
        locs = self.game_locs[game]
        return [c for c in ids if self.char_loc.get(c) in locs]

    def list_in_game(self, lid, kinds):
        """Is something of these resource types from the game that is shown in this list?"""
        return not self.open_game or any(self.in_game(self.list_members(lid, kind)) for kind in kinds)

    def open_game_menu(self):
        """The drop-down: All Games and every game, with how much the open gamemode can show of it."""
        if self.rolling:
            return
        ids = [c for kind in self.mode.types() for c in self.resources[kind]]
        entries = [(name, lambda k=key: self.switch_game(k), key == self.open_game, str(len(self.in_game(ids, key))))
                   for key, name in [("", "All Games"), *self.game_names.items()]]
        entries += [None, ("Manage Locations\u2026", self.manage_locations, False, "")]
        self.open_dropdown(self.game_button, entries)

    def manage_locations(self):
        """Opens the Resources tab, where the resource files say which game a location is for."""
        self.open_settings()
        self.show_settings_tab("characters")

    def switch_game(self, key):
        """Shows another game ("": all). Ignored while rolling. The open list stays when it has
        something of the game, else the All list is opened (rebuild_active)."""
        if self.rolling or key == self.open_game or (key and key not in self.game_names):
            return
        self.hide_undo()                         # it could bring back what is not shown any more
        self.game = key
        self.clear_search()
        self.rebuild_active()
        self.shown = self.current
        self.save_state()
        self.refresh_all()
        self.grid_canvas.yview_moveto(0)
        self.refresh_archive_window()
        self.update_settings_info()
        self.refresh_lists_card()
        self.sound.play("game")
        self.mode.opened()

    def update_game_button(self):
        """The name on the drop-down, and grey while rolling. Called by update_buttons and when the
        header gets another width."""
        try:
            name = self.game_names.get(self.open_game, "All Games")
            width = int(self.game_button.cget("width")) - px(64)
            self.game_button.set_text(fit_text(name, self.f_list, width) + "  \u25be")
            self.game_button.set_enabled(not self.rolling)
        except tk.TclError:
            pass

    def other_games_note(self, progress):
        """A sentence for the question of the Reset button: Reset also takes the progress of
        characters that are not shown because they are from another game. "" when there is none."""
        ids = set(progress["completed"]) | set(progress["wins"])
        if ids - set(self.in_game(ids)):
            return "\n\nThis list also has progress of characters from other games. It is reset too."
        return ""
