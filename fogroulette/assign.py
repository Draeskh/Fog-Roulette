r"""Fog Roulette - Resources that belong to a character (e.g. the add-ons of one killer).

WHAT THIS FILE IS FOR
A perk, add-on or any other resource can belong to one or more characters. Its card then has the
name of the character as a tag, and Loadout Randomizer only picks it for that character. A perk
that belongs to nobody can be picked for everyone; an add-on has to belong to the character that was rolled
(fits in loadout.py), unless Add-Ons by Character is off in Settings > Gameplay. There are two ways to say it:
- a list is assigned to a character (Settings > Resources > Lists > Assign to Character): everything
  in it that is not a character itself belongs to that one. Saved with the list ("owner", an id).
- a subfolder is assigned in the resource file of a location ("character": "The Trapper", see
  resources.py; Assign Subfolders on the location in Settings makes the entries). Saved there by
  name, so it also works on another computer. The entry of the resource (characters.py) remembers
  the name as "for".
rebuild_owners puts both together in self.owners after every change.

MAIN PARTS
1. Who belongs to whom: rebuild_owners, belongs_to, owner_tag, set_owner_tags.
2. choose_character: the window to pick a character. assign_list: the button for lists.
3. assign_folders: the window for the subfolders of a location.
"""
import os
import tkinter as tk
from tkinter import ttk

from .config import ALL_LISTS
from .graphics import rounded_img
from .resources import TYPE_NAMES, plain, subfolders
from .theme import ACCENT, BG, BORDER, CARD, MUTED, TEXT, font, mix, px
from .widgets import RoundButton, fit_text


class AssignMixin:
    """Part of the FogRoulette window class: resources of a character."""

    # ---------- 1. Who belongs to whom ----------
    def rebuild_owners(self):
        """Works out self.owners: {resource id: {character name: set of character ids}}. The set is
        empty when no character of that name is loaded; the resource is then nobody else's either.
        Called by scan_folder and whenever a list or its character changes."""
        by_name = {}
        for cid in self.resources["characters"]:
            by_name.setdefault(plain(self.base_name(cid)), set()).add(cid)
        self.owners = {}
        for kind, ids in self.resources.items():
            if kind == "characters":
                continue
            for cid in ids:
                name = (self.char_entry(cid) or {}).get("for")
                if name:
                    same = by_name.get(plain(name), set())
                    # With that character in the same location, one of the same name elsewhere is another.
                    here = {c for c in same if self.char_loc.get(c) == self.char_loc.get(cid)}
                    self.owners.setdefault(cid, {})[name] = here or same
        loaded = set(self.resources["characters"])
        for lid, lst in self.lists.items():
            if not lst["owner"] or lst.get("folder") in self.disabled_locs | self.locs_unread:
                continue
            for kind in self.resources:
                if kind != "characters":
                    for cid in self.list_members(lid, kind):
                        self.owners.setdefault(cid, {}).setdefault(
                            self.owner_name(lst["owner"]), set()).update({lst["owner"]} & loaded)

    def owner_name(self, cid):
        """The name of the character with this id for a tag."""
        return self.base_name(cid) if self.char_entry(cid) else "Unknown Character"

    def belongs_to(self, resource, character):
        """May this resource be picked for the character? Yes when it is the character's, or
        nobody's."""
        owners = self.owners.get(resource)
        return not owners or any(character in ids for ids in owners.values())

    def owner_tag(self, cid):
        """The tag of a resource: the name of its character ("The Trapper", with several "The Trapper
        +2"), or "" (nobody's, or Character Tags are off)."""
        names = sorted(self.owners.get(cid, ())) if self.owner_tags else []
        return names[0] + (f" +{len(names) - 1}" if names[1:] else "") if names else ""

    def set_owner_tags(self, on):
        """Settings: the character a resource belongs to on its card (on/off; on by default)."""
        self.owner_tags = bool(on)
        self.tags_changed()

    # ---------- 2. Choosing a character ----------
    def choose_character(self, title, message, current=None):
        """The window to pick a character, with a filter. current: the id chosen now. Returns an id,
        "" for No Character, or None when it was closed. Blocks (run_modal in dialogs.py)."""
        win = tk.Toplevel(self)
        win.title(title)
        win.configure(bg=BG)
        win.resizable(False, False)
        win.transient(self.dialog_parent())
        self.frame_dialog(win, title, win.destroy)
        body = tk.Frame(win, bg=BG)
        body.pack(padx=px(28), pady=px(22))
        tk.Label(body, text=title, bg=BG, fg=TEXT, font=font(18, True), anchor="w").pack(fill="x")
        tk.Label(body, text=message, bg=BG, fg=MUTED, font=font(11), justify="left", anchor="w",
                 wraplength=px(420)).pack(fill="x", pady=(px(4), px(10)))
        frame = tk.Frame(body, bg=BORDER)
        frame.pack(fill="x", pady=(0, px(8)))
        var = tk.StringVar()
        entry = tk.Entry(frame, textvariable=var, bg=CARD, fg=TEXT, insertbackground=TEXT, relief="flat",
                         bd=0, highlightthickness=0, font=font(12), selectbackground=ACCENT,
                         selectforeground="#ffffff", width=40)
        entry.pack(fill="x", padx=1, pady=1, ipady=px(6), ipadx=px(8))
        canvas, inner = self.scroll_box(body, px(360))
        answer, rows = [], []

        def pick(cid):
            """A click on a row."""
            answer.append(cid)
            win.destroy()
        for cid in [""] + self.play_sorted(self.resources["characters"]):
            chosen = cid == (current or "")
            bg = mix(ACCENT, CARD, .82) if chosen else CARD
            row = tk.Frame(inner, bg=bg, highlightbackground=ACCENT if chosen else BORDER,
                           highlightthickness=1, cursor="hand2")
            if cid:
                pic = tk.Label(row, image=self.small_tile(cid), bg=bg)
            else:
                blank = rounded_img(px(44), px(20), px(9), bg)
                pic = tk.Label(row, image=blank, bg=bg)
                pic.image = blank
            pic.pack(side="left", padx=px(8), pady=px(4))
            text = self.label_name(cid) if cid else "No Character"
            name = tk.Label(row, text=text, bg=bg, fg=TEXT if cid else MUTED, font=font(12, True), anchor="w")
            name.pack(side="left", fill="x", expand=True)
            for w in (row, pic, name):
                w.bind("<Button-1>", lambda e, c=cid: pick(c))
            rows.append((text.lower(), row))

        def render(*_):
            """Shows the rows that match the filter."""
            for _text, row in rows:
                row.pack_forget()
            for text, row in rows:
                if var.get().strip().lower() in text:
                    row.pack(fill="x", pady=px(2))
            canvas.yview_moveto(0)
        var.trace_add("write", render)
        render()
        RoundButton(body, "Cancel", win.destroy, "neutral", width=px(112), height=px(40), size=12).pack(
            anchor="e", pady=(px(14), 0))
        win.bind("<Escape>", lambda e: win.destroy())
        win.pick = pick                              # for the tests
        self.run_modal(win, focus=entry)
        return answer[0] if answer else None

    def play_sorted(self, ids):
        """Ids by their shown name."""
        return sorted(ids, key=lambda c: self.label_name(c).lower())

    def scroll_box(self, parent, height):
        """A scrolling area of this height: (canvas, the frame for its rows). The mouse wheel works
        everywhere over it (register_scroll in grid.py)."""
        holder = tk.Frame(parent, bg=BG, height=height)
        holder.pack(fill="x")
        holder.pack_propagate(False)
        canvas = tk.Canvas(holder, bg=BG, highlightthickness=0, yscrollincrement=px(20))
        bar = ttk.Scrollbar(holder, orient="vertical", command=canvas.yview, style="Dark.Vertical.TScrollbar")
        self.wheel_scrollbar(bar)
        canvas.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y", padx=(px(6), 0))
        canvas.pack(side="left", fill="both", expand=True)
        inner = tk.Frame(canvas, bg=BG)
        item = canvas.create_window(0, 0, window=inner, anchor="nw")
        canvas.bind("<Configure>", lambda e: canvas.itemconfig(item, width=e.width))
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        self.register_scroll(canvas)
        return canvas, inner

    def can_assign(self, lid):
        """Can this list be assigned to a character? Not the All lists, and not one that only has
        characters."""
        return lid not in ALL_LISTS and self.list_types(lid) != ["characters"]

    def assign_list(self, lid):
        """The Assign to Character button of the Lists card."""
        if self.rolling or lid not in self.lists or not self.can_assign(lid):
            return
        lst = self.lists[lid]
        cid = self.choose_character(
            "Assign to Character", f"Everything in \u201c{lst['name']}\u201d that is not a character belongs to "
            "the one you choose: it gets the name as a tag, and Loadout Randomizer only picks it for that "
            "character.", lst["owner"])
        if cid is None or lid not in self.lists:
            return
        lst["owner"] = cid or None
        self.owners_changed()
        self.sound.play("select")

    def owners_changed(self):
        """A list got another character or other members: works out the tags, saves and redraws."""
        self.rebuild_owners()
        self.find_twins()
        self.mode.resources_changed()
        self.save_state()
        self.refresh_all()
        self.refresh_lists_card()

    # ---------- 3. The subfolders of a location ----------
    def assign_folders(self, key):
        """The Assign Subfolders button of a location: a window with every subfolder that has images
        and lies in a folder of perks, add-ons ... Each can be given to a character; Save writes it
        into the resource file. Returns True when that was done."""
        loc = self.loc_for_key(key)
        info = self.loc_info.get(loc.id) if loc is not None else None
        if self.rolling or info is None or info.state != "ok":
            return False
        found = subfolders(loc.path, info)
        chosen = {(kind, folder): info.owners.get((kind, folder), "") for kind, folder, _n in found}
        title = "Assign Subfolders"
        win = tk.Toplevel(self)
        win.title(title)
        win.configure(bg=BG)
        win.resizable(False, False)
        win.transient(self.dialog_parent())
        self.frame_dialog(win, title, win.destroy)
        body = tk.Frame(win, bg=BG)
        body.pack(padx=px(28), pady=px(22))
        tk.Label(body, text=title, bg=BG, fg=TEXT, font=font(18, True), anchor="w").pack(fill="x")
        tk.Label(body, text="Give a subfolder to a character: what is in it gets the name as a tag, and Loadout "
                            "Randomizer only picks it for that character. It is saved in the resource file of "
                            f"\u201c{self.loc_title(loc.id)}\u201d.",
                 bg=BG, fg=MUTED, font=font(11), justify="left", anchor="w",
                 wraplength=px(520)).pack(fill="x", pady=(px(4), px(10)))
        buttons, done = {}, {"ok": False}
        if found:
            _canvas, inner = self.scroll_box(body, px(min(8, len(found)) * 54))
        else:
            tk.Label(body, text="There are no subfolders with images yet. Make one for each character in the "
                                "folder of the type, for example addons\\The Trapper, put the images into it "
                                "and open this window again.",
                     bg=BG, fg=TEXT, font=font(12), justify="left", anchor="w", wraplength=px(520)).pack(fill="x")

        def show(part):
            """The name on the button of a row."""
            buttons[part].set_text(fit_text(chosen[part] or "No Character", self.f_card, px(170)) + "  \u25be")
            buttons[part].set_kind("primary" if chosen[part] else "neutral")

        def choose(part):
            """A click on that button."""
            now = next((c for c in self.resources["characters"]
                        if plain(self.base_name(c)) == plain(chosen[part])), None) if chosen[part] else None
            cid = self.choose_character("Choose Character", f"Who does \u201c{part[1]}\u201d belong to?", now)
            if cid is not None:
                chosen[part] = self.base_name(cid) if cid else ""
                show(part)

        def by_name():
            """Assign by Folder Name: every folder that is called like a character."""
            names = {plain(self.base_name(c)): self.base_name(c) for c in self.resources["characters"]}
            for part in chosen:
                chosen[part] = names.get(plain(part[1].split("/")[-1])) or chosen[part]
                show(part)
        for kind, folder, n in found:
            part = (kind, folder)
            row = tk.Frame(inner, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
            row.pack(fill="x", pady=px(3))
            buttons[part] = RoundButton(row, "", lambda p=part: choose(p), "neutral", width=px(210),
                                        height=px(34), size=11, canvas_bg=CARD)
            buttons[part].pack(side="right", padx=px(8), pady=px(6))
            tk.Label(row, text=fit_text(folder, self.f_card, px(270)), bg=CARD, fg=TEXT, font=font(12, True),
                     anchor="w").pack(fill="x", padx=px(12), pady=(px(5), 0))
            tk.Label(row, text=f"{TYPE_NAMES[kind]}  \u00b7  {n} image{'s' if n != 1 else ''}", bg=CARD, fg=MUTED,
                     font=font(10), anchor="w").pack(fill="x", padx=px(12), pady=(0, px(5)))
            show(part)

        def submit():
            """The Save button."""
            win.destroy()
            done["ok"] = self.save_owners(loc, {p: name for p, name in chosen.items() if name})
        footer = tk.Frame(body, bg=BG)
        footer.pack(fill="x", pady=(px(16), 0))
        if found:
            RoundButton(footer, "Assign by Folder Name", by_name, "neutral", width=px(200), height=px(40),
                        size=11).pack(side="left")
            RoundButton(footer, "Save", submit, "primary", width=px(104), height=px(40),
                        size=12).pack(side="right")
        RoundButton(footer, "Cancel" if found else "Close", win.destroy, "neutral", width=px(104), height=px(40),
                    size=12).pack(side="right", padx=(0, px(8)))
        win.bind("<Escape>", lambda e: win.destroy())
        win.chosen, win.by_name, win.submit = chosen, by_name, submit        # for the tests
        self.run_modal(win)
        return done["ok"]

    def can_assign_folders(self, loc):
        """Is there a type besides characters in this location, and can its file be changed?"""
        info = self.loc_info.get(loc.id)
        return (self.can_edit_resource(loc) and info.state == "ok" and info.types != ["characters"]
                and os.path.exists(loc.path))
