"""Fog Roulette - Paths, the problem log, safe file writing and other basics (no window code).

This file holds the plain building blocks that many other files need. It never touches the
window, so it can be used from anywhere (also from background threads) and in tests.

Main parts, in order:
1. Paths: where the app keeps its files. On Windows, %APPDATA% is the user's own
   settings folder (usually C:\\Users\\<name>\\AppData\\Roaming). The app uses the
   subfolder FogRoulette there: state.json (the settings), state.json.bak (a safety
   copy), sound.json (the sound settings, see state.py), the folder locations (one file per resource location, see
   locations.py), the folder characters (a subfolder per location with one file per
   character, see characters.py), the folder lists (one file per list: its
   members and excluded characters, see state.py), the folder saves (a subfolder per
   gamemode and list with one file per run: the progress, see saves.py), the folder statistics
   (a subfolder per gamemode with one file per list, see history.py), the folders resources (your zips) and sounds (your sound files),
   sound cache (WAV files made for playing), the folder logs (errors.log, the problem log),
   custom_icon.png and "Before restore.json" (made before a backup is restored).
   STATE_FORMAT is the version of these files; move_old_data() puts files of an older
   format aside (into "old data") so the app starts clean; move_renamed_folders() moves
   the folders renamed in 0.1.2 ("history" -> "statistics", errors.log -> logs);
   move_into_gamemodes() moves saves and statistics from before 0.1.6 into "Roulette".
2. The problem log: log_error() writes a problem to errors.log, log_info() counts the
   entries for the Settings window.
3. write_json_safely(): saves a JSON file so that it can never end up half-written.
4. Resource and sound folders: resources_dir() and sounds_dir() (yours, in APP_DIR),
   program_folder() / program_dir() (built into the program), zip_folders() (both, for
   locations.py).
5. Window sizes, the custom icon path, the main list id and new_list_data(), which
   builds the data of one list, with progress_of() / new_progress() for its progress in a
   gamemode; HISTORY_MAX, how many runs the history keeps.
6. move_old_data(): moves saved files of an older format into the "old data" folder.
Also: IMAGE_EXTS (image file types), BUILTIN_PREFIXES / PROGRAM_PREFIX (location keys of
zips) and DISABLED_TEXT (status of a disabled location).
The app's CREDITS and LICENSE_TEXT are at the top of the paths part; its version is in version.py.

Who uses it: state.py (loading, saving, backup & restore, the log in Settings),
locations.py (zip_folders, folder_title), lists.py and app.py (new_list_data,
MAIN_LIST), settings.py and window.py (WINDOW_SIZES, CUSTOM_ICON, APP_DIR),
characters.py and history.py (their folders, id_file_path, id_files), sound.py
(sounds_dir, program_dir), instance.py (APP_DIR), and the key and status constants in
lists.py, characters.py, grid.py and state.py.

Ideas used here:
- JSON is a text format for data (dicts, lists, text, numbers). It cannot store Python
  sets, so state.py turns the sets of a list into sorted lists before saving.
- A "frozen" app is the built program (made with PyInstaller by build_exe.bat). There,
  sys.frozen is set, and sys._MEIPASS is the folder with its bundled files (_internal in
  the program folder; a temporary folder for the single .exe of older builds).
"""
import json
import os
import re
import shutil
import sys
import time
import traceback


# Shown in Settings > About, next to the version (version.py).
CREDITS = "made by Draeskh and ClaudeAI"
LICENSE_TEXT = "Copyright Draeskh, 22.12.26, licensed under the EUPL"    # also in README.md
# How the character grid can be sorted: (saved value, menu text). The menu is opened with the
# three-dots button above the grid (open_sort_menu in grid.py).
SORT_MODES = [("number", "File Number"), ("name", "Name"), ("location", "Resource Location"),
              ("open", "Not Completed First"), ("newest", "Recently Added")]
# How the lists can be sorted: (saved value, text). Settings > Resources > Lists; see
# lists_in_order in lists.py. "own" is the order you made by dragging them.
LIST_SORTS = [("own", "Own Order"), ("name", "Name (A to Z)"), ("name_down", "Name (Z to A)"),
              ("most", "Most Characters"), ("fewest", "Fewest Characters")]
# The tip under the search box of the main window (app.py builds it, grid.py puts it back
# after "Loading images..."). "\u00b7" is a middle dot.
HINT_TEXT = "Click: select  \u00b7  Double-click: won  \u00b7  Right-click: more"

# %APPDATA% always exists on Windows. The home folder is only a fallback for other systems.
APP_DATA = os.environ.get("APPDATA", os.path.expanduser("~"))
APP_DIR = os.path.join(APP_DATA, "FogRoulette")
STATE_FILE = os.path.join(APP_DIR, "state.json")
BACKUP_STATE = STATE_FILE + ".bak"             # copy of the last good settings file
BEFORE_RESTORE = os.path.join(APP_DIR, "Before restore.json")   # made when a backup is restored
LOGS_DIR = os.path.join(APP_DIR, "logs")         # every log file of the app
LOG_FILE = os.path.join(LOGS_DIR, "errors.log")  # the Problem Log (log_error)
STATS_DIR = os.path.join(APP_DIR, "statistics")  # <gamemode>, one file per list (history.py)
LOCATIONS_DIR = os.path.join(APP_DIR, "locations")  # one file per resource location (locations.py)
CHARS_DIR = os.path.join(APP_DIR, "characters")  # a subfolder per location, one file per character (characters.py)
LISTS_DIR = os.path.join(APP_DIR, "lists")       # one file per list: members and excluded (state.py)
SAVES_DIR = os.path.join(APP_DIR, "saves")       # <gamemode>, <list>, one file per run (saves.py)
SOUND_FILE = os.path.join(APP_DIR, "sound.json")  # the sound settings (state.py)
OLD_DATA_DIR = os.path.join(APP_DIR, "old data")  # where move_old_data puts outdated files
# The version of the saved files. 2 = characters and locations have ids. Files without this
# number (or with another one) are from before and are moved aside, not converted.
STATE_FORMAT = 2
LOG_MAX = 256 * 1024                           # the log is trimmed when it gets bigger
# A backup file (Settings > Backup & Restore) carries this marker and version number, so
# state.py can refuse files that are not Fog Roulette backups.
BACKUP_MARKER = "fog-roulette-backup"
BACKUP_VERSION = 2       # 2 = backups with character and location ids (STATE_FORMAT 2)


def log_error(where, exc=None):
    """Writes a problem to the Problem Log, logs\\errors.log in the app folder. The .exe has
    no console window, so without this a problem would leave no trace. Never raises anything
    itself.

    where: a short text saying what went wrong (e.g. "Saving the settings failed").
    exc: the exception that was caught, if any; its full traceback (the list of
    function calls that led to the error) is written below the text.
    Called from many places, mostly in state.py, and for unexpected errors in callbacks.
    """
    # Everything is inside try/except Exception on purpose: logging is only a helper, and a
    # problem while logging (disk full, file locked...) must never crash the app.
    try:
        os.makedirs(LOGS_DIR, exist_ok=True)
        try:
            if os.path.getsize(LOG_FILE) > LOG_MAX:        # keep the newer half
                # Read with errors="replace": cutting the text may split a character, and
                # a broken character must not stop the log from working.
                with open(LOG_FILE, "r", encoding="utf-8", errors="replace") as f:
                    keep = f.read()[-LOG_MAX // 2:]
                with open(LOG_FILE, "w", encoding="utf-8") as f:
                    f.write("(older entries were removed)\n" + keep)
        except OSError:
            # Most often: the log does not exist yet. Then there is nothing to trim.
            pass
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            # The "[YYYY-MM-DD HH:MM:SS]" line start is what log_info() searches for:
            # change both together.
            f.write(f"\n[{time.strftime('%Y-%m-%d %H:%M:%S')}] {where}\n")
            if exc is not None:
                f.write("".join(traceback.format_exception(type(exc), exc, exc.__traceback__)))
    except Exception:
        pass


def log_info():
    """(number of entries, time of the last one) of the problem log.

    Used by state.py to describe the log in Settings. Returns (0, "") when there is no log.
    """
    try:
        with open(LOG_FILE, "r", encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError:
        return 0, ""
    # Every entry starts on a new line with its time stamp in square brackets (written by
    # log_error). re.M makes ^ match at the start of every line, not only of the whole text.
    stamps = re.findall(r"^\[([\d\-: ]+)\]", text, re.M)
    return len(stamps), stamps[-1] if stamps else ""


def read_json_file(path, what, right=None):
    """Reads one of the app's JSON files. Returns its data (a dict), or None when that is not
    possible; then the problem log says why (not for a file that does not exist).

    what: the name for the log, e.g. "The list file Killers (k1).json". right: an optional
    function that gets the data and says whether it is such a file. A damaged file is kept as
    ".damaged". A locked one (antivirus, a sync tool) is tried again for about a second and
    then left alone. In both cases the caller must not treat it like a file that was never there.
    "utf-8-sig" also accepts the invisible mark Notepad puts at the start of a file.
    """
    for attempt in range(6):
        try:
            with open(path, "r", encoding="utf-8-sig") as f:
                data = json.load(f)
            if not isinstance(data, dict) or (right and not right(data)):
                raise ValueError("this is not the right kind of file")
            return data
        except FileNotFoundError:
            return None
        except (ValueError, RecursionError) as err:      # broken JSON, or something else in it
            log_error(f"{what} could not be read", err)
            try:
                os.replace(path, path + ".damaged")
            except OSError:
                pass
            return None
        except OSError as err:
            if attempt == 5:
                log_error(f"{what} could not be read", err)
                return None
            time.sleep(0.05 * (attempt + 1))
    return None


def good_time(value):
    """A point in time from a file (seconds since 1970) as a float; None for anything that
    cannot be one (text, NaN, a year far away): such a number would stop the saving later."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if 0 <= value < 4e9 else None       # (also False for NaN)


def write_json_safely(path, data, indent=2):
    """Writes JSON without ever damaging the old file: everything goes to a temporary file
    first, is flushed to the disk, and only then takes the place of the real file. A crash or
    a power cut in the middle leaves the previous file untouched.

    Used by state.py (state.json, sound.json, the list files, backups, "Before restore.json"),
    characters.py (the character files), locations.py (the location files) and history.py
    (the Statistics files) and saves.py (the save files). indent=None writes everything in one
    line, which is much faster for big files. Raises an OSError
    (e.g. PermissionError) if the file cannot be written; the caller reports it.
    """
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        # ensure_ascii=False keeps names with special letters readable in the file;
        # indent=2 makes it readable for people too.
        json.dump(data, f, ensure_ascii=False, indent=indent)
        # flush() hands Python's buffer to Windows; fsync() asks Windows to really put it
        # on the disk now, not later. Only then is the temporary file safe to swap in.
        f.flush()
        try:
            os.fsync(f.fileno())
        except OSError:
            # Some drives (e.g. certain network or cloud folders) do not support fsync.
            # The file is still written, just without that extra guarantee.
            pass
    # os.replace swaps the file in one single step: afterwards the old or the new file is
    # there, never a mix of both. It also overwrites an existing file on Windows.
    for attempt in range(6):            # on Windows, antivirus, the search indexer or a sync tool
        try:                            # can hold the file open for a moment: wait and try again
            os.replace(tmp, path)
            return
        except PermissionError:
            if attempt == 5:
                # Last try failed: clean up the temporary file and let the caller know.
                try:
                    os.remove(tmp)
                except OSError:
                    pass
                raise
            # Wait a bit longer each time: 0.05, 0.10 ... 0.25 s, about 0.75 s in total.
            time.sleep(0.05 * (attempt + 1))


IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp"}   # file types read as images
# Zips that are locations by themselves get a location key instead of a folder path (see
# locations.py): "builtin:Survivors.zip" for a zip in your resources folder (the name these
# keys always had, so older progress stays), "program:Survivors.zip" for one built into the
# program. They are two separate locations even when the names match. A tuple is used
# because str.startswith() accepts a tuple of prefixes.
BUILTIN_PREFIXES = ("builtin:", "program:")    # location keys of zips from a resources folder
PROGRAM_PREFIX = "program:"                    # ... of zips built into the program
# The status of a location switched off in Settings (locations.py, toggle_location).
DISABLED_TEXT = "Disabled \u2013 its characters are not in play (progress is kept)"


def program_folder():
    """The folder with the files built into the program: _internal next to FogRoulette.exe
    (sys._MEIPASS). Its `resources` and `sounds` subfolders hold the built-in zips and the
    app's default sounds; build_exe.bat fills them from your data folder (resources_dir,
    sounds_dir). They are read from there directly, nothing is copied out.

    None when the app runs as a script (then everything comes from your data folder) and
    while the tests run without their own program folder (CP_APP_FOLDER)."""
    if os.environ.get("CP_APP_FOLDER"):
        return os.environ["CP_APP_FOLDER"]
    if os.environ.get("CP_RESOURCES_DIR"):               # the tests
        return None
    if getattr(sys, "frozen", False):
        return getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    return None


def resources_dir():
    """Your resources folder: %APPDATA%\\FogRoulette\\resources. Every .zip in it becomes a
    resource location by itself (locations.py), next to the built-in zips of the program
    (program_folder). It lives with your other data, so it can always be written to, and
    build_exe.bat packs its zips into the program it builds. Settings > Resources >
    "Open Resources Folder" opens it."""
    # The tests set CP_RESOURCES_DIR so they can use their own resources folder.
    return os.environ.get("CP_RESOURCES_DIR") or os.path.join(APP_DIR, "resources")


def zip_folders():
    """The folders whose .zip files become locations by themselves, with the start of their
    location keys (for locations.py): [(your resources folder, "builtin:"), (the program's
    built-in one, "program:")] - the second only for the built program. A zip in both is two
    separate locations; Settings can disable either one."""
    dirs = [(resources_dir(), "builtin:")]
    base = program_folder()
    if base:
        dirs.append((os.path.join(base, "resources"), PROGRAM_PREFIX))
    return dirs


def program_dir(name):
    """<program folder>/<name> (e.g. "resources"), or None when there is no program folder
    (running as a script)."""
    base = program_folder()
    return os.path.join(base, name) if base else None


def sounds_dir():
    """The one folder with sound files: %APPDATA%\\FogRoulette\\sounds.

    A file named after a sound's event (e.g. won.wav, see SOUND_EVENTS in sound.py) replaces
    the app's own sound. It gets there in two ways: "File..." in Settings > Sound copies the
    chosen file in, or you drop it in yourself (Settings > Sound > "Open Sounds Folder").
    The program's own default sounds are in program_dir("sounds") (sound.py, file_for)."""
    return os.environ.get("CP_SOUNDS_DIR") or os.path.join(APP_DIR, "sounds")


DEFAULT_WINDOW_SIZE = "1920x1080"   # Full HD
# (saved value, text shown in Settings). The saved value is "WIDTHxHEIGHT" in pixels or
# "maximized". \u00b7 is a middle dot, \u00d7 a multiplication sign.
WINDOW_SIZES = [
    ("1280x720", "HD  \u00b7  1280 \u00d7 720"),
    ("1600x900", "1600 \u00d7 900"),
    ("1920x1080", "Full HD  \u00b7  1920 \u00d7 1080"),
    ("2560x1440", "QHD  \u00b7  2560 \u00d7 1440"),
    ("maximized", "Maximized"),
]

# ---------- App icon ----------
CUSTOM_ICON = os.path.join(APP_DIR, "custom_icon.png")   # the user's own image (256 x 256)

MAIN_LIST = "main"          # id of "All Characters", the list that holds every character
# The lists that hold everything of one resource type (resources.py): id -> (type, name). They always
# exist and can't be renamed or removed.
# set_custom_types (resources.py) adds one for every resource type of your own.
ALL_LISTS = {MAIN_LIST: ("characters", "All Characters"), "perks": ("perks", "All Perks"),
             "equipment": ("equipment", "All Equipment"), "addons": ("addons", "All Add-Ons")}


def all_lists():
    """These lists, new and without progress: {id: list data}."""
    return {lid: new_list_data(name, None) for lid, (_kind, name) in ALL_LISTS.items()}


def new_list_data(name, files, folder=None):
    """One list. files: its members (None = automatic: every image, or the images of its
    resource location when folder is set). Excluded characters are per list, progress is per
    list and gamemode.

    Returns a new dict with these keys:
    - name: the name shown in the list menu.
    - files: a set of character ids, or None (see above).
    - folder: the id of the resource location this list belongs to, or None.
    - owner: the id of the character this list is assigned to (assign.py), or None.
    - archived: set of excluded character ids (the code calls them "archived"). The same in
      every gamemode.
    - progress: {gamemode key: progress}, filled by progress_of when a gamemode needs it.
    Called when a list is created (lists.py, locations.py, app.py, state.py).
    """
    return {"name": name, "files": files, "folder": folder, "owner": None, "archived": set(),
            "progress": {}}


def new_progress():
    """The progress of one list in one gamemode (gamemodes.py), before the first match.

    Returns a new dict with these keys:
    - completed: set of completed character ids.
    - wins: {character id: wins so far}, for gamemodes that need several wins to complete a
      character (matchpoint.py); empty in the others.
    - current: the selected character, or None.
    - lost: how many lives have been lost.
    - run_start: when the current run began (seconds since 1970, see time.time()), or None
      while no run is going on. Set by the first Won! or Lost! after a reset; used for
      the finished runs in the Statistics (end_run in roulette.py).
    - check: the checkpoints (new_check), used by checkpoint.py only.
    - run: the run shown now with its matches (saves.py), or None before the first.
    """
    return {"completed": set(), "wins": {}, "current": None, "lost": 0, "run_start": None,
            "check": new_check(), "run": None}


def new_check():
    """The checkpoints of one list in Checkpoint Roulette (checkpoint.py), before the first match.

    Returns a new dict with these keys:
    - saved: one list of character ids per checkpoint: the characters it made safe.
    - risk: the characters completed since the last checkpoint, in the order of completion. Every
      completed character is either in risk or in one list of saved.
    - placed: how many Own Checkpoints were used in this run.
    - reached, lost: for the Statistics: checkpoints reached, and characters opened again by
      losses, in this run.
    """
    return {"saved": [], "risk": [], "placed": 0, "reached": 0, "lost": 0}


def checked_check(data, completed):
    """The checkpoints (new_check) made from saved data, whatever state it is in: only completed
    characters, each one once; those that are missing in it are at risk."""
    check, left = new_check(), set(completed)
    data = data if isinstance(data, dict) else {}

    def known(ids):
        """The completed characters of a saved list that were not used yet."""
        out = []
        for c in ids if isinstance(ids, list) else []:
            if isinstance(c, str) and c in left:
                left.discard(c)
                out.append(c)
        return out
    saved = data.get("saved")
    check["saved"] = [g for g in map(known, saved if isinstance(saved, list) else []) if g]
    check["risk"] = known(data.get("risk"))
    check["risk"] += sorted(left)
    for key in ("placed", "reached", "lost"):
        n = data.get(key)
        check[key] = n if isinstance(n, int) and not isinstance(n, bool) and n > 0 else 0
    return check


def swap_in_check(check, old, new):
    """Puts character new where old was in the checkpoints; None (or a new one that is in them
    already) removes old. A checkpoint without characters disappears."""
    groups = check["saved"] + [check["risk"]]
    if any(new in g for g in groups):
        new = None
    for g in groups:
        if old in g:
            g[g.index(old)] = new
            if new is None:
                g.remove(None)
    check["saved"] = [g for g in check["saved"] if g]


def progress_of(lst, mode):
    """The progress of a list (its dict, see new_list_data) in the gamemode with this key.
    Made when the gamemode is played on the list for the first time."""
    if mode not in lst["progress"]:
        lst["progress"][mode] = new_progress()
    return lst["progress"][mode]


HISTORY_MAX = 1000    # each list keeps this many finished runs (the oldest are dropped)


def safe_name(name):
    r"""A name as Windows allows it in a file name: without \ / : * ? " < > |, without a dot
    or space at the end, and at most 60 characters long."""
    return re.sub(r'[\\/:*?"<>|\x00-\x1f]', "", str(name)).strip()[:60].rstrip(". ")


def id_name(ident, name):
    """"<name> (<id>)", e.g. "All Characters (main)" or "Killers (k3fa9c2)": how every file and
    folder of something with a permanent id is named, so people can read the folder.

    The id in brackets keeps two things with the same name apart and stays the same when
    the name changes (the caller then removes or renames the one with the old name)."""
    safe_id = re.sub(r"[^A-Za-z0-9_-]", "_", str(ident))
    name = safe_name(name)
    return f"{name} ({safe_id})" if name else f"({safe_id})"


def id_file_path(folder, ident, name):
    """The .json file in folder for something with a permanent id: "<name> (<id>).json" (see
    id_name). Used for the Statistics (history.py), the list files (state.py), the location
    files (locations.py) and the character files (characters.py)."""
    return os.path.join(folder, id_name(ident, name) + ".json")


def id_folders(folder):
    """The subfolders of folder named by id_name, as {id: path}. Used for the characters
    folder (a subfolder per resource location) and a gamemode's saves folder (one per list)."""
    found = {}
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return found                              # no such folder yet
    for n in names:
        m = re.search(r"\(([A-Za-z0-9_-]+)\)$", n)
        if m and os.path.isdir(os.path.join(folder, n)):
            found.setdefault(m.group(1), os.path.join(folder, n))
    return found


def id_folder(base, ident, name):
    """The subfolder of base for something with a permanent id (id_name), made when needed.
    When the thing got a new name, its folder is renamed. If Windows refuses that (e.g. it is
    open in another program), the old name simply stays until the next try."""
    path = os.path.join(base, id_name(ident, name))
    if os.path.isdir(path):                       # nearly always: nothing to rename or make
        return path
    now = id_folders(base).get(ident)
    if now and now != path:
        try:
            os.rename(now, path)
        except OSError:
            return now
    os.makedirs(path, exist_ok=True)
    return path


def id_files(folder, ident=None):
    """The files in folder made by id_file_path: all of them, or only those of one id.

    Lists the folder itself instead of using glob patterns: a folder path with [ ] in it
    (e.g. a Windows user called "Max [Gaming]") would otherwise be read as a pattern and
    match nothing - and every saved id would seem lost.
    """
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return []                                 # no such folder yet
    end = ".json" if ident is None else f"({re.sub(r'[^A-Za-z0-9_-]', '_', str(ident))}).json"
    return [os.path.join(folder, n) for n in names if n.endswith(end)]


def newest_id_files(folder):
    """Like id_files, but only one file per id: the newest. When renaming a file was interrupted
    there can be two of them; the older ones come last, in a second list: (files, older ones)."""
    def when(path):
        """When the file was written; 0 when Windows does not say."""
        try:
            return os.path.getmtime(path)
        except OSError:
            return 0
    files, older = {}, []
    for path in sorted(id_files(folder), key=when, reverse=True):
        if id_of_file(path) in files:
            older.append(path)
        else:
            files[id_of_file(path)] = path
    return sorted(files.values()), older


def id_of_file(path):
    """The id in a file name made by id_file_path ("Killers (k3fa9c2).json" -> "k3fa9c2")."""
    m = re.search(r"\(([A-Za-z0-9_-]+)\)\.json$", os.path.basename(path))
    return m.group(1) if m else None


def move_old_data():
    """Moves saved files of an older format out of the way, so the app starts clean.

    Called by load_state (state.py) when state.json has no STATE_FORMAT number or another
    one. The app was still in development when the ids came, so old files are not
    converted: state.json, its .bak copy, "Before restore.json", the history, the list
    files, the save files, sound.json, the location files and the character files are moved
    into the folder "old data"
    (with the time in the name, so two moves never collide). Nothing is deleted. The logs folder and custom_icon.png stay.
    Returns the folder they went to, or None when nothing was moved.
    """
    names = [os.path.basename(p) for p in (STATE_FILE, BACKUP_STATE, BEFORE_RESTORE,
                                            STATS_DIR, CHARS_DIR, LISTS_DIR, LOCATIONS_DIR,
                                            SAVES_DIR, SOUND_FILE)]
    names += ["history.json", "history"]       # the Statistics' names in earlier versions
    target = os.path.join(OLD_DATA_DIR, time.strftime("%Y-%m-%d %H-%M-%S"))
    moved = False
    for name in names:
        src = os.path.join(APP_DIR, name)
        if os.path.exists(src):
            try:
                os.makedirs(target, exist_ok=True)
                shutil.move(src, os.path.join(target, name))
                moved = True
            except OSError as err:
                log_error(f"Moving {name} to the old data folder failed", err)
    return target if moved else None


def move_renamed_folders():
    """Moves files whose place was renamed in version 0.1.2, once and quietly: the folder
    "history" becomes "statistics" (STATS_DIR) and errors.log moves into "logs" (LOG_FILE).

    Called by load_state (state.py) before anything is read. A file that already exists in
    the new place is kept (the old one is then removed for the Statistics; an old log is
    added to the end of the new one). The old "history" folder is removed when it is empty.
    Problems are logged, never raised: at worst the old files simply stay where they were.
    """
    old_stats = os.path.join(APP_DIR, "history")
    if os.path.isdir(old_stats):
        try:
            os.makedirs(STATS_DIR, exist_ok=True)
            for name in os.listdir(old_stats):
                src, dst = os.path.join(old_stats, name), os.path.join(STATS_DIR, name)
                if os.path.exists(dst):
                    os.remove(src)               # the newer file in the new folder wins
                else:
                    shutil.move(src, dst)
            os.rmdir(old_stats)
        except OSError as err:
            log_error("Moving the history folder to statistics failed", err)
    old_log = os.path.join(APP_DIR, "errors.log")
    if os.path.isfile(old_log):
        try:
            os.makedirs(LOGS_DIR, exist_ok=True)
            if os.path.exists(LOG_FILE):         # both exist: keep both, old entries first
                with open(old_log, "r", encoding="utf-8", errors="replace") as f:
                    old = f.read()
                with open(LOG_FILE, "r", encoding="utf-8", errors="replace") as f:
                    new = f.read()
                with open(LOG_FILE, "w", encoding="utf-8") as f:
                    f.write(old + new)
                os.remove(old_log)
            else:
                shutil.move(old_log, LOG_FILE)
        except OSError as err:
            log_error("Moving errors.log into the logs folder failed", err)


def move_into_gamemodes(mode_name):
    """Once, for data from before version 0.1.6: the save files and the Statistics had no
    gamemode. They become those of mode_name ("Roulette"): saves\\<list> goes into
    saves\\Roulette and statistics\\<list>.json into statistics\\Roulette. The save files get
    their new names too ("<list>_Roulette <date> (<run id>).json", saves.py).

    First everything that is changed is copied into "old data" (the folder's name says why), so
    the old files stay available. Called by load_state (state.py) before the files are read.
    A file that is locked is copied instead. Problems are logged, never raised; what is still
    missing in the new place is tried again at the next start.
    """
    jobs = []                                    # (old path, new path)
    for ident, src in id_folders(SAVES_DIR).items():
        jobs.append((src, os.path.join(SAVES_DIR, mode_name, os.path.basename(src))))
    for src in id_files(STATS_DIR):
        jobs.append((src, os.path.join(STATS_DIR, mode_name, os.path.basename(src))))
    jobs = [(src, dst) for src, dst in jobs if not os.path.exists(dst)]
    if not jobs:
        return
    copy = os.path.join(OLD_DATA_DIR, time.strftime("%Y-%m-%d %H-%M-%S") + " before gamemodes")
    try:
        for src in (STATE_FILE, LISTS_DIR, SAVES_DIR, STATS_DIR):
            if os.path.isdir(src):
                shutil.copytree(src, os.path.join(copy, os.path.basename(src)))
            elif os.path.isfile(src):
                os.makedirs(copy, exist_ok=True)
                shutil.copy2(src, copy)
    except OSError as err:                       # moving deletes nothing, so it may go on
        log_error("Copying the files from before the gamemodes failed", err)
    for src, dst in jobs:
        try:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            try:
                os.rename(src, dst)
            except OSError:                      # locked by another program: a copy will do
                (shutil.copytree if os.path.isdir(src) else shutil.copy2)(src, dst)
            if os.path.isdir(dst):
                list_name = re.sub(r" ?\([^()]*\)$", "", os.path.basename(dst))
                for path in id_files(dst):
                    os.rename(path, os.path.join(dst, f"{list_name}_{mode_name} "
                                                      f"{os.path.basename(path)}"))
        except OSError as err:
            log_error(f"Moving {os.path.basename(src)} into its gamemode failed", err)


def folder_title(path):
    """The last part of a path, e.g. "C:\\Games\\Killers" gives "Killers" (shown as a title).

    normpath removes a trailing slash first. For a drive root like "D:\\" the last part is
    empty, so the whole path is returned instead.
    """
    return os.path.basename(os.path.normpath(path)) or path
