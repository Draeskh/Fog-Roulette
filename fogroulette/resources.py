"""Fog Roulette - The resource file (fog_roulette.json) and the resource types.

WHAT THIS FILE IS FOR
Every resource location (a folder or zip with images) needs a small JSON file that is read before
anything else. It says that the location is meant for Fog Roulette and what is in it. Without it, or
when it says no, none of the images are looked at.

THE FILE
It is called fog_roulette.json and lies directly in the folder; in a zip at the top, or in the one
folder everything is in. The least it needs:
    {"fog_roulette_resource": true, "type": "characters"}
Everything it can have:
    fog_roulette_resource  true: read this location. Anything else: leave it alone.
    format                 the version of this layout (FORMAT). Left out means 1. It only goes up when
                           the entries here change, so an older app can say that it is too old.
    type                   what the images are: "characters", "perks", "equipment", "addons" or a
                           type of your own (TYPES). Upper and lower case, spaces and dashes make no
                           difference, and the name of one works as well ("Add-On").
    contents               instead of type, for several types: [{"type": ..., "folder": ...}, ...].
                           folder is a subfolder of the location; left out: the location itself.
                           With "character": "The Trapper" as well, what is in it belongs to that
                           character (assign.py).
    name                   the name shown in the app instead of that of the folder or zip.
    game, version, author, description     only shown in Settings.
Unknown entries are ignored, and kept when the app changes the file.

THE RESOURCE TYPES
STANDARD are always there. More can be made in Settings > Resources > Custom Resource Types; they are
saved in state.json ("resource_types") and set at every start (set_custom_types). TYPES, TYPE_KEYS,
TYPE_NAMES and TYPE_ONE, and ALL_LISTS in config.py, then hold both kinds. They are changed in place, so
every module that imported them sees the change. A type is known by its key, which never changes; it
is made from the name, so the same name always gives the same key, on every computer.

There is no window code here (that is resource_window.py) and nothing about saved data.
"""
import hashlib
import json
import os
import shutil
import zipfile

from .config import ALL_LISTS, MAIN_LIST

RESOURCE_FILE = "fog_roulette.json"
FORMAT = 1                   # the newest layout this app can read
MAX_BYTES = 1_000_000        # a bigger file is no resource file
# The resource types: (key in files, name of many, name of one), in the order shown everywhere.
STANDARD = [("characters", "Characters", "Character"), ("perks", "Perks", "Perk"),
            ("equipment", "Equipment", "Equipment"), ("addons", "Add-Ons", "Add-On")]
MAX_CUSTOM = 8               # so many types of your own
MAX_NAME = 18                # the longest name of a type
TYPES = list(STANDARD)       # with your own types after them (set_custom_types)
TYPE_KEYS = [key for key, _many, _one in TYPES]
TYPE_NAMES = {key: many for key, many, _one in TYPES}        # e.g. the tag of a list
TYPE_ONE = {key: one for key, _many, one in TYPES}           # e.g. the tag of a card
# The optional texts: (key, label, longest text). The name is as long as a list's name can be.
EXTRAS = [("name", "Name", 40), ("game", "Game", 60), ("version", "Version", 20),
          ("author", "Author", 60), ("description", "Description", 200)]


def plain(text):
    """A name with only its letters and digits, in lower case, to compare names: "Add-Ons" -> "addons"."""
    return "".join(c for c in text.casefold() if c.isalnum())


def find_type(text):
    """The key of the type with this key or name (see plain), or None."""
    low = plain(text) if isinstance(text, str) else ""
    return next((key for key, *names in TYPES if low and low in map(plain, (key, *names))), None)


def make_key(name):
    """The key of a new type: "Side Objectives" -> "side-objectives"."""
    return "-".join(w for w in "".join(c if c.isalnum() else " " for c in name.casefold()).split())


def all_list_id(key):
    """The id of the list with everything of a type ("All Maps")."""
    return next((lid for lid, (kind, _name) in ALL_LISTS.items() if kind == key),
                "type-" + hashlib.md5(key.encode("utf-8")).hexdigest()[:8])


def type_problem(many, one, key=None):
    """What is wrong with the names of a type, or "". key: the type that is being renamed."""
    for name in (many, one):
        if not plain(name):
            return "Please enter a name with letters or digits."
        if len(name) > MAX_NAME:
            return f"Please use at most {MAX_NAME} characters."
        other = find_type(name)
        if other not in (None, key):
            return f"There is already a type called {TYPE_NAMES[other]}."
    return ""


def custom_types():
    """Your own types as plain data for state.json."""
    return [{"key": key, "many": many, "one": one} for key, many, one in TYPES[len(STANDARD):]]


def set_custom_types(saved):
    """Makes these (custom_types) your own types, instead of the ones there were. Entries that can't
    be right are left out. The lists (app.lists) are up to the caller."""
    TYPES[:] = STANDARD
    for lid in [lid for lid, (kind, _name) in ALL_LISTS.items() if kind not in {t[0] for t in STANDARD}]:
        del ALL_LISTS[lid]

    def publish():
        """Brings the other tables in line with TYPES."""
        TYPE_KEYS[:] = [t[0] for t in TYPES]
        for table, i in ((TYPE_NAMES, 1), (TYPE_ONE, 2)):
            table.clear()
            table.update({t[0]: t[i] for t in TYPES})
    publish()
    for entry in saved if isinstance(saved, list) else ():
        names = [entry.get(k) for k in ("key", "many", "one")] if isinstance(entry, dict) else [None]
        if not all(isinstance(n, str) for n in names) or len(TYPES) >= len(STANDARD) + MAX_CUSTOM:
            continue
        key, many, one = names
        if key != make_key(key) or find_type(key) or type_problem(many, one):
            continue
        ALL_LISTS[all_list_id(key)] = (key, f"All {many}")
        TYPES.append((key, many, one))
        publish()


def place_all_list(order, lid):
    """Puts the id of an All list (not All Characters) into a list of ids: behind the All list that
    comes before it in ALL_LISTS."""
    before = list(ALL_LISTS)[:list(ALL_LISTS).index(lid)]
    order.insert(max(order.index(x) for x in before if x in order) + 1 if MAIN_LIST in order else 0, lid)


def count_text(counts):
    """{"characters": 3, "perks": 1} -> "3 characters, 1 perk". Types that are not in it are left out."""
    return ", ".join(f"{counts[k]} {(TYPE_ONE if counts[k] == 1 else TYPE_NAMES)[k].lower()}"
                     for k in TYPE_KEYS if k in counts)


class ResourceInfo:
    """What the resource file of one location says.

    state: "ok"; "none" (there is no file); "off" (it says this is no resource); "bad" (it cannot be
    used). Only with "ok" the location is read. error: the reason as a short text, "" for "ok".
    contents: [(type, folder)], folder with "/" between its parts, "" for the location itself.
    extras: {key: text} of the EXTRAS it has. base: the folder inside a zip the file lies in ("" for
    the top). data: the file as it is, for changing it. notes: things to tell the user.
    unknown: the types it names that this app does not know. owners: {(type, folder): name of the
    character} for the parts that belong to one.
    """

    def __init__(self, state="ok", error=""):
        """An empty one; read_folder and read_zip fill it."""
        self.state, self.error = state, error
        self.contents, self.extras, self.base, self.data, self.notes = [], {}, "", {}, []
        self.unknown, self.owners = [], {}

    @property
    def types(self):
        """The resource types it names, each once, in the order of TYPES."""
        return [k for k in TYPE_KEYS if any(k == t for t, _folder in self.contents)]


def clean_folder(text):
    """A folder from the file in one spelling ("perks/survivor"), or None when it is not one inside
    the location ("..", a drive letter, not a text)."""
    if not isinstance(text, str):
        return None
    if text.startswith(("/", "\\")):
        return None
    parts = [p.strip() for p in text.replace("\\", "/").split("/")]
    parts = [p for p in parts if p not in ("", ".")]
    return None if any(p == ".." or ":" in p for p in parts) else "/".join(parts)


def check(raw):
    """Checks the bytes of a resource file and returns a ResourceInfo."""
    if len(raw) > MAX_BYTES:
        return ResourceInfo("bad", "Its resource file is too big")
    try:
        data = json.loads(raw.decode("utf-8-sig"))      # -sig: Windows editors may put a mark in front
    except json.JSONDecodeError as err:
        return ResourceInfo("bad", f"Its resource file has a mistake in line {err.lineno}")
    except (UnicodeDecodeError, RecursionError):
        return ResourceInfo("bad", "Its resource file could not be read")
    if not isinstance(data, dict):
        return ResourceInfo("bad", "Its resource file has to begin with { and end with }")
    info = ResourceInfo()
    info.data = data
    for key, _label, longest in EXTRAS:
        value = data.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            value = str(value)                          # "version": 1.0 without quotation marks
        if isinstance(value, str) and value.strip():
            info.extras[key] = " ".join(value.split())[:longest].strip()
    if data.get("fog_roulette_resource") is not True:
        info.state, info.error = "off", "Not read: its resource file says it is no Fog Roulette resource"
        return info
    layout = data.get("format", 1)
    if isinstance(layout, (int, float)) and layout > FORMAT:
        info.state, info.error = "bad", "Its resource file needs a newer version of Fog Roulette"
        return info
    parts = data.get("contents")
    if not isinstance(parts, list):
        parts = [{"type": data.get("type"), "folder": ""}]
    for part in parts:
        part = part if isinstance(part, dict) else {"type": part}
        kind, folder = part.get("type"), clean_folder(part.get("folder") or "")
        low = find_type(kind)
        if low is None:
            info.unknown.append(str(kind)[:30])
            if kind:
                info.notes.append(f"Unknown type \u201c{str(kind)[:30]}\u201d: add it under Custom "
                                  "Resource Types")
        elif folder is None:
            info.notes.append(f"The folder of the {TYPE_NAMES[low].lower()} is not inside this location")
        elif (low, folder) not in info.contents:
            info.contents.append((low, folder))
            owner = part.get("character")
            if isinstance(owner, str) and plain(owner) and low != "characters":
                info.owners[low, folder] = " ".join(owner.split())[:60]
    if not info.contents:
        info.state, info.error = "bad", "Its resource file names no type that is known here"
    return info


def folder_file(path):
    """The path of the resource file in a folder (whatever its upper and lower case), or None."""
    name = next((f for f in os.listdir(path) if f.lower() == RESOURCE_FILE), None)
    return os.path.join(path, name) if name and os.path.isfile(os.path.join(path, name)) else None


def read_folder(path):
    """The ResourceInfo of a folder. Raises OSError when it cannot be read."""
    file = folder_file(path)
    if file is None:
        return ResourceInfo("none", "No Resource File")
    with open(file, "rb") as f:
        return check(f.read(MAX_BYTES + 1))


def zip_names(zf):
    """[(member, its path in parts)] of the files in a zip, without the clutter of macOS."""
    out = []
    for member in zf.namelist():
        parts = member.replace("\\", "/").split("/")
        if parts[-1] and "__MACOSX" not in parts and not parts[-1].startswith("._"):
            out.append((member, parts))
    return out


def common_folder(zf):
    """The one folder everything in the zip is in ("" when there is none)."""
    tops = {parts[0] if len(parts) > 1 else "" for _member, parts in zip_names(zf)}
    return tops.pop() if len(tops) == 1 else ""


def zip_member(zf):
    """(member, folder) of the resource file in a zip, or None: at the top, or in the one folder
    everything is in."""
    found = {"/".join(parts[:-1]): member for member, parts in zip_names(zf)
             if parts[-1].lower() == RESOURCE_FILE and len(parts) <= 2}
    for folder in ("", common_folder(zf)):
        if folder in found:
            return found[folder], folder
    return None


def read_zip(zf):
    """The ResourceInfo of an open zipfile.ZipFile."""
    place = zip_member(zf)
    if place is None:
        return ResourceInfo("none", "No Resource File")
    if zf.getinfo(place[0]).file_size > MAX_BYTES:
        return ResourceInfo("bad", "Its resource file is too big")
    info = check(zf.read(place[0]))
    info.base = place[1]
    return info


def subfolders(path, info):
    """The subfolders of a location that can belong to a character: [(type, folder, number of
    images)], sorted. These are the ones with images inside a folder of a type other than characters,
    and those that belong to one already. info: the location's ResourceInfo."""
    counts = {}

    def count(parts):
        """An image in this folder (a list of names). One in "alternates" counts for nothing."""
        if parts and not any(p.lower() == "alternates" for p in parts):
            counts["/".join(parts)] = counts.get("/".join(parts), 0) + 1
    endings = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp")
    if os.path.isdir(path):
        for top, _dirs, files in os.walk(path):
            parts = [p for p in os.path.relpath(top, path).split(os.sep) if p != "."]
            for f in files:
                if f.lower().endswith(endings):
                    count(parts)
    else:
        with zipfile.ZipFile(path) as zf:
            base = [p for p in info.base.split("/") if p]
            for _member, parts in zip_names(zf):
                if parts[:len(base)] == base and parts[-1].lower().endswith(endings):
                    count(parts[len(base):-1])
    owned = {folder.lower(): (kind, folder) for kind, folder in info.owners}
    out = []
    for folder, n in counts.items():
        if folder.lower() in owned:
            out.append((*owned.pop(folder.lower()), n))
            continue
        # The innermost folder of a type that it lies in decides the type.
        around = [(len(f), kind) for kind, f in info.contents if (kind, f) not in info.owners
                  and f.lower() != folder.lower() and (not f or folder.lower().startswith(f.lower() + "/"))]
        exact = any(f.lower() == folder.lower() for _kind, f in info.contents)
        if around and not exact and max(around)[1] != "characters":
            out.append((max(around)[1], folder, n))
    out += [(kind, folder, 0) for kind, folder in owned.values()]      # empty now, or gone
    return sorted(out, key=lambda x: (TYPE_KEYS.index(x[0]), x[1].lower()))


# ---------- Writing it ----------
def make_data(old, types, extras, owners=None):
    """The contents of a new or changed resource file.

    old: what was in it ({} for a new one); entries this app does not know stay. types: {type:
    folder}. extras: {key: text}. owners: {(type, folder): character}; None keeps those of old, for
    the types that are still there.
    """
    if owners is None:
        owners = check(json.dumps(dict(old, fog_roulette_resource=True, format=FORMAT)).encode()).owners
    owners = {(k, f): name for (k, f), name in owners.items() if k in types}
    known = {"fog_roulette_resource", "format", "type", "contents"} | {k for k, _l, _n in EXTRAS}
    data = {"fog_roulette_resource": True, "format": FORMAT}
    several = isinstance(old.get("contents"), list) and len(old["contents"]) > len(types)
    if len(types) == 1 and not next(iter(types.values())) and not owners and not (several and any(
            isinstance(p, dict) and isinstance(p.get("type"), str) and not find_type(p["type"])
            for p in old["contents"])):
        data["type"] = next(iter(types))
    else:
        data["contents"] = [{"type": k, "folder": types[k]} for k in TYPE_KEYS if k in types]
        data["contents"] += [{"type": k, "folder": f, "character": name} for (k, f), name in owners.items()]
        # Parts with a type that is not known here stay in the file.
        data["contents"] += [p for p in old.get("contents") or [] if isinstance(p, dict)
                             and isinstance(p.get("type"), str) and not find_type(p["type"])]
    data.update({k: extras[k] for k, _l, _n in EXTRAS if extras.get(k)})
    data.update({k: v for k, v in old.items() if k not in known})
    return data


def with_owners(info, owners):
    """The contents of a location's resource file with other characters for its subfolders. owners:
    {(type, folder): character}. Everything else in the file stays."""
    data = {k: v for k, v in info.data.items() if k not in ("type", "contents")}
    plain_parts = [p for p in info.contents if p not in info.owners and p not in owners]
    # The last folder of a type must not go only because its character did.
    plain_parts += [p for p in info.owners if p not in owners
                    and p[0] not in {k for k, _f in plain_parts} | {k for k, _f in owners}]
    if not owners and len(plain_parts) == 1 and not plain_parts[0][1] and not info.unknown:
        data["type"] = plain_parts[0][0]
        return data
    data["contents"] = ([{"type": k, "folder": f} for k, f in plain_parts]
                        + [{"type": k, "folder": f, "character": name} for (k, f), name in owners.items()]
                        + [p for p in info.data.get("contents") or [] if isinstance(p, dict)
                           and isinstance(p.get("type"), str) and not find_type(p["type"])])
    return data


def write(path, data):
    """Writes the resource file into a folder or zip (path). Raises an error when that fails; then
    everything is as before.

    A zip is never changed in place: a copy with the new file is made next to it, checked, and takes
    its place at the end. Subfolders that do not exist yet are made (in a folder, not in a zip).
    """
    raw = (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    if os.path.isdir(path):
        file = folder_file(path) or os.path.join(path, RESOURCE_FILE)
        with open(file + ".tmp", "wb") as f:
            f.write(raw)
        os.replace(file + ".tmp", file)
        for part in data.get("contents", []):
            folder = clean_folder(part.get("folder") or "")
            if folder:
                os.makedirs(os.path.join(path, *folder.split("/")), exist_ok=True)
        return
    copy = path + ".tmp"
    try:
        with zipfile.ZipFile(path) as zf:
            place = zip_member(zf)
            base = place[1] if place else common_folder(zf)
            member = place[0] if place else (f"{base}/" if base else "") + RESOURCE_FILE
            if place:                                   # without the old one
                with zipfile.ZipFile(copy, "w") as new:
                    for item in zf.infolist():
                        if item.filename != member:
                            new.writestr(item, zf.read(item))
            else:
                shutil.copyfile(path, copy)
            count = len(zf.infolist()) + (0 if place else 1)
        with zipfile.ZipFile(copy, "a") as new:
            new.writestr(member, raw, zipfile.ZIP_DEFLATED)
        with zipfile.ZipFile(copy) as new:              # really readable, and nothing is missing?
            if len(new.infolist()) != count or new.read(member) != raw:
                raise OSError("The new zip file is not complete.")
        os.replace(copy, path)
    finally:
        if os.path.exists(copy):
            os.remove(copy)
