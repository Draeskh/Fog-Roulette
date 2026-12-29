r"""Fog Roulette - The desktop shortcut that shows the icon chosen in Settings (Windows).

WHAT THIS FILE IS FOR
An .exe file cannot change its own icon while it runs; that takes a new build. A shortcut can
show any icon, so Settings > Appearance > App Icon can put "Fog Roulette" on the desktop with
the chosen one, and it changes along with that choice. settings.py calls:
- create(image, key): the "Create Desktop Shortcut" button.
- follow(image, key): after every change of the icon (apply_icon). It only touches a shortcut
  that create made: one whose icon lies in our own icon folder (ICONS).
- exists(): is such a shortcut on the desktop? For the text next to the button.

HOW IT WORKS
- A shortcut is a small .lnk file. Windows writes and reads it through "COM objects". ctypes can
  call these without another library: a COM object is a pointer to a table of functions, and a
  function is called by its number in that table (METHODS).
- Windows remembers a picture for every icon file and does not notice a changed one. So every
  icon has a file of its own in ICONS, and the shortcut is pointed at another file. The files are
  kept, because a copy of the shortcut (e.g. one pinned to the taskbar) may still use them.

There is no window code here. On other systems create raises an error and the rest does nothing.
"""
import hashlib
import os
import sys

from .config import APP_DIR
from .graphics import ICON_SIZES

ICONS = os.path.join(APP_DIR, "shortcut icons")
NAME = "Fog Roulette.lnk"
# The numbers of the functions used (the order is fixed by Windows). The first two belong to every
# COM object, the ones from set_description on to IShellLinkW, load and save to IPersistFile.
METHODS = {"query": 0, "release": 2, "set_description": 7, "set_folder": 9, "set_arguments": 11,
           "get_icon": 16, "set_icon": 17, "set_path": 20, "load": 5, "save": 6}
SHELL_LINK = "{00021401-0000-0000-C000-000000000046}"          # the ids Windows knows them by
I_SHELL_LINK = "{000214F9-0000-0000-C000-000000000046}"
I_PERSIST_FILE = "{0000010B-0000-0000-C000-000000000046}"


def desktop_folder():
    """The desktop folder of this user (it can lie in OneDrive, so Windows is asked)."""
    if os.environ.get("CP_DESKTOP_DIR"):                       # the tests
        return os.environ["CP_DESKTOP_DIR"]
    from ctypes import create_unicode_buffer, windll
    path = create_unicode_buffer(260)
    windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, path)     # CSIDL_DESKTOPDIRECTORY
    if not path.value:
        raise OSError("Windows did not say where the desktop folder is.")
    return path.value


def target():
    """What the shortcut starts: (program, arguments, folder). The .exe, or while the app runs as
    a script pythonw.exe (Python without a console window) with fog_roulette.py."""
    if getattr(sys, "frozen", False):
        return sys.executable, "", os.path.dirname(sys.executable)
    folder = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    windowless = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    return (windowless if os.path.exists(windowless) else sys.executable,
            f'"{os.path.join(folder, "fog_roulette.py")}"', folder)


def icon_file(image, key):
    """Writes the icon into ICONS and returns the path. image: the 256 x 256 picture; key: its
    name (icon_choice). Your own image gets another name whenever the picture is another one."""
    if key == "custom":
        key += "-" + hashlib.md5(image.tobytes()).hexdigest()[:8]
    path = os.path.join(ICONS, key + ".ico")
    os.makedirs(ICONS, exist_ok=True)
    image.save(path, format="ICO", sizes=ICON_SIZES)
    return path


class Link:
    """One .lnk file, opened through Windows. Use it as: with Link() as link: ...

    Every call raises an OSError when Windows refuses it.
    """

    def __enter__(self):
        """Makes an empty shortcut (IShellLinkW) and its part for loading and saving."""
        import ctypes
        self.ct = ctypes
        self.ole = ctypes.OleDLL("ole32")                  # OleDLL: errors become an OSError
        self.link = self.file = None
        # COM has to be started in this thread. tkinter usually did that already; then this only
        # counts one up, and CoUninitialize in __exit__ one down.
        self.started = ctypes.WinDLL("ole32").CoInitialize(None) >= 0
        try:
            link = ctypes.c_void_p()
            # 1 = CLSCTX_INPROC_SERVER: the object lives in this program
            self.ole.CoCreateInstance(self.guid(SHELL_LINK), None, 1, self.guid(I_SHELL_LINK),
                                      ctypes.byref(link))
            self.link = link
            file = ctypes.c_void_p()
            self.call(link, "query", self.guid(I_PERSIST_FILE), ctypes.byref(file))
            self.file = file
        except Exception:
            self.__exit__()
            raise
        return self

    def __exit__(self, *_error):
        """Gives both parts back to Windows."""
        for part in (self.file, self.link):
            if part:
                self.ct.WINFUNCTYPE(self.ct.c_ulong)(METHODS["release"], "release")(part)
        self.file = self.link = None
        if self.started:
            self.ct.WinDLL("ole32").CoUninitialize()

    def guid(self, text):
        """An id in the form Windows wants: 16 bytes."""
        data = self.ct.create_string_buffer(16)
        self.ole.CLSIDFromString(self.ct.c_wchar_p(text), data)
        return data

    def call(self, part, method, *args):
        """Calls a function of self.link or self.file. Text and numbers are passed as they are."""
        ct = self.ct
        args = [ct.c_wchar_p(a) if isinstance(a, str) else ct.c_int(a) if isinstance(a, int) else a
                for a in args]
        kinds = [type(a) if isinstance(a, (ct.c_wchar_p, ct.c_int)) else ct.c_void_p for a in args]
        # HRESULT: the result type of COM; ctypes turns an error into an OSError
        ct.WINFUNCTYPE(ct.HRESULT, *kinds)(METHODS[method], method)(part, *args)

    def load(self, path):
        """Reads an existing .lnk file."""
        self.call(self.file, "load", path, 0)

    def save(self, path):
        """Writes the .lnk file and tells the desktop to draw it again."""
        self.call(self.file, "save", path, 1)
        # 0x2000 = SHCNE_UPDATEITEM, 5 = SHCNF_PATHW: "this file has changed"
        self.ct.windll.shell32.SHChangeNotify(0x2000, 5, self.ct.c_wchar_p(path), None)

    def icon(self):
        """The path of the icon file the shortcut shows ("" for none)."""
        text, number = self.ct.create_unicode_buffer(1024), self.ct.c_int()
        self.call(self.link, "get_icon", text, 1024, self.ct.byref(number))
        return text.value


def ours(link):
    """Was this loaded shortcut made by create? Its icon lies in ICONS then."""
    folder = os.path.dirname(link.icon())
    return os.path.normcase(folder) == os.path.normcase(ICONS)


def exists():
    """True while a shortcut made by create is on the desktop."""
    if sys.platform != "win32":
        return False
    try:
        path = os.path.join(desktop_folder(), NAME)
        if not os.path.exists(path):
            return False
        with Link() as link:
            link.load(path)
            return ours(link)
    except Exception:
        return False


def create(image, key):
    """Puts the shortcut on the desktop (or replaces the one of that name). Returns its path;
    raises an error when that is not possible."""
    if sys.platform != "win32":
        raise OSError("Desktop shortcuts can only be made on Windows.")
    path = os.path.join(desktop_folder(), NAME)
    program, arguments, folder = target()
    with Link() as link:
        link.call(link.link, "set_path", program)
        link.call(link.link, "set_arguments", arguments)
        link.call(link.link, "set_folder", folder)
        link.call(link.link, "set_description", "Fog Roulette")
        link.call(link.link, "set_icon", icon_file(image, key), 0)
        link.save(path)
    return path


def follow(image, key):
    """Gives our shortcut on the desktop, if there is one, this icon. Returns True when it was
    changed. Raises an error when Windows refuses it."""
    if sys.platform != "win32":
        return False
    path = os.path.join(desktop_folder(), NAME)
    if not os.path.exists(path):
        return False
    with Link() as link:
        link.load(path)
        if not ours(link):
            return False
        icon = icon_file(image, key)
        if os.path.normcase(link.icon()) == os.path.normcase(icon):
            return False
        link.call(link.link, "set_icon", icon, 0)
        link.save(path)
    return True
