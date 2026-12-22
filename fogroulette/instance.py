"""Fog Roulette - Only one copy of the app at a time; a second start brings the first forward.

Starting the .exe twice would give two windows that both save into the same state.json, so
the one closed last would silently overwrite the other's progress. This file prevents that.

How it works (one SingleInstance object, used by main() in fog_roulette.py):
1. acquire(): the first copy takes a "lock" that only one program can hold at a time and
   returns True. A second copy finds the lock taken and gets False.
2. signal_other(): the second copy then leaves a "please show yourself" message for the
   first copy and quits right away (it never builds a window).
3. check_signal(): the first copy looks for that message a few times per second (window.py,
   watch_instance) and, when it finds one, brings its window to the front.
4. release(): gives the lock back when the app closes or restarts itself.

Two ways to do this, chosen automatically:
- Windows: a named mutex (the lock) and a named event (the message). Both are kernel objects
  that Windows removes by itself when the program ends, even after a crash, so a stale lock
  can never block the next start. "Local\\" in the name means "for this Windows user session".
- Other systems (only used by the tests on Linux): a lock file in the app data folder, held
  with fcntl.flock (also freed automatically when the program ends), and a small
  "show.request" file as the message.

This module only uses the standard library and config.py; it has no window code, so it can
run before tkinter starts. Every call is wrapped so a problem here never stops the app: in the
worst case two copies can run, as before this file existed.
"""
import hashlib
import os
import sys

from .config import APP_DIR


class SingleInstance:
    """The lock that makes sure only one Fog Roulette runs (see the module description)."""

    MUTEX = "Local\\FogRoulette.SingleInstance"     # the lock (Windows)
    EVENT = "Local\\FogRoulette.ShowWindow"         # the "show yourself" message (Windows)

    def __init__(self, folder=None):
        """folder: where the lock and message files go on other systems (default: APP_DIR,
        the app's data folder; the tests pass their own temporary folder)."""
        self.folder = folder or APP_DIR
        if folder:
            # Another folder (the tests) gets its own Windows names too, so the tests never
            # collide with a Fog Roulette that is open at the same time.
            tag = "." + hashlib.md5(os.path.abspath(folder).encode("utf-8")).hexdigest()[:10]
            self.MUTEX, self.EVENT = self.MUTEX + tag, self.EVENT + tag
        self.held = False          # True while this program holds the lock
        self._mutex = None         # Windows handle of the mutex
        self._event = None         # Windows handle of the event
        self._lock_file = None     # the open lock file (other systems)

    # ---- paths for the file-based version ----
    @property
    def lock_path(self):
        """The lock file used outside Windows."""
        return os.path.join(self.folder, "instance.lock")

    @property
    def request_path(self):
        """The "please show yourself" file used outside Windows."""
        return os.path.join(self.folder, "show.request")

    def acquire(self):
        """Tries to become the one running copy. Returns True if this is the first copy
        (or if the check itself failed - then the app simply starts as usual), False if
        another copy already runs."""
        try:
            if sys.platform == "win32":
                return self._acquire_windows()
            return self._acquire_file()
        except Exception:
            return True                # never block the start because of this check

    def _acquire_windows(self):
        """Windows version of acquire: named mutex + named event (see the module text)."""
        import ctypes
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateMutexW.restype = ctypes.c_void_p
        k.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
        k.CreateEventW.restype = ctypes.c_void_p
        k.CreateEventW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_wchar_p]
        handle = k.CreateMutexW(None, False, self.MUTEX)
        err = ctypes.get_last_error()
        # 183 = ERROR_ALREADY_EXISTS: the mutex was made by another copy that still runs.
        # 5 = ERROR_ACCESS_DENIED: it exists too, but belongs to a copy started with other
        # rights (e.g. "Run as administrator"); then no handle comes back at all.
        if err in (183, 5):
            if handle:
                k.CloseHandle(ctypes.c_void_p(handle))
            return False
        self._mutex = handle
        # The event: manual reset off (0), starts "not set" (0). SetEvent from a second copy
        # sets it; WaitForSingleObject in check_signal sees that and resets it again.
        self._event = k.CreateEventW(None, 0, 0, self.EVENT)
        self.held = True
        return True

    def _acquire_file(self):
        """Other systems: holds an exclusive lock on instance.lock (see the module text)."""
        import fcntl
        os.makedirs(self.folder, exist_ok=True)
        f = open(self.lock_path, "a")
        try:
            # LOCK_EX = exclusive, LOCK_NB = fail at once instead of waiting.
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            f.close()
            return False
        self._lock_file = f
        # A message left over from an earlier run is not meant for this run.
        try:
            os.remove(self.request_path)
        except OSError:
            pass
        self.held = True
        return True

    def signal_other(self):
        """Asks the copy that holds the lock to bring its window to the front.
        Returns True if the message was delivered."""
        try:
            if sys.platform == "win32":
                import ctypes
                k = ctypes.WinDLL("kernel32", use_last_error=True)
                k.OpenEventW.restype = ctypes.c_void_p
                k.OpenEventW.argtypes = [ctypes.c_uint, ctypes.c_int, ctypes.c_wchar_p]
                # 0x0002 = EVENT_MODIFY_STATE: the right to set the event, nothing more.
                handle = k.OpenEventW(0x0002, False, self.EVENT)
                if not handle:
                    return False
                # This copy was just started by the user, so Windows lets it hand the right
                # to come to the front on to the other copy (-1 = ASFW_ANY: any program).
                try:
                    ctypes.windll.user32.AllowSetForegroundWindow(-1)
                except Exception:
                    pass
                k.SetEvent(ctypes.c_void_p(handle))
                k.CloseHandle(ctypes.c_void_p(handle))
                return True
            os.makedirs(self.folder, exist_ok=True)
            with open(self.request_path, "w", encoding="utf-8") as f:
                f.write("show")
            return True
        except Exception:
            return False

    def check_signal(self):
        """True (once) when a second copy asked this one to show itself. Called by
        watch_instance in window.py every 400 ms; it never waits."""
        if not self.held:
            return False
        try:
            if sys.platform == "win32":
                import ctypes
                k = ctypes.WinDLL("kernel32", use_last_error=True)
                k.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint]
                k.WaitForSingleObject.restype = ctypes.c_uint
                # Timeout 0 = just look. 0 = WAIT_OBJECT_0: the event was set (and is now
                # reset again, because it is an auto-reset event).
                return bool(self._event) and k.WaitForSingleObject(self._event, 0) == 0
            if os.path.exists(self.request_path):
                os.remove(self.request_path)
                return True
        except Exception:
            pass
        return False

    def release(self):
        """Gives the lock back (on close, and before the app restarts itself). Safe to call
        more than once."""
        try:
            if sys.platform == "win32":
                import ctypes
                k = ctypes.WinDLL("kernel32", use_last_error=True)
                for handle in (self._event, self._mutex):
                    if handle:
                        k.CloseHandle(ctypes.c_void_p(handle))
            elif self._lock_file is not None:
                import fcntl
                fcntl.flock(self._lock_file, fcntl.LOCK_UN)
                self._lock_file.close()
        except Exception:
            pass
        self._mutex = self._event = self._lock_file = None
        self.held = False
