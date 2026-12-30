"""Fog Roulette - Pictures drawn with Pillow: rounded cards, frames, glows, icons, little symbols.

What this file is responsible for
    tkinter itself can only draw simple shapes with jagged edges, so every nicer-looking part
    of the interface (rounded cards and buttons, gradient bars, picture frames, glows, the app
    icon, the heart and trophy symbols, the window buttons) is drawn here as a picture with
    Pillow (the PIL module) and then shown on a tkinter Canvas or Label.

Main parts, in the order they appear
    1. Shape helpers: _mask (a rounded-rectangle stencil), rounded_img, gradient_strip,
       gradient_rounded, frame_layer / frame_img, nameplate_img, glow_img,
       check_badge.
    2. App icons: ICON_PRESETS, app_icon_image(), export_icon() (for the .exe).
    3. Small symbols: alt_button_img (styles button), heart_img, trophy_img, shortcut_img, flag_img
       and wins_bar_img (the bar and the flags of the gamemodes),
       panel_metrics (shared sizes of the Lives / Completion panels), knob_img (slider knob),
       caption_glyph (minimize / maximize / close symbols of the custom title bar).

How it connects to the other files
    widgets.py, grid.py, lists.py, app.py and settings.py call these functions to get their
    pictures. images.py uses _mask and frame_layer to make the grid tiles. Colours and the
    helpers px(), font(), rgb(), mix(), lighten(), darken() come from theme.py; APP_DIR (where
    the .ico file is written) comes from config.py. fog_roulette.py calls export_icon() when
    it is started with --export-icon (used by build_exe.bat).

Important ideas
    - Supersampling (SS, from theme.py, = 4): a shape is drawn SS times bigger than needed and
      then shrunk with the LANCZOS filter. Shrinking blends the edge pixels, which gives
      smooth ("antialiased") curves instead of stair steps.
    - Masks: an "L" image is a greyscale image with one number per pixel (0..255). Used as
      the alpha channel (putalpha), 255 means fully visible and 0 fully transparent, so a
      mask works like a stencil. ImageChops.subtract(outer, inner) of two masks leaves only
      the ring between them; ImageChops.multiply keeps only where both masks are visible.
    - PhotoImage (ImageTk.PhotoImage): turns a Pillow image into a picture tkinter can show.
      tkinter does not keep it alive by itself: if no Python variable refers to it any more,
      it is deleted and the picture silently disappears from the screen. That is why the
      widgets store the images they show in lists such as self.refs.
    - A PhotoImage can only be made in the main thread, after the main window exists. The
      functions that return a plain Pillow image (gradient_strip, frame_layer,
      app_icon_image, caption_glyph) can also be used in worker threads; images.py relies
      on that for frame_layer.
    - lru_cache (from functools): remembers the result for each combination of arguments.
      Calling the function again with the same arguments returns the stored result at once
      instead of drawing again. maxsize is how many results are kept; when full, the least
      recently used one is dropped. Therefore every argument must be hashable (numbers,
      strings, tuples - not lists), and a cached image must never be changed in place,
      because everyone who asks for it gets the same object.
"""
import math
import os
import shutil
from functools import lru_cache
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageTk
from .config import APP_DIR
from .theme import ACCENT, ACCENT2, BORDER, CARD, DIM, GOLD, GREEN, LIFE_RED, MUTED, SS, SURFACE, TEXT, darken, font, lighten, mix, px, rgb
# The module itself is imported too, so theme.SCALE is read when it is used. A plain
# "from .theme import SCALE" would copy the value at import time, before the app has set
# the real display scaling.
from . import theme


# ---------- Image helpers (antialiased rounded shapes) ----------
def _mask(w, h, r, inset=0):
    """A rounded-rectangle stencil ("L" image) at SS times the size: 255 inside, 0 outside.

    w, h, r are the real (small) width, height and corner radius; inset shrinks the shape by
    that many real pixels on every side (and the radius with it), which is how the inner edge
    of a border is made. The result is still big: callers shrink it (or the image it is used
    on) back to w x h afterwards. Used throughout this file and by images.py and widgets.py.
    """
    m = Image.new("L", (w * SS, h * SS), 0)
    # Pillow's coordinates include the last pixel, hence the "- 1" on the right and bottom.
    ImageDraw.Draw(m).rounded_rectangle(
        [inset * SS, inset * SS, (w - inset) * SS - 1, (h - inset) * SS - 1],
        radius=max(r - inset, 0) * SS, fill=255)
    return m


@lru_cache(maxsize=1024)
def rounded_img(w, h, r, fill, outline=None, ow=0):
    """Rounded rectangle. fill=None with an outline gives a transparent frame.

    w, h: size in screen pixels; r: corner radius; fill and outline: hex colours; ow: width of
    the outline in pixels. Returns a PhotoImage (cached, see the module docstring). Used for
    cards, panels, bars and buttons all over the interface. Main thread only.
    """
    w, h = max(int(w), 2), max(int(h), 2)        # never 0 or negative, even for tiny widgets
    size = (w * SS, h * SS)
    outer = _mask(w, h, r)
    if outline and ow:
        inner = _mask(w, h, r, ow)
        if fill is None:
            # Only the ring between the outer and the inner shape is visible.
            alpha = ImageChops.subtract(outer, inner)
            layer = Image.new("RGBA", size, rgb(outline) + (255,))
        else:
            # The whole shape in the outline colour, with the fill colour pasted over the
            # inner part (the inner mask is the stencil for the paste).
            alpha = outer
            layer = Image.new("RGBA", size, rgb(outline) + (255,))
            layer.paste(Image.new("RGBA", size, rgb(fill) + (255,)), (0, 0), inner)
    else:
        alpha = outer
        layer = Image.new("RGBA", size, rgb(fill) + (255,))
    layer.putalpha(alpha)
    return ImageTk.PhotoImage(layer.resize((w, h), Image.LANCZOS))


def gradient_strip(w, h, c1, c2):
    """A w x h RGB Pillow image that fades from colour c1 (left) to c2 (right).

    Only one row of pixels is calculated, then stretched to the full height (NEAREST simply
    repeats the row, which is fast and exact here). Not cached and no PhotoImage, so it is
    safe in any thread. Used by the other gradient pictures and by app.py / widgets.py.
    """
    a, b = rgb(c1), rgb(c2)
    row = Image.new("RGB", (w, 1))
    pix = row.load()                             # direct pixel access, faster than putpixel
    for x in range(w):
        t = x / max(w - 1, 1)                    # 0.0 at the left edge, 1.0 at the right edge
        pix[x, 0] = tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))
    return row.resize((w, h), Image.NEAREST)


@lru_cache(maxsize=256)
def gradient_rounded(w, h, r, c1, c2):
    """A rounded rectangle filled with a left-to-right gradient from c1 to c2 (a PhotoImage).

    Used for primary buttons and the filled part of progress bars and sliders in widgets.py.
    Main thread only.
    """
    w, h = max(int(w), 2), max(int(h), 2)
    layer = gradient_strip(w * SS, h * SS, c1, c2).convert("RGBA")
    layer.putalpha(_mask(w, h, r))
    return ImageTk.PhotoImage(layer.resize((w, h), Image.LANCZOS))


FRAME_MATTE = "#18181a"     # the dark "mat" between a picture frame and its picture


def frame_layer(size, r, ow, gap, c1, c2, matte=FRAME_MATTE):
    """A picture frame: gradient ring (ow) + dark mat (gap) + a fine inner line.
    The middle is filled with the mat colour; the picture is pasted on top of it.

    size: width and height of the square; r: corner radius; ow: width of the gradient ring;
    gap: width of the mat inside it; c1 -> c2: the gradient colours. Returns a plain Pillow
    RGBA image (no PhotoImage, not cached), so images.py can use it in worker threads for
    the grid tiles; frame_img() below wraps it for the big portrait.
    """
    big = size * SS
    outer = _mask(size, size, r)
    inner = _mask(size, size, r, ow)
    # The mat colour covers everything inside the ring.
    layer = Image.new("RGBA", (big, big), rgb(matte) + (255,))
    layer.putalpha(inner)
    ring = gradient_strip(big, big, c1, c2).convert("RGBA")
    ring.putalpha(ImageChops.subtract(outer, inner))
    layer.alpha_composite(ring)
    if gap >= 2:                                         # fine highlight just around the picture
        # A 1-pixel ring at the inner edge of the mat, in a colour between the frame
        # colours and the mat. With a mat narrower than 2 px there is no room for it.
        line = ImageChops.subtract(_mask(size, size, r, ow + gap - 1),
                                   _mask(size, size, r, ow + gap))
        hair = Image.new("RGBA", (big, big), rgb(mix(mix(c1, c2, .5), matte, .45)) + (255,))
        hair.putalpha(line)
        layer.alpha_composite(hair)
    return layer.resize((size, size), Image.LANCZOS)


@lru_cache(maxsize=64)
def frame_img(size, r, ow, gap, c1, c2):
    """frame_layer() as a cached PhotoImage, for the frame around the big portrait
    (widgets.py). Main thread only."""
    return ImageTk.PhotoImage(frame_layer(size, r, ow, gap, c1, c2))


PLATE = "#18181a"           # the dark body of a name plate


@lru_cache(maxsize=64)
def nameplate_img(w, h, r, c1, c2, rivet=2):
    """A little name plate: dark plate with a fine border, a gradient underline along the
    bottom edge and a rivet at each end. The text is drawn on top of it.

    w, h: size; r: corner radius; c1 -> c2: colours of the underline; rivet: radius of the
    rivets in pixels. Returns a PhotoImage. Used under the portrait (portrait.py) and on the
    grid cards (grid.py). Main thread only.
    """
    w, h = max(int(w), 8), max(int(h), 8)
    big = (w * SS, h * SS)
    outer, inner = _mask(w, h, r), _mask(w, h, r, 1)    # inset 1 = a 1-pixel border
    layer = Image.new("RGBA", big, rgb(BORDER) + (255,))
    layer.paste(Image.new("RGBA", big, rgb(PLATE) + (255,)), (0, 0), inner)
    ln = max(2, round(h * .085))                        # underline thickness
    # A stencil for the underline: a band just above the bottom border.
    rows = Image.new("L", big, 0)
    ImageDraw.Draw(rows).rectangle([0, (h - 1 - ln) * SS, w * SS, (h - 1) * SS - 1], fill=255)
    line = gradient_strip(*big, c1, c2).convert("RGBA")
    # multiply = only where both stencils are visible: the band, cut to the rounded inside.
    line.putalpha(ImageChops.multiply(inner, rows))
    layer.alpha_composite(line)
    dot = ImageDraw.Draw(layer)
    for cx in (h // 2, w - h // 2):                     # the two rivets
        # Centred vertically in the part above the underline.
        x, y, rr = cx * SS, (h - ln) * SS // 2, rivet * SS
        dot.ellipse([x - rr, y - rr, x + rr, y + rr], fill=rgb(mix(DIM, PLATE, .4)) + (255,))
    # Last step: cut the rounded corners out of the finished picture.
    layer.putalpha(ImageChops.multiply(layer.getchannel("A"), outer))
    return ImageTk.PhotoImage(layer.resize((w, h), Image.LANCZOS))


@lru_cache(maxsize=64)
def glow_img(w, h, r, color, blur, alpha=190):
    """Soft glow behind a rounded rectangle. Returns (image, padding).

    w, h, r: the rectangle the glow belongs to; color: glow colour; blur: how far the glow
    spreads; alpha: its strength (0..255). The picture is bigger than w x h by `padding` on
    every side, so the caller places it `padding` pixels up and left of the rectangle.
    Used for the selected grid card (grid.py), the portrait (portrait.py) and the loading window.
    Main thread only.
    """
    pad = blur * 3                               # room for the blur to fade out completely
    # The opposite of supersampling: a blurred shape has no sharp edges to keep, so it is
    # drawn at HALF size (4 times fewer pixels, much faster blur) and enlarged afterwards.
    sw, sh = (w + 2 * pad) // 2, (h + 2 * pad) // 2
    # The transparent background has the glow colour too (alpha 0). With transparent black,
    # the blur would mix in black and give the glow a dark, dirty edge.
    img = Image.new("RGBA", (sw, sh), rgb(color) + (0,))
    ImageDraw.Draw(img).rounded_rectangle(
        [pad // 2, pad // 2, pad // 2 + w // 2, pad // 2 + h // 2],
        radius=max(r // 2, 1), fill=rgb(color) + (alpha,))
    img = img.filter(ImageFilter.GaussianBlur(max(blur / 2, 1)))
    img = img.resize((w + 2 * pad, h + 2 * pad), Image.BILINEAR)
    return ImageTk.PhotoImage(img), pad


@lru_cache(maxsize=16)
def check_badge(size, bg):
    """A round badge with a white check mark, size x size pixels, on colour bg.

    Marks completed characters on the grid (grid.py) and checked boxes in lists.py.
    Returns a PhotoImage. Main thread only.
    """
    s = size * SS
    big = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    d.ellipse([0, 0, s - 1, s - 1], fill=rgb(bg) + (255,))
    # The check mark: three points as fractions of the badge size; joint="curve" rounds
    # the corner where the two strokes meet.
    d.line([(s * .28, s * .52), (s * .44, s * .68), (s * .74, s * .34)],
           fill=(255, 255, 255, 255), width=max(2, int(s * .12)), joint="curve")
    return ImageTk.PhotoImage(big.resize((size, size), Image.LANCZOS))


APP_ICO = os.path.join(APP_DIR, "app_icon.ico")          # generated for the Windows taskbar
# An .ico file holds the same icon in several sizes; Windows picks the best one for each
# place (title bar, taskbar, Alt+Tab, Explorer).
ICON_SIZES = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
DEFAULT_ICON = "violet"
# The keys are saved in the settings file (state.py checks them), so do not rename them.
ICON_PRESETS = [   # key, label, gradient start, gradient end
    ("violet", "Violet", "#7c5cff", "#22d3ee"),
    ("sunset", "Sunset", "#f97316", "#ec4899"),
    ("forest", "Forest", "#059669", "#a3e635"),
    ("crimson", "Crimson", "#dc2626", "#7c3aed"),
    ("gold", "Gold", "#f59e0b", "#ef4444"),
    ("graphite", "Graphite", "#3f3f46", "#a1a1aa"),
]


@lru_cache(maxsize=16)
def app_icon_image(key):
    """256 x 256 app icon: a rounded gradient tile with a white die (five pips).

    key is one of the keys in ICON_PRESETS (an unknown key raises StopIteration). Returns a
    plain Pillow RGBA image (no PhotoImage). It is cached, so callers must not change it in
    place - settings.py only makes resized copies of it. Used by settings.py for the window
    icon and the icon choices, and by export_icon().
    """
    c1, c2 = next((a, b) for k, _, a, b in ICON_PRESETS if k == key)
    S = 1024                                     # drawn at 4 x 256 for smooth edges
    # linear_gradient("L") is a 256 x 256 greyscale image going from black (top) to white
    # (bottom). Averaging it with a copy turned by 90 degrees gives a diagonal gradient.
    grad = Image.linear_gradient("L").resize((S, S), Image.BILINEAR)
    diag = Image.blend(grad, grad.transpose(Image.ROTATE_90), 0.5)       # top-left -> bottom-right
    # composite() takes c2 where the mask is white and c1 where it is black.
    tile = Image.composite(Image.new("RGB", (S, S), rgb(c2)), Image.new("RGB", (S, S), rgb(c1)),
                           diag).convert("RGBA")
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, S - 1, S - 1], radius=int(S * .22), fill=255)
    tile.putalpha(mask)
    d = ImageDraw.Draw(tile)
    # The white die in the middle 60 % of the tile.
    d.rounded_rectangle([S * .2, S * .2, S * .8, S * .8], radius=int(S * .15),
                        fill=(255, 255, 255, 255))
    pip = rgb(darken(mix(c1, c2, .5), .25)) + (255,)
    r = S * .06
    # Five pips like the "5" side of a die: four corners and the centre.
    for fx, fy in ((.34, .34), (.66, .34), (.5, .5), (.34, .66), (.66, .66)):
        d.ellipse([S * fx - r, S * fy - r, S * fx + r, S * fy + r], fill=pip)
    return tile.resize((256, 256), Image.LANCZOS)


def is_default_icon(path):
    """True when this .ico file shows the default icon (older versions of build_exe.bat left
    one next to the script). Compared as pictures, with a little tolerance."""
    try:
        with Image.open(path) as im:
            shown = im.convert("RGBA").resize((256, 256))
    except Exception:
        return False
    diff = ImageChops.difference(shown, app_icon_image(DEFAULT_ICON).convert("RGBA"))
    return max(high for _low, high in diff.getextrema()) < 24


def export_icon(path, own="app_icon.ico"):
    """Writes the icon for the .exe file (.ico). Returns a short text that says which one it is.

    The first one that exists: your own file next to build_exe.bat (own), the icon chosen in
    Settings (APP_ICO, written by apply_icon in settings.py), the default icon.
    Called by fog_roulette.py when it is started as "fog_roulette.py --export-icon <path>",
    which build_exe.bat does on every build.
    """
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    for source, text in ((own, "your own app_icon.ico"), (APP_ICO, "the one chosen in Settings")):
        if not os.path.exists(source) or (source == own and is_default_icon(source)):
            continue
        try:
            with Image.open(source) as im:
                im.load()                                 # a damaged file fails here
            shutil.copyfile(source, path)
            return text
        except Exception:
            continue                                      # not readable: the next one
    app_icon_image(DEFAULT_ICON).save(path, format="ICO", sizes=ICON_SIZES)
    return "the default icon"


@lru_cache(maxsize=16)
def alt_button_img(size, active):
    """The little styles button: two arrows chasing each other in a circle. Filled with the
    accent colours while an alternate style is shown.

    size: diameter in pixels; active: True while the character shows an alternate picture.
    Returns a PhotoImage. Used on the grid cards (grid.py) and the portrait (portrait.py).
    """
    big = size * SS
    # A radius of half the size makes the rounded square a circle.
    outer, inner = _mask(size, size, size // 2), _mask(size, size, size // 2, 1)
    if active:
        layer = gradient_strip(big, big, ACCENT, ACCENT2).convert("RGBA")
        fg = "#ffffff"
    else:
        # A dark circle with a 1-pixel border.
        layer = Image.new("RGBA", (big, big), rgb(BORDER) + (255,))
        layer.paste(Image.new("RGBA", (big, big), rgb(CARD) + (255,)), (0, 0), inner)
        fg = TEXT
    d = ImageDraw.Draw(layer)
    # c: centre, R: radius of the arrows' circle, lw: line width.
    c, R, lw = big / 2, big * .25, max(int(big * .075), 2)
    # Pillow measures angles in degrees, clockwise, starting at 3 o'clock (because the y axis
    # points down). The two arcs leave gaps around 180-200 and 0-20 degrees for the heads.
    for start, end in ((200, 335), (20, 155)):             # two arcs, an arrow head at each end
        d.arc([c - R, c - R, c + R, c + R], start, end, fill=rgb(fg) + (255,), width=lw)
        a_ = math.radians(end)
        # px_, py_: the end point of the arc, where the arrow head sits.
        px_, py_ = c + R * math.cos(a_), c + R * math.sin(a_)
        tx, ty = -math.sin(a_), math.cos(a_)               # clockwise direction
        nx, ny = math.cos(a_), math.sin(a_)                # outwards, away from the centre
        h, w = lw * 2.3, lw * 1.9                          # head length and half width
        # A triangle: the tip ahead along the circle, the two back corners on both sides of
        # the line, slightly behind the arc's end.
        d.polygon([(px_ + tx * h, py_ + ty * h),
                   (px_ - tx * lw * .4 + nx * w, py_ - ty * lw * .4 + ny * w),
                   (px_ - tx * lw * .4 - nx * w, py_ - ty * lw * .4 - ny * w)],
                  fill=rgb(fg) + (255,))
    layer.putalpha(outer)
    return ImageTk.PhotoImage(layer.resize((size, size), Image.LANCZOS))


@lru_cache(maxsize=16)
def heart_img(size, color):
    """A filled heart, size x size pixels, in a hex colour, on a transparent background.

    Drawn as two circles (the top bumps) plus a triangle pointing down. Used in the Lives
    panel (widgets.py). Returns a PhotoImage. Main thread only.
    """
    big = size * SS
    layer = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d, col = ImageDraw.Draw(layer), rgb(color) + (255,)
    r = big * .26
    for cx in (big * .30, big * .70):
        d.ellipse([cx - r, big * .10, cx + r, big * .10 + 2 * r], fill=col)
    d.polygon([(big * .045, big * .43), (big * .955, big * .43), (big * .5, big * .93)], fill=col)
    return ImageTk.PhotoImage(layer.resize((size, size), Image.LANCZOS))


def _draw_trophy(d, P, size_px, col):
    """A little cup with handles, stem and base (P maps 0..1 coordinates onto the canvas).

    d is an ImageDraw to draw on; P(x, y) turns positions given as fractions (0..1) of the
    symbol into canvas coordinates, so the same drawing fits any size and position;
    size_px is the symbol's size in canvas pixels (for the handle width); col an RGBA tuple.
    Shared by trophy_img() and shortcut_img().
    """
    lw = max(SS, int(size_px * 0.075))           # handle width: at least one real pixel
    # The cup: a six-cornered shape, wide at the top, narrowing to the stem.
    d.polygon([P(0.27, 0.10), P(0.73, 0.10), P(0.69, 0.46), P(0.58, 0.60),
               P(0.42, 0.60), P(0.31, 0.46)], fill=col)
    # Handles: the left half (90..270 degrees) and right half (270..90) of two ovals.
    d.arc([*P(0.06, 0.16), *P(0.37, 0.50)], 90, 270, fill=col, width=lw)
    d.arc([*P(0.63, 0.16), *P(0.94, 0.50)], 270, 90, fill=col, width=lw)
    d.rectangle([*P(0.45, 0.58), *P(0.55, 0.78)], fill=col)                  # stem
    d.rounded_rectangle([*P(0.29, 0.78), *P(0.71, 0.91)], radius=size_px * 0.04, fill=col)  # base


@lru_cache(maxsize=8)
def trophy_img(size, color):
    """A trophy symbol, size x size pixels, in a hex colour, on a transparent background.

    Used in the Completion panel (widgets.py). Returns a PhotoImage. Main thread only.
    """
    big = size * SS
    layer = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    _draw_trophy(ImageDraw.Draw(layer), lambda x, y: (x * big, y * big), big, rgb(color) + (255,))
    return ImageTk.PhotoImage(layer.resize((size, size), Image.LANCZOS))


COST = "#fb923c"            # orange: the shortcut for Losses Cost Wins
BALL = "#c9e265"            # tennis ball yellow: the shortcut for Matchpoint Required
RISK = "#ea6a12"            # a darker orange: completed, but not behind a checkpoint yet


@lru_cache(maxsize=32)
def shortcut_img(kind, size, active, hover=False):
    """Little round shortcut button on the portrait: a heart (lives), a padlock (Completion
    Required), "-1" (Losses Cost Wins, both matchpoint.py), a flag (Own Checkpoints), growing steps
    (Growing Distance, both checkpoint.py) or a trophy (completion).

    kind: "lives" for the heart, "required" for the padlock, "cost" for the "-1", "flag",
    "growing" for the steps, "cost_check" for "-C" (Losses Cost Checkpoints), "pick_roll" /
    "pick_order" / "pick_free" for the dice, the crossed out dice and the arrow (picking.py),
    "match" for a tennis ball (Matchpoint Required, checkpoint.py), "norepeat" for a crossed out R and
    "reroll" for two rolling dice, "once" for "1x" (No Repetition, Reroll Allowed, Per Character, loadout.py), anything else for the trophy.
    size: diameter in pixels; active: the feature is switched on (coloured); hover: the mouse is over the button
    (slightly lighter). Returns a PhotoImage. Used by the portrait in portrait.py.
    """
    big = size * SS
    layer = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    accent = {"lives": LIFE_RED, "required": ACCENT2, "cost": COST, "cost_check": COST,
              "pick_roll": ACCENT2, "pick_order": GOLD, "pick_free": GREEN,
              "flag": GREEN, "growing": ACCENT, "match": BALL, "norepeat": ACCENT2,
              "reroll": GREEN, "once": GOLD}.get(kind, GOLD)
    # (hover also makes a switched-on button lighter, so flash_shortcut can be seen on it)
    fill = mix(accent, SURFACE, 0.55 if hover else 0.80) if active else (lighten(CARD, 0.06) if hover else CARD)
    edge = accent if active else (DIM if hover else BORDER)
    ink = accent if active else (MUTED if hover else DIM)
    # A filled circle in the edge colour, then a slightly smaller one in the fill colour on
    # top of it, which leaves a ring.
    d.ellipse([0, 0, big - 1, big - 1], fill=rgb(edge) + (255,))
    inset = max(SS, int(big * 0.045))
    d.ellipse([inset, inset, big - 1 - inset, big - 1 - inset], fill=rgb(fill) + (255,))
    col = rgb(ink) + (255,)
    # f: how much of the button the symbol fills (the trophy looks smaller, so it gets more).
    # off: the margin that centres the symbol.
    f = 0.56 if kind == "lives" else 0.62
    off = big * (1 - f) / 2

    def P(x, y):
        """Maps a 0..1 position in the symbol to a position on the button."""
        return (off + x * big * f, off + y * big * f)
    if kind == "lives":
        # The same heart as heart_img(): two circles and a triangle.
        r = 0.26 * big * f
        for cx in (0.30, 0.70):
            x, y = P(cx, 0.36)
            d.ellipse([x - r, y - r, x + r, y + r], fill=col)
        d.polygon([P(0.045, 0.43), P(0.955, 0.43), P(0.5, 0.93)], fill=col)
    elif kind == "required":                                 # padlock: a ring, then the body
        lw = max(SS, int(big * f * 0.12))
        d.arc([*P(0.27, 0.06), *P(0.73, 0.64)], 180, 360, fill=col, width=lw)
        for left, right in ((0.27, 0.39), (0.61, 0.73)):     # its two straight ends
            d.rectangle([*P(left, 0.34), *P(right, 0.50)], fill=col)
        d.rounded_rectangle([*P(0.16, 0.42), *P(0.84, 0.92)], radius=big * f * 0.10, fill=col)
    elif kind == "cost":                                     # "-1", drawn as shapes
        d.rounded_rectangle([*P(0.04, 0.47), *P(0.44, 0.61)], radius=big * f * 0.05, fill=col)
        d.rounded_rectangle([*P(0.70, 0.14), *P(0.86, 0.90)], radius=big * f * 0.05, fill=col)
        d.line([P(0.56, 0.36), P(0.78, 0.20)], fill=col, width=int(big * f * 0.15), joint="curve")
    elif kind == "cost_check":                               # "-C"
        d.rounded_rectangle([*P(-0.02, 0.45), *P(0.30, 0.59)], radius=big * f * 0.05, fill=col)
        d.arc([*P(0.38, 0.14), *P(1.10, 0.90)], 48, 312, fill=col, width=int(big * f * 0.17))
    elif kind in ("pick_roll", "pick_order"):                # a die with five pips
        d.rounded_rectangle([*P(0.08, 0.08), *P(0.92, 0.92)], radius=big * f * 0.18, fill=col)
        r = big * f * 0.085
        for fx, fy in ((.29, .29), (.71, .29), (.5, .5), (.29, .71), (.71, .71)):
            x, y = P(fx, fy)
            d.ellipse([x - r, y - r, x + r, y + r], fill=rgb(fill) + (255,))
        if kind == "pick_order":                             # crossed out, with a gap beside the line
            d.line([P(1.06, -0.06), P(-0.06, 1.06)], fill=rgb(fill) + (255,), width=int(big * f * 0.34))
            d.line([P(1.04, -0.04), P(-0.04, 1.04)], fill=col, width=int(big * f * 0.13))
    elif kind == "pick_free":                                # a mouse pointer
        d.polygon([P(0.22, 0.02), P(0.22, 0.86), P(0.41, 0.69), P(0.54, 0.98), P(0.68, 0.92),
                   P(0.55, 0.63), P(0.82, 0.62)], fill=col)
    elif kind == "match":                                    # a tennis ball with its two seams
        d.ellipse([*P(0.03, 0.03), *P(0.97, 0.97)], fill=col)
        # (arcs in the colour of the button, no longer than the ball)
        for x0, a, b in ((-0.66, -62, 62), (0.72, 118, 242)):
            d.arc([*P(x0, 0.03), *P(x0 + 0.94, 0.97)], a, b, fill=rgb(fill) + (255,), width=int(big * f * 0.09))
    elif kind == "norepeat":                                 # an R, crossed out like the dice
        d.rectangle([*P(0.20, 0.06), *P(0.37, 0.94)], fill=col)
        for ink, edge, right in ((col, 0.0, 0.0), (rgb(fill) + (255,), 0.15, 0.17)):    # its bow, then the hole
            d.rectangle([*P(0.20 + right, 0.06 + edge), *P(0.55, 0.60 - edge)], fill=ink)
            d.ellipse([*P(0.28 + edge, 0.06 + edge), *P(0.82 - edge, 0.60 - edge)], fill=ink)
        d.polygon([P(0.42, 0.56), P(0.61, 0.56), P(0.88, 0.94), P(0.67, 0.94)], fill=col)
        d.line([P(-0.14, 0.86), P(1.14, 0.14)], fill=rgb(fill) + (255,), width=int(big * f * 0.20))
        d.line([P(-0.12, 0.85), P(1.12, 0.15)], fill=col, width=int(big * f * 0.10))
    elif kind == "once":                                     # "1x"
        d.rounded_rectangle([*P(0.18, 0.08), *P(0.36, 0.92)], radius=big * f * 0.05, fill=col)
        d.line([P(0.02, 0.32), P(0.28, 0.14)], fill=col, width=int(big * f * 0.16), joint="curve")
        for ends in ((0.56, 0.46, 0.98, 0.88), (0.98, 0.46, 0.56, 0.88)):
            d.line([P(*ends[:2]), P(*ends[2:])], fill=col, width=int(big * f * 0.15))
    elif kind == "reroll":                                   # two tilted dice, with lines of the movement
        for cx, cy, half, turn, pips in ((0.22, 0.70, 0.25, 18, ((-1, -1), (1, 1))),
                                         (0.76, 0.36, 0.25, -26, ((0, 0),))):
            cos, sin = math.cos(math.radians(turn)), math.sin(math.radians(turn))

            def at(x, y):
                """A point of the die (its centre is 0, 0) on the button."""
                return P(cx + x * cos - y * sin, cy + x * sin + y * cos)
            d.polygon([at(-half, -half), at(half, -half), at(half, half), at(-half, half)], fill=col)
            r = big * f * (0.075 if pips[1:] else 0.10)
            for ax, ay in pips:
                x, y = at(ax * half * .5, ay * half * .5)
                d.ellipse([x - r, y - r, x + r, y + r], fill=rgb(fill) + (255,))
        for a, b in (((-0.02, 0.26), (0.28, 0.02)), ((0.70, 0.98), (1.02, 0.76))):
            d.line([P(*a), P(*b)], fill=col, width=int(big * f * 0.08))
    elif kind == "flag":
        _draw_flag(d, P, big * f, col)
    elif kind == "growing":                                  # three steps, each one higher
        for i, top in enumerate((0.66, 0.42, 0.16)):
            d.rounded_rectangle([*P(0.10 + 0.29 * i, top), *P(0.32 + 0.29 * i, 0.88)],
                                radius=big * f * 0.05, fill=col)
    else:                                                    # trophy
        _draw_trophy(d, P, big * f, col)
    return ImageTk.PhotoImage(layer.resize((size, size), Image.LANCZOS))


def _draw_flag(d, P, size_px, col):
    """Draws a flag on a pole with the ImageDraw d. P maps a 0..1 position to a point; size_px is
    the size of the symbol; col an (r, g, b, a) colour."""
    d.rounded_rectangle([*P(0.16, 0.04), *P(0.27, 0.98)], radius=size_px * 0.05, fill=col)
    d.polygon([P(0.27, 0.10), P(0.92, 0.33), P(0.27, 0.58)], fill=col)


@lru_cache(maxsize=32)
def flag_img(size, color):
    """A small flag, size x size pixels, for the completion bar (StatsPanel in portrait.py). Its pole
    begins at the left edge. Returns a PhotoImage. Main thread only."""
    big = size * SS
    layer = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    _draw_flag(ImageDraw.Draw(layer), lambda x, y: ((x - .16) * big, y * big), big, rgb(color) + (255,))
    return ImageTk.PhotoImage(layer.resize((size, size), Image.LANCZOS))


@lru_cache(maxsize=64)
def wins_bar_img(w, h, wins, needed, c1, c2):
    """The small wins bar on the portrait (matchpoint.py): a pill, filled from the left with a
    gradient (c1 to c2) as far as `wins` of `needed`. Up to ten wins get a thin line between
    them, so they can be counted.

    w, h: size in screen pixels. The number on it is drawn by the portrait (portrait.py).
    Returns a PhotoImage. Main thread only.
    """
    big_w, big_h = w * SS, h * SS
    layer = Image.new("RGBA", (big_w, big_h), rgb(PLATE) + (255,))
    fill = round(big_w * min(wins, needed) / max(needed, 1))
    if fill > 0:
        # The gradient spans the whole bar, so its colours do not move when it fills up.
        layer.paste(gradient_strip(big_w, big_h, c1, c2).crop((0, 0, fill, big_h)), (0, 0))
    if needed <= 10:
        d = ImageDraw.Draw(layer)
        for i in range(1, needed):
            x = round(big_w * i / needed)
            d.line([x, 0, x, big_h], fill=rgb(SURFACE) + (255,), width=SS)
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle([0, 0, big_w - 1, big_h - 1], radius=big_h // 2, outline=rgb(BORDER) + (255,), width=SS)
    layer.putalpha(_mask(w, h, h // 2))
    return ImageTk.PhotoImage(layer.resize((w, h), Image.LANCZOS))


def panel_metrics(h):
    """Lives and Completion panels share these sizes, so they look like a pair.

    h is the panel height in pixels. Returns a dict, all in screen pixels: pad (left and
    right margin), icon (symbol size), cy (vertical centre of the symbol), base (baseline of
    the big number), bar_h and bar_y (height and top of the progress bar, measured from the
    bottom so it stays at the bottom), count_font and small_font (tkinter fonts for "3" and
    "/ 5"), gap (space between symbol and number). Not cached, because px() depends on the
    display scaling. Used by the two panel classes in widgets.py.
    """
    pad, bar_h = px(20), px(10)
    return dict(pad=pad, icon=px(30), cy=px(27), base=px(27) + px(13), bar_h=bar_h,
                bar_y=h - px(18) - bar_h, count_font=font(22, True), small_font=font(14, True),
                gap=px(12))


@lru_cache(maxsize=8)
def knob_img(d):
    """The slider knob: a white circle of diameter d with an accent-coloured centre.

    Used by the volume slider in widgets.py. Returns a PhotoImage. Main thread only.
    """
    s = d * SS
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    dr = ImageDraw.Draw(img)
    dr.ellipse([0, 0, s - 1, s - 1], fill=(255, 255, 255, 255))
    dr.ellipse([s * .2, s * .2, s * .8, s * .8], fill=rgb(ACCENT) + (255,))
    return ImageTk.PhotoImage(img.resize((d, d), Image.LANCZOS))


def caption_glyph(kind, color, w, h):
    """Minimize / maximize / restore / close symbol, smooth and centred.

    kind: "min", "max", "restore" or anything else for close; color: a hex colour (Pillow
    accepts "#rrggbb" directly); w, h: size of the button. Returns a plain Pillow image (not
    cached); the title bar buttons in widgets.py turn it into PhotoImages for the normal and
    the hover state.
    """
    img = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx, cy = w * SS / 2, h * SS / 2
    s = px(10) * SS / 2                          # half of a 10 px symbol, like Windows 11
    # Line width: one real pixel at 100 % scaling, thicker on high-DPI screens.
    lw = max(SS, int(round(SS * max(1.0, theme.SCALE))))
    if kind == "min":
        d.line([(cx - s, cy), (cx + s, cy)], fill=color, width=lw)
    elif kind == "max":
        d.rectangle([cx - s, cy - s, cx + s, cy + s], outline=color, width=lw)
    elif kind == "restore":
        # Two overlapping squares: a full one in front (lower left) and only the visible
        # top and right edges of the one behind it (offset o up and to the right).
        o = s * 0.45
        d.rectangle([cx - s, cy - s + o, cx + s - o, cy + s], outline=color, width=lw)
        d.line([(cx - s + o, cy - s + o), (cx - s + o, cy - s), (cx + s, cy - s),
                (cx + s, cy + s - o), (cx + s - o, cy + s - o)], fill=color, width=lw)
    else:                                        # close
        d.line([(cx - s, cy - s), (cx + s, cy + s)], fill=color, width=lw)
        d.line([(cx - s, cy + s), (cx + s, cy - s)], fill=color, width=lw)
    return img.resize((w, h), Image.LANCZOS)
