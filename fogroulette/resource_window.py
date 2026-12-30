"""Fog Roulette - Resource types of lists, and the Create / Edit Resource File window.

WHAT THIS FILE IS FOR
resources.py reads and writes the resource file of a location (fog_roulette.json). This file is what
the app does with it:
- list_types, list_counts: the tags of a list, i.e. the resource types in it.
- list_usable: may the open gamemode use a list? Only those are in the menu above the grid.
- resource_window: the window that makes the file, or changes it: what is in the location, and
  optional extras to tick (name, game, version, author, description).
- save_resource_file: writes it and reads the locations again.
- add_type, rename_type, remove_type: the Custom Resource Types card in Settings > Resources.
- show_unread_news: after start-up, the message about locations without the file.

ResourceMixin is a mixin: one piece of the main window class FogRoulette (app.py). Its methods run
with `self` being the main window.
"""
import os
import tkinter as tk
from tkinter import ttk

from .config import ALL_LISTS, MAIN_LIST, PROGRAM_PREFIX, log_error, new_list_data
from .graphics import check_badge, rounded_img
from .resources import (EXTRAS, MAX_CUSTOM, RESOURCE_FILE, STANDARD, TYPE_KEYS, TYPE_NAMES, TYPE_ONE,
                        ResourceInfo, all_list_id, clean_folder, custom_types, make_data, make_key,
                        place_all_list, set_custom_types, type_problem, with_owners, write)
from .theme import ACCENT, BG, BORDER, CARD, DIM, GREEN_DARK, MUTED, TEXT, font, px
from .widgets import RoundButton


class ResourceMixin:
    """Part of the FogRoulette window class: resource types and resource files."""

    # ---------- What is in a list ----------
    def list_types(self, lid):
        """The resource types of a list, in the order of TYPES (resources.py): its tags.

        The All lists have theirs, a location's list what its resource file says (the last
        time it could be read), your own lists what is in them - also what is not loaded right
        now. An empty list of your own has none.
        """
        lst = self.lists[lid]
        if lid in ALL_LISTS:
            return [ALL_LISTS[lid][0]]
        if lst.get("folder"):
            reg = self.registry.get(lst["folder"]) or {}
            types = reg.get("types") or ["characters"]           # (from before there were types)
            return [k for k in TYPE_KEYS if k in types]
        inside = {self.char_type.get(c) for c in lst["files"]}
        return [k for k in TYPE_KEYS if k in inside]

    def list_counts(self, lid):
        """{type: how much of it is in the list and loaded}, for every type."""
        return {kind: len(self.list_members(lid, kind)) for kind in TYPE_KEYS}

    def list_usable(self, lid, wanted=None):
        """Can the open gamemode use this list (or, with wanted, something that needs one of these
        resource types)? One of the gamemode's resource types must be among
        its tags, and its location must be read. An empty list of your own can become anything, so it
        is offered too. While one game is shown, something of it has to be in the list (games.py)."""
        folder = self.lists[lid].get("folder")
        if folder in self.disabled_locs or folder in self.locs_unread:
            return False
        types = self.list_types(lid)
        wanted = wanted or self.mode.types()
        return ((not types and not folder) or any(k in types for k in wanted)) and self.list_in_game(lid, wanted)

    # ---------- Your own resource types ----------
    def refresh_types_card(self):
        """The rows of the Custom Resource Types card: one for each type of your own."""
        try:
            if self.types_box is None or not self.types_box.winfo_exists():
                return                           # Settings is closed
        except tk.TclError:
            return
        for child in self.types_box.winfo_children():
            child.destroy()
        for entry in custom_types():
            key = entry["key"]
            row = tk.Frame(self.types_box, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
            row.pack(fill="x", pady=px(3))
            RoundButton(row, "Remove", lambda k=key: self.remove_type(k), "danger", width=px(88), height=px(34),
                        size=11, canvas_bg=CARD).pack(side="right", padx=(px(6), px(10)), pady=px(8))
            RoundButton(row, "Rename", lambda k=key: self.rename_type(k), "neutral", width=px(88), height=px(34),
                        size=11, canvas_bg=CARD).pack(side="right")
            names = entry["many"] + (f"  ({entry['one']})" if entry["one"] != entry["many"] else "")
            tk.Label(row, text=names, bg=CARD, fg=TEXT, font=font(12, True), anchor="w").pack(
                fill="x", padx=px(12), pady=(px(7), 0))
            tk.Label(row, text=f"In resource files: \"type\": \"{key}\"", bg=CARD, fg=MUTED, font=font(10),
                     anchor="w").pack(fill="x", padx=px(12), pady=(0, px(7)))
        self.type_button.set_enabled(len(custom_types()) < MAX_CUSTOM)

    def type_window(self, title, ok, key=None):
        """The window for the two names of a type. Returns (name of many, name of one) or None. key:
        the type that is renamed. Blocks until it is closed."""
        win = tk.Toplevel(self)
        win.title(title)
        win.configure(bg=BG)
        win.resizable(False, False)
        win.transient(self.dialog_parent())
        self.frame_dialog(win, title, win.destroy)
        body = tk.Frame(win, bg=BG)
        body.pack(padx=px(28), pady=px(22))
        tk.Label(body, text=title, bg=BG, fg=TEXT, font=font(18, True), anchor="w").pack(fill="x")
        entries, answer = [], []
        start = (TYPE_NAMES[key], TYPE_ONE[key]) if key else ("", "")
        for label, note, text in (("Name", "For lists and tags, e.g. Maps", start[0]),
                                  ("Name of One", "For the tag on a card, e.g. Map. Empty: the same name.",
                                   start[1] if start[1] != start[0] else "")):
            tk.Label(body, text=label, bg=BG, fg=TEXT, font=font(12, True), anchor="w").pack(
                fill="x", pady=(px(12), 0))
            tk.Label(body, text=note, bg=BG, fg=MUTED, font=font(10), anchor="w").pack(fill="x")
            frame = tk.Frame(body, bg=BORDER)
            frame.pack(fill="x", pady=(px(4), 0))
            entry = tk.Entry(frame, bg=CARD, fg=TEXT, insertbackground=TEXT, relief="flat", bd=0,
                             highlightthickness=0, font=font(13), selectbackground=ACCENT,
                             selectforeground="#ffffff", width=34)
            entry.insert(0, text)
            entry.pack(fill="x", padx=1, pady=1, ipady=px(7), ipadx=px(8))
            entries.append(entry)
        error = tk.Label(body, text="", bg=BG, fg="#ff7a93", font=font(11), anchor="w")
        error.pack(fill="x", pady=(px(8), px(8)))

        def submit():
            """The button / Enter: checks the names and closes when they are fine."""
            many, one = (" ".join(e.get().split()) for e in entries)
            problem = type_problem(many, one or many, key)
            if problem:
                error.config(text=problem)
                return
            answer.append((many, one or many))
            win.destroy()
        footer = tk.Frame(body, bg=BG)
        footer.pack(fill="x")
        RoundButton(footer, ok, submit, "primary", width=px(112), height=px(40), size=12).pack(side="right")
        RoundButton(footer, "Cancel", win.destroy, "neutral", width=px(112), height=px(40),
                    size=12).pack(side="right", padx=(0, px(10)))
        win.bind("<Escape>", lambda e: win.destroy())
        win.bind("<Return>", lambda e: submit())
        win.entries, win.submit, win.error = entries, submit, error          # for the tests
        self.run_modal(win, focus=entries[0])
        return answer[0] if answer else None

    def add_type(self):
        """The Add Type button."""
        if self.rolling or len(custom_types()) >= MAX_CUSTOM:
            return
        names = self.type_window("Add Resource Type", "Add")
        if names:
            self.types_changed(custom_types() + [{"key": make_key(names[0]), "many": names[0], "one": names[1]}])
            self.sound.play("select")

    def rename_type(self, key):
        """The Rename button of a type. Its key stays, so no resource file has to be changed."""
        names = None if self.rolling else self.type_window("Rename Resource Type", "Rename", key)
        if names:
            self.types_changed([dict(t, many=names[0], one=names[1]) if t["key"] == key else t
                                for t in custom_types()])

    def remove_type(self, key):
        """The Remove button of a type, after asking. Its All list goes; the images, and the progress
        in other lists, are kept and come back when a type with the same name is added again."""
        if self.rolling:
            return
        lid, name = all_list_id(key), TYPE_NAMES[key]
        n = len(self.resources[key])
        if not self.ask("Remove Resource Type",
                        f"Remove the type \u201c{name}\u201d?\nThe list All {name} and its progress are "
                        "deleted" + (f", and its {n} image{'s are' if n != 1 else ' is'} not shown any more" if n
                                     else "")
                        + ". Your files are not changed. If you add a type with the same name again, the images "
                          "and their progress in other lists are back.",
                        ok="Remove", cancel="Cancel", danger=True):
            return
        list_name = self.lists[lid]["name"]
        self.types_changed([t for t in custom_types() if t["key"] != key])
        self.offer_delete_history(lid, list_name)

    def types_changed(self, custom):
        """Your own types are these now (custom_types in resources.py): makes, renames and removes
        their All lists, reads the locations again and updates everything that shows types."""
        old = set(ALL_LISTS)
        set_custom_types(custom)
        for lid in old - set(ALL_LISTS):
            self.drop_list(lid)
            if self.active_list == lid:
                self.active_list = MAIN_LIST
        for lid, (kind, name) in ALL_LISTS.items():
            if lid not in self.lists:
                self.lists[lid] = new_list_data(name, None)
                place_all_list(self.list_order, lid)
            elif kind not in {t[0] for t in STANDARD} and self.lists[lid]["name"] != name:
                self.lists[lid]["name"] = name
                self.save_history(lid)
        for mode in self.modes.values():
            mode.load_slots(mode.slots_data())   # without the ones that are gone
        if self.settings_list_sel not in self.lists:
            self.settings_list_sel = self.active_list
        self.hide_undo()
        self.scan_folder()                       # a resource file may name a type that is known now
        self.save_state()
        self.refresh_all()
        self.refresh_archive_window()
        self.refresh_types_card()
        try:
            for (key, slot) in list(self.slot_rows):
                self.fill_slot_row(self.modes[key], slot)
        except tk.TclError:                      # Settings was closed
            pass
        self.update_mode_cards()
        self.update_settings_info()
        self.refresh_lists_card()

    # ---------- The resource file ----------
    def can_edit_resource(self, loc):
        """Can the app write the resource file of this Location? Not in a zip that is built into
        the program, and only while the location is there and switched on."""
        return bool(loc.path) and not loc.key.startswith(PROGRAM_PREFIX) and loc.id in self.loc_info

    def save_resource_file(self, loc, types, extras):
        """Writes the resource file of a location and reads everything again. types: {type:
        folder}, extras: {key: text}. Returns True when it worked."""
        info = self.loc_info.get(loc.id) or ResourceInfo()
        return self.write_resource(loc, lambda: make_data(info.data, types, extras))

    def save_owners(self, loc, owners):
        """The same after Assign Subfolders (assign.py). owners: {(type, folder): character}."""
        info = self.loc_info[loc.id]
        return self.write_resource(loc, lambda: with_owners(info, owners))

    def write_resource(self, loc, make):
        """Writes what make returns into the resource file of a location and reads everything again."""
        # Windows does not replace a zip that is still open for the pictures.
        self.cancel_thumbs()
        self.store.close()
        error = None
        try:
            write(loc.path, make())
        except Exception as err:                 # (a zip can fail in many ways)
            error = err
            log_error(f"The resource file for {loc.path} could not be written", err)
        self.scan_folder()                       # also opens the zips again
        self.save_state()
        self.refresh_all()
        self.update_settings_info()
        self.refresh_lists_card()
        self.refresh_archive_window()
        if error is not None:
            self.ask("Could Not Write the Resource File",
                     f"Nothing was changed in \u201c{loc.path}\u201d.\n\n{error}")
            return False
        self.sound.play("restore")
        return True

    def show_unread_news(self):
        """After start-up: names the locations that were not read because they have no resource
        file. Each one is only mentioned once (self.unread_told, saved)."""
        missing = [loc for loc in self.loc_map.values()
                   if loc.id in self.locs_unread and self.loc_info[loc.id].state == "none"]
        new = [loc for loc in missing if loc.id not in self.unread_told]
        self.unread_told = {loc.id for loc in missing}
        if not new:
            return
        self.save_state()
        names = "\n".join(f"  \u2022 {self.loc_title(loc.id)}" for loc in new[:8])
        if self.ask("Resource Files Needed",
                    f"Every resource location needs a small file called {RESOURCE_FILE} that says what is "
                    f"in it. These have none, so they were not read:\n{names}"
                    + ("\n  \u2026" if len(new) > 8 else "")
                    + "\n\nAll progress is kept. Press Create Resource File on each of them in Settings.",
                    ok="Open Settings", cancel="Later"):
            self.settings_tab = "characters"
            self.open_settings()

    def resource_window(self, loc):
        """The Create / Edit Resource File window for a Location. Returns True when a file was
        written. Blocks until it is closed (run_modal in dialogs.py).

        Two groups of rows with tick boxes: the resource types, each with the folder its images
        are in, and the extras, each with its text. A field can only be used while it is ticked.
        """
        if self.rolling:
            return False
        info = self.loc_info.get(loc.id) or ResourceInfo("none")
        create = info.state == "none"
        title = "Create Resource File" if create else "Edit Resource File"
        win = tk.Toplevel(self)
        win.title(title)
        win.configure(bg=BG)
        win.resizable(False, False)
        win.transient(self.dialog_parent())
        self.frame_dialog(win, title, win.destroy)
        body = tk.Frame(win, bg=BG)
        body.pack(padx=px(28), pady=px(22))
        tk.Label(body, text=title, bg=BG, fg=TEXT, font=font(18, True), anchor="w").pack(fill="x")
        tk.Label(body, text=f"{RESOURCE_FILE} tells Fog Roulette what is in "
                            f"\u201c{self.loc_title(loc.id)}\u201d. It is saved in the "
                            f"{'zip file' if loc.kind == 'zip' else 'folder'}.",
                 bg=BG, fg=MUTED, font=font(11), justify="left", anchor="w",
                 wraplength=px(480)).pack(fill="x", pady=(px(4), px(12)))
        size = px(22)                                # of the tick boxes
        boxes = check_badge(size, GREEN_DARK), rounded_img(size, size, size // 2, CARD, DIM, 2)
        done = {"ok": False}

        def add_row(parent, label, on, text, hint=""):
            """One row: tick box, label, text field. Returns (is it ticked?, the text) as functions."""
            state = {"on": on}
            row = tk.Frame(parent, bg=BG)
            row.pack(fill="x", pady=px(3))
            box = tk.Label(row, image=boxes[0], bg=BG, cursor="hand2")
            box.pack(side="left")
            name = tk.Label(row, text=label, bg=BG, fg=TEXT, font=font(12, True),
                            width=15 if hint else 11, anchor="w", cursor="hand2")
            name.pack(side="left", padx=(px(8), 0))
            frame = tk.Frame(row, bg=BORDER)
            entry = tk.Entry(frame, bg=CARD, fg=TEXT, insertbackground=TEXT, relief="flat", bd=0,
                             disabledbackground=BG, disabledforeground=DIM, highlightthickness=0,
                             font=font(11), selectbackground=ACCENT, selectforeground="#ffffff", width=36)
            entry.insert(0, text)
            entry.pack(fill="x", padx=1, pady=1, ipady=px(5), ipadx=px(6))
            frame.pack(side="right", fill="x", expand=True)
            if hint:
                tk.Label(row, text=hint, bg=BG, fg=MUTED, font=font(10)).pack(side="right", padx=px(8))

            def show():
                """Shows whether it is ticked."""
                box.config(image=boxes[0 if state["on"] else 1])
                name.config(fg=TEXT if state["on"] else MUTED)
                entry.config(state="normal" if state["on"] else "disabled")

            def toggle(_event=None):
                """A click on the box or the label."""
                state["on"] = not state["on"]
                show()
                if state["on"]:
                    entry.focus_set()
            for w in (box, name):
                w.bind("<Button-1>", toggle)
            show()
            return (lambda: state["on"]), (lambda: entry.get().strip()), toggle, entry

        def headline(text, note):
            """The title of a group of rows with a line of explanation."""
            tk.Label(body, text=text, bg=BG, fg=TEXT, font=font(13, True), anchor="w").pack(fill="x")
            tk.Label(body, text=note, bg=BG, fg=MUTED, font=font(10), justify="left", anchor="w",
                     wraplength=px(480)).pack(fill="x", pady=(0, px(4)))
        headline("What Is in It?", "Tick at least one. Leave the folder empty when the images are directly "
                                   "in the location; with several types each one needs its own subfolder.")
        now = {}                                     # type -> folder, as the file says now
        for kind, folder in info.contents:
            if (kind, folder) not in info.owners:    # (those are in the Assign Subfolders window)
                now.setdefault(kind, folder)
        if not now:
            now = {"characters": ""}
        rows = self.type_rows(body)
        types = {k: add_row(rows, TYPE_NAMES[k], k in now, now.get(k, ""), "Folder") for k in TYPE_KEYS}
        headline("Extras (Optional)", "Tick what you want in the file. The name replaces the name of the folder "
                                      "or zip in the app; the others are shown in Settings.")
        rows = tk.Frame(body, bg=BG)
        rows.pack(fill="x")
        start = {"name": self.loc_title(loc.id), "version": "1.0"}
        extras = {k: add_row(rows, label, k in info.extras, info.extras.get(k, start.get(k, "")))
                  for k, label, _longest in EXTRAS}
        error = tk.Label(body, text="", bg=BG, fg="#ff7a93", font=font(11), anchor="w", justify="left",
                         wraplength=px(480))
        error.pack(fill="x", pady=(px(8), px(8)))

        def submit():
            """The Create / Save button: checks the fields, writes the file and closes."""
            chosen = {k: text() for k, (on, text, *_w) in types.items() if on()}
            texts = {k: text() for k, (on, text, *_w) in extras.items() if on()}
            problem = self.resource_problem(chosen, texts)
            if problem:
                error.config(text=problem)
                return
            win.destroy()
            done["ok"] = self.save_resource_file(loc, {k: clean_folder(f) for k, f in chosen.items()}, texts)
        footer = tk.Frame(body, bg=BG)
        footer.pack(fill="x")
        RoundButton(footer, "Create" if create else "Save", submit, "primary", width=px(112), height=px(40),
                    size=12).pack(side="right")
        RoundButton(footer, "Cancel", win.destroy, "neutral", width=px(112), height=px(40),
                    size=12).pack(side="right", padx=(0, px(10)))
        win.bind("<Escape>", lambda e: win.destroy())
        win.bind("<Return>", lambda e: submit())
        # For the tests: (is it ticked?, its text, toggle, entry) of every row, and the button.
        win.rows, win.submit, win.error = {**types, **extras}, submit, error
        self.run_modal(win)
        return done["ok"]

    def type_rows(self, body):
        """The frame for the rows of the types. With many types of your own it scrolls, so the window
        never gets higher than the screen."""
        if len(TYPE_KEYS) <= 6:
            rows = tk.Frame(body, bg=BG)
            rows.pack(fill="x", pady=(0, px(12)))
            return rows
        holder = tk.Frame(body, bg=BG, height=px(6 * 38))
        holder.pack(fill="x", pady=(0, px(12)))
        holder.pack_propagate(False)
        canvas = tk.Canvas(holder, bg=BG, highlightthickness=0, yscrollincrement=px(19))
        bar = ttk.Scrollbar(holder, orient="vertical", command=canvas.yview, style="Dark.Vertical.TScrollbar")
        self.wheel_scrollbar(bar)
        canvas.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y", padx=(px(6), 0))
        canvas.pack(side="left", fill="both", expand=True)
        rows = tk.Frame(canvas, bg=BG)
        item = canvas.create_window(0, 0, window=rows, anchor="nw")
        canvas.bind("<Configure>", lambda e: canvas.itemconfig(item, width=e.width))
        rows.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        self.register_scroll(canvas)             # the mouse wheel scrolls it (grid.py)
        return rows

    @staticmethod
    def resource_problem(types, extras):
        """What is wrong with the choices in the window, or "". types: {type: folder}, extras: {key:
        text}, both only the ticked ones."""
        if not types:
            return "Tick what is in this location."
        folders = {}
        for kind, folder in types.items():
            clean = clean_folder(folder)
            if clean is None or any(c in '<>"|?*' for c in clean):
                return f"The folder for {TYPE_NAMES[kind].lower()} has to be a subfolder, like {kind}."
            if clean.lower() in folders:
                return (f"{TYPE_NAMES[folders[clean.lower()]]} and {TYPE_NAMES[kind].lower()} need "
                        "different folders.")
            folders[clean.lower()] = kind
        for key, label, longest in EXTRAS:
            if key in extras and not extras[key]:
                return f"{label} is ticked but empty."
            if len(extras.get(key, "")) > longest:
                return f"{label} can have at most {longest} characters."
        return ""

    def open_resource_window(self, path_or_key):
        """The Create / Edit Resource File button of a location in Settings."""
        loc = self.loc_for_key(path_or_key)
        if loc is not None and os.path.exists(loc.path):
            self.resource_window(loc)
