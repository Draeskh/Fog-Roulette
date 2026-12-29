"""Fog Roulette - The Settings window and the settings it changes.

This file holds SettingsMixin: it builds the Settings window and holds the methods for the
settings shown there that do not belong to another area: the app icon, sound on/off and
volume, sound groups and sound files, the headline, the font, the cards of the gamemodes
(mode_card, update_mode_cards), Undo, the location tags and the "Restart Now" button. Other cards in
the window call methods from other files: resource locations (locations.py), lists
(lists.py), window size and frame (window.py), backup & restore and the problem log
(state.py), the cards of the gamemodes (setting_cards in roulette.py, matchpoint.py and checkpoint.py), restarting (restart_app in window.py).

What is a mixin? The main window class FogRoulette (app.py) is built from several "mixin"
classes, one per area. Python puts them together into one class, so `self` here is always
the one main window, and methods from all the other mixin files can be called on it.

Main parts, in order:
1. SETTINGS_TABS: the seven tabs and their order (Characters, Gameplay, Sound,
   Statistics, Appearance, Data, About).
2. open_settings(): builds the whole window. Layout: a fixed header (title + seven tab
   buttons), a scrollable middle that shows the page of the open tab, and a fixed footer
   with Close. Every page is a column of "cards" (framed boxes). At the end, one window
   size is worked out that fits every tab, so the window does not jump when switching.
3. App Icon: icon_source, apply_icon, set_icon, choose_icon_image, update_icon_row.
4. Sound: update_sound_toggle, toggle_sound, the volume slider, test_sound, and the
   sound group cards (sound_group_card, update_sound_groups, set_sound_group,
   toggle_sound_event, preview_sound, the group volume sliders, reset_sound_settings).
   Undo (Gameplay tab): set_undo_enabled, the duration slider, update_undo_card.
5. Tabs and scrolling: show_settings_tab, update_settings_scroll.
6. Small update helpers for the cards, and the headline.
7. The Match History card (update_history_card, open_history_from_settings), the restart note
   (restart_row, update_restart_notes) and the font (font_choices, set_font_family,
   set_font_bold, update_font_card), the cards for characters without an image and
   location tags (update_missing_card, update_tags_card, open_unmatched_from_settings).
   The About tab shows the version (version.py), who made the app and its license.

Important ideas:
- tk.Toplevel is a second window that belongs to the main window (tk.Tk).
- pack / grid place widgets inside their parent. pack_forget() hides a widget without
  destroying it; that is how the tabs switch pages.
- A tkinter Frame cannot scroll. To scroll, the pages sit inside a Frame ("holder") that
  is placed on a Canvas with create_window; the Canvas can scroll its content.
- A PhotoImage is a picture tkinter can show. tkinter does not keep it alive by itself:
  if Python forgets the last reference, the picture turns blank. That is why the images are
  stored in lists like self.icon_refs and self.icon_tile_refs.
- "Modal" means: while the window is open, the main window cannot be used (a "grab").
- after(ms, func) asks tkinter to call func once, ms milliseconds later, without waiting.
- Many widget attributes (self.sound_toggle, self.undo_toggle ...) start as None in app.py
  and still point to destroyed widgets after the Settings window closes. So the update
  methods check for None and catch tk.TclError, the error tkinter raises for a widget that
  no longer exists.
"""
import os
import sys
import tkinter as tk
from tkinter import filedialog
from tkinter import ttk
import tkinter.font as tkfont
from PIL import Image, ImageOps, ImageTk
from .config import APP_DIR, CREDITS, CUSTOM_ICON, LICENSE_TEXT, WINDOW_SIZES, resources_dir, sounds_dir
from .version import VERSION
from .images import MAX_NUMBER
from .theme import ACCENT, ACCENT2, BG, BORDER, CARD, DEFAULT_HEADLINE, DIM, GOLD, GREEN, GREEN_DARK, HEAD_COLOR, HEADLINE_MAX, MUTED, SURFACE, TEXT, font, px, rgb
from .graphics import APP_ICO, DEFAULT_ICON, ICON_PRESETS, ICON_SIZES, RISK, app_icon_image, check_badge, frame_layer, rounded_img
from .animations import CHOICES, EFFECTS, Player, Stage, confetti, lose_ticks
from .widgets import RoundButton, Slider, fit_text
from .sound import SOUND_EVENTS, SOUND_GROUPS
from . import theme


# (key, text on the tab button), in the order shown. The key is used in code and is saved as
# self.settings_tab (the tab to show next time); the text can be changed freely.
CENTRED_TABS = {"about"}      # tabs whose card sits in the middle of the window
SETTINGS_TABS = [("characters", "Characters"), ("gameplay", "Gameplay"), ("sound", "Sound"),
                 ("history", "Statistics"), ("appearance", "Appearance"), ("data", "Data"),
                 ("about", "About")]


class SettingsMixin:
    """Part of the FogRoulette window class: the Settings window and the settings it changes."""

    def open_settings(self, focus=None):
        """Opens the Settings window (the Settings button), or brings it to the front.

        focus="lists": open the Characters tab and scroll to the Lists card (used by
        "Manage Lists..." in the list menu, lists.py). Also called by state.py after a
        restore, to rebuild the window with the new values.
        Builds every card of every tab at once; switching tabs only shows another page.
        """
        if self.rolling:
            return
        if self.settings_win is not None and self.settings_win.winfo_exists():
            self.settings_win.lift()
            self.settings_win.focus_force()
            if focus == "lists":
                self.show_settings_tab("characters")
                self.scroll_settings_to_lists()
            return
        win = tk.Toplevel(self)
        self.settings_win = win
        win.title("Settings")
        win.configure(bg=BG)
        win.resizable(False, False)
        # transient: Windows treats it as a child of the main window (it stays on top of it
        # and has no taskbar button of its own).
        win.transient(self)
        # With the custom borderless frame, this adds our own title bar (window.py).
        self.frame_dialog(win, "Settings", win.destroy)

        # Fixed at the top: the title and the tabs. Fixed at the bottom: Close. In between, the
        # page of the open tab sits in a scrollable canvas, so the window is never taller than
        # the screen (the scrollbar only appears when a page really does not fit).
        top = tk.Frame(win, bg=BG)
        top.pack(side="top", fill="x", padx=px(26), pady=(px(20), px(14)))
        tk.Label(top, text="Settings", bg=BG, fg=TEXT, font=font(20, True)).pack(anchor="w")
        tab_row = tk.Frame(top, bg=BG)
        tab_row.pack(fill="x", pady=(px(12), 0))
        footer = tk.Frame(win, bg=BG)
        footer.pack(side="bottom", fill="x", padx=px(26), pady=(px(12), px(18)))
        tk.Frame(win, bg=BORDER, height=1).pack(side="bottom", fill="x")      # line above Close
        tk.Frame(win, bg=BORDER, height=1).pack(side="top", fill="x")         # line under the tabs
        middle = tk.Frame(win, bg=BG)
        middle.pack(side="top", fill="both", expand=True)
        # The footer and the lines are packed before `middle` on purpose: pack hands out space
        # in packing order, so Close always keeps its place and the middle gets the rest.
        # yscrollincrement: one mouse wheel "unit" scrolls 20 px (scaled).
        canvas = tk.Canvas(middle, bg=BG, highlightthickness=0, yscrollincrement=px(20))
        settings_sb = ttk.Scrollbar(middle, orient="vertical", command=canvas.yview,
                                    style="Dark.Vertical.TScrollbar")
        self.wheel_scrollbar(settings_sb)           # the wheel over it scrolls once
        canvas.configure(yscrollcommand=settings_sb.set)
        holder = tk.Frame(canvas, bg=BG)
        # Puts the holder frame on the canvas at its top left corner, so it can be scrolled.
        self.settings_holder_item = canvas.create_window(0, 0, window=holder, anchor="nw")
        self.settings_canvas, self.settings_holder = canvas, holder
        # The About page is centred in the visible area; it follows the area's size.
        canvas.bind("<Configure>", lambda e: self.fit_centred_page(), add="+")
        self.register_scroll(canvas)                 # the mouse wheel scrolls this page (grid.py)
        body = tk.Frame(holder, bg=BG)
        body.pack(fill="both", expand=True, padx=px(26), pady=px(18))
        tk.Frame(body, bg=BG, width=px(500), height=1).pack()   # gives the window a comfortable width
        # One frame per tab. Only the open one is packed (show_settings_tab).
        pages = {key: tk.Frame(body, bg=BG) for key, _ in SETTINGS_TABS}

        # ----- Characters tab: Resource locations card -----
        # Every card is built the same way: an outer frame with a 1 px border, an inner frame
        # for the padding, then labels and buttons. The cards are packed into their page
        # further down (see `layout`), which also sets their order on the page.
        # wraplength (in pixels) makes long label texts wrap onto several lines.
        card = tk.Frame(pages["characters"], bg=SURFACE, highlightbackground=BORDER, highlightthickness=1)
        inner = tk.Frame(card, bg=SURFACE)
        inner.pack(fill="x", padx=px(18), pady=px(16))
        tk.Label(inner, text="Resource Locations", bg=SURFACE, fg=TEXT,
                 font=font(13, True)).pack(anchor="w")
        tk.Label(inner, text="Folders or zip files with your character images (named like "
                             "01 The Trapper.png). Every .zip in the app's resources folder is "
                             "loaded automatically as a location by itself. Every character of every "
                             "location appears in All Characters, and each location also gets its own "
                             "list named after its folder or zip. The same name in two locations "
                             "counts as two characters (each with a small location tag). Disable takes a "
                             "location out of play without losing its progress.",
                 bg=SURFACE, fg=MUTED, font=font(11), justify="left",
                 wraplength=px(440)).pack(anchor="w", pady=(px(2), px(10)))
        info = tk.Frame(inner, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        info.pack(fill="x", pady=(0, px(10)))
        tk.Label(info, text="Naming Format", bg=CARD, fg=TEXT, font=font(12, True),
                 anchor="w").pack(fill="x", padx=px(12), pady=(px(8), 0))
        tk.Label(info, text="Name every image like this:   01 The Trapper.png\n"
                            f"A number from 0 to {MAX_NUMBER}, then a space, underscore, dash or dot, then "
                            "the name. The number only sets the order (2 comes before 10, zeros in front "
                            "are fine: 1, 01 and 001 all work) and is not part of the name: this one appears as "
                            "\u201cThe Trapper\u201d. Images without a number, without a name after it, or "
                            "with a higher number are skipped.",
                 bg=CARD, fg=MUTED, font=font(11), justify="left", anchor="w",
                 wraplength=px(420)).pack(fill="x", padx=px(12), pady=(px(2), px(6)))
        tk.Label(info, text="Alternate Styles (Optional)", bg=CARD, fg=TEXT, font=font(12, True),
                 anchor="w").pack(fill="x", padx=px(12))
        tk.Label(info, text="Put them in a subfolder called alternates, with the same number and name as "
                            "the original:  01 The Trapper.png is the first alternate, 01 The Trapper_.png the "
                            "second, 01 The Trapper__.png the third (the underscores are not shown). "
                            "A ! gives an alternate its own name: 01 The Trapper!The Krampus.png shows "
                            "as \u201cThe Krampus\u201d but is sorted like 01 The Trapper. A second ! is "
                            "just text. Use the little arrows button on a character to switch.",
                 bg=CARD, fg=MUTED, font=font(11), justify="left", anchor="w",
                 wraplength=px(420)).pack(fill="x", padx=px(12), pady=(px(2), px(10)))
        # Filled with one row per location by refresh_locations_card (locations.py).
        self.locations_box = tk.Frame(inner, bg=SURFACE)
        self.locations_box.pack(fill="x", pady=(0, px(8)))
        add_row = tk.Frame(inner, bg=SURFACE)
        add_row.pack(anchor="w")
        RoundButton(add_row, "Add Folder\u2026", self.add_location_dialog, "primary", width=px(170),
                    height=px(42), size=12, canvas_bg=SURFACE).pack(side="left")
        RoundButton(add_row, "Add Zip File\u2026", lambda: self.add_location_dialog(zip_file=True),
                    "primary", width=px(170), height=px(42), size=12,
                    canvas_bg=SURFACE).pack(side="left", padx=(px(10), 0))
        RoundButton(add_row, "\u21bb  Rescan", self.rescan_locations, "neutral", width=px(130),
                    height=px(42), size=12, canvas_bg=SURFACE).pack(side="left", padx=(px(10), 0))
        # Empty for now: locations.py writes the result of a rescan here.
        self.rescan_label = tk.Label(inner, text="", bg=SURFACE, fg=GREEN, font=font(11))
        self.rescan_label.pack(anchor="w", pady=(px(6), 0))
        tk.Label(inner, text="Rescan picks up images you added to or deleted from a folder or zip "
                             "without restarting the app.", bg=SURFACE, fg=DIM, font=font(10),
                 justify="left", wraplength=px(440)).pack(anchor="w", pady=(px(2), 0))
        # The resources folder (config.resources_dir) lives with the app's other data in
        # %APPDATA%, so updates never touch it; this button makes it easy to find.
        res_row = tk.Frame(inner, bg=SURFACE)
        res_row.pack(fill="x", pady=(px(12), 0))
        RoundButton(res_row, "Open Resources Folder", self.open_resources_folder, "neutral",
                    width=px(210), height=px(34), size=11, canvas_bg=SURFACE).pack(side="left")
        tk.Label(res_row, text="Drop .zip files in here, then Rescan. build_exe.bat builds "
                               "every zip of this folder into the app as a built-in location.",
                 wraplength=px(260), justify="left", bg=SURFACE, fg=DIM,
                 font=font(10)).pack(side="left", padx=(px(10), 0))
        self.refresh_locations_card()

        # ----- Characters tab: Lists card -----
        card_l = tk.Frame(pages["characters"], bg=SURFACE, highlightbackground=BORDER, highlightthickness=1)
        self.lists_card = card_l          # remembered for scroll_settings_to_lists (lists.py)
        inner_l = tk.Frame(card_l, bg=SURFACE)
        inner_l.pack(fill="x", padx=px(18), pady=px(16))
        tk.Label(inner_l, text="Lists", bg=SURFACE, fg=TEXT, font=font(13, True)).pack(anchor="w")
        tk.Label(inner_l, text="All Characters always holds every character. Each resource location "
                               "has its own list, and you can make your own lists with a selection "
                               "of characters. Switch between lists above the grid. Every list keeps "
                               "its own progress and its own excluded characters.",
                 bg=SURFACE, fg=MUTED, font=font(11), justify="left",
                 wraplength=px(440)).pack(anchor="w", pady=(px(2), px(10)))
        # Filled with one row per list by refresh_lists_card (lists.py).
        self.lists_box = tk.Frame(inner_l, bg=SURFACE)
        self.lists_box.pack(fill="x", pady=(0, px(8)))
        grid_l = tk.Frame(inner_l, bg=SURFACE)
        grid_l.pack(fill="x")
        # Two columns of equal width (same "uniform" group) for the four list buttons.
        grid_l.columnconfigure(0, weight=1, uniform="l")
        grid_l.columnconfigure(1, weight=1, uniform="l")
        self.list_buttons = {}
        # The buttons act on the list selected in this card (self.settings_list_sel), which
        # can differ from the active list. The lambdas read it when clicked, not now.
        for i, (key, label, cmd, kind) in enumerate((
                ("add", "Add List", self.add_list_dialog, "primary"),
                ("rename", "Rename", lambda: self.rename_list_dialog(self.settings_list_sel),
                 "neutral"),
                ("edit", "Edit Characters", lambda: self.edit_list_dialog(self.settings_list_sel),
                 "neutral"),
                ("delete", "Remove List", lambda: self.delete_list(self.settings_list_sel),
                 "danger"))):
            btn = RoundButton(grid_l, label, cmd, kind, height=px(38), size=11, canvas_bg=SURFACE)
            # i // 2 and i % 2: two buttons per row. The 4 px padding only goes between the
            # columns, so the outer edges line up with the rest of the card.
            btn.grid(row=i // 2, column=i % 2, sticky="ew", pady=px(3),
                     padx=(0, px(4)) if i % 2 == 0 else (px(4), 0))
            self.list_buttons[key] = btn
        self.settings_list_sel = self.active_list
        self.refresh_lists_card()

        # ----- Sound tab: main switch and volume -----
        card_s = tk.Frame(pages["sound"], bg=SURFACE, highlightbackground=BORDER, highlightthickness=1)
        inner_s = tk.Frame(card_s, bg=SURFACE)
        inner_s.pack(fill="x", padx=px(18), pady=px(16))
        top_s = tk.Frame(inner_s, bg=SURFACE)
        top_s.pack(fill="x")
        tk.Label(top_s, text="Sound Effects", bg=SURFACE, fg=TEXT,
                 font=font(13, True)).pack(side="left")
        # The text ("On"/"Off") is set by update_sound_toggle below.
        self.sound_toggle = RoundButton(top_s, "", self.toggle_sound, "neutral", width=px(84),
                                        height=px(34), size=11, canvas_bg=SURFACE)
        self.sound_toggle.pack(side="right")
        RoundButton(top_s, "Test", self.test_sound, "neutral", width=px(76), height=px(34),
                    size=11, canvas_bg=SURFACE).pack(side="right", padx=(0, px(8)))
        tk.Label(inner_s, text="The main switch and volume for every sound. Below, each group "
                               "has its own switch and volume (a share of this one), and every "
                               "sound can be switched off on its own; \u25b6 plays it.",
                 bg=SURFACE, fg=MUTED, font=font(11), justify="left",
                 wraplength=px(440)).pack(anchor="w", pady=(px(2), px(8)))
        vol_row = tk.Frame(inner_s, bg=SURFACE)
        vol_row.pack(fill="x")
        tk.Label(vol_row, text="Volume", bg=SURFACE, fg=TEXT, font=font(12)).pack(side="left")
        # width=5 characters: room for "100%", so the slider does not shift while dragging.
        self.volume_label = tk.Label(vol_row, text=f"{self.sound.volume}%", width=5, anchor="e",
                                     bg=SURFACE, fg=MUTED, font=font(12))
        self.volume_label.pack(side="right")
        # command runs on every move of the slider, on_release once when the mouse is let go.
        self.volume_slider = Slider(vol_row, self.sound.volume, command=self.on_volume_change,
                                    on_release=self.on_volume_release, canvas_bg=SURFACE)
        self.volume_slider.pack(side="left", fill="x", expand=True, padx=px(10))
        snd_btns = tk.Frame(inner_s, bg=SURFACE)
        snd_btns.pack(fill="x", pady=(px(10), 0))
        RoundButton(snd_btns, "Reset to Defaults", self.reset_sound_settings, "neutral",
                    width=px(170), height=px(34), size=11, canvas_bg=SURFACE).pack(side="left")
        tk.Label(inner_s, text="\u201cFile\u2026\u201d next to a sound plays a WAV file of yours "
                               "instead. Everything worth knowing about sound files is in the "
                               "card \u201cAdditional Sound Files\u201d at the bottom.",
                 bg=SURFACE, fg=MUTED, font=font(10), justify="left",
                 wraplength=px(440)).pack(anchor="w", pady=(px(8), 0))
        # sound.py plays sounds with winsound, which exists only on Windows.
        if not self.sound.available:
            tk.Label(inner_s, text="Sound is only available on Windows.", bg=SURFACE, fg=GOLD,
                     font=font(11)).pack(anchor="w", pady=(px(8), 0))
        self.update_sound_toggle()
        # One card per sound group (SOUND_GROUPS in sound.py), built by sound_group_card.
        self.sound_group_widgets = {}
        group_cards = [self.sound_group_card(pages["sound"], g, title) for g, title in SOUND_GROUPS]
        self.update_sound_groups()
        group_cards.append(self.sound_files_card(pages["sound"]))

        # ----- Gameplay tab: Undo card -----
        card_u = tk.Frame(pages["gameplay"], bg=SURFACE, highlightbackground=BORDER, highlightthickness=1)
        inner_u = tk.Frame(card_u, bg=SURFACE)
        inner_u.pack(fill="x", padx=px(18), pady=px(16))
        top_u = tk.Frame(inner_u, bg=SURFACE)
        top_u.pack(fill="x")
        tk.Label(top_u, text="Undo", bg=SURFACE, fg=TEXT, font=font(13, True)).pack(side="left")
        self.undo_toggle = RoundButton(top_u, "", lambda: self.set_undo_enabled(not self.undo_enabled),
                                       "neutral", width=px(84), height=px(34), size=11,
                                       canvas_bg=SURFACE)
        self.undo_toggle.pack(side="right")
        tk.Label(inner_u, text="After Won!, Lost! and Exclude a bar offers Undo for a few seconds "
                               "(Ctrl+Z does the same).", bg=SURFACE, fg=MUTED, font=font(11),
                 justify="left", wraplength=px(440)).pack(anchor="w", pady=(px(2), px(8)))
        dur_row = tk.Frame(inner_u, bg=SURFACE)
        dur_row.pack(fill="x")
        tk.Label(dur_row, text="Duration", bg=SURFACE, fg=TEXT, font=font(12)).pack(side="left")
        self.undo_label = tk.Label(dur_row, text="", width=5, anchor="e", bg=SURFACE, fg=MUTED,
                                   font=font(12))
        self.undo_label.pack(side="right")
        self.undo_slider = Slider(dur_row, self.undo_slider_value(self.undo_seconds),
                                  command=self.on_undo_seconds, on_release=lambda v: self.save_state(),
                                  canvas_bg=SURFACE)
        self.undo_slider.pack(side="left", fill="x", expand=True, padx=px(10))
        self.update_undo_card()

        # ----- Appearance tab: Headline card -----
        card_h = tk.Frame(pages["appearance"], bg=SURFACE, highlightbackground=BORDER, highlightthickness=1)
        inner_h = tk.Frame(card_h, bg=SURFACE)
        inner_h.pack(fill="x", padx=px(18), pady=px(16))
        tk.Label(inner_h, text="Headline", bg=SURFACE, fg=TEXT, font=font(13, True)).pack(anchor="w")
        tk.Label(inner_h, text="The title above the main portrait. It only changes this text, "
                               "not the name of the app.", bg=SURFACE, fg=MUTED, font=font(11),
                 justify="left", wraplength=px(440)).pack(anchor="w", pady=(px(2), px(8)))
        head_row = tk.Frame(inner_h, bg=SURFACE)
        head_row.pack(fill="x")
        # A StringVar is a tkinter variable linked to the entry box: typing changes it, and
        # setting it changes the text in the box.
        self.headline_var = tk.StringVar(value=self.headline)
        head_entry = tk.Entry(head_row, textvariable=self.headline_var, bg=CARD, fg=TEXT,
                              insertbackground=TEXT, relief="flat", highlightthickness=1,
                              highlightbackground=BORDER, highlightcolor=ACCENT, font=font(12))
        # ipady: extra height inside the entry box, so it matches the button next to it.
        head_entry.pack(side="left", fill="x", expand=True, ipady=px(6))
        RoundButton(head_row, "Default", self.reset_headline, "neutral", width=px(90),
                    height=px(34), size=11, canvas_bg=SURFACE).pack(side="left", padx=(px(10), 0))
        # trace_add("write"): call on_headline_edit after every change of the text, so the
        # headline in the main window updates while the user types. (*a swallows the three
        # arguments tkinter passes, which are not needed.)
        self.headline_var.trace_add("write", lambda *a: self.on_headline_edit())

        # ----- Gameplay tab: the cards of every gamemode, under its name -----
        self.mode_widgets = {}
        mode_cards = []
        for mode in self.modes.values():
            mode_cards.append(tk.Label(pages["gameplay"], text=mode.name, bg=BG, fg=HEAD_COLOR,
                                       font=font(15, True), anchor="w"))
            mode_cards += [self.mode_card(pages["gameplay"], mode, **c) for c in mode.setting_cards()]
        mode_cards.append(tk.Label(pages["gameplay"], text="Every Gamemode", bg=BG, fg=HEAD_COLOR,
                                   font=font(15, True), anchor="w"))
        self.update_mode_cards()

        # ----- Appearance tab: Animations card -----
        card_an = tk.Frame(pages["appearance"], bg=SURFACE, highlightbackground=BORDER, highlightthickness=1)
        inner_an = tk.Frame(card_an, bg=SURFACE)
        inner_an.pack(fill="x", padx=px(18), pady=px(16))
        tk.Label(inner_an, text="Animations", bg=SURFACE, fg=TEXT, font=font(13, True)).pack(anchor="w")
        tk.Label(inner_an, text="What the big portrait shows after a roll or a click on a card (a quick "
                                "version), when a character is completed, after Lost!, and when a "
                                "checkpoint is reached. Progress Lost: what the orange ticks on the "
                                "cards do when a loss takes you back to the checkpoint.",
                 bg=SURFACE, fg=MUTED, font=font(11), justify="left",
                 wraplength=px(440)).pack(anchor="w", pady=(px(2), px(10)))
        row_an = tk.Frame(inner_an, bg=SURFACE)
        row_an.pack(fill="x")
        # The preview on the right: a small portrait that plays the animation just chosen.
        self.anim_preview = tk.Canvas(row_an, width=px(190), height=px(170), bg=SURFACE,
                                      highlightthickness=0, bd=0)
        self.anim_preview.pack(side="right", padx=(px(12), 0))
        self.anim_player = Player(self.anim_preview)
        left_an = tk.Frame(row_an, bg=SURFACE)
        left_an.pack(side="left", fill="x", expand=True)
        self.anim_buttons = {}
        for moment, label in (("select", "Character Selected"), ("complete", "Character Completed"),
                              ("lost", "Match Lost"), ("checkpoint", "Checkpoint Reached"),
                              ("progress", "Progress Lost")):
            tk.Label(left_an, text=label, bg=SURFACE, fg=TEXT, font=font(12)).pack(
                anchor="w", pady=(0 if moment == "select" else px(12), px(4)))
            line = tk.Frame(left_an, bg=SURFACE)
            line.pack(fill="x")
            RoundButton(line, "Play", lambda m=moment: self.preview_animation(m), "neutral", width=px(70),
                        height=px(40), size=11, canvas_bg=SURFACE).pack(side="right", padx=(px(8), 0))
            btn = RoundButton(line, "", lambda m=moment: self.open_animation_menu(m), "neutral",
                              height=px(40), size=12, canvas_bg=SURFACE)
            btn.pack(side="left", fill="x", expand=True)
            self.anim_buttons[moment] = btn
        self.update_animation_card()

        # ----- Appearance tab: Window size card -----
        card2 = tk.Frame(pages["appearance"], bg=SURFACE, highlightbackground=BORDER, highlightthickness=1)
        inner2 = tk.Frame(card2, bg=SURFACE)
        inner2.pack(fill="x", padx=px(18), pady=px(16))
        tk.Label(inner2, text="Window Size", bg=SURFACE, fg=TEXT, font=font(13, True)).pack(anchor="w")
        tk.Label(inner2, text="Pick a preset, or just drag the window to any size: the app "
                              "remembers the size and position you leave it at.",
                 bg=SURFACE, fg=MUTED, font=font(11), justify="left",
                 wraplength=px(440)).pack(anchor="w", pady=(px(2), px(10)))
        choices = tk.Frame(inner2, bg=SURFACE)
        choices.pack(fill="x")
        choices.columnconfigure(0, weight=1, uniform="s")
        choices.columnconfigure(1, weight=1, uniform="s")
        self.size_buttons = {}
        # `lambda k=key:` stores the current key in the button. A plain `lambda:` would use
        # the value of `key` at click time, which would be the last one for every button.
        # The button of the current size is highlighted ("primary").
        for i, (key, label) in enumerate(WINDOW_SIZES):
            btn = RoundButton(choices, label, lambda k=key: self.set_window_size(k),
                              "primary" if key == self.current_preset() else "neutral",
                              height=px(40), size=11, canvas_bg=SURFACE)
            btn.grid(row=i // 2, column=i % 2, sticky="ew", pady=px(4),
                     padx=(0, px(5)) if i % 2 == 0 else (px(5), 0))
            self.size_buttons[key] = btn

        # ----- Appearance tab: Window Frame card (custom borderless or standard) -----
        card_f = tk.Frame(pages["appearance"], bg=SURFACE, highlightbackground=BORDER, highlightthickness=1)
        inner_f = tk.Frame(card_f, bg=SURFACE)
        inner_f.pack(fill="x", padx=px(18), pady=px(16))
        tk.Label(inner_f, text="Window Frame", bg=SURFACE, fg=TEXT,
                 font=font(13, True)).pack(anchor="w")
        tk.Label(inner_f, text="Custom: a clean window without the standard Windows border, with "
                               "its own minimize, maximize and close buttons. Standard: the normal "
                               "Windows title bar. Takes effect after restarting the app.",
                 bg=SURFACE, fg=MUTED, font=font(11), justify="left",
                 wraplength=px(440)).pack(anchor="w", pady=(px(2), px(10)))
        frame_row = tk.Frame(inner_f, bg=SURFACE)
        frame_row.pack(fill="x")
        frame_row.columnconfigure(0, weight=1, uniform="f")
        frame_row.columnconfigure(1, weight=1, uniform="f")
        self.frame_buttons = {}
        for i, (flag, label) in enumerate(((True, "Custom"), (False, "Standard"))):
            btn = RoundButton(frame_row, label, lambda f=flag: self.set_frame_mode(f),
                              "primary" if flag == self.frame_pref else "neutral",
                              height=px(40), size=11, canvas_bg=SURFACE)
            btn.grid(row=0, column=i, sticky="ew",
                     padx=(0, px(5)) if i == 0 else (px(5), 0))
            self.frame_buttons[flag] = btn
        # set_frame_mode (window.py) writes "Restart the app ..." here when needed, and shows
        # the Restart Now button next to it.
        self.frame_note, self.frame_restart = self.restart_row(inner_f)
        self.update_restart_notes()

        # ----- Appearance tab: Font card -----
        card_font = tk.Frame(pages["appearance"], bg=SURFACE, highlightbackground=BORDER,
                             highlightthickness=1)
        inner_font = tk.Frame(card_font, bg=SURFACE)
        inner_font.pack(fill="x", padx=px(18), pady=px(16))
        tk.Label(inner_font, text="Font", bg=SURFACE, fg=TEXT, font=font(13, True)).pack(anchor="w")
        tk.Label(inner_font, text="The font of all text in the app. Roboto comes with the app; the "
                                  "others are Windows fonts and are only listed when installed. "
                                  "Takes effect after restarting the app.",
                 bg=SURFACE, fg=MUTED, font=font(11), justify="left",
                 wraplength=px(440)).pack(anchor="w", pady=(px(2), px(10)))
        font_row = tk.Frame(inner_font, bg=SURFACE)
        font_row.pack(fill="x")
        self.font_buttons = {}
        families = self.font_choices()
        for c in range(3):                               # three equal columns
            font_row.columnconfigure(c, weight=1, uniform="font")
        for i, fam in enumerate(families):
            btn = RoundButton(font_row, fam, lambda f=fam: self.set_font_family(f),
                              "neutral", height=px(40), size=11, canvas_bg=SURFACE)
            btn.grid(row=i // 3, column=i % 3, sticky="ew", padx=px(3), pady=px(3))
            self.font_buttons[fam] = btn
        bold_row = tk.Frame(inner_font, bg=SURFACE)
        bold_row.pack(fill="x", pady=(px(10), 0))
        tk.Label(bold_row, text="Bold Text Everywhere", bg=SURFACE, fg=TEXT,
                 font=font(12)).pack(side="left")
        self.font_bold_toggle = RoundButton(bold_row, "", lambda: self.set_font_bold(not self.font_bold),
                                            "neutral", width=px(90), height=px(36), size=11,
                                            canvas_bg=SURFACE)
        self.font_bold_toggle.pack(side="right")
        # A sample text drawn in the chosen font, so the choice can be seen before restarting.
        preview_box = tk.Frame(inner_font, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        preview_box.pack(fill="x", pady=(px(10), 0))
        self.font_preview = tk.Label(preview_box, text="The Trapper  \u00b7  7 / 24 completed",
                                     bg=CARD, fg=TEXT, anchor="w")
        self.font_preview.pack(fill="x", padx=px(12), pady=px(10))
        self.font_note, self.font_restart = self.restart_row(inner_font)
        self.update_font_card()

        # ----- Appearance tab: App icon card -----
        card3 = tk.Frame(pages["appearance"], bg=SURFACE, highlightbackground=BORDER, highlightthickness=1)
        inner3 = tk.Frame(card3, bg=SURFACE)
        inner3.pack(fill="x", padx=px(18), pady=px(16))
        top3 = tk.Frame(inner3, bg=SURFACE)
        top3.pack(fill="x")
        tk.Label(top3, text="App Icon", bg=SURFACE, fg=TEXT, font=font(13, True)).pack(side="left")
        self.icon_name_label = tk.Label(top3, bg=SURFACE, fg=MUTED, font=font(11))
        self.icon_name_label.pack(side="right")
        tk.Label(inner3, text="Shown in the title bar and the taskbar. Pick a style or use your "
                              "own image.", bg=SURFACE, fg=MUTED, font=font(11), justify="left",
                 wraplength=px(440)).pack(anchor="w", pady=(px(2), px(10)))
        # Filled with one small picture per icon style by update_icon_row.
        self.icon_row = tk.Frame(inner3, bg=SURFACE)
        self.icon_row.pack(fill="x")
        btns3 = tk.Frame(inner3, bg=SURFACE)
        btns3.pack(fill="x", pady=(px(12), 0))
        RoundButton(btns3, "Choose Image\u2026", self.choose_icon_image, "primary", width=px(160),
                    height=px(36), size=11, canvas_bg=SURFACE).pack(side="left")
        RoundButton(btns3, "Default", lambda: self.set_icon(DEFAULT_ICON), "neutral",
                    width=px(100), height=px(36), size=11,
                    canvas_bg=SURFACE).pack(side="left", padx=(px(8), 0))
        tk.Label(inner3, text="The icon of the .exe file itself is set when you build it: put your "
                              "own app_icon.ico next to build_exe.bat.", bg=SURFACE, fg=DIM,
                 font=font(10), justify="left", wraplength=px(440)).pack(anchor="w",
                                                                         pady=(px(10), 0))
        self.update_icon_row()

        # ----- Data tab: Backup & Restore card (the dialogs are in state.py) -----
        card_b = tk.Frame(pages["data"], bg=SURFACE, highlightbackground=BORDER, highlightthickness=1)
        inner_b = tk.Frame(card_b, bg=SURFACE)
        inner_b.pack(fill="x", padx=px(18), pady=px(16))
        tk.Label(inner_b, text="Backup & Restore", bg=SURFACE, fg=TEXT,
                 font=font(13, True)).pack(anchor="w")
        tk.Label(inner_b, text="Save your progress, lists, excluded characters and all settings "
                               "into one file \u2013 handy before a big change or when you move to "
                               "another PC. Restoring replaces what is in the app now. The images "
                               "themselves are not in the file, only where they are.",
                 bg=SURFACE, fg=MUTED, font=font(11), justify="left",
                 wraplength=px(440)).pack(anchor="w", pady=(px(2), px(10)))
        row_b = tk.Frame(inner_b, bg=SURFACE)
        row_b.pack(fill="x")
        RoundButton(row_b, "Save Backup\u2026", self.backup_dialog, "primary", width=px(170),
                    height=px(40), size=12, canvas_bg=SURFACE).pack(side="left")
        RoundButton(row_b, "Restore Backup\u2026", self.restore_dialog, "neutral", width=px(170),
                    height=px(40), size=12, canvas_bg=SURFACE).pack(side="left", padx=(px(10), 0))
        tk.Label(inner_b, text="The app also keeps its own safety copy (state.json.bak) and uses "
                               "it by itself if the settings file is ever damaged.",
                 bg=SURFACE, fg=DIM, font=font(10), justify="left",
                 wraplength=px(440)).pack(anchor="w", pady=(px(10), 0))

        # ----- Data tab: Problem Log card (the texts and buttons are updated in state.py) -----
        card_log = tk.Frame(pages["data"], bg=SURFACE, highlightbackground=BORDER, highlightthickness=1)
        inner_log = tk.Frame(card_log, bg=SURFACE)
        inner_log.pack(fill="x", padx=px(18), pady=px(16))
        tk.Label(inner_log, text="Problem Log", bg=SURFACE, fg=TEXT,
                 font=font(13, True)).pack(anchor="w")
        tk.Label(inner_log, text="If something goes wrong the app writes it down here instead of "
                                 "failing silently. Open the log and send it on if a problem keeps "
                                 "coming back.", bg=SURFACE, fg=MUTED, font=font(11),
                 justify="left", wraplength=px(440)).pack(anchor="w", pady=(px(2), px(8)))
        self.log_label = tk.Label(inner_log, text="", bg=SURFACE, fg=MUTED, font=font(11),
                                  justify="left", wraplength=px(440))
        self.log_label.pack(anchor="w", pady=(0, px(10)))
        # Which Python, Tk and Pillow run the app: worth sending along with a problem report,
        # because some things (e.g. how the mouse wheel reaches the app) differ between versions.
        tk.Label(inner_log, text=self.version_text(), bg=SURFACE, fg=DIM, font=font(10),
                 justify="left").pack(anchor="w", pady=(0, px(10)))
        row_log = tk.Frame(inner_log, bg=SURFACE)
        row_log.pack(fill="x")
        open_btn = RoundButton(row_log, "Open Log", self.open_log, "neutral", width=px(140),
                               height=px(38), size=11, canvas_bg=SURFACE)
        open_btn.pack(side="left")
        clear_btn = RoundButton(row_log, "Clear Log", self.clear_log, "danger", width=px(140),
                                height=px(38), size=11, canvas_bg=SURFACE)
        clear_btn.pack(side="left", padx=(px(10), 0))
        self.log_buttons = (open_btn, clear_btn)
        self.update_log_card()

        # ----- Statistics tab: Match History card (the window itself is in history.py) -----
        card_hist = tk.Frame(pages["history"], bg=SURFACE, highlightbackground=BORDER,
                             highlightthickness=1)
        inner_hist = tk.Frame(card_hist, bg=SURFACE)
        inner_hist.pack(fill="x", padx=px(18), pady=px(16))
        top_hist = tk.Frame(inner_hist, bg=SURFACE)
        top_hist.pack(fill="x")
        tk.Label(top_hist, text="Match History", bg=SURFACE, fg=TEXT, font=font(13, True)).pack(side="left")
        self.history_toggle = RoundButton(top_hist, "", lambda: self.set_history_enabled(not self.history_enabled),
                                          "neutral", width=px(84), height=px(34), size=11,
                                          canvas_bg=SURFACE)
        self.history_toggle.pack(side="right")
        tk.Label(inner_hist, text="Records every Won! and Lost! with its character, also while "
                                  "Lives and Completion Progress are off, together with the finished "
                                  "runs. Each list keeps its own. The Statistics button next to "
                                  "Excluded shows wins, losses, win rates and streaks.",
                 bg=SURFACE, fg=MUTED, font=font(11), justify="left",
                 wraplength=px(440)).pack(anchor="w", pady=(px(2), px(10)))
        roll_row = tk.Frame(inner_hist, bg=SURFACE)
        roll_row.pack(fill="x")
        roll_text = tk.Frame(roll_row, bg=SURFACE)
        roll_text.pack(side="left", fill="x", expand=True)
        tk.Label(roll_text, text="Rolling History", bg=SURFACE, fg=TEXT, font=font(12)).pack(anchor="w")
        tk.Label(roll_text, text="Also record every character a roll lands on.", bg=SURFACE,
                 fg=MUTED, font=font(10)).pack(anchor="w")
        self.roll_history_toggle = RoundButton(roll_row, "", lambda: self.set_roll_history(not self.roll_history),
                                               "neutral", width=px(84), height=px(34), size=11,
                                               canvas_bg=SURFACE)
        self.roll_history_toggle.pack(side="right")
        RoundButton(inner_hist, "Open Statistics", self.open_history_from_settings, "neutral",
                    width=px(150), height=px(38), size=11,
                    canvas_bg=SURFACE).pack(anchor="w", pady=(px(14), 0))
        self.update_history_card()

        # ----- Characters tab: Characters without an image -----
        card_m = tk.Frame(pages["characters"], bg=SURFACE, highlightbackground=BORDER,
                          highlightthickness=1)
        inner_m = tk.Frame(card_m, bg=SURFACE)
        inner_m.pack(fill="x", padx=px(18), pady=px(16))
        top_m = tk.Frame(inner_m, bg=SURFACE)
        top_m.pack(fill="x")
        tk.Label(top_m, text="Characters without an Image", bg=SURFACE, fg=TEXT,
                 font=font(13, True)).pack(side="left")
        tk.Label(inner_m, text="A character whose image file is gone keeps its progress and shows "
                               "a placeholder. Exclude them automatically to keep them out of play "
                               "until the image is back. A renamed image can be linked to its "
                               "character in the Unmatched Characters window.",
                 bg=SURFACE, fg=MUTED, font=font(11), justify="left",
                 wraplength=px(440)).pack(anchor="w", pady=(px(2), px(10)))
        auto_row = tk.Frame(inner_m, bg=SURFACE)
        auto_row.pack(fill="x")
        tk.Label(auto_row, text="Exclude Them Automatically", bg=SURFACE, fg=TEXT,
                 font=font(12)).pack(side="left")
        self.auto_exclude_toggle = RoundButton(
            auto_row, "", lambda: self.set_auto_exclude(not self.auto_exclude_missing),
            "neutral", width=px(84), height=px(34), size=11, canvas_bg=SURFACE)
        self.auto_exclude_toggle.pack(side="right")
        open_row = tk.Frame(inner_m, bg=SURFACE)
        open_row.pack(fill="x", pady=(px(12), 0))
        RoundButton(open_row, "Unmatched Characters", self.open_unmatched_from_settings, "neutral",
                    width=px(200), height=px(38), size=11, canvas_bg=SURFACE).pack(side="left")
        self.missing_info = tk.Label(open_row, text="", bg=SURFACE, fg=GOLD, font=font(11))
        self.missing_info.pack(side="left", padx=(px(12), 0))
        self.update_missing_card()

        # ----- Characters tab: Numbers on Cards -----
        card_n = tk.Frame(pages["characters"], bg=SURFACE, highlightbackground=BORDER, highlightthickness=1)
        inner_n = tk.Frame(card_n, bg=SURFACE)
        inner_n.pack(fill="x", padx=px(18), pady=px(16))
        top_n = tk.Frame(inner_n, bg=SURFACE)
        top_n.pack(fill="x")
        tk.Label(top_n, text="File Numbers on Cards", bg=SURFACE, fg=TEXT, font=font(13, True)).pack(side="left")
        self.numbers_toggle = RoundButton(top_n, "", lambda: self.set_file_numbers(not self.file_numbers),
                                          "neutral", width=px(84), height=px(34), size=11, canvas_bg=SURFACE)
        self.numbers_toggle.pack(side="right")
        tk.Label(inner_n, text="Every character card shows its place in the grid in the lower left corner (1., "
                               "2., 3. ...); it changes when you sort the grid. Turn this on to show the number of "
                               "the image file as well, for example 01, in the lower right corner. (Also in "
                               "the three-dots menu above the grid.)",
                 bg=SURFACE, fg=MUTED, font=font(11), justify="left",
                 wraplength=px(440)).pack(anchor="w", pady=(px(2), px(14)))
        zero_n = tk.Frame(inner_n, bg=SURFACE)
        zero_n.pack(fill="x")
        self.zeroes_label = tk.Label(zero_n, text="Skip Input Zeroes", bg=SURFACE, fg=TEXT, font=font(12))
        self.zeroes_label.pack(side="left")
        self.zeroes_toggle = RoundButton(zero_n, "", lambda: self.set_skip_zeroes(not self.skip_zeroes),
                                         "neutral", width=px(84), height=px(34), size=11, canvas_bg=SURFACE)
        self.zeroes_toggle.pack(side="right")
        tk.Label(inner_n, text="Leaves out the zeroes in front of the file number: 01 and 0001 are both shown "
                               "as 1. The files keep their names.",
                 bg=SURFACE, fg=MUTED, font=font(11), justify="left",
                 wraplength=px(440)).pack(anchor="w", pady=(px(2), 0))
        self.update_numbers_card()

        # ----- Appearance tab: Location Tags -----
        card_t = tk.Frame(pages["appearance"], bg=SURFACE, highlightbackground=BORDER,
                          highlightthickness=1)
        inner_t = tk.Frame(card_t, bg=SURFACE)
        inner_t.pack(fill="x", padx=px(18), pady=px(16))
        tk.Label(inner_t, text="Location Tags", bg=SURFACE, fg=TEXT,
                 font=font(13, True)).pack(anchor="w")
        tk.Label(inner_t, text="A small tag with the resource location's name under the name of a "
                               "character card, also added to the name in lists and the Statistics.",
                 bg=SURFACE, fg=MUTED, font=font(11), justify="left",
                 wraplength=px(440)).pack(anchor="w", pady=(px(2), px(10)))
        # "Numbers for Same-Name Characters": the file's number ("Killers #03") when two
        # characters with one name would otherwise get the same tag (same location).
        for label, attr, setter in (("Tags for the Same Name in Two Locations", "tags_doublets",
                                     self.set_tags_doublets),
                                    ("Numbers for Same-Name Characters", "tags_numbers",
                                     self.set_tags_numbers),
                                    ("Tags for All Characters", "tags_always", self.set_tags_always)):
            row = tk.Frame(inner_t, bg=SURFACE)
            row.pack(fill="x", pady=(0, px(6)))
            tk.Label(row, text=label, bg=SURFACE, fg=TEXT, font=font(12)).pack(side="left")
            btn = RoundButton(row, "", lambda a=attr, f=setter: f(not getattr(self, a)), "neutral",
                              width=px(84), height=px(34), size=11, canvas_bg=SURFACE)
            btn.pack(side="right")
            setattr(self, attr + "_toggle", btn)
        self.update_tags_card()

        # ----- About tab -----
        # This card is centred in the window, its text too (see fit_centred_page).
        card_a = tk.Frame(pages["about"], bg=SURFACE, highlightbackground=BORDER,
                          highlightthickness=1)
        inner_a = tk.Frame(card_a, bg=SURFACE)
        inner_a.pack(fill="x", padx=px(34), pady=px(26))
        tk.Label(inner_a, text="Fog Roulette", bg=SURFACE, fg=HEAD_COLOR,
                 font=font(24, True)).pack()
        tk.Label(inner_a, text=f"Version {VERSION}", bg=SURFACE, fg=TEXT,
                 font=font(13, True)).pack(pady=(px(4), 0))
        tk.Label(inner_a, text=CREDITS[:1].upper() + CREDITS[1:], bg=SURFACE, fg=MUTED,
                 font=font(12)).pack(pady=(px(12), 0))
        tk.Label(inner_a, text=LICENSE_TEXT, bg=SURFACE, fg=MUTED,
                 font=font(11)).pack(pady=(px(2), 0))
        tk.Label(inner_a, text="Picks a random character for your next game and keeps track of "
                               "your progress, lives and history.",
                 bg=SURFACE, fg=MUTED, font=font(11), justify="center",
                 wraplength=px(340)).pack(pady=(px(12), 0))
        tk.Label(inner_a, text=self.version_text(), bg=SURFACE, fg=DIM,
                 font=font(10)).pack(pady=(px(16), 0))

        # ----- Footer, keys and putting the cards on their pages -----
        RoundButton(footer, "Close", win.destroy, "neutral", width=px(110), height=px(40),
                    size=12).pack(side="right")
        win.bind("<Escape>", lambda e: win.destroy())
        # A <Destroy> binding on a window also fires for every widget inside it as it is
        # destroyed. `e.widget is win` makes sure the cleanup runs only once, for the window.
        win.bind("<Destroy>", lambda e: e.widget is win and self.forget_settings_widgets())

        # Which cards go on which tab, top to bottom. To move a card, change it here.
        layout = {"characters": [card, card_n, card_m, card_l], "gameplay": mode_cards + [card_u], "sound": [card_s] + group_cards, "history": [card_hist],
                  "appearance": [card_h, card_an, card_font, card_t, card2, card_f, card3], "data": [card_b, card_log],
                  "about": [card_a]}
        for key, cards in layout.items():
            for i, c in enumerate(cards):
                if key in CENTRED_TABS:
                    c.pack(expand=True)                   # in the middle of its page
                else:
                    c.pack(fill="x", pady=(0 if i == 0 else px(14), 0))   # 14 px gap between cards
        self.settings_pages = pages
        self.tab_buttons = {}
        # The tab buttons share the header width equally (same "uniform" group).
        for col, (key, label) in enumerate(SETTINGS_TABS):
            tab_row.columnconfigure(col, weight=1, uniform="tab")
            # width=80 is only the smallest size: the buttons stretch to fill the header, so
            # the tabs never make the window wider than its pages.
            btn = RoundButton(tab_row, label, lambda k=key: self.show_settings_tab(k), "neutral",
                              width=px(80), height=px(38), size=11)
            btn.grid(row=0, column=col, sticky="ew",
                     padx=(0 if col == 0 else px(4), 0 if col == len(SETTINGS_TABS) - 1 else px(4)))
            self.tab_buttons[key] = btn
        self.update_settings_info()

        # One size for every tab (the window does not jump when switching): as wide as the widest
        # page and as tall as the second tallest, so only the longest page scrolls a little and the
        # window stays compact; never taller than the monitor the app is on.
        # update_idletasks lets tkinter finish the layout now, so the sizes asked for below
        # (winfo_reqwidth / winfo_reqheight = the size a widget would like to have) are known.
        # The pages that are not packed still report their wanted size.
        win.update_idletasks()
        # + 2 * px(26) and + 2 * px(18): the padding of `body` on both sides.
        need_w = max(p.winfo_reqwidth() for p in pages.values()) + 2 * px(26)
        heights = sorted((p.winfo_reqheight() for p in pages.values()), reverse=True)
        # heights[1] is the second tallest; min(...) only guards against a single page.
        need_h = heights[min(1, len(heights) - 1)] + 2 * px(18)
        tallest = heights[0] + 2 * px(18)
        # Height of everything around the scrolling page: header and footer, plus their
        # padding (20 + 14 above and below the header, 12 + 18 around the footer), the two
        # 1 px lines (2), and 34 for the title bar: the custom one (TitleBar.HEIGHT in
        # widgets.py) or, with the standard frame, the Windows title bar, which takes about
        # the same room on the screen.
        chrome = top.winfo_reqheight() + footer.winfo_reqheight() + px(20 + 14 + 12 + 18 + 2 + 34)
        # work_area() (window.py) is the monitor without the taskbar; [3] is its height.
        # 60 px stay free above and below; the page is never shorter than 240 px.
        avail = max(self.work_area()[3] - px(60) - chrome, px(240))
        canvas.configure(width=need_w, height=min(need_h, avail))
        canvas.pack(side="left", fill="both", expand=True)
        self.settings_sb = settings_sb
        # When any page needs a scrollbar, its room is kept on every page (an empty strip where
        # it is not needed), so the window keeps exactly the same width on all tabs.
        # (The strip is a plain empty frame as wide as the scrollbar; update_settings_scroll
        # swaps it with the scrollbar.)
        self.settings_sb_room = None
        if tallest > min(need_h, avail):
            self.settings_sb_room = tk.Frame(middle, bg=BG, width=settings_sb.winfo_reqwidth())
        # <Configure> fires whenever the holder changes size, e.g. when a card gets more rows
        # after a location or list is added: then the scroll area is updated.
        holder.bind("<Configure>", lambda e: self.update_settings_scroll())
        self.show_settings_tab("characters" if focus == "lists" else self.settings_tab)

        # Dark Windows title bar (standard frame), centre it on the main window (dialogs.py),
        # and make it modal (dialogs.py: grab_set, so the main window cannot be clicked).
        # Unlike ask(), make_modal does not wait: open_settings returns while it stays open.
        self.enable_dark_titlebar(win)
        self.center_window(win)
        if focus == "lists":
            self.scroll_settings_to_lists()
        self.make_modal(win)

    # App icon
    def icon_source(self):
        """The icon as a 256 x 256 RGBA image (a Pillow image, not yet a PhotoImage).

        RGBA = red, green, blue plus alpha (transparency). Either the user's own image
        (custom_icon.png) or one of the drawn presets from graphics.py. Used by apply_icon
        and by the small icon in the custom title bars (window.py).
        """
        if self.icon_choice == "custom":
            try:
                with Image.open(CUSTOM_ICON) as im:
                    return im.convert("RGBA")
            except Exception:
                # The file is missing or broken: quietly fall back to the default style.
                self.icon_choice = DEFAULT_ICON
        return app_icon_image(self.icon_choice)

    def apply_icon(self):
        """Puts the chosen icon on all windows of the app and on the taskbar.

        Called at start-up (app.py), after a restore (state.py) and by set_icon. On Windows
        it also writes app_icon.ico into the app folder and uses that.
        """
        base = self.icon_source()
        # Several sizes, so Windows can pick a sharp one for each place (title bar, taskbar,
        # Alt+Tab ...). They are kept in self.icon_refs: tkinter would lose a PhotoImage that
        # Python no longer references, and the icon would turn blank. LANCZOS is a
        # high-quality filter for shrinking pictures.
        self.icon_refs = [ImageTk.PhotoImage(base.resize((s, s), Image.LANCZOS))
                          for s in (256, 128, 64, 48, 32, 16)]
        try:
            # True = also the default for every window opened later.
            self.iconphoto(True, *self.icon_refs)            # all windows of the app
        except tk.TclError:
            pass
        self.refresh_bar_icons()
        if sys.platform == "win32":                          # the Windows taskbar prefers an .ico
            try:
                os.makedirs(APP_DIR, exist_ok=True)
                # An .ico file can hold several sizes in one file (ICON_SIZES, 16 to 256 px).
                base.save(APP_ICO, format="ICO", sizes=ICON_SIZES)
                # default=...: used for every window of the app, also later ones.
                self.iconbitmap(default=APP_ICO)
            except Exception:
                # Only cosmetic: the iconphoto icon above is still there.
                pass

    def set_icon(self, key):
        """Switches to the icon key (a preset key from graphics.ICON_PRESETS, or "custom").

        Called by a click on an icon tile, the Default button and choose_icon_image.
        Applies it at once, saves the state and updates the tiles in Settings.
        """
        self.icon_choice = key
        self.apply_icon()
        self.save_state()
        self.update_icon_row()

    def choose_icon_image(self):
        """The "Choose Image..." button: lets the user pick a picture for the app icon.

        The picture is made square (transparent edges where needed), at most 256 x 256,
        saved as custom_icon.png in the app folder, and then used (set_icon("custom")).
        """
        parent = self.settings_win or self
        # native_dialog_open tells on_main_focus (dialogs.py) to leave the focus alone while
        # the Windows file chooser is open.
        self.native_dialog_open = True
        try:
            path = filedialog.askopenfilename(
                parent=parent, title="Choose an Image for the App Icon",
                filetypes=[("Images", "*.png *.jpg *.jpeg *.gif *.bmp *.webp *.ico"),
                           ("All Files", "*.*")])
        finally:
            self.native_dialog_open = False
            # The file chooser takes the focus and the grab away from the Settings window.
            # reclaim_modal (dialogs.py) gives them back: once now, and once more 150 ms
            # later in case Windows moves the focus again right after the chooser closes.
            self.reclaim_modal(parent)
            self.after(150, lambda: self.reclaim_modal(parent))
        if not path:          # the user cancelled
            return
        try:
            # contain: shrinks the picture to fit inside 256 x 256 without changing its shape.
            with Image.open(path) as im:
                im = ImageOps.contain(im.convert("RGBA"), (256, 256), Image.LANCZOS)
            base = Image.new("RGBA", (256, 256), (0, 0, 0, 0))   # square, transparent padding
            base.alpha_composite(im, ((256 - im.width) // 2, (256 - im.height) // 2))
            os.makedirs(APP_DIR, exist_ok=True)
            base.save(CUSTOM_ICON)
        except Exception as err:
            # Any problem (not a picture, damaged file, no write access...) is shown to the
            # user with the error text; the current icon stays.
            self.ask("Could Not Use That Image", str(err))
            return
        self.set_icon("custom")

    def update_icon_row(self):
        """Rebuilds the row of small icon pictures in Settings (one per style, plus the
        user's own image if there is one). The chosen one gets a cyan border.

        Called when Settings opens and after every icon change. Does nothing when the
        Settings window has not been opened yet (icon_row is None) or was closed.
        """
        row = self.icon_row
        if row is None:
            return
        try:
            for child in row.winfo_children():
                child.destroy()
        except tk.TclError:
            # The Settings window was closed: its widgets no longer exist.
            return
        # The small pictures must be kept here, or tkinter shows them blank (see the top).
        self.icon_tile_refs = []
        # ICON_PRESETS rows are (key, name, colour 1, colour 2); only key and name are used.
        options = [(k, n) for k, n, _, _ in ICON_PRESETS]
        if os.path.exists(CUSTOM_ICON):
            options.append(("custom", "Custom Image"))
        names = dict(options)
        for key, _ in options:
            try:
                if key == "custom":
                    with Image.open(CUSTOM_ICON) as im:
                        src = im.convert("RGBA")
                else:
                    src = app_icon_image(key)
            except Exception:
                # A broken custom image is simply left out of the row.
                continue
            photo = ImageTk.PhotoImage(src.resize((px(44), px(44)), Image.LANCZOS))
            self.icon_tile_refs.append(photo)
            tile = tk.Label(row, image=photo, bg=SURFACE, bd=0, cursor="hand2",
                            highlightthickness=px(2),
                            highlightbackground=ACCENT2 if key == self.icon_choice else SURFACE)
            tile.pack(side="left", padx=(0, px(8)))
            # k=key stores this tile's key (see the note at the window size buttons).
            tile.bind("<Button-1>", lambda e, k=key: self.set_icon(k))
        if self.icon_name_label is not None:
            self.icon_name_label.config(text=names.get(self.icon_choice, ""))

    # Sound settings
    def update_sound_toggle(self):
        """Updates the On/Off button of the Sound Effects card. It is greyed out when sound
        is not available (not on Windows)."""
        btn = self.sound_toggle
        if btn is None:
            return
        try:
            btn.set_text("On" if self.sound.enabled else "Off")
            btn.set_kind("primary" if self.sound.enabled else "neutral")
            btn.set_enabled(self.sound.available)
        except tk.TclError:
            pass

    def toggle_sound(self):
        """The main On/Off button for sound. Saves the state and plays a sound, which is only
        heard when sound was just switched on."""
        self.sound.enabled = not self.sound.enabled
        self.update_sound_toggle()
        self.update_sound_groups()
        self.save_state()
        if self.sound.enabled:
            self.sound.play("roll_result", preview=True)

    # ---------- The sound groups (Sound tab) ----------
    def sound_group_card(self, page, group, title):
        """Builds the card of one sound group: its title with an On/Off switch, its volume
        (a share of the main volume) and one row per sound of the group, each with a play
        button and its own On/Off switch. Returns the card (open_settings places it)."""
        card = tk.Frame(page, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1)
        inner = tk.Frame(card, bg=SURFACE)
        inner.pack(fill="x", padx=px(18), pady=px(14))
        top = tk.Frame(inner, bg=SURFACE)
        top.pack(fill="x")
        tk.Label(top, text=title, bg=SURFACE, fg=TEXT, font=font(13, True)).pack(side="left")
        toggle = RoundButton(top, "", lambda: self.set_sound_group(group, not self.sound.group_on[group]),
                             "neutral", width=px(84), height=px(34), size=11, canvas_bg=SURFACE)
        toggle.pack(side="right")
        vol = tk.Frame(inner, bg=SURFACE)
        vol.pack(fill="x", pady=(px(6), px(4)))
        tk.Label(vol, text="Volume", bg=SURFACE, fg=TEXT, font=font(12)).pack(side="left")
        label = tk.Label(vol, text=f"{self.sound.group_volume[group]}%", width=5, anchor="e",
                         bg=SURFACE, fg=MUTED, font=font(12))
        label.pack(side="right")
        slider = Slider(vol, self.sound.group_volume[group],
                        command=lambda v: self.on_group_volume(group, v),
                        on_release=lambda v: self.on_group_volume_release(group), canvas_bg=SURFACE)
        slider.pack(side="left", fill="x", expand=True, padx=px(10))
        events = {}
        for event, (g, name, _kind) in SOUND_EVENTS.items():
            if g != group:
                continue
            row = tk.Frame(inner, bg=SURFACE)
            row.pack(fill="x", pady=px(2))
            names = tk.Frame(row, bg=SURFACE)
            names.pack(side="left", fill="x", expand=True)
            tk.Label(names, text=name, bg=SURFACE, fg=TEXT, font=font(11), anchor="w").pack(fill="x")
            # Where the sound comes from, when it is not the app's own (update_sound_groups).
            origin = tk.Label(names, text="", bg=SURFACE, fg=GOLD, font=font(9), anchor="w")
            btn = RoundButton(row, "", lambda e=event: self.toggle_sound_event(e), "neutral",
                              width=px(70), height=px(30), size=10, canvas_bg=SURFACE)
            btn.pack(side="right")
            RoundButton(row, "\u25b6", lambda e=event: self.preview_sound(e), "neutral",
                        width=px(40), height=px(30), size=10,
                        canvas_bg=SURFACE).pack(side="right", padx=(0, px(6)))
            file_btn = RoundButton(row, "File\u2026", None, "neutral", width=px(66), height=px(30),
                                   size=10, canvas_bg=SURFACE)
            file_btn.command = lambda e=event, b=file_btn: self.open_sound_file_menu(e, b)
            file_btn.pack(side="right", padx=(0, px(6)))
            events[event] = (btn, origin)
        self.sound_group_widgets[group] = {"toggle": toggle, "label": label, "slider": slider,
                                           "events": events}
        return card

    def sound_files_card(self, page):
        """The card "Additional Sound Files" at the bottom of the Sound tab: the facts to
        remember about using your own WAV files (formats, where they are kept, how to make
        one part of the app for good). Returns the card."""
        card = tk.Frame(page, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1)
        inner = tk.Frame(card, bg=SURFACE)
        inner.pack(fill="x", padx=px(18), pady=px(16))
        tk.Label(inner, text="Additional Sound Files", bg=SURFACE, fg=TEXT,
                 font=font(13, True)).pack(anchor="w", pady=(0, px(6)))
        sections = [
            ("Trying a Sound", [
                "\u201cFile\u2026\u201d next to a sound \u2192 \u201cChoose WAV File\u2026\u201d. "
                "It plays once right away; the row then says \u201cYour file: \u2026\u201d.",
                "\u201cFile\u2026\u201d \u2192 \u201cUse the App's Own Sound\u201d goes back.",
                "Your file is copied into the sounds folder as <name>.wav, so the original "
                "may be moved or deleted. Backups include the sounds folder."]),
            ("Which Files Work", [
                "Only WAV files (Windows plays nothing else here): 8, 16, 24 or 32 bit, mono "
                "or stereo, at most 20 seconds. MP3s and other formats are refused.",
                "Group volume, On/Off and \u25b6 work for your files as well.",
                "Roll ticks: a file plays the same for every tick (only the app's own ticks "
                "get lower as the roll slows down)."]),
            ("The Sounds Folder", [
                "All sound files live in one folder with your other data (Open Sounds Folder "
                "below). You can also copy a WAV in by hand: name it after the sound, e.g. "
                "won.wav. The row then says \u201cFrom the sounds folder\u201d.",
                "Choosing a file here replaces the one in the folder; \u201cUse the App's Own "
                "Sound\u201d deletes it.",
                "The names: " + ", ".join(f"{e} ({SOUND_EVENTS[e][1]})" for e in SOUND_EVENTS) + "."]),
            ("New Default Sounds for the App", [
                "build_exe.bat packs every WAV of the sounds folder into the app it builds, so "
                "the sounds you use here become its default sounds (\u201cThe app's default "
                "sound file\u201d) for everyone who gets that build.",
                "A file in a user's own sounds folder always wins over a default sound."]),
        ]
        for title, points in sections:
            tk.Label(inner, text=title, bg=SURFACE, fg=GOLD, font=font(11, True)).pack(
                anchor="w", pady=(px(8), px(2)))
            for point in points:
                row = tk.Frame(inner, bg=SURFACE)
                row.pack(fill="x", pady=px(1))
                tk.Label(row, text="\u2022", bg=SURFACE, fg=MUTED, font=font(11)).pack(
                    side="left", anchor="n", padx=(px(2), px(6)))
                tk.Label(row, text=point, bg=SURFACE, fg=MUTED, font=font(10), justify="left",
                         anchor="w", wraplength=px(420)).pack(side="left", fill="x")
        RoundButton(inner, "Open Sounds Folder", self.open_sound_folder, "neutral",
                    width=px(230), height=px(34), size=11,
                    canvas_bg=SURFACE).pack(anchor="w", pady=(px(12), 0))
        return card

    def update_sound_groups(self):
        """Sets every group's On/Off button, volume text and the On/Off buttons of its
        sounds (shown as off while their group or the main switch is off)."""
        snd = self.sound
        try:
            for group, w in self.sound_group_widgets.items():
                on = snd.group_on[group]
                w["toggle"].set_text("On" if on else "Off")
                w["toggle"].set_kind("primary" if on and snd.enabled else "neutral")
                w["label"].configure(text=f"{snd.group_volume[group]}%")
                for event, (btn, origin) in w["events"].items():
                    mine = event not in snd.muted
                    btn.set_text("On" if mine else "Off")
                    btn.set_kind("primary" if mine and on and snd.enabled else "neutral")
                    source = snd.origin(event)
                    # A long file name is cut, so it can't make the Settings window wider.
                    text = (fit_text(f"Your file: {snd.custom.get(event, '')}", self.f_card,
                                     px(300)) if source == "file" else
                            "From the sounds folder" if source == "folder" else
                            "The app's default sound file" if source == "app" else "")
                    origin.configure(text=text)
                    if text and not origin.winfo_manager():
                        origin.pack(fill="x")
                    elif not text and origin.winfo_manager():
                        origin.pack_forget()
        except tk.TclError:
            pass

    def set_sound_group(self, group, on):
        """Switches a whole sound group on or off and saves."""
        self.sound.group_on[group] = bool(on)
        self.update_sound_groups()
        self.save_state()

    def toggle_sound_event(self, event):
        """Switches one sound on or off (its On/Off button) and saves."""
        self.sound.muted ^= {event}               # ^= : remove it if there, else add it
        self.update_sound_groups()
        self.save_state()

    def open_sound_file_menu(self, event, button):
        """The "File..." button of a sound: choose a WAV file for it, or go back to the app's
        own sound (only offered while your sounds folder has a file for it - chosen here or
        dropped in by hand)."""
        menu = self.make_menu()
        menu.add_command(label="Choose WAV File\u2026", command=lambda: self.choose_sound_file(event))
        if os.path.isfile(self.sound.custom_path(event)):
            menu.add_command(label="Use the App's Own Sound",
                             command=lambda: self.clear_sound_file(event))
        self.popup_menu(menu, button.winfo_rootx(), button.winfo_rooty() + button.winfo_height())

    def choose_sound_file(self, event):
        """Lets the user pick a WAV file for one sound. It is checked and copied into the
        sounds folder (sound.py, config.sounds_dir), saved, and played once. A file that can't
        be used is explained in a message."""
        parent = self.settings_win or self
        self.native_dialog_open = True
        try:
            path = filedialog.askopenfilename(
                parent=parent, title=f"Sound for \u201c{SOUND_EVENTS[event][1]}\u201d",
                filetypes=[("WAV Sound Files", "*.wav"), ("All Files", "*.*")])
        finally:
            self.native_dialog_open = False
            self.reclaim_modal(parent)
            self.after(150, lambda: self.reclaim_modal(parent))
        if not path:
            return
        problem = self.sound.set_custom(event, path)
        if problem:
            self.ask("Sound File Not Used", f"\u201c{os.path.basename(path)}\u201d can't be "
                     f"used: {problem}.\n\nPlease choose a WAV file (16-bit PCM works "
                     "everywhere), at most 20 seconds long.")
            return
        self.update_sound_groups()
        self.save_state()
        self.preview_sound(event)
        self.sound.prepare()               # its other volumes in the background (sound.py)

    def clear_sound_file(self, event):
        """Goes back to the app's own sound for one sound. Saves."""
        self.sound.clear_custom(event)
        self.update_sound_groups()
        self.save_state()

    def open_folder(self, path, title):
        """Opens a folder in Windows Explorer (made first if needed). Where that is not
        possible (not Windows), shows its path in a message titled `title` instead."""
        try:
            os.makedirs(path, exist_ok=True)
            os.startfile(path)                           # Windows only
        except (AttributeError, OSError):
            self.ask(title, path)

    def open_sound_folder(self):
        """The "Open Sounds Folder" button: the folder with every sound file (sounds_dir)."""
        self.open_folder(sounds_dir(), "Sounds Folder")

    def open_resources_folder(self):
        """The "Open Resources Folder" button: the folder with your zips
        (resources_dir)."""
        self.open_folder(resources_dir(), "Resources Folder")

    def preview_sound(self, event):
        """The play button of a sound: plays it at its group's volume, even while switched
        off, so you can hear what you switch off. Roll ticks play a short slowing roll."""
        if event == "roll_tick":
            for n, idx in enumerate((0, 3, 6, 9, 11)):
                self.after(120 * n + 60 * n * n // 2,
                           lambda i=idx: self.sound.play("roll_tick", i, preview=True))
        else:
            self.sound.play(event, preview=True)

    def on_group_volume(self, group, value):
        """A group's volume slider moved (value 0-100): updates the text; saved on release."""
        self.sound.group_volume[group] = value
        try:
            self.sound_group_widgets[group]["label"].configure(text=f"{value}%")
        except (tk.TclError, KeyError):
            pass

    def on_group_volume_release(self, group):
        """A group's volume slider was let go: saves, has the group's sounds made at the new
        volume in the background, and plays a sound of the group."""
        self.save_state()
        self.sound.prepare()
        first = next(e for e, (g, *_r) in SOUND_EVENTS.items() if g == group)
        self.preview_sound(first if first != "roll_tick" else "roll_result")

    def reset_sound_settings(self):
        """"Reset to Defaults": every group on at 100 %, every sound on (sound.py). The main
        switch and volume are kept. Saves and redraws the Sound tab."""
        self.sound.reset_settings()
        self.sound.prepare()
        for group, w in self.sound_group_widgets.items():
            try:
                w["slider"].set(self.sound.group_volume[group])
            except (tk.TclError, AttributeError):
                pass
        self.update_sound_groups()
        self.save_state()

    # ---------- Undo (Gameplay tab) ----------
    UNDO_MIN, UNDO_MAX = 2, 20         # the Undo bar can be shown for 2 to 20 seconds

    def undo_slider_value(self, seconds):
        """Seconds -> position of the 0-100 slider."""
        return round((seconds - self.UNDO_MIN) * 100 / (self.UNDO_MAX - self.UNDO_MIN))

    def on_undo_seconds(self, value):
        """The Undo duration slider moved: 0-100 becomes 2-20 seconds (whole seconds)."""
        self.undo_seconds = self.UNDO_MIN + round(value * (self.UNDO_MAX - self.UNDO_MIN) / 100)
        self.update_undo_card()

    def set_undo_enabled(self, on):
        """Switches the Undo bar (and Ctrl+Z) on or off. Saves."""
        self.undo_enabled = bool(on)
        if not self.undo_enabled:
            self.hide_undo()
        self.save_state()
        self.update_undo_card()

    def update_undo_card(self):
        """Sets the On/Off button and the "6 s" text of the Undo card."""
        try:
            if self.undo_toggle is not None:
                self.undo_toggle.set_text("On" if self.undo_enabled else "Off")
                self.undo_toggle.set_kind("primary" if self.undo_enabled else "neutral")
            if self.undo_label is not None:
                self.undo_label.configure(text=f"{self.undo_seconds} s")
        except tk.TclError:
            pass

    def on_volume_change(self, value):
        """Called by the volume slider on every move while dragging (value: 0-100).

        It only changes the volume and the "%" label. Saving happens once, when the mouse
        is let go (on_volume_release), not many times per second while dragging.
        """
        self.sound.volume = value
        try:
            self.volume_label.config(text=f"{value}%")
        except tk.TclError:
            pass

    def on_volume_release(self, value):
        """Called by the volume slider when the mouse button is released: saves the state
        and has every sound made at the new volume in the background (sound.py)."""
        self.save_state()
        self.sound.prepare()
        self.sound.play("roll_result", preview=True)       # let the user hear the new level

    def test_sound(self):
        """Plays a short preview of the roll: a few ticks and the final chime."""
        if not (self.sound.enabled and self.sound.available):
            return
        # Tick versions 0-11 go from high to low pitch (sound.py), like a real roll.
        steps = [0, 3, 6, 9, 11]
        # The gaps grow (120 ms plus a growing extra) to sound like a roll slowing down: the
        # ticks come at 0, 150, 360, 630 and 960 ms, the chime about half a second later.
        for n, idx in enumerate(steps):
            self.after(120 * n + 60 * n * n // 2,
                       lambda i=idx: self.sound.play("roll_tick", i, preview=True))
        self.after(120 * len(steps) + 60 * len(steps) ** 2 // 2 + 120,
                   lambda: self.sound.play("roll_result", preview=True))

    def version_text(self):
        """"Python 3.x.y  \u00b7  Tk 8.6.z  \u00b7  Pillow a.b.c" for the Problem Log card."""
        try:
            tk_version = self.tk.call("info", "patchlevel")
        except tk.TclError:
            tk_version = tk.TkVersion
        try:
            import PIL
            pillow = PIL.__version__
        except (ImportError, AttributeError):
            pillow = "?"
        return (f"Python {sys.version.split()[0]}  \u00b7  Tk {tk_version}  \u00b7  "
                f"Pillow {pillow}")

    def show_settings_tab(self, key):
        """Shows one page of the Settings window (the last one used is opened next time).

        key: a key from SETTINGS_TABS; an unknown key shows the first tab. Called by the tab
        buttons and when the window opens. Highlights the tab button, scrolls to the top
        and shows or hides the scrollbar for the new page.
        """
        pages = self.settings_pages
        if not pages:         # the Settings window is not open
            return
        if key not in pages:
            key = SETTINGS_TABS[0][0]
        self.settings_tab = key
        for k, page in pages.items():
            if k == key:
                page.pack(fill="both", expand=True)
            else:
                page.pack_forget()
        self.fit_centred_page()
        for k, btn in self.tab_buttons.items():
            btn.set_kind("primary" if k == key else "neutral")
        self.settings_canvas.yview_moveto(0)
        self.update_settings_scroll()

    def fit_centred_page(self):
        """The pages in CENTRED_TABS (About) fill the whole visible area, so their card sits
        in the middle of the window; every other page is as wide as the visible area and as
        tall as its content.

        On a canvas, an embedded frame normally gets the size it asks for; width/height 0
        means exactly that, other values stretch it (here: to the canvas's size).
        """
        try:
            canvas = self.settings_canvas
            if self.settings_tab in CENTRED_TABS:
                # The empty strip on the right (where a scrollbar would be) counts as part of
                # the area, so the card is centred in the window, not just left of the strip.
                room = self.settings_sb_room
                extra = room.winfo_width() if room is not None and room.winfo_manager() else 0
                canvas.itemconfigure(self.settings_holder_item, width=canvas.winfo_width() + extra,
                                     height=canvas.winfo_height())
            else:
                # Every other page is as wide as the visible area (so all cards line up on
                # every tab) and as tall as its content (so it can scroll).
                canvas.itemconfigure(self.settings_holder_item, width=canvas.winfo_width(),
                                     height=0)
        except (tk.TclError, AttributeError):
            pass

    def update_settings_scroll(self):
        """Scroll area = the open page; the scrollbar only when the page does not fit.

        Called when the tab changes and whenever the holder frame changes size. If a page
        fits, the scrollbar is replaced by the empty strip (settings_sb_room, if any), so the
        window keeps the same width on every tab.
        """
        try:
            canvas, holder, sb = self.settings_canvas, self.settings_holder, self.settings_sb
            holder.update_idletasks()
            w, h = holder.winfo_reqwidth(), holder.winfo_reqheight()
            # scrollregion: the part of the canvas that can be scrolled to = the page size.
            canvas.configure(scrollregion=(0, 0, w, h))
            room = self.settings_sb_room
            # winfo_manager() is "" while a widget is not placed, so these checks avoid packing
            # it twice. before=canvas keeps it to the right of the canvas.
            if h > int(canvas.cget("height")):
                if room is not None:
                    room.pack_forget()
                if not sb.winfo_manager():
                    sb.pack(side="right", fill="y", before=canvas)
            else:
                if sb.winfo_manager():
                    sb.pack_forget()
                if room is not None and not room.winfo_manager():
                    room.pack(side="right", fill="y", before=canvas)
                canvas.yview_moveto(0)
        except (tk.TclError, AttributeError):
            # TclError: the window was closed meanwhile. AttributeError: an attribute is
            # still None. In both cases there is nothing to update.
            pass

    def update_missing_card(self):
        """Sets the On/Off button and the count of the "Characters without an Image" card."""
        try:
            if self.auto_exclude_toggle is not None:
                self.auto_exclude_toggle.set_text("On" if self.auto_exclude_missing else "Off")
                self.auto_exclude_toggle.set_kind("primary" if self.auto_exclude_missing else "neutral")
            if self.missing_info is not None:
                n = len(self.missing_ids())
                self.missing_info.configure(text=f"{n} without an image" if n else "")
        except tk.TclError:
            pass

    def update_tags_card(self):
        """Sets the three On/Off buttons of the Location Tags card."""
        try:
            for attr in ("tags_doublets", "tags_numbers", "tags_always"):
                btn = getattr(self, attr + "_toggle", None)
                if btn is not None:
                    on = getattr(self, attr)
                    btn.set_text("On" if on else "Off")
                    btn.set_kind("primary" if on else "neutral")
        except tk.TclError:
            pass

    def open_unmatched_from_settings(self):
        """The Unmatched Characters button: closes Settings first (both windows are modal)."""
        if self.settings_win is not None and self.settings_win.winfo_exists():
            self.settings_win.destroy()
        self.after(60, self.open_unmatched)

    def update_numbers_card(self):
        """The On/Off buttons of File Numbers on Cards and Skip Input Zeroes, which is dimmed while
        no file numbers are shown. Ignores a closed Settings window."""
        try:
            if self.numbers_toggle is not None:
                self.numbers_toggle.set_text("On" if self.file_numbers else "Off")
                self.numbers_toggle.set_kind("primary" if self.file_numbers else "neutral")
                self.zeroes_toggle.set_text("On" if self.skip_zeroes else "Off")
                self.zeroes_toggle.set_kind("primary" if self.skip_zeroes else "neutral")
                self.zeroes_toggle.set_enabled(self.file_numbers)
                self.zeroes_label.config(fg=TEXT if self.file_numbers else DIM)
        except tk.TclError:
            pass

    def update_history_card(self):
        """Sets the On/Off buttons of the Match History card (Settings > Statistics). Rolling
        History is dimmed while the history itself is off. Ignores a closed Settings window."""
        try:
            if self.history_toggle is not None:
                self.history_toggle.set_text("On" if self.history_enabled else "Off")
                self.history_toggle.set_kind("primary" if self.history_enabled else "neutral")
            if self.roll_history_toggle is not None:
                self.roll_history_toggle.set_text("On" if self.roll_history else "Off")
                self.roll_history_toggle.set_kind("primary" if self.roll_history else "neutral")
                self.roll_history_toggle.set_enabled(self.history_enabled)
        except tk.TclError:
            pass

    def open_history_from_settings(self):
        """The Open Statistics button: closes Settings first (both windows are modal), then
        opens the Statistics window."""
        if self.settings_win is not None and self.settings_win.winfo_exists():
            self.settings_win.destroy()
        self.after(60, self.open_history)

    def restart_row(self, parent):
        """Builds the gold "Restart the app to apply this change." note with a Restart Now
        button next to it, hidden until a setting that needs a restart was changed.

        Used by the Window Frame and Font cards. Returns (note label, button); the row
        itself is shown and hidden by update_restart_notes.
        """
        row = tk.Frame(parent, bg=SURFACE)
        row.pack(fill="x", pady=(px(8), 0))
        note = tk.Label(row, text="", bg=SURFACE, fg=GOLD, font=font(11))
        note.pack(side="left")
        btn = RoundButton(row, "Restart Now", self.restart_app, "primary", width=px(130),
                          height=px(34), size=11, canvas_bg=SURFACE)
        btn.row = row            # remembered so update_restart_notes can show/hide the button
        return note, btn

    def update_restart_notes(self):
        """Shows "Restart the app to apply this change." and the Restart Now button on the
        Window Frame and Font cards whose setting differs from what this run uses."""
        pending = {"frame": self.frame_pref != self.frameless,
                   "font": (self.font_family, self.font_bold) != (theme.FONT_FAMILY, theme.FONT_BOLD)}
        for key, note, btn in (("frame", self.frame_note, self.frame_restart),
                               ("font", self.font_note, self.font_restart)):
            if note is None:
                continue
            try:
                note.configure(text="Restart the app to apply this change." if pending[key] else "")
                if btn is not None:
                    if pending[key]:
                        btn.pack(side="right")
                    else:
                        btn.pack_forget()
            except tk.TclError:
                pass                     # the Settings window was closed

    def font_choices(self):
        """The font families offered in the Font card: those of theme.FONT_CHOICES that are
        installed on this PC, plus Roboto (bundled) and the saved choice, in that order."""
        try:
            installed = {f.lower() for f in tkfont.families(self)}
        except tk.TclError:
            installed = set()
        out = [f for f in theme.FONT_CHOICES
               if f == theme.DEFAULT_FONT_FAMILY or f.lower() in installed]
        if self.font_family not in out:
            out.append(self.font_family)    # e.g. a font from a backup made on another PC
        return out

    def set_font_family(self, family):
        """Called by a family button in the Font card: saves the choice (applies after a
        restart) and updates the card."""
        self.font_family = family
        self.save_state()
        self.update_font_card()

    def set_font_bold(self, flag):
        """Called by the Bold Text Everywhere On/Off button: saves the choice (applies after a restart)."""
        self.font_bold = bool(flag)
        self.save_state()
        self.update_font_card()

    def update_font_card(self):
        """Marks the chosen family, sets the On/Off button, redraws the preview in the chosen
        font and shows the restart note when needed. Ignores a closed Settings window."""
        try:
            for fam, btn in self.font_buttons.items():
                btn.set_kind("primary" if fam == self.font_family else "neutral")
            if self.font_bold_toggle is not None:
                self.font_bold_toggle.set_text("On" if self.font_bold else "Off")
                self.font_bold_toggle.set_kind("primary" if self.font_bold else "neutral")
            if self.font_preview is not None:
                # The preview is the only text drawn in the new font right away: everything
                # else keeps the font this run started with.
                self.font_preview.configure(font=(self.font_family, -px(16),
                                                  "bold" if self.font_bold else "normal"))
        except tk.TclError:
            return
        self.update_restart_notes()

    def forget_settings_widgets(self):
        """Called when the Settings window is destroyed.

        Saves a headline change that is still waiting (save_headline_soon), then forgets some
        of the window's widgets, so other code (the log card, rescan message, tabs) sees they
        are gone. The other widget attributes are left as they are; their update methods
        catch tk.TclError instead.
        """
        self.save_headline_now()
        self.mode_widgets = {}
        # Lets the open gamemode apply changes that wait for Settings to close (a moment later,
        # when this window is gone; not when the whole app is closing).
        if not self.closing:
            self.after(50, self.settings_closed)
        self.log_label = self.log_buttons = None
        self.rescan_label = None
        self.settings_pages, self.tab_buttons = None, {}
        self.frame_note = self.frame_restart = None
        self.font_note = self.font_restart = self.font_preview = None
        self.font_buttons, self.font_bold_toggle = {}, None
        self.history_toggle = self.roll_history_toggle = None
        self.tags_doublets_toggle = self.tags_always_toggle = self.auto_exclude_toggle = None
        self.tags_numbers_toggle = None
        self.missing_info = None
        self.sound_group_widgets = {}
        self.undo_toggle = self.undo_label = self.undo_slider = None

    def animation_choices(self, moment):
        """(attribute with the choice, [(key, name)]) for "select", "complete", "lost",
        "checkpoint" or "progress"."""
        return f"{moment}_animation", CHOICES[moment][0]

    def open_animation_menu(self, moment):
        """The drop-down of the Animations card. Choosing saves and plays the preview."""
        attr, choices = self.animation_choices(moment)

        def choose(key):
            """Takes over the choice."""
            setattr(self, attr, key)
            self.save_state()
            self.update_animation_card()
            self.preview_animation(moment)
        self.open_dropdown(self.anim_buttons[moment], [
            (name, lambda k=key: choose(k), key == getattr(self, attr), "") for key, name in choices])

    def animation_stage(self, moment):
        """The small portrait of the preview (Stage in animations.py): the selected character, or
        any one, or an empty picture; green for "complete" and "checkpoint"."""
        w, h, size, r = px(190), px(170), px(108), px(12)
        ow, gap = px(2), px(3)
        inner = size - 2 * (ow + gap)
        name = self.current or next(iter(self.characters), None)
        if name:
            picture = self.make_tile(name, inner, px(8), fast=True).convert("RGBA")
        else:
            picture = Image.new("RGBA", (inner, inner), rgb(CARD) + (255,))
        colours = (GREEN_DARK, GREEN) if moment in ("complete", "checkpoint") else (ACCENT, ACCENT2)
        framed = frame_layer(size, r, ow, gap, *colours)
        framed.alpha_composite(picture, ((size - inner) // 2, (size - inner) // 2))
        return Stage(Image.new("RGB", (w, h), rgb(SURFACE)), framed, w // 2, h // 2, r, ow)

    def preview_animation(self, moment):
        """Plays the chosen animation in the Animations card. With "Off" the portrait just stands
        still."""
        if moment == "progress":
            self.preview_ticks()
            return
        stage = self.animation_stage(moment)
        self.anim_still = ImageTk.PhotoImage(stage.full)      # stays when the animation is over
        self.anim_player.stop()
        self.anim_preview.delete("all")
        self.anim_preview.create_image(0, 0, image=self.anim_still, anchor="nw")
        key = getattr(self, self.animation_choices(moment)[0])
        if key in EFFECTS:
            self.anim_player.play(key, stage, 0, 0)
        elif key == "confetti":
            # Smaller and slower than on the big portrait, so it stays inside the preview.
            confetti(self.anim_preview, stage.cx, stage.cy, moment, theme.SCALE * .75)

    def preview_ticks(self):
        """The preview of Progress Lost: small cards whose orange ticks go away. With "Off" they
        are simply gone after a moment."""
        self.anim_player.stop()
        c = self.anim_preview
        c.delete("all")
        cw, ch = px(46), px(58)
        card, badge = rounded_img(cw, ch, px(9), CARD, BORDER, 1), check_badge(px(20), RISK)
        self.anim_still, spots = (card, badge), []
        for row in range(2):
            for col in range(3):
                x, y = px(18) + col * px(54), px(20) + row * px(72)
                c.create_image(x, y, image=card, anchor="nw")
                c.create_image(x + px(8), y + px(8), image=badge, tags="still")
                spots.append((x + px(8), y + px(8)))

        def go():
            """The ticks were seen; now they go (unless another preview was started)."""
            try:
                if c.find_withtag("still"):
                    c.delete("still")
                    if self.progress_animation != "off":
                        lose_ticks(c, self.progress_animation, spots, ImageTk.getimage(badge).convert("RGBA"),
                                   theme.SCALE * .8)
            except tk.TclError:                  # Settings was closed
                pass
        c.after(350, go)

    def update_animation_card(self):
        """The chosen names on the drop-down buttons, and the still portrait."""
        for moment, btn in self.anim_buttons.items():
            attr, choices = self.animation_choices(moment)
            btn.set_text(dict(choices)[getattr(self, attr)] + "  \u25be")
        self.anim_still = ImageTk.PhotoImage(self.animation_stage("select").full)
        self.anim_preview.delete("all")
        self.anim_preview.create_image(0, 0, image=self.anim_still, anchor="nw")

    def settings_closed(self):
        """Shortly after the Settings window closed: see Gamemode.opened (gamemodes.py). Skipped
        when Settings is open again already."""
        if self.settings_win is None or not self.settings_win.winfo_exists():
            self.mode.opened()

    def update_settings_info(self):
        """Refreshes the Resource Locations card and the Characters without an Image card,
        if the Settings window is open.

        Called by locations.py and lists.py after locations or lists changed.
        """
        if self.settings_win is None or not self.settings_win.winfo_exists():
            return
        self.refresh_locations_card()
        self.update_missing_card()

    def mode_card(self, page, mode, title, text, switch=None, number=None, choice=None):
        """Builds one card of a gamemode for the Gameplay tab and returns it. The arguments
        after mode are explained at setting_cards in gamemodes.py."""
        card = tk.Frame(page, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1)
        inner = tk.Frame(card, bg=SURFACE)
        inner.pack(fill="x", padx=px(18), pady=px(16))
        top = tk.Frame(inner, bg=SURFACE)
        top.pack(fill="x")
        tk.Label(top, text=title, bg=SURFACE, fg=TEXT, font=font(13, True)).pack(side="left")
        if switch:
            attr, setter = switch
            btn = RoundButton(top, "", lambda: setter(not getattr(mode, attr)), "neutral",
                              width=px(84), height=px(34), size=11, canvas_bg=SURFACE)
            btn.pack(side="right")
            self.mode_widgets[mode.key, attr] = btn
        tk.Label(inner, text=text, bg=SURFACE, fg=MUTED, font=font(11), justify="left",
                 wraplength=px(440)).pack(anchor="w", pady=(px(2), px(8) if number or choice else 0))
        if choice:
            choice_attr, options, choose = choice
            row = tk.Frame(inner, bg=SURFACE)
            row.pack(fill="x")
            buttons = self.mode_widgets[mode.key, choice_attr] = {}
            for i, (value, label) in enumerate(options):
                buttons[value] = RoundButton(row, label, lambda v=value: choose(v), "neutral",
                                             width=px(124), height=px(34), size=11, canvas_bg=SURFACE)
                buttons[value].pack(side="left", padx=(px(8) if i else 0, 0))
        if number:
            label, number_attr, change = number
            row = tk.Frame(inner, bg=SURFACE)
            row.pack(fill="x")
            tk.Label(row, text=label, bg=SURFACE, fg=TEXT, font=font(12)).pack(side="left")
            # Packed with side="right" one after the other, so they appear in reverse order on
            # screen: "-", the number, "+". (\u2212 is a real minus sign, wider than "-".)
            RoundButton(row, "+", lambda: change(1), "neutral", width=px(40), height=px(34),
                        size=13, canvas_bg=SURFACE).pack(side="right")
            value = tk.Label(row, width=4, bg=SURFACE, fg=TEXT, font=font(14, True))
            value.pack(side="right")
            RoundButton(row, "\u2212", lambda: change(-1), "neutral", width=px(40), height=px(34),
                        size=13, canvas_bg=SURFACE).pack(side="right")
            self.mode_widgets[mode.key, number_attr] = value
        return card

    def update_mode_cards(self):
        """Updates the On/Off buttons and numbers of the gamemode cards. Called by the gamemodes
        whenever a setting changes; does nothing while Settings is closed."""
        try:
            for (key, attr), widget in self.mode_widgets.items():
                value = getattr(self.modes[key], attr)
                if isinstance(widget, dict):         # a row of buttons, one of them chosen
                    for choice, btn in widget.items():
                        btn.set_kind("primary" if choice == value else "neutral")
                elif isinstance(widget, RoundButton):
                    widget.set_text("On" if value else "Off")
                    widget.set_kind("primary" if value else "neutral")
                else:
                    # The number of lives is dimmed while lives are off.
                    on = attr != "lives_max" or self.modes[key].lives_enabled
                    widget.config(text=str(value), fg=TEXT if on else DIM)
        except tk.TclError:
            pass

    def apply_headline(self):
        """Shows self.headline above the main portrait, as big as fits.

        fit (widgets.py) tries the font sizes 24, 23 ... 9 until the text fits into 380 px
        (400 minus 20 room, before scaling); only if even 9 is too wide, the text is cut
        with "...". Called at start-up, after a restore and by set_headline.
        """
        shown, size = self.fit.fit(self.headline, px(400) - px(20), list(range(24, 8, -1)), bold=True)
        self.headline_label.config(text=shown, font=font(size, True))

    def set_headline(self, text):
        """Sets a new headline (cut to HEADLINE_MAX characters), shows it and saves it."""
        self.headline = text[:HEADLINE_MAX]
        self.apply_headline()
        self.save_state()

    def on_headline_edit(self):
        """Called after every change in the headline box (see trace_add in open_settings).

        Keeps the text at most HEADLINE_MAX characters long and shows it at once. Saving
        waits until typing pauses (save_headline_soon), so the settings file is not written
        on every single keystroke.
        """
        text = self.headline_var.get()
        if len(text) > HEADLINE_MAX:
            text = text[:HEADLINE_MAX]
            self.headline_var.set(text)         # (Tk does not call this handler again for that)
        self.headline = text
        self.apply_headline()
        self.save_headline_soon()

    def save_headline_soon(self):
        """Saves 0.6 s after the last keystroke. Each keystroke cancels the waiting save and
        starts a new wait, so a word typed quickly is saved once."""
        if self.headline_save_job:
            self.after_cancel(self.headline_save_job)
        self.headline_save_job = self.after(600, self.save_headline_now)

    def save_headline_now(self):
        """Saves a headline change that is still waiting (also when Settings is closed)."""
        if self.headline_save_job:
            self.after_cancel(self.headline_save_job)
            self.headline_save_job = None
            self.save_state()

    def reset_headline(self):
        """The Default button: puts "Fog Roulette" back into the box. Setting the box's
        variable triggers on_headline_edit, which applies and saves it."""
        if self.headline_var is not None:
            self.headline_var.set(DEFAULT_HEADLINE)
