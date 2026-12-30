"""Fog Roulette - Lists (switching, editing, membership) and excluded characters.

WHAT THIS FILE IS FOR
A "list" is a group of characters with its own progress. There are three kinds:
- "All Characters" (id MAIN_LIST = "main"), "All Perks", "All Equipment", "All Add-Ons" and one
  for every resource type of your own (ALL_LISTS in config.py): always there, hold everything of their resource type (resources.py), can't be
  renamed or removed.
- one list per resource location (folder or zip), named after it. It is made and removed
  automatically together with its location (see ensure_folder_lists in locations.py). Its
  members are simply the images of that location.
- your own lists: you choose the name and tick the characters that belong to it.
Every list has tags by itself: the resource types that are in it (list_types in
resource_window.py). A gamemode only offers the lists with the type it plays with, and only shows
that part of them (list_members in state.py).
Each list keeps its own excluded characters and, for every gamemode (gamemodes.py), its own
completed characters, current pick and lost lives. Only one list is "open" (self.active_list); the grid and Roll use that one.

ListsMixin is a mixin: one piece of the main window class FogRoulette (app.py). Its methods
run with `self` being the main window and use methods of the other pieces too.

HOW A LIST IS STORED (see new_list_data in config.py)
self.lists maps a list id (like "l3fa9c2") to a dict:
    name       the name shown
    files      a set of character ids (your own lists), or None = "automatic" (All Characters
               and location lists)
    folder     the id of the location a location's list belongs to (see location_id in
               locations.py), otherwise None
    archived   set of EXCLUDED characters ("archived" is the old name; same meaning)
               The same in every gamemode.
    progress   {gamemode key: progress}: completed characters, the current pick, lives lost and
               the run, separate for every gamemode (config.new_progress, saves.py)
self.list_order holds the ids in your own order: new lists come last, and dragging a row in
Settings changes it. lists_in_order gives the order shown, which can also be sorted (self.list_sort);
your own order is kept meanwhile. app.py has shortcuts
self.completed, self.archived and self.current that always mean the open list's values (the
first and last in the open gamemode).

MAIN PARTS (in the order they appear)
1. Ids and names: new_list_id, unique_list_name, folder_list_id, drop_list.
2. Choosing a list: open_list_menu (drop-down above the grid), switch_list.
3. Creating, renaming, deleting lists, and changing who is in them.
4. small_tile and edit_list_dialog: the "Edit List" window with tick boxes.
5. The Lists card in Settings: lists_in_order, set_list_sort, show_list_order,
   open_list_sort_menu, lists_moved, select_settings_list, refresh_lists_card (the rows are
   moved by dragging.py),
   scroll_settings_to_lists.
6. Excluded characters: exclude/restore (unarchive = the Undo of an Exclude), and the
   Excluded window (open_archive, refresh_archive_window).

TKINTER IDEAS USED HERE
- PhotoImage (ImageTk.PhotoImage): a picture tkinter can show. tkinter does not keep its own
  reference to it, so if Python forgets the object the picture turns blank. That's why
  pictures are kept in self.small_tiles and self.archive_refs.
- A scrolling list: a Frame can't scroll by itself, so the rows are put in a Frame ("inner")
  that sits inside a Canvas, and the Canvas scrolls (the same pattern is used twice below).
- px(n): turns a size for a 100 % screen into real pixels (theme.py), for high-DPI screens.
- A "modal" window blocks the main window until it is closed (run_modal / make_modal in
  dialogs.py).
"""
import random
import re
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk
from PIL import ImageTk
from .resources import TYPE_KEYS, TYPE_NAMES, TYPE_ONE, count_text
from .config import ALL_LISTS, BUILTIN_PREFIXES, LIST_SORTS, MAIN_LIST, PROGRAM_PREFIX, new_list_data, swap_in_check
from .theme import ACCENT, ACCENT2, BG, BORDER, CARD, DIM, GOLD, GREEN_DARK, MUTED, TEXT, font, mix, px
from .graphics import check_badge, rounded_img
from .widgets import RoundButton, fit_text


class ListsMixin:
    """Part of the FogRoulette window class: lists (switching, editing, membership) and
    excluded characters. All methods share `self`, the one main window."""

    def new_list_id(self):
        """A new, unused list id: "l" plus 6 random hex digits (16 ** 6 = about 16 million
        choices, so a clash is very rare; the loop just tries again)."""
        while True:
            lid = f"l{random.randrange(16 ** 6):06x}"
            if lid not in self.lists:
                return lid

    def unique_list_name(self, base):
        """base, or "base (2)", "base (3)"... if a list with that name already exists.

        Used for the automatic lists of resource locations, so two locations with the same
        name can be told apart in the list menu (your own lists may share a name). base is
        cut to 40 characters (the longest name allowed) and to 34 when a number is added, so
        " (99)" still fits. Names are compared ignoring upper/lower case.
        """
        base = base.strip()[:40] or "Folder"
        taken = {lst["name"].lower() for lst in self.lists.values()}
        name, i = base, 2
        while name.lower() in taken:
            name = f"{base[:34]} ({i})"
            i += 1
        return name

    def folder_list_id(self, path):
        """The id of the list that belongs to a resource location (path or built-in key), or
        None. The path is turned into the location's id (loc_ids, compared with canon in
        locations.py, so spelling differences don't matter)."""
        loc_id = self.loc_ids.get(self.canon(path))      # lists refer to a location by its id
        if loc_id is None:
            return None
        for lid, lst in self.lists.items():
            if lst.get("folder") == loc_id:
                return lid
        return None

    def drop_list(self, lid):
        """Removes a list without asking (the main list can't be removed).

        If it was open, All Characters is opened instead; the same for the list selected in
        Settings. Does not save or redraw; the caller does that.
        """
        if lid in ALL_LISTS or lid not in self.lists:
            return
        for mode in self.modes.values():
            run = mode.progress(lid)["run"]
            if run is None or run["result"] is None:
                self.remove_run_file(mode, lid)    # an unfinished run goes with its list (saves.py)
            else:
                self.close_run(mode, lid)          # a won or lost one becomes a past run
        del self.lists[lid]
        self.list_order.remove(lid)
        self.rebuild_owners()                      # what was assigned to a character by it (assign.py)
        self.find_twins()
        if self.active_list == lid:
            self.active_list = MAIN_LIST
        if self.settings_list_sel == lid:
            self.settings_list_sel = MAIN_LIST

    def open_list_menu(self):
        """The drop-down above the grid: choose which list is shown.

        Called by a click on the list button above the grid. Shows every list the open
        gamemode can use (list_usable in resource_window.py) with its number of characters, a check mark on the open one,
        and "Manage Lists..." which opens the Lists part of Settings. The menu opens just
        below the button.
        """
        if self.rolling:
            return
        entries = [
            (self.lists[lid]["name"], lambda l=lid: self.switch_list(l),    # l=lid: this entry's id
             lid == self.active_list, str(len(self.in_game(self.list_members(lid)))))
            for lid in self.lists_in_order()
            if self.list_usable(lid)]
        entries += [None, ("Manage Lists\u2026", lambda: self.open_settings("lists"), False, "")]
        self.open_dropdown(self.list_button, entries)

    def switch_list(self, lid):
        """Opens another list (chosen in the drop-down above the grid).

        Rebuilds the characters in play, saves, redraws the whole window, scrolls the grid
        back to the top and updates the Excluded window and Settings.
        """
        if self.rolling or lid not in self.lists or lid == self.active_list:
            return
        self.active_list = lid
        self.rebuild_active()
        self.shown = self.current
        self.save_state()
        self.refresh_all()
        self.grid_canvas.yview_moveto(0)
        self.refresh_archive_window()
        self.update_settings_info()
        self.refresh_lists_card()
        self.mode.opened()

    def list_name_error(self, name, ignore=None):
        """Checks a list name. Returns "" when it is fine, or the problem as a short text.

        ignore: kept for the callers (the list being renamed); names no longer have to be
        unique - lists are told apart by their ids, also in their files ("<name> (<id>).json").
        Also used as the `validate` function of the name input dialog (prompt_text in
        dialogs.py), which shows the text.
        """
        name = name.strip()
        if not name:
            return "Please enter a name."
        if len(name) > 40:
            return "Please use at most 40 characters."
        return ""

    def create_list(self, name, files=()):
        """Creates one of your own lists with the given members, adds it at the end and saves.
        Returns the new list's id. The name is not checked here (add_list_dialog does that)."""
        lid = self.new_list_id()
        self.lists[lid] = new_list_data(name.strip(), set(files))
        self.list_order.append(lid)
        self.save_state()
        return lid

    def add_list_dialog(self, with_char=None):
        """Asks for a name and creates a new list of your own.

        Called by "Add List" in Settings (with_char None), and from the grid's right-click
        menu (with_char = that character, which becomes the first member). Without a
        character, the Edit List window opens right away so you can tick its members.
        """
        if self.rolling:
            return
        name = self.prompt_text("New List", "Name of the new list:", ok="Create",
                                validate=self.list_name_error)
        if name is None:                       # cancelled
            return
        lid = self.create_list(name, {with_char} if with_char else ())
        self.settings_list_sel = lid
        self.refresh_lists_card()
        self.update_buttons()
        if not with_char:
            self.edit_list_dialog(lid)

    def rename_list_dialog(self, lid):
        """Asks for a new name for a list (any list but All Characters). Called by the
        "Rename" button in Settings. Saves and updates every place that shows the name."""
        lst = self.lists.get(lid)
        if lst is None or lid in ALL_LISTS:
            return
        name = self.prompt_text("Rename List", "New name of the list:", initial=lst["name"],
                                ok="Rename", validate=lambda t: self.list_name_error(t, lid))
        if name is None:
            return
        lst["name"] = name
        self.save_state()
        self.save_history(lid)                 # its history file is renamed along (history.py)
        self.update_buttons()
        self.refresh_lists_card()
        self.refresh_archive_window()
        self.update_settings_info()

    def delete_list(self, lid):
        """Deletes a list after asking. Called by "Remove List" in Settings. Afterwards the
        user is asked whether the list's history goes too (offer_delete_history).

        The cases:
        - the list of a built-in zip that still exists: can't be removed, the user is told why.
        - the list of a built-in zip that is gone: the list (and its progress) is removed.
        - the list of one of your own locations: the location is removed too
          (remove_location in locations.py, which asks its own question).
        - one of your own lists: removed; its characters stay in All Characters.
        All Characters can't be deleted. Saves and redraws afterwards.
        """
        lst = self.lists.get(lid)
        if lst is None or lid in ALL_LISTS or self.rolling:
            return
        if lst.get("folder"):                      # a location's list goes with its location
            key = self.loc_keys.get(lst["folder"], "")      # the location's path or built-in key
            if key.startswith(BUILTIN_PREFIXES):
                loc = self.loc_for_key(key)
                if loc is not None and not loc.missing:
                    where = ("is built into the program" if key.startswith(PROGRAM_PREFIX)
                             else "is in your resources folder")
                    remedy = ("Disable it in Settings instead." if key.startswith(PROGRAM_PREFIX)
                              else "Disable it in Settings, or delete the zip from your resources "
                                   "folder and press Rescan.")
                    self.ask("Built-in List",
                             f"This list belongs to a zip that {where}, so it can't be removed "
                             f"here. {remedy}", cancel=None)
                    return
                if not self.ask("Remove List",
                                f"Remove the list \u201c{lst['name']}\u201d?\nIts zip is not in the "
                                "app any more. The progress and excluded characters of this list are "
                                "deleted.", ok="Remove", cancel="Cancel", danger=True):
                    return
                was_active = lid == self.active_list
                self.drop_list(lid)
                if was_active:
                    self.active_list = MAIN_LIST
                # Rescanning drops the "missing" location too: it was only kept for this list
                # (see all_locations in locations.py).
                self.scan_folder()
                self.save_state()
                self.refresh_all()
                self.refresh_lists_card()
                self.update_settings_info()
                self.refresh_archive_window()
                self.offer_delete_history(lid, lst["name"])   # keep or delete (history.py)
                return
            self.remove_location(key)
            return
        if not self.ask("Remove List",
                        f"Remove the list \u201c{lst['name']}\u201d?\nThe characters stay in "
                        "All Characters. The progress and excluded characters of this list are deleted.",
                        ok="Remove", cancel="Cancel", danger=True):
            return
        was_active = lid == self.active_list
        self.drop_list(lid)                    # opens All Characters if this list was open
        if was_active:
            self.rebuild_active()
            self.shown = self.current
        self.settings_list_sel = MAIN_LIST
        self.save_state()
        self.refresh_all()
        self.refresh_archive_window()
        self.update_settings_info()
        self.refresh_lists_card()
        self.offer_delete_history(lid, lst["name"])           # keep or delete (history.py)

    # ---------- Who is in a list ----------
    # Only your own lists can be changed: automatic lists (files is None) are skipped.
    def add_to_list(self, lid, name):
        """Adds a character to one of your own lists, then saves and redraws."""
        lst = self.lists.get(lid)
        if lst is None or lst["files"] is None or name in lst["files"]:
            return
        lst["files"].add(name)
        self.after_membership_change(lid)

    def remove_from_list(self, lid, name):
        """Takes a character out of one of your own lists. Its progress on that list
        (completed, excluded, current pick, in every gamemode) goes with it. Then saves and
        redraws."""
        lst = self.lists.get(lid)
        if lst is None or lst["files"] is None or name not in lst["files"] or self.rolling:
            return
        lst["files"].discard(name)
        self.forget_progress(lst, name)
        self.after_membership_change(lid)

    @staticmethod
    def forget_progress(lst, name):
        """Removes a character that left the list lst (its dict) from its excluded characters and
        from its progress in every gamemode."""
        lst["archived"].discard(name)
        for prog in lst["progress"].values():
            prog["completed"].discard(name)
            prog["wins"].pop(name, None)
            swap_in_check(prog["check"], name, None)
            if prog["current"] == name:
                prog["current"] = None

    def toggle_list_member(self, lid, name):
        """Adds the character to the list, or takes it out if it is already in. Called from
        the list entries of the grid's right-click menu."""
        lst = self.lists.get(lid)
        if lst is None or lst["files"] is None:
            return
        if name in lst["files"]:
            self.remove_from_list(lid, name)
        else:
            self.add_to_list(lid, name)

    def after_membership_change(self, lid):
        """Saves and redraws after a list's members changed. The grid and the Excluded window
        only need redrawing when the changed list is the open one. The Undo bar goes: it could
        bring back a character that is not in the list any more."""
        self.hide_undo()
        if self.lists[lid]["owner"]:
            self.rebuild_owners()                  # (assign.py)
            self.find_twins()
        self.save_state()
        if lid == self.active_list or self.lists[lid]["owner"]:
            self.rebuild_active()
            self.refresh_all()
            self.refresh_archive_window()
        self.update_buttons()
        self.refresh_lists_card()

    def small_tile(self, name):
        """A small (44 px, rounded) picture of a character for the Edit List window.

        Made once and kept in self.small_tiles: the cache makes reopening the window fast,
        and keeping the PhotoImage stops it from turning blank (see the top of the file).
        The cache is emptied by scan_folder and, for one character, by set_style.
        """
        if name not in self.small_tiles:
            self.small_tiles[name] = ImageTk.PhotoImage(self.make_tile(name, px(44), px(9)))
        return self.small_tiles[name]

    def edit_list_dialog(self, lid):
        """Tick the characters that belong to a list.

        Opens the "Edit List" window for one of your own lists (automatic lists can't be
        edited). Called by "Edit List" in Settings and right after a new list is made.
        Shows every character with a tick box, a filter box at the top, and Select all /
        Select none (which only touch the characters the filter shows). Changes are made on a
        copy ("staged") and only written to the list when Save is clicked; Cancel or Escape
        throw them away. This method only returns when the window is closed (run_modal).
        """
        lst = self.lists.get(lid)
        if lst is None or lst["files"] is None or self.rolling:
            return
        everything = [c for ids in self.resources.values() for c in ids]     # characters first
        if not everything:
            self.ask("Nothing to Choose Yet", "Add a resource location with images first (Settings).")
            return
        known = set(everything)
        kinds = [k for k in TYPE_KEYS if self.resources[k]]
        staged = set(lst["files"]) & known           # the ticks, changed by clicks until Save
        # Members the app does not know right now (location unreachable or removed) are not
        # shown, but Save keeps them (see save).
        hidden = set(lst["files"]) - known
        win = tk.Toplevel(self)
        win.title("Edit List")
        win.configure(bg=BG)
        win.resizable(False, False)
        # transient: the window belongs to Settings (or the main window) and stays above it.
        win.transient(self.dialog_parent())
        self.frame_dialog(win, "Edit List", lambda: win.destroy())
        body = tk.Frame(win, bg=BG)
        body.pack(fill="both", expand=True, padx=px(26), pady=px(22))
        # An empty 1 px high frame that only gives the window its width (520 px).
        tk.Frame(body, bg=BG, width=px(520), height=1).pack()
        tk.Label(body, text=fit_text(f"Edit \u201c{lst['name']}\u201d", tkfont.Font(font=font(18, True)),
                                     px(500)), bg=BG, fg=TEXT, font=font(18, True),
                 anchor="w").pack(fill="x")
        sub_row = tk.Frame(body, bg=BG)
        sub_row.pack(fill="x", pady=(px(4), 0))
        tk.Label(sub_row, text="Tick what belongs to this list.", bg=BG, fg=MUTED,
                 font=font(11)).pack(side="left")
        count_label = tk.Label(sub_row, bg=BG, fg=MUTED, font=font(11))
        count_label.pack(side="right")

        # With more than one resource type: a button for each, to see only those.
        show, kind_buttons = {"kind": None}, {}
        if len(kinds) > 1:
            kind_row = tk.Frame(body, bg=BG)
            kind_row.pack(fill="x", pady=(px(12), 0))
            for i, kind in enumerate([None] + kinds):        # four in a row
                kind_buttons[kind] = RoundButton(
                    kind_row, fit_text(TYPE_NAMES[kind], self.f_card, px(100)) if kind else "All",
                    lambda k=kind: show_kind(k), "neutral" if kind else "primary", width=px(110),
                    height=px(34), size=11)
                kind_buttons[kind].grid(row=i // 4, column=i % 4, padx=(0, px(6)), pady=(0, px(4)))

        # The filter box. The BORDER-coloured frame with 1 px padding draws a thin outline.
        fbox = tk.Frame(body, bg=BORDER)
        fbox.pack(fill="x", pady=(px(12), px(10)))
        fvar = tk.StringVar()
        fentry = tk.Entry(fbox, textvariable=fvar, bg=CARD, fg=TEXT, insertbackground=TEXT,
                          relief="flat", bd=0, highlightthickness=0, font=font(12),
                          selectbackground=ACCENT, selectforeground="#ffffff")
        fentry.pack(fill="x", padx=1, pady=1, ipady=px(7), ipadx=px(8))

        # The scrolling area (see "A scrolling list" at the top of the file). The holder has
        # a fixed height of 360 px; pack_propagate(False) stops its contents from resizing it.
        holder = tk.Frame(body, bg=BG, height=px(360))
        holder.pack(fill="x")
        holder.pack_propagate(False)
        canvas = tk.Canvas(holder, bg=BG, highlightthickness=0, yscrollincrement=px(20))
        sb = ttk.Scrollbar(holder, orient="vertical", command=canvas.yview,
                           style="Dark.Vertical.TScrollbar")
        self.wheel_scrollbar(sb)                    # the wheel over it scrolls once
        canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y", padx=(px(6), 0))
        canvas.pack(side="left", fill="both", expand=True)
        inner = tk.Frame(canvas, bg=BG)
        win_id = canvas.create_window(0, 0, window=inner, anchor="nw")
        # Keep the rows as wide as the canvas, and the scrollable area as big as the rows.
        canvas.bind("<Configure>", lambda e: canvas.itemconfig(win_id, width=e.width))
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        self.register_scroll(canvas)           # the mouse wheel scrolls this list (grid.py)

        chk = px(24)                                 # size of the tick box
        chk_on = check_badge(chk, GREEN_DARK)
        chk_off = rounded_img(chk, chk, chk // 2, CARD, DIM, 2)   # an empty ring
        rows = {}                                    # name -> (row, tick box, picture, label)
        title = self.label_name                       # name + location tag when needed

        def paint(name):
            """Colours one row as ticked or not ticked."""
            on = name in staged
            bg = mix(ACCENT, CARD, .82) if on else CARD   # a light accent tint when ticked
            row, box_ = rows[name][:2]
            for w in rows[name]:
                w.configure(bg=bg)
            row.configure(highlightbackground=ACCENT if on else BORDER)
            box_.configure(image=chk_on if on else chk_off)

        def update_count():
            """Updates "N of M selected" at the top right."""
            count_label.config(text=f"{len(staged)} of {len(everything)} selected")

        def toggle(name):
            """A click on a row: tick or untick it."""
            # symmetric_difference_update with one name = add it if missing, remove it if there.
            staged.symmetric_difference_update({name})
            paint(name)
            update_count()

        # All rows are made once here. Filtering only hides and shows them (render), which is
        # much faster than building them again on every key press.
        for name in everything:
            row = tk.Frame(inner, bg=CARD, highlightbackground=BORDER, highlightthickness=1,
                           cursor="hand2")
            box_ = tk.Label(row, image=chk_off, bg=CARD)
            box_.pack(side="left", padx=(px(12), px(8)), pady=px(7))
            pic = tk.Label(row, image=self.small_tile(name), bg=CARD)
            pic.pack(side="left", padx=(0, px(10)))
            lab = tk.Label(row, text=title(name), bg=CARD, fg=TEXT, font=font(12, True),
                           anchor="w", justify="left")
            lab.pack(side="left", fill="x", expand=True)
            rows[name] = (row, box_, pic, lab)
            if len(kinds) > 1:                       # what it is, at the right end
                what = tk.Label(row, text=TYPE_ONE[self.char_type[name]], bg=CARD, fg=ACCENT2, font=font(10))
                what.pack(side="right", padx=px(12))
                rows[name] += (what,)
            # Every part of the row reacts to a click; n=name fixes the name for each row.
            for w in rows[name]:
                w.bind("<Button-1>", lambda e, n=name: toggle(n))
            paint(name)

        def visible_names():
            """Those whose name contains the filter text (ignoring case), of the chosen type."""
            q = fvar.get().strip().lower()
            return [n for n in everything if q in title(n).lower()
                    and show["kind"] in (None, self.char_type[n])]

        def show_kind(kind):
            """A click on one of the type buttons (None = All)."""
            show["kind"] = kind
            for k, btn in kind_buttons.items():
                btn.set_kind("primary" if k == kind else "neutral")
            render()

        def render(*_):
            """Shows only the rows that match the filter, and scrolls back to the top.
            Runs on every change of the filter text (*_ takes tkinter's unused arguments)."""
            for r in rows.values():
                r[0].pack_forget()                   # hide (the row itself is kept)
            names = visible_names()
            for n in names:
                rows[n][0].pack(fill="x", pady=px(3), padx=(0, px(4)))
            canvas.yview_moveto(0)

        def select(flag):
            """Select all (flag True) or Select none (False) for the rows the filter shows."""
            for n in visible_names():
                if flag:
                    staged.add(n)
                else:
                    staged.discard(n)
                paint(n)
            update_count()

        def save():
            """Writes the ticks into the list, closes the window, then saves and redraws."""
            new = staged | hidden                    # keep members whose image is missing now
            for n in lst["files"] - new:                 # removed: its progress goes with it
                self.forget_progress(lst, n)
            lst["files"] = new
            win.destroy()
            self.after_membership_change(lid)

        footer = tk.Frame(body, bg=BG)
        footer.pack(fill="x", pady=(px(16), 0))
        RoundButton(footer, "Select All", lambda: select(True), "neutral", width=px(112),
                    height=px(40), size=11).pack(side="left")
        RoundButton(footer, "Select None", lambda: select(False), "neutral", width=px(122),
                    height=px(40), size=11).pack(side="left", padx=(px(8), 0))
        RoundButton(footer, "Save", save, "primary", width=px(104), height=px(40),
                    size=12).pack(side="right")
        RoundButton(footer, "Cancel", win.destroy, "neutral", width=px(104), height=px(40),
                    size=12).pack(side="right", padx=(0, px(8)))
        fvar.trace_add("write", render)              # call render whenever the filter changes
        win.bind("<Escape>", lambda e: win.destroy())
        render()
        update_count()
        # run_modal shows the window and waits here until it is closed.
        self.run_modal(win, focus=fentry)             # (closed: register_scroll forgets it)

    # --- the "Lists" card in Settings ---
    def lists_in_order(self):
        """The ids of all lists in the order they are shown: here, in the drop-down above the grid,
        in the right-click menu and in the Statistics.

        Sorted by name (numbers in it by their value, so "Part 2" comes before "Part 10") or by
        the number of images in them; the All lists stay on top then. Lists that are equal keep
        your own order.
        """
        if self.list_sort == "own":
            return list(self.list_order)
        others = [lid for lid in self.list_order if lid not in ALL_LISTS]
        if self.list_sort in ("name", "name_down"):
            def key(lid):
                """Text and numbers alternate, so only like is compared with like."""
                parts = re.split(r"([0-9]+)", self.lists[lid]["name"].casefold())
                return [int(p) if i % 2 else p for i, p in enumerate(parts)]
        else:
            def key(lid):
                """How much is in the list."""
                return sum(self.list_counts(lid).values())
        # (reverse=True also keeps the order of equal ones)
        return list(ALL_LISTS) + sorted(others, key=key, reverse=self.list_sort in ("name_down", "most"))

    def set_list_sort(self, sort):
        """Sorts the lists another way (a key of LIST_SORTS, config.py). Saves; the rows slide to
        their new places."""
        if sort == self.list_sort:
            return
        self.list_sort = sort
        self.save_state()
        self.show_list_order()

    def show_list_order(self):
        """The Lists card shows the present order and its name. The rows slide to their places;
        they are not rebuilt, which would be seen as a flash."""
        try:
            if self.lists_box is None or not self.lists_box.winfo_exists():
                return                         # Settings is closed
            self.list_sort_button.set_text(f"{dict(LIST_SORTS)[self.list_sort]}  \u25be")
            self.list_rows.reorder(self.lists_in_order())
        except tk.TclError:
            pass

    def open_list_sort_menu(self):
        """The drop-down of the "Sort Lists" button in the Lists card."""
        self.open_dropdown(self.list_sort_button,
                           [(text, lambda s=sort: self.set_list_sort(s), sort == self.list_sort, "")
                            for sort, text in LIST_SORTS])

    def lists_moved(self, order):
        """A row of the Lists card was dragged and let go (dragging.py, which lets the rows slide
        the rest of the way). order: all ids as they lie now.

        That order becomes your own order, also when the lists were sorted before. A row that
        was put back to its old place changes nothing.
        """
        if order != self.lists_in_order():
            self.list_order, self.list_sort = list(order), "own"
            self.save_state()
            self.sound.play("list_moved")
            self.show_list_order()

    def select_settings_list(self, lid):
        """A click on a list in the Settings card: select it for Rename / Edit / Remove.
        (This only selects it there; it does not open the list.)"""
        self.settings_list_sel = lid
        self.refresh_lists_card()

    def refresh_lists_card(self):
        """Redraws the "Lists" card in Settings from scratch.

        One row per list: a grip to drag it by (the whole row can be dragged), its name
        and a short info text (what is in it, excluded, "built-in" / "location", "open"), and its tags (list_types).
        The selected row is highlighted. Also enables or
        disables the Rename / Edit List / Remove List buttons for the selected list.
        Does nothing while the Settings window is closed (self.lists_box is None then).
        Called after nearly every change to the lists.
        """
        box = self.lists_box
        try:
            if box is None or not box.winfo_exists():
                return
        except tk.TclError:
            return
        if self.settings_list_sel not in self.lists:     # the selected list was deleted
            self.settings_list_sel = MAIN_LIST
        old, rows = box.winfo_children(), {}
        self.list_sort_button.set_text(f"{dict(LIST_SORTS)[self.list_sort]}  \u25be")
        for lid in self.lists_in_order():
            lst = self.lists[lid]
            sel = lid == self.settings_list_sel
            bg = mix(ACCENT, CARD, .82) if sel else CARD
            row = tk.Frame(box, bg=bg, cursor="hand2", highlightthickness=1,
                           highlightbackground=ACCENT if sel else BORDER)
            types = self.list_types(lid)             # its tags
            info = count_text({k: n for k, n in self.list_counts(lid).items() if n or k in types}) or "Empty"
            # Only excluded characters the app knows right now are counted.
            if lst["archived"] & set(self.sources):
                info += f"  \u00b7  {len(lst['archived'] & set(self.sources))} excluded"
            if lst.get("folder"):
                key = self.loc_keys.get(lst["folder"], "")
                info += ("  \u00b7  built-in" if key.startswith(PROGRAM_PREFIX) else
                         "  \u00b7  resources folder" if key.startswith(BUILTIN_PREFIXES) else
                         "  \u00b7  location")
                if lst["folder"] in self.disabled_locs:
                    info += "  \u00b7  disabled"
                elif lst["folder"] in self.locs_unread:
                    info += "  \u00b7  not read"
            if lst["owner"]:
                info = f"For {self.owner_name(lst['owner'])}  \u00b7  " + info
            if lid == self.active_list:
                info += "  \u00b7  open"
            grip = tk.Canvas(row, width=px(12), height=px(18), bg=bg, highlightthickness=0,
                             cursor="fleur")               # six dots: "this can be moved"
            for x in (px(3), px(9)):
                for y in (px(3), px(9), px(15)):
                    grip.create_oval(x - px(1.5), y - px(1.5), x + px(1.5), y + px(1.5), fill=MUTED, width=0)
            grip.pack(side="left", padx=(px(10), 0))
            texts = tk.Frame(row, bg=bg)
            texts.pack(side="left", padx=(px(10), px(8)), pady=px(6))
            name_label = tk.Label(texts, text=fit_text(lst["name"], self.f_card, px(230)), bg=bg,
                                  fg=TEXT, font=font(12, True), anchor="w")
            name_label.pack(fill="x")
            info_label = tk.Label(texts, text=fit_text(info, self.f_tag, px(290)), bg=bg, fg=MUTED, font=font(10), anchor="w")
            info_label.pack(fill="x")
            tags = tk.Frame(row, bg=bg)
            tags.pack(side="right", padx=(0, px(10)))
            parts = [row, grip, texts, name_label, info_label, tags]
            names = [TYPE_NAMES[kind] for kind in types]
            if len(names) > 3:                      # more would not fit next to the name
                names = names[:2] + [f"+{len(names) - 2}"]
            for name in names:
                tag = tk.Label(tags, text=name, bg=mix(ACCENT2, CARD, .82), fg=ACCENT2,
                               font=font(9, True), padx=px(6), pady=px(2))
                tag.pack(side="left", padx=(px(4), 0))
                parts.append(tag)
            rows[lid] = row
            self.list_rows.bind(lid, *parts)         # a click selects it
        # The new rows are drawn on top of the old ones first, so the list does not flash.
        self.list_rows.set_rows(rows)
        box.update_idletasks()
        for child in old:
            child.destroy()
        chosen = self.lists[self.settings_list_sel]
        # The All lists can't be renamed or removed; only your own lists can be edited.
        allowed = {"rename": self.settings_list_sel not in ALL_LISTS,
                   "edit": chosen["files"] is not None,
                   "delete": self.settings_list_sel not in ALL_LISTS}
        allowed["assign"] = self.can_assign(self.settings_list_sel)
        for key in allowed:
            b = self.list_buttons.get(key)           # the buttons are made in settings.py
            if b is not None:
                try:
                    b.set_enabled(allowed[key] and not self.rolling)
                except tk.TclError:
                    pass

    def scroll_settings_to_lists(self):
        """Scrolls the Settings window so the Lists card is in view.

        Called by open_settings("lists"), e.g. from "Manage Lists..." in the list drop-down.
        """
        try:
            canvas, card = self.settings_canvas, self.lists_card
            # update_idletasks: let tkinter finish placing the widgets, so the sizes and
            # positions read below are real and not still 0.
            canvas.update_idletasks()
            total = canvas.bbox("all")[3]            # bbox = (left, top, right, bottom)
            # (0.0, 1.0) means everything is already visible: then there is nothing to scroll.
            if canvas.yview() != (0.0, 1.0) or total > canvas.winfo_height():
                # The card sits two frames deep inside the scrolling content, so its position
                # is the sum of the three winfo_y values. 20 px are left free above it.
                # yview_moveto takes a fraction of the whole height (0 = top, 1 = bottom).
                canvas.yview_moveto(max(0.0, (card.winfo_y() + card.master.winfo_y()
                                              + card.master.master.winfo_y() - px(20)) / total))
        except (tk.TclError, AttributeError, TypeError):
            # Settings is closed or not built yet: scrolling is only a nicety, so skip it.
            pass

    def archive_character(self, name):
        """Excludes a character on the open list (e.g. "Exclude" in the grid's right-click
        menu). Plays the exclude sound, saves and redraws. Ignored while rolling."""
        if self.rolling or name not in self.characters:
            return
        lid, was_current = self.active_list, self.current == name
        prog = self.mode.progress()          # where it is picked again by Undo
        self.sound.play("exclude")
        self.archived.add(name)
        self.rebuild_active()
        self.save_state()
        self.refresh_all()
        self.refresh_archive_window()
        self.update_settings_info()
        # The Undo bar (game.py) for a few seconds; Undo puts it back on the same list.
        self.offer_undo(f"Excluded {self.shown_name(name)}",
                        lambda: self.unarchive(lid, name, prog if was_current else None))

    def unarchive(self, lid, name, pick_in=None):
        """Undo of an Exclude: brings name back on list lid (which may no longer be the open
        list). pick_in: the progress (config.new_progress) in which it was the current pick, or
        None; it becomes the pick again if there is none now. Saves and redraws."""
        lst = self.lists.get(lid)
        if lst is None or name not in lst["archived"]:
            return                            # the list was deleted or it was restored already
        lst["archived"].discard(name)
        if pick_in is not None and pick_in["current"] is None:
            pick_in["current"] = name
        if lid == self.active_list:
            self.rebuild_active()
            if pick_in is not None and self.current == name:
                self.shown = name
        self.save_state()
        self.refresh_all()
        self.refresh_archive_window()
        self.update_settings_info()

    def restore_character(self, name):
        """Brings an excluded character back into play on the open list (the "Restore"
        button in the Excluded window). Saves and redraws."""
        if name not in self.archived:
            return
        self.sound.play("restore")
        self.archived.discard(name)
        self.rebuild_active()
        self.save_state()
        self.refresh_all()
        self.refresh_archive_window()
        self.update_settings_info()

    def restore_all(self):
        """Brings back every excluded character the Excluded window shows ("Restore All").

        Only characters the app knows right now are restored, exactly the ones the window
        lists. Characters of a location that cannot be read at the moment (a folder being
        synced, a drive not connected) stay excluded, like all other saved progress.
        """
        shown = self.archived & set(self.all_files)
        if not shown:
            return
        self.sound.play("restore")
        self.archived -= shown
        self.rebuild_active()
        self.save_state()
        self.refresh_all()
        self.refresh_archive_window()
        self.update_settings_info()

    def open_archive(self):
        """Opens the "Excluded" window (the "Excluded (N)" button above the grid).

        If it is already open it is just brought to the front. The window is built here; its
        rows are filled by refresh_archive_window, which is also called after every change.
        Unlike edit_list_dialog, this method does not wait for the window to close.
        """
        if self.rolling:
            return
        if self.archive_win is not None and self.archive_win.winfo_exists():
            self.archive_win.lift()
            self.archive_win.focus_force()
            return
        win = tk.Toplevel(self)
        self.archive_win = win
        win.title("Excluded")
        win.configure(bg=BG)
        win.resizable(False, False)
        win.transient(self)                      # belongs to the main window, stays above it
        self.frame_dialog(win, "Excluded", win.destroy)

        body = tk.Frame(win, bg=BG)
        body.pack(fill="both", expand=True, padx=px(26), pady=px(24))
        tk.Frame(body, bg=BG, width=px(520), height=1).pack()   # only sets the width
        tk.Label(body, text="Excluded", bg=BG, fg=TEXT, font=font(20, True)).pack(anchor="w")
        self.archive_note = tk.Label(body, text="", bg=BG, fg=MUTED, font=font(11),
                                     justify="left", wraplength=px(520))
        self.archive_note.pack(anchor="w", pady=(px(4), px(14)))

        # Scrolling area with a fixed height of 380 px (same pattern as in edit_list_dialog).
        holder = tk.Frame(body, bg=BG, height=px(380))
        holder.pack(fill="x")
        holder.pack_propagate(False)
        canvas = tk.Canvas(holder, bg=BG, highlightthickness=0, yscrollincrement=px(20))
        sb = ttk.Scrollbar(holder, orient="vertical", command=canvas.yview,
                           style="Dark.Vertical.TScrollbar")
        self.wheel_scrollbar(sb)                    # the wheel over it scrolls once
        canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y", padx=(px(6), 0))
        canvas.pack(side="left", fill="both", expand=True)
        inner = tk.Frame(canvas, bg=BG)
        win_id = canvas.create_window(0, 0, window=inner, anchor="nw")
        canvas.bind("<Configure>", lambda e: canvas.itemconfig(win_id, width=e.width))
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        self.archive_canvas, self.archive_inner = canvas, inner
        self.register_scroll(canvas)                 # the mouse wheel scrolls this list (grid.py)

        footer = tk.Frame(body, bg=BG)
        footer.pack(fill="x", pady=(px(16), 0))
        self.restore_all_button = RoundButton(footer, "Restore All", self.restore_all, "neutral",
                                              width=px(130), height=px(40), size=12)
        self.restore_all_button.pack(side="left")
        RoundButton(footer, "Close", win.destroy, "neutral", width=px(110), height=px(40),
                    size=12).pack(side="right")

        win.bind("<Escape>", lambda e: win.destroy())
        self.refresh_archive_window()
        self.enable_dark_titlebar(win)
        self.center_window(win)
        self.make_modal(win)                     # blocks the main window while it is open

    def refresh_archive_window(self):
        """Fills (or refills) the Excluded window with the open list's excluded characters.

        Called after anything that can change what it shows (excluding, restoring, switching
        lists, styles, rescans...). Does nothing while the window is closed. Characters whose
        location can't be read right now are not listed; those without an image that were
        excluded automatically are listed in a section of their own (no Restore button).
        """
        win = self.archive_win
        if win is None or not win.winfo_exists():
            return
        for child in self.archive_inner.winfo_children():
            child.destroy()
        # The pictures of the rows are kept here; without this reference they would turn
        # blank (see PhotoImage at the top of the file). Replacing the list frees the old ones.
        self.archive_refs = []
        if self.archive_note is not None:
            self.archive_note.config(
                text=f"List: {self.cur_list['name']}  \u00b7  Excluded characters are hidden from the "
                     "grid, never picked by Roll and not counted in the progress. They are only "
                     "excluded on this list. Restore them any time.")
        names = [f for f in self.all_files if f in self.archived]
        auto = [f for f in self.in_game(self.list_members()) if self.is_auto_excluded(f) and f not in self.archived]
        if not names and not auto:
            tk.Label(self.archive_inner, bg=BG, fg=MUTED, font=font(12), justify="center",
                     text="No excluded characters.\n\nRight-click a character or use "
                          "\"Exclude Character (This List)\"\nto move it here.").pack(fill="x", pady=px(70))
        for name in names:
            # frame=(...): a thin picture frame around it (see tile_from_base in images.py).
            photo = ImageTk.PhotoImage(self.make_tile(
                name, px(58), px(11), frame=(mix(BORDER, CARD, .2), BORDER, px(1), px(2))))
            self.archive_refs.append(photo)
            row = tk.Frame(self.archive_inner, bg=CARD, highlightbackground=BORDER,
                           highlightthickness=1)
            row.pack(fill="x", pady=px(4), padx=(0, px(4)))
            tk.Label(row, image=photo, bg=CARD).pack(side="left", padx=px(10), pady=px(8))
            tk.Label(row, text=self.label_name(name), bg=CARD, fg=TEXT, font=font(12, True),
                     anchor="w", justify="left", wraplength=px(300)).pack(side="left", fill="x",
                                                                          expand=True)
            RoundButton(row, "Restore", lambda n=name: self.restore_character(n), "neutral",
                        width=px(100), height=px(36), size=11,
                        canvas_bg=CARD).pack(side="right", padx=px(10))
        if auto:
            # Characters whose image is missing, excluded by the setting (Settings >
            # Characters). They come back by themselves when their image is found again.
            tk.Label(self.archive_inner, bg=BG, fg=GOLD, font=font(11), anchor="w",
                     justify="left", wraplength=px(440),
                     text="Without an image (excluded automatically; they come back when "
                          "their image is found, or when the option is switched off):"
                     ).pack(fill="x", pady=(px(10), px(4)))
            for name in auto:
                photo = ImageTk.PhotoImage(self.make_tile(name, px(58), px(11)))
                self.archive_refs.append(photo)
                row = tk.Frame(self.archive_inner, bg=CARD, highlightbackground=BORDER,
                               highlightthickness=1)
                row.pack(fill="x", pady=px(4), padx=(0, px(4)))
                tk.Label(row, image=photo, bg=CARD).pack(side="left", padx=px(10), pady=px(8))
                tk.Label(row, text=self.label_name(name), bg=CARD, fg=MUTED, font=font(12, True),
                         anchor="w").pack(side="left", fill="x", expand=True)
        if self.restore_all_button is not None:
            self.restore_all_button.set_enabled(bool(names))
