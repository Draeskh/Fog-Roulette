"""Fog Roulette - The big portrait and the completion bar, the two widgets that show the game.

WHAT THIS FILE IS FOR
1. StatsPanel: the completion card under the buttons (trophy, "12 / 40", percentage, animated
   bar), with little flags on the bar in Checkpoint Roulette. A gamemode creates it (build in
   roulette.py and checkpoint.py) and feeds it (update_progress).
2. PortraitView: the big character card with its name plate, the status chip, the small bar of
   the gamemode (wins, or the way to the next checkpoint), the round shortcut buttons and the
   animations (animations.py). app.py creates one.

HOW IT CONNECTS
What the shortcuts, the small bar and the texts say comes from the open gamemode (app.mode:
shortcuts, pick_shortcut, portrait_button, wins_bar, second_bar, status_text ... in
gamemodes.py). Everything is drawn on a tk.Canvas with pictures from graphics.py, as explained at the top of widgets.py,
where the general controls are.
"""
import math
import time
import tkinter as tk
import tkinter.font as tkfont
from PIL import Image, ImageTk
from . import theme
from .animations import Player, Stage, confetti
from .graphics import (RISK, _mask, alt_button_img, flag_img, frame_img, glow_img, gradient_strip,
                       nameplate_img, panel_metrics, rounded_img, shortcut_img, trophy_img,
                       wins_bar_img)
from .widgets import fit_text
from .theme import (ACCENT, ACCENT2, BG, BORDER, CARD, DIM, GOLD, GREEN, GREEN_DARK, LIFE_DARK,
                    LIFE_RED, MUTED, OFF_BAR_A, OFF_BAR_B, PANEL_HEIGHT, SURFACE, TEXT, font, lighten,
                    mix, px, rgb)


class StatsPanel(tk.Canvas):
    """Progress card with a big counter and an animated gradient bar.

    Shows "completed / total" characters of the active list and the percentage. Created by
    the gamemodes (build); their update_progress feeds it. The bar glides to a new value instead of jumping.
    Checkpoint Roulette adds little flags on the bar (set_flags).
    """

    def __init__(self, parent, extra=0):
        """parent: the frame it is placed in. extra: pixels of height more, for the flags."""
        super().__init__(parent, height=px(PANEL_HEIGHT) + extra, bg=BG, highlightthickness=0)
        self.done = self.total = 0
        self.enabled = True                       # greyed out while completion is switched off
        # target: where the bar should end up (0..1); shown: where it is drawn right now
        self.target = self.shown = 0.0
        self.job = None                           # the after() id of the running animation
        self._refs = []                           # card, trophy (drawn by redraw)
        self._bar_refs = []                       # track and fill (drawn by draw_bar)
        self.flags, self._flag_refs = [], []      # the checkpoints (set_flags) and their pictures
        self.lit = {}                             # position of a flag: when it was reached
        self.flag_job = None                      # the after() id of the lighting-up animation
        # Used to measure the width of the big number; must match count_font in panel_metrics
        self.f_big = tkfont.Font(font=font(22, True))
        self.bind("<Configure>", lambda e: self.redraw())

    def set_enabled(self, on):
        """on=False greys the panel out (completion tracking switched off in Settings)."""
        if bool(on) != self.enabled:
            self.enabled = bool(on)
            self.redraw()

    def set_progress(self, done, total):
        """Shows `done` of `total` and starts the bar's glide to the new value. Nothing
        happens when both are unchanged (refresh_all calls this often)."""
        if (done, total) == (self.done, self.total):
            return
        self.done, self.total = done, total
        self.target = done / total if total else 0.0
        self.redraw()
        self.animate()

    def set_flags(self, flags, light_up=False):
        """Little flags on the bar: [(completed characters, reached?)]. light_up: the last reached
        one was reached just now."""
        if flags == self.flags and not light_up:
            return
        reached = [at for at, is_reached in flags if is_reached]
        self.lit = {reached[-1]: time.monotonic()} if light_up and reached else {}
        self.flags = flags
        self.draw_flags()

    def draw_flags(self):
        """Draws the flags (items tagged "flag"): green when reached, grey before. A flag that
        was just reached grows, shines white and goes back to its normal size. Where the flags
        would touch each other, only every second, third ... one is drawn, but always the last
        one that was reached."""
        if self.flag_job:
            self.after_cancel(self.flag_job)
            self.flag_job = None
        self.delete("flag")
        x, y, bw, bh = self.bar_geometry()
        if bw < 20 or not self.total:
            return
        refs, shown, now, moving = [], [], time.monotonic(), False
        newest = max((at for at, reached in self.flags if reached), default=None)
        for at, reached in self.flags:
            fx = x + round(bw * at / self.total)
            if shown and fx - shown[-1][0] < px(12):
                if at != newest:
                    continue
                shown.pop()
            shown.append((fx, at, reached))
        for fx, at, reached in shown:
            p = min(1.0, (now - self.lit[at]) / 0.9) if at in self.lit else 1.0
            glow = math.sin(math.pi * p) if p < 1 else 0.0
            moving = moving or p < 1
            size = round(px(17) * (1 + 0.7 * glow))
            colour = mix(GREEN, "#ffffff", 0.75 * glow) if reached else DIM
            # Outside the cache while it moves: those pictures are shown once.
            img = (flag_img if p >= 1 else flag_img.__wrapped__)(size, colour)
            refs.append(img)
            self.create_image(fx, y + bh, image=img, anchor="sw", tags="flag")
        self._flag_refs = refs
        if moving:
            self.flag_job = self.after(16, self.draw_flags)

    def animate(self):
        """One animation frame of the bar; repeats every 16 ms (about 60 frames a second).

        Each frame moves the bar 16 % of the remaining way, so it starts fast and slows down
        at the end. It stops once it is closer than 0.2 % to the target. Any animation that is
        still running is cancelled first, so two loops never run at the same time.
        """
        if self.job:
            self.after_cancel(self.job)
            self.job = None
        diff = self.target - self.shown
        if abs(diff) < 0.002:
            self.shown = self.target
            self.draw_bar()
            return
        self.shown += diff * 0.16
        self.draw_bar()
        self.job = self.after(16, self.animate)

    def bar_geometry(self):
        """(x, y, width, height) of the bar, from the shared panel_metrics layout."""
        w, h = self.winfo_width(), self.winfo_height()
        m = panel_metrics(h)
        return m["pad"], m["bar_y"], w - 2 * m["pad"], m["bar_h"]

    def redraw(self):
        """Draws the whole card again: background, trophy, counter, percentage and the bar."""
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 50:
            return                                # not laid out yet
        m = panel_metrics(h)
        self._refs = [rounded_img(w, h, px(20), SURFACE, BORDER, 1),
                      trophy_img(m["icon"], GOLD if self.enabled else DIM)]   # a trophy: it is about winning
        self.create_image(0, 0, image=self._refs[0], anchor="nw")
        self.create_image(m["pad"], m["cy"], image=self._refs[1], anchor="w")
        x1 = m["pad"] + m["icon"] + m["gap"] + px(2)
        on = self.enabled
        # anchor "sw": both numbers stand on the same baseline (see LivesPanel.redraw)
        self.create_text(x1, m["base"], text=str(self.done), anchor="sw", fill=TEXT if on else DIM,
                         font=m["count_font"])
        x2 = x1 + self.f_big.measure(str(self.done)) + px(4)
        self.create_text(x2, m["base"] - px(2), text=f"/ {self.total}", anchor="sw",
                         fill=MUTED if on else DIM, font=m["small_font"])
        pct = int(round(100 * self.done / self.total)) if self.total else 0
        self.create_text(w - m["pad"], m["base"], text=f"{pct}%", anchor="se",
                         fill=ACCENT2 if on else DIM, font=m["count_font"])
        self.draw_bar()
        self.draw_flags()

    def draw_bar(self):
        """Draws only the bar (items tagged "bar"), at the value in self.shown.

        Called on every animation frame, so the rest of the card is left as it is.
        """
        self.delete("bar")
        x, y, bw, bh = self.bar_geometry()
        if bw < 20:
            return
        track = rounded_img(bw, bh, bh // 2, "#2c2c30")
        refs = [track]
        self.create_image(x, y, image=track, anchor="nw", tags="bar")
        if self.shown > 0.001:
            fw = max(int(bw * self.shown), bh)    # at least as wide as high (round ends)
            # Not taken from the lru_cache like gradient_rounded: the width changes on every
            # frame, so caching would only fill the cache with pictures used once.
            # _mask is drawn larger (supersampled) and scaled down for smooth round ends.
            fill = gradient_strip(fw, bh, *((ACCENT, ACCENT2) if self.enabled else (OFF_BAR_A, OFF_BAR_B))).convert("RGBA")
            fill.putalpha(_mask(fw, bh, bh // 2).resize((fw, bh), Image.LANCZOS))
            photo = ImageTk.PhotoImage(fill)
            refs.append(photo)
            self.create_image(x, y, image=photo, anchor="nw", tags="bar")
        # Replaced only now, after the new pictures are on the canvas
        self._bar_refs = refs
        self.tag_raise("flag")


WINS_BAR_SECONDS = 0.7     # how long the wins bar moves after a win or a lost win


class PortraitView(tk.Canvas):
    """The big card showing the currently selected character.

    Draws the picture in a coloured frame with a glow, the name plate, a status "chip"
    (Completed / Not completed yet / ROLLING...), the styles button (top right, when the
    character has alternate pictures) and two small shortcut buttons (lower right) of
    the open gamemode (Roulette: lives and completion tracking on or off). Gamemodes that count
    wins get a small bar with them under the chip (wins_bar in gamemodes.py), and Checkpoint
    Roulette can have a second one below it (second_bar) and the Set Checkpoint button above the
    shortcuts (portrait_button). Also
    plays the animations for a selected or completed character (animate, animations.py), the
    confetti of earlier versions (burst) and the short animation of the wins bar (wins_changed).
    In Loadout Randomizer it also has small cards: perks in a row below the name plate and add-ons
    on top of each other to the right (cards in gamemodes.py; loadout_layout, draw_cards).
    grid.show_character calls show(); everything is drawn in redraw().
    """
    # How many sized pictures the card keeps (self.sized_images). 80: one roll shows up to
    # about 64 (glow and frame in each tick colour); a smaller store would throw them away
    # before the next roll could use them again, and every roll step would redraw them.
    SIZED_MAX = 80

    def __init__(self, parent, app):
        """parent: the frame it is placed in. app: the main window (pictures, names, menus)."""
        super().__init__(parent, bg=BG, highlightthickness=0)
        self.app = app
        self.name = None
        self.mode = "empty"                        # "empty", "open", "done" or "rolling"
        self.colors = (BORDER, BORDER)             # the two frame colours
        self.refs = []
        self.f_name = tkfont.Font(font=font(21, True))   # to measure the name
        self.f_chip = tkfont.Font(font=font(12, True))   # to measure the status text
        self.f_small = tkfont.Font(font=font(9, True))    # the names of the small cards
        self.f_bar = tkfont.Font(font=font(11, True))     # the text on the wins bar
        self.alt_rect = None                       # where the styles button is (when shown)
        self.small_tiles = {}                      # the pictures of the small cards: (id, size ...) -> it
        self.sized_images = {}                     # its own size-dependent pictures (see redraw)
        self.short_rects = {}                      # "lives" / "completion" shortcut buttons
        self.short_hover = None                    # the shortcut under the mouse, or None
        self.bar_at, self.bar_img = (0, 0), None   # centre and picture of the wins bar
        # The animations for a selected or completed character (animations.py). They lie above
        # the pictures with the tag "base" and below the name plate and the buttons.
        self.player = Player(self, restack=lambda: self.tag_raise("anim", "base"))
        self.parts = None                          # the pictures of the portrait (see redraw)
        self.anim_for = None                       # what the running animation shows (look)
        self.second_at, self.second_img = (0, 0), None     # the same for the bar below it (second_bar)
        self.second_anim = None                    # like win_anim, for that one
        self.win_anim = None                       # wins bar: (start time, character, wins, +1 or -1)
        self.bind("<Configure>", lambda e: self.redraw())
        self.bind("<Button-1>", self.on_click)
        self.bind("<Motion>", self.on_motion)
        self.bind("<Leave>", lambda e: self.set_short_hover(None))

    def show(self, name, mode, colors):
        """Shows a character. name: None for the empty card. mode: see self.mode.

        colors: (colour 1, colour 2) of the frame and the name plate. Called by
        grid.show_character and, on every roll step, by game.roll_tick.
        """
        self.name, self.mode, self.colors = name, mode, colors
        self.redraw()

    def over_alt(self, x, y):
        """True when (x, y) is on the styles button."""
        r = self.alt_rect
        return bool(r and r[0] <= x <= r[2] and r[1] <= y <= r[3])

    def over_short(self, x, y):
        """The kind of the shortcut button at (x, y), e.g. "lives" (the gamemode's shortcuts, or
        its portrait_button; "pick": how characters are chosen), or None."""
        for kind, r in self.short_rects.items():
            if r[0] <= x <= r[2] and r[1] <= y <= r[3]:
                return kind
        return None

    def set_short_hover(self, kind):
        """Highlights the shortcut button under the mouse (redraws only on a change)."""
        if kind != self.short_hover:
            self.short_hover = kind
            self.redraw()

    def on_motion(self, event):
        """Mouse moved: hand cursor over the buttons, and the shortcut hover highlight."""
        kind = self.over_short(event.x, event.y)
        self.configure(cursor="hand2" if kind or self.over_alt(event.x, event.y) else "")
        self.set_short_hover(kind)

    def on_click(self, event):
        """Left click: a shortcut button switches its feature (the gamemode's toggle_shortcut; also for
        the small cards and their locks);
        the styles button opens the style menu just below it (locations.open_style_menu)."""
        kind = None if self.over_alt(event.x, event.y) else self.over_short(event.x, event.y)
        if kind == "pick":
            self.app.mode.next_picking()
            return
        if kind:
            self.app.mode.toggle_shortcut(kind)
            return
        if self.name and self.over_alt(event.x, event.y):
            # winfo_rootx/y: where this canvas is on the screen; the menu needs screen
            # coordinates
            self.app.open_style_menu(self.name, self.winfo_rootx() + self.alt_rect[0],
                                     self.winfo_rooty() + self.alt_rect[3] + px(4))

    def loadout_layout(self, w, h):
        """The places of a loadout on a canvas of w x h, as a dict: size, cx and top of the portrait
        (as in geometry_for); addon and perk: the picture size of the small cards, with _text: how
        wide their names can be; boxes: {key of a
        place: (x, y)} of their upper left corners; repeat: those of the two repetition buttons (above
        the shortcuts for the perks, next to the lower add-on for the add-ons); name_y: the centre of the name plate; chip_y: that
        of the status chip. From top to bottom: portrait with the add-ons at its side, name plate, perks,
        chip, wins bar."""
        gap, side, text = px(10), px(20), px(15)
        # The room for the wins bar is always kept: without it, the button above the shortcuts would
        # touch the last perk.
        bar, button = px(34), px(30) + px(6)
        perk = int(max(px(40), min((w - 2 * side - 3 * gap) / 4, h * .15, px(92))))
        below = px(60) + perk + text + px(10) + px(30) + bar + px(12)
        size = int(max(px(48), min(h - px(14) - below, w - px(36) - gap - px(100) - button, px(320))))
        frame = size + px(8)
        addon = int(max(px(24), min(px(100), (frame - gap) / 2 - text)))
        column, cell = max(addon, px(90)), (w - 2 * side) // 4     # so wide the names can be
        right = max(column, (column + addon) // 2 + button)         # with the button next to the add-ons
        x0 = (w - frame - gap - right) // 2
        top = max(px(12), (h - below - size) // 2)
        name_y = top + size + px(34)
        perk_y = name_y + px(28)
        boxes = {f"perks{i}": (side + i * cell + (cell - perk) // 2, perk_y) for i in range(4)}
        for i in range(2):
            boxes[f"addons{i}"] = (x0 + frame + gap + (column - addon) // 2, top - px(4) + i * (addon + text + gap))
        x, y = boxes["addons1"]
        repeat = {"perks": (w - px(14) - px(30), h - px(14) - 2 * px(30) - px(8)),
                  "addons": (x + addon + px(6), y + addon - px(30))}
        return {"repeat": repeat, "size": size, "cx": x0 + frame // 2, "top": top, "perk": perk, "addon": addon, "boxes": boxes,
                "perk_text": cell - px(6), "addon_text": column + px(4),
                "name_y": name_y, "chip_y": perk_y + perk + text + px(22)}

    def small_tile(self, name, size):
        """The picture of a small card (kept: a roll shows the same ones many times)."""
        key = (name, size, self.app.style_of(name))
        if key not in self.small_tiles:
            if len(self.small_tiles) > 400:
                self.small_tiles.clear()
            self.small_tiles[key] = ImageTk.PhotoImage(self.app.make_tile(name, size, px(9), fast=True))
        return self.small_tiles[key]

    def draw_cards(self, cards, place, add):
        """Draws the small cards of a loadout and the lock on the portrait. cards: see cards in
        gamemodes.py; place: loadout_layout; add: the helper of redraw. The cards of the slot whose list
        is in the grid have a bright frame."""
        mode = self.app.mode

        def draw_lock(key, x, y, closed, card):
            """The little lock with its lower right corner at (x, y) on a card of this size."""
            lock = int(max(px(17), min(px(26), card * .36)))
            kind = f"lock:{key}"
            self.short_rects[kind] = (x - lock, y - lock, x, y)
            add(shortcut_img("required", lock, closed, self.short_hover == kind), x, y, "se")
        for slot, row in cards.items():
            size = place["perk"] if slot == "perks" else place["addon"]
            wide = place["perk_text"] if slot == "perks" else place["addon_text"]
            edge = ACCENT2 if mode.focus == slot else mix(ACCENT2, BORDER, .5) \
                if self.short_hover == f"focus:{slot}" else BORDER
            kind, picture, on = mode.repeat_shortcut(slot)
            (x, y), ss = place["repeat"][slot], px(30)
            self.short_rects[kind] = (x, y, x + ss, y + ss)
            add(shortcut_img(picture, ss, on, self.short_hover == kind), x, y, "nw")
            nothing = mode.nothing_fits(slot)
            for name, closed, key in row:
                x, y = place["boxes"][key]
                add(rounded_img(size, size, px(11), CARD, edge, px(2)), x, y, "nw")
                if name:
                    add(self.small_tile(name, size - px(8)), x + px(4), y + px(4), "nw")
                    text = fit_text(self.app.shown_name(name), self.f_small, wide)
                    self.create_text(x + size / 2, y + size + px(8), text=text, fill=TEXT, font=font(9, True),
                                     tags="ui")
                    if self.mode != "rolling" or closed:
                        draw_lock(key, x + size - px(1), y + size - px(1), closed, size)
                else:
                    self.create_text(x + size / 2, y + size / 2, text="?", fill=DIM, tags="ui",
                                     font=(theme.FONT_FAMILY, -int(size * .4), "bold"))
                    if nothing:
                        self.create_text(x + size / 2, y + size + px(8), text="None Available", fill=DIM,
                                         font=font(9, True), tags="ui")
        if self.name and (self.mode != "rolling" or mode.main_locked()):
            half = place["size"] // 2
            draw_lock("main", place["cx"] + half - px(2), place["top"] + 2 * half - px(2), mode.main_locked(),
                      place["size"])
        # Last, because the first one found counts (over_short): the locks lie on these.
        for slot, row in cards.items():
            size = place["perk"] if slot == "perks" else place["addon"]
            boxes = [place["boxes"][key] for _name, _closed, key in row]
            self.short_rects[f"focus:{slot}"] = (min(x for x, _y in boxes), min(y for _x, y in boxes),
                                                 max(x for x, _y in boxes) + size,
                                                 max(y for _x, y in boxes) + size + px(15))
        half = place["size"] // 2
        self.short_rects["focus:main"] = (place["cx"] - half, place["top"], place["cx"] + half,
                                          place["top"] + 2 * half)

    def geometry_for(self, w, h):
        """For a canvas of w x h: (picture size, centre x, top y of the picture).

        The picture is at least 48 px and at most 340 px, keeps 32 px free on each side, and
        leaves room below it for the name plate, the status chip and (when the gamemode has one)
        the wins bar and a second one. The whole block (picture + name + chip + bar) is centred vertically. Used by redraw and burst.
        """
        if self.app.mode.cards():
            place = self.loadout_layout(w, h)
            return place["size"], place["cx"], place["top"]
        # The portrait shrinks to whatever height is left (with room for name + status below)
        bar = px(36) if self.app.mode.wins_bar(None) else 0
        if self.app.mode.second_bar():
            bar += px(34)
        size = int(max(px(48), min(w - px(64), h - px(124) - bar, px(340))))
        content = size + px(100) + bar   # portrait + name + status chip + wins bar
        return size, w // 2, max(px(12), (h - content) // 2)

    def redraw(self):
        """Draws the whole card again at its current size and state.

        Called on resize, by show(), when the shortcut hover changes, and by the gamemode when
        lives are switched on or off. Only items tagged "ui" are deleted, so confetti that
        is flying right now is not interrupted.
        """
        self.delete("ui")
        w, h = self.winfo_width(), self.winfo_height()
        if w < px(100) or h < px(110):
            return                                 # too small (or not laid out yet)
        self.refs = []
        self.alt_rect = None
        self.short_rects = {}

        def add(img, x, y, anchor="center", tags="ui"):
            """Puts a picture on the canvas (tagged "ui") and keeps it alive in self.refs."""
            self.refs.append(img)
            self.create_image(x, y, image=img, anchor=anchor, tags=tags)
            return img
        base = ("ui", "base")                      # what an animation covers

        own = {}                                   # pictures that depend on the window size

        def sized(fn, *args):
            """Made without the shared cache, which would keep one big picture per window size
            (memory would grow with every resize); the last ones are kept here.

            fn is one of graphics.py's lru_cache functions. fn.__wrapped__ is the original
            function without the cache (lru_cache stores it there), so calling it draws a
            fresh picture without storing it in the shared cache.
            """
            key = (fn.__name__,) + args
            img = self.sized_images.get(key) or fn.__wrapped__(*args)
            own[key] = img
            return img

        card = add(sized(rounded_img, w, h, px(24), SURFACE, BORDER, 1), 0, 0, "nw", base)
        size, cx, top = self.geometry_for(w, h)
        cards = self.app.mode.cards()
        place = self.loadout_layout(w, h) if cards else None
        cy = top + size // 2
        outer = size + px(8)                       # picture frame: ring + dark mat + picture
        ow, gap = px(4), px(5)                     # ring width, mat width
        inner = max(outer - 2 * (ow + gap), px(20))   # the picture inside the frame
        glow = None
        if self.mode != "empty":
            glow, _ = sized(glow_img, outer, outer, px(24), self.colors[0], px(28))
            add(glow, cx, cy, tags=base)
        frame = add(sized(frame_img, outer, px(24), ow, gap, *self.colors), cx, cy, tags=base)
        if self.name:
            # From the window's own small cache of portrait pictures (grid.get_tile)
            tile = add(self.app.get_tile(self.name, inner), cx, cy, tags=base)
            self.parts = (card, glow, frame, tile, cx, cy, ow)
        else:
            self.parts = None
            add(sized(rounded_img, inner, inner, px(15), CARD), cx, cy)
            # A negative font size means pixels instead of points: the "?" is 45 % of the
            # picture size
            self.create_text(cx, cy, text="?", fill=DIM, font=(theme.FONT_FAMILY, -int(size * .45), "bold"),
                             tags="ui")

        title = self.app.shown_name(self.name) if self.name else "Ready?"
        ny = top + size + px(34)                    # centre of the name plate
        if cards:
            cx = w // 2                             # from here on everything is in the middle
        ph = px(42)                                 # name plate, tinted like the picture frame
        # As wide as the name plus room for the rivets, at least 170 px, at most the card
        # (narrower when the button above the shortcuts would touch it).
        ss, button = px(30), self.app.mode.portrait_button()
        bw, bh = 2 * ss + px(8), px(38)             # as wide as two shortcuts
        bx, by = w - px(14) - bw, h - px(14) - 2 * (ss + px(8)) - bh
        free = px(24) if not button or ny + ph // 2 < by else 2 * (px(14) + bw + px(8))
        pw = int(min(w - free, max(px(170), self.f_name.measure(title) + px(84))))
        add(nameplate_img(pw, ph, px(11), self.colors[0], self.colors[1], px(3)), cx, ny)
        tw = pw - 2 * (px(16) + px(12))             # text width: the plate minus both ends
        # Font sizes 21 down to 12 are tried (range stops before 11)
        shown, sz = self.app.fit.fit(title, tw, list(range(21, 11, -1)), bold=True)
        self.create_text(cx, ny - px(2), text=shown, fill=TEXT, font=font(sz, True), tags="ui")
        if self.name and self.mode != "rolling" and self.app.alternates.get(self.name):
            bs = px(38)                             # styles button in the top right corner
            bx, by = w - px(16) - bs, px(16)
            if cards:                               # there are the add-ons: on the portrait instead
                bx, by = place["cx"] - size // 2, top
            self.alt_rect = (bx, by, bx + bs, by + bs)   # remembered for clicks (over_alt)
            add(alt_button_img(bs, bool(self.app.style_of(self.name))), bx, by, "nw")

        # The status chip below the name
        if self.mode == "rolling":
            text, fg = "ROLLING...", self.colors[0]
        elif self.mode == "done":
            text, fg = self.app.mode.status_text(True), RISK if self.app.mode.risk_shown(self.name) else GREEN
        elif self.mode == "open":
            text, fg = self.app.mode.status_text(False), MUTED
        else:
            if self.app.mode.playing:
                text = self.app.mode.empty_text()
            elif self.app.all_files:
                text = "Everything is excluded"
            elif self.app.open_game:
                text = "Nothing of this game"
            else:
                text = "Add a resource location in Settings"
            fg = MUTED
        # style_entry is (style label, picture source, own name, ...) or None. When the
        # chosen style has no name of its own, the name plate shows the normal name, so the
        # style's label is added to the chip instead ("\u00b7" is a middle dot).
        entry = self.app.style_entry(self.name) if self.name else None
        if entry and not entry[2] and self.mode in ("open", "done"):
            text += f"  \u00b7  {entry[0]}"
        # Grey text on a plain chip; coloured text on a lightly tinted chip
        chip_fill = CARD if fg == MUTED else mix(fg, SURFACE, 0.82)
        cw, ch = self.f_chip.measure(text) + px(34), px(30)
        cyy = place["chip_y"] if cards else ny + px(46)
        add(rounded_img(cw, ch, ch // 2, chip_fill), cx, cyy)
        self.create_text(cx, cyy, text=text, fill=fg, font=font(12, True), tags="ui")
        wins = self.app.mode.wins_bar(self.name)
        if wins:                                   # the wins bar, like a second chip below it
            self.bar_at = (cx, cyy + px(34))
            self.second_at = (cx, self.bar_at[1] + px(34))
            self.draw_wins_bar(wins)
            self.draw_second_bar()
        if button:                                 # Set Checkpoint, above the four shortcuts
            kind, label, on = button
            fill, fg = (lighten(GREEN_DARK, .14 if self.short_hover == kind else 0), TEXT) if on else (CARD, DIM)
            add(rounded_img(bw, bh, px(10), fill), bx, by, "nw")
            self.create_text(bx + bw / 2, by + bh / 2, text=label, fill=fg, font=font(9, True),
                             justify="center", tags="ui")
            if on:
                self.short_rects[kind] = (bx, by, bx + bw, by + bh)
        # The gamemode's shortcut buttons: 30 px, 14 px from the lower-right corner, 8 px apart,
        # drawn from right to left (Roulette: the trophy on the right, the heart to its left).
        # More than three would reach into the wins bar: then there are two in each row.
        pick = self.app.mode.pick_shortcut()
        if pick:                                   # lower left corner: how characters are chosen
            sx, sy = px(14), h - px(14) - ss
            self.short_rects["pick"] = (sx, sy, sx + ss, sy + ss)
            add(shortcut_img(pick, ss, True, self.short_hover == "pick"), sx, sy, "nw")
            side = self.app.mode.side_shortcut()
            if side:
                kind, picture, on = side
                sx += ss + px(8)
                self.short_rects[kind] = (sx, sy, sx + ss, sy + ss)
                add(shortcut_img(picture, ss, on, self.short_hover == kind), sx, sy, "nw")
        shortcuts = self.app.mode.shortcuts()
        if cards:                                  # two of them in the lower left corner
            sx, sy = px(14), h - px(14) - ss
            for kind, on in shortcuts[2:]:
                self.short_rects[kind] = (sx, sy, sx + ss, sy + ss)
                add(shortcut_img(kind, ss, bool(on), self.short_hover == kind), sx, sy, "nw")
                sx += ss + px(8)
            shortcuts = shortcuts[:2]
        in_row = 3 if len(shortcuts) <= 3 else 2
        sx, sy = w - px(14) - ss, h - px(14) - ss     # shortcuts, lower right
        for i, (kind, on) in enumerate(shortcuts):
            if i and i % in_row == 0:              # the next row, above
                sx, sy = w - px(14) - ss, sy - ss - px(8)
            self.short_rects[kind] = (sx, sy, sx + ss, sy + ss)
            add(shortcut_img(kind, ss, bool(on), self.short_hover == kind), sx, sy, "nw")
            sx -= ss + px(8)
        if cards:
            self.draw_cards(cards, place, add)
        # sized_images works as a small "least recently used" store: dicts keep the order in
        # which keys were added, so popping a key and adding it again moves it to the end,
        # and the first key is always the oldest one.
        for key, img in own.items():               # keep this redraw's pictures (newest last) and a
            self.sized_images.pop(key, None)       # few older ones, e.g. the colours of a roll
            self.sized_images[key] = img
        while len(self.sized_images) > self.SIZED_MAX:
            self.sized_images.pop(next(iter(self.sized_images)))
        if self.player.running:                    # it goes on if the portrait is still the same
            if self.anim_for == self.look():
                self.tag_raise("anim", "base")
            else:
                self.player.stop()
        self.tag_raise("confetti")                 # flying confetti stays on top of the card

    def look(self):
        """Everything that changes how the framed portrait looks."""
        return (self.name, self.mode, self.colors, self.winfo_width(), self.winfo_height(),
                self.app.style_of(self.name) if self.name else None)

    def animate(self, key, speed=1.0):
        """Plays an animation of animations.py on the portrait. key: see EFFECTS there; speed 2 =
        twice as fast. Returns its length in seconds (0 when there is no portrait)."""
        if not self.parts:
            return 0
        card, glow, frame, tile, cx, cy, ow = self.parts
        size = frame.width()
        # The part of the card around the portrait, not quite up to the card's border.
        room = size // 2 + px(80)
        x0, y0 = max(2, cx - room), max(2, cy - room)
        x1, y1 = min(card.width() - 2, cx + room), min(card.height() - 2, cy + room)
        # getimage turns the pictures on the canvas back into Pillow images.
        back = Image.new("RGBA", (x1 - x0, y1 - y0), rgb(BG) + (255,))
        back.alpha_composite(ImageTk.getimage(card).crop((x0, y0, x1, y1)))
        if glow is not None:
            left, top = cx - glow.width() // 2, cy - glow.height() // 2
            back.alpha_composite(ImageTk.getimage(glow).crop((x0 - left, y0 - top, x1 - left, y1 - top)))
        framed = ImageTk.getimage(frame)
        n = tile.width()
        framed.alpha_composite(ImageTk.getimage(tile), ((size - n) // 2, (size - n) // 2))
        stage = Stage(back.convert("RGB"), framed, cx - x0, cy - y0, px(24), ow)
        self.anim_for = self.look()
        return self.player.play(key, stage, x0, y0, speed)

    def flash_shortcut(self, kind, times=2):
        """Lights the shortcut button `kind` up briefly, `times` times, to point at it (the
        padlock, when it does not allow a click on a card)."""
        self.short_hover = kind
        self.redraw()

        def off():
            """Back to normal, and once more if there are flashes left."""
            self.short_hover = None
            self.redraw()
            if times > 1:
                self.after(130, lambda: self.flash_shortcut(kind, times - 1))
        self.after(170, off)

    def draw_wins_bar(self, wins):
        """Draws the wins bar at self.bar_at. wins: (wins, wins needed)."""
        label = self.app.mode.wins_bar_text(*wins)
        self.bar_img = self.draw_bar("winsbar", self.bar_at, wins, label, self.win_anim)

    def draw_second_bar(self):
        """Draws the bar below it at self.second_at, when the gamemode has one (second_bar)."""
        self.delete("secondbar")
        bar = self.app.mode.second_bar()
        if bar:
            self.second_img = self.draw_bar("secondbar", self.second_at, bar[:2], bar[2], self.second_anim)

    def draw_bar(self, tag, at, values, label, anim):
        """Draws one of the two small bars (its canvas items get this tag) and returns its picture,
        which the caller has to keep. at: its centre. values: (value, maximum). anim: win_anim or
        second_anim.

        Right after a change (wins_changed) it is drawn in motion. A win: the new part fills up,
        the whole bar lights up and swells a little, and "+1" rises next to it and fades. A
        lost win: the part drains away, the bar turns red and trembles, and "-1" sinks down (or
        more, when a loss in Checkpoint Roulette takes several characters).
        """
        self.delete(tag)
        (cx, by), (have, needed) = at, values
        bw, bh = max(px(138), self.f_bar.measure(label) + px(26)), px(26)
        c1, c2 = (GREEN_DARK, GREEN) if have >= needed else (ACCENT, ACCENT2)
        p = self.win_progress(have, anim)
        if p is None:
            img = wins_bar_img(bw, bh, have, needed, c1, c2)
        else:
            fill = 1 - (1 - min(1.0, p / 0.55)) ** 3           # quick at first, then slower
            glow = math.sin(math.pi * p)                       # up and down again: 0, 1, 0
            if anim[3] > 0:
                shown, grow, dx = have - 1 + fill, glow, 0
                c1, c2 = lighten(c1, .4 * glow), lighten(c2, .4 * glow)
                sign, colour, y = "+1", ACCENT2, by - round(px(20) * p)
            else:
                lost = -anim[3]
                shown, grow, dx = have + lost * (1 - fill), 0, round(math.sin(p * 40) * px(4) * (1 - p) ** 2)
                red = min(1.0, (1 - p) * 1.6)                  # red at once, then slowly normal
                c1, c2 = mix(c1, LIFE_DARK, red), mix(c2, LIFE_RED, red)
                sign, colour, y = f"\u2212{lost}", LIFE_RED, by - px(6) + round(px(18) * p)
            # __wrapped__: the function without its cache; these in-between pictures are
            # shown for one frame only.
            img = wins_bar_img.__wrapped__(bw + 2 * round(px(5) * grow), bh + 2 * round(px(2) * grow),
                                           shown, needed, c1, c2)
            self.create_text(cx - bw // 2 - px(24), y, text=sign, font=font(14, True),
                             fill=mix(colour, SURFACE, max(0.0, p - .5) * 2), tags=("ui", tag))
            cx += dx
        self.create_image(cx, by, image=img, tags=("ui", tag))
        self.create_text(cx, by, text=label,
                         fill=TEXT, font=font(11, True), tags=("ui", tag))
        return img

    def wins_changed(self, change, second=False):
        """The short animation of the wins bar: change +1 after a win that does not complete the
        character yet (a completed one gets the animation chosen in Settings instead), -1 when a
        loss took a win. In Checkpoint Roulette it counts characters, and a loss can take several. Called by the gamemode after the win was
        counted. second: the bar below it (second_bar). Without that bar nothing happens."""
        mode = self.app.mode
        bar = mode.second_bar() if second else mode.wins_bar(self.name)
        if not bar:
            return
        running = self.win_anim or self.second_anim
        anim = (time.monotonic(), self.name, bar[0], change)
        if second:
            self.second_anim = anim
        else:
            self.win_anim = anim
        if running is None:
            self._wins_step()

    def win_progress(self, have, anim):
        """How far the animation anim of a small bar is (0..1), or None when none is running. It
        ends early when another character or number is shown (a roll, Undo)."""
        if anim is None:
            return None
        start, name, wins, _change = anim
        p = (time.monotonic() - start) / WINS_BAR_SECONDS
        return p if p < 1 and (name, wins) == (self.name, have) else None

    def _wins_step(self):
        """One frame of the animations of the small bars; repeats every 16 ms until both are over."""
        wins, second = self.app.mode.wins_bar(self.name), self.app.mode.second_bar()
        if not wins or self.win_progress(wins[0], self.win_anim) is None:
            self.win_anim = None
        if not second or self.win_progress(second[0], self.second_anim) is None:
            self.second_anim = None
        if wins and self.find_withtag("winsbar"):
            self.draw_wins_bar(wins)
            self.draw_second_bar()
        if self.win_anim or self.second_anim:
            self.after(16, self._wins_step)

    def burst(self, moment):
        """Confetti out of the picture's centre (animations.confetti). Called by app.animate
        (game.py) while "Confetti (Legacy)" is chosen in Settings."""
        w, h = self.winfo_width(), self.winfo_height()
        if w < 100:
            return
        size, cx, top = self.geometry_for(w, h)
        confetti(self, cx, top + size // 2, moment, theme.SCALE)
