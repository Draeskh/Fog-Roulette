"""Fog Roulette - Colours, sizes and the screen scale (SCALE is set when the window starts).

This file holds the app's look in one place, so a colour, size or font can be changed here
instead of in many files. It has no window code and imports nothing from the rest of the app,
so every other module can import it safely.

Main parts, in order:
1. The palette: named colours as "#rrggbb" hex strings (red, green, blue, each 00-ff).
2. SCALE, SS, px(): the tools that make sizes fit high-DPI screens; then the app font:
   FONT_FAMILY / FONT_BOLD (Roboto Bold by default, changeable in Settings), the bundled
   font files and register_bundled_fonts(), and font() which every text goes through.
3. Colour helpers: convert between hex text and numbers, mix, lighten, darken, and
   hue_colors() for the changing colours while the roulette rolls (used by game.py).
4. More constants: the lives colours, the headline, panel height, grid name sizes.

Important idea - screen scaling ("DPI"): Windows lets users enlarge everything, e.g. to
150 % on a laptop with a sharp screen. The app tells Windows it handles this itself (app.py
calls SetProcessDpiAwareness), so it gets real, sharp pixels - but then it must make every
size bigger by itself. All sizes in the code are written for 100 % (96 dots per inch) and go
through px(), which multiplies them by SCALE. app.py sets SCALE once at start-up, before any
widget is built: theme.SCALE = (dots per inch of the screen) / 96, at least 1.0.

Note: other modules must read the scale as `theme.SCALE` (as widgets.py and graphics.py do).
`from .theme import SCALE` would copy the value 1.0 at import time, before app.py changes it.
px() and font() always see the current value because they live in this module.
"""
import colorsys
import os
import sys


# ---------- Palette (dark grey with a vivid violet -> cyan accent) ----------
BG = "#141414"           # window background
SURFACE = "#1d1d1f"      # panels a little lighter than the background
CARD = "#27272a"         # cards and boxes (e.g. character cards)
CARD_DONE = "#202022"    # the card of a completed character (darker, fades back)
BORDER = "#3a3a40"
TEXT = "#f4f4f6"         # normal text
MUTED = "#9b9ba4"        # less important text
DIM = "#5c5c66"          # hints and faint text
ACCENT = "#7c5cff"       # violet: start of the accent gradient
ACCENT2 = "#22d3ee"      # cyan: end of the accent gradient
GREEN = "#34d399"        # "completed"
GREEN_DARK = "#1f9d6f"
GOLD = "#fbbf24"         # warnings, the trophy button, confetti
DISABLED_BG = "#212123"  # buttons that cannot be clicked right now
DISABLED_FG = "#5a5a63"

SCALE = 1.0   # set at start-up from the Windows display scaling
# Smooth edges: shapes are drawn SS times bigger with Pillow and then shrunk down. Shrinking
# blends the edge pixels, so curves do not look jagged ("antialiasing"). 4 is a good balance
# between quality and drawing time (the big picture has 4 x 4 = 16 times as many pixels).
SS = 4        # supersampling factor for smooth (antialiased) shapes


def px(v):
    """Turns a size written for a 100 % screen into real screen pixels (v times SCALE).

    Use it for every size in the window (widths, gaps, fonts...). The result is a whole
    number and at least 1, so a thin line never disappears.
    """
    return max(1, int(round(v * SCALE)))


# ---------- The app font ----------
# The font family and whether all text is bold. These are the defaults; apply_state in
# state.py replaces them with the saved choice from Settings > Appearance > Font before the
# window is built. Changing them later only affects widgets built afterwards, which is why
# the Font card offers a restart.
DEFAULT_FONT_FAMILY = "Roboto"   # bundled with the app (fogroulette/fonts), so it always exists
DEFAULT_FONT_BOLD = True         # True: every text is bold ("Roboto Bold" everywhere)
FONT_FAMILY = DEFAULT_FONT_FAMILY
FONT_BOLD = DEFAULT_FONT_BOLD
# The families offered in Settings. Only the ones installed on this PC are shown (Roboto is
# always there because the app brings it along). All of these come with Windows 10/11.
FONT_CHOICES = ["Roboto", "Segoe UI", "Bahnschrift", "Arial", "Verdana", "Trebuchet MS"]
# Folder with the bundled font files (Roboto-Regular.ttf, Roboto-Bold.ttf, the licence).
# In the .exe, build_exe.bat copies this folder along, so the same relative path works there.
FONTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")
_fonts_registered = False


def register_bundled_fonts():
    """Makes the bundled font files (Roboto) usable for this app only, without installing.

    On Windows, AddFontResourceExW with FR_PRIVATE (0x10) loads a .ttf file for the running
    program only: nothing is installed, nothing needs admin rights, and the font is gone
    when the app closes. It must run before the first window, so Tk sees the family.
    Elsewhere (the tests on Linux) the fonts must be installed by other means, so this does
    nothing. Safe to call more than once; returns how many files were loaded.
    """
    global _fonts_registered
    if _fonts_registered or sys.platform != "win32":
        return 0
    _fonts_registered = True
    loaded = 0
    try:
        import ctypes
        add = ctypes.windll.gdi32.AddFontResourceExW
        for name in sorted(os.listdir(FONTS_DIR)):
            if name.lower().endswith((".ttf", ".otf")):
                # The return value is the number of fonts added (0 means it failed).
                loaded += bool(add(os.path.join(FONTS_DIR, name), 0x10, 0))
    except Exception:
        pass                                  # no fonts folder or no GDI: Tk falls back
    return loaded


def font(size, bold=False):
    """Returns a tkinter font description in the chosen app font (Roboto Bold by default).

    size is in pixels at 100 % scaling. The size is negative on purpose: for tkinter a
    negative font size means pixels, a positive one means points. Pixels scale exactly
    like all other sizes through px(), so text and boxes stay in proportion.
    bold asks for bold text; when FONT_BOLD is on, every text is bold anyway.
    If the family is not installed, Tk quietly uses a similar font instead.
    """
    return (FONT_FAMILY, -px(size), "bold" if (bold or FONT_BOLD) else "normal")


# ---------- Colour helpers ----------
def rgb(h):
    """Turns a hex colour like "#7c5cff" into a tuple of numbers (124, 92, 255)."""
    h = h.lstrip("#")
    # Every two hex digits are one channel: red at 0-1, green at 2-3, blue at 4-5.
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def hexc(c):
    """Turns (red, green, blue) numbers back into hex text like "#7c5cff".

    Values are cut to the range 0-255 first, so the result of colour arithmetic is always a
    valid colour. Extra values after the first three (e.g. transparency) are ignored.
    """
    return "#%02x%02x%02x" % tuple(int(max(0, min(255, v))) for v in c[:3])


def mix(c1, c2, t):
    """Blends two hex colours. t = 0 gives c1, t = 1 gives c2, 0.5 the colour halfway."""
    a, b = rgb(c1), rgb(c2)
    return hexc([a[i] + (b[i] - a[i]) * t for i in range(3)])


def lighten(c, t=0.15):
    """Makes a colour lighter by mixing in white (t = share of white, 0-1)."""
    return mix(c, "#ffffff", t)


def darken(c, t=0.2):
    """Makes a colour darker by mixing in black (t = share of black, 0-1)."""
    return mix(c, "#000000", t)


def hue_colors(h):
    """Returns two bright colours (c1, c2) for a hue h between 0 and 1 (0 = red, around the
    colour wheel and back to red at 1).

    game.py calls this for every step of the roll animation, so the portrait's frame changes
    colour while it rolls. c2 is a bit further around the colour wheel than c1, which gives
    a two-colour gradient.
    """
    # Round the hue to one of 24 steps (15 degrees each). So there are at most 24 different
    # colour pairs. Pictures drawn with these colours are kept in caches (lru_cache in
    # graphics.py), and few different pairs means those cached pictures can be reused.
    q = (round(h * 24) / 24) % 1.0
    # HSV = hue, saturation, value (brightness). 0.62 saturation gives strong but not
    # glaring colours; 1.0 is full brightness. colorsys returns 0-1, hence * 255.
    c1 = hexc([v * 255 for v in colorsys.hsv_to_rgb(q, 0.62, 1.0)])
    # 0.12 = about 43 degrees further on the colour wheel for the second colour.
    c2 = hexc([v * 255 for v in colorsys.hsv_to_rgb((q + 0.12) % 1.0, 0.62, 1.0)])
    return c1, c2


# Red tones for the lives (heart button, lives bar in widgets.py LivesPanel)
LIFE_RED, LIFE_ROSE, LIFE_DARK = "#ef4444", "#fb7185", "#b91c1c"
OFF_BAR_A, OFF_BAR_B = "#3d3d44", "#55555d"            # bar colours of a greyed-out panel
HEAD_COLOR = "#c4363c"                              # the reddish headline (one colour)
DEFAULT_HEADLINE = "Fog Roulette"
HEADLINE_MAX = 32       # longest headline the user may type (in characters)

PANEL_HEIGHT = 72       # height of the lives and progress panels (widgets.py), before px()

GRID_SIZES = [11, 10.5, 10, 9.5, 9, 8.5, 8]      # name plate font sizes tried one after the other
GRID_TWO_LINE = [8, 7.5, 7, 6.5, 6]               # ... then the name on two lines
