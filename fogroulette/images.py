"""Fog Roulette - Character images: the naming format, folders and zips, the disk cache,
grid tiles.

What this file is responsible for
    Everything about the character picture files themselves: which file names count as
    characters, how "alternate" pictures are matched to their character, how pictures are read
    from folders and from zip files, a disk cache of small previews, and turning a picture into
    a finished square tile for the grid. It knows nothing about the window; it only works with
    files and Pillow images, so the window code (grid.py, locations.py) calls into it.

Main parts, in the order they appear
    1. Location             - a simple record of one place with pictures (folder or zip).
    2. Naming rules         - valid_name(), display_name(), file_digits(), file_number(),
                              sort_key(), parse_alternates().
    3. Reading zips         - zip_entries().
    4. ImageStore           - opens zips (one handle per thread), reads pictures and keeps the
                              disk cache of 256 px previews.
    5. Tiles                - tile_from_base(), build_thumb_pair(): the grid pictures.
    6. tidy_cache()         - removes old preview files.

How it connects to the other files
    - locations.py builds Location objects, fills ImageStore.paths and uses zip_entries(),
      valid_name() and parse_alternates() when it scans the locations.
    - grid.py calls build_thumb_pair() in worker threads, tile_from_base() for the big
      portrait and placeholders, ImageStore.release() when all pictures are done, and
      tidy_cache() once per run.
    - app.py creates the ImageStore and closes it when the window closes.
    - It uses graphics.py (_mask, frame_layer) to draw rounded corners and picture frames.

Important ideas
    - A "source" (src) is a small tuple that says where one picture lives:
      ("file", full path) for a picture in a folder, or ("zip", location key, member name)
      for a picture inside a zip file. locations.py creates them.
    - Worker threads: grid pictures are made in parallel by a thread pool (see grid.py), so
      the methods of ImageStore may run in several threads at once. They never touch the
      window; only the main thread may do that, because tkinter is not thread-safe.
    - A zipfile.ZipFile object must not be shared between threads (each read moves its file
      position), so every thread opens its own handle. threading.local() gives each thread its
      own private set of attributes, which is where those handles are kept.
    - Windows locks a file while a program has it open, so the user could not replace or
      delete a zip while the app runs. That is why the store "releases" (closes) its zips as
      soon as the pictures are loaded; they are opened again automatically when needed.
    - The disk cache: decoding a big PNG is slow. The first time, a 256 px preview is saved as
      a small PNG in the cache folder; its name is a hash of the picture's path, size, date and
      the preview size, so a changed picture automatically gets a new cache file.
"""
import functools
import hashlib
import io
import os
import re
import shutil
import threading
import time
import zipfile
from PIL import Image, ImageDraw, ImageFont, ImageOps
from .config import APP_DIR, IMAGE_EXTS
from .theme import CARD, CARD_DONE, FONTS_DIR, rgb
from .graphics import _mask, frame_layer


class Location:
    """A place with character images: a folder or a zip file - a zip of a resources folder,
    or a folder or zip added by the user.

    Only a data holder, created by locations.py:
        key      unique id of the location: "builtin:<zip name>" for a zip of your resources
                 folder, "program:<zip name>" for one built into the program; for locations
                 the user added it is simply their path
        title    the name shown to the user
        kind     "folder" or "zip"
        path     full path of the folder or zip file ("" for a zip that is gone)
        builtin  True for every zip of a resources folder (yours or the program's): they
                 have no Remove button
        missing  True for a zip of a resources folder that is gone (its list is kept); a
                 missing folder of yours is found with os.path.exists instead
        id       the location's permanent id (e.g. "k3fa9c2"), set by all_locations. Unlike
                 the key it stays the same when a folder is relocated; lists and the
                 character files (characters.py) refer to a location by this id.
    """
    def __init__(self, key, title, kind, path="", builtin=False, missing=False):
        """Stores the values described above; nothing else happens here."""
        self.key, self.title, self.kind, self.path = key, title, kind, path
        self.builtin, self.missing = builtin, missing
        self.id = None


# A regular expression for the start of a character file name: a number of any length, then at
# least one space, dot, underscore or dash. Example: "01 The Trapper" -> matches "01 ", and
# group 1 is the number as written ("01").
NUM_PREFIX = re.compile(r"^([0-9]+)[\s._-]+")
MAX_NUMBER = 10000       # images with a higher number are skipped
ALT_DIR = "alternates"   # name of the sub-folder (any upper/lower case) with alternate pictures



def file_digits(name):
    """The number in front of a character file name exactly as written, zeros included ("01"
    for "01 The Trapper.png"), or "" when there is none."""
    m = NUM_PREFIX.match(os.path.splitext(name)[0])
    return m.group(1) if m else ""


def file_number(name):
    """The value of the number in front of a character file name (1 for "01 The Trapper.png"),
    or None when there is none. Characters are sorted by it."""
    digits = file_digits(name)
    # More digits than MAX_NUMBER could have (without zeros in front) need no exact value.
    return None if not digits else int(digits.lstrip("0")[:9] or 0)


def sort_key(name):
    """Sorts character file names by the value of their number (2 before 10), then by name.
    The file name itself comes last, so the order is always the same."""
    number = file_number(name)
    return (MAX_NUMBER + 1 if number is None else number, display_name(name).lower(), name.lower())


def valid_name(name):
    """Character files must look like "01 The Trapper.png".

    Returns True when the file name (with or without extension) starts with a number from 0
    to MAX_NUMBER (any number of digits, zeros in front allowed) plus a space, dot,
    underscore or dash, and still has a name after that. Files that fail are listed as
    "skipped" by locations.py.
    """
    stem = os.path.splitext(name)[0]
    m = NUM_PREFIX.match(stem)
    # m.end() is where the number and separators stop; something must follow them.
    return bool(m and stem[m.end():].strip() and file_number(stem + ".") <= MAX_NUMBER)


def display_name(name):
    """What is shown for a character: the file name without extension and without the
    number in front ("01 The Trapper.png" -> "The Trapper").

    If nothing would be left, the plain file name without extension is returned instead.
    """
    stem = os.path.splitext(name)[0]
    return NUM_PREFIX.sub("", stem, count=1).strip() or stem


def parse_alternates(originals, entries):
    """entries: [(file name, source)] of the alternates folder.
    -> {original file name: [(label, source, shown name or None, level), ...]}

    - 01 The Trapper.png       the first alternate of "01 The Trapper"
    - 01 The Trapper_.png      the second one, 01 The Trapper__.png the third (underscores
                               at the end are never shown)
    - 01 The Trapper!The Krampus.png   an alternate that is shown as "The Krampus" (it still
                               sorts like 01 The Trapper; a second ! is ordinary text)

    originals is the list of character file names of the same location. An alternate belongs
    to the character with the same number and name; upper/lower case, zeros in front and the
    separator do not matter ("1 The Trapper" and "01_The Trapper" match too). Called by locations.py when a location is read.

    In each result tuple: label is the text shown in the menu ("The Krampus", or "Alternate 1",
    "Alternate 2", ... when there is no ! name); source says where the file is (see the module
    docstring); shown name is the ! name, or None; level is the number of underscores (0 for
    the first). Alternates whose character does not exist are ignored, and when two have the
    same label (ignoring case) only the first one is kept. Each list is sorted by level, then
    by label.
    """
    # Lower-case name without extension -> real file name of the character, for quick lookup.
    by_stem, by_number = {}, {}
    for o in originals:
        by_stem.setdefault(os.path.splitext(o)[0].lower(), o)
        by_number.setdefault((file_number(o), display_name(o).lower()), o)
    out = {}
    for fname, src in entries:
        stem = os.path.splitext(fname)[0].strip()
        # Underscores at the very end raise the level: "X__" -> level 2.
        core = stem.rstrip("_")
        level = len(stem) - len(core)
        # Split at the first "!" only: ref is the character, name the optional shown name.
        ref, _, name = core.partition("!")
        # Underscores (and spaces) just before the "!" count as levels too, so
        # "01 The Trapper_!Name" is level 1. Note: spaces there also add to the level.
        stripped = ref.rstrip("_ ")
        level += len(ref) - len(stripped)
        ref = stripped.strip()
        # The exact file name first, then the same number and name written differently. (The
        # dot stands for an extension, so a dot inside the name is not taken for one.)
        orig = (by_stem.get(ref.lower())
                or by_number.get((file_number(ref + "."), display_name(ref + ".").lower())))
        name = name.strip()
        if not orig:
            continue                             # no character with this name: ignore the file
        label = name or f"Alternate {level + 1}"
        mine = out.setdefault(orig, [])
        if all(m[0].lower() != label.lower() for m in mine):   # first file with a label wins
            mine.append((label, src, name or None, level))
    for mine in out.values():
        mine.sort(key=lambda t: (t[3], t[0].lower()))
    return out


def zip_entries(zf, folders=("",)):
    """({folder: (originals {name: member}, alternates [(name, member)])}, skipped names) of the
    images in a zip. Folders are flattened, macOS clutter skipped, the first of two equal names wins.
    folders: the ones to read (with "/", "" = the whole zip), from the resource file (resources.py).
    An image belongs to the innermost of them it lies in; images outside of all are ignored.
    Images inside a folder called alternates are alternates; the others must be named like
    "01 The Trapper.png".

    zf is an open zipfile.ZipFile. A "member" is the full path of a file inside the zip (for
    example "Killers/01 The Trapper.png"); name is only the last part of it. Called by
    locations.py when a zip location is read.
    """
    out, skipped = {folder: ({}, []) for folder in folders}, []
    # {its parts in lower case: folder}, the longest first
    wanted = sorted((([p.lower() for p in f.split("/") if p], f) for f in folders),
                    key=lambda x: -len(x[0]))
    # Sorted (ignoring case) so "the first of two equal names" is always the same one.
    for member in sorted(zf.namelist(), key=str.lower):
        if member.endswith("/"):
            continue                             # a folder entry, not a file
        # Zips made on Windows sometimes use backslashes as folder separators.
        parts = member.replace("\\", "/").split("/")
        base = parts[-1]
        # Zips made on a Mac contain a "__MACOSX" folder and "._name" files with extra file
        # information; they are not real pictures. Unknown extensions are skipped silently.
        if (not base or base.startswith("._") or "__MACOSX" in parts
                or os.path.splitext(base)[1].lower() not in IMAGE_EXTS):
            continue
        low = [d.lower() for d in parts[:-1]]
        folder = next((f for path, f in wanted if low[:len(path)] == path), None)
        if folder is None:
            continue
        originals, alts = out[folder]
        # Inside an "alternates" folder at any depth (any upper/lower case).
        if ALT_DIR in low:
            alts.append((base, member))
        elif valid_name(base):
            originals.setdefault(base, member)
        else:
            skipped.append(base)
    return out, skipped


# ---------- Reading images (threads, disk cache) ----------
# Previews are a local cache: on Windows in Local AppData, so they do not roam with the profile.
# ("Roaming" AppData is copied between computers in some networks; a cache does not belong
# there.) Without LOCALAPPDATA (not Windows) the cache goes into the app's data folder.
_LOCAL = os.environ.get("LOCALAPPDATA")
CACHE_DIR = os.path.join(_LOCAL, "FogRoulette", "cache") if _LOCAL else os.path.join(APP_DIR, "cache")
OLD_CACHE_DIR = os.path.join(APP_DIR, "cache")   # where earlier versions kept it
CACHE_KEEP_DAYS = 30     # unused previews are deleted after this many days (see tidy_cache)
BASE_PX = 256            # size of the cached preview of every picture
# Changing BASE_PX is safe: it is part of the cache key, so old previews are simply not used
# any more and get tidied away later.


MISSING_SOURCE = ("missing",)   # the "source" of a character whose image is gone (characters.py)


@functools.lru_cache(maxsize=1)
def _placeholder():
    """Draws the placeholder picture once (see placeholder_image)."""
    w, h = 192, 256
    im = Image.new("RGBA", (w, h), rgb(CARD) + (255,))
    d = ImageDraw.Draw(im)
    # A soft diagonal stripe pattern, so it does not look like a real (dark) picture.
    for x in range(-h, w, 22):
        d.line([(x, 0), (x + h, h)], fill=rgb(CARD_DONE) + (255,), width=8)
    try:
        big = ImageFont.truetype(os.path.join(FONTS_DIR, "Roboto-Bold.ttf"), 120)
        small = ImageFont.truetype(os.path.join(FONTS_DIR, "Roboto-Bold.ttf"), 20)
    except OSError:
        big = small = ImageFont.load_default()
    d.text((w / 2, h / 2 - 22), "?", font=big, fill=(150, 150, 160, 255), anchor="mm")
    d.text((w / 2, h - 46), "Image Missing", font=small, fill=(170, 170, 180, 255), anchor="mm")
    return im


def placeholder_image():
    """The picture shown for a character whose image file was not found: a striped card with
    a big "?" and "Image Missing". Drawn in the app, never written into your folders.
    Returns a new copy each time (callers may change it)."""
    return _placeholder().copy()


class ImageStore:
    """Reads character images from folders and zips. Small previews are cached on disk, so
    the next start does not have to decode the big original pictures again.

    One store exists per scan of the locations: locations.py closes the old one and creates a
    new one each time the locations are read again. Its methods are called both from the main
    thread and from the worker threads that build grid pictures, so it must be thread-safe.
    """

    def __init__(self):
        """Creates an empty store; locations.py fills self.paths afterwards."""
        self.paths = {}                  # location key -> zip file
        # Per-thread storage: each thread sees its own self.local.zips dictionary.
        self.local = threading.local()
        # handles: every ZipFile opened by any thread, so release()/close() can close them
        # all. lock protects that list, because several threads add to it.
        # closed: set by close(); afterwards no zip may be opened again.
        self.handles, self.lock, self.closed = [], threading.Lock(), False
        self.used_keys = set()           # cache files used in this run (see tidy_cache)

    def zip_for(self, key):
        """The open ZipFile of location `key` for the calling thread, opened if needed.

        Each thread gets its own handle, because a ZipFile must not be read by two threads at
        the same time. Raises ValueError("closed") once the store is closed (for example while
        the locations are being scanned again), and the usual errors if the zip is missing or
        broken. Used by signature(), full() and locations.py.
        """
        mine = getattr(self.local, "zips", None)
        if mine is None:                         # first zip in this thread
            mine = self.local.zips = {}
        zf = mine.get(key)
        # A ZipFile that was closed by release() has fp (its file object) set to None.
        if zf is None or zf.fp is None:          # not open in this thread, or released meanwhile
            if self.closed:
                raise ValueError("closed")
            zf = zipfile.ZipFile(self.paths[key])
            with self.lock:
                # Checked again inside the lock: close() may have run in another thread while
                # the zip was being opened, and then nobody would ever close this handle.
                if self.closed:                  # closed while it was being opened
                    zf.close()
                    raise ValueError("closed")
                self.handles.append(zf)
            mine[key] = zf
        return zf

    def release(self):
        """Closes the open zip files; they are opened again when needed. Windows keeps an open
        file locked, so without this a zip could not be replaced while the app is running.
        Only called while no worker thread is reading.

        Called by grid.py when all grid pictures are done, and about 2 seconds after the last
        big portrait was read. Unlike close(), the store stays usable afterwards.
        """
        # Swap the list out inside the lock, then close outside it, so the lock is held only
        # for a moment.
        with self.lock:
            handles, self.handles = self.handles, []
        for zf in handles:
            try:
                zf.close()
            except Exception:
                pass                             # closing is best effort; nothing to do on error

    def close(self):
        """Closes all zip files for good; zip_for() refuses to open new ones afterwards.

        Called when the locations are scanned again (the store is then replaced) and when the
        main window is destroyed. Worker threads that are still running get ValueError, which
        their callers treat like an unreadable picture.
        """
        # Set before taking the lock, so zip_for() in other threads stops opening new zips.
        self.closed = True
        with self.lock:
            handles, self.handles = self.handles, []
        for zf in handles:
            try:
                zf.close()
            except Exception:
                pass

    def signature(self, src):
        """A text that changes whenever the picture file changes; used as the cache key.

        For a file: "f|<full path>|<size in bytes>|<modified time in ns>". For a zip member it
        also contains the member name and its CRC (a checksum stored in the zip for each
        file), so a changed picture inside an otherwise similar zip is noticed too. Raises
        OSError if the file is gone.
        """
        if src[0] == "file":
            st = os.stat(src[1])
            return f"f|{os.path.abspath(src[1])}|{st.st_size}|{st.st_mtime_ns}"
        path = self.paths[src[1]]
        st = os.stat(path)
        info = self.zip_for(src[1]).getinfo(src[2])
        return f"z|{os.path.abspath(path)}|{st.st_size}|{st.st_mtime_ns}|{src[2]}|{info.CRC}"

    def full(self, src):
        """Opens the original, full-size picture as a Pillow image (not decoded yet).

        Use it in a `with` block so the file is closed again. A zip member is read completely
        into memory (io.BytesIO turns the bytes into a file-like object), so the image does
        not depend on the shared zip handle afterwards. Used by base() and by grid.py for
        portraits bigger than BASE_PX.
        """
        if src[0] == "missing":
            return placeholder_image()
        if src[0] == "file":
            return Image.open(src[1])
        return Image.open(io.BytesIO(self.zip_for(src[1]).read(src[2])))

    def base(self, src):
        """The picture as RGBA, at most BASE_PX in size.

        Comes from the disk cache when possible; otherwise the original is decoded, shrunk
        and saved to the cache for the next start. The key of the cache file is remembered in
        used_keys (see tidy_cache). Runs in worker threads and in the main thread. Raises an
        error only if the original picture itself cannot be read; any problem with the cache
        is ignored and just means the slow way is taken.
        """
        if src[0] == "missing":
            return placeholder_image()           # drawn, never cached (see placeholder_image)
        cache = None
        try:
            # SHA-1 hash of the signature: a short, file-name-safe text that is always the
            # same for the same picture. 28 hex characters are plenty to avoid clashes.
            key = hashlib.sha1(f"{self.signature(src)}|{BASE_PX}".encode()).hexdigest()[:28]
            cache = os.path.join(CACHE_DIR, key + ".png")
            self.used_keys.add(key)
            if os.path.isfile(cache):
                with Image.open(cache) as im:
                    return im.convert("RGBA")
        except Exception:
            # A broken cache file or a failed signature: fall through and read the original.
            pass
        with self.full(src) as im:
            # draft() only has an effect on JPEGs: they can be decoded directly at 1/2, 1/4 or
            # 1/8 of their size, which is much faster. Twice BASE_PX keeps enough detail for a
            # good-looking shrink afterwards. Other formats ignore it.
            im.draft("RGB", (BASE_PX * 2, BASE_PX * 2))       # JPEGs: decode at a lower size
            out = im.convert("RGBA")
        # thumbnail() shrinks in place and keeps the aspect ratio; LANCZOS is a high-quality
        # filter. reducing_gap=2.0 lets Pillow first shrink quickly by whole steps and then
        # finish with LANCZOS: almost the same quality, much faster for big pictures.
        out.thumbnail((BASE_PX, BASE_PX), Image.LANCZOS, reducing_gap=2.0)
        if cache:
            try:
                os.makedirs(CACHE_DIR, exist_ok=True)
                # Write to a temporary file first (named after the thread, so two threads never
                # write the same file), then rename it. os.replace is atomic: other threads or
                # the next start see either no cache file or a complete one, never half of it.
                tmp = f"{cache}.{threading.get_ident()}.tmp"
                # compress_level=1: fast to write; the files are small anyway.
                out.save(tmp, "PNG", compress_level=1)
                os.replace(tmp, cache)
            except Exception:
                pass                             # no cache this time (disk full, no rights...)
        return out


def tile_from_base(base, size, radius, dim=False, frame=None):
    """A square picture tile (rounded corners, optionally dimmed or in a picture frame) made
    from an RGBA picture.

    base     the picture (from ImageStore.base() or full()), or None for an empty tile, which
             is used as a placeholder while pictures load or when a picture cannot be read
    size     width and height of the tile in pixels; radius is the corner radius
    dim      True for completed characters: the tile is blended towards a darker colour
    frame    None, or (colour 1, colour 2, ring width, mat width) for a picture frame with a
             gradient ring (drawn by graphics.frame_layer)

    Returns a new RGBA Pillow image. Safe to call from worker threads (no tkinter here).
    Called by build_thumb_pair() and grid.py.
    """
    if frame:                                    # frame = (colour 1, colour 2, ring, mat)
        c1, c2, ow, gap = frame
        inset = ow + gap
        # The picture itself is drawn smaller (without frame) and placed inside the frame.
        # The max() calls keep size and radius from becoming zero or negative for thick frames.
        pic = tile_from_base(base, max(size - 2 * inset, 4), max(radius - inset, 2), dim)
        out = frame_layer(size, radius, ow, gap, c1, c2)
        out.alpha_composite(pic, (inset, inset))
        return out
    canvas = Image.new("RGBA", (size, size), rgb(CARD) + (255,))
    if base is not None:
        # contain(): as big as possible without cropping; the picture is then centred, so
        # pictures that are not square get CARD-coloured bars.
        im = ImageOps.contain(base, (size, size), Image.LANCZOS)
        canvas.alpha_composite(im, ((size - im.width) // 2, (size - im.height) // 2))
    if dim:
        # 0.62 = 62 % of the dark CARD_DONE colour over the picture: clearly "done", but the
        # character can still be recognised.
        canvas = Image.blend(canvas, Image.new("RGBA", (size, size), rgb(CARD_DONE) + (255,)), 0.62)
    # Rounded corners: _mask() draws the shape at SS times the size (supersampling, see
    # graphics.py); shrinking it back gives smooth, anti-aliased edges.
    canvas.putalpha(_mask(size, size, radius).resize((size, size), Image.LANCZOS))
    return canvas


def build_thumb_pair(store, src, size, radius, open_frame, done_frame):
    """(open, completed) grid pictures of one character.

    Runs in the worker threads of grid.py (one call per character), and in the main thread
    when a single grid picture must be rebuilt. Both pictures are made at once, so the grid
    can switch between them instantly when a character is marked completed. If the picture
    cannot be read, both tiles are empty placeholders instead of raising an error.
    Returns Pillow images; grid.py turns them into tkinter PhotoImages in the main thread.
    """
    try:
        base = store.base(src)
    except Exception:
        base = None                              # missing or broken picture: an empty tile
    return (tile_from_base(base, size, radius, False, open_frame),
            tile_from_base(base, size, radius, True, done_frame))


def tidy_cache(used_keys, all_readable):
    """Deletes preview files that were not used in this run and are older than CACHE_KEEP_DAYS
    (pictures that were replaced or moved), plus leftovers of interrupted writes. Runs in a
    worker thread; it only touches files.

    used_keys     the cache keys used in this run (a copy of ImageStore.used_keys)
    all_readable  True only when every location could be read. When a drive is not connected,
                  its previews look "unused", so then unused previews are kept.
    Also deletes the cache folder of earlier versions. Returns how many files were removed.
    Called once per run by grid.py, after all grid pictures are done.
    """
    now = time.time()
    try:
        # Earlier versions kept the cache in the (roaming) app folder. Only delete it when it
        # is a different folder than the current cache (on non-Windows systems they are equal).
        if os.path.normcase(OLD_CACHE_DIR) != os.path.normcase(CACHE_DIR):
            shutil.rmtree(OLD_CACHE_DIR, ignore_errors=True)
        names = os.listdir(CACHE_DIR)
    except OSError:
        return 0                                 # no cache folder yet: nothing to tidy
    removed = 0
    for name in names:
        path = os.path.join(CACHE_DIR, name)
        try:
            # Age since the file was last written, in seconds (86400 seconds = one day).
            age = now - os.path.getmtime(path)
            # A .tmp file older than a day is left over from a write that was interrupted
            # (younger ones might still be written by a thread right now).
            stale_tmp = name.endswith(".tmp") and age > 86400
            # name[:-4] removes ".png", leaving the cache key.
            unused = (all_readable and name.endswith(".png") and name[:-4] not in used_keys
                      and age > CACHE_KEEP_DAYS * 86400)
            if stale_tmp or unused:
                os.remove(path)
                removed += 1
        except OSError:
            pass                                 # in use or already gone: try again next run
    return removed
