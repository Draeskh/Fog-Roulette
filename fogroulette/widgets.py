"""Fog Roulette - Custom widgets: buttons, slider, panels, the portrait, the title bar,
the loading window.

WHAT THIS FILE DOES
tkinter's own buttons and sliders look old-fashioned on Windows and cannot have rounded
corners or gradients. So every visible control of the app is "hand-drawn": each widget here
is a tk.Canvas (a blank drawing surface) on which pictures made with Pillow (graphics.py) and
some text are placed, and which reacts to the mouse itself.

MAIN PARTS (in the order they appear)
1. fit_text and FitFonts: shorten a text or pick a font size so a name fits its space.
2. LivesPanel: the lives counter (heart, "2 / 3", red bar).
3. Splash: the small loading window shown while the app starts.
4. RoundButton: the rounded buttons used everywhere (Roll, Won!, Settings, ...).
   DropDown: the menu that opens below a drop-down button, with rows as big as the button.
5. UndoBar: the floating "Excluded The Trapper  [Undo]" bar over the grid.
   Slider: the volume slider in Settings.
6. StatsPanel: the completion card (trophy, "12 / 40", percentage, animated bar).
7. PortraitView: the big character card with its name plate, status chip, the styles button,
   the two shortcut buttons (lives / completion) and the confetti.
8. The custom window frame: user32 (access to Windows functions), CaptionButton (minimize /
   maximize / close) and TitleBar (replaces the Windows title bar).

HOW IT CONNECTS
app.py creates most of these widgets when it builds the main window; settings.py, lists.py,
dialogs.py and locations.py create RoundButtons too; window.py uses TitleBar and user32;
dialogs.py uses user32. Widgets that need the app get it as `app` (the one FogRoulette main
window) and call its methods, e.g. app.get_tile (grid.py) for the portrait picture,
app.mode.toggle_shortcut (the open gamemode, gamemodes.py), app.open_style_menu (locations.py),
app.edge_hit / app.zoom (window.py). The pictures come from graphics.py, colours and sizes
from theme.py. This file does not import app.py, so there is no import loop.

IMPORTANT IDEAS FOR NEWCOMERS
- tk.Canvas: create_image / create_text / create_rectangle put "items" on it. Items can get
  "tags" (names), so delete("ui") removes only the items tagged "ui".
- A PhotoImage is a picture tkinter can show. tkinter does NOT keep it alive: when the last
  Python reference to it is gone, the picture turns blank on screen. So every widget keeps
  its pictures in a list or attribute (self.refs, self._img, ...). Many picture functions in
  graphics.py use functools.lru_cache: the function remembers its results for the same
  arguments and returns the stored picture instead of drawing it again. The cache has a size
  limit and can drop old pictures, which is another reason to keep our own references.
- Events: bind("<Button-1>", func) calls func(event) on a left click; event.x/event.y is the
  position inside the widget, event.x_root/event.y_root the position on the screen.
  "<Configure>" fires when the widget changes size, so the drawings are redone then.
- self.after(ms, func) calls func once, ms milliseconds later, on the main thread. Animations
  here (splash, progress bar, confetti) call after() again from inside func: a loop that
  runs every 16-20 ms (about 50-60 frames per second) without blocking the window.
- px(n) (theme.py) scales n pixels by the Windows display scaling (theme.SCALE).
- ctypes lets Python call functions inside Windows DLLs such as user32.dll. An HWND is the
  number Windows uses to identify a window.
"""
import math
import time
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk
from PIL import Image, ImageDraw, ImageTk
from .theme import ACCENT, ACCENT2, BG, BORDER, CARD, DIM, DISABLED_BG, DISABLED_FG, GOLD, GREEN, GREEN_DARK, HEAD_COLOR, LIFE_DARK, LIFE_RED, LIFE_ROSE, MUTED, OFF_BAR_A, OFF_BAR_B, PANEL_HEIGHT, SURFACE, TEXT, darken, font, lighten, mix, px, rgb
from .graphics import RISK, _mask, alt_button_img, caption_glyph, flag_img, frame_img, glow_img, gradient_rounded, gradient_strip, heart_img, knob_img, nameplate_img, panel_metrics, rounded_img, shortcut_img, trophy_img, wins_bar_img
from .animations import Player, Stage, confetti
from . import theme


def fit_text(text, fnt, maxw):
    """Returns `text`, cut short with "..." if needed so it is at most `maxw` pixels wide.

    fnt is a tkinter.font.Font; its measure() gives the width of a text in pixels. Letters
    are removed from the end one at a time until the text plus "\u2026" (the single
    character "...") fits. Used for list names on buttons and labels (grid.py, lists.py,
    locations.py) and by FitFonts as a last resort.
    """
    if fnt.measure(text) <= maxw:
        return text
    while text and fnt.measure(text + "\u2026") > maxw:
        text = text[:-1]
    return text + "\u2026"


class FitFonts:
    """Finds the font size at which a name fits its name plate, so names are not cut off.

    The app makes one of these (app.fit in app.py); the grid, the portrait and the headline in
    Settings use it.
    """

    def __init__(self):
        """Starts with an empty store of Font objects (see f)."""
        self.cache = {}

    def f(self, size, bold=False):
        """The tkinter Font for a size, made once and then reused.

        Font objects are needed to measure text. Making one for every measurement would be
        slow (fit() measures many times per name, for every card of the grid).
        """
        key = (size, bold)
        if key not in self.cache:
            self.cache[key] = tkfont.Font(font=font(size, bold))
        return self.cache[key]

    def fit(self, text, maxw, sizes, bold=False, two_line=()):
        """-> (text, size). Tries the sizes one after the other on one line; then, if
        two_line sizes are given, on two lines; only as a last resort cuts with ...

        maxw: the available width in pixels. sizes / two_line: font sizes, biggest first.
        The returned text contains "\\n" when it was split into two lines.
        """
        for sz in sizes:
            if self.f(sz, bold).measure(text) <= maxw:
                return text, sz
        if two_line:
            words = text.split(" ")
            # All possible places to break the line: between any two words. A single long
            # word is simply broken in the middle.
            if len(words) > 1:
                cands = [(" ".join(words[:i]), " ".join(words[i:])) for i in range(1, len(words))]
            else:
                cands = [(text[:len(text) // 2], text[len(text) // 2:])]
            # The best break is the one whose longer line is the shortest (the most even
            # split). It is chosen once, measured with the first two-line size.
            ref = self.f(two_line[0], bold)
            best = min(cands, key=lambda c: max(ref.measure(c[0]), ref.measure(c[1])))
            for sz in two_line:
                f = self.f(sz, bold)
                if max(f.measure(best[0]), f.measure(best[1])) <= maxw:
                    return best[0] + "\n" + best[1], sz
            # Even the smallest size is too wide: cut both lines with "..."
            f = self.f(two_line[-1], bold)
            return fit_text(best[0], f, maxw) + "\n" + fit_text(best[1], f, maxw), two_line[-1]
        return fit_text(text, self.f(sizes[-1], bold), maxw), sizes[-1]


class LivesPanel(tk.Canvas):
    """The lives counter under the buttons: a heart, "2 / 3" and a red progress bar.

    Created by a gamemode with lives (roulette.py); its refresh_lives feeds the panel with
    set_lives. A click opens the lives menu (restore a life / reset lives, open_lives_menu of
    the gamemode) just below the panel.
    It shares its layout with StatsPanel (graphics.panel_metrics), so both look like a pair.
    """

    def __init__(self, parent, mode):
        """parent: the frame it is placed in. mode: the gamemode (for the lives menu)."""
        super().__init__(parent, height=px(PANEL_HEIGHT), bg=BG, highlightthickness=0,
                         cursor="hand2")
        # refs: the PhotoImages currently drawn (kept alive, see the module docstring)
        self.left, self.total, self.refs = 0, 0, []
        self.enabled = True                       # greyed out while lives are switched off
        # Used to measure the width of the big number; must match count_font in panel_metrics
        self.f_count = tkfont.Font(font=font(22, True))
        self.bind("<Configure>", lambda e: self.redraw())
        # The menu opens at the panel's lower-left corner on the screen, 4 px below it
        self.bind("<Button-1>", lambda e: mode.open_lives_menu(self.winfo_rootx(),
                                                             self.winfo_rooty() + self.winfo_height() + px(4)))

    def set_lives(self, left, total, enabled=True):
        """Shows `left` of `total` lives; enabled=False greys the panel out.

        Called often (with every button update), so it only redraws when something changed.
        """
        if (left, total, enabled) != (self.left, self.total, self.enabled):
            self.left, self.total, self.enabled = left, total, enabled
            self.configure(cursor="hand2" if enabled else "")   # "" = the normal arrow
            self.redraw()

    def redraw(self):
        """Draws the whole panel again at its current size."""
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 90:
            return                                # not laid out yet (a new canvas is 1 px wide)
        m = panel_metrics(h)
        out = self.left <= 0
        on = self.enabled
        # Background card, then the heart (grey when no lives are left or lives are off)
        self.refs = [rounded_img(w, h, px(20), SURFACE, BORDER, 1),
                     heart_img(m["icon"] - px(3), LIFE_RED if on and not out else DIM)]
        self.create_image(0, 0, image=self.refs[0], anchor="nw")
        self.create_image(m["pad"], m["cy"], image=self.refs[1], anchor="w")
        x1 = m["pad"] + m["icon"] + m["gap"] + px(2)
        # anchor "sw": the text's lower-left corner sits on the baseline m["base"], so the big
        # number and the smaller "/ 3" line up at the bottom
        self.create_text(x1, m["base"], text=str(self.left), anchor="sw",
                         fill=(LIFE_RED if out else TEXT) if on else DIM, font=m["count_font"])
        x2 = x1 + self.f_count.measure(str(self.left)) + px(4)
        self.create_text(x2, m["base"] - px(2), text=f"/ {self.total}", anchor="sw",
                         fill=MUTED if on else DIM, font=m["small_font"])
        # The bar: a dark track, then the red fill on top for the lives that are left
        bx, bw, bh, by = m["pad"], w - 2 * m["pad"], m["bar_h"], m["bar_y"]
        self.refs.append(rounded_img(bw, bh, bh // 2, "#2c2c30"))
        self.create_image(bx, by, image=self.refs[-1], anchor="nw")
        fw = int(bw * self.left / self.total) if self.total else 0
        if fw >= 2:
            c1, c2 = (LIFE_DARK, LIFE_ROSE) if on else (OFF_BAR_A, OFF_BAR_B)
            # never narrower than it is high, or the rounded ends would not fit
            self.refs.append(gradient_rounded(max(fw, bh), bh, bh // 2, c1, c2))
            self.create_image(bx, by, image=self.refs[-1], anchor="nw")


class Splash(tk.Toplevel):
    """The little loading window: drifting fog, a pulsing ring and a progress bar.

    Created by app.py at start-up (before the main window is shown). The progress and the
    status text come from app.loading_state(). While the app is busy starting up, the main
    thread cannot run after() timers, so app.set_stage calls step() directly to keep the
    window updated. When everything is loaded, tick() calls app.finish_loading(), which
    shows the main window and calls close().
    """
    W, H = 520, 300                               # size before display scaling (see px)

    def __init__(self, app, center):
        """app: the main window. center: (x, y) on the screen to centre the splash on."""
        super().__init__(app)
        self.app = app
        self.closed = False
        self.w, self.h = px(self.W), px(self.H)
        # overrideredirect: no Windows frame and no title bar, just the bare window
        self.overrideredirect(True)
        self.configure(bg=BORDER)                 # a 1 px border all around
        # Keep the splash fully on the desktop, even when `center` is near a screen edge
        vx, vy, vw, vh = app.screen_bounds()
        x = int(max(vx, min(center[0] - self.w / 2, vx + vw - self.w)))
        y = int(max(vy, min(center[1] - self.h / 2, vy + vh - self.h)))
        self.geometry(f"{self.w}x{self.h}+{x}+{y}")   # "widthxheight+x+y"
        # The canvas is 2 px smaller and placed at (1, 1): the window's background colour
        # shows around it as the 1 px border
        iw, ih = self.w - 2, self.h - 2
        self.iw, self.ih = iw, ih
        self.cv = tk.Canvas(self, bg=BG, highlightthickness=0, width=iw, height=ih)
        self.cv.place(x=1, y=1)
        self.refs = []
        self.t0 = self.last = time.time()         # start time; time of the previous frame
        self.shown = 0.0                          # the progress the bar shows right now (0..1)
        cv = self.cv

        # fog
        # Four big blurred colour blobs. Per blob: position (as a fraction of the window),
        # size, colour, opacity (0-255) and drifting speed.
        self.blobs = []
        for fx, fy, size, color, alpha, speed in (
                (0.20, 0.30, 230, ACCENT, 70, 0.55), (0.82, 0.68, 260, LIFE_DARK, 62, 0.40),
                (0.55, 0.20, 190, ACCENT2, 44, 0.70), (0.38, 0.85, 200, "#5b5b66", 70, 0.50)):
            # corner radius = half the size: a circle, blurred into a soft cloud
            img, pad = glow_img(px(size), px(size), px(size) // 2, color, px(52), alpha)
            self.refs.append(img)
            item = cv.create_image(fx * iw, fy * ih, image=img)
            # (item, home x, home y, speed, phase); the phase differs per blob, so they do
            # not all move in step
            self.blobs.append((item, fx * iw, fy * ih, speed, fx * 7.0))

        # icon with two pulsing rings, the name and a short line
        self.cx, self.cy = iw // 2, px(76)
        # The rings start invisible (in the background colour); step() sizes and colours them
        self.rings = [cv.create_oval(0, 0, 1, 1, outline=BG, width=max(1, px(2))) for _ in range(2)]
        try:
            icon = ImageTk.PhotoImage(app.icon_source().resize((px(60), px(60)), Image.LANCZOS))
            self.refs.append(icon)
            cv.create_image(self.cx, self.cy, image=icon)
        except Exception:
            pass                                  # no icon is fine; the splash must not fail
        cv.create_text(self.cx, px(146), text="Fog Roulette", fill=HEAD_COLOR, font=font(26, True))
        cv.create_text(self.cx, px(176), text="Getting everything ready", fill=MUTED, font=font(11))

        # progress bar (its picture is rebuilt on every frame)
        # The fixed parts are prepared once here, so each frame only has to combine them
        self.bar_x = px(60)
        self.bar_w, self.bar_h = iw - 2 * px(60), px(10)
        self.bar_y = ih - px(70)
        bw, bh = self.bar_w, self.bar_h
        self.track = Image.new("RGBA", (bw, bh), rgb("#2c2c31") + (255,))   # the empty bar
        self.track_mask = self.pill_mask(bw, bh)
        # The fill: a left-to-right gradient. One row of pixels is computed, then stretched
        # to the bar's height (much faster than computing every pixel).
        row = Image.new("RGB", (bw, 1))
        a, b = rgb(ACCENT), rgb(ACCENT2)
        row.putdata([tuple(int(a[i] + (b[i] - a[i]) * x / max(bw - 1, 1)) for i in range(3))
                     for x in range(bw)])
        self.grad = row.resize((bw, bh)).convert("RGBA")
        # The shimmer: an 80 px white band whose opacity rises and falls like half a sine
        # wave (0 at the edges, at most 95 of 255 in the middle), so it has soft edges
        self.band_w = px(80)
        alpha_row = Image.new("L", (self.band_w, 1))
        alpha_row.putdata([int(95 * math.sin(math.pi * x / self.band_w)) for x in range(self.band_w)])
        white = Image.new("L", (self.band_w, bh), 255)
        self.band = Image.merge("RGBA", (white, white, white, alpha_row.resize((self.band_w, bh))))
        self.bar_item = cv.create_image(self.bar_x, self.bar_y, anchor="nw")
        self.status = cv.create_text(self.bar_x, self.bar_y + bh + px(16), anchor="w",
                                     text="Starting\u2026", fill=MUTED, font=font(11))
        # The status is cut with "..." to the bar's width minus room for the percentage, so
        # a long location or character name never runs into it.
        self.status_font = tkfont.Font(font=font(11))
        self.status_w = bw - px(56)
        self.percent = cv.create_text(self.bar_x + bw, self.bar_y + bh + px(16), anchor="e",
                                      text="0%", fill=TEXT, font=font(11, True))
        try:
            self.attributes("-topmost", True)     # stay above other windows while loading
        except tk.TclError:
            pass
        self.step()
        self.update()                             # show it right now, before start-up goes on
        app.update_corners(self)                  # Windows 11 rounded corners (window.py)
        self.after(20, self.tick)

    @staticmethod
    def pill_mask(w, h):
        """A w x h mask (white = visible) in the shape of a pill (fully rounded ends).

        Drawn 3 times bigger and then scaled down, which smooths the curved edges
        (antialiasing); Pillow's rounded_rectangle alone would give jagged edges.
        """
        m = Image.new("L", (w * 3, h * 3), 0)
        ImageDraw.Draw(m).rounded_rectangle([0, 0, w * 3 - 1, h * 3 - 1], radius=h * 3 // 2, fill=255)
        return m.resize((w, h), Image.LANCZOS)

    def bar_picture(self, frac, t):
        """The progress bar as a PhotoImage: filled to `frac` (0..1), with the shimmer at time t.

        Called on every frame by step().
        """
        bw, bh = self.bar_w, self.bar_h
        frame = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
        frame.paste(self.track, (0, 0), self.track_mask)
        fw = int(bw * max(0.0, min(1.0, frac)))
        if fw > bh:                               # a shorter fill would be thinner than round
            fill = self.grad.crop((0, 0, fw, bh))
            # The band travels from just left of the fill to just past its end, once every
            # 1 / 0.55 = about 1.8 seconds. sx is the band's left edge (negative = partly
            # outside on the left).
            span = fw + self.band_w
            sx = int(((t * 0.55) % 1.0) * span) - self.band_w          # the shimmer sweeps over the fill
            # Only the part of the band that lies over the fill is pasted
            src_x, dst_x = max(-sx, 0), max(sx, 0)
            vis = min(self.band_w - src_x, fw - dst_x)
            if vis > 0:
                fill.alpha_composite(self.band.crop((src_x, 0, src_x + vis, bh)), dest=(dst_x, 0))
            frame.paste(fill, (0, 0), self.pill_mask(fw, bh))
        return ImageTk.PhotoImage(frame)

    def step(self):
        """Draws one frame: moves the fog and the rings, updates the bar and the texts.

        Called every 20 ms by tick(), and directly by app.set_stage while start-up is busy.
        """
        now = time.time()
        dt, self.last = now - self.last, now      # seconds since the previous frame
        t = now - self.t0                         # seconds since the splash appeared
        target, text = self.app.loading_state()
        # The bar glides towards the real progress instead of jumping. Each frame it covers
        # a share of the remaining distance (1 - e^(-6 dt): about 11 % per 20 ms frame, the
        # same speed whatever the frame rate), plus a tiny steady push (2 % per second) so it
        # really arrives instead of only getting closer and closer forever.
        self.shown += (target - self.shown) * (1 - math.exp(-dt * 6.0)) + dt * 0.02
        self.shown = max(0.0, min(self.shown, target))   # never ahead of the real progress
        cv = self.cv
        for item, bx, by, speed, phase in self.blobs:
            # sin/cos make each blob drift in a slow oval around its home position
            cv.coords(item, bx + math.sin(t * speed + phase) * px(46),
                      by + math.cos(t * speed * 0.8 + phase) * px(22))
        for i, ring in enumerate(self.rings):
            # p goes from 0 to 1 every 1.7 seconds; the second ring is half a cycle behind.
            # The ring grows from 34 to 64 px radius while fading into the background.
            p = ((t / 1.7) + i * 0.5) % 1.0
            r = px(34) + p * px(30)
            cv.coords(ring, self.cx - r, self.cy - r, self.cx + r, self.cy + r)
            cv.itemconfig(ring, outline=mix(ACCENT, BG, min(1.0, p * 1.15)))
        # Stored on self: the PhotoImage must stay referenced while it is on screen
        self.bar_photo = self.bar_picture(self.shown, t)
        cv.itemconfig(self.bar_item, image=self.bar_photo)
        cv.itemconfig(self.status, text=fit_text(text, self.status_font, self.status_w))
        cv.itemconfig(self.percent, text=f"{int(self.shown * 100 + 0.5)}%")   # rounded
        # Repaint now, even if the main thread does not get back to the event loop soon
        self.update_idletasks()

    def tick(self):
        """The animation loop: one frame every 20 ms until loading is finished.

        The splash closes when the app is ready AND (if a minimum time is set) it has been
        shown for at least app.SPLASH_MIN seconds with the bar (almost) full, so it does not
        just flash up. After app.SPLASH_TIMEOUT seconds it closes in any case, so a problem
        can never keep the app hidden.
        """
        if self.closed:
            return                                # close() was called: stop the loop
        self.step()
        app = self.app
        elapsed = time.time() - self.t0
        ready = app.loading_ready() and (app.SPLASH_MIN <= 0 or
                                         (elapsed >= app.SPLASH_MIN and self.shown >= 0.985))
        if ready or elapsed > app.SPLASH_TIMEOUT:
            app.finish_loading()                  # shows the main window and calls close()
            return
        self.after(20, self.tick)

    def close(self):
        """Ends the animation and removes the window (called by app.finish_loading)."""
        self.closed = True
        try:
            self.destroy()
        except tk.TclError:
            pass                                  # already gone (e.g. the app is closing)


# ---------- Custom widgets ----------
class RoundButton(tk.Canvas):
    """A rounded button drawn on a canvas, used for nearly every button in the app.

    It lightens when the mouse is over it, darkens while pressed, and greys out when
    disabled. Like a normal button, the command runs when the mouse button is RELEASED over
    it, so pressing and then moving away cancels the click.
    `kind` picks the colours from STYLES (it can be changed later with set_kind).
    """
    # grad: two colours for a left-to-right gradient (or None for a plain fill)
    # fill: background colour; fg: text colour; border: outline colour (or None)
    STYLES = {
        "primary": dict(grad=(ACCENT, ACCENT2), fill=ACCENT, fg="#ffffff", border=None),
        "success": dict(grad=None, fill="#1f9d6f", fg="#ffffff", border=None),
        "warning": dict(grad=None, fill="#dd6b10", fg="#ffffff", border=None),
        "danger": dict(grad=None, fill="#3a2028", fg="#ff7a93", border="#5c2a37"),
        "lost": dict(grad=None, fill="#dc2626", fg="#ffffff", border=None),
        "neutral": dict(grad=None, fill=CARD, fg=TEXT, border=BORDER),
    }

    def __init__(self, parent, text, command, kind="neutral", width=120, height=44,
                 radius=None, canvas_bg=BG, size=13):
        """text: the label. command: called (without arguments) on a click.

        width, height, radius: in pixels (callers usually pass px(...) values); radius None
        means px(12), the usual corner, scaled like everything else.
        canvas_bg: the colour behind the rounded corners; it must match the background of
        the parent, or the corners show as small squares. size: the font size (bold).
        """
        super().__init__(parent, width=width, height=height, bg=canvas_bg,
                         highlightthickness=0, bd=0, cursor="hand2")
        self.text, self.command, self.kind = text, command, kind
        self.enabled, self.hover, self.pressed = True, False, False
        self.w, self.h, self.radius = width, height, px(12) if radius is None else radius
        self.fnt = font(size, True)
        self._img = None                          # the PhotoImage drawn now (kept alive)
        self.bind("<Configure>", self._on_configure)
        self.bind("<Enter>", lambda e: self._set(hover=True))
        self.bind("<Leave>", lambda e: self._set(hover=False, pressed=False))
        self.bind("<ButtonPress-1>", lambda e: self._set(pressed=True))
        self.bind("<ButtonRelease-1>", self._on_release)
        self.draw()

    def _set(self, **kw):
        """Sets hover / pressed (as keyword arguments) and redraws; ignored when disabled."""
        if not self.enabled:
            return
        for k, v in kw.items():
            setattr(self, k, v)
        self.draw()

    def _on_configure(self, e):
        """The button got a new size from its layout (e.g. it is stretched to fill a row)."""
        self.w, self.h = e.width, e.height
        self.draw()

    def _on_release(self, e):
        """Mouse button released: runs the command if it was pressed here and is still inside.

        tkinter sends the release event to the widget where the press started, even when
        the mouse has moved away, so the position is checked here.
        """
        if not self.enabled or not self.pressed:
            return
        inside = 0 <= e.x <= self.w and 0 <= e.y <= self.h
        self.pressed = False
        self.draw()
        if inside and self.command:
            self.command()

    def set_enabled(self, flag):
        """Enables or disables (greys out) the button. Nothing happens when it is already in
        that state (update_buttons calls this on every click)."""
        if bool(flag) == self.enabled:
            return
        self.enabled = bool(flag)
        if not self.enabled:
            self.hover = self.pressed = False
        self.config(cursor="hand2" if self.enabled else "arrow")
        self.draw()

    def set_text(self, text):
        """Changes the label (only redraws when it really changed)."""
        if text != self.text:
            self.text = text
            self.draw()

    def set_kind(self, kind):
        """Switches to another colour style from STYLES (e.g. "success" / "neutral")."""
        if kind != self.kind:
            self.kind = kind
            self.draw()

    def draw(self):
        """Draws the button in its current state (normal, hover, pressed or disabled)."""
        self.delete("all")
        # at least 4 px: before the first layout the size can be tiny or 0
        w, h, r = max(self.w, 4), max(self.h, 4), self.radius
        st = self.STYLES[self.kind]
        if not self.enabled:
            img, fg = rounded_img(w, h, r, DISABLED_BG), DISABLED_FG
        else:
            def adj(c):
                """A colour adjusted for the state: 20 % darker pressed, 14 % lighter hovered."""
                if self.pressed:
                    return darken(c, .2)
                return lighten(c, .14) if self.hover else c
            if st["grad"]:
                img = gradient_rounded(w, h, r, adj(st["grad"][0]), adj(st["grad"][1]))
            elif st["border"]:
                img = rounded_img(w, h, r, adj(st["fill"]), adj(st["border"]), 1)
            else:
                img = rounded_img(w, h, r, adj(st["fill"]))
            fg = st["fg"]
        self._img = img
        self.create_image(0, 0, image=img, anchor="nw")
        # The text moves 1 px down while pressed, so the button feels pushed in
        self.create_text(w / 2, h / 2 + (1 if self.pressed else 0), text=self.text,
                         fill=fg, font=self.fnt)


class DropDown(tk.Frame):
    """The open menu of a drop-down button: as wide as the button, every row as high as it.

    Used by the gamemode and list buttons and the list filter of the Statistics window, through
    open_dropdown (dialogs.py). It is not a window of its own but a frame that lies on top of
    the button's window, just below the button (above it when there is more room).

    entries: a list of (label, command, checked, note): note is a short text at the right end
    (or ""); None instead of a tuple is a dividing line.

    While it is open it holds the grab: a click next to it only closes it, like a normal menu.
    A click on a row, or Up / Down and Enter / Space, chooses; Escape closes. When there are more
    rows than fit in the window, the list scrolls (wheel, touchpad, scrollbar or arrow keys).
    """

    def __init__(self, app, button, entries):
        """app: the main window (for scrolling). button: the RoundButton it belongs to."""
        top = button.winfo_toplevel()
        super().__init__(top, bg=BG, highlightthickness=0, bd=0)
        self.button, self.entries, self.hover = button, entries, None
        self.row_h, self.pad, self.line_h = button.h, px(5), px(9)
        self.fnt = tkfont.Font(font=button.fnt)
        self.small = tkfont.Font(font=font(11))
        self._refs, self._panel_img = [], None
        # Where every row begins, measured from the top of the list.
        self.tops, y = [], 0
        for e in entries:
            self.tops.append(y)
            y += self.line_h if e is None else self.row_h
        self.total = y
        gap = px(4)
        below = top.winfo_rooty() + top.winfo_height() - (button.winfo_rooty() + button.h + gap) - px(12)
        above = button.winfo_rooty() - top.winfo_rooty() - gap - px(12)
        # It opens upwards only when it does not fit below and there is more room above.
        up = below - 2 * self.pad < self.total and above > below
        # At least one row, at most what fits in the window there.
        self.view = max(self.row_h, min(self.total, (above if up else below) - 2 * self.pad))
        # The rounded panel, and on it the canvas with the rows (only the rows scroll).
        self.panel = tk.Canvas(self, bg=BG, highlightthickness=0, bd=0)
        self.panel.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(self, bg=CARD, highlightthickness=0, bd=0, cursor="hand2",
                                yscrollincrement=px(14), takefocus=1)
        self.canvas.configure(scrollregion=(0, 0, 1, self.total))
        self.scrollbar = None
        if self.view < self.total:
            self.scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview,
                                           style="Dark.Vertical.TScrollbar")
            self.canvas.configure(yscrollcommand=self.scrollbar.set)
            self.scrollbar.place(relx=1, x=-self.pad, y=self.pad, anchor="ne", height=self.view)
            app.wheel_scrollbar(self.scrollbar)
        # Placed relative to the button, so it stays below it when the window changes.
        room = self.scrollbar.winfo_reqwidth() + px(3) if self.scrollbar else 0
        self.canvas.place(x=self.pad, y=self.pad, relwidth=1, width=-2 * self.pad - room,
                          height=self.view)
        self.place(in_=button, x=0, rely=0 if up else 1, y=-gap if up else gap, relwidth=1,
                   anchor="sw" if up else "nw", height=self.view + 2 * self.pad, bordermode="outside")
        tk.Misc.lift(self)
        app.register_scroll(self.canvas)
        self.panel.bind("<Configure>", lambda e: self.draw_panel(e.width, e.height))
        self.canvas.bind("<Configure>", lambda e: self.draw())
        self.canvas.bind("<Motion>", lambda e: self.set_hover(self.row_at(e.y)))
        self.canvas.bind("<Leave>", lambda e: self.set_hover(None))
        self.canvas.bind("<ButtonPress-1>", self.on_press)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
        self.canvas.bind("<Key>", self.on_key)
        self.canvas.bind("<FocusOut>", lambda e: self.after_idle(self.on_focus_out))
        # With the grab, clicks outside the menu arrive at this frame.
        for button_number in (1, 2, 3):
            self.bind(f"<ButtonPress-{button_number}>", self.on_outside)
        self.pressed = None
        for i, e in enumerate(entries):               # the open one is visible from the start
            if e and e[2]:
                self.show_row(i)
        self.update_idletasks()
        self.old_grab = self.grab_current()           # e.g. the Statistics window (modal)
        try:
            self.grab_set()
        except tk.TclError:
            pass
        self.canvas.focus_set()

    # ---------- Drawing ----------
    def draw_panel(self, w, h):
        """The rounded background with its border."""
        self._panel_img = rounded_img(w, h, px(12), CARD, BORDER, 1)
        self.panel.delete("all")
        self.panel.create_image(0, 0, image=self._panel_img, anchor="nw")

    def draw(self):
        """Draws every row: check mark, label and note; the row under the mouse is lighter."""
        c, w = self.canvas, self.canvas.winfo_width()
        c.delete("all")
        self._refs = []
        if w < px(60):
            return
        for i, (entry, y) in enumerate(zip(self.entries, self.tops)):
            if entry is None:
                c.create_line(px(8), y + self.line_h // 2, w - px(8), y + self.line_h // 2, fill=BORDER)
                continue
            label, _command, checked, note = entry
            if i == self.hover:
                img = rounded_img(w, self.row_h, px(8), mix(ACCENT, CARD, .45))
                self._refs.append(img)
                c.create_image(0, y, image=img, anchor="nw")
            mid = y + self.row_h / 2
            if checked:
                c.create_text(px(20), mid, text="\u2713", fill=ACCENT2, font=self.fnt)
            room = w - px(36) - px(14)
            if note:
                c.create_text(w - px(14), mid, text=note, anchor="e", fill=MUTED, font=self.small)
                room -= self.small.measure(note) + px(10)
            c.create_text(px(36), mid, text=fit_text(label, self.fnt, room), anchor="w", fill=TEXT,
                          font=self.fnt)

    def row_at(self, y):
        """The number of the row at window position y of the list, or None (a dividing line)."""
        y = self.canvas.canvasy(y)
        for i, (entry, row_y) in enumerate(zip(self.entries, self.tops)):
            if entry is not None and row_y <= y < row_y + self.row_h:
                return i
        return None

    def set_hover(self, row):
        """Highlights a row (None = no row)."""
        if row != self.hover:
            self.hover = row
            self.draw()

    def show_row(self, row):
        """Scrolls just far enough that this row is completely visible."""
        if self.view >= self.total:
            return
        step = px(14)
        first, y = self.canvas.canvasy(0), self.tops[row]
        if y < first:
            self.canvas.yview_scroll(-math.ceil((first - y) / step), "units")
        elif y + self.row_h > first + self.view:
            self.canvas.yview_scroll(math.ceil((y + self.row_h - first - self.view) / step), "units")

    # ---------- Mouse and keyboard ----------
    def on_press(self, e):
        """Remembers the pressed row; the choice is made when the button is released."""
        self.pressed = self.row_at(e.y)
        return "break"

    def on_release(self, e):
        """Released on the row that was pressed: choose it."""
        inside = 0 <= e.x < self.canvas.winfo_width() and 0 <= e.y < self.canvas.winfo_height()
        if self.pressed is not None and inside and self.row_at(e.y) == self.pressed:
            self.choose(self.pressed)
        return "break"

    def on_outside(self, e):
        """A click next to the menu closes it and does nothing else."""
        if not (0 <= e.x < self.winfo_width() and 0 <= e.y < self.winfo_height()):
            self.close()
        return "break"

    def on_key(self, e):
        """Up / Down, Enter / Space and Escape. No key reaches the app while the menu is open."""
        if e.keysym == "Escape":
            self.close()
        elif e.keysym in ("Return", "KP_Enter", "space"):
            if self.hover is not None:
                self.choose(self.hover)
        elif e.keysym in ("Up", "Down"):
            rows = [i for i, entry in enumerate(self.entries) if entry is not None]
            if self.hover in rows:
                at = rows.index(self.hover) + (1 if e.keysym == "Down" else -1)
            else:                                     # begin at the open entry, else at the top
                at = next((n for n, i in enumerate(rows) if self.entries[i][2]), 0)
            row = rows[max(0, min(at, len(rows) - 1))]
            self.show_row(row)
            self.set_hover(row)
        return "break"

    def on_focus_out(self):
        """The keyboard focus went away: to another program, or to a pop-up of the app that
        opened by itself. Then the menu closes."""
        try:
            if not self.winfo_exists() or self.focus_get() is self.canvas:
                return
            self.close()
        except (KeyError, tk.TclError):
            pass

    def choose(self, row):
        """Closes the menu and runs the command of a row."""
        command = self.entries[row][1]
        self.close()
        command()

    def close(self):
        """Removes the menu. The window that held the grab before gets it back, unless a pop-up
        took it meanwhile."""
        try:
            if not self.winfo_exists():
                return
            mine = self.grab_current() in (self, None)
            self.grab_release()
            top = self.winfo_toplevel()
            focused = self.focus_get() is self.canvas
            self.destroy()
            if mine and self.old_grab is not None and self.old_grab.winfo_exists():
                self.old_grab.grab_set()
            if focused:
                top.focus_set()                       # Space and Enter work again
        except (KeyError, tk.TclError):
            pass


class DotsButton(tk.Canvas):
    """A small button with three dots, the usual sign for "more options".

    Used right above the grid for the sort menu (app.py, build_ui). The dots are drawn, not
    text, so they look the same with every font. The mouse over it shows a rounded
    background and brighter dots.
    """

    def __init__(self, parent, command):
        """command: called (without arguments) on a click."""
        self.w, self.h = px(34), px(26)
        super().__init__(parent, width=self.w, height=self.h, bg=BG, highlightthickness=0,
                         cursor="hand2")
        self.command, self._img = command, None
        self.bind("<Enter>", lambda e: self.draw(True))
        self.bind("<Leave>", lambda e: self.draw(False))
        self.bind("<Button-1>", lambda e: self.command())
        self.draw(False)

    def draw(self, hover):
        """Draws the button; hover: True while the mouse is over it."""
        self.delete("all")
        if hover:
            self._img = rounded_img(self.w, self.h, px(8), CARD, BORDER, 1)   # kept alive here
            self.create_image(0, 0, image=self._img, anchor="nw")
        r = max(1, round(px(4) / 2))
        for i in (-1, 0, 1):
            x, y = self.w // 2 + i * px(8), self.h // 2
            self.create_oval(x - r, y - r, x + r, y + r, fill=TEXT if hover else MUTED, outline="")


class UndoBar(tk.Canvas):
    """The small "Excluded The Trapper   [Undo]" bar that floats over the bottom of the grid.

    It appears after Won!, Exclude and Lost! (see offer_undo in game.py) and hides itself after a
    few seconds. It is a Canvas so it can have rounded corners: a rounded card picture as
    background, the message as canvas text, and a RoundButton placed on top with
    create_window. The app shows it with place() on the frame around the grid, so it lies
    over the grid without moving anything.
    """

    def __init__(self, parent, on_undo):
        """parent: the frame around the grid. on_undo: called when Undo is clicked."""
        super().__init__(parent, bg=BG, highlightthickness=0, bd=0, height=px(52))
        self.fnt = tkfont.Font(font=font(12))
        self.button = RoundButton(self, "Undo", on_undo, "primary", width=px(86),
                                  height=px(34), size=11, canvas_bg=CARD)
        self._img = None                  # the rounded background picture (kept alive)
        self.text = ""                    # the message shown now (the tests read it)

    def show(self, text):
        """Draws the bar for this message (its width follows the text)."""
        self.text = text
        h = px(52)
        tw = min(self.fnt.measure(text), px(460))
        w = px(20) + tw + px(18) + px(86) + px(10)     # padding, text, gap, button, padding
        self.delete("all")
        self.configure(width=w, height=h)
        # 1 px border in the accent colour, so the bar stands out from the dark grid.
        self._img = rounded_img(w, h, px(14), CARD, mix(ACCENT, BORDER, .5), 1)   # (a PhotoImage)
        self.create_image(0, 0, image=self._img, anchor="nw")
        self.create_text(px(20), h // 2, text=fit_text(text, self.fnt, px(460)), anchor="w",
                         fill=TEXT, font=font(12))
        self.create_window(w - px(10), h // 2, window=self.button, anchor="e")


class Slider(tk.Canvas):
    """Horizontal 0-100 slider drawn in the app's style (the volume in Settings).

    command(value) is called on every change while dragging (e.g. to hear the new volume at
    once). on_release(value) is called when the mouse button is let go (e.g. to save it).
    """

    def __init__(self, parent, value, command=None, on_release=None, canvas_bg=SURFACE):
        """value: the start value (clamped to 0-100). canvas_bg: the parent's background."""
        super().__init__(parent, height=px(30), bg=canvas_bg, highlightthickness=0, bd=0,
                         cursor="hand2")
        self.value = max(0, min(100, int(value)))
        self.command, self.on_release = command, on_release
        self._refs = []                           # the PhotoImages drawn now (kept alive)
        self.bind("<Configure>", lambda e: self.draw())
        # A click jumps to the clicked position; dragging moves the knob along
        self.bind("<ButtonPress-1>", self._drag)
        self.bind("<B1-Motion>", self._drag)
        # `a and a(...)`: calls on_release only when one was given
        self.bind("<ButtonRelease-1>", lambda e: self.on_release and self.on_release(self.value))

    def _span(self):
        """(x of value 0, x of value 100) in pixels inside the canvas.

        12 px are left free at both ends so the round knob is never cut off. The end is
        always at least 1 px after the start, so _drag never divides by zero.
        """
        pad = px(12)
        return pad, max(self.winfo_width() - pad, pad + 1)

    def _drag(self, e):
        """Mouse pressed or dragged: sets the value from the mouse position."""
        x0, x1 = self._span()
        v = max(0, min(100, int(round((e.x - x0) / (x1 - x0) * 100))))
        if v != self.value:
            self.value = v
            self.draw()
            if self.command:
                self.command(v)

    def set(self, value):
        """Moves the knob to value (0-100) without calling command or on_release."""
        self.value = max(0, min(100, int(value)))
        self.draw()

    def draw(self):
        """Draws the track, the filled part (gradient) and the knob."""
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 40:
            return                                # not laid out yet
        x0, x1 = self._span()
        cy, th = h // 2, px(8)                    # vertical centre; track thickness
        track = rounded_img(x1 - x0, th, th // 2, "#33333a")
        self._refs = [track]
        self.create_image(x0, cy - th // 2, image=track, anchor="nw")
        kx = x0 + (x1 - x0) * self.value / 100.0  # knob centre
        fw = int(kx - x0)
        if fw >= th:                              # shorter fills would be narrower than round
            fill = gradient_rounded(fw, th, th // 2, ACCENT, ACCENT2)
            self._refs.append(fill)
            self.create_image(x0, cy - th // 2, image=fill, anchor="nw")
        knob = knob_img(px(20))
        self._refs.append(knob)
        self.create_image(kx, cy, image=knob)


class StatsPanel(tk.Canvas):
    """Progress card with a big counter and an animated gradient bar.

    Shows "completed / total" characters of the active list and the percentage. Created in
    app.py; grid.update_progress feeds it. The bar glides to a new value instead of jumping.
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

    def set_flags(self, flags):
        """Little flags on the bar: [(completed characters, reached?)]. A flag that was not
        reached before lights up."""
        if flags == self.flags:
            return
        before = {at for at, reached in self.flags if reached}
        known = {at for at, _reached in self.flags}
        self.lit = {at: time.monotonic() for at, reached in flags if reached and at in known - before}
        self.flags = flags
        self.draw_flags()

    def draw_flags(self):
        """Draws the flags (items tagged "flag"): green when reached, grey before. A flag that
        was just reached grows, shines white and goes back to its normal size. Where the flags
        would touch each other, only every second, third ... one is drawn."""
        if self.flag_job:
            self.after_cancel(self.flag_job)
            self.flag_job = None
        self.delete("flag")
        x, y, bw, bh = self.bar_geometry()
        if bw < 20 or not self.total:
            return
        refs, last, now, moving = [], -px(20), time.monotonic(), False
        for at, reached in self.flags:
            fx = x + round(bw * at / self.total)
            p = min(1.0, (now - self.lit[at]) / 0.9) if at in self.lit else 1.0
            if fx - last < px(12) and p >= 1:
                continue
            last, glow = fx, math.sin(math.pi * p) if p < 1 else 0.0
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
    wins get a small bar with them under the chip (wins_bar in gamemodes.py). Also
    plays the animations for a selected or completed character (animate, animations.py), the
    confetti of earlier versions (burst) and the short animation of the wins bar (wins_changed).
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
        self.f_bar = tkfont.Font(font=font(11, True))     # the text on the wins bar
        self.alt_rect = None                       # where the styles button is (when shown)
        self.sized_images = {}                     # its own size-dependent pictures (see redraw)
        self.short_rects = {}                      # "lives" / "completion" shortcut buttons
        self.short_hover = None                    # the shortcut under the mouse, or None
        self.bar_at, self.bar_img = (0, 0), None   # centre and picture of the wins bar
        # The animations for a selected or completed character (animations.py). They lie above
        # the pictures with the tag "base" and below the name plate and the buttons.
        self.player = Player(self, restack=lambda: self.tag_raise("anim", "base"))
        self.parts = None                          # the pictures of the portrait (see redraw)
        self.anim_for = None                       # what the running animation shows (look)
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
        """Left click: a shortcut button switches its feature (the gamemode's toggle_shortcut);
        the styles button opens the style menu just below it (locations.open_style_menu)."""
        kind = self.over_short(event.x, event.y)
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

    def geometry_for(self, w, h):
        """For a canvas of w x h: (picture size, centre x, top y of the picture).

        The picture is at least 48 px and at most 340 px, keeps 32 px free on each side, and
        leaves room below it for the name plate, the status chip and (when the gamemode has one)
        the wins bar. The whole block (picture + name + chip + bar) is centred vertically. Used by redraw and burst.
        """
        # The portrait shrinks to whatever height is left (with room for name + status below)
        bar = px(36) if self.app.mode.wins_bar(None) else 0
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
        ph = px(42)                                 # name plate, tinted like the picture frame
        # As wide as the name plus room for the rivets, at least 170 px, at most the card
        pw = int(min(w - px(24), max(px(170), self.f_name.measure(title) + px(84))))
        add(nameplate_img(pw, ph, px(11), self.colors[0], self.colors[1], px(3)), cx, ny)
        tw = pw - 2 * (px(16) + px(12))             # text width: the plate minus both ends
        # Font sizes 21 down to 12 are tried (range stops before 11)
        shown, sz = self.app.fit.fit(title, tw, list(range(21, 11, -1)), bold=True)
        self.create_text(cx, ny - px(2), text=shown, fill=TEXT, font=font(sz, True), tags="ui")
        if self.name and self.mode != "rolling" and self.app.alternates.get(self.name):
            bs = px(38)                             # styles button in the top right corner
            bx, by = w - px(16) - bs, px(16)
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
            if self.app.characters:
                text = self.app.mode.empty_text()
            elif self.app.all_files:
                text = "Everything is excluded"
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
        cyy = ny + px(46)
        add(rounded_img(cw, ch, ch // 2, chip_fill), cx, cyy)
        self.create_text(cx, cyy, text=text, fill=fg, font=font(12, True), tags="ui")
        wins = self.app.mode.wins_bar(self.name)
        if wins:                                   # the wins bar, like a second chip below it
            self.bar_at = (cx, cyy + px(34))
            self.draw_wins_bar(wins)
            button = self.app.mode.portrait_button()
            if button:                             # Set Checkpoint, in the lower left corner
                kind, label, on = button
                bw, bh = px(118), px(30)
                bx, by = px(14), min(self.bar_at[1] - bh // 2, h - px(14) - bh)
                fill, fg = (lighten(GREEN_DARK, .14 if self.short_hover == kind else 0), TEXT) if on else (CARD, DIM)
                add(rounded_img(bw, bh, px(10), fill), bx, by, "nw")
                self.create_text(bx + bw / 2, by + bh / 2, text=label, fill=fg, font=font(11, True), tags="ui")
                if on:
                    self.short_rects[kind] = (bx, by, bx + bw, by + bh)
        # The gamemode's shortcut buttons: 30 px, 14 px from the lower-right corner, 8 px apart,
        # drawn from right to left (Roulette: the trophy on the right, the heart to its left).
        # More than three would reach into the wins bar: then there are two in each row.
        ss = px(30)
        pick = self.app.mode.pick_shortcut()
        if pick:                                   # lower left corner: how characters are chosen
            sx, sy = px(14), h - px(14) - ss
            if self.app.mode.portrait_button():
                sy = min(sy, self.bar_at[1] - px(15) - ss - px(6))      # above Set Checkpoint
            self.short_rects["pick"] = (sx, sy, sx + ss, sy + ss)
            add(shortcut_img(pick, ss, True, self.short_hover == "pick"), sx, sy, "nw")
        shortcuts = self.app.mode.shortcuts()
        in_row = 3 if len(shortcuts) <= 3 else 2
        sx, sy = w - px(14) - ss, h - px(14) - ss     # shortcuts, lower right
        for i, (kind, on) in enumerate(shortcuts):
            if i and i % in_row == 0:              # the next row, above
                sx, sy = w - px(14) - ss, sy - ss - px(8)
            self.short_rects[kind] = (sx, sy, sx + ss, sy + ss)
            add(shortcut_img(kind, ss, bool(on), self.short_hover == kind), sx, sy, "nw")
            sx -= ss + px(8)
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
        """Draws the wins bar at self.bar_at. wins: (wins, wins needed).

        Right after a change (wins_changed) it is drawn in motion. A win: the new part fills up,
        the whole bar lights up and swells a little, and "+1" rises next to it and fades. A
        lost win: the part drains away, the bar turns red and trembles, and "-1" sinks down (or
        more, when a loss in Checkpoint Roulette takes several characters).
        """
        self.delete("winsbar")
        (cx, by), (have, needed) = self.bar_at, wins
        label = self.app.mode.wins_bar_text(have, needed)
        # Narrower next to a button (portrait_button), so the two do not touch.
        least = px(138) if self.app.mode.portrait_button() is None else px(94)
        bw, bh = max(least, self.f_bar.measure(label) + px(26)), px(26)
        c1, c2 = (GREEN_DARK, GREEN) if have >= needed else (ACCENT, ACCENT2)
        p = self.win_progress(have)
        if p is None:
            img = wins_bar_img(bw, bh, have, needed, c1, c2)
        else:
            fill = 1 - (1 - min(1.0, p / 0.55)) ** 3           # quick at first, then slower
            glow = math.sin(math.pi * p)                       # up and down again: 0, 1, 0
            if self.win_anim[3] > 0:
                shown, grow, dx = have - 1 + fill, glow, 0
                c1, c2 = lighten(c1, .4 * glow), lighten(c2, .4 * glow)
                sign, colour, y = "+1", ACCENT2, by - round(px(20) * p)
            else:
                lost = -self.win_anim[3]
                shown, grow, dx = have + lost * (1 - fill), 0, round(math.sin(p * 40) * px(4) * (1 - p) ** 2)
                red = min(1.0, (1 - p) * 1.6)                  # red at once, then slowly normal
                c1, c2 = mix(c1, LIFE_DARK, red), mix(c2, LIFE_RED, red)
                sign, colour, y = f"\u2212{lost}", LIFE_RED, by - px(6) + round(px(18) * p)
            # __wrapped__: the function without its cache; these in-between pictures are
            # shown for one frame only.
            img = wins_bar_img.__wrapped__(bw + 2 * round(px(5) * grow), bh + 2 * round(px(2) * grow),
                                           shown, needed, c1, c2)
            self.create_text(cx - bw // 2 - px(24), y, text=sign, font=font(14, True),
                             fill=mix(colour, SURFACE, max(0.0, p - .5) * 2), tags=("ui", "winsbar"))
            cx += dx
        self.bar_img = img                                     # keeps the picture alive
        self.create_image(cx, by, image=img, tags=("ui", "winsbar"))
        self.create_text(cx, by, text=label,
                         fill=TEXT, font=font(11, True), tags=("ui", "winsbar"))

    def wins_changed(self, change):
        """The short animation of the wins bar: change +1 after a win that does not complete the
        character yet (a completed one gets the animation chosen in Settings instead), -1 when a
        loss took a win. In Checkpoint Roulette it counts characters, and a loss can take several. Called by the gamemode after the win was counted; without a wins bar
        nothing happens."""
        wins = self.app.mode.wins_bar(self.name)
        if wins:
            running, self.win_anim = self.win_anim, (time.monotonic(), self.name, wins[0], change)
            if running is None:
                self._wins_step()

    def win_progress(self, have):
        """How far the wins bar animation is (0..1), or None when none is running. It ends
        early when another character or number of wins is shown (a roll, Undo)."""
        if self.win_anim is None:
            return None
        start, name, wins, _change = self.win_anim
        p = (time.monotonic() - start) / WINS_BAR_SECONDS
        return p if p < 1 and (name, wins) == (self.name, have) else None

    def _wins_step(self):
        """One frame of the wins bar animation; repeats every 16 ms until it is over."""
        wins = self.app.mode.wins_bar(self.name)
        running = bool(wins) and self.win_progress(wins[0]) is not None
        if not running:
            self.win_anim = None
        if wins and self.find_withtag("winsbar"):
            self.draw_wins_bar(wins)
        if running:
            self.after(16, self._wins_step)

    def burst(self, moment):
        """Confetti out of the picture's centre (animations.confetti). Called by app.animate
        (game.py) while "Confetti (Legacy)" is chosen in Settings."""
        w, h = self.winfo_width(), self.winfo_height()
        if w < 100:
            return
        size, cx, top = self.geometry_for(w, h)
        confetti(self, cx, top + size // 2, moment, theme.SCALE)


# ---------- Main application ----------
# ---------- Custom window frame (no standard Windows border) ----------
# The app can hide the normal Windows frame (Settings) and draw its own title bar. The
# pieces for that are below; window.py does the rest (resizing at the edges, maximizing,
# rounded corners, taskbar button).
def user32():
    """A private user32 handle with the prototypes this app needs (Windows only).

    Returns (user32, GetWindowLong function, SetWindowLong function).
    user32.dll is the Windows library for windows and input. WinDLL("user32") loads it as a
    new, private object, so the argtypes set here do not change ctypes.windll.user32 that
    other code may use. argtypes / restype tell ctypes the C types of the arguments and of
    the result. Window handles (HWND) are declared as c_void_p (pointer sized); without
    that, ctypes would pass them as 32-bit numbers, which can break on 64-bit Windows.
    Raises an error on other systems; callers wrap it in try/except. Used by window.py
    (minimize, rounded corners, taskbar button) and dialogs.py.
    """
    from ctypes import WinDLL, c_int, c_void_p, c_ssize_t
    u = WinDLL("user32")
    # GetParent: tkinter's winfo_id() is an inner window; its parent is the real top-level
    # window that Windows shows (with the title bar, taskbar button and so on)
    u.GetParent.argtypes = [c_void_p]
    u.GetParent.restype = c_void_p
    # ShowWindow(hwnd, command): e.g. command 6 = SW_MINIMIZE
    u.ShowWindow.argtypes = [c_void_p, c_int]
    u.ShowWindow.restype = c_int
    # Get/SetWindowLongPtrW read and change a window setting, e.g. its style flags.
    # The "Ptr" versions exist only in 64-bit Windows; 32-bit has only the older names.
    try:
        get, put = u.GetWindowLongPtrW, u.SetWindowLongPtrW
    except AttributeError:                       # 32-bit Python
        get, put = u.GetWindowLongW, u.SetWindowLongW
    # (hwnd, which setting, value); c_ssize_t is a signed number as big as a pointer
    get.argtypes = [c_void_p, c_int]
    get.restype = c_ssize_t
    put.argtypes = [c_void_p, c_int, c_ssize_t]
    put.restype = c_ssize_t
    return u, get, put


class CaptionButton(tk.Canvas):
    """A flat title-bar button (minimize, maximize/restore, close).

    kind: "min", "max", "restore" or "close" (the symbol). command: called on a click.
    app: the main window (for the resize-edge check). w, h: size in pixels.
    Like Windows' own buttons, the close button turns red on hover, the others grey.
    """

    def __init__(self, parent, kind, command, app, w, h):
        """Creates the button (a small canvas with one picture) and binds the mouse events:
        hovering colours it, and a click counts only if it also ends on the button."""
        super().__init__(parent, width=w, height=h, bg=BG, highlightthickness=0, bd=0)
        self.command, self.app, self.w, self.h = command, app, w, h
        # armed: the press started on the button (not on the resize edge), see on_press
        self.hover = self.armed = False
        self.hover_bg = "#e81123" if kind == "close" else CARD   # Windows' close-button red
        self.item = self.create_image(w // 2, h // 2)
        self.set_kind(kind)
        self.bind("<Enter>", lambda e: self.set_hover(True))
        self.bind("<Leave>", lambda e: self.set_hover(False))
        self.bind("<ButtonPress-1>", self.on_press)
        self.bind("<ButtonRelease-1>", self.on_release)

    def set_kind(self, kind):
        """Sets the symbol; TitleBar.sync_max uses it to swap "max" and "restore"."""
        self.kind = kind
        # Two versions of the symbol: light grey normally, white on hover. Kept as attributes
        # so the PhotoImages stay alive.
        self.img_n = ImageTk.PhotoImage(caption_glyph(kind, "#c9c9d1", self.w, self.h))
        self.img_h = ImageTk.PhotoImage(caption_glyph(kind, "#ffffff", self.w, self.h))
        self.set_hover(self.hover)

    def set_hover(self, flag):
        """Shows the hover look (flag=True) or the normal look."""
        self.hover = flag
        self.configure(bg=self.hover_bg if flag else BG)
        self.itemconfigure(self.item, image=self.img_h if flag else self.img_n)

    def on_press(self, e):
        """Mouse pressed: arm the button, unless the press is on the window's resize edge."""
        # the outer pixels of the window edge are for resizing, not for clicking
        self.armed = not self.app.edge_hit(e.x_root, e.y_root)

    def on_release(self, e):
        """Mouse released: runs the command if armed and the mouse is still on the button."""
        if self.armed and 0 <= e.x < self.w and 0 <= e.y < self.h:
            self.armed = False
            self.command()


class TitleBar(tk.Frame):
    """Replacement for the Windows title bar: icon, title, drag area and caption buttons.

    Used when the borderless frame is switched on: by app.py for the main window and by
    window.py for the app's other windows (those only get a close button).
    Dragging the bar moves the window; double-clicking it maximizes / restores (main window
    only). Every TitleBar adds itself to app.title_bars, so window.py can update all of them
    (icon changed, maximized state changed).
    """
    HEIGHT = 34                                   # before display scaling (see px)

    def __init__(self, parent, app, win, title, buttons, on_close):
        """parent: where the bar is packed. app: the main window. win: the window this bar
        moves (the main window or another window). title: the text. buttons: the caption
        buttons to show, any of ("min", "max", "close"). on_close: what the close button does.
        """
        super().__init__(parent, bg=BG, height=px(self.HEIGHT))
        # Keep the fixed height: without this, the frame would shrink or grow to fit the
        # widgets packed into it
        self.pack_propagate(False)
        # drag: while dragging, the mouse position relative to the window's top-left corner
        self.app, self.win, self.drag = app, win, None
        self.icon_img = app.bar_icon()            # kept as attribute so the picture stays alive
        self.icon_label = tk.Label(self, image=self.icon_img, bg=BG, bd=0)
        self.icon_label.pack(side="left", padx=(px(12), px(8)))
        self.title_label = tk.Label(self, text=title, bg=BG, fg=MUTED, font=font(10))
        self.title_label.pack(side="left")
        self.max_button = None
        actions = {"close": on_close, "max": app.toggle_maximize, "min": app.minimize}
        # pack(side="right") puts each new button LEFT of the ones already packed, so they
        # are packed in reverse to end up in the given order (min, max, close)
        for kind in reversed(buttons):
            btn = CaptionButton(self, kind, actions[kind], app, px(46), px(self.HEIGHT))
            btn.pack(side="right")
            if kind == "max":
                self.max_button = btn
        # Clicks on the icon or the title land on those labels, not on the frame, so the
        # drag handlers are bound to all three
        for w in (self, self.icon_label, self.title_label):
            w.bind("<ButtonPress-1>", self.on_press)
            w.bind("<B1-Motion>", self.on_motion)
            w.bind("<ButtonRelease-1>", lambda e: setattr(self, "drag", None))
            if self.max_button:
                w.bind("<Double-Button-1>", self.on_double)
        app.title_bars.append(self)
        # When the window closes, its title bar leaves the list (it holds the icon picture).
        self.bind("<Destroy>", lambda e: e.widget is self and self in app.title_bars
                  and app.title_bars.remove(self), add="+")
        self.sync_max()

    def sync_max(self):
        """Shows "restore" on the maximize button while maximized, else "maximize".

        Called by window.update_caption whenever the maximized state changes.
        """
        if self.max_button:
            self.max_button.set_kind("restore" if self.app.maximized else "max")

    def refresh_icon(self):
        """Shows the current app icon (after it was changed in Settings; window.py)."""
        self.icon_img = self.app.bar_icon()
        self.icon_label.configure(image=self.icon_img)

    def on_press(self, e):
        """Mouse pressed on the bar: remember where, so on_motion can move the window."""
        if self.app.edge_hit(e.x_root, e.y_root):
            self.drag = None                   # the window edge resizes instead
            return
        self.drag = (e.x_root - self.win.winfo_x(), e.y_root - self.win.winfo_y())

    def on_double(self, e):
        """Double click on the bar: maximize or restore, like the normal Windows title bar."""
        self.drag = None
        self.app.toggle_maximize()

    def on_motion(self, e):
        """Mouse dragged with the button held: moves the window along with the mouse."""
        if not self.drag:
            return
        if self.win is self.app and self.app.maximized:
            # dragging a maximized window restores it and keeps it under the pointer
            # frac: how far along the bar (0..1) the mouse is, so the restored (smaller)
            # window is placed with the mouse at the same relative spot
            frac = (e.x_root - self.win.winfo_x()) / max(self.win.winfo_width(), 1)
            self.app.zoom(False)
            self.win.update_idletasks()           # so winfo_width gives the restored width
            # px(17): half the 34 px bar, so the mouse ends up in the middle of the bar
            self.drag = (int(frac * self.win.winfo_width()), px(17))
        dx, dy = self.drag
        # "+x+y" only moves the window; its size stays the same
        self.win.geometry(f"+{e.x_root - dx}+{e.y_root - dy}")
