"""Fog Roulette - The animations of the big portrait: selected, completed, lost, checkpoint.

WHAT THIS FILE IS FOR
When a roll ends, when the user clicks a card, when a character is completed, after Lost!, and
when a checkpoint is reached (Checkpoint Roulette), the portrait plays a short animation. The user chooses which one in Settings > Appearance > Animations
(SELECT_, COMPLETE_, LOST_ and CHECKPOINT_ANIMATIONS below). The confetti of earlier versions is still
there as "Confetti (Legacy)" (the function confetti).

MAIN PARTS (in the order they appear)
1. The lists of animations with their names for Settings, and the defaults.
2. Stage: the pictures an animation works with (the card behind the portrait, the framed
   portrait, ...), prepared once when it starts.
3. Small helpers: seg and ease (time), and drawing helpers (soft rings, fog, sparks, tick).
4. The animations: one function each, shockwave(st, t), embers(st, t), ... It gets the stage and
   the time t (0 = start, 1 = end) and returns one complete frame. EFFECTS lists them with
   their length in seconds.
5. Player: runs an animation on a canvas, frame after frame.
6. The check marks on the cards (Checkpoint Roulette, Progress Lost): lose_ticks and
   TICK_EFFECTS. They are small pictures that move over the grid, not frames of a portrait.

HOW IT CONNECTS
PortraitView (portrait.py) has a Player and makes the Stage from the pictures it shows;
app.animate (game.py) starts the animation the user chose. settings.py has a Player of its own
for the preview. state.py saves the choices.

IMPORTANT IDEAS
- tkinter's canvas knows no half transparent colours and no smooth edges. So a frame is a
  finished picture made with Pillow that covers the part of the card around the portrait. The
  last frame looks exactly like the normal portrait, so taking it away is not visible.
- The time decides what a frame shows, not the number of frames. On a slow computer an
  animation has fewer frames but takes just as long.
- Soft things (fog, rings, glow) are drawn at half or quarter size and enlarged: much faster, and
  nobody sees the difference.

HOW TO ADD AN ANIMATION
Write a function like the others, add it to EFFECTS, and add its key and name to one of the
lists at the top. Settings and the preview then include it by themselves.
"""
import math
import random
import time
import tkinter as tk
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageTk
from .graphics import gradient_strip
from .theme import ACCENT, ACCENT2, GOLD, GREEN, GREEN_DARK, LIFE_DARK, LIFE_RED, rgb

# ---------- 1. The choices in Settings: (key, name) ----------
# The keys are saved in state.json: never change them later. "confetti" and "off" are
# not in EFFECTS: see app.animate (game.py).
SELECT_ANIMATIONS = [("shockwave", "Shockwave"), ("fog", "Fog Reveal"), ("trace", "Light Trace"),
                     ("shine", "Shine"), ("confetti", "Confetti (Legacy)"), ("off", "Off")]
COMPLETE_ANIMATIONS = [("embers", "Embers"), ("stamp", "Stamp"), ("tick", "Drawn Tick"),
                       ("taken", "Taken by the Fog"), ("confetti", "Confetti (Legacy)"), ("off", "Off")]
LOST_ANIMATIONS = [("hit", "Hit"), ("crack", "Cracked Glass"), ("slash", "Slash"),
                   ("heartbeat", "Heartbeat"), ("glitch", "Glitch"), ("drained", "Drained"), ("off", "Off")]
CHECKPOINT_ANIMATIONS = [("flag", "Raised Flag"), ("shield", "Shield"), ("beacon", "Beacon"),
                         ("fireworks", "Fireworks"), ("seal", "Golden Seal"),
                         ("confetti", "Confetti (Legacy)"), ("off", "Off")]
# Not on the portrait: what the check marks on the cards do when a loss opens them again.
PROGRESS_ANIMATIONS = [("fall", "Falling Ticks"), ("shatter", "Shattered"), ("blown", "Blown Away"),
                       ("fogged", "Lost in the Fog"), ("off", "Off")]
# moment: (its choices, the one chosen at first). The main window keeps the user's choices in
# select_animation, complete_animation, lost_animation, checkpoint_animation and progress_animation.
CHOICES = {"select": (SELECT_ANIMATIONS, "shockwave"), "complete": (COMPLETE_ANIMATIONS, "embers"),
           "lost": (LOST_ANIMATIONS, "hit"), "checkpoint": (CHECKPOINT_ANIMATIONS, "flag"),
           "progress": (PROGRESS_ANIMATIONS, "fall")}
QUICK = 2.2          # how much faster an animation plays after a click on a card
FOG = (188, 198, 216)
RED = (220, 38, 38)


# ---------- 2. The stage ----------
class Stage:
    """The pictures one animation works with, all plain Pillow images.

    back: the part of the card behind and around the portrait (RGB); every frame has its size.
    framed: the portrait with its frame (RGBA, square). (cx, cy): its centre in back. radius: of
    the frame's corners. ring: the width of its coloured ring. The rest is worked out from these
    when an animation needs it, and then kept (self.extra).
    """

    def __init__(self, back, framed, cx, cy, radius, ring):
        """Made by PortraitView.animate and by the preview in Settings; see above."""
        self.back, self.framed, self.cx, self.cy = back, framed, cx, cy
        self.radius, self.ring, self.size = radius, ring, framed.width
        self.unit = self.size / 100.0            # sizes below are in hundredths of the portrait
        # How far something can spread around the portrait before it leaves the picture.
        self.room = max(4, min(cx, back.width - cx, back.height - cy) - self.size // 2)
        self.full = self.placed(framed)          # how it looks at rest
        self.extra = {}
        self.seed = random.randrange(10 ** 6)    # a little different every time

    def placed(self, picture, dx=0, dy=0):
        """A copy of the background with picture (RGBA) centred on it, moved by (dx, dy)."""
        img = self.back.copy()
        img.paste(picture, (round(self.cx - picture.width / 2 + dx),
                            round(self.cy - picture.height / 2 + dy)), picture)
        return img

    def keep(self, key, make):
        """The value of make(), worked out only once per animation."""
        if key not in self.extra:
            self.extra[key] = make()
        return self.extra[key]

    def shape(self):
        """The frame's outline as a stencil of the size of back (L)."""
        def make():
            """The alpha channel of the framed portrait, put in its place."""
            m = Image.new("L", self.back.size, 0)
            m.paste(self.framed.getchannel("A"), (self.cx - self.size // 2, self.cy - self.size // 2))
            return m
        return self.keep("shape", make)

    def halo(self):
        """A wide, soft light around the frame (a stencil), for glowing animations."""
        def make():
            """Drawn at a quarter of the size, blurred and enlarged."""
            q = 4
            m = Image.new("L", (self.back.width // q, self.back.height // q), 0)
            h = self.size / 2 + self.room * .15
            ImageDraw.Draw(m).rounded_rectangle(
                [(self.cx - h) / q, (self.cy - h) / q, (self.cx + h) / q, (self.cy + h) / q],
                radius=self.radius / q, fill=255)
            m = m.filter(ImageFilter.GaussianBlur(max(1, self.room * .4 / q)))
            return m.resize(self.back.size, Image.BICUBIC)
        return self.keep("halo", make)

    def hole(self):
        """The inside of the frame as a stencil of the size of the portrait (L)."""
        def make():
            """A rounded square, a little smaller than the frame."""
            m, edge = Image.new("L", self.framed.size, 0), round(self.unit * 4)
            ImageDraw.Draw(m).rounded_rectangle([edge, edge, self.size - edge - 1, self.size - edge - 1],
                                                radius=max(1, self.radius - edge), fill=255)
            return m
        return self.keep("hole", make)

    def edge(self, c1, c2):
        """Only the ring of the frame, in other colours (RGBA)."""
        def make():
            """A gradient, visible only in the ring. (Drawing the whole frame anew would take
            0.1 s at 4K size: long enough to see the animation stop.)"""
            f, s, w = gradient_strip(self.size, self.size, c1, c2).convert("RGBA"), self.size * 2, self.ring * 2
            inside = Image.new("L", (s, s), 0)
            ImageDraw.Draw(inside).rounded_rectangle([w, w, s - w - 1, s - w - 1],
                                                     radius=max(1, self.radius * 2 - w), fill=255)
            f.putalpha(ImageChops.subtract(self.framed.getchannel("A"), inside.reduce(2)))
            return f
        return self.keep(("edge", c1, c2), make)

    def variant(self, brightness, colour):
        """The portrait at rest, but darker and / or without colour (1 = as it is)."""
        def make():
            """Changes the colours but not the outline."""
            img = ImageEnhance.Color(self.framed.convert("RGB")).enhance(colour)
            img = ImageEnhance.Brightness(img).enhance(brightness).convert("RGBA")
            img.putalpha(self.framed.getchannel("A"))
            return self.placed(img)
        return self.keep(("variant", brightness, colour), make)


# ---------- 3. Helpers ----------
def seg(t, a, b):
    """How far t is between a and b: 0 before a, 1 after b."""
    return max(0.0, min(1.0, (t - a) / (b - a)))


def ease(p):
    """Fast at first, then slower and slower (0..1 -> 0..1)."""
    return 1 - (1 - p) ** 3


def faded(mask, level):
    """A stencil (L) made weaker: level 1 = unchanged, 0 = nothing."""
    return mask if level >= 0.996 else mask.point([round(v * max(0.0, level)) for v in range(256)])


def put_portrait(img, st, scale=1.0, dx=0, dy=0, tint=0.0):
    """The framed portrait on img, scaled and moved; tint: how red it is (0..1)."""
    pic = st.framed
    if abs(scale - 1) > .002:
        n = round(st.size * scale)
        pic = pic.resize((n, n), Image.BILINEAR)
    at = (round(st.cx - pic.width / 2 + dx), round(st.cy - pic.height / 2 + dy))
    img.paste(pic, at, pic)
    if tint > 0:
        img.paste(RED, at, faded(pic.getchannel("A"), tint))


def put_edge(img, st, c1, c2, level, dx=0, dy=0):
    """The frame in other colours over the normal one; level: how visible (0..1)."""
    if level > 0:
        f = st.edge(c1, c2)
        img.paste(f.convert("RGB"), (st.cx - st.size // 2 + round(dx), st.cy - st.size // 2 + round(dy)),
                  faded(f.getchannel("A"), level))


def put_ring(img, st, p, colour, width):
    """A ring that leaves the frame and fades: p 0 = at the frame, 1 = gone. width in units."""
    if not 0 < p < 1:
        return
    half = st.size / 2 + ease(p) * st.room
    m = Image.new("L", img.size, 0)
    ImageDraw.Draw(m).rounded_rectangle(
        [st.cx - half, st.cy - half, st.cx + half, st.cy + half], radius=st.radius + ease(p) * st.room * .6,
        outline=255, width=max(2, round(width * st.unit * (1 - .6 * p))))
    # Made smaller and larger again: smooth, slightly soft edges.
    m = m.reduce(2).resize(img.size, Image.BILINEAR)
    img.paste(rgb(colour), (0, 0), faded(m, 1 - p))


def soft_dot(d):
    """A round spot that fades towards its edge (L, d x d)."""
    m = Image.radial_gradient("L").resize((d, d), Image.BILINEAR)       # 0 in the middle
    return m.point([round(max(0.0, 1 - v / 180) ** 1.6 * 255) for v in range(256)])


def fog_mask(st, spots, inside=False):
    """Fog as a stencil. spots: [(x, y, diameter, strength 0..1)] in pixels of the stage. inside:
    only on the portrait, not around it."""
    q = 4                                        # drawn at a quarter of the size
    m = Image.new("L", (max(1, st.back.width // q), max(1, st.back.height // q)), 0)
    dot = st.keep("dot", lambda: soft_dot(128))
    for x, y, d, strength in spots:
        if strength > 0.01:
            d = max(2, int(d / q))
            spot = faded(dot.resize((d, d), Image.BILINEAR), strength)
            m.paste(255, (int(x / q - d / 2), int(y / q - d / 2)), spot)
    m = m.resize(st.back.size, Image.BICUBIC)
    return ImageChops.multiply(m, st.shape()) if inside else m


def outline_points(st):
    """Points along the frame, clockwise from the middle of the top edge."""
    def make():
        """Four straight sides and four quarter circles."""
        h, r = st.size / 2 - st.unit * 1.5, st.radius
        pts = [(st.cx, st.cy - h)]
        for sx, sy, start in ((1, -1, -90), (1, 1, 0), (-1, 1, 90), (-1, -1, 180)):
            for i in range(9):
                a = math.radians(start + i * 90 / 8)
                pts.append((st.cx + sx * (h - r) + r * math.cos(a), st.cy + sy * (h - r) + r * math.sin(a)))
        return pts + [pts[0]]
    return st.keep("outline", make)


def part_of(points, p):
    """The first part (0..1) of the line through points."""
    lengths = [math.dist(a, b) for a, b in zip(points, points[1:])]
    left, out = sum(lengths) * p, [points[0]]
    for (a, b), n in zip(zip(points, points[1:]), lengths):
        if left <= n:
            f = left / n if n else 0
            return out + [(a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)]
        out.append(b)
        left -= n
    return out


def put_line(img, points, width, colour, level=1.0):
    """A smooth line with round ends through points (pixels of img)."""
    if len(points) < 2 or level <= 0:
        return
    # Only the part of the picture around the line is worked on, at twice the size.
    pad = int(width) + 2
    x0, y0 = int(min(x for x, _ in points)) - pad, int(min(y for _, y in points)) - pad
    x1, y1 = int(max(x for x, _ in points)) + pad, int(max(y for _, y in points)) + pad
    m = Image.new("L", ((x1 - x0) * 2, (y1 - y0) * 2), 0)
    d, w = ImageDraw.Draw(m), max(2, round(width * 2))
    pts = [((x - x0) * 2, (y - y0) * 2) for x, y in points]
    d.line(pts, fill=255, width=w, joint="curve")
    for x, y in (pts[0], pts[-1]):
        d.ellipse([x - w / 2, y - w / 2, x + w / 2, y + w / 2], fill=255)
    img.paste(rgb(colour), (x0, y0), faded(m.reduce(2), level))


def put_trace(img, st, p, colour):
    """A light that runs around the frame, with a glow at its tip."""
    pts = part_of(outline_points(st), p)
    put_line(img, pts, 3.6 * st.unit, colour)
    if p < 1:
        d = max(4, round(26 * st.unit))
        x, y = pts[-1]
        img.paste((255, 255, 255), (round(x - d / 2), round(y - d / 2)),
                  st.keep("tip", lambda: soft_dot(d)))


def put_tick(img, st, scale=1.0, drawn=1.0, level=1.0, dx=0, dy=0):
    """The green disc with a white tick in the middle of the portrait. drawn: how much of the
    tick is there already (0..1); level: how visible everything is."""
    if level <= 0:
        return
    r = 25 * st.unit * scale
    cx, cy = st.cx + dx, st.cy + dy

    def disc():
        """The disc, made once at a good size and then scaled."""
        big = Image.new("L", (400, 400), 0)
        ImageDraw.Draw(big).ellipse([2, 2, 397, 397], fill=255)
        return big
    d = max(4, round(2 * r))
    m = st.keep("disc", disc).resize((d, d), Image.BILINEAR, reducing_gap=2)
    img.paste(rgb(GREEN_DARK), (round(cx - r), round(cy - r)), faded(m, level))
    if drawn > 0:
        pts = [(cx - .46 * r, cy + .04 * r), (cx - .12 * r, cy + .38 * r), (cx + .5 * r, cy - .33 * r)]
        put_line(img, part_of(pts, drawn), .24 * r, "#ffffff", level)


# ---------- 4. The animations ----------
def shockwave(st, t):
    """The portrait pops in with a flash and two rings run outwards."""
    img = st.back.copy()
    put_ring(img, st, seg(t, 0, .8), ACCENT2, 6)
    put_ring(img, st, seg(t, .16, 1), ACCENT, 5)
    pop = 1 + .12 * (1 - ease(seg(t, 0, .5)))
    pic = st.framed
    if pop > 1.002:
        n = round(st.size * pop)
        pic = pic.resize((n, n), Image.BILINEAR)
    img.paste(pic, (st.cx - pic.width // 2, st.cy - pic.height // 2), pic)
    flash = .45 * (1 - seg(t, 0, .4))
    if flash > 0:
        img.paste((255, 255, 255), (0, 0), faded(st.shape(), flash))
    return img


def fog_reveal(st, t):
    """Fog covers the portrait and drifts apart to both sides."""
    img = Image.blend(st.variant(.12, 1), st.full, seg(t, .12, .7))
    rng, spots = random.Random(st.seed), []
    for i in range(36):                          # spread evenly in 6 x 6 places, a little shifted
        start, side = rng.uniform(.04, .3), rng.choice((-1, 1))
        p = seg(t, start, start + .7)
        x = st.cx + (i % 6 - 2.5 + rng.uniform(-.4, .4)) * .2 * st.size + side * ease(p) * 55 * st.unit
        y = st.cy + (i // 6 - 2.5 + rng.uniform(-.4, .4)) * .2 * st.size - p * 14 * st.unit
        spots.append((x, y, (66 + 34 * p) * st.unit, .6 * (1 - p)))
    img.paste(FOG, (0, 0), fog_mask(st, spots))
    return img


def light_trace(st, t):
    """A light draws the frame, then the picture lights up."""
    img = Image.blend(st.variant(.3, 1), st.full, seg(t, .55, .8))
    if t < .9:
        put_trace(img, st, max(.004, seg(t, 0, .62)), ACCENT2)
    flash = seg(t, .6, 1)
    if 0 < flash < 1:
        img.paste((255, 255, 255), (0, 0), faded(st.shape(), .5 * (1 - flash)))
    return img


def shine(st, t):
    """A slanted streak of light passes over the picture."""
    img = st.full.copy()
    p = seg(t, .05, .95)
    if 0 < p < 1:
        w = round(70 * st.unit)

        def streak():
            """The streak as a stencil: bright in the middle, slanted."""
            row = Image.new("L", (w, 1))
            row.putdata([round(200 * math.sin(math.pi * x / w) ** 3) for x in range(w)])
            band = row.resize((w, st.size))
            lean = round(st.size * .4)
            return band.transform((w + lean, st.size), Image.AFFINE,
                                  (1, lean / st.size, -lean, 0, 1, 0), Image.BILINEAR)
        band = st.keep("streak", streak)
        m = Image.new("L", img.size, 0)
        m.paste(band, (round(st.cx - st.size / 2 - band.width + p * (st.size + band.width)),
                       st.cy - st.size // 2))
        img.paste((255, 255, 255), (0, 0), ImageChops.multiply(m, st.shape()))
    return img


def embers(st, t):
    """The portrait glows like a fire, sparks rise, and the frame cools down to green."""
    glow = math.sin(math.pi * min(1.0, t * 1.05)) if t < .95 else 0.0
    img = st.back.copy()
    img.paste((255, 138, 40), (0, 0), faded(st.halo(), .75 * glow))
    put_portrait(img, st)
    put_edge(img, st, "#ff7a2f", GOLD, 1 - seg(t, .45, .95))     # the hot frame cools down
    rng = random.Random(st.seed)
    low, high = st.cy + st.size / 2, st.cy - st.size / 2 - st.room
    for i in range(64):
        start = rng.uniform(0, .5)
        x0, big, sway, reach = rng.uniform(-.62, .62), rng.uniform(5.5, 12), rng.uniform(2, 6), rng.uniform(.45, 1)
        p = seg(t, start, start + .48)
        if not 0 < p < 1:
            continue
        x = st.cx + x0 * st.size + math.sin(p * 7 + i) * sway * st.unit
        y = low - ease(p) * .9 * reach * (low - high)
        d = max(3, round(big * st.unit * (1 - .5 * p)))
        spot = st.keep(("spark", d), lambda n=d: soft_dot(n))
        img.paste((255, 214, 120) if i % 3 else (255, 128, 50), (round(x - d / 2), round(y - d / 2)),
                  faded(spot, min(1, p * 8) * (1 - p) ** .7))
    return img


def stamp(st, t):
    """A tick slams onto the portrait: it shakes, a ring runs out, and the tick fades."""
    hit = .13                                    # the moment it lands, close to the Won! sound
    after = seg(t, hit, .45)
    shake = math.sin(t * 95) * 3.2 * st.unit * (1 - after) if t >= hit and after < 1 else 0
    img = st.back.copy()
    put_ring(img, st, seg(t, hit, .7), GREEN, 7)
    x, y = round(shake), round(shake * .5)
    img.paste(st.framed, (st.cx - st.size // 2 + x, st.cy - st.size // 2 + y), st.framed)
    fall = seg(t, 0, hit)
    put_tick(img, st, 1 + 1.6 * (1 - fall ** 2), level=min(1, fall * 1.6) * (1 - seg(t, .8, 1)), dx=x, dy=y)
    return img


def drawn_tick(st, t):
    """A green line runs around the frame, then the tick draws itself."""
    img = st.full.copy()
    if t < .9:
        put_trace(img, st, max(.004, seg(t, 0, .45)), GREEN)
    out = 1 - seg(t, .85, 1)
    put_tick(img, st, drawn=seg(t, .45, .68), level=seg(t, .36, .48) * out)
    return img


def taken(st, t):
    """Fog rises inside the frame, takes the colours and sinks again; then they return."""
    back = seg(t, .72, 1)                        # at the end the colours return
    grey = st.variant(.75, 0)
    img = st.full.copy() if t < .42 else Image.blend(grey, st.full, back)
    rise = ease(seg(t, 0, .4)) if t < .42 else 1 - seg(t, .48, .86)
    if rise > 0:
        rng, spots = random.Random(st.seed), []
        for i in range(44):
            x = st.cx + rng.uniform(-.55, .55) * st.size + math.sin(t * 5 + i) * 8 * st.unit
            y = st.cy + st.size * (.68 - rise * rng.uniform(.1, 1.25))
            spots.append((x, y, 66 * st.unit, .7 * min(1, rise * 1.3)))
        img.paste(FOG, (0, 0), fog_mask(st, spots, inside=True))
    return img


def flag(st, t):
    """A checkpoint is reached: a pole shoots up in front of the portrait, a green flag is
    raised on it and waves, and a ring runs out when it arrives at the top."""
    u, up, dark = st.unit, .42, seg(t, 0, .12) * (1 - seg(t, .82, 1))
    img = st.full.copy()
    img = Image.blend(img, st.variant(.45, .5), dark)
    put_ring(img, st, seg(t, up, up + .4), GREEN, 6)
    put_edge(img, st, GREEN_DARK, GREEN, dark)
    level = 1 - seg(t, .82, 1)
    low, high = st.cy + .36 * st.size, st.cy - .34 * st.size
    x = st.cx - .17 * st.size
    put_line(img, [(x, low), (x, low - (low - high) * max(.02, ease(seg(t, .02, .22))))], 4 * u, "#ffffff", level)
    risen = seg(t, .16, up)
    if risen > 0:
        # The cloth: a wave runs from the pole to the free end, where it is strongest.
        wide, tall = .44 * st.size, .27 * st.size
        top = low - tall - 6 * u - (low - tall - 6 * u - high) * (1 - (1 - risen) ** 2)
        edge = [(k / 14, .07 * tall * (1 + 2 * k / 14) * math.sin(k * .55 - t * 26)) for k in range(15)]
        upper = [(x + wide * f, top + (w if f else 0)) for f, w in edge]
        lower = [(px_, y + tall) for px_, y in reversed(upper)]
        m = Image.new("L", (img.width * 2, img.height * 2), 0)
        ImageDraw.Draw(m).polygon([(a * 2, b * 2) for a, b in upper + lower], fill=255)
        img.paste(rgb(GREEN), (0, 0), faded(m.reduce(2), level * min(1, risen * 4)))
        # Its white tick, moving with the cloth.
        mx, my = x + wide * .5, top + tall * .5 + edge[7][1]
        r = tall * .36
        put_line(img, [(mx - .8 * r, my), (mx - .2 * r, my + .6 * r), (mx + .85 * r, my - .6 * r)],
                 .3 * r, "#ffffff", level * seg(t, .3, up))
    return img


def put_shape(img, shape, size, x, y, colour, level=1.0):
    """A stencil (L, square) in one colour, size x size pixels, with its middle at (x, y)."""
    n = max(2, round(size))
    if level > 0:
        m = shape.resize((n, n), Image.BILINEAR, reducing_gap=2)
        img.paste(rgb(colour), (round(x - n / 2), round(y - n / 2)), faded(m, level))


def shield(st, t):
    """A green shield comes down in front of the portrait, a light runs over it, and a ring
    leaves the frame: everything behind it is safe."""
    def shapes():
        """The shield, and a smaller one for the area inside its rim."""
        out = []
        for grow in (1.0, .86):
            pts = [(-.40, -.40), (0, -.50), (.40, -.40)]
            for i in range(17):                  # the right side, down to the tip
                p = i / 16
                pts.append((.40 * (1 - p ** 2.4), -.10 + .60 * p))
            pts += [(-x, y) for x, y in reversed(pts[3:])]
            m = Image.new("L", (640, 640), 0)
            ImageDraw.Draw(m).polygon([(320 + x * 600 * grow, 320 + y * 600 * grow) for x, y in pts], fill=255)
            out.append(m.reduce(2))
        return out
    outer, inner = st.keep("shield", shapes)
    out, land = 1 - seg(t, .8, 1), .2
    img = Image.blend(st.full, st.variant(.45, .5), seg(t, 0, .12) * out)
    put_ring(img, st, seg(t, land, .65), GREEN, 6)
    put_edge(img, st, GREEN_DARK, GREEN, seg(t, .1, land) * out)
    fall = seg(t, 0, land)
    size = st.size * .74 * (1 + .7 * (1 - ease(fall)) - .05 * math.sin(math.pi * seg(t, land, .38)))
    level = min(1, fall * 1.5) * out
    put_shape(img, outer, size, st.cx, st.cy, "#d9fbe9", level)
    put_shape(img, inner, size, st.cx, st.cy, GREEN_DARK, level)
    # The light: a slanting stripe, only where the shield is.
    p = seg(t, .3, .62)
    if 0 < p < 1:
        n = max(2, round(size))
        m, x = Image.new("L", (n, n), 0), (p * 1.9 - .45) * n
        ImageDraw.Draw(m).polygon([(x, 0), (x + .2 * n, 0), (x - .1 * n, n), (x - .3 * n, n)], fill=150)
        m = ImageChops.multiply(m, inner.resize((n, n), Image.BILINEAR, reducing_gap=2))
        img.paste((255, 255, 255), (round(st.cx - n / 2), round(st.cy - n / 2)), faded(m, out))
    r = size * .2
    pts = [(st.cx - r, st.cy - .1 * r), (st.cx - .25 * r, st.cy + .62 * r), (st.cx + r, st.cy - .75 * r)]
    put_line(img, part_of(pts, max(.01, seg(t, .24, .42))), .34 * r, "#ffffff", level if t > .24 else 0)
    return img


def beacon(st, t):
    """A beam of light shoots up through the portrait, with rising sparks, and fades."""
    up, out = ease(seg(t, 0, .25)), 1 - seg(t, .6, 1)
    img = Image.blend(st.full, st.variant(.55, .7), seg(t, 0, .12) * out)
    low, high = st.cy + st.size / 2, st.cy - st.size / 2 - st.room
    top = low - (low - high) * up

    def beam():
        """The light from left to right: bright in the middle, nothing at the edges."""
        half = Image.linear_gradient("L").resize((128, 128)).transpose(Image.ROTATE_90)
        m = Image.new("L", (256, 1))
        m.paste(half.resize((128, 1)), (0, 0))
        m.paste(half.resize((128, 1)).transpose(Image.FLIP_LEFT_RIGHT), (128, 0))
        return m
    pulse = 1 + .12 * math.sin(t * 34)
    for wide, colour, strength in ((.95, GREEN, .5), (.5, "#8ff0c8", .75), (.17, "#ffffff", .95)):
        w, tall = max(2, round(st.size * wide * pulse)), max(1, round(low - top))
        m = st.keep("beam", beam).resize((w, tall), Image.BILINEAR)
        img.paste(rgb(colour), (round(st.cx - w / 2), round(top)), faded(m, strength * out))
    put_edge(img, st, GREEN_DARK, GREEN, seg(t, 0, .15) * out)
    put_ring(img, st, seg(t, .05, .6), GREEN, 5)
    rng = random.Random(st.seed)
    for i in range(34):
        start, x0, big = rng.uniform(.05, .6), rng.uniform(-.42, .42), rng.uniform(5, 11)
        p = seg(t, start, start + .38)
        if 0 < p < 1:
            d = max(3, round(big * st.unit * (1 - .5 * p)))
            x, y = st.cx + x0 * st.size, low - p * (low - high)
            img.paste((255, 255, 255) if i % 3 else (143, 240, 200), (round(x - d / 2), round(y - d / 2)),
                      faded(st.keep(("spark", d), lambda n=d: soft_dot(n)), min(1, p * 6) * (1 - p)))
    return img


def fireworks(st, t):
    """Five rockets burst one after the other in front of the darkened portrait."""
    img = Image.blend(st.full, st.variant(.4, .6), seg(t, 0, .1) * (1 - seg(t, .82, 1)))
    rng = random.Random(st.seed)
    colours = (GREEN, ACCENT2, GOLD, "#ffffff", ACCENT)
    for i, (x0, y0) in enumerate(((-.2, -.18), (.24, -.05), (-.04, .2), (-.3, .12), (.18, -.3))):
        start, colour, big = .1 + i * .11, rgb(colours[i]), rng.uniform(.26, .36)
        x, y = st.cx + x0 * st.size, st.cy + y0 * st.size
        climb = seg(t, start - .1, start)
        if 0 < climb < 1:                        # the rocket on its way up
            y1 = y + (1 - ease(climb)) * .45 * st.size
            put_line(img, [(x, y1 + .07 * st.size), (x, y1)], 2.4 * st.unit, "#ffffff", climb)
        p = seg(t, start, start + .42)
        if not 0 < p < 1:
            continue
        for k in range(22):
            a = k * math.tau / 22 + i
            far = (big * (.55 if k % 2 else 1)) * st.size * ease(p)
            d = max(3, round(9 * st.unit * (1 - .55 * p)))
            sx, sy = x + math.cos(a) * far, y + math.sin(a) * far + .1 * st.size * p * p
            img.paste(colour if k % 3 else (255, 255, 255), (round(sx - d / 2), round(sy - d / 2)),
                      faded(st.keep(("spark", d), lambda n=d: soft_dot(n)), (1 - p) ** .8))
        if p < .3:                               # the flash in its middle
            d = max(4, round(.3 * st.size * (1 - p)))
            img.paste((255, 255, 255), (round(x - d / 2), round(y - d / 2)),
                      faded(st.keep("dot", lambda: soft_dot(128)).resize((d, d), Image.BILINEAR), 1 - p / .3))
    return img


def seal(st, t):
    """A golden seal is pressed onto the portrait: a short jolt, a golden ring, and it glints."""
    def shapes():
        """The disc with its wavy edge, the rim inside it, and the flag."""
        wavy, rim, mark = (Image.new("L", (640, 640), 0) for _ in range(3))
        ImageDraw.Draw(wavy).polygon([
            (320 + math.cos(a) * r, 320 + math.sin(a) * r)
            for a, r in ((k * math.tau / 240, 300 + 14 * math.cos(k * math.tau / 15)) for k in range(240))], fill=255)
        ImageDraw.Draw(rim).ellipse([80, 80, 560, 560], outline=255, width=14)
        d = ImageDraw.Draw(mark)
        d.rounded_rectangle([228, 170, 256, 480], radius=12, fill=255)
        d.polygon([(256, 184), (438, 254), (256, 326)], fill=255)
        return [m.reduce(2) for m in (wavy, rim, mark)]
    wavy, rim, mark = st.keep("seal", shapes)
    land, out = .16, 1 - seg(t, .8, 1)
    fall, after = seg(t, 0, land), seg(t, land, .42)
    jolt = math.sin(t * 90) * 3 * st.unit * (1 - after) if t >= land and after < 1 else 0
    img = st.back.copy()
    put_ring(img, st, seg(t, land, .7), GOLD, 7)
    put_portrait(img, st, dx=jolt, dy=jolt * .5)
    if jolt == 0:
        put_edge(img, st, "#b45309", GOLD, seg(t, .3, .42) * out)
    size, level = st.size * .56 * (1 + 1.5 * (1 - fall ** 2)), min(1, fall * 1.5) * out
    x, y = st.cx + jolt, st.cy + jolt * .5
    put_shape(img, wavy, size * 1.04, x + 2 * st.unit, y + 4 * st.unit, "#000000", level * .45)    # its shadow
    put_shape(img, wavy, size, x, y, "#d99a1c", level)
    put_shape(img, rim, size, x, y, "#ffe3a0", level)
    put_shape(img, mark, size, x, y, "#fff6dc", level)
    for i, (dx, dy) in enumerate(((-.17, -.16), (.2, .06), (.03, -.24))):          # glints
        p = seg(t, .38 + i * .12, .56 + i * .12)
        if 0 < p < 1:
            d = max(4, round(24 * st.unit * math.sin(math.pi * p)))
            img.paste((255, 255, 255), (round(x + dx * st.size - d / 2), round(y + dy * st.size - d / 2)),
                      faded(st.keep("dot", lambda: soft_dot(128)).resize((d, d), Image.BILINEAR), out))
    return img


def hit(st, t):
    """The portrait is knocked about and flashes red."""
    k = 1 - seg(t, 0, .8)
    dx, dy = math.sin(t * 52) * 7 * k * st.unit, math.cos(t * 41) * 2.5 * k * st.unit
    img = st.back.copy()
    img.paste(RED, (0, 0), faded(st.halo(), .7 * k))
    put_portrait(img, st, 1 - .06 * math.sin(math.pi * seg(t, 0, .5)), dx, dy, .55 * k)
    if t > .5:                                   # (the frame has its normal size again)
        put_edge(img, st, LIFE_DARK, LIFE_RED, 1 - seg(t, .6, 1), dx, dy)
    return img


def crack(st, t):
    """The picture cracks like glass and turns pale; then it heals."""
    fade = 1 - seg(t, .7, 1)
    grown = ease(seg(t, .02, .2))

    def lines():
        """The cracks, as lines of points from the place that was hit to the edge."""
        rng, out = random.Random(st.seed), []
        for i in range(10):
            a = (i + rng.uniform(-.3, .3)) / 10 * 2 * math.pi
            x, y = st.size * .6, st.size * .38
            pts = [(x, y)]
            while 0 < x < st.size and 0 < y < st.size:
                a += rng.uniform(-.45, .45)
                step = rng.uniform(.1, .2) * st.size
                x, y = x + math.cos(a) * step, y + math.sin(a) * step
                pts.append((x, y))
            out.append(pts)
        # Two broken rings connect the cracks.
        for r in (.13, .28):
            out += [part_of(a, r / .75)[-1:] + part_of(b, r / .75)[-1:]
                    for a, b in zip(out[:10], out[1:10] + out[:1]) if rng.random() < .8]
        return out

    def draw(p):
        """The cracks as a stencil (L), grown to p (0..1)."""
        m = Image.new("L", (st.size * 2, st.size * 2), 0)
        d = ImageDraw.Draw(m)
        for n, pts in enumerate(st.keep("lines", lines)):
            if n < 10 or p > .6:
                pts = part_of(pts, p) if n < 10 else pts
                d.line([(x * 2, y * 2) for x, y in pts], fill=255, width=max(2, round(st.unit * (2.4 if n < 10 else 1.6))))
        return ImageChops.multiply(m.reduce(2), st.hole())
    m = draw(grown) if grown < 1 else st.keep("cracks", lambda: draw(1))
    shake = math.sin(t * 100) * 3 * st.unit * (1 - seg(t, 0, .25))
    img = Image.blend(st.full, st.variant(.8, .25), fade * seg(t, 0, .06))
    x, y = st.cx - st.size // 2, st.cy - st.size // 2
    if shake:                                    # during the shake the portrait is drawn anew
        img = st.back.copy()
        pale = st.keep("pale", lambda: ImageEnhance.Color(st.framed).enhance(.25))
        x += round(shake)
        img.paste(pale, (x, y), st.framed)
    shift = max(1, round(st.unit * .8))
    img.paste((0, 0, 0), (x + shift, y + shift), faded(m, .6 * fade))      # a thin shadow: depth
    img.paste((240, 246, 255), (x, y), faded(m, .95 * fade))
    put_edge(img, st, LIFE_DARK, LIFE_RED, fade * seg(t, 0, .1), round(shake))
    flash = 1 - seg(t, 0, .14)
    if flash > 0:
        img.paste((255, 255, 255), (x, y), faded(st.hole(), .6 * flash))
    return img


def slash(st, t):
    """Three red slashes cut across the portrait, one after the other."""
    fade = 1 - seg(t, .6, 1)
    dx = math.sin(t * 80) * 3 * st.unit * (1 - seg(t, 0, .4))
    img = st.back.copy()
    put_portrait(img, st, 1, dx, 0, .3 * fade * seg(t, .05, .2))
    put_edge(img, st, LIFE_DARK, LIFE_RED, fade * seg(t, .05, .2), dx)
    red, light = Image.new("L", (img.width * 2, img.height * 2), 0), Image.new("L", (img.width * 2, img.height * 2), 0)
    for i in range(3):
        p = ease(seg(t, .03 + i * .08, .19 + i * .08))
        if p <= 0:
            continue
        j = i - 1
        x0, y0 = st.cx + (26 + j * 23) * st.unit, st.cy - (54 - abs(j) * 7) * st.unit
        x1, y1 = x0 - 52 * st.unit, st.cy + (54 - abs(j) * 9) * st.unit
        x1, y1 = x0 + (x1 - x0) * p, y0 + (y1 - y0) * p
        for m, w in ((red, 4.6), (light, 1.1)):
            # A blade shape: pointed at both ends, widest in the middle.
            side = [[], []]
            for n in range(13):
                f = n / 12
                x, y, b = x0 + (x1 - x0) * f, y0 + (y1 - y0) * f, w * st.unit * math.sin(math.pi * f)
                side[0].append(((x + b * .9) * 2, (y + b * .45) * 2))
                side[1].append(((x - b * .9) * 2, (y - b * .45) * 2))
            ImageDraw.Draw(m).polygon(side[0] + side[1][::-1], fill=255)
    img.paste(rgb(LIFE_RED), (0, 0), faded(red.reduce(2), fade))
    img.paste((255, 226, 226), (0, 0), faded(light.reduce(2), .85 * fade))
    return img


def heartbeat(st, t):
    """The portrait beats twice, like a heart, with a red glow."""
    def beat(start, length):
        """One beat: quick up, slower down (0..1)."""
        p = seg(t, start, start + length)
        return math.sin(math.pi * math.sqrt(p))
    v = max(0.0, beat(0, .3), beat(.27, .42) * .75)
    img = st.back.copy()
    img.paste(RED, (0, 0), faded(st.halo(), .9 * v))
    put_portrait(img, st, 1 + .09 * v, 0, 0, .3 * v)
    if v < .01:
        put_edge(img, st, LIFE_DARK, LIFE_RED, 1 - seg(t, .7, 1))
    return img


def glitch(st, t):
    """The picture jumps apart in strips, like a bad signal."""
    k = 1 - seg(t, .4, .8)
    if k <= 0:
        return st.full
    img, beat = st.back.copy(), int(t * 16)      # a new pattern 16 times during the animation
    rng, rows = random.Random(st.seed + beat), 11
    left, top = st.cx - st.size // 2, st.cy - st.size // 2
    for i in range(rows):
        y0, y1 = st.size * i // rows, st.size * (i + 1) // rows
        strip = st.framed.crop((0, y0, st.size, y1))
        off = round(rng.uniform(-15, 15) * st.unit * k) if rng.random() < .6 else 0
        img.paste(strip, (left + off, top + y0), strip)
        if off:
            img.paste(RED if off > 0 else rgb(ACCENT2), (left + off, top + y0),
                      faded(strip.getchannel("A"), .42 * k))
    return img


def drained(st, t):
    """The colour runs out from top to bottom and comes back at the end."""
    p, back = seg(t, .02, .52), seg(t, .72, 1)
    img = st.full.copy()
    y = round(st.cy - st.size / 2 + st.size * p)
    grey = st.variant(.7, 0)
    if back > 0:
        img = Image.blend(grey, st.full, back)
    else:
        img.paste(grey.crop((0, 0, img.width, y)), (0, 0))
    if 0 < p < 1:                                # the red edge, with drops running down from it
        m, rng = Image.new("L", img.size, 0), random.Random(st.seed)
        d, u = ImageDraw.Draw(m), st.unit
        d.rectangle([0, y - u, img.width, y + u], fill=235)
        for i in range(12):
            x, w = st.cx + (i - 5.5 + rng.uniform(-.3, .3)) * st.size / 12, rng.uniform(1, 2.2) * u
            d.rounded_rectangle([x - w, y, x + w, y + rng.uniform(5, 20) * u], radius=w, fill=235)
        img.paste(rgb(LIFE_RED), (0, 0), ImageChops.multiply(m, st.shape()))
    put_edge(img, st, LIFE_DARK, LIFE_RED, seg(t, 0, .1) * (1 - back))
    return img


# key: (function, length in seconds)
EFFECTS = {"shockwave": (shockwave, .8), "fog": (fog_reveal, 1.3), "trace": (light_trace, 1.0),
           "shine": (shine, .8), "embers": (embers, 1.7), "stamp": (stamp, 1.1),
           "tick": (drawn_tick, 1.3), "taken": (taken, 1.8),
           "flag": (flag, 1.7), "shield": (shield, 1.5), "beacon": (beacon, 1.6),
           "fireworks": (fireworks, 1.8), "seal": (seal, 1.5),
           "hit": (hit, .65), "crack": (crack, 1.4), "slash": (slash, 1.0), "heartbeat": (heartbeat, 1.2),
           "glitch": (glitch, .8), "drained": (drained, 1.6)}


# ---------- The confetti of earlier versions ----------
CONFETTI = {"select": [ACCENT, ACCENT2, GOLD, "#ffffff", "#ff5fa2"],      # the colours
            "complete": [GREEN, GREEN_DARK, "#a7f3d0", GOLD, "#ffffff"],
            "checkpoint": [GREEN, "#a7f3d0", ACCENT2, "#ffffff"]}
CONFETTI_SECONDS = 0.9


def confetti(canvas, ox, oy, moment, scale, count=48):
    """`count` small squares fly out of (ox, oy) on a canvas and fall down.

    moment: "select", "complete" or "checkpoint" (the colours). scale: size and speed; the display scaling for
    the big portrait, less for the preview. Each burst gets its own random tag (on top of the
    shared "confetti" tag), so several bursts can run at once and each one deletes only its own
    pieces at the end.
    """
    tag = f"c{random.randrange(10**9)}"
    parts = []
    for _ in range(count):
        ang = random.uniform(0, 2 * math.pi)            # a random direction
        spd = random.uniform(4, 11) * scale             # pixels per frame
        s = random.uniform(4, 8) * scale                # square size
        item = canvas.create_rectangle(ox, oy, ox + s, oy + s, outline="",
                                       fill=random.choice(CONFETTI[moment]), tags=("confetti", tag))
        # One piece: [item, x, y, x speed, y speed, size, shrink factor]. The y speed gets
        # an extra -3 (upwards), so the confetti first jumps up before it falls.
        parts.append([item, ox, oy, math.cos(ang) * spd, math.sin(ang) * spd - 3 * scale, s, 1.0])

    def step(n):
        """Moves all pieces one frame; repeats every 16 ms for 55 frames (~0.9 s)."""
        try:
            if n >= 55:
                canvas.delete(tag)
                return
            for p in parts:
                p[1] += p[3]                            # move
                p[2] += p[4]
                p[4] += 0.45 * scale                    # gravity: falls faster every frame
                p[3] *= 0.985                           # air resistance slows the sideways movement
                p[6] *= 0.975                           # the pieces slowly shrink away
                s = p[5] * p[6]
                canvas.coords(p[0], p[1], p[2], p[1] + s, p[2] + s)
            canvas.after(16, step, n + 1)
        except tk.TclError:                             # the window was closed
            pass
    step(0)


# ---------- 5. The player ----------
class Player:
    """Plays animations on a canvas, one at a time (a new one replaces the old one).

    The frames are shown as one picture with the canvas tag "anim". The canvas decides what lies
    above it: `restack` is called after the picture was made (PortraitView puts it below the
    name plate).
    """

    def __init__(self, canvas, restack=None):
        """canvas: where to play. restack: called (without arguments) after the picture was made."""
        self.canvas, self.restack = canvas, restack
        self.job = self.photo = self.stage = self.key = None
        self.frames = 0                          # frames shown by the last animation

    @property
    def running(self):
        """True while an animation plays."""
        return self.key is not None

    def play(self, key, stage, x, y, speed=1.0):
        """Starts the animation key (EFFECTS). x, y: where the stage's top left corner is on the
        canvas. speed 2 = twice as fast. Returns its length in seconds."""
        self.stop()
        self.key, self.stage, self.frames = key, stage, 0
        effect, seconds = EFFECTS[key]
        seconds /= speed
        self.photo = ImageTk.PhotoImage("RGB", stage.back.size)
        start = time.monotonic()
        self.photo.paste(effect(stage, 0.0))
        self.canvas.create_image(x, y, image=self.photo, anchor="nw", tags="anim")
        if self.restack:
            self.restack()
        self.job = self.canvas.after(10, self.step, effect, start, seconds)
        return seconds

    def step(self, effect, start, seconds):
        """Shows the frame for the present moment and plans the next one."""
        t = (time.monotonic() - start) / seconds
        if t >= 1:
            self.stop()
            return
        try:
            self.photo.paste(effect(self.stage, t))
        except tk.TclError:                      # the window was closed
            self.key = self.job = None
            return
        except Exception:                        # a mistake in an effect: not half a picture
            self.stop()
            raise                                # (into the problem log)
        self.frames += 1
        self.job = self.canvas.after(10, self.step, effect, start, seconds)

    def stop(self):
        """Ends the animation at once and removes its picture."""
        try:
            if self.job is not None:
                self.canvas.after_cancel(self.job)
            self.canvas.delete("anim")
        except tk.TclError:
            pass
        self.job = self.photo = self.stage = self.key = None


# ---------- 6. The check marks on the cards ----------
# Every effect gets the badge (a Pillow picture, RGBA) and returns (pictures, move): pictures are
# Pillow images, and move(t, i, seed) says for the time t (seconds) which of them check mark number
# i shows and where: [(picture number, dx, dy), ...], always the same number of them; dx and dy in
# units (theme.SCALE pixels), from its place on the card.
def ticks_fall(badge):
    """They hop up a little and fall down, faster and faster."""
    def move(t, _i, seed):
        """One check mark, a little later or earlier than the others."""
        rng = random.Random(seed)
        drift, t = rng.uniform(-60, 60), max(0.0, t - rng.uniform(0, .18))
        return [(0, drift * t, 1500 * t * t - 260 * t)]
    return [badge], move


def ticks_shatter(badge):
    """They tremble, break into six pieces, and the pieces fly apart and fall."""
    n, parts = badge.width, []
    for k in range(6):                           # pieces like those of a cake
        m = Image.new("L", badge.size, 0)
        ImageDraw.Draw(m).pieslice([-n, -n, 2 * n, 2 * n], k * 60 + 8, k * 60 + 68, fill=255)
        piece = Image.new("RGBA", badge.size, (0, 0, 0, 0))
        piece.paste(badge, (0, 0), ImageChops.multiply(m, badge.getchannel("A")))
        parts.append(piece)

    def move(t, _i, seed):
        """The six pieces of one check mark; together until it breaks."""
        rng, out = random.Random(seed), []
        burst = .22 + rng.uniform(0, .16)
        shake, after = math.sin(t * 110) * 1.6 if t < burst else 0.0, max(0.0, t - burst)
        for k in range(6):
            a, speed = math.radians(k * 60 + 38), rng.uniform(90, 190)
            out.append((k, shake + math.cos(a) * speed * after,
                        math.sin(a) * speed * after - 90 * after + 1300 * after * after))
        return out
    return parts, move


def ticks_blown(badge):
    """A gust of wind takes them, one after the other, and they tumble away to the right."""
    turns = [badge.rotate(-15 * k, Image.BICUBIC) for k in range(24)]

    def move(t, i, seed):
        """One check mark: it wobbles before it lets go."""
        rng = random.Random(seed)
        start = .1 + min(.35, i * .03) + rng.uniform(0, .08)
        after = max(0.0, t - start)
        turn = int(after * 34) % 24 if after else (round(math.sin(t * 60)) % 24)
        return [(turn, 2600 * after * after, -45 * after + math.sin(after * 14 + i) * 12 * min(1, after * 5))]
    return turns, move


def ticks_fogged(badge):
    """Fog closes around them, and when it has gone they have gone too."""
    n, frames, count = badge.width, [], 18
    room = n * 3
    dot = soft_dot(room)
    for k in range(count):
        p = k / (count - 1)
        img = Image.new("RGBA", (room, room), FOG + (0,))
        here = badge.copy()
        here.putalpha(faded(badge.getchannel("A"), 1 - seg(p, .25, .6)))
        img.alpha_composite(here, ((room - n) // 2, (room - n) // 2))
        d = max(2, round(room * (.5 + .5 * p)))
        puff = Image.new("RGBA", (room, room), FOG + (0,))
        m = Image.new("L", (room, room), 0)
        m.paste(faded(dot.resize((d, d), Image.BILINEAR), math.sin(math.pi * min(1, p * 1.02)) ** .6),
                ((room - d) // 2, (room - d) // 2))
        puff.putalpha(m)
        img.alpha_composite(puff)
        frames.append(img)

    def move(t, _i, seed):
        """One check mark; the fog rises slowly while it fades."""
        t = max(0.0, t - random.Random(seed).uniform(0, .25))
        return [(min(count - 1, int(t / .85 * count)), 4 * math.sin(t * 5), -14 * t)]
    return frames, move


# key: (function, length in seconds)
TICK_EFFECTS = {"fall": (ticks_fall, 1.2), "shatter": (ticks_shatter, 1.5), "blown": (ticks_blown, 1.6),
                "fogged": (ticks_fogged, 1.15)}


def lose_ticks(canvas, key, spots, badge, scale):
    """Plays the effect key of TICK_EFFECTS on a canvas.

    spots: [(x, y)], the middle of every check mark, on the canvas. badge: its picture (Pillow,
    RGBA). scale: pixels per unit. All pictures have the canvas tag "drop"; when they are deleted
    (the grid was drawn again) it ends. A new one replaces the old one.
    """
    canvas.delete("drop")
    if not spots:
        return
    effect, seconds = TICK_EFFECTS[key]
    pictures, move = effect(badge)
    photos = [ImageTk.PhotoImage(p) for p in pictures]
    canvas.tick_photos = photos                  # keeps them alive while they are shown
    ticks = []
    for i, (x, y) in enumerate(spots):
        seed = random.random()
        ticks.append((i, x, y, seed, [
            [canvas.create_image(x + dx * scale, y + dy * scale, image=photos[n], tags="drop"), n]
            for n, dx, dy in move(0.0, i, seed)]))
    start = time.monotonic()

    def step():
        """One frame; the time decides what it shows."""
        t = time.monotonic() - start
        try:
            if t >= seconds or not ticks or not canvas.find_withtag(ticks[0][4][0][0]):
                if canvas.tick_photos is photos:
                    canvas.delete("drop")
                return
            for i, x, y, seed, items in ticks:
                for shown, (n, dx, dy) in zip(items, move(t, i, seed)):       # [item, picture number]
                    canvas.coords(shown[0], x + dx * scale, y + dy * scale)
                    if shown[1] != n:
                        shown[1] = n
                        canvas.itemconfigure(shown[0], image=photos[n])
            canvas.after(16, step)
        except tk.TclError:                      # the window was closed
            pass
    canvas.after(16, step)
