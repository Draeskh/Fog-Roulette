r"""Fog Roulette - Character ids: every character gets a permanent id, saved per location.

WHAT THIS FILE IS FOR
The app used to know a character only by its file name, e.g. "01 The Trapper.png". Renaming
or renumbering the file (to "02 The Trapper.png") then looked like a brand-new character, and
its progress, lists, style and history were lost. Now every character has a permanent id such
as "c3fa9c21b". Progress, lists, excluded characters, styles and the history all store that
id; the file name is only where the picture currently is.

Every character has a file of its own. They are in the folder "characters" in the app folder
(CHARS_DIR in config.py), in one subfolder per resource location:
    characters\<location name> (<location id>)\<number> <name> (<character id>).json
    e.g. characters\Killers (k3fa9c2)\01 The Trapper (c3fa9c21b).json
The number is written exactly as in the image's file name, zeros included. When the image is
renumbered or renamed, the file gets the new name; the id stays. Each file holds everything
about its character:
    {"version": 2, "id": <character id>, "location": <location id>,
     "number": 1 (the value used for sorting), "name": "The Trapper",
     "file": "01 The Trapper.png",
     "alts": [alternate file names], "alt_names": [the "!" names of its alternates],
     "type": <its resource type (resources.py), e.g. "perks"; left out for a character>,
     "for": <the name of the character it belongs to, from the resource file (assign.py)>,
     "style": <the alternate chosen now; left out for the original picture>,
     "created": <when it was first seen, seconds since 1970>,
     "missing": <since when its image is gone; left out while it is there>}
Progress (won, excluded) is not in here, because every list has its own (state.py), and the
games are in the Statistics (history.py).

Perks and equipment (the other resource types, resources.py) are kept exactly like characters:
whatever the text here says about a character is true for them as well. Each type is matched for
itself, so a perk never takes the place of a character with the same name.

In memory, self.registry keeps the characters of each location together:
    {<location id>: {"title", "key", "dupes", "chars": {<character id>: ENTRY, ...}}}
ENTRY holds "file", "name", "alts", "alt_names", "created" and "missing" from above ("alts" is
kept so a later scan can tell whether the alternates changed; matching uses "file", "name"
and "alt_names"). The chosen style is in self.styles while the app runs.
"title" (the name of the folder or zip), "key", "dupes", and "name" and "types" from its resource
file (as read the last time) belong to the location and are saved in its own file
(save_locations in locations.py). "dupes" remembers the answer to the question asked when one
location has two images with the same name (see ask_duplicates): {<name in lower case>:
"separate" or "alternate"}. For perks and equipment the name has the type in front ("perks:sprint").
Until version 0.1.2 all characters of a location shared one file. load_registry still reads
those files; save_registry then writes the new ones and removes them.

HOW A FILE FINDS ITS CHARACTER (match_characters, used by scan_folder in locations.py)
For each location, the images found are matched to the saved entries in this order:
1. the same file name (upper/lower case does not matter),
2. the same name without the number - so a renumbered file keeps its character,
3. one of the same "!" alternate names (e.g. "!The Krampus") - for a character whose own
   name was changed but whose named alternates were not,
4. a second image with a name the location already has ("03 The Trapper" next to
   "02 The Trapper"): the user's saved answer decides - another character, or an alternate
   of the first one. Without an answer yet, the image waits (it is not shown) and the user
   is asked once (ask_duplicates).
5. anything left becomes a new character with a new id.
Entries that found no image keep their id, progress and history, and are shown with a
placeholder picture (see CHARACTERS WITHOUT AN IMAGE below).

The same name in two different locations is two characters (e.g. "The Wraith" in a Dead by
Daylight folder and one in an Apex Legends folder). Such characters show a small location
tag (location_tag), so they can be told apart; Settings can also tag every character.

CharactersMixin is a mixin: one piece of the main window class FogRoulette (app.py). Its
methods run with `self` being the main window.

CHARACTERS WITHOUT AN IMAGE
A saved character whose image is not found (in a location that could be read) stays in play
with a placeholder picture drawn by the app (MISSING_SOURCE / placeholder_image in
images.py; nothing is written into your folders). With "Exclude Them Automatically" on
(Settings > Resources > Characters without an Image) they are left out of play instead
and listed in the Excluded window; they come back by themselves when the image is found again. After start-up
one warning sums up what changed (show_scan_news), and the Unmatched Characters window lets
you link a renamed image to its character or forget a character.

MAIN PARTS (in the order they appear)
1. match_characters(): the matching rules above, as a plain function (easy to test).
2. Loading and saving the character files: load_registry, read_old_character_files,
   read_character_file, restore_registry, registry_for, character_folder, character_data,
   save_registry.
3. Names: char_id, base_name (the name from the file), location_tag, label_name, and the
   tag settings (set_tags_doublets, set_tags_numbers, set_tags_always, set_resource_tags).
4. Characters without an Image: is_missing, is_auto_excluded, set_auto_exclude,
   show_scan_news, link_character, forget_character, replace_char_everywhere.
5. The Unmatched Characters window: open_unmatched, refresh_unmatched_window,
   open_link_menu.
6. ask_duplicates(): the question for two images with the same name in one location.
"""
import json
import os
import random
import tkinter as tk
from tkinter import ttk
from PIL import ImageTk
from .resources import TYPE_KEYS, TYPE_NAMES, TYPE_ONE
from .config import (CHARS_DIR, PROGRAM_PREFIX, good_time, id_file_path, id_files, id_folder, id_folders,
                     id_of_file, log_error, read_json_file, swap_in_check, write_json_safely)
from .images import MISSING_SOURCE, display_name, file_digits, file_number, sort_key
from .theme import BG, BORDER, CARD, MUTED, TEXT, font, px
from .widgets import RoundButton

REGISTRY_VERSION = 2         # the format of the character files (1 = one file per location)
ENTRY_KEYS = ("file", "name", "alts", "alt_names", "created", "missing", "type", "for")   # see the module text


def clean_entry(data):
    """The ENTRY of one character (see the module text) made from saved data, with "file" checked
    already: only the known keys, and nothing of a wrong type (the file may have been edited)."""
    entry = {k: data[k] for k in ENTRY_KEYS if k in data}
    if not isinstance(entry.get("name"), str):
        entry["name"] = display_name(entry["file"])
    for key in ("alts", "alt_names"):
        if key in entry:
            entry[key] = [a for a in entry[key] if isinstance(a, str)] if isinstance(entry[key], list) else []
    if "created" in entry and good_time(entry["created"]) is None:
        del entry["created"]
    # A character has no "type". A type that is not known now is kept: it may be added again.
    if not isinstance(entry.get("type"), str) or entry["type"] in ("", "characters"):
        entry.pop("type", None)
    if not isinstance(entry.get("for"), str) or not entry["for"]:
        entry.pop("for", None)
    return entry


def match_characters(entries, files, alt_names, dupes):
    """Matches the images of one location to its saved characters (see the module text).

    entries:   {character id: ENTRY} saved for this location
    files:     the character image names found now (originals, not alternates)
    alt_names: {file name: set of its alternates' "!" names in lower case}
    dupes:     {name in lower case: "separate" or "alternate"} - the saved answers

    Returns a dict:
      "assigned"   {file: character id} for files that belong to a saved character
      "new"        [files] that become new characters
      "alternate"  {file: main file} for files that are alternates of another image
      "pending"    {name in lower case: [files]} still waiting for the user's answer
      "missing"    [character ids] whose image was not found
      "renamed"    [(old file, new file)] files that were matched by rule 2 or 3
    """
    assigned, used, renamed = {}, set(), []
    by_file = {}
    for cid, e in entries.items():
        by_file.setdefault(str(e.get("file", "")).lower(), cid)
    for f in files:                                        # rule 1: the same file name
        cid = by_file.get(f.lower())
        if cid is not None and cid not in used:
            assigned[f] = cid
            used.add(cid)
    rest = [f for f in files if f not in assigned]
    free = {cid: e for cid, e in entries.items() if cid not in used}

    def take(f, cid):
        """Gives file f to the saved character cid (rules 2 and 3)."""
        assigned[f] = cid
        renamed.append((free[cid].get("file", ""), f))
        del free[cid]
        rest.remove(f)
    for f in list(rest):                                   # rule 2: same name, other number
        name = display_name(f).lower()
        cands = sorted((sort_key(e.get("file", "")), cid) for cid, e in free.items()
                       if str(e.get("name", "")).lower() == name)
        if cands:
            take(f, cands[0][1])
    for f in list(rest):                                   # rule 3: a shared "!" alternate name
        mine = alt_names.get(f) or set()
        if not mine:
            continue
        cands = sorted((sort_key(e.get("file", "")), cid) for cid, e in free.items()
                       if mine & {str(a).lower() for a in e.get("alt_names", [])})
        if cands:
            take(f, cands[0][1])
    # Rule 4: a name that the location already has (or that two new files share).
    first_of = {}                                          # name -> the image that is "the" one
    for f in sorted(assigned, key=sort_key):
        first_of.setdefault(display_name(f).lower(), f)
    new, alternate, pending = [], {}, {}
    for f in sorted(rest, key=sort_key):
        name = display_name(f).lower()
        main = first_of.get(name)
        if main is None:                                   # the first image with this name
            first_of[name] = f
            new.append(f)
            continue
        decision = dupes.get(name)
        if decision == "alternate":
            alternate[f] = main
        elif decision == "separate":
            new.append(f)
        else:
            pending.setdefault(name, [main]).append(f)
    return {"assigned": assigned, "new": new, "alternate": alternate, "pending": pending,
            "missing": sorted(free), "renamed": renamed}


class CharactersMixin:
    """Part of the FogRoulette window class: character ids and the character files."""

    # ---------- 2. Loading and saving ----------
    def load_registry(self):
        """Reads every character file into self.registry (see the module text) and the chosen
        alternates into self.styles. Called once at start-up by load_state (state.py), before
        the location files, which add each location's title, key and same-name answers.
        """
        self.registry, self.chars_written, self.old_char_files = {}, {}, []
        self.read_old_character_files()          # from before 0.1.3: one file per location
        folders = id_folders(CHARS_DIR)
        for i, (loc_id, folder) in enumerate(folders.items()):
            title = os.path.basename(folder).rsplit(" (", 1)[0]
            self.loading_step(0.05 + 0.06 * i / len(folders),
                              f"Reading characters\u2026  {i + 1} / {len(folders)}  \u00b7  {title}")
            reg = self.registry.setdefault(loc_id, {"title": title, "chars": {}, "dupes": {},
                                                    "key": ""})
            # Oldest first, so if a crash ever left two files of one character, the newer wins.
            for path in sorted(id_files(folder), key=self.file_time):
                self.read_character_file(path, loc_id, reg)

    @staticmethod
    def file_time(path):
        """When a file was last changed (0 when it can't be read); for sorting."""
        try:
            return os.path.getmtime(path)
        except OSError:
            return 0

    def read_character_file(self, path, loc_id, reg):
        """Reads one character file into reg (the location's data) and self.styles.

        A damaged file does not lose the character: its id, number and name are also in the
        file's name, so it is rebuilt from there. The damaged file is kept as ".damaged" and
        reported in the problem log.
        """
        cid = id_of_file(path)
        if not cid:
            return                               # not a file of this app
        data = read_json_file(path, f"The character file {os.path.basename(path)}",
                              lambda d: isinstance(d.get("file"), str))
        if data is None:
            stem = os.path.basename(path).rsplit(" (", 1)[0]
            reg["chars"].setdefault(cid, {"file": stem + ".png", "name": display_name(stem + ".png")})
            if not os.path.exists(path):         # it was damaged (not only locked for a moment)
                self.registry_dirty.add(loc_id)
            return
        older = self.chars_written.setdefault(loc_id, {}).get(cid)
        if older:                                # two files of one character: this is the newer
            try:
                os.remove(older[0])
            except OSError:
                pass
        reg["chars"][cid] = clean_entry(data)
        if isinstance(data.get("style"), str) and data["style"]:
            self.styles[cid] = data["style"]
        self.chars_written[loc_id][cid] = (path, json.dumps(data, sort_keys=True))

    def read_old_character_files(self):
        """Reads the character files from before version 0.1.3 (one per location, directly in
        the characters folder). save_registry writes the new files and removes these."""
        for path in id_files(CHARS_DIR):
            data = read_json_file(path, f"The character file {os.path.basename(path)}",
                                  lambda d: isinstance(d.get("chars"), dict))
            if data is None:
                continue
            loc = str(data.get("loc") or "")
            if loc:
                self.registry[loc] = self.checked_registry(data)
                self.registry_dirty.add(loc)
                self.old_char_files.append(path)

    @staticmethod
    def checked_registry(data):
        """One location's data for self.registry, made from an old character file or a backup;
        entries that do not look right are left out."""
        dupes = data.get("dupes")
        return {"title": str(data.get("title") or ""),
                "chars": {str(c): clean_entry(e)
                          for c, e in data["chars"].items()
                          if isinstance(e, dict) and isinstance(e.get("file"), str)},
                "dupes": {str(k): v for k, v in (dupes.items() if isinstance(dupes, dict) else ())
                          if v in ("separate", "alternate")},
                "key": str(data.get("key") or ""), "name": str(data.get("name") or ""),
                "types": [t for t in data.get("types") or () if isinstance(t, str)]}

    def restore_registry(self, data):
        """Takes over the characters from a backup (apply_backup in state.py): they replace
        everything that was there. Entries that do not look right are skipped. The new files
        are written by the next save_registry (the scan of the restore)."""
        self.registry = {str(loc_id): self.checked_registry(reg) for loc_id, reg in data.items()
                         if isinstance(reg, dict) and isinstance(reg.get("chars"), dict)}
        for folder in [CHARS_DIR, *id_folders(CHARS_DIR).values()]:
            for path in id_files(folder):
                try:
                    os.remove(path)
                except OSError:
                    pass
            if folder != CHARS_DIR:
                try:
                    os.rmdir(folder)             # only works when it is empty now
                except OSError:
                    pass
        self.chars_written, self.old_char_files = {}, []
        self.registry_dirty = set(self.registry)

    def registry_for(self, loc):
        """The saved data of Location loc (created empty for a new location)."""
        reg = self.registry.setdefault(loc.id, {"title": loc.title, "chars": {}, "dupes": {},
                                                "key": loc.key})
        if reg["title"] != loc.title or reg.get("key") != loc.key:
            reg["title"], reg["key"] = loc.title, loc.key   # renamed or relocated
            self.registry_dirty.add(loc.id)        # (its folder gets the new name)
        return reg

    def new_char_id(self):
        """A new, unused character id: "c" plus 8 random hex digits."""
        taken = self.taken_ids
        if taken is None:                         # made once per scan (scan_folder resets it)
            taken = self.taken_ids = {c for reg in self.registry.values() for c in reg["chars"]}
        while True:
            cid = f"c{random.randrange(16 ** 8):08x}"
            if cid not in taken:
                taken.add(cid)
                return cid

    def character_folder(self, loc_id):
        """The folder with a location's character files, made when needed. When the location
        got a new name, the folder is renamed (id_folder in config.py)."""
        path = id_folder(CHARS_DIR, loc_id, self.registry[loc_id]["title"])
        self.chars_written[loc_id] = {                 # the files moved along with it
            cid: (os.path.join(path, os.path.basename(p)), text)
            for cid, (p, text) in self.chars_written.get(loc_id, {}).items()}
        return path

    def character_data(self, loc_id, cid):
        """Everything about one character as plain data for its file (see the module text)."""
        entry = self.registry[loc_id]["chars"][cid]
        data = {"version": REGISTRY_VERSION, "id": cid, "location": loc_id,
                "number": file_number(entry["file"]), **entry}
        if self.styles.get(cid):
            data["style"] = self.styles[cid]
        return data

    def save_registry(self):
        """Writes the character files of the locations that changed (self.registry_dirty).

        Of those, only the characters that really changed are written: self.chars_written
        remembers each file's path and text. A renumbered character's file under the old name
        and the files of deleted characters are removed. Called after every scan and by
        save_state. A failure goes to the problem log once and is tried again with the next
        save. The files from before version 0.1.3 are removed once everything is written.
        """
        failed = set()
        for loc_id in sorted(self.registry_dirty & set(self.registry)):
            try:
                folder = self.character_folder(loc_id)
                written = self.chars_written.setdefault(loc_id, {})
                chars = self.registry[loc_id]["chars"]
                for cid, entry in chars.items():
                    data = self.character_data(loc_id, cid)
                    label = f"{file_digits(entry['file'])} {display_name(entry['file'])}".strip()
                    path = id_file_path(folder, cid, label)
                    text = json.dumps(data, sort_keys=True)
                    old = written.get(cid)
                    if old == (path, text):
                        continue
                    write_json_safely(path, data)
                    written[cid] = (path, text)
                    if old and os.path.normcase(old[0]) != os.path.normcase(path) \
                            and os.path.exists(old[0]):
                        os.remove(old[0])        # the file under its old number or name
                for cid in [c for c in written if c not in chars]:      # deleted characters
                    if os.path.exists(written[cid][0]):
                        os.remove(written[cid][0])
                    del written[cid]
            except (OSError, ValueError) as err:
                failed.add(loc_id)
                if not self.chars_save_failed:
                    log_error("Saving the character files failed", err)
        self.registry_dirty, self.chars_save_failed = failed, bool(failed)
        if self.old_char_files and not failed:
            try:
                self.save_locations()            # they also held titles and same-name answers
                for path in self.old_char_files:
                    os.remove(path)
                self.old_char_files = []
            except (OSError, ValueError) as err:
                log_error("Removing the old character files failed", err)
                self.old_char_files = []         # tried again at the next start

    # ---------- 3. Names ----------
    def char_entry(self, cid):
        """The saved ENTRY of a character id, or None."""
        reg = self.registry.get(self.char_loc.get(cid))
        return reg["chars"].get(cid) if reg else None

    def char_file(self, cid):
        """The image file name of a character (its last known one), e.g. "01 The Trapper.png".
        Used for sorting (sort_key in images.py): its number decides the order."""
        e = self.char_entry(cid)
        return e["file"] if e else str(cid)

    def char_id(self, file):
        """The id of the character whose image is the file name `file` (e.g. "01 The
        Trapper.png"), or None. With the same file name in several locations, the one that
        comes first in All Characters. Mainly for the tests."""
        low = file.lower()
        for cid in [c for ids in self.resources.values() for c in ids]:
            if self.char_file(cid).lower() == low:
                return cid
        for cid in self.char_loc:                    # also characters without an image
            if self.char_file(cid).lower() == low:
                return cid
        return None

    def base_name(self, cid):
        """The character's name from its file name, without the number: "The Trapper"."""
        e = self.char_entry(cid)
        return str(e.get("name") or display_name(e["file"])) if e else str(cid)

    def location_tag(self, cid):
        """The tag shown for a character - its location's name - or "" when no tag is shown.

        Settings > Appearance > Tags on Cards decides: "Tags for the Same Name in Two
        Locations" (on by default) tags characters whose name another character also has;
        "Tags for All Characters" tags every character. If two characters with the same name
        would still get the same tag (both in one location, or two locations with the same
        name), the number of the file is added ("Killers #03") - unless "Numbers for
        Same-Name Characters" is switched off (tags_numbers). The tag is drawn under
        the name plate of the grid card and added to the name in lists, the Statistics and the
        Excluded window (label_name). find_twins works the tags out after every scan.
        """
        if self.tags_doublets and cid in self.twin_tags:
            return self.with_number(cid, self.twin_tags[cid])
        if not self.tags_always:
            return ""
        return self.with_number(cid, self.twin_tags.get(cid)
                                or self.loc_tags.get(self.char_loc.get(cid), ""))

    def with_number(self, cid, tag):
        """Adds the file's number to a tag ("Killers" -> "Killers #03") when the tag alone
        cannot tell this character from another one (self.twin_numbers) and the Numbers
        option is on."""
        number = self.twin_numbers.get(cid)
        return f"{tag} #{number}" if number and self.tags_numbers else tag

    def label_name(self, cid):
        """The shown name plus the tags when needed: "The Wraith (Apex Legends)"; for a resource of
        a character "Bloody Coil (The Trapper)"."""
        tag = ", ".join(t for t in (self.owner_tag(cid), self.location_tag(cid)) if t)
        return f"{self.shown_name(cid)} ({tag})" if tag else self.shown_name(cid)

    def find_twins(self):
        """Works out the location tags. Called by scan_folder.

        self.loc_tags: location id -> the name shown in its tags: the location's name, with
        " (Built-in)" for a zip built into the program while another location in play has the
        same title (usually the same zip in your resources folder, see zip_origin).
        self.twin_tags: character id -> its location's tag, for characters whose name
        (ignoring case) is used by more than one character. When even the tag cannot tell
        two of them apart (same name twice in one location), the file's number is
        remembered in self.twin_numbers (id -> "03") and added by with_number."""
        everything = [c for ids in self.resources.values() for c in ids]
        in_play = {self.char_loc.get(c) for c in everything}
        titles = {}
        for lid in in_play:
            reg = self.registry.get(lid)
            titles[lid] = self.loc_title(lid) if reg else ""
        self.loc_tags = {}
        for lid, title in titles.items():
            clash = any(t.lower() == title.lower() for o, t in titles.items() if o != lid)
            program = self.loc_keys.get(lid, "").startswith(PROGRAM_PREFIX)
            self.loc_tags[lid] = f"{title} (Built-in)" if clash and program else title
        by_name = {}
        for cid in everything:
            # (A perk may have the name of a character, and two characters add-ons of one name.)
            key = self.char_type.get(cid), self.base_name(cid).lower(), tuple(sorted(self.owners.get(cid, ())))
            by_name.setdefault(key, []).append(cid)
        self.twin_tags, self.twin_numbers = {}, {}
        for group in by_name.values():
            if len(group) < 2:
                continue
            titles = {cid: self.loc_tags.get(self.char_loc.get(cid), "") for cid in group}
            for cid in group:
                same = [c for c in group if titles[c].lower() == titles[cid].lower()]
                number = file_digits(self.char_file(cid))     # as written: "03"
                self.twin_tags[cid] = titles[cid]
                if len(same) > 1:
                    self.twin_numbers[cid] = number

    def set_tags_doublets(self, on):
        """Settings: tags for characters whose name is also in another location (on/off)."""
        self.tags_doublets = bool(on)
        self.tags_changed()

    def set_tags_numbers(self, on):
        """Settings: the file's number in the tag when the location alone cannot tell two
        characters apart (on/off)."""
        self.tags_numbers = bool(on)
        self.tags_changed()

    def set_tags_always(self, on):
        """Settings: a location tag on every character (on/off)."""
        self.tags_always = bool(on)
        self.tags_changed()

    def set_resource_tags(self, on):
        """Settings: the resource type (Character, Perk, Equipment) on every card of the grid
        (on/off). Drawn by draw_grid (grid.py)."""
        self.resource_tags = bool(on)
        self.tags_changed()

    def tags_changed(self):
        """Saves a tag setting and redraws everything that shows names."""
        self.save_state()
        self.update_tags_card()
        self.draw_grid()
        self.refresh_archive_window()
        self.refresh_history_window()

    # ---------- 4. Characters without an image ----------
    def is_missing(self, cid):
        """True when the character's image was not found (it shows the placeholder)."""
        return self.sources.get(cid) == MISSING_SOURCE

    def is_auto_excluded(self, cid):
        """True when the character is kept out of play because its image is missing and
        "Exclude Them Automatically" is on (Settings > Resources)."""
        return self.auto_exclude_missing and self.is_missing(cid)

    def set_auto_exclude(self, on):
        """Settings: exclude characters without an image automatically (on/off). Nothing is
        written into the lists' Excluded sets, so switching it off brings them all back."""
        self.auto_exclude_missing = bool(on)
        self.rebuild_active()
        self.shown = self.current
        self.save_state()
        self.refresh_all()
        self.refresh_archive_window()
        self.update_missing_card()

    def missing_ids(self):
        """Every character (perk, equipment) whose image is missing in a location that could be
        read, in the order of the lists."""
        return [c for ids in self.resources.values() for c in ids if self.is_missing(c)]

    def show_scan_news(self):
        """The one warning after start-up: characters that are new, or that lost their image,
        since the last start (self.scan_news, filled by match_location in locations.py).

        Only images of locations that were known before count as new, so adding a location
        brings no warning. "Show" opens the Unmatched Characters window.
        """
        news, self.scan_news = self.scan_news, {"new": [], "missing": []}
        parts = []
        for ids, before, after in ((news["new"], "new ", ""), (news["missing"], "", " without an image")):
            for kind in TYPE_KEYS:               # "2 new characters", "1 perk without an image"
                n = sum(self.char_type.get(c) == kind for c in ids)
                if n:
                    noun = (TYPE_ONE if n == 1 else TYPE_NAMES)[kind].lower()
                    parts.append(f"{n} {before}{noun}{after}")
        if not parts:
            return
        text = ", ".join(parts[:-1]) + (" and " if parts[1:] else "") + parts[-1] + " since the last start."
        if news["missing"]:
            text += ("\n\nCharacters without an image keep their progress and show a placeholder"
                     + (" (they are excluded automatically)." if self.auto_exclude_missing else ".")
                     + " If a file was renamed, link it to its character in the Unmatched Characters window.")
        if self.ask("Characters Changed", text, ok="Show", cancel="OK"):
            self.open_unmatched()

    def link_character(self, old, new):
        """Unmatched window: the image of character `new` really belongs to `old`, the
        character without an image (e.g. the file was renamed). old takes over new's image;
        every list, progress mark, style and history entry of new moves to old; new's id is
        deleted. Rescans, saves and redraws."""
        loc = self.char_loc.get(old)
        reg = self.registry.get(loc)
        if reg is None or self.char_loc.get(new) != loc or old not in reg["chars"] \
                or new not in reg["chars"]:
            return False
        entry = reg["chars"].pop(new)
        target = reg["chars"][old]
        target.pop("missing", None)
        target["file"] = entry["file"]
        self.replace_char_everywhere(new, old)
        self.registry_dirty.add(loc)
        self.save_registry()
        self.after_character_change()
        return True

    def forget_character(self, cid):
        """Unmatched window: deletes a character without an image for good: its id, and its
        place in every list, progress mark and style (its history stays readable by name).
        Asks first. Rescans, saves and redraws."""
        loc = self.char_loc.get(cid)
        reg = self.registry.get(loc)
        if reg is None or cid not in reg["chars"]:
            return False
        if not self.ask("Forget Character",
                        f"Forget \u201c{self.base_name(cid)}\u201d for good?\nIts progress on "
                        "every list is removed. Its history entries stay.",
                        ok="Forget", cancel="Cancel", danger=True):
            return False
        reg["chars"].pop(cid)
        self.replace_char_everywhere(cid, None)
        self.registry_dirty.add(loc)
        self.save_registry()
        self.after_character_change()
        return True

    def replace_char_everywhere(self, old, new):
        """Puts character id `new` wherever `old` is used (None = remove old everywhere):
        the members, excluded set, completed sets and current picks of every list, the
        chosen style, and (when new is given) the history and the save files. The Undo bar
        goes: what it would bring back still has the old id."""
        self.hide_undo()
        for lst in self.lists.values():
            progress = list(lst["progress"].values())        # one per gamemode
            for ids in [lst["archived"]] + [p["completed"] for p in progress] + \
                    ([lst["files"]] if lst["files"] is not None else []):
                if old in ids:
                    ids.discard(old)
                    if new is not None:
                        ids.add(new)
            if lst["owner"] == old:
                lst["owner"] = new
            for prog in progress:
                if old in prog["wins"]:              # the wins of both together
                    wins = prog["wins"].pop(old)
                    if new is not None:
                        prog["wins"][new] = prog["wins"].get(new, 0) + wins
                swap_in_check(prog["check"], old, new)
                if prog["current"] == old:
                    prog["current"] = new
        for mode in self.modes.values():
            mode.swap_resource(old, new)
        if old in self.styles:
            style = self.styles.pop(old)
            if new is not None:
                self.styles.setdefault(new, style)
        if new is not None:
            self.replace_char_in_saves(old, new)
            changed = {g.get("lid") for g in self.games if g.get("char") == old}
            for g in self.games:
                if g.get("char") == old:
                    g["char"] = new
            for lid in changed:
                self.save_history(lid)

    def after_character_change(self):
        """Rescans, saves and redraws after a character was linked or forgotten."""
        self.scan_folder()
        self.save_state()
        self.refresh_all()
        self.update_settings_info()
        self.refresh_archive_window()
        self.refresh_unmatched_window()

    # ---------- 5. The Unmatched Characters window ----------
    def open_unmatched(self):
        """Opens the Unmatched Characters window (Settings > Resources, or "Show" in the
        start-up warning): every character without an image, each with "Link to image..." (a
        menu of the images of its location, newest characters first) and "Forget". Below,
        the characters that came new into an already known location while the app runs
        (self.run_new), for information."""
        if self.rolling:
            return
        if self.unmatched_win is not None and self.unmatched_win.winfo_exists():
            self.unmatched_win.lift()
            return
        win = tk.Toplevel(self)
        self.unmatched_win = win
        win.title("Unmatched Characters")
        win.configure(bg=BG)
        win.resizable(False, False)
        win.transient(self.dialog_parent())
        self.frame_dialog(win, "Unmatched Characters", win.destroy)
        body = tk.Frame(win, bg=BG)
        body.pack(fill="both", expand=True, padx=px(26), pady=px(22))
        tk.Frame(body, bg=BG, width=px(560), height=1).pack()       # only sets the width
        tk.Label(body, text="Unmatched Characters", bg=BG, fg=TEXT,
                 font=font(20, True)).pack(anchor="w")
        tk.Label(body, text="These characters have no image any more. They keep their progress "
                            "and show a placeholder. If an image was renamed so that the app "
                            "could not recognise it, link it to its character here.",
                 bg=BG, fg=MUTED, font=font(11), justify="left",
                 wraplength=px(560)).pack(anchor="w", pady=(px(4), px(12)))
        holder = tk.Frame(body, bg=BG, height=px(380))
        holder.pack(fill="x")
        holder.pack_propagate(False)
        canvas = tk.Canvas(holder, bg=BG, highlightthickness=0, yscrollincrement=px(20))
        sb = ttk.Scrollbar(holder, orient="vertical", command=canvas.yview,
                           style="Dark.Vertical.TScrollbar")
        self.wheel_scrollbar(sb)
        canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y", padx=(px(6), 0))
        canvas.pack(side="left", fill="both", expand=True)
        inner = tk.Frame(canvas, bg=BG)
        win_id = canvas.create_window(0, 0, window=inner, anchor="nw")
        canvas.bind("<Configure>", lambda e: canvas.itemconfig(win_id, width=e.width))
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        self.register_scroll(canvas)                 # the mouse wheel scrolls this list (grid.py)
        self.unmatched_inner = inner
        footer = tk.Frame(body, bg=BG)
        footer.pack(fill="x", pady=(px(16), 0))
        RoundButton(footer, "Close", win.destroy, "neutral", width=px(110), height=px(40),
                    size=12).pack(side="right")
        win.bind("<Escape>", lambda e: win.destroy())
        win.bind("<Destroy>", lambda e: e.widget is win and self.forget_unmatched_widgets())
        self.refresh_unmatched_window()
        self.enable_dark_titlebar(win)
        self.center_window(win)
        self.make_modal(win)

    def forget_unmatched_widgets(self):
        """Called when the Unmatched window closes."""
        self.unmatched_win = self.unmatched_inner = None
        self.unmatched_refs = []

    def refresh_unmatched_window(self):
        """Fills the Unmatched window (does nothing while it is closed)."""
        win = self.unmatched_win
        try:
            if win is None or not win.winfo_exists():
                return
        except tk.TclError:
            return
        inner = self.unmatched_inner
        for child in inner.winfo_children():
            child.destroy()
        self.unmatched_refs = []
        missing = self.missing_ids()
        if not missing:
            tk.Label(inner, text="Every character has its image.", bg=BG, fg=MUTED,
                     font=font(12)).pack(fill="x", pady=px(60))
        for cid in missing:
            row = self.unmatched_row(inner, cid, f"{self.unmatched_place(cid)}"
                                                  f"  \u00b7  last file: {self.char_file(cid)}")
            RoundButton(row, "Forget", lambda c=cid: self.forget_character(c), "danger",
                        width=px(90), height=px(34), size=11,
                        canvas_bg=CARD).pack(side="right", padx=(0, px(10)))
            btn = RoundButton(row, "Link to Image\u2026", None, "primary", width=px(150),
                              height=px(34), size=11, canvas_bg=CARD)
            btn.command = lambda c=cid, b=btn: self.open_link_menu(c, b)
            btn.pack(side="right", padx=px(8))
        new = [c for ids in self.resources.values() for c in ids if c in self.run_new and not self.is_missing(c)]
        if new:
            tk.Label(inner, text="New Characters since the App Started", bg=BG, fg=TEXT, font=font(12, True),
                     anchor="w").pack(fill="x", pady=(px(14), px(4)))
            for cid in new:
                self.unmatched_row(inner, cid, f"{self.unmatched_place(cid)}  \u00b7  {self.char_file(cid)}")

    def unmatched_place(self, cid):
        """The location of a character in the Unmatched window, for a perk or equipment with the
        type: "Killers", "My Game  -  Perk" (with a middle dot)."""
        kind = self.char_type.get(cid, "characters")
        return self.loc_title(self.char_loc[cid]) + (
            f"  \u00b7  {TYPE_ONE[kind]}" if kind != "characters" else "")

    def unmatched_row(self, parent, cid, detail):
        """One row of the Unmatched window: picture, name and a grey detail line. Returns the
        row, so buttons can be added on the right."""
        photo = ImageTk.PhotoImage(self.make_tile(cid, px(50), px(9)))
        self.unmatched_refs.append(photo)
        row = tk.Frame(parent, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        row.pack(fill="x", pady=px(3), padx=(0, px(4)))
        tk.Label(row, image=photo, bg=CARD).pack(side="left", padx=px(8), pady=px(6))
        texts = tk.Frame(row, bg=CARD)
        texts.pack(side="left", fill="x", expand=True, padx=(px(4), 0))
        tk.Label(texts, text=self.base_name(cid), bg=CARD, fg=TEXT, font=font(12, True),
                 anchor="w").pack(fill="x")
        tk.Label(texts, text=detail, bg=CARD, fg=MUTED, font=font(10), anchor="w",
                 justify="left", wraplength=px(260)).pack(fill="x")
        return row

    def open_link_menu(self, cid, button):
        """The menu of "Link to image...": those of the same location and type that have
        an image, the newest first (a renamed file usually shows up as a new character)."""
        loc = self.char_loc.get(cid)
        cands = [c for c in self.folder_files.get(loc, []) if not self.is_missing(c)
                 and self.char_type.get(c) == self.char_type.get(cid)]
        cands.sort(key=lambda c: -(self.char_entry(c) or {}).get("created", 0))
        menu = self.make_menu()
        if not cands:
            menu.add_command(label="No Image of This Location to Link", state="disabled")
        for c in cands[:40]:
            mark = "  (new)" if c in self.run_new else ""
            menu.add_command(label=f"{self.char_file(c)}{mark}",
                             command=lambda n=c: self.link_character(cid, n))
        self.popup_menu(menu, button.winfo_rootx(), button.winfo_rooty() + button.winfo_height())

    # ---------- 6. Two images with the same name in one location ----------
    def ask_duplicates(self):
        """Asks about every image that waits because its location already has an image with
        the same name (self.pending_dupes, filled by scan_folder; rule 4 in the module text).

        For each name: "Two Characters" keeps both as separate characters, "One Character"
        makes the later images alternates of the first. The answer is saved in the
        location's file (save_locations), so it is asked only once; then the images are read again.
        Called after the window has appeared, and after a rescan or a new location.
        """
        pending, self.pending_dupes = self.pending_dupes, []
        if not pending or self.rolling:
            self.pending_dupes = pending
            return
        changed = False
        for loc_id, name, files in pending:
            reg = self.registry.get(loc_id)
            if reg is None or name in reg["dupes"]:
                continue
            first, others = files[0], files[1:]
            title = self.loc_title(loc_id)
            separate = self.ask(
                "Same Name Twice",
                f"\u201c{title}\u201d has {len(files)} images named "
                f"\u201c{display_name(first)}\u201d:\n" + "\n".join(f"  \u2022 {f}" for f in files)
                + "\n\nAre they different characters, or is "
                + ("it" if len(others) == 1 else "each of the others")
                + f" another style of \u201c{first}\u201d (an alternate)?",
                ok="Two Characters" if len(files) == 2 else "Different Characters",
                cancel="One Character", closed=None)
            if separate is None:                # closed without an answer: ask next time
                continue
            reg["dupes"][name] = "separate" if separate else "alternate"
            self.registry_dirty.add(loc_id)
            changed = True
        if changed:
            self.save_registry()
            # The images just answered for become characters now; they are not "new since
            # the last start" for the start-up warning, so its list is kept as it was.
            news = {k: list(v) for k, v in self.scan_news.items()}
            self.scan_folder()
            self.scan_news = news
            self.save_state()
            self.refresh_all()
            self.update_settings_info()
            self.refresh_lists_card()
