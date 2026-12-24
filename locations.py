"""Fog Roulette - Resource locations (folders and zips) and alternate styles.

WHAT THIS FILE IS FOR
A "resource location" is a place the character images come from. There are three kinds:
- a folder you added (Settings > Add Folder...),
- a zip file you added (Settings > Add Zip File...),
- a zip that is a location by itself: every .zip in the program's built-in resources folder
  (_internal\\resources, see program_folder in config.py) and in your resources folder,
  %APPDATA%\\FogRoulette\\resources (resources_dir). The code calls both "builtin"; a zip
  in both folders is two separate locations. They can't be removed in the app (disable one,
  or delete the zip from your resources folder).
This file finds those locations, reads ("scans") the images in them, and keeps track of
"alternate styles" (other pictures for the same character). It also draws the list of
locations in the Settings window.

LocationsMixin is a mixin: one piece of the main window class FogRoulette (app.py). Its
methods run with `self` being the main window and freely use methods of the other pieces
(for example self.ask from dialogs.py, self.refresh_all from grid.py).

MAIN PARTS (in the order they appear)
1. Scanning: scan_folder (the heart of this file), match_location (images -> character
   ids), rescan_locations, show_rescan_note.
2. Small helpers for paths and keys: norm_path, canon, location_title.
3. Finding locations: builtin_locations, all_locations, location_id, loc_for_key,
   read_location.
4. Alternate styles: style_entry, style_of, current_source, shown_name, open_style_menu,
   set_style.
5. The location files: location_data, save_locations, read_location_files.
6. Managing locations: ensure_folder_lists, add_location, add_location_dialog,
   toggle_location (Disable / Enable), remove_location, relocate_location /
   relocate_dialog (point a moved location to its new place, keeping its id, list and
   characters), refresh_locations_card (the card in
   Settings, including a note about characters whose image was not found) and zip_origin
   (its "Built-in" / "Resources Folder" tag).

THE NAMING FORMAT
A character image must be named like "01 The Trapper.png": a number from 0 to 10000 (any
number of digits, zeros in front allowed), a space (or . _ -), then the name. The number
only decides the order, by its value (2 comes before 10); the name shown is "The Trapper".
Images with other names are skipped and listed on the location's card. The checks themselves live
in images.py (valid_name, display_name). Allowed types: png, jpg, jpeg, gif, bmp, webp.
A sub-folder called "alternates" holds the alternate styles (see parse_alternates in
images.py for the naming rules, e.g. "01 The Trapper_.png" or "01 The Trapper!The Krampus.png").

KEYS AND SOURCES
- Every location has a key. For a folder or zip you added, the key is its path. For a zip
  of your resources folder it is "builtin:" + the zip's file name, for a zip built into the
  program "program:" + its file name (not paths, because those folders can move with the
  app). So the same zip in both folders is two locations.
- Any location can be disabled in Settings (toggle_location): its characters are not in
  play and its list is not offered, but its ids and progress stay.
- Every location also has a permanent id (location_id, e.g. "k3fa9c2"). Lists and the
  character files refer to a location by this id, so it can be relocated without losing
  anything.
- Every character has a permanent id too (characters.py). scan_folder matches the images
  to those ids (match_location).
- A "source" says where one image is: ("file", path) or ("zip", location key, member name
  inside the zip). self.sources maps each character's id to its source.
- An alternate is a tuple (label, source, shown name or None, level).

THE LOCATION FILES
Everything about a location is saved in a file of its own in the folder "locations" of the
app folder (LOCATIONS_DIR in config.py), named "<location name> (<location id>).json":
    {"version": 1, "id": <location id>, "title": <name>, "key": <its key, see above>,
     "added": True for a folder or zip you added that is in the app now,
     "disabled": True while it is switched off in Settings,
     "same_name": {<name in lower case>: "separate" or "alternate"} (see ask_duplicates)}
state.json only keeps the order of the locations you added ("location_order"). The file of
a location you remove stays (with "added": False), so its characters still have their ids
if you add it again.

IMPORTANT: PROGRESS OF MISSING IMAGES IS KEPT
When a location can't be read, or an image is gone, the saved progress for those
characters is NOT deleted. See the comment in scan_folder for why.
"""
import json
import os
import random
import time
import tkinter as tk
import zipfile
from tkinter import filedialog
from .config import (BUILTIN_PREFIXES, DISABLED_TEXT, IMAGE_EXTS, LOCATIONS_DIR, MAIN_LIST, PROGRAM_PREFIX,
                     folder_title, id_file_path, id_files, id_of_file, log_error, new_list_data,
                     safe_name, write_json_safely, zip_folders)
from .theme import ACCENT, BORDER, CARD, DIM, GOLD, MUTED, SURFACE, TEXT, font, mix, px
from .images import (ALT_DIR, MAX_NUMBER, MISSING_SOURCE, ImageStore, Location, display_name,
                     parse_alternates, sort_key, valid_name, zip_entries)
from .characters import match_characters
from .widgets import RoundButton, fit_text


class LocationsMixin:
    """Part of the FogRoulette window class: resource locations (folders and zips) and
    alternate styles. All methods share `self`, the one main window."""

    def scan_folder(self):
        """Reads every resource location again and rebuilds everything that depends on it.

        Called at start-up (app.py, after the widgets are built), by Rescan, after adding or
        removing a location, after deleting the list of a missing built-in zip, and after a
        backup is restored. The callers redraw the window afterwards (refresh_all).

        What it does:
        - stops the grid pictures that are still being made in the background, closes the
          old ImageStore (which closes its open zip files) and starts a fresh one,
        - empties every picture cache (thumbs, tiles, small_tiles), because a file may have
          changed,
        - reads each location (read_location) and matches its images to the saved characters
          (match_characters in characters.py): each image gets its character's permanent id,
          a new one for a new image. It fills self.sources, self.alternates (both by id),
          self.char_loc, self.folder_files (location id -> ids), self.loc_map,
          self.loc_status and self.loc_skipped, and collects images that wait for the
          same-name question (self.pending_dupes) and saved characters without an image
          (self.missing_chars),
        - builds self.all_files (every character id, sorted by the number, then the name),
        - saves the character files that changed, rebuilds the characters in play and starts
          making the grid pictures again; open same-name questions are asked right after.
        Disabled locations (toggle_location) are not read: their characters keep their ids
        and progress but are not in play, and their list can't stay open.
        The function is named scan_folder from the time the app had only one folder.
        """
        self.ensure_folder_lists()
        if self.cur_list.get("folder") in self.disabled_locs:
            self.active_list = MAIN_LIST           # (e.g. a hand-edited or restored state)
        self.cancel_thumbs()
        self.store.close()
        self.store = ImageStore()
        self.thumbs = {}
        self.tiles = {}
        self.tile_size = None
        self.sources, self.folder_files, self.alternates = {}, {}, {}
        self.loc_map, self.loc_status, self.loc_skipped = {}, {}, {}
        self.char_loc, self.pending_dupes, self.missing_chars = {}, [], {}
        self.scan_news = {"new": [], "missing": []}   # for the start-up warning (characters.py)
        self.taken_ids = None                      # the ids in use, made by new_char_id
        order = {}                                 # character id -> (sort_key, location number)
        locs = self.all_locations()
        for n_loc, loc in enumerate(locs):         # zips of the resources folders first, then yours
            # On the loading window: "Reading locations...  2 / 5 . Killers", the bar from
            # 24 % to 34 %. "\u00b7" is a middle dot.
            self.loading_step(0.24 + 0.10 * n_loc / max(len(locs), 1),
                              f"Reading locations\u2026  {n_loc + 1} / {len(locs)}  \u00b7  {loc.title}")
            if loc.kind == "zip" and loc.path:
                # The store must know the zip's path before read_location opens it by key.
                self.store.paths[loc.key] = loc.path
            if loc.id in self.disabled_locs:       # switched off in Settings: not read at all
                names, found, alts, skipped, error = [], {}, {}, [], DISABLED_TEXT
            else:
                names, found, alts, skipped, error = self.read_location(loc)
            self.loc_map[loc.key] = loc
            self.loc_status[loc.key] = error       # "" = read fine, otherwise the problem
            self.loc_skipped[loc.key] = skipped
            reg = self.registry_for(loc)
            for cid in reg["chars"]:
                self.char_loc[cid] = loc.id        # (also for characters without an image)
            if error:
                # Unreadable right now (drive not connected...) or disabled: its characters
                # keep their ids and progress, they are just not in play.
                self.folder_files[loc.id] = []
                continue
            ids = self.match_location(loc, reg, names, found, alts)
            self.folder_files[loc.id] = ids
            for cid in ids:
                order[cid] = (sort_key(self.char_file(cid)), n_loc)
        self.loading_step(0.36, "Matching characters\u2026")
        self.all_files = sorted(self.sources, key=order.get)      # (every source has an order)
        self.find_twins()
        self.save_registry()
        # Saved progress of characters whose image is missing right now is kept on purpose: a
        # folder can be empty for a moment (syncing, files being copied, a drive not connected)
        # and the progress must still be there when the images are back. Everything that is
        # shown or counted only looks at the images that were actually found.
        # Only the current picks of each list are cleared, because it must be a visible character.
        # The pick of a list stays while its character's location is only disabled (it comes
        # back when enabled); rebuild_active clears it for the open list anyway.
        known = set(self.all_files)
        for lst in self.lists.values():
            for prog in lst["progress"].values():
                if prog["current"] not in known and \
                        self.char_loc.get(prog["current"]) not in self.disabled_locs:
                    prog["current"] = None
        self.small_tiles = {}
        self.rebuild_active()
        self.shown = self.current
        # Makes the grid pictures in background threads (see grid.py).
        self.start_thumbs()
        if self.pending_dupes and self.revealed:
            self.after(200, self.ask_duplicates)    # (at start-up: after the window appeared)

    def match_location(self, loc, reg, names, found, alts):
        """Gives every image of one location its character id (rules in characters.py).

        loc: the Location; reg: its saved data (registry_for); names/found/alts: what
        read_location returned. Updates the saved entries (file, name, alternates), creates
        new ones, fills self.sources and self.alternates for the ids, and notes images that
        wait for the same-name question. Saved characters without an image stay in play with
        the placeholder picture (MISSING_SOURCE in images.py), unless "Exclude characters
        without an image" is on (then is_auto_excluded keeps them out). New characters and
        characters that lost their image since the last scan are counted for the start-up
        warning (self.scan_news). Returns the ids of the location's characters (also those
        without an image) in file name order.
        """
        alt_names = {f: {a[2].lower() for a in alts.get(f, []) if a[2]} for f in names}
        had_entries = bool(reg["chars"])          # a brand-new location brings no warning
        res = match_characters(reg["chars"], names, alt_names, reg["dupes"])
        file_of = dict(res["assigned"])               # file -> id
        for f in res["new"]:
            cid = self.new_char_id()
            reg["chars"][cid] = {"file": f, "created": int(time.time())}
            file_of[f] = cid
            if had_entries:
                self.scan_news["new"].append(cid)
                self.run_new.add(cid)             # listed in the Unmatched window this run
        for f, cid in file_of.items():
            entry = reg["chars"][cid]
            mine = list(alts.get(f, []))
            # Images that the user called "one character" join as further alternates.
            for extra in sorted((x for x, main in res["alternate"].items() if main == f), key=sort_key):
                level = max((a[3] for a in mine), default=-1) + 1
                mine.append((f"Alternate {level + 1}", found[extra], None, level))
                mine.extend(alts.get(extra, []))
            new_entry = {"file": f, "name": display_name(f),
                         "alts": sorted(str(a[1][-1]).replace("\\", "/").split("/")[-1]
                                        for a in mine),
                         "alt_names": sorted({a[2] for a in mine if a[2]})}
            if entry.pop("missing", None):         # its image is back
                self.registry_dirty.add(loc.id)
            if any(entry.get(k) != v for k, v in new_entry.items()):
                entry.update(new_entry)
                self.registry_dirty.add(loc.id)
            self.sources[cid] = found[f]
            self.char_loc[cid] = loc.id
            if mine:
                mine.sort(key=lambda t: (t[3], t[0].lower()))   # by level, then by label
                self.alternates[cid] = mine
        for name, files in res["pending"].items():
            self.pending_dupes.append((loc.id, name, files))
        self.missing_chars[loc.id] = res["missing"]
        for cid in res["missing"]:
            # No image: the character stays, shown with the placeholder picture.
            self.sources[cid] = MISSING_SOURCE
            self.char_loc[cid] = loc.id
            entry = reg["chars"][cid]
            if not entry.get("missing"):            # lost its image since the last scan
                entry["missing"] = int(time.time())
                self.registry_dirty.add(loc.id)
                self.scan_news["missing"].append(cid)
        ids = list(file_of.values()) + list(res["missing"])
        return sorted(ids, key=lambda c: sort_key(reg["chars"][c]["file"]))

    def rescan_locations(self):
        """Reads every resource location again, so images you added or deleted show up without
        restarting the app.

        Called by the "Rescan" button in Settings. Ignored while rolling. Shows a short note
        under the button with the new number of characters and the change.
        """
        if self.rolling:
            return
        before = len(self.all_files)
        self.scan_folder()
        self.refresh_all()
        self.update_settings_info()
        self.refresh_lists_card()
        diff = len(self.all_files) - before
        # {diff:+d} always writes the sign, e.g. "(+3)" or "(-1)".
        self.show_rescan_note(f"Rescanned: {len(self.all_files)} characters"
                              + (f"  ({diff:+d})" if diff else "  (no change)"))

    def show_rescan_note(self, text):
        """Shows text under the Rescan button and clears it again after 6 seconds.

        Called by rescan_locations, and by itself (with "") to clear the note. Does nothing
        when the Settings window is closed.
        """
        label = self.rescan_label
        try:
            if label is None or not label.winfo_exists():
                return
            label.config(text=text)
        except tk.TclError:
            # TclError = the label was destroyed meanwhile (Settings closed).
            return
        if self.rescan_job:
            # A second rescan within 6 s: cancel the old timer, so it can't clear the new note.
            self.after_cancel(self.rescan_job)
        self.rescan_job = self.after(6000, lambda: self.show_rescan_note(""))

    @staticmethod
    def norm_path(p):
        """A path in one standard spelling, to compare two paths. abspath makes it complete;
        normcase makes it lower case with backslashes on Windows (where case doesn't matter)."""
        return os.path.normcase(os.path.abspath(p))

    @classmethod
    def canon(cls, key):
        """A location key ready for comparing: keys of zips of a resources folder
        ("builtin:..." / "program:...") are not paths and stay as they are, the others go
        through norm_path."""
        return key if key.startswith(BUILTIN_PREFIXES) else cls.norm_path(key)

    @staticmethod
    def location_title(path):
        """The name shown for a location: the folder's name, or the zip's name without
        ".zip" (the length check keeps a file called just ".zip" from becoming empty)."""
        title = folder_title(path)
        return title[:-4] if title.lower().endswith(".zip") and len(title) > 4 else title

    def zip_origin(self, loc):
        """The tag of a zip location in Settings: "Built-in" when it is part of the program
        (key "program:..."), else "Resources Folder" (a zip of your own resources folder)."""
        return "Built-in" if loc.key.startswith(PROGRAM_PREFIX) else "Resources Folder"

    def builtin_locations(self):
        """The zips that are locations by themselves: every .zip in your resources folder
        (key "builtin:<name>"), then every .zip built into the program ("program:<name>"),
        see zip_folders in config.py.

        Returns a list of Location objects, sorted by folder then name. A zip with the same
        name in both folders is two separate locations (Settings can disable either one).
        """
        locs = []
        for d, prefix in zip_folders():
            try:
                files = sorted(os.listdir(d), key=str.lower)
            except OSError:
                continue                           # that resources folder does not exist
            for f in files:
                p = os.path.join(d, f)
                if f.lower().endswith(".zip") and os.path.isfile(p):
                    locs.append(Location(prefix + f, os.path.splitext(f)[0], "zip", p, builtin=True))
        return locs

    def all_locations(self):
        """Every resource location, in this order: built-in zips, built-in zips that are gone
        but still have a list, then the folders and zips you added (self.folders).

        A gone built-in zip gets a Location with missing=True and no path, so its list (with
        its progress) stays visible and can be removed by the user.
        Every Location gets its permanent id (location_id). This reads both resources folders
        each time it is called.
        """
        locs = self.builtin_locations()
        have = {loc.key for loc in locs}
        for lst in self.lists.values():       # a built-in zip that is gone keeps its list (and progress)
            key = self.loc_keys.get(lst.get("folder"))
            if key and key.startswith(BUILTIN_PREFIXES) and key not in have:
                have.add(key)
                # key.split(":", 1)[1] is the zip's file name; the title drops ".zip".
                locs.append(Location(key, os.path.splitext(key.split(":", 1)[1])[0], "zip",
                                     builtin=True, missing=True))
        for p in self.folders:
            locs.append(Location(p, self.location_title(p),
                                 "zip" if p.lower().endswith(".zip") else "folder", p))
        for loc in locs:
            loc.id = self.location_id(loc.key)
        return locs

    def location_id(self, key):
        """The permanent id of the location with this key (its path, or "builtin:<zip>" /
        "program:<zip>").

        A location seen for the first time gets a new id: "k" plus 6 random hex digits. The
        ids are saved in the location files, so a location keeps its id across starts, after
        Relocate (relocate_location moves the id to the new path), and even when it is
        removed and added again later - then its characters keep their ids too.
        """
        c = self.canon(key)
        lid = self.loc_ids.get(c)
        if lid is None:
            # Not known by its key. Its characters may still be: first by the key remembered
            # with them, then - when a location file was lost or damaged, so the key is gone -
            # by the location's name, which is also the name of its characters folder.
            title = safe_name(os.path.splitext(key.split(":", 1)[1])[0]
                              if key.startswith(BUILTIN_PREFIXES) else self.location_title(key))
            lid = next((i for i, reg in self.registry.items()
                        if reg.get("key") and self.canon(reg["key"]) == c), None) or \
                next((i for i, reg in self.registry.items() if not reg.get("key")
                      and i not in self.loc_keys and safe_name(reg["title"]) == title), None)
            if lid is not None:
                self.loc_ids[c] = lid               # remembered (Relocate needs it)
        if lid is None:
            while True:
                lid = f"k{random.randrange(16 ** 6):06x}"
                if lid not in self.loc_keys and lid not in self.registry:
                    break
            self.loc_ids[c] = lid
        self.loc_keys[lid] = key
        return lid

    def loc_for_key(self, key):
        """The Location with this key (compared with canon), or None. Used by delete_list
        in lists.py."""
        return next((l for l in self.all_locations() if self.canon(l.key) == self.canon(key)), None)

    def read_location(self, loc):
        """-> (image names, {name: source}, alternates, skipped names, error text). A source is
        ("file", path) or ("zip", location key, member).

        Reads one location; called by scan_folder for each one. On a problem it returns empty
        results and a short error text for the location's card (an empty text means "fine").
        In a folder, only the files directly inside it count (sub-folders are not searched),
        plus the images in its "alternates" sub-folder. A zip is read by zip_entries
        (images.py), which also looks inside the zip's folders.
        """
        if loc.missing:
            where = ("built into the program" if loc.key.startswith(PROGRAM_PREFIX)
                     else "in your resources folder")
            return [], {}, {}, [], f"Not {where} any more (progress is kept)"
        found, entries, skipped = {}, [], []
        try:
            if loc.kind == "folder":
                if not os.path.isdir(loc.path):
                    return [], {}, {}, [], "Folder not found (is the drive connected?)"
                listing = os.listdir(loc.path)
                for f in listing:
                    if os.path.splitext(f)[1].lower() in IMAGE_EXTS \
                            and os.path.isfile(os.path.join(loc.path, f)):
                        if valid_name(f):
                            found[f] = ("file", os.path.join(loc.path, f))
                        else:
                            skipped.append(f)      # an image, but not named "01 Name.png"
                # Find the "alternates" sub-folder whatever its upper/lower case.
                adir = next((d for d in listing if d.lower() == ALT_DIR
                             and os.path.isdir(os.path.join(loc.path, d))), None)
                if adir:
                    for f in os.listdir(os.path.join(loc.path, adir)):
                        p = os.path.join(loc.path, adir, f)
                        if os.path.splitext(f)[1].lower() in IMAGE_EXTS and os.path.isfile(p):
                            entries.append((f, ("file", p)))
            else:
                if not os.path.isfile(loc.path):
                    return [], {}, {}, [], "Zip file not found (is the drive connected?)"
                originals, alt_members, skipped = zip_entries(self.store.zip_for(loc.key))
                found = {b: ("zip", loc.key, m) for b, m in originals.items()}
                entries = [(b, ("zip", loc.key, m)) for b, m in alt_members]
        except (OSError, ValueError, KeyError, zipfile.BadZipFile, zipfile.LargeZipFile):
            # A broken or unreadable zip/folder must not stop the other locations from loading.
            return [], {}, {}, [], ("Could not read this zip file" if loc.kind == "zip"
                                    else "Could not read this folder")
        names = sorted(found, key=sort_key)
        # parse_alternates matches each alternate to its original by name (images.py).
        return names, found, parse_alternates(names, entries), sorted(skipped, key=str.lower), ""

    # ---------- Alternate styles ----------
    # self.styles maps a character's id to the label of the chosen alternate. No entry
    # means the original picture. The choice is saved in the character's file (characters.py).
    def style_entry(self, name):
        """The chosen alternate of a character as (label, source, shown name, level), or None
        for the original picture (also when the chosen alternate is not found any more)."""
        label = self.styles.get(name)
        if not label:
            return None
        return next((a for a in self.alternates.get(name, []) if a[0] == label), None)

    def style_of(self, name):
        """The label of the chosen alternate, or "" for the original picture."""
        entry = self.style_entry(name)
        return entry[0] if entry else ""

    def current_source(self, name):
        """Where the picture to show for a character is: the chosen alternate's source, or
        the original's. Used everywhere a picture is drawn (grid, portrait, tiles)."""
        entry = self.style_entry(name)
        return entry[1] if entry else self.sources[name]

    def shown_name(self, name):
        """The name on the name plate: an alternate can bring its own name; otherwise the
        name from the character's file (base_name in characters.py)."""
        entry = self.style_entry(name)
        return entry[2] if entry and entry[2] else self.base_name(name)

    def open_style_menu(self, name, x, y):
        """Pops up the menu to choose a character's style (Original or an alternate).

        Called from the grid's right-click menu and by the style button on the portrait
        (widgets.py). x, y: screen position for the menu. Does nothing while rolling or when
        the character has no alternates. The chosen entry is marked with a check mark.
        """
        alts = self.alternates.get(name)
        if self.rolling or not alts:
            return
        cur = self.style_of(name)
        menu = self.make_menu()
        # The spaces line up the labels of entries without a check mark.
        menu.add_command(label=("\u2713   " if not cur else "       ") + "Original",
                         command=lambda: self.set_style(name, ""))
        for label, *_ in alts:
            # l=label fixes the value now; without it every entry would use the last label.
            menu.add_command(label=("\u2713   " if label == cur else "       ") + label,
                             command=lambda l=label: self.set_style(name, l))
        self.popup_menu(menu, x, y)

    def set_style(self, name, label):
        """Chooses a style for a character ("" = the original picture).

        Called from the style menu. Throws away the cached pictures of that character, makes
        its grid picture again right away, saves the state and redraws the window and the
        Excluded window.
        """
        if self.rolling or name not in self.sources:
            return
        if label and not any(a[0] == label for a in self.alternates.get(name, [])):
            return                                 # not an alternate of this character
        if label:
            self.styles[name] = label
        else:
            self.styles.pop(name, None)
        self.registry_dirty.add(self.char_loc.get(name))      # saved in the character's file
        # self.tiles keys are (name, fast) tuples (see get_tile in grid.py).
        for key in [k for k in self.tiles if k[0] == name]:
            del self.tiles[key]
        self.small_tiles.pop(name, None)
        self.rebuild_thumb(name)
        self.save_state()
        self.refresh_all()
        self.refresh_archive_window()

    # ---------- The location files ----------
    def location_data(self, lid):
        """Everything about one location as plain data for its file (see the module text)."""
        key = self.loc_keys.get(lid, "")
        reg = self.registry.get(lid) or {}
        added = bool(key) and any(self.norm_path(p) == self.canon(key) for p in self.folders)
        return {"version": 1, "id": lid, "title": reg.get("title") or self.location_title(key),
                "key": key, "added": added, "disabled": lid in self.disabled_locs,
                "same_name": dict(reg.get("dupes") or {})}

    def save_locations(self):
        """Writes every location that changed into its own file: "<name> (<id>).json" in
        LOCATIONS_DIR. Called by save_state (state.py).

        self.locs_written remembers each file's path and text, so unchanged locations are not
        written again. A file under an older name, and files of locations the app no longer
        knows, are removed. Raises OSError/ValueError like save_state expects.
        """
        os.makedirs(LOCATIONS_DIR, exist_ok=True)
        ids = set(self.registry) | set(self.loc_keys)
        tidy = set(self.locs_written) != ids       # (also true for the first save after a start)
        for lid in sorted(ids):
            data = self.location_data(lid)
            path = id_file_path(LOCATIONS_DIR, lid, data["title"])
            text = json.dumps(data, sort_keys=True)
            if self.locs_written.get(lid) == (path, text):
                continue
            write_json_safely(path, data)
            for old in id_files(LOCATIONS_DIR, lid):
                if os.path.normcase(old) != os.path.normcase(path):
                    os.remove(old)                 # the file under the location's old name
            self.locs_written[lid] = (path, text)
        if tidy:
            for f in id_files(LOCATIONS_DIR):
                if id_of_file(f) not in ids:
                    os.remove(f)
            self.locs_written = {k: v for k, v in self.locs_written.items() if k in ids}

    def read_location_files(self, order):
        """Reads the location files at start-up (load_state in state.py, after the character
        files). Titles, keys and same-name answers go straight into self.registry.

        order: state.json's "location_order", the ids of the locations you added; ones missing
        from it come last. Returns the rest in the form apply_state understands (the same as
        in a backup): {"folders", "locations", "disabled_locations"}. A damaged file is kept as
        ".damaged" and reported in the problem log; the other locations still load.
        """
        folders, locations, disabled = {}, [], []
        for path in id_files(LOCATIONS_DIR):
            lid = id_of_file(path)
            if not lid:
                continue
            try:
                with open(path, "r", encoding="utf-8-sig") as f:
                    data = json.load(f)
                if not isinstance(data, dict) or not isinstance(data.get("key"), str):
                    raise ValueError("not a location file")
            except (OSError, ValueError) as err:
                log_error(f"The location file {os.path.basename(path)} could not be read", err)
                if isinstance(err, ValueError):
                    try:
                        os.replace(path, path + ".damaged")
                    except OSError:
                        pass
                continue
            reg = self.registry.setdefault(lid, {"title": "", "chars": {}, "dupes": {}, "key": ""})
            reg["title"], reg["key"] = str(data.get("title") or reg["title"]), data["key"]
            same = data.get("same_name")
            reg["dupes"] = {str(k): v for k, v in (same.items() if isinstance(same, dict) else ())
                            if v in ("separate", "alternate")}
            if data["key"]:
                locations.append({"id": lid, "key": data["key"]})
                if data.get("added"):
                    folders[lid] = data["key"]
            if data.get("disabled"):
                disabled.append(lid)
        first = [i for i in (order if isinstance(order, list) else []) if i in folders]
        return {"folders": [folders[i] for i in first + [i for i in folders if i not in first]],
                "locations": locations, "disabled_locations": disabled}

    # ---------- Managing locations ----------
    def ensure_folder_lists(self):
        """Every resource location has its own list named after the folder or zip.

        Removes the lists of locations that are gone (drop_list in lists.py) and creates a
        list for each location that has none yet. Called at start-up (load_state), at the
        start of every scan, and after a backup is restored. Note: a built-in zip that is gone
        is still in all_locations (as "missing"), so its list is kept here. Also forgets the
        "disabled" switch of locations that are gone.
        """
        locs = self.all_locations()
        wanted = {l.id for l in locs}
        # A location that was removed is no longer disabled: added again, it starts enabled.
        self.disabled_locs &= wanted
        for lid in list(self.list_order):                 # lists of locations that are gone
            # list(...) makes a copy, because drop_list removes items from list_order.
            folder = self.lists[lid].get("folder")
            if folder and folder not in wanted:
                self.drop_list(lid)
        for loc in locs:
            if self.folder_list_id(loc.key) is None:
                lid = self.new_list_id()
                # files=None: the list's members are simply the location's images. The list
                # refers to its location by the location's id ("folder").
                self.lists[lid] = new_list_data(self.unique_list_name(loc.title), None, loc.id)
                self.list_order.append(lid)

    def add_location(self, path):
        """Adds a resource location: its characters join All Characters and it gets its own list.
        Returns the id of the new list, or None when the location was already there.

        Called by add_location_dialog (and by the tests). Rescans, saves and redraws.
        A built-in zip can't be added a second time as your own location either.
        """
        path = os.path.normpath(path)
        if (any(self.norm_path(p) == self.norm_path(path) for p in self.folders)
                or any(l.path and self.norm_path(l.path) == self.norm_path(path)
                       for l in self.builtin_locations())):
            return None
        self.folders.append(path)
        self.scan_folder()                     # also creates the location's list
        self.save_state()
        self.refresh_all()
        self.update_settings_info()
        self.refresh_lists_card()
        self.refresh_archive_window()
        return self.folder_list_id(path)

    def add_location_dialog(self, zip_file=False):
        """Lets the user pick a folder (or a zip file when zip_file is True) and adds it.

        Called by the "Add Folder\u2026" and "Add Zip File\u2026" buttons in Settings. The file
        chooser starts in the last added location. Afterwards the user is told when the
        location was already there, could not be read, or holds no images.
        """
        if self.rolling:
            return
        parent = self.settings_win or self
        last = self.folders[-1] if self.folders else None
        if zip_file and last:
            last = os.path.dirname(last)       # for a zip, start in the folder around it
        # While the Windows file dialog is open, on_main_focus (dialogs.py) must keep still.
        self.native_dialog_open = True
        try:
            if zip_file:
                path = filedialog.askopenfilename(
                    parent=parent, title="Add a Zip File with Character Images",
                    filetypes=[("Zip Files", "*.zip"), ("All Files", "*.*")], initialdir=last)
            else:
                path = filedialog.askdirectory(
                    parent=parent, title="Add a Resource Location with Character Images",
                    initialdir=last)
        finally:
            self.native_dialog_open = False
            # The Windows file chooser can leave the Settings window behind the main window
            # (and with it the grab that blocks the main window): bring it back right away.
            # The second try 150 ms later catches Windows reordering the windows a bit late.
            self.reclaim_modal(parent)
            self.after(150, lambda: self.reclaim_modal(parent))
        if not path:                           # the user pressed Cancel
            return
        if zip_file and not zipfile.is_zipfile(path):
            self.ask("Not a Zip File", "That file is not a valid zip file.")
            return
        if self.add_location(path) is None:
            self.ask("Already Added", "This resource location is already in the app.")
            return
        # folder_files is kept by location id; loc_status by the location's key (its
        # normpath'ed path, as stored by add_location).
        loc_id = self.loc_ids.get(self.canon(os.path.normpath(path)))
        if not self.folder_files.get(loc_id):
            if self.loc_status.get(os.path.normpath(path)):
                self.ask("Could Not Read It", self.loc_status[os.path.normpath(path)] + ".")
            else:
                self.ask("No Images Found",
                         "That " + ("zip file" if zip_file else "folder") +
                         " has no image files (png, jpg, jpeg, gif, bmp, webp).")

    def toggle_location(self, lid):
        """The Disable / Enable button of a location in Settings. A disabled location's
        characters leave play (also All Characters and your own lists) and its list is not
        offered above the grid; ids and progress stay. Handy when the same zip is both built
        into the program and in your resources folder. Saves and redraws."""
        if self.rolling:
            return
        if lid in self.disabled_locs:
            self.disabled_locs.discard(lid)
        else:
            self.disabled_locs.add(lid)
            if self.cur_list.get("folder") == lid:  # its list was open: back to All Characters
                self.active_list = MAIN_LIST
        self.scan_folder()
        self.refresh_all()
        self.save_state()
        self.update_settings_info()                # its card, and the "without an image" count
        self.refresh_lists_card()                  # its list's count, "open", "disabled"

    def remove_location(self, path):
        """Removes one of your own resource locations after asking, together with its list.

        Called by the "Remove" button on a location's card in Settings, and by delete_list
        (lists.py) when the list of a location is deleted. The image files are not touched.
        Afterwards the user is asked whether the list's history goes too.
        """
        if self.rolling:
            return
        lid = self.folder_list_id(path)
        list_name = self.lists[lid]["name"] if lid else self.location_title(path)
        if not self.ask("Remove Resource Location",
                        f"Remove \u201c{self.location_title(path)}\u201d?\nIts characters disappear from All "
                        f"Characters (unless they are also in another location) and the list "
                        f"\u201c{list_name}\u201d is deleted with its progress. Your files are "
                        "not touched.", ok="Remove", cancel="Cancel", danger=True):
            return
        self.folders = [p for p in self.folders if self.norm_path(p) != self.norm_path(path)]
        self.scan_folder()                    # also drops the location's list
        self.shown = self.current
        self.save_state()
        self.refresh_all()
        self.update_settings_info()
        self.refresh_lists_card()
        self.refresh_archive_window()
        self.offer_delete_history(lid, list_name)    # keep or delete its history (history.py)

    def relocate_location(self, old, new):
        """Points one of your own locations to a new place (it was moved, or the drive letter
        changed), keeping its list and all progress. Returns True when it was changed.

        old: the location's current (missing) path; new: the folder or zip chosen instead.
        Refused when new is already one of the locations. The location keeps its position in
        the order of locations and its id (location_id), so its list, its characters (with
        their ids, see characters.py) and their history simply stay with it.
        Called by relocate_dialog (and by the tests). Rescans, saves and redraws.
        """
        new = os.path.normpath(new)
        if (any(self.norm_path(p) == self.norm_path(new) for p in self.folders)
                or any(l.path and self.norm_path(l.path) == self.norm_path(new)
                       for l in self.builtin_locations())):
            return False
        old_c = self.norm_path(old)
        idx = next((i for i, p in enumerate(self.folders) if self.norm_path(p) == old_c), None)
        if idx is None:
            return False
        self.folders[idx] = new
        loc_id = self.loc_ids.pop(old_c, None)           # the id moves to the new path
        if loc_id is not None:
            # An older id that still points to the new path (that folder was added and
            # removed before) is dropped, so only this location's id belongs to it.
            new_c = self.canon(new)
            for other, key in list(self.loc_keys.items()):
                if other != loc_id and self.canon(key) == new_c:
                    del self.loc_keys[other]
                    if other in self.registry:
                        self.registry[other]["key"] = ""
            self.loc_ids[new_c] = loc_id
            self.loc_keys[loc_id] = new
        self.scan_folder()
        self.shown = self.current
        self.save_state()
        self.refresh_all()
        self.update_settings_info()
        self.refresh_lists_card()
        self.refresh_archive_window()
        return True

    def relocate_dialog(self, old):
        """The "Relocate..." button of a missing location: lets the user pick where it is now
        (a folder, or a zip file when the location was a zip) and moves it there."""
        if self.rolling:
            return
        parent = self.settings_win or self
        is_zip = old.lower().endswith(".zip")
        # Start the file chooser in the closest folder that still exists.
        start = os.path.dirname(old)
        while start and not os.path.isdir(start) and os.path.dirname(start) != start:
            start = os.path.dirname(start)
        start = start if start and os.path.isdir(start) else None
        self.native_dialog_open = True
        try:
            if is_zip:
                path = filedialog.askopenfilename(
                    parent=parent, title=f"Where Is “{self.location_title(old)}” Now?",
                    filetypes=[("Zip Files", "*.zip"), ("All Files", "*.*")], initialdir=start)
            else:
                path = filedialog.askdirectory(
                    parent=parent, title=f"Where Is “{self.location_title(old)}” Now?",
                    initialdir=start)
        finally:
            self.native_dialog_open = False
            self.reclaim_modal(parent)                   # (see add_location_dialog)
            self.after(150, lambda: self.reclaim_modal(parent))
        if not path:
            return
        if is_zip and not zipfile.is_zipfile(path):
            self.ask("Not a Zip File", "That file is not a valid zip file.")
            return
        if not self.relocate_location(old, path):
            self.ask("Already Added", "This resource location is already in the app.")

    def refresh_locations_card(self):
        """Redraws the "Resource Locations" card in Settings from scratch.

        One row per location: its name, path, number of characters or its problem (or
        "Disabled"), the skipped files (wrong name format), a Disable / Enable button
        (toggle_location), and a Remove button (with Relocate... when the location was not
        found) - or, for a zip of a resources folder, a "Built-in" or "Resources Folder" tag
        (zip_origin).
        Does nothing while the Settings window is closed (self.locations_box is None then).
        """
        box = self.locations_box
        try:
            if box is None or not box.winfo_exists():
                return
        except tk.TclError:
            return
        for child in box.winfo_children():     # throw away the old rows, then build new ones
            child.destroy()
        locs = self.all_locations()
        if not locs:
            tk.Label(box, text="No resource location yet. Add a folder or a zip file with your "
                               "character images.", bg=SURFACE, fg=GOLD, font=font(11),
                     justify="left", wraplength=px(440)).pack(anchor="w", pady=(0, px(4)))
        for loc in locs:
            row = tk.Frame(box, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
            row.pack(fill="x", pady=px(3))
            if loc.builtin:                        # a zip of a resources folder: no Remove here
                # mix(..., .78): mostly card colour with a hint of the accent colour.
                # "Built-in": part of the program; "Resources Folder": from your own folder.
                tk.Label(row, text=self.zip_origin(loc), bg=mix(ACCENT, CARD, .78), fg=TEXT, font=font(10, True),
                         padx=px(10), pady=px(3)).pack(side="right", padx=px(12), pady=px(8))
            else:
                # p=loc.path fixes the path now, so each button removes its own location.
                RoundButton(row, "Remove", lambda p=loc.path: self.remove_location(p), "danger",
                            width=px(88), height=px(34), size=11,
                            canvas_bg=CARD).pack(side="right", padx=px(10), pady=px(8))
                if not os.path.exists(loc.path):
                    # Moved or on a drive that is not connected: offer to point it elsewhere.
                    RoundButton(row, "Relocate\u2026", lambda p=loc.path: self.relocate_dialog(p),
                                "primary", width=px(100), height=px(34), size=11,
                                canvas_bg=CARD).pack(side="right", pady=px(8))
            # Every location can be switched off and on (toggle_location).
            off = loc.id in self.disabled_locs
            RoundButton(row, "Enable" if off else "Disable",
                        lambda i=loc.id: self.toggle_location(i), "primary" if off else "neutral",
                        width=px(88), height=px(34), size=11,
                        canvas_bg=CARD).pack(side="right", padx=(0, px(4)), pady=px(8))
            text = tk.Frame(row, bg=CARD)
            text.pack(side="left", fill="x", expand=True, padx=(px(12), 0), pady=px(8))
            # Characters with an image (those without one get their own line below).
            n = sum(1 for c in self.folder_files.get(loc.id, []) if not self.is_missing(c))
            error = self.loc_status.get(loc.key)
            if error is None:                      # not scanned yet
                error = ""
            # fit_text shortens the title with "..." so it fits in 250 pixels.
            tk.Label(text, text=fit_text(loc.title + (" (zip)" if loc.kind == "zip" else ""),
                                         self.f_card, px(250)), bg=CARD,
                     fg=TEXT, font=font(12, True), anchor="w").pack(fill="x")
            where = loc.path
            if where:                              # a missing built-in zip has no path
                tk.Label(text, text=where, bg=CARD, fg=DIM, font=font(10), anchor="w", justify="left",
                         wraplength=px(270)).pack(fill="x")
            tk.Label(text, text=(error if error else f"{n} character{'s' if n != 1 else ''}"),
                     bg=CARD, fg=GOLD if error else MUTED, font=font(10), anchor="w",
                     justify="left", wraplength=px(270)).pack(fill="x")
            skipped = self.loc_skipped.get(loc.key) or []
            if skipped and not error:
                # Name at most 3 skipped files, then "..." for the rest.
                shown = ", ".join(skipped[:3]) + ("\u2026" if len(skipped) > 3 else "")
                tk.Label(text, text=f"{len(skipped)} image{'s' if len(skipped) != 1 else ''} skipped "
                                    f"(name must look like \u201c01 Name.png\u201d, number up to "
                                    f"{MAX_NUMBER}): {shown}",
                         bg=CARD, fg=GOLD, font=font(10), anchor="w", justify="left",
                         wraplength=px(270)).pack(fill="x")
            lost = self.missing_chars.get(loc.id) or []
            if lost and not error:
                # Saved characters of this location whose image was not found this time.
                names = ", ".join(self.base_name(c) for c in lost[:3]) + ("\u2026" if len(lost) > 3 else "")
                tk.Label(text, text=f"{len(lost)} character{'s' if len(lost) != 1 else ''} without "
                                    f"an image (progress is kept): {names}",
                         bg=CARD, fg=GOLD, font=font(10), anchor="w", justify="left",
                         wraplength=px(270)).pack(fill="x")
