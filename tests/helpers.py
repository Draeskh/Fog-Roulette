"""Shared set-up for the Fog Roulette tests.

Everything happens in a temporary folder: your real progress, settings, pictures, resources
and sounds folders (%APPDATA%\\FogRoulette) are never read or changed.
"""
import atexit
import gc
import json
import os
import shutil
import sys
import tempfile
import time
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # the folder with fog_roulette.py
# run_all.py gives every folder of one run the same name start (FOGROULETTE_TEST_RUN).
TMP = tempfile.mkdtemp(prefix=os.environ.get("FOGROULETTE_TEST_RUN", "fogroulette_test_"))
atexit.register(shutil.rmtree, TMP, True)                          # removed again at the end
os.environ["APPDATA"] = os.path.join(TMP, "appdata")                 # must be set before the app
os.environ["LOCALAPPDATA"] = os.path.join(TMP, "localappdata")       # is imported
os.environ["CP_RESOURCES_DIR"] = os.path.join(TMP, "resources")
os.environ["CP_SOUNDS_DIR"] = os.path.join(TMP, "sounds")           # the app's sounds folder
os.environ["CP_DESKTOP_DIR"] = os.path.join(TMP, "desktop")         # never your real desktop
os.environ.pop("CP_APP_FOLDER", None)       # no program folder unless a test sets one
sys.path.insert(0, ROOT)

import fog_roulette as cp  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

cp.FogRoulette.SPLASH_MIN = 0          # no waiting for the loading window
cp.FogRoulette.FADE = False

if os.path.basename(sys.argv[0]) != "test_sound.py":
    def no_warmup(sound):
        """Instead of SoundFx.warmup: only test_sound.py needs the real sounds. On Windows every
        start of the app would calculate and write all of them again, for several seconds."""
        sound.warm_total = sound.warm_done = 1
        sound.ready.set()
    cp.sound.SoundFx.warmup = no_warmup

DATA = os.path.join(TMP, "pictures")
IMAGE_ENDINGS = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp")
RED, GREEN, BLUE, GOLD, PURPLE, DARK = ((200, 40, 40), (40, 160, 60), (40, 70, 200),
                                         (210, 190, 30), (150, 50, 190), (10, 10, 10))


def cached_functions():
    out = []
    for mod in (cp.graphics, cp.theme, cp.images, cp.widgets):
        for value in vars(mod).values():
            if callable(value) and hasattr(value, "cache_clear"):
                out.append(value)
    return out


def clear_caches():
    """Pictures cached for one window cannot be used by the next one."""
    for fn in cached_functions():
        fn.cache_clear()


def image(path, color, size=(240, 320)):
    """A test picture: a coloured card with a light circle (so colours can be checked)."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    im = Image.new("RGB", size, color)
    if min(size) > 100:
        ImageDraw.Draw(im).ellipse([40, 40, size[0] - 40, size[0] - 40], fill=(240, 240, 240))
    im.save(path)
    return path


def resource(path, data="characters"):
    """Writes the resource file of a folder. data: a type, or everything that is in the file."""
    os.makedirs(path, exist_ok=True)
    if isinstance(data, str):
        data = {"fog_roulette_resource": True, "type": data}
    write_json(os.path.join(path, "fog_roulette.json"), data)
    return path


def folder(name, characters, colors=None, resource_file="characters"):
    """A folder with images named like "01 The Trapper.png" and a resource file (None: without).
    Returns its path."""
    path = os.path.join(DATA, name)
    os.makedirs(path, exist_ok=True)
    for i, char in enumerate(characters, 1):
        color = (colors or {}).get(char, (40 + 30 * i % 200, 90, 160))
        image(os.path.join(path, f"{i:02d} {char}.png"), color)
    if resource_file:
        resource(path, resource_file)
    return path


def make_zip(path, members, resource_file="characters"):
    """A zip with {file name in the zip: colour} and a resource file at the top (None: without)."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = os.path.join(TMP, "zip_member.png")
    with zipfile.ZipFile(path, "w") as z:
        for name, color in members.items():
            image(tmp, color)
            z.write(tmp, name)
        if resource_file:
            if isinstance(resource_file, str):
                resource_file = {"fog_roulette_resource": True, "type": resource_file}
            z.writestr("fog_roulette.json", json.dumps(resource_file))
    return path


def reset_data():
    """A completely fresh start: no settings, no cache, no zips, no sound files, no pictures."""
    for p in (os.environ["APPDATA"], os.environ["LOCALAPPDATA"], os.environ["CP_RESOURCES_DIR"],
              os.environ["CP_SOUNDS_DIR"], os.environ["CP_DESKTOP_DIR"], DATA):
        shutil.rmtree(p, ignore_errors=True)
    os.makedirs(os.environ["CP_RESOURCES_DIR"], exist_ok=True)
    os.makedirs(os.environ["CP_DESKTOP_DIR"], exist_ok=True)


def write_state(**values):
    """A settings file to start with. Sound is off, so the tests are quiet."""
    state = {"format": cp.STATE_FORMAT, "folders": [], "lists": [], "sound_enabled": False,
             "window": {"w": 1280, "h": 800, "x": 80, "y": 60, "zoomed": False}}
    state.update(values)
    os.makedirs(cp.APP_DIR, exist_ok=True)
    with open(cp.STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f)


def read_text(path):
    with open(path, "r", encoding="utf-8-sig") as f:
        return f.read()


def read_json(path):
    with open(path, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def write_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f)


def saves(mode="Roulette"):
    """The folder with the save files of a gamemode (by its name)."""
    return os.path.join(cp.config.SAVES_DIR, mode)


def read_run(lid, mode="Roulette"):
    """The save file of list lid's current run in a gamemode, or None."""
    folder = cp.config.id_folders(saves(mode)).get(lid, "")
    for data in map(read_json, cp.config.id_files(folder)) if folder else ():
        if data["status"] == "current":
            return data
    return None


def read_state():
    """The saved state.json, with "lists" added from the list files (lists folder) in the
    saved order (with their progress from the save files), and "folders", "locations" and "disabled_locations" from the location files,
    so tests can look at everything that was saved in one place."""
    with open(cp.STATE_FILE, "r", encoding="utf-8-sig") as f:
        state = json.load(f)
    if "lists" not in state:
        lists = {}
        for path in cp.config.id_files(cp.config.LISTS_DIR):
            with open(path, "r", encoding="utf-8-sig") as f:
                entry = json.load(f)
            lists[entry["id"]] = entry
        state["lists"] = [lists[i] for i in state.get("list_order", []) if i in lists]
        for entry in state["lists"]:             # the progress is in the save files (saves.py)
            run = read_run(entry["id"])
            entry["completed"] = run["completed"] if run else []
            entry["lost"] = run["lost"] if run else 0
    if "location_order" in state:            # (not while state.json is still from write_state)
        locs = {e["id"]: e for e in map(read_json, cp.config.id_files(cp.config.LOCATIONS_DIR))}
        state["locations"] = [{"id": i, "key": e["key"]} for i, e in locs.items() if e["key"]]
        state["folders"] = [locs[i]["key"] for i in state["location_order"]]
        state["disabled_locations"] = sorted(i for i, e in locs.items() if e["disabled"])
    return state


class FakeAsk:
    """Stands in for the app's message boxes: remembers them (titles, and messages with their
    text) and answers by itself."""

    def __init__(self, answer=True):
        self.answer, self.titles, self.messages = answer, [], []

    def __call__(self, title, message="", ok="OK", cancel=None, danger=False, closed=False):
        self.titles.append(title)
        self.messages.append((title, message))
        return self.answer(title) if callable(self.answer) else self.answer


def widgets(top):
    """A widget and everything inside it, in the order it was made."""
    return [top] + [w for child in top.winfo_children() for w in widgets(child)]


def pump(app, n=10):
    for _ in range(n):
        app.update()
        time.sleep(0.02)


def wait_until(app, condition, timeout=10.0):
    end = time.time() + timeout
    while time.time() < end:
        app.update()
        if condition():
            return True
        time.sleep(0.02)
    return condition()


class SilentWinsound:
    """Stands in for winsound in the tests: takes every sound and plays nothing."""
    SND_FILENAME, SND_ASYNC, SND_NODEFAULT = 1, 2, 4

    def PlaySound(self, path, flags):
        """Does nothing (the real one would play the file)."""


def start(answer=True):
    """Starts the app (with whatever settings file is there) and waits until it is ready."""
    clear_caches()
    global APP
    app = cp.FogRoulette()
    app.ask = FakeAsk(answer)
    # The tests never make noise: on Windows the real winsound is swapped for a silent
    # stand-in, so sounds are still prepared and "played" (the code runs) but not heard.
    if app.sound.winsound is not None:
        app.sound.winsound = SilentWinsound()
    app.wait_thumbs(60)
    pump(app, 5)
    APP = app
    return app


APP = None          # the window started last (used by cid)


def cid(file_name, app=None):
    """The character id of an image file name, e.g. cid("01 Alpha.png") (characters have
    permanent ids; the tests name them by their file to stay readable)."""
    found = (app or APP).char_id(file_name)
    assert found is not None, f"no character for {file_name}"
    return found


def close(app):
    try:
        app.on_close()
    except Exception:
        pass
    gc.collect()


def roll(app):
    """Rolls and waits for the result."""
    app.start_roll()
    wait_until(app, lambda: not app.rolling, 20)
    pump(app, 3)
    return app.current


def select(app, name):
    """Selects a character, given by its id or its file name."""
    if name not in app.sources and name.lower().endswith(IMAGE_ENDINGS):
        name = cid(name, app)
    app.current = app.shown = name
    app.refresh_all()
    pump(app, 2)


def photo_pixel(photo, fx=0.5, fy=0.8):
    """Colour of a point of a grid/portrait picture (fx, fy as parts of its width/height)."""
    tkimg = getattr(photo, "_PhotoImage__photo", photo)
    c = tkimg.get(int(photo.width() * fx), int(photo.height() * fy))
    return tuple(c) if not isinstance(c, str) else tuple(int(v) for v in c.split())
