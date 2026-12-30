"""Fog Roulette - The cards of the Settings window: one method per card, which only builds it.

WHAT THIS FILE IS FOR
open_settings (settings.py) makes the window with its tabs and calls these methods, one for every
card. Each gets the page (a frame) it belongs on, builds the card with its texts and buttons, and
returns it; open_settings puts the cards below each other. What happens when a button is pressed,
and the update_... methods that show the present values, are in settings.py and in the file each
setting belongs to.

The class SettingsCardsMixin is a part of SettingsMixin (settings.py), so `self` is the main window.
"""
import tkinter as tk
from .animations import Player
from .config import CREDITS, LICENSE_TEXT, WINDOW_SIZES
from .dragging import RowDrag
from .graphics import DEFAULT_ICON
from .images import MAX_NUMBER
from .sound import SOUND_EVENTS
from .resources import TYPE_KEYS, TYPE_NAMES
from .theme import ACCENT, BORDER, CARD, DIM, GOLD, GREEN, HEAD_COLOR, MUTED, SURFACE, TEXT, font, px
from .version import VERSION
from .widgets import RoundButton, Slider, fit_text


class SettingsCardsMixin:
    """Part of the FogRoulette window class: builds the cards of the Settings window."""

    @staticmethod
    def new_card(page):
        """An empty card on a page: (the card, the frame inside it with the usual padding)."""
        card = tk.Frame(page, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1)
        inner = tk.Frame(card, bg=SURFACE)
        inner.pack(fill="x", padx=px(18), pady=px(16))
        return card, inner

    def locations_card(self, page):
        """Resources tab: the Resource Locations card. Returns the card."""
        # Every card is built the same way: an outer frame with a 1 px border, an inner frame
        # for the padding, then labels and buttons. The cards are packed into their page
        # further down (see `layout`), which also sets their order on the page.
        # wraplength (in pixels) makes long label texts wrap onto several lines.
        card, inner = self.new_card(page)
        tk.Label(inner, text="Resource Locations", bg=SURFACE, fg=TEXT,
                 font=font(13, True)).pack(anchor="w")
        tk.Label(inner, text="Folders or zip files with images of characters, perks, equipment and so on "
                             "(named like 01 The Trapper.png). Every .zip in the app's resources folder is "
                             "loaded automatically as a location by itself. Everything appears in the All "
                             "list of its type (All Characters, All Perks ...), and each location also "
                             "gets its own list. The same name in two locations "
                             "counts as two characters (each with a small location tag). Disable takes a "
                             "location out of play without losing its progress.",
                 bg=SURFACE, fg=MUTED, font=font(11), justify="left",
                 wraplength=px(440)).pack(anchor="w", pady=(px(2), px(10)))
        info = tk.Frame(inner, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        info.pack(fill="x", pady=(0, px(10)))
        tk.Label(info, text="Resource File", bg=CARD, fg=TEXT, font=font(12, True),
                 anchor="w").pack(fill="x", padx=px(12), pady=(px(8), 0))
        tk.Label(info, text="Every location needs a small file called fog_roulette.json. It is read first "
                            "and says what is in the location; without it nothing else is read. Create "
                            "Resource File on a location makes one for you. At least it says:\n"
                            "{ \"fog_roulette_resource\": true, \"type\": \"characters\" }\n"
                            "The type is characters, perks, equipment, addons or one of your own "
                            "(Custom Resource Types). With false the location is left alone.",
                 bg=CARD, fg=MUTED, font=font(11), justify="left", anchor="w",
                 wraplength=px(420)).pack(fill="x", padx=px(12), pady=(px(2), px(6)))
        tk.Label(info, text="Naming Format", bg=CARD, fg=TEXT, font=font(12, True),
                 anchor="w").pack(fill="x", padx=px(12))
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
        return card

    def lists_overview_card(self, page):
        """Resources tab: the Lists card. Returns the card."""
        card_l, inner_l = self.new_card(page)
        self.lists_card = card_l          # remembered for scroll_settings_to_lists (lists.py)
        tk.Label(inner_l, text="Lists", bg=SURFACE, fg=TEXT, font=font(13, True)).pack(anchor="w")
        tk.Label(inner_l, text="All Characters, All Perks and the other All lists hold everything of their type. "
                               "Each resource location has its own list, and you can make your own lists. "
                               "The tags show what is in a list; the menu above the grid only offers "
                               "lists the open gamemode can use. Every list keeps "
                               "its own progress and its own excluded characters. Drag a list to move it; "
                               "sorted in another way, the All lists stay on top. Assign a list of "
                               "perks or add-ons to a character, and they belong to that one.",
                 bg=SURFACE, fg=MUTED, font=font(11), justify="left",
                 wraplength=px(440)).pack(anchor="w", pady=(px(2), px(10)))
        sort_row = tk.Frame(inner_l, bg=SURFACE)
        sort_row.pack(fill="x", pady=(0, px(6)))
        tk.Label(sort_row, text="Sort Lists", bg=SURFACE, fg=TEXT, font=font(12, True)).pack(side="left")
        self.list_sort_button = RoundButton(sort_row, "", self.open_list_sort_menu, "neutral",
                                            width=px(210), height=px(34), size=11, canvas_bg=SURFACE)
        self.list_sort_button.pack(side="right")
        # Filled with one row per list by refresh_lists_card (lists.py).
        self.lists_box = tk.Frame(inner_l, bg=SURFACE)
        self.lists_box.pack(fill="x", pady=(0, px(8)))
        self.list_rows = RowDrag(self.lists_box, self.settings_canvas, self.select_settings_list,
                                 self.lists_moved)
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
                ("edit", "Edit List", lambda: self.edit_list_dialog(self.settings_list_sel),
                 "neutral"),
                ("delete", "Remove List", lambda: self.delete_list(self.settings_list_sel),
                 "danger"),
                ("assign", "Assign to Character\u2026", lambda: self.assign_list(self.settings_list_sel),
                 "neutral"))):
            btn = RoundButton(grid_l, label, cmd, kind, height=px(38), size=11, canvas_bg=SURFACE)
            # i // 2 and i % 2: two buttons per row. The 4 px padding only goes between the
            # columns, so the outer edges line up with the rest of the card.
            btn.grid(row=i // 2, column=i % 2, sticky="ew", pady=px(3),
                     padx=(0, px(4)) if i % 2 == 0 else (px(4), 0))
            self.list_buttons[key] = btn
        self.settings_list_sel = self.active_list
        self.refresh_lists_card()
        return card_l

    def sound_card(self, page):
        """Sound tab: the Sound Effects card (main switch and volume). Returns the card."""
        card_s, inner_s = self.new_card(page)
        top_s = tk.Frame(inner_s, bg=SURFACE)
        top_s.pack(fill="x")
        tk.Label(top_s, text="Sound Effects", bg=SURFACE, fg=TEXT,
                 font=font(13, True)).pack(side="left")
        # The text ("On"/"Off") is set by update_sound_toggle below.
        self.sound_toggle = RoundButton(top_s, "", self.toggle_sound, "neutral", width=px(84),
                                        height=px(34), size=11, canvas_bg=SURFACE)
        self.sound_toggle.pack(side="right")
        self.sound_test = RoundButton(top_s, "Test", self.test_sound, "neutral", width=px(76),
                                      height=px(34), size=11, canvas_bg=SURFACE)
        self.sound_test.pack(side="right", padx=(0, px(8)))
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
        return card_s

    def undo_card(self, page):
        """Gameplay tab: the Undo card. Returns the card."""
        card_u, inner_u = self.new_card(page)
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
        return card_u

    def headline_card(self, page):
        """Appearance tab: the Headline card. Returns the card."""
        card_h, inner_h = self.new_card(page)
        tk.Label(inner_h, text="Headline", bg=SURFACE, fg=TEXT, font=font(13, True)).pack(anchor="w")
        tk.Label(inner_h, text="The title at the top of the window. It only changes this text, "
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
        return card_h

    def animations_card(self, page):
        """Appearance tab: the Animations card. Returns the card."""
        card_an, inner_an = self.new_card(page)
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
        return card_an

    def window_size_card(self, page):
        """Appearance tab: the Window Size card. Returns the card."""
        card2, inner2 = self.new_card(page)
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
        return card2

    def window_frame_card(self, page):
        """Appearance tab: the Window Frame card (borderless or standard). Returns the card."""
        card_f, inner_f = self.new_card(page)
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
        return card_f

    def font_card(self, page):
        """Appearance tab: the Font card. Returns the card."""
        card_font, inner_font = self.new_card(page)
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
        return card_font

    def icon_card(self, page):
        """Appearance tab: the App Icon card. Returns the card."""
        card3, inner3 = self.new_card(page)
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
        row3 = tk.Frame(inner3, bg=SURFACE)                  # the desktop shortcut (shortcut.py)
        row3.pack(fill="x", pady=(px(8), 0))
        self.shortcut_button = RoundButton(row3, "Create Desktop Shortcut", self.create_shortcut, "neutral",
                                           width=px(220), height=px(36), size=11, canvas_bg=SURFACE)
        self.shortcut_button.pack(side="left")
        self.shortcut_label = tk.Label(row3, bg=SURFACE, font=font(11, True))
        self.shortcut_label.pack(side="left", padx=(px(12), 0))
        self.update_shortcut_text()
        tk.Label(inner3, text="The shortcut always shows the icon chosen here. The .exe file cannot change "
                              "its own icon; it gets the chosen one the next time you build it with "
                              "build_exe.bat.", bg=SURFACE, fg=DIM,
                 font=font(10), justify="left", wraplength=px(440)).pack(anchor="w",
                                                                         pady=(px(10), 0))
        self.update_icon_row()
        return card3

    def backup_card(self, page):
        """Data tab: the Backup & Restore card; the dialogs are in state.py. Returns the card."""
        card_b, inner_b = self.new_card(page)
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
        return card_b

    def log_card(self, page):
        """Data tab: the Problem Log card; state.py updates its texts and buttons. Returns the card."""
        card_log, inner_log = self.new_card(page)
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
        return card_log

    def history_card(self, page):
        """Statistics tab: the Match History card; the window itself is in history.py. Returns the card."""
        card_hist, inner_hist = self.new_card(page)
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
        return card_hist

    def missing_card(self, page):
        """Resources tab: the Characters without an Image card. Returns the card."""
        card_m, inner_m = self.new_card(page)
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
        return card_m

    def numbers_card(self, page):
        """Resources tab: the File Numbers on Cards card. Returns the card."""
        card_n, inner_n = self.new_card(page)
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
        return card_n

    def tags_card(self, page):
        """Appearance tab: the Tags on Cards card. Returns the card."""
        card_t, inner_t = self.new_card(page)
        tk.Label(inner_t, text="Tags on Cards", bg=SURFACE, fg=TEXT,
                 font=font(13, True)).pack(anchor="w")
        tk.Label(inner_t, text="A small tag with the resource location's name under the name of a "
                               "character card, also added to the name in lists and the Statistics. Resource "
                               "Tags show the type of a card, for example Character or Perk. Character "
                               "Tags show who a perk or add-on belongs to.",
                 bg=SURFACE, fg=MUTED, font=font(11), justify="left",
                 wraplength=px(440)).pack(anchor="w", pady=(px(2), px(10)))
        # "Numbers for Same-Name Characters": the file's number ("Killers #03") when two
        # characters with one name would otherwise get the same tag (same location).
        for label, attr, setter in (("Tags for the Same Name in Two Locations", "tags_doublets",
                                     self.set_tags_doublets),
                                    ("Numbers for Same-Name Characters", "tags_numbers",
                                     self.set_tags_numbers),
                                    ("Tags for All Characters", "tags_always", self.set_tags_always),
                                    ("Resource Tags", "resource_tags", self.set_resource_tags),
                                    ("Character Tags", "owner_tags", self.set_owner_tags)):
            row = tk.Frame(inner_t, bg=SURFACE)
            row.pack(fill="x", pady=(0, px(6)))
            tk.Label(row, text=label, bg=SURFACE, fg=TEXT, font=font(12)).pack(side="left")
            btn = RoundButton(row, "", lambda a=attr, f=setter: f(not getattr(self, a)), "neutral",
                              width=px(84), height=px(34), size=11, canvas_bg=SURFACE)
            btn.pack(side="right")
            setattr(self, attr + "_toggle", btn)
        self.update_tags_card()
        return card_t

    def about_card(self, page):
        """About tab: the About card. Returns the card."""
        # This card is centred in the window, its text too (see fit_centred_page).
        card_a = tk.Frame(page, bg=SURFACE, highlightbackground=BORDER,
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
        return card_a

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
        card, inner = self.new_card(page)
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

    def slots_card(self, page, mode):
        """The Resource Types card of a gamemode for the Gameplay tab: a row of buttons for each of
        its slots, one button per type; several can be on (toggle_slot_type in gamemodes.py)."""
        several = len(mode.SLOTS) > 1
        card, inner = self.new_card(page)
        tk.Label(inner, text="Resource Types", bg=SURFACE, fg=TEXT, font=font(13, True)).pack(anchor="w")
        tk.Label(inner, text=("What each slot of this gamemode can be." if several
                              else "What this gamemode can show.")
                 + " You can choose more than one type. The list menu only offers lists with a chosen "
                   "type, and only that part of a list is shown. Progress is kept when you switch a "
                   "type off.", bg=SURFACE, fg=MUTED, font=font(11), justify="left",
                 wraplength=px(440)).pack(anchor="w", pady=(px(2), px(8)))
        for slot, name, _first in mode.SLOTS:
            if several:
                tk.Label(inner, text=name, bg=SURFACE, fg=TEXT, font=font(12, True)).pack(
                    anchor="w", pady=(px(4), px(4)))
            row = self.slot_rows[mode.key, slot] = tk.Frame(inner, bg=SURFACE)
            row.pack(fill="x")
            self.fill_slot_row(mode, slot)
        return card

    def fill_slot_row(self, mode, slot):
        """(Re)makes the buttons of one slot, four in a row. Also called when the resource types
        changed (types_changed in resource_window.py)."""
        row = self.slot_rows[mode.key, slot]
        for child in row.winfo_children():
            child.destroy()
        buttons = self.mode_widgets[mode.key, ("slot", slot)] = {}
        for i, kind in enumerate(TYPE_KEYS):
            buttons[kind] = RoundButton(row, fit_text(TYPE_NAMES[kind], self.f_card, px(114)),
                                        lambda k=kind: mode.toggle_slot_type(slot, k), "neutral",
                                        width=px(130), height=px(34), size=11, canvas_bg=SURFACE)
            buttons[kind].grid(row=i // 4, column=i % 4, padx=(0, px(7)), pady=(0, px(6)))

    def types_card(self, page):
        """Resources tab: the Custom Resource Types card. Returns the card."""
        card, inner = self.new_card(page)
        tk.Label(inner, text="Custom Resource Types", bg=SURFACE, fg=TEXT, font=font(13, True)).pack(anchor="w")
        tk.Label(inner, text="Characters, Perks, Equipment and Add-Ons are always there. Add types of your own, "
                             "for example Maps: they get their own All list and tag, and you can choose them in "
                             "resource files, lists and gamemodes (Gameplay > Resource Types).",
                 bg=SURFACE, fg=MUTED, font=font(11), justify="left",
                 wraplength=px(440)).pack(anchor="w", pady=(px(2), px(8)))
        # Filled with one row per type by refresh_types_card (resource_window.py).
        self.types_box = tk.Frame(inner, bg=SURFACE)
        self.types_box.pack(fill="x")
        self.type_button = RoundButton(inner, "Add Type\u2026", self.add_type, "primary", width=px(140),
                                       height=px(38), size=11, canvas_bg=SURFACE)
        self.type_button.pack(anchor="w", pady=(px(6), 0))
        self.refresh_types_card()
        return card

    def mode_card(self, page, mode, title, text, switch=None, number=None, choice=None):
        """Builds one card of a gamemode for the Gameplay tab and returns it. The arguments
        after mode are explained at setting_cards in gamemodes.py."""
        card, inner = self.new_card(page)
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
