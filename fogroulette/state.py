"""Fog Roulette - Saving and loading, backup & restore, and the problem log.

WHAT THIS FILE IS FOR
Everything the app remembers between runs goes through this file: your resource locations,
your lists with their progress, and all settings. It also holds the Backup / Restore
buttons of the Settings window and the "problem log" (errors.log) handling.

WHAT A MIXIN IS
StateMixin is not a window on its own. It is one "piece" of the big main window class
FogRoulette (app.py), which is built like this:
    class FogRoulette(WindowMixin, StateMixin, GridMixin, ..., tk.Tk)
Python glues all these classes together into one. So every method here runs with `self`
being the one main window, and can use attributes and methods that are defined in the other
files (for example self.ask() from dialogs.py or self.scan_folder() from locations.py).

MAIN PARTS (in the order they appear)
1. Loading:  load_state -> read_state_file -> apply_state -> load_lists.
   Called once at start-up by FogRoulette.__init__ (app.py), before the window is built.
   The character ids (characters.py) and the Statistics (history.py) are read by their
   own files.
2. Saving:   state_dict (what is saved) and save_state (writes state.json); the lists go into
             their own files (list_entry, save_lists, read_list_files).
   save_state is called after almost every change (a click on Won!, a setting...).
3. Small list helpers used everywhere: list_members, rebuild_active, is_done, done_set.
4. The problem log: report_callback_exception (catches unexpected errors), open_log,
   clear_log, update_log_card.
5. Backup & Restore: backup_dialog, backup_data, restore_dialog, apply_backup.
The saved state also holds the font choice (font_family, font_bold; applied at start-up
only). The Statistics are in files of their own (history.py).

THE FILES ON DISK (paths come from config.py; APP_DIR is the folder FogRoulette in %APPDATA%)
- state.json       the saved state. It is written "safely" by config.write_json_safely:
                   first into state.json.tmp, then that file replaces the real one in one
                   step. A power cut while saving can therefore never leave half a file.
- state.json.bak   a safety copy of the last state.json that could still be read. If
                   state.json is ever damaged, read_state_file falls back to this copy.
- Before restore.json  made just before a backup is restored, so the restore can be undone.
- logs\\errors.log  the problem log (written by config.log_error). The .exe has no console
                   window, so without this file an error would leave no trace at all.
Other files in APP_DIR, written by other parts of the app:
- locations\\      one file per resource location (save_locations in locations.py)
- characters\\     a subfolder per location with one file per character (characters.py)
- lists\\          one file per list, "<list name> (<list id>).json": its members and
                   excluded characters (save_lists / read_list_files, this file)
- saves\\          a subfolder per gamemode and list with one file per run: completed
                   characters, lives and matches (saves.py)
- sound.json       the sound settings (sound_data / save_sound / read_sound_file, this file)
- statistics\\     the Statistics, a subfolder per gamemode, one file per list (history.py)
- resources\\      your .zip files, one location each (locations.py)
- sounds\\         sound files that replace the app's own sounds (sound.py)
- sound cache\\    WAV files made for playing; rebuilt whenever needed (sound.py)

IDEAS USED HERE
- JSON: a text format for dicts, lists, strings and numbers. Python sets can't be stored in
  JSON, so sets are turned into sorted lists when saving and back into sets when loading.
- tkinter's after(ms, func): asks tkinter to call func once, ms milliseconds later, on the
  main thread, while the window keeps working normally in the meantime.
- "Excluded" characters are called "archived" in the code (their old name). The words mean
  the same thing everywhere in this app.
"""
import base64
import json
import os
import shutil
import time
import tkinter as tk
from tkinter import filedialog
from .resources import custom_types, place_all_list, set_custom_types
from .config import (ALL_LISTS, all_lists, checked_check, good_time, newest_id_files, read_json_file, APP_DIR, BACKUP_MARKER, BACKUP_STATE, BACKUP_VERSION, BEFORE_RESTORE,
                     BUILTIN_PREFIXES, CUSTOM_ICON, DISABLED_TEXT, LIST_SORTS, LOG_FILE, MAIN_LIST, SORT_MODES,
                     SOUND_FILE, STATE_FILE, STATE_FORMAT,
                     LISTS_DIR, WINDOW_SIZES, id_file_path, id_files, id_of_file, log_error,
                     log_info, move_into_gamemodes, move_old_data, move_renamed_folders, new_list_data,
                     progress_of, write_json_safely)
from .theme import GOLD, HEADLINE_MAX, MUTED
from .graphics import ICON_PRESETS
from . import theme
from .animations import CHOICES
from .sound import SOUND_EVENTS


class StateMixin:
    """Part of the FogRoulette window class: saving and loading, backup & restore, and the
    problem log.

    All methods use `self`, the one main window (see "What a mixin is" at the top of the file).
    """

    def load_look(self):
        """The first part of loading, before the loading window can appear: reads state.json (or
        its backup copy) into self.state_data and takes over what the windows need at once
        (apply_look): font, icon, frame, size and position. Data from before STATE_FORMAT (no
        character and location ids yet) is moved aside, and the app starts clean
        (move_old_data in config.py; app.py tells the user once).
        """
        move_renamed_folders()                   # folders renamed in 0.1.2 (config.py)
        data = self.read_state_file()
        if data is not None and data.get("format") != STATE_FORMAT:
            self.old_data_moved = move_old_data()
            data = None
        self.state_data = data
        if data is not None:
            try:
                self.apply_look(data)
            except Exception as err:             # (as in apply_state)
                log_error("Part of the settings could not be read", err)

    def load_state(self):
        """Loads everything else at start-up, while the loading window shows each step.

        Called once by FogRoulette.__init__ (app.py) after load_look, before the window's widgets
        exist and before the images are scanned. Steps: read the characters, locations and sound settings from their own files, put the values into the
        app, read the history and make sure every resource location has its own list.
        """
        data, self.state_data = self.state_data, None
        move_into_gamemodes(self.modes["roulette"].name)    # saves and statistics before 0.1.6
        set_custom_types((data or {}).get("resource_types"))       # first: everything else uses them
        self.lists = all_lists()
        self.list_order = list(self.lists)
        self.load_registry()                     # the characters (characters.py)
        where = self.read_location_files((data or {}).get("location_order"),       # locations.py
                                         (data or {}).get("location_copy"))
        if data is None and (where["locations"] or id_files(LISTS_DIR)):
            data = {}                # state.json is lost, but locations and lists are still there
        if data is not None:                 # None = first start
            if "folders" not in data:        # (before version 0.1.3 they were in state.json)
                data = {**data, **where}
            if "sound_enabled" not in data:  # (before version 0.1.4 also in state.json)
                data = {**data, **self.read_sound_file()}
            self.loading_step(0.12, "Reading lists\u2026")
            self.apply_state(data)
            if "styles" in data:             # moved from state.json into the character files
                self.registry_dirty = set(self.registry)
        self.load_history()                  # the history folder (history.py), after the settings
        self.fill_old_runs()
        self.ensure_folder_lists()

    def fill_old_runs(self):
        """Once, for a run from before version 0.1.4 (it has progress but no save file yet):
        begins its save data and fills in the matches the Statistics know since it began."""
        for lid, lst in self.lists.items():
            prog = progress_of(lst, "roulette")
            if prog["run"] is None and prog["run_start"] and (prog["completed"] or prog["lost"]):
                run = self.open_run(self.modes["roulette"], lid, prog["run_start"])
                # The game was logged a moment before run_start was set: allow 2 seconds.
                run["matches"] = [{k: g.get(k) for k in ("char", "name", "result", "t")}
                                  for g in self.history_games(lid, ("won", "lost"), "roulette")
                                  if g["t"] >= prog["run_start"] - 2]

    def sound_data(self):
        """The sound settings as plain data for sound.json: the main switch and volume, the
        groups, and one entry per sound (switched on or off, and the name of the file you
        chose for it, None = the app's own sound). See sound.py."""
        s = self.sound
        return {"version": 1, "enabled": s.enabled, "volume": s.volume,
                "groups": {g: {"on": s.group_on[g], "volume": s.group_volume[g]} for g in s.group_on},
                "sounds": {e: {"on": e not in s.muted, "file": s.custom.get(e)} for e in SOUND_EVENTS}}

    def save_sound(self):
        """Writes sound.json when a sound setting changed (called by save_state)."""
        data = self.sound_data()
        text = json.dumps(data, sort_keys=True)
        if text != self.sound_written:
            write_json_safely(SOUND_FILE, data)
            self.sound_written = text

    @staticmethod
    def read_sound_file():
        """sound.json in the form apply_state understands (the same as in a backup, see
        sound_state). A missing file means the defaults; a damaged one too, but it is kept as
        ".damaged" and reported in the problem log."""
        data = read_json_file(SOUND_FILE, "sound.json")
        if data is None:
            return {}
        sounds = data.get("sounds")
        sounds = {e: v for e, v in (sounds.items() if isinstance(sounds, dict) else ())
                  if isinstance(v, dict)}
        return {"sound_enabled": data.get("enabled", True), "sound_volume": data.get("volume", 60),
                "sound_groups": data.get("groups"),
                "sound_muted": [e for e, v in sounds.items() if v.get("on") is False],
                "sound_files": {e: v["file"] for e, v in sounds.items() if isinstance(v.get("file"), str)}}

    def sound_state(self):
        """The sound settings in the form apply_state understands, for backups."""
        s = self.sound
        return {"sound_enabled": s.enabled, "sound_volume": s.volume,
                "sound_groups": {g: {"on": s.group_on[g], "volume": s.group_volume[g]}
                                 for g in s.group_on},
                "sound_muted": sorted(s.muted), "sound_files": dict(s.custom)}

    def read_state_file(self):
        """Reads the saved settings. If the file is damaged (e.g. the PC was switched off while
        saving) the backup copy is used instead, so the progress is not lost.

        Tries state.json first, then state.json.bak. Returns the loaded dict, or None when
        neither file exists or can be read. When the backup had to be used it sets
        self.used_backup, so app.py can tell the user once the window is shown.
        """
        for path in (STATE_FILE, BACKUP_STATE):
            try:
                # "utf-8-sig" also accepts a file that starts with an invisible BOM mark,
                # which Notepad adds when somebody edits and saves the file by hand.
                with open(path, "r", encoding="utf-8-sig") as f:
                    data = json.load(f)
                if not isinstance(data, dict) or not data:
                    raise ValueError("this is not a settings file")
                if path == BACKUP_STATE:
                    self.used_backup = True
                    log_error("state.json was damaged, the backup copy was used instead")
                return data
            except FileNotFoundError:
                continue                     # normal on the first start: nothing to report
            except (ValueError, OSError) as err:
                # ValueError also covers broken JSON (json.JSONDecodeError is a ValueError).
                log_error(f"Could not read {os.path.basename(path)}", err)
        return None

    def apply_state(self, data, window=True):
        """Puts a saved (or restored) set of settings into the app.

        data: the dict from state.json, or the "state" part of a backup file.
        window: False when a backup is restored, so the window keeps its current size and
        position instead of jumping to the size stored in the backup.

        Every value is checked before it is used, because the file may come from an older
        version of the app or may have been edited by hand. A missing or wrong value simply
        keeps the default that app.py set. Note that folders are *added* to self.folders;
        apply_backup empties the app first.
        """
        try:
            # The permanent location ids (see location_id in locations.py): [{id, key}, ...].
            for entry in data.get("locations") or []:
                if (isinstance(entry, dict) and isinstance(entry.get("id"), str)
                        and isinstance(entry.get("key"), str) and entry["id"] and entry["key"]):
                    self.loc_ids[self.canon(entry["key"])] = entry["id"]
                    self.loc_keys[entry["id"]] = entry["key"]
            raw = data.get("folders")
            if not isinstance(raw, list):
                raw = []
            seen = set()
            for p in raw:
                # norm_path (locations.py) makes C:\Games and c:/games/ compare equal, so the same
                # folder written in two ways is only added once.
                if isinstance(p, str) and p and self.norm_path(p) not in seen:
                    seen.add(self.norm_path(p))
                    self.folders.append(os.path.normpath(p))
            self.apply_look(data, window)
            # The lists need self.folders, so this must stay below the folder loop above.
            self.load_lists(data)
            # Every gamemode reads its own settings. Before version 0.1.6 there was only
            # Roulette, and its settings were directly in the state.
            saved = data.get("gamemodes") if isinstance(data.get("gamemodes"), dict) else {"roulette": data}
            for key, mode in self.modes.items():
                own = saved[key] if isinstance(saved.get(key), dict) else {}
                mode.load_settings(own)
                mode.load_slots(own.get("slots"))
            self.mode = self.modes.get(data.get("gamemode"), self.modes["roulette"])
            if isinstance(data.get("headline"), str):
                self.headline = data["headline"][:HEADLINE_MAX]
            self.history_enabled = bool(data.get("history_enabled", True))
            self.tags_doublets = bool(data.get("tags_doublets", True))      # characters.py
            self.file_numbers = bool(data.get("file_numbers", False))       # grid.py
            self.skip_zeroes = bool(data.get("skip_zeroes", False))
            self.undo_enabled = bool(data.get("undo_enabled", True))        # game.py
            try:
                self.undo_seconds = max(2, min(20, int(data.get("undo_seconds", 6))))
            except (TypeError, ValueError):
                self.undo_seconds = 6
            for moment, (choices, default) in CHOICES.items():      # select_animation ...
                key = data.get(f"{moment}_animation")
                setattr(self, f"{moment}_animation", key if key in [k for k, _ in choices] else default)
            # Sound groups and muted sounds (sound.py); unknown names are ignored.
            groups = data.get("sound_groups")
            for g, cfg in (groups.items() if isinstance(groups, dict) else ()):
                if g in self.sound.group_on and isinstance(cfg, dict):
                    self.sound.group_on[g] = bool(cfg.get("on", True))
                    try:
                        self.sound.group_volume[g] = max(0, min(100, int(cfg.get("volume", 100))))
                    except (TypeError, ValueError):
                        pass
            muted = data.get("sound_muted")
            if isinstance(muted, list):
                self.sound.muted = {m for m in muted if isinstance(m, str) and m in SOUND_EVENTS}
            if isinstance(data.get("sound_files"), dict):
                self.sound.load_custom(data["sound_files"])
            self.tags_always = bool(data.get("tags_always", False))
            self.resource_tags = bool(data.get("resource_tags", False))
            self.owner_tags = bool(data.get("owner_tags", True))
            self.game = data["game"] if isinstance(data.get("game"), str) else ""      # games.py
            told = data.get("unread_told")                                 # resource_window.py
            self.unread_told = {x for x in told if isinstance(x, str)} if isinstance(told, list) else set()
            self.tags_numbers = bool(data.get("tags_numbers", True))
            if data.get("sort_by") in dict(SORT_MODES):                     # grid.py
                self.sort_by = data["sort_by"]
            self.sort_reverse = bool(data.get("sort_reverse", False))
            if data.get("list_sort") in dict(LIST_SORTS):                  # lists.py
                self.list_sort = data["list_sort"]
            off = data.get("disabled_locations")                           # locations.py
            self.disabled_locs = ({x for x in off if isinstance(x, str)}
                                  if isinstance(off, list) else set())
            self.auto_exclude_missing = bool(data.get("auto_exclude_missing", False))
            self.roll_history = bool(data.get("roll_history", False))
            if isinstance(data.get("styles"), dict):
                # From a backup, or a state.json before 0.1.3. A choice that is already in a
                # character file is newer.
                self.styles = {**{str(k): str(v) for k, v in data["styles"].items()}, **self.styles}
            self.sound.enabled = bool(data.get("sound_enabled", True))
            try:
                self.sound.volume = max(0, min(100, int(data.get("sound_volume", 60))))  # percent
            except (TypeError, ValueError):
                pass
        except Exception as err:
            # Deliberately broad: a strange settings file must never stop the app from
            # starting. Whatever was read before the problem stays applied.
            log_error("Part of the settings could not be read", err)

    def apply_look(self, data, window=True):
        """The part of apply_state that decides how the windows look: frame, icon, font, size and
        position. At start-up it comes first of all (load_look). window: see apply_state."""
        self.frame_pref = bool(data.get("custom_frame", True))
        icon = data.get("icon")
        # Only accept a known icon preset, or "custom" while the user's own picture exists.
        if icon in [k for k, *_ in ICON_PRESETS] or (icon == "custom" and os.path.exists(CUSTOM_ICON)):
            self.icon_choice = icon
        # The font choice (Settings > Appearance > Font). Only at start-up (window=True) is
        # it also copied into theme.py, where font() reads it: the window is not built yet,
        # so every widget gets the saved font. A restored backup changes the setting only;
        # the Font card then offers a restart.
        fam = data.get("font_family")
        if isinstance(fam, str) and fam.strip():
            self.font_family = fam.strip()[:60]
        self.font_bold = bool(data.get("font_bold", theme.DEFAULT_FONT_BOLD))
        if not window:
            return
        theme.FONT_FAMILY, theme.FONT_BOLD = self.font_family, self.font_bold
        w = data.get("window")
        if isinstance(w, dict):
            try:
                self.saved_window = {"w": int(w["w"]), "h": int(w["h"]),
                                     "x": int(w["x"]), "y": int(w["y"]),
                                     "zoomed": bool(w.get("zoomed"))}
                # A tiny size means the saved value is broken (window_state in window.py
                # uses the same limits): ignore it and use the default size.
                if self.saved_window["w"] < 200 or self.saved_window["h"] < 150:
                    self.saved_window = None
            except (KeyError, TypeError, ValueError, OverflowError):
                self.saved_window = None
        elif data.get("window_size") in [k for k, _ in WINDOW_SIZES]:        # older versions
            self.start_preset = data["window_size"]

    def state_dict(self):
        """Everything that is saved in state.json: the settings, the order of the lists and
        locations, and which list is open.

        Returns a plain dict that JSON can store. Sets are turned into sorted lists (JSON has
        no sets; sorting keeps the file stable and easy to compare). Called by save_state and
        backup_data. Calls window_state (window.py), which reads the current window geometry.
        """
        return {"format": STATE_FORMAT,                 # see config.py
                # The locations are in their own files (save_locations in locations.py); here
                # only the order of the ones you added.
                "location_order": [self.loc_ids[self.canon(p)] for p in self.folders
                                   if self.canon(p) in self.loc_ids],
                # ... and a copy of what a location cannot do without, used when its own file
                # is damaged (read_location_files): then its list and progress stay.
                "location_copy": {i: {"key": k, "added": self.location_data(i)["added"],
                                      "disabled": i in self.disabled_locs,
                                      "title": self.location_data(i)["title"]}
                                  for i, k in sorted(self.loc_keys.items())},
                # The lists themselves are in their own files (save_lists); here only their
                # order and which one is open.
                "list_order": list(self.list_order), "list_sort": self.list_sort,
                "active_list": self.mode.list_id,
                "icon": self.icon_choice,
                "custom_frame": self.frame_pref,
                "gamemode": self.mode.key,              # the open one, and the settings of all
                "gamemodes": {k: dict(m.settings_data(), slots=m.slots_data()) for k, m in self.modes.items()},
                "headline": self.headline,
                "font_family": self.font_family,
                "font_bold": self.font_bold,
                "history_enabled": self.history_enabled,
                "tags_doublets": self.tags_doublets,
                "file_numbers": self.file_numbers, "skip_zeroes": self.skip_zeroes,
                "undo_enabled": self.undo_enabled,
                "undo_seconds": self.undo_seconds,
                "select_animation": self.select_animation,      # keys of animations.py
                "complete_animation": self.complete_animation,
                "lost_animation": self.lost_animation,
                "checkpoint_animation": self.checkpoint_animation,
                "progress_animation": self.progress_animation,
                "resource_types": custom_types(),
                "tags_always": self.tags_always, "resource_tags": self.resource_tags,
                "owner_tags": self.owner_tags,
                "game": self.game,
                "unread_told": sorted(self.unread_told),
                "tags_numbers": self.tags_numbers,
                "sort_by": self.sort_by, "sort_reverse": self.sort_reverse,   # the grid's order
                "auto_exclude_missing": self.auto_exclude_missing,
                "roll_history": self.roll_history,
                "window": self.window_state()}

    def location_state(self):
        """The locations and chosen alternates in the form apply_state understands. A backup
        holds them like this, together with self.registry, so one file has everything."""
        return {"folders": list(self.folders),
                "locations": [{"id": i, "key": k} for i, k in sorted(self.loc_keys.items())],
                "disabled_locations": sorted(self.disabled_locs), "styles": dict(self.styles)}

    def list_entry(self, lid):
        """One list as plain data for its file (save_lists). Its progress is not in here but
        in the save file of its run (saves.py). Sets become sorted lists (JSON has no sets;
        sorting keeps the file stable)."""
        lst = self.lists[lid]
        return {"id": lid, "name": lst["name"],
                # folder: the location id of a location's list, None otherwise
                "folder": lst.get("folder"), "owner": lst["owner"],
                # files None = "automatic" list (All Characters or a location list)
                "files": None if lst["files"] is None else sorted(lst["files"]),
                "archived": sorted(lst["archived"]),             # = excluded
                # the selected character in every gamemode
                "current": {k: p["current"] for k, p in sorted(lst["progress"].items()) if p["current"]}}

    def full_list_entry(self, lid):
        """One list with its progress and current run in every gamemode, for backups."""
        return dict(self.list_entry(lid), progress={
            k: {"completed": sorted(p["completed"]), "wins": p["wins"], "lost": p["lost"], "run_start": p["run_start"],
                "run": p["run"], "check": p["check"]} for k, p in sorted(self.lists[lid]["progress"].items())})

    def save_lists(self):
        """Writes every list into its own file in LISTS_DIR: "<list name> (<list id>).json".

        Called by save_state. Only lists that changed since the last save are written
        (self.lists_written remembers each file's path and text), so a click writes one small
        file, not all of them. A renamed list's file with the old name, and the files of
        lists that are gone, are removed. Raises OSError/ValueError like save_state expects.
        """
        os.makedirs(LISTS_DIR, exist_ok=True)
        # Checked before writing: after a start or a restore nothing is known as written yet,
        # so leftover files are looked for then too.
        tidy = set(self.lists_written) != set(self.lists)
        for lid in self.list_order:
            entry = self.list_entry(lid)
            path = id_file_path(LISTS_DIR, lid, entry["name"])
            text = json.dumps(entry, sort_keys=True)
            if self.lists_written.get(lid) == (path, text):
                continue
            write_json_safely(path, entry)
            for old in id_files(LISTS_DIR, lid):
                if os.path.normcase(old) != os.path.normcase(path):
                    os.remove(old)                     # the file under the list's old name
            self.lists_written[lid] = (path, text)
        if tidy:
            for f in id_files(LISTS_DIR):              # a list was removed: its file goes too
                if id_of_file(f) not in self.lists and id_of_file(f) not in self.lists_kept:
                    os.remove(f)
            self.lists_written = {k: v for k, v in self.lists_written.items() if k in self.lists}

    def read_list_files(self, order):
        """The saved lists from LISTS_DIR as entries for load_lists, in the saved order
        (order = state.json's "list_order"; lists missing from it come last, by name). A
        damaged file is logged and set aside (read_json_file) - the other lists still load.
        Files that could not be read or used are remembered in self.lists_kept, so save_lists
        does not delete them."""
        entries = []
        for path in newest_id_files(LISTS_DIR)[0]:
            lid = id_of_file(path)
            self.lists_kept.add(lid)             # until load_lists has taken it over
            entry = read_json_file(path, f"The list file {os.path.basename(path)}",
                                   lambda d, i=lid: d.get("id") == i)
            if entry is not None:
                entries.append(entry)
        rank = {lid: i for i, lid in enumerate(order if isinstance(order, list) else [])
                if isinstance(lid, str)}
        entries.sort(key=lambda e: (rank.get(e["id"], len(rank)), str(e.get("name", "")).lower()))
        return entries

    def save_state(self):
        """Writes the whole state: the character, location, save and list files that changed,
        sound.json, then state.json.

        Called after nearly every change the user makes (roll, Won!, a setting, a list
        edit...), so nothing is lost if the app or the PC stops suddenly. Order matters:
        the separate files first; then the current, still-good state.json is copied to state.json.bak
        (keep_backup) and the new data is written safely through a temporary file
        (write_json_safely in config.py). If saving fails the user is told once; later saves
        keep trying.
        """
        try:
            os.makedirs(APP_DIR, exist_ok=True)
            data = self.state_dict()
            self.save_registry()                 # changed character files (characters.py)
            self.save_locations()                # changed location files (locations.py)
            self.save_sound()                    # sound.json
            self.save_runs()                     # changed save files (saves.py), before the
            self.save_lists()                    # list files, which held the progress until 0.1.3
            self.keep_backup()
            write_json_safely(STATE_FILE, data)
            self.save_failed = False             # it works again: report the next failure anew
        except (OSError, ValueError, ArithmeticError) as err:
            # OSError: e.g. disk full, no permission, or a file locked by another program.
            if self.save_failed:            # already reported: no new message on every click
                return
            self.save_failed = True
            log_error("Saving the settings failed", err)
            self.ask("Save Failed",
                     f"Your progress could not be saved:\n{err}\n\nThe app keeps trying with "
                     "every change. This message is shown only once.")

    @staticmethod
    def keep_backup():
        """Keeps a copy of the settings file, but only while it is still readable, so a damaged
        file can never replace a good backup.

        Called by save_state just before the new state.json is written, so state.json.bak
        always holds the previous good version. Problems are ignored on purpose: a missing
        safety copy must never stop the real save.
        """
        try:
            with open(STATE_FILE, "r", encoding="utf-8-sig") as f:
                json.load(f)                     # only a test read: is it still valid JSON?
        except (OSError, ValueError):
            return
        try:
            shutil.copy2(STATE_FILE, BACKUP_STATE)   # copy2 also keeps the file's date
        except OSError:
            pass

    def load_lists(self, data):
        """Rebuilds the lists (with their progress) from saved data. Called by apply_state.

        Rules:
        - "All Characters", "All Perks" and the others in ALL_LISTS always exist already; only
          their place, progress and excluded characters are loaded.
        - A resource location's list refers to its location by id ("folder"). It is only kept
          while that location is still known: a built-in zip is always kept, a folder or zip
          of the user's must be in self.folders. Lists of locations that are gone are skipped.
        - A list whose id already exists is skipped (it would be a duplicate).
        Also restores which list was open (active_list).
        """
        def names(value):
            """A saved JSON list of character ids -> a set of strings (anything else -> empty)."""
            return {str(v) for v in value} if isinstance(value, list) else set()
        # A backup (and state.json before version 0.1.1) holds the lists itself; otherwise
        # they come from their own files (read_list_files).
        runs = self.read_current_runs() if "lists" not in data else {}       # saves.py
        entries = data["lists"] if "lists" in data else self.read_list_files(data.get("list_order"))
        seen = set()
        if isinstance(entries, list):
            for entry in entries:
                if not isinstance(entry, dict):
                    continue
                lid = str(entry.get("id", ""))
                folder = entry.get("folder") if isinstance(entry.get("folder"), str) else None
                if lid in ALL_LISTS:
                    target = self.lists[lid]
                    seen.add(lid)
                    self.list_order.remove(lid)              # it can have been moved as well
                    self.list_order.append(lid)
                elif lid and lid not in self.lists:
                    if folder is not None:                   # the list of a resource location
                        # folder is the location's id; its key must be a built-in zip or
                        # one of self.folders, otherwise the location is gone.
                        key = self.loc_keys.get(folder)
                        if key is None or not (key.startswith(BUILTIN_PREFIXES) or any(
                                self.norm_path(p) == self.norm_path(key) for p in self.folders)):
                            continue
                    # 40 = the longest list name allowed (see list_name_error in lists.py).
                    # A location's list has files=None: its members come from the location.
                    target = new_list_data(str(entry.get("name") or "List")[:40],
                                           None if folder else names(entry.get("files")), folder)
                    self.lists[lid] = target
                    self.list_order.append(lid)
                else:
                    continue
                self.lists_kept.discard(lid)
                target["archived"] = names(entry.get("archived"))
                if isinstance(entry.get("owner"), str) and lid not in ALL_LISTS:
                    target["owner"] = entry["owner"] or None                    # assign.py
                for key in self.modes:
                    try:
                        self.load_progress(progress_of(target, key), entry, key, runs.get((key, lid)))
                    except Exception as err:     # strange data in one list must not stop the others
                        log_error(f"Part of the progress of \u201c{target['name']}\u201d could not be read", err)
        for lid in [x for x in ALL_LISTS if x != MAIN_LIST and x not in seen]:
            self.list_order.remove(lid)                      # new since then: with the other All lists
            place_all_list(self.list_order, lid)
        if data.get("active_list") in self.lists:
            self.active_list = data["active_list"]

    def load_progress(self, prog, entry, key, run):
        """Fills prog (config.new_progress) with the saved progress of one list in the gamemode
        with this key. Called by load_lists.

        entry: the list's saved data. run: its current run from the save files, or None. A
        backup holds the progress in the entry itself ("progress"); entries from before the
        gamemodes hold that of Roulette directly.
        """
        if isinstance(entry.get("progress"), dict):
            saved = entry["progress"].get(key)
        else:
            saved = entry if key == "roulette" else {}
        saved = {**(saved if isinstance(saved, dict) else {}), **(run or {})}
        done = saved.get("completed")
        prog["run"] = self.checked_run(saved.get("run"))
        prog["completed"] = {str(v) for v in done} if isinstance(done, list) else set()
        prog["check"] = checked_check(saved.get("check"), prog["completed"])
        wins = saved.get("wins")
        prog["wins"] = {str(c): n for c, n in (wins if isinstance(wins, dict) else {}).items()
                        if isinstance(n, int) and not isinstance(n, bool) and n > 0}
        try:
            prog["lost"] = max(0, int(saved.get("lost") or 0))       # lives lost so far
        except (TypeError, ValueError, OverflowError):
            prog["lost"] = 0
        cur = entry.get("current")
        if isinstance(cur, dict):
            cur = cur.get(key)
        elif key != "roulette":
            cur = None                           # (one id: before the gamemodes)
        prog["current"] = cur if isinstance(cur, str) else None
        prog["run_start"] = good_time(saved.get("run_start"))

    def list_members(self, lid=None, kind=None):
        """The characters that belong to a list (the main list has them all).

        lid: the list id; None means the list that is open now. kind: only this
        resource type (resources.py); None means all types of the open gamemode. Returns a new Python list of
        character ids, and only of characters the app knows right now (self.resources, from
        the last scan). A character whose image went missing is still known - it shows the
        placeholder picture (characters.py):
        - a location's list: the characters of that location,
        - All Characters, All Perks and so on: everything of their type,
        - a list of your own: its members that are known right now, in All Characters order.
        Members that are not known now (their location is unreachable or removed, or they
        were forgotten) stay saved in the list, they are just not returned.
        """
        lid, kinds = lid or self.active_list, [kind] if kind else self.mode.types()
        lst, found = self.lists[lid], []
        for kind in kinds:
            if lid in ALL_LISTS:
                found += self.resources[kind] if ALL_LISTS[lid][0] == kind else []
            elif lst.get("folder"):
                found += [c for c in self.folder_files.get(lst["folder"], []) if self.char_type.get(c) == kind]
            else:
                found += [c for c in self.resources[kind] if c in lst["files"]]
        return found

    @property
    def all_files(self):
        """Every known id the open gamemode can show, whatever the list: those of its resource
        types (types in gamemodes.py), one type after the other, each in its sort order. Only of the
        game that is shown (games.py)."""
        return self.in_game(c for kind in self.mode.types() for c in self.resources[kind])

    def rebuild_active(self):
        """The characters in play: the list's members except its excluded ones (and those
        without an image, when they are excluded automatically - see characters.py).

        Fills self.characters for the open list. Called whenever the list, its members or its
        excluded characters change, and after every scan. Also clears the current pick if it
        is no longer in play, and makes the big portrait (self.shown) follow it.
        It does not redraw anything; the caller does that (usually with refresh_all).
        A list that the gamemode can't use any more (list_usable in resource_window.py) can't stay
        open: All Characters is opened instead, or the All list of another type when the gamemode
        does not show characters (or the game has none; without anything it stays empty).
        """
        if not self.list_usable(self.active_list):
            fitting = [lid for lid, (kind, _name) in ALL_LISTS.items() if kind in self.mode.types()]
            self.active_list = next((lid for lid in fitting if self.list_usable(lid)), fitting[0])
        self.mode.list_opened(self.active_list)
        # self.archived is the open list's excluded set (a property in app.py).
        # is_auto_excluded: no image while "Exclude characters without an image" is on.
        self.characters = self.play_pool(self.active_list, self.mode.types())
        playing = self.mode.playing
        if self.current not in playing:
            self.current = None
        if self.shown not in playing:
            self.shown = self.current
        self.mode.resources_changed()

    def play_pool(self, lid, kinds):
        """The members of a list that have one of these resource types and are in play: not
        excluded on it, by hand or automatically, and of the game that is shown."""
        out = self.lists[lid]["archived"]
        return [c for kind in kinds for c in self.in_game(self.list_members(lid, kind))
                if c not in out and not self.is_auto_excluded(c)]

    def is_done(self, name):
        """Shown as completed, and no longer rolled? The open gamemode decides (gamemodes.py).
        Used by the grid, the portrait and Roll."""
        return self.mode.is_done(name)

    def done_set(self):
        """Completed characters that are in play (archived ones don't count).

        Returns a set; used for the progress counter ("5 / 30") and to see whether a list
        is finished.
        """
        return self.mode.done_set()

    # ---------- The problem log ----------
    def report_callback_exception(self, exc, val, tb):
        """Any unexpected error inside the app: written to the log instead of disappearing.

        This method name is special: tkinter itself calls report_callback_exception on the
        main window whenever an error escapes from code that tkinter ran for us (a button
        click, a key press, an after() timer...). tkinter's own version only prints to the
        console, which the .exe does not have. Do not rename it.
        exc, val, tb: the error's type, the error itself and its traceback.
        The first time in a run, a friendly notice is shown as well (see show_error_notice).
        """
        text = str(val)
        if exc is tk.TclError and ("invalid command name" in text        # a timer that fired
                                   or "application has been destroyed" in text):   # while closing
            return                                                       # harmless, not worth a word
        log_error("Unexpected error", val)
        try:                                   # never let the error handler fail as well
            if not self.error_shown:
                self.error_shown = True        # only one notice per run, however many errors
                # after(1, ...) opens the notice a moment later, once tkinter has finished
                # handling the failed callback, instead of from inside the error handling.
                self.after(1, self.show_error_notice)
        except tk.TclError:
            pass

    def show_error_notice(self):
        """Tells the user that an unexpected problem was logged. Called (once per run, via
        after()) by report_callback_exception. Also refreshes the log card in Settings."""
        self.ask("Something Went Wrong",
                 "The app had an unexpected problem, but it is still running.\n\n"
                 "It was written to the problem log. You can open it under "
                 "Settings \u203a Data \u203a Problem Log and send it on if something stays broken.")
        self.update_log_card()

    def open_log(self):
        """Opens errors.log in the user's text editor. Called by the "Open Log" button in
        Settings. Does nothing when there is no log file."""
        if not os.path.isfile(LOG_FILE):
            return
        try:
            os.startfile(LOG_FILE)                       # Windows: open with the default app
        except AttributeError:                           # other systems
            # os.startfile only exists on Windows; elsewhere let the browser show the file.
            import webbrowser
            webbrowser.open("file://" + LOG_FILE)
        except OSError as err:
            self.ask("Could Not Open the Log", str(err))

    def clear_log(self):
        """Deletes errors.log. Called by the "Clear Log" button in Settings. Afterwards a new
        problem shows the notice again (error_shown is reset) and the log card is updated."""
        try:
            os.remove(LOG_FILE)
        except FileNotFoundError:
            pass                                         # already gone: that's fine
        except OSError as err:
            self.ask("Could Not Clear the Log", str(err))
        self.error_shown = False
        self.update_log_card()

    def update_log_card(self):
        """Updates the "Problem Log" card in Settings: how many entries, when the last one
        was, and whether the Open/Clear buttons can be used.

        Does nothing while the Settings window is closed (self.log_label is None then).
        """
        if self.log_label is None:
            return
        try:
            count, last = log_info()                     # (number of entries, last time)
            self.log_label.config(
                text="No problems were recorded." if not count
                else f"{count} entr{'y' if count == 1 else 'ies'}, the last one on {last}.",
                fg=MUTED if not count else GOLD)         # gold draws the eye when there are any
            for btn in self.log_buttons or ():
                btn.set_enabled(bool(count))
        except tk.TclError:
            # TclError = the label was already destroyed (the Settings window is closing).
            pass

    # ---------- Backup & Restore ----------
    def backup_dialog(self):
        """Writes progress, lists and settings into one backup file.

        Called by the "Save Backup\u2026" button in Settings. Asks where to save with the normal
        Windows "Save as" dialog, then writes the file safely and tells the user. Ignored
        while the roulette is rolling.
        """
        if self.rolling:
            return
        parent = self.settings_win or self
        # While the Windows file dialog is open, on_main_focus (dialogs.py) must not try to
        # pull our own dialogs to the front; this flag tells it to keep still.
        self.native_dialog_open = True
        try:
            path = filedialog.asksaveasfilename(
                parent=parent, title="Save a Backup of Fog Roulette", defaultextension=".json",
                initialfile=f"Fog Roulette backup {time.strftime('%Y-%m-%d')}.json",
                filetypes=[("Fog Roulette Backup", "*.json"), ("All Files", "*.*")])
        finally:
            self.native_dialog_open = False
            # The Windows file chooser can leave the Settings window behind the main window
            # (and with it the grab that blocks the main window): bring it back right away,
            # and once more 150 ms later, because Windows sometimes reorders windows a moment
            # after the file dialog has closed.
            self.reclaim_after_chooser(parent)
        if not path:                                     # the user pressed Cancel
            return
        data = self.backup_data()
        try:
            write_json_safely(path, data)
        except OSError as err:
            log_error("Writing the backup failed", err)
            self.ask("Backup Failed", str(err))
            return
        self.ask("Backup Saved", "Your progress, lists and settings were saved to\n\n"
                                 f"{os.path.basename(path)}\n\n"
                                 "Keep the file somewhere safe. Use Restore to bring it back.")

    def backup_data(self):
        """Everything a backup file holds: the settings and your own app icon picture.

        Returns a dict:
            app         BACKUP_MARKER, so restore can recognise a Fog Roulette backup
            version     BACKUP_VERSION, the format version of the backup file
            saved       date and time of the backup (shown when restoring)
            state       the same dict that state.json holds (state_dict), plus "lists":
                        every list with its progress (full_list_entry), the locations and
                        chosen alternates (location_state) and the sound settings
                        (sound_state), so one backup file holds everything
            saves       every past run (past_runs in saves.py)
            history     the whole history: {"games": [...], "runs": [...]} (history.py)
            characters  the characters of every location (self.registry, characters.py);
                        without them the saved progress could not find its characters
            custom_icon the user's own icon picture, if any (see below)
            custom_sounds  the sound files of the sounds folder: {event: base64 text}
        Used by backup_dialog and by apply_backup (for "Before restore.json").
        """
        data = {"app": BACKUP_MARKER, "version": BACKUP_VERSION,
                "saved": time.strftime("%Y-%m-%d %H:%M:%S"),
                "state": dict(self.state_dict(), **self.location_state(), **self.sound_state(),
                              lists=[self.full_list_entry(lid) for lid in self.list_order]),
                "saves": self.past_runs(),
                "history": self.history_data(), "characters": self.registry}
        try:                                             # your own app icon travels with it
            if os.path.isfile(CUSTOM_ICON):
                # JSON can only hold text, so the picture's bytes are stored as base64 text
                # (a standard way to write any bytes with plain letters and digits).
                with open(CUSTOM_ICON, "rb") as f:
                    data["custom_icon"] = base64.b64encode(f.read()).decode("ascii")
        except OSError as err:
            log_error("The app icon could not be put into the backup", err)
        sounds = {}
        # Every sound file of your sounds folder goes along too (chosen or dropped in; the
        # program's default sounds are part of the program, not of your data).
        for event in (e for e in SOUND_EVENTS if os.path.isfile(self.sound.custom_path(e))):
            try:
                with open(self.sound.custom_path(event), "rb") as f:
                    sounds[event] = base64.b64encode(f.read()).decode("ascii")
            except OSError as err:
                log_error("A sound file could not be put into the backup", err)
        # Always written, also when empty: then a restore knows the backup had no sounds
        # (older backups without this key leave the sounds folder alone, see apply_backup).
        data["custom_sounds"] = sounds
        return data

    def restore_dialog(self):
        """Reads a backup file back into the app.

        Called by the "Restore Backup\u2026" button in Settings. Lets the user pick the file,
        checks that it really is a Fog Roulette backup, asks for confirmation and then hands
        it to apply_backup. Nothing is changed before the user confirms.
        """
        if self.rolling:
            return
        parent = self.settings_win or self
        self.native_dialog_open = True                   # see backup_dialog
        try:
            path = filedialog.askopenfilename(
                parent=parent, title="Restore a Fog Roulette Backup",
                filetypes=[("Fog Roulette Backup", "*.json"), ("All Files", "*.*")])
        finally:
            self.native_dialog_open = False
            self.reclaim_after_chooser(parent)                   # see backup_dialog for the 150 ms
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8-sig") as f:
                data = json.load(f)
            if not isinstance(data, dict) or data.get("app") != BACKUP_MARKER:
                raise ValueError("not a Fog Roulette backup")
            if not isinstance(data.get("state"), dict):
                raise ValueError("the backup has no settings in it")
            if data["state"].get("format") != STATE_FORMAT:
                self.ask("Older Backup",
                         "This backup was made by an earlier version of Fog Roulette, before "
                         "characters had permanent ids, so it can't be restored.")
                return
        except (OSError, ValueError) as err:
            log_error("Reading the backup failed", err)
            self.ask("Not a Backup File",
                     "This file is not a Fog Roulette backup, or it is damaged.")
            return
        when = data.get("saved") or "an earlier date"
        # danger=True: red button, and Enter does not confirm (see ask in dialogs.py).
        if not self.ask("Restore Backup",
                        f"Restore the backup from {when}?\n\n"
                        "Your current progress, lists and settings are replaced. They are saved "
                        f"first as \u201c{os.path.basename(BEFORE_RESTORE)}\u201d in the app "
                        "folder, so you can restore them the same way if needed.",
                        ok="Restore", cancel="Cancel", danger=True):
            return
        self.apply_backup(data)

    def apply_backup(self, data):
        """Replaces the app's whole state with a checked backup (called by restore_dialog).

        Steps, in this order:
        1. Save the current state as "Before restore.json" (so the restore can be undone).
        2. Write the backup's own icon picture, if it has one.
        3. Reset folders, lists and styles to a fresh start, then apply the backup's state.
           The window's size and position are not taken from the backup.
        4. Rescan the images, redraw everything and save state.json.
        5. Reopen Settings (if open) so it shows the new values, and tell the user what was
           loaded and which locations were not found on this PC.
        """
        try:                                             # the current state stays recoverable, as a
            os.makedirs(APP_DIR, exist_ok=True)          # normal backup that later saves never touch
            write_json_safely(BEFORE_RESTORE, self.backup_data())
        except (OSError, ValueError) as err:
            log_error("Saving the state before the restore failed", err)
            if not self.ask("Restore Backup",
                            "The current state could not be saved first:\n"
                            f"{err}\n\nRestore anyway?", ok="Restore", cancel="Cancel",
                            danger=True):
                return
        try:
            icon = data.get("custom_icon")
            if isinstance(icon, str) and icon:
                os.makedirs(APP_DIR, exist_ok=True)
                with open(CUSTOM_ICON, "wb") as f:
                    f.write(base64.b64decode(icon))      # base64 text -> the picture's bytes
        except (OSError, ValueError) as err:
            # ValueError: the base64 text was broken. The rest of the restore still goes on.
            log_error("The app icon from the backup could not be written", err)
        sounds = data.get("custom_sounds")
        if isinstance(sounds, dict):                     # the sound files (sound.py)
            # The sounds folder becomes exactly what the backup holds: files it does not have
            # are removed (they are still in "Before restore.json").
            for event in SOUND_EVENTS:
                if event not in sounds and os.path.isfile(self.sound.custom_path(event)):
                    try:
                        os.remove(self.sound.custom_path(event))
                    except OSError as err:
                        log_error("A sound file could not be removed during the restore", err)
            for event, text in sounds.items():
                if event not in SOUND_EVENTS or not isinstance(text, str):
                    continue
                try:
                    os.makedirs(os.path.dirname(self.sound.custom_path(event)), exist_ok=True)
                    with open(self.sound.custom_path(event), "wb") as f:
                        f.write(base64.b64decode(text))
                except (OSError, ValueError) as err:
                    log_error("A sound file from the backup could not be written", err)
        self.hide_undo()                                 # (it belongs to what was there before)
        # Must happen before apply_state: apply_state adds to these instead of replacing them.
        self.folders = []                                # start from an empty app, then fill it
        set_custom_types(data["state"].get("resource_types"))
        self.lists = all_lists()
        self.list_order = list(self.lists)
        self.lists_written, self.lists_kept = {}, set()  # save_lists writes every list anew
        self.active_list = MAIN_LIST
        self.styles = {}
        self.loc_ids, self.loc_keys = {}, {}             # filled again by apply_state
        self.locs_written = {}                           # save_locations writes them all anew
        self.restore_saves(data.get("saves"))            # the past runs (saves.py)
        self.games, self.runs = [], []
        if isinstance(data.get("history"), dict):
            self.apply_history(data["history"])
        if isinstance(data.get("characters"), dict):     # the characters (characters.py)
            self.restore_registry(data["characters"])
        self.apply_state(data["state"], window=False)    # the window keeps its size and screen
        self.save_history()
        self.ensure_folder_lists()
        self.apply_icon()
        self.apply_headline()
        self.show_mode_panel()                           # the backup may have another gamemode open
        self.scan_folder()
        self.refresh_all()
        self.save_state()
        win = self.settings_win                          # reopen, so every card shows the new values
        if win is not None and win.winfo_exists():
            win.destroy()
            # A short pause (60 ms) lets tkinter finish closing the old window first.
            self.after(60, self.open_settings)
        missing = [self.loc_title(self.loc_map[k].id) for k, err in self.loc_status.items()
                   if err and err != DISABLED_TEXT                    # (disabled is not missing, and
                   and self.loc_map[k].id not in self.locs_unread]    # neither is "No Resource File")
        # 120 ms: shown after the Settings window has reopened, so the message is on top.
        self.after(120, lambda: self.ask(
            "Backup Restored",
            f"Loaded: {self.loaded_text()}."
            + ("\n\nNot found on this PC: " + ", ".join(missing[:5])        # at most 5 names
               + ("\u2026" if len(missing) > 5 else "")
               + "\nTheir progress is kept, and comes back when the folder is available again."
               if missing else "")))
