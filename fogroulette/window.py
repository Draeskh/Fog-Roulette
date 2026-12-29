"""Fog Roulette - The window: size, position, maximize and the borderless frame.

What this file is responsible for
    Everything about the main window as a window on the Windows desktop:
    * size presets (1280 x 720, Full HD, ..., "maximized") from the Settings window,
    * remembering the size and position between runs and putting the window back there,
    * maximizing on the monitor the window is actually on (with several monitors),
    * the borderless ("frameless") mode: the app hides the Windows frame and draws its own
      title bar, so it also has to do the jobs the frame normally does: resizing by dragging
      the edges, minimize/maximize, a taskbar button, rounded corners, a thin border,
    * the dark Windows title bar for windows that do use the normal frame.

Main parts, in the order they appear
    screen and position helpers (screen_bounds .. live_geometry), maximize (zoom, is_zoomed),
    size presets and saving (apply_preset .. set_window_size), title-bar helpers (bar_icon ..
    pick_cursor), the monitor work area (geo_numbers, work_area), minimize and Windows styling
    (minimize, update_corners, apply_frame_style, reshow), edge resizing (edge_hit ..
    on_global_release), and dialog frames, frame mode and dark title bar at the end.

How it connects
    WindowMixin is one of the mixins of FogRoulette (app.py): `self` is the main window and
    the attributes used here (frameless, maximized, normal_geometry, resize_state ...) are
    created in FogRoulette.__init__. app.py calls apply_initial_window, enable_dark_titlebar
    and apply_frame_style during start-up and binds the edge-resize handlers. The TitleBar
    widget (widgets.py) calls toggle_maximize, minimize and edge_hit. settings.py calls
    set_window_size and set_frame_mode. state.py saves what window_state() returns.

Important ideas for newcomers
    * Geometry: tkinter describes a window's size and place as a string "WxH+X+Y", for
      example "1600x900+100+50". X and Y can be negative on a monitor left of/above the main
      one. self.geometry() reads it; self.geometry("...") sets it.
    * overrideredirect(True) removes the Windows frame. Windows then also treats the window
      differently (no taskbar button, no native maximize, no iconify in Tk). That is why many
      methods here have a "frameless" branch.
    * ctypes lets Python call functions inside Windows DLLs (user32.dll for windows and
      monitors, dwmapi.dll for the look of windows). argtypes/restype tell ctypes the types
      of the arguments and the result, so 64-bit values are passed correctly. All of these
      calls are wrapped in try/except: on other systems, or on older Windows, they fail and
      the app simply goes without that feature.
    * HWND: the number ("handle") Windows uses to identify a window. In Tk, winfo_id() gives
      the handle of an inner window; the real top-level window that Windows manages (the one
      with the taskbar button and the frame) is its parent, hence GetParent(winfo_id()).
      user32() from widgets.py returns (user32 DLL, GetWindowLongPtr, SetWindowLongPtr).
    * Work area: the part of a monitor not covered by the taskbar.
"""
import os
import re
import sys
import tkinter as tk
from PIL import Image, ImageTk
from .config import WINDOW_SIZES, log_error
from .theme import BORDER, px, rgb
from .widgets import TitleBar, user32


class WindowMixin:
    """Part of the FogRoulette window class: size, position, maximize and the borderless frame.

    Never used on its own; FogRoulette (app.py) inherits from it.
    """

    def screen_bounds(self):
        """Virtual desktop rectangle (covers all monitors).

        Returns (x, y, width, height). Never smaller than the main screen. Used to check that
        a saved position is still reachable and to centre windows when the main one is hidden.
        """
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        vx, vy = self.winfo_vrootx(), self.winfo_vrooty()
        return vx, vy, max(self.winfo_vrootwidth(), sw), max(self.winfo_vrootheight(), sh)

    def preset_size(self, key):
        """Size of a preset, never larger than the desktop (taskbar and title bar need room).

        key is a preset name like "1600x900" (see WINDOW_SIZES in config.py; not "maximized").
        Returns (width, height), also never smaller than the window's minimum size.
        """
        w, h = (int(v) for v in key.split("x"))
        mw, mh = self.minsize()                 # the window cannot get smaller than this
        _, _, vw, vh = self.screen_bounds()
        # 80 px are kept free in height for the taskbar and the title bar.
        return min(max(w, mw), vw), min(max(h, mh), vh - 80)

    def place_window(self, w, h, x=None, y=None):
        """Sets the window to size w x h at (x, y), or centred on the main screen when no
        position is given or the given one would not be reachable.

        Called at start-up (saved position) and by apply_preset. Also stores the result in
        self.start_geo, because a window that is still hidden reports a wrong geometry.
        """
        vx, vy, vw, vh = self.screen_bounds()
        w, h = min(w, vw), min(h, vh - 80)
        # Use the saved position only if the window would still be reachable on screen
        # (e.g. a second monitor may have been unplugged since the last run).
        # The numbers: at least 120 px of the window must be on the desktop on the left and
        # the right; the top may stick out by at most 10 px and must be 120 px above the
        # bottom. The title bar strip (40 px high) must also touch a real monitor
        # (on_a_monitor returns None when it cannot check; that counts as fine).
        visible = (x is not None and y is not None
                   and vx - w + 120 <= x <= vx + vw - 120
                   and vy - 10 <= y <= vy + vh - 120
                   and self.on_a_monitor(x, y, w, px(40)) is not False)
        if not visible:
            sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
            # Centred on the main screen, 20 px higher than exact centre (looks more balanced).
            x, y = (sw - w) // 2, max(0, (sh - h) // 2 - 20)
        self.start_geo = (w, h, x, y)             # (a hidden window cannot be asked for its geometry)
        self.geometry(f"{w}x{h}+{x}+{y}")

    @staticmethod
    def on_a_monitor(x, y, w, h):
        """Windows: is this rectangle (e.g. the title bar) on a monitor? With monitors of
        different sizes the desktop has gaps that are inside its outline but on no screen.
        None when it cannot be checked (other systems).

        Returns True when the rectangle touches at least one monitor, else False.
        """
        try:
            from ctypes import WinDLL, byref, wintypes
            u = WinDLL("user32")
            # MonitorFromRect(rect, flags) returns the handle of the monitor that overlaps the
            # rectangle most. With flag 0 it returns NULL (0) when no monitor overlaps it.
            u.MonitorFromRect.argtypes = [wintypes.LPRECT, wintypes.DWORD]
            u.MonitorFromRect.restype = wintypes.HANDLE
            # RECT is (left, top, right, bottom), not (x, y, width, height).
            rect = wintypes.RECT(int(x), int(y), int(x + w), int(y + h))
            return bool(u.MonitorFromRect(byref(rect), 0))      # 0 = MONITOR_DEFAULTTONULL
        except Exception:
            return None

    def live_geometry(self):
        """The window geometry; a hidden window (during start-up) reports a wrong one, so the
        planned geometry is used for it.

        Returns a "WxH+X+Y" string.
        """
        try:
            hidden = self.state() == "withdrawn"
        except tk.TclError:
            hidden = False
        g = getattr(self, "start_geo", None)
        if hidden and g:
            return f"{g[0]}x{g[1]}+{g[2]}+{g[3]}"
        return self.geometry()

    def zoom(self, flag):
        """Maximizes the window (flag True) or restores its normal size (flag False).

        Called by apply_preset, toggle_maximize (title bar button or double-click), the title
        bar drag (TitleBar.on_motion) and apply_initial_window.
        * Normal Windows frame: uses Windows' own maximize. While the window is still hidden
          this is postponed (pending_zoom); finish_loading in app.py applies it.
        * Frameless: there is no native maximize, so the window is simply resized to the work
          area of its monitor, and the previous geometry is kept in normal_geometry so it can
          be restored.
        """
        if not self.frameless:
            try:
                if self.state() == "withdrawn":       # a native "zoomed" would show the window early
                    self.pending_zoom = bool(flag)
                    return
            except tk.TclError:
                pass
        if self.frameless:                       # no native maximize without a native frame
            if bool(flag) == self.maximized:
                return
            if flag:
                # Remember the current (normal) geometry first, so "restore" can go back to it.
                self.update_idletasks()
                self.normal_geometry = self.live_geometry()
                self.maximized = True
                x, y, w, h = self.work_area()
                self.geometry(f"{w}x{h}+{x}+{y}")
            else:
                self.maximized = False
                if self.normal_geometry:
                    self.geometry(self.normal_geometry)
            # Updates the max/restore button, the border and the corners once the change is done.
            self.after_idle(self.update_caption)
            return
        try:
            self.state("zoomed" if flag else "normal")
        except tk.TclError:                      # not Windows
            # Linux window managers use the "-zoomed" attribute instead.
            try:
                self.attributes("-zoomed", flag)
            except tk.TclError:
                pass

    def is_zoomed(self):
        """True when the window is maximized (in either frame mode)."""
        if self.frameless:
            return self.maximized
        try:
            if self.state() == "zoomed":
                return True
        except tk.TclError:
            pass
        try:
            return bool(self.attributes("-zoomed"))
        except tk.TclError:
            return False

    def apply_preset(self, key):
        """Applies a size preset: "maximized" or a size like "1600x900".

        A size preset is centred on the work area of the monitor the window is on now.
        Called at start-up (when no saved window exists) and by set_window_size.
        """
        if key == "maximized":
            self.zoom(True)
            return
        self.zoom(False)
        w, h = self.preset_size(key)
        ax, ay, aw, ah = self.work_area()           # stay on the monitor the window is on
        w, h = min(w, aw), min(h, ah)
        self.place_window(w, h, ax + (aw - w) // 2, ay + (ah - h) // 2)

    def apply_initial_window(self):
        """Puts the window where it was at the end of the last run, or applies the start
        preset when nothing was saved. Called once from FogRoulette.__init__ (after
        load_look, which fills self.saved_window and self.start_preset)."""
        g = self.saved_window
        if g:
            self.place_window(g["w"], g["h"], g["x"], g["y"])
            if g["zoomed"]:
                self.zoom(True)
        else:
            self.apply_preset(self.start_preset)
        self.update_idletasks()
        # Remember the normal size, so un-maximizing later has something to go back to.
        if not (self.frameless and self.maximized):
            self.normal_geometry = self.live_geometry()

    def window_state(self):
        """Current window size/position (the normal size while maximized), ready to be saved.

        Called by state.py when saving. Returns {"w", "h", "x", "y", "zoomed"}. If the
        geometry looks broken (cannot be read, or smaller than 200 x 150) the size saved
        before is returned instead, so a bad value is never written to the settings file.
        """
        self.update_idletasks()
        zoomed = self.is_zoomed()
        try:
            normal = not zoomed and self.state() == "normal"
        except tk.TclError:
            normal = False
        # While maximized or minimized the current geometry is not the one to restore, so the
        # last normal geometry is saved instead.
        geo = self.geometry() if normal else (self.normal_geometry or self.geometry())
        # Takes the four numbers out of "WxH+X+Y"; -? keeps negative positions.
        nums = [int(n) for n in re.findall(r"-?\d+", geo)]
        if len(nums) != 4 or nums[0] < 200 or nums[1] < 150:
            return self.saved_window
        return {"w": nums[0], "h": nums[1], "x": nums[2], "y": nums[3], "zoomed": zoomed}

    def on_root_configure(self, event):
        """Called by tkinter whenever the main window (or a widget inside it) changes size or
        position (bound to <Configure> in app.py).

        Remembers the normal geometry, and while the Settings window is open, updates which
        size button is highlighted.
        """
        # A binding on the main window also fires for every widget inside it; only the
        # window's own events matter here.
        if event.widget is not self:
            return
        try:
            if self.state() == "normal" and not self.is_zoomed():
                self.normal_geometry = self.live_geometry()
        except tk.TclError:
            return
        win = self.settings_win
        if win is not None and win.winfo_exists():
            # Resizing sends many events; the buttons are updated only once, 120 ms after the
            # last one (each new event cancels the previous timer).
            if self.size_job:
                self.after_cancel(self.size_job)
            self.size_job = self.after(120, self.update_size_buttons)

    def current_preset(self):
        """The preset key matching the current window size ("maximized", "1600x900", ...),
        or None when the size matches no preset (e.g. after resizing by hand)."""
        if self.is_zoomed():
            return "maximized"
        size = (self.winfo_width(), self.winfo_height())
        _, _, aw, ah = self.work_area()             # apply_preset stays inside it too
        for key, _ in WINDOW_SIZES:
            if key != "maximized":
                w, h = self.preset_size(key)
                if (min(w, aw), min(h, ah)) == size:
                    return key
        return None

    def update_size_buttons(self):
        """Highlights the size button in Settings that matches the current window size."""
        cur = self.current_preset()
        for k, b in self.size_buttons.items():
            try:
                b.set_kind("primary" if k == cur else "neutral")
            except tk.TclError:
                # The button no longer exists (Settings was closed).
                pass

    def set_window_size(self, key):
        """Called when the user clicks a size button in Settings: applies the preset, updates
        the buttons, saves, and moves the Settings window back to the centre of the main one."""
        self.apply_preset(key)
        self.update_idletasks()
        self.update_size_buttons()
        self.save_state()
        win = self.settings_win
        if win is not None and win.winfo_exists():
            # 200 ms later, so the main window has finished moving first. The "and" makes
            # sure the window still exists at that moment.
            self.after(200, lambda: win.winfo_exists() and self.center_window(win))

    def bar_icon(self):
        """The app icon as a small (16 px, scaled) PhotoImage for the custom title bars, or
        None if it cannot be made. The caller must keep the returned image (TitleBar does)."""
        try:
            return ImageTk.PhotoImage(self.icon_source().resize((px(16), px(16)), Image.LANCZOS))
        except Exception:
            return None

    def refresh_bar_icons(self):
        """Shows the new icon in every custom title bar (called after the icon was changed).
        A closed window's title bar removes itself from the list (TitleBar, widgets.py); one
        that still raises TclError here is removed as a fallback."""
        for bar in list(self.title_bars):
            try:
                bar.refresh_icon()
            except tk.TclError:
                self.title_bars.remove(bar)

    def update_caption(self):
        """Brings the frameless look up to date after maximize/restore: the max/restore
        button of each title bar, the 1 px border (none while maximized) and the corners."""
        # list(...) makes a copy, because closed title bars are removed while looping.
        for bar in list(self.title_bars):
            try:
                bar.sync_max()
            except tk.TclError:
                self.title_bars.remove(bar)
        if self.frameless:
            # The highlight ring of the window serves as its 1 px border.
            self.configure(highlightbackground=BORDER, highlightcolor=BORDER,
                           highlightthickness=0 if self.maximized else 1)
            self.update_corners()

    def pick_cursor(self, names):
        """Returns the first mouse cursor name from names that this Tk knows, or "".

        Cursor names differ between systems. A throwaway Frame is created with the cursor;
        Tk raises TclError for an unknown name.
        """
        for name in names:
            try:
                tk.Frame(self, cursor=name).destroy()
                return name
            except tk.TclError:
                continue
        return ""

    def geo_numbers(self):
        """The window geometry as [width, height, x, y] (numbers, not a string)."""
        nums = [int(n) for n in re.findall(r"-?\d+", self.live_geometry())]
        if len(nums) == 4:
            return nums
        return [self.winfo_width(), self.winfo_height(), self.winfo_x(), self.winfo_y()]

    def work_area(self):
        """x, y, width, height of the screen area (without taskbar) the window is on.

        "On" means: the monitor containing the window's centre (or the nearest one). Without
        Windows, the whole main screen is returned.
        """
        w, h, x, y = self.geo_numbers()
        try:
            from ctypes import WinDLL, Structure, byref, sizeof, POINTER, wintypes
            u = WinDLL("user32")

            # The MONITORINFO structure of the Windows API, rebuilt for ctypes: rcMonitor is
            # the whole monitor, rcWork the part without the taskbar.
            class MONITORINFO(Structure):
                """ctypes copy of the Windows MONITORINFO structure (filled by Windows)."""
                _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                            ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]
            u.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
            u.MonitorFromPoint.restype = wintypes.HANDLE
            u.GetMonitorInfoW.argtypes = [wintypes.HANDLE, POINTER(MONITORINFO)]
            # The monitor under the window's centre point. 2 = MONITOR_DEFAULTTONEAREST: if
            # the point is on no monitor, take the nearest one.
            mon = u.MonitorFromPoint(wintypes.POINT(x + w // 2, y + h // 2), 2)
            info = MONITORINFO()
            # Windows requires cbSize to be set to the structure's size before the call.
            info.cbSize = sizeof(info)
            if mon and u.GetMonitorInfoW(mon, byref(info)):
                r = info.rcWork
                return r.left, r.top, r.right - r.left, r.bottom - r.top
        except Exception:
            pass
        return 0, 0, self.winfo_screenwidth(), self.winfo_screenheight()

    def toggle_maximize(self):
        """Maximize <-> restore. Called by the title bar's max button and by double-clicking
        the title bar (TitleBar in widgets.py)."""
        self.zoom(not self.maximized)

    def minimize(self):
        """Minimizes the window to the taskbar. Called by the title bar's minimize button.

        Tk refuses iconify() for a window without a frame (overrideredirect), so Windows is
        asked directly; iconify() is only the fallback for other cases.
        """
        try:
            u = user32()[0]
            # ShowWindow on the real top-level window (the parent of Tk's inner window).
            u.ShowWindow(u.GetParent(self.winfo_id()), 6)     # SW_MINIMIZE
            return
        except Exception:
            pass
        try:
            self.iconify()
        except tk.TclError:
            pass

    def update_corners(self, window=None):
        """Windows 11: rounded corners and a thin border colour for the frameless window.

        window: the main window (default) or a dialog/loading window. The main window gets
        square corners while maximized. Does nothing on older Windows or other systems.
        Called by update_caption, apply_frame_style, make_modal (dialogs.py) and Splash.
        """
        window = window or self
        try:
            from ctypes import WinDLL, byref, c_int, c_uint, c_void_p
            hwnd = user32()[0].GetParent(window.winfo_id())
            dwm = WinDLL("dwmapi")
            # DwmSetWindowAttribute(hwnd, attribute, pointer to value, size of value in bytes)
            # changes how Windows draws a window. It returns 0 on success.
            dwm.DwmSetWindowAttribute.argtypes = [c_void_p, c_uint, c_void_p, c_uint]
            dwm.DwmSetWindowAttribute.restype = c_int
            rounded = not (window is self and self.maximized)
            # 33 = DWMWA_WINDOW_CORNER_PREFERENCE: 2 = round corners, 1 = never round.
            dwm.DwmSetWindowAttribute(hwnd, 33, byref(c_int(2 if rounded else 1)), 4)
            r, g, b = rgb(BORDER)
            # 34 = DWMWA_BORDER_COLOR. Windows wants the colour as one number 0x00BBGGRR
            # (blue in the high byte, red in the low byte), hence the shifts.
            dwm.DwmSetWindowAttribute(hwnd, 34, byref(c_uint(r | (g << 8) | (b << 16))), 4)
        except Exception:
            pass

    @staticmethod
    def own_taskbar_button():
        """Windows, started as fog_roulette.py: a taskbar button of its own.

        Windows otherwise counts the window as part of Python and shows Python's icon. The .exe
        does not need it, and a button pinned to the taskbar would then appear twice. Has to be
        called before the first window exists (app.py).
        """
        if getattr(sys, "frozen", False):                     # the .exe made by PyInstaller
            return
        try:
            from ctypes import c_wchar_p, windll
            windll.shell32.SetCurrentProcessExplicitAppUserModelID(c_wchar_p("Draeskh.FogRoulette"))
        except Exception:
            pass

    def apply_frame_style(self):
        """Gives the frameless window a taskbar button (Windows hides override-redirect ones).

        Called once at start-up (finish_loading in app.py, or 80 ms after start without the
        loading window). Also applies the rounded corners.
        """
        if not self.frameless:
            return
        try:
            u, get, put = user32()
            hwnd = u.GetParent(self.winfo_id())
            # The "extended style" of a window is a number made of bit flags.
            old = get(hwnd, -20)                              # GWL_EXSTYLE
            # 0x80 = WS_EX_TOOLWINDOW (no taskbar button; Tk sets it for frameless windows),
            # 0x40000 = WS_EX_APPWINDOW (always a taskbar button).
            new = (old & ~0x80) | 0x40000                     # no TOOLWINDOW, add APPWINDOW
            if new != old:
                put(hwnd, -20, new)
        except Exception:
            return
        self.update_corners()
        try:
            hidden = self.state() == "withdrawn"
        except tk.TclError:
            hidden = False
        # Windows reads these flags only when a window is shown. A hidden window picks them up
        # anyway when it appears; a visible one is hidden and shown again 25 ms later.
        if new != old and not hidden:                         # re-show so the taskbar notices
            self.withdraw()
            self.after(25, self.reshow)

    def reshow(self):
        """Shows the window again after apply_frame_style hid it, and gives it the focus
        60 ms later (once Windows has finished showing it)."""
        self.deiconify()
        self.after(60, self.focus_force)

    def edge_hit(self, x_root, y_root):
        """(left, right, top, bottom) flags when the point is on a resize edge, else None.

        x_root, y_root: the mouse position on the screen. Only the frameless, not maximized
        main window has these edges. Also used by the title bar, so that pressing on the edge
        resizes instead of moving the window.
        """
        if not self.frameless or self.maximized:
            return None
        # Mouse position relative to the window's top-left corner.
        x, y = x_root - self.winfo_rootx(), y_root - self.winfo_rooty()
        w, h = self.winfo_width(), self.winfo_height()
        if x < 0 or y < 0 or x >= w or y >= h:
            return None
        # m: the edges are 6 px wide (scaled). c: near a corner the grab zone is longer
        # (14 px along each side), so corners are easier to catch than a 6 x 6 square.
        m, c = px(6), px(14)
        on_y = y < m or y >= h - m
        on_x = x < m or x >= w - m
        left = x < m or (x < c and on_y)
        right = x >= w - m or (x >= w - c and on_y)
        top = y < m or (y < c and on_x)
        bottom = y >= h - m or (y >= h - c and on_x)
        if not (left or right or top or bottom):
            return None
        return left, right, top, bottom

    def edge_cursor(self, edge):
        """The mouse cursor for an edge_hit result: double arrows left-right, up-down or
        diagonal; "" (the normal cursor) when not on an edge."""
        if not edge:
            return ""
        left, right, top, bottom = edge
        if (left or right) and not (top or bottom):
            return self.resize_cursors.get("we", "")
        if (top or bottom) and not (left or right):
            return self.resize_cursors.get("ns", "")
        if (left and top) or (right and bottom):
            return self.resize_cursors.get("nwse", "")
        return self.resize_cursors.get("nesw", "")

    def event_in_main(self, e):
        """True when a mouse event happened inside the main window (not in a dialog).

        The edge handlers are bound with bind_all, so they also receive events from dialogs.
        A widget that is already gone (or no real widget) raises one of the caught errors.
        """
        try:
            return e.widget.winfo_toplevel() is self
        except (AttributeError, KeyError, tk.TclError):
            return False

    def on_global_motion(self, e):
        """Mouse moved anywhere in the app: shows a resize cursor near the window edges.
        The cursor is only changed when it differs, because configure() on every mouse move
        would be wasted work."""
        if self.resize_state or not self.event_in_main(e):
            return
        cursor = self.edge_cursor(self.edge_hit(e.x_root, e.y_root))
        if cursor != self.cursor_now:
            self.cursor_now = cursor
            self.configure(cursor=cursor)

    def on_global_press(self, e):
        """Left mouse button pressed: starts an edge resize when the press is on an edge.

        Stores in self.resize_state: (edge flags, mouse start x, y, window x, y, w, h).
        """
        if self.resize_state or not self.event_in_main(e):
            return
        edge = self.edge_hit(e.x_root, e.y_root)
        if edge:
            self.resize_state = (edge, e.x_root, e.y_root, self.winfo_x(), self.winfo_y(),
                                 self.winfo_width(), self.winfo_height())

    def on_global_drag(self, e):
        """Mouse moved with the button held: resizes the window while an edge drag is active.

        The new size is always worked out from the start values (not step by step), so it
        cannot drift. Dragging the left or top edge also moves the window, so the opposite
        edge stays where it is. The minimum size is respected.
        """
        st = self.resize_state
        if not st:
            return
        (left, right, top, bottom), x0, y0, x, y, w, h = st
        dx, dy = e.x_root - x0, e.y_root - y0
        mw, mh = self.minsize()
        nx, ny, nw, nh = x, y, w, h
        if left:
            nw = max(mw, w - dx)
            nx = x + w - nw
        if right:
            nw = max(mw, w + dx)
        if top:
            nh = max(mh, h - dy)
            ny = y + h - nh
        if bottom:
            nh = max(mh, h + dy)
        self.geometry(f"{nw}x{nh}+{nx}+{ny}")

    def on_global_release(self, e):
        """Mouse button released: ends an edge resize. cursor_now is reset so the next mouse
        move sets the right cursor again."""
        if self.resize_state:
            self.resize_state = None
            self.cursor_now = None

    def frame_dialog(self, win, title, on_close):
        """Gives a dialog the same borderless look, with its own title bar and a close button.

        win: the new Toplevel; title: shown in its title bar; on_close: called by the close
        button. Does nothing when the app uses the normal Windows frame. Must be called
        before the dialog's other widgets are packed, so the title bar ends up on top.
        Used by ask/prompt_text (dialogs.py), Settings, the list editor and Excluded window.
        """
        if not self.frameless:
            return
        win.overrideredirect(True)
        # The highlight ring is used as a 1 px border around the dialog.
        win.configure(highlightbackground=BORDER, highlightcolor=BORDER, highlightthickness=1)
        TitleBar(win, self, win, title, ("close",), on_close).pack(side="top", fill="x")

    def set_frame_mode(self, custom):
        """Called by the frame buttons in Settings: custom=True for the app's own borderless
        frame, False for the normal Windows frame. Saves the choice; it takes effect at the
        next start (a note in Settings says so when it differs from the current run)."""
        self.frame_pref = bool(custom)
        for flag, btn in self.frame_buttons.items():
            try:
                btn.set_kind("primary" if flag == self.frame_pref else "neutral")
            except tk.TclError:
                pass
        self.save_state()
        self.update_restart_notes()       # the note and Restart Now button (settings.py)

    def restart_app(self):
        """Closes the app and starts it again (the Restart Now button in Settings).

        Some settings (window frame, font) are only read at start-up, so a restart applies
        them. Steps: save, give back the single-instance lock (otherwise the new copy would
        think the app is already running and quit), start a new copy, close this one.
        The new copy is started with the same program: the .exe itself when frozen by
        PyInstaller, otherwise Python with fog_roulette.py.
        """
        self.save_state()
        if self.instance is not None:
            self.instance.release()
        if getattr(sys, "frozen", False):                   # running as FogRoulette.exe
            cmd = [sys.executable]
        else:
            # The start file: fog_roulette.py, one folder above this package.
            start = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                 "fog_roulette.py")
            cmd = [sys.executable, start]
        # PYINSTALLER_RESET_ENVIRONMENT tells a one-file .exe to unpack itself freshly instead
        # of reusing this copy's temporary folder, which is deleted when this copy closes.
        env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")
        try:
            self.spawn_process(cmd, env)
        except Exception as err:
            log_error("The app could not restart itself", err)
            if self.instance is not None:
                self.instance.acquire()          # this copy stays the only one
            self.ask("Restart", "The app could not restart itself. Please close it and start "
                                "it again to apply the change.")
            return
        self.destroy()

    def spawn_process(self, cmd, env):
        """Starts a new program and does not wait for it. A separate method so the tests can
        replace it (they must not start real copies of the app)."""
        import subprocess
        subprocess.Popen(cmd, env=env, close_fds=True)

    def watch_instance(self):
        """Every 400 ms: checks whether a second start of the app asked this copy to show
        itself (instance.py), and if so brings the window to the front. Started by main()
        in fog_roulette.py once the lock is held."""
        try:
            if self.instance is not None and self.instance.check_signal():
                self.bring_to_front()
            self.after(400, self.watch_instance)
        except tk.TclError:
            pass                                   # the window is closing

    def bring_to_front(self):
        """Shows the main window on top and gives it the focus (also when it was minimized).

        Windows only lets a program take the focus in some cases; the second copy allowed
        it (AllowSetForegroundWindow in instance.py), and "topmost" for a moment helps too.
        While the loading window is still shown there is nothing to do yet.
        """
        if not self.revealed:
            return
        try:
            u = user32()[0]
            hwnd = u.GetParent(self.winfo_id())
            if u.IsIconic(hwnd):                     # minimized to the taskbar
                u.ShowWindow(hwnd, 9)                # 9 = SW_RESTORE
            u.SetForegroundWindow(hwnd)
        except Exception:
            pass
        try:
            self.deiconify()
            self.lift()
            self.attributes("-topmost", True)
            # Only on top for a moment, so it does not stay above every other window.
            self.after(200, lambda: self.attributes("-topmost", False))
            self.focus_force()
        except tk.TclError:
            pass

    def enable_dark_titlebar(self, window=None):
        """Asks Windows to draw a dark title bar for a window with the normal Windows frame.

        window: the main window (default) or a dialog. Called at start-up and before each
        dialog is shown. Has no visible effect on frameless windows and does nothing outside
        Windows 10/11.
        """
        window = window or self
        try:
            from ctypes import WinDLL, byref, c_int, c_uint, c_void_p
            # Makes sure Tk has finished creating the window before its handle is used.
            window.update_idletasks()
            hwnd = user32()[0].GetParent(window.winfo_id())
            dwm = WinDLL("dwmapi")
            dwm.DwmSetWindowAttribute.argtypes = [c_void_p, c_uint, c_void_p, c_uint]
            dwm.DwmSetWindowAttribute.restype = c_int
            # DWMWA_USE_IMMERSIVE_DARK_MODE is attribute 20 on current Windows; older Windows 10
            # versions used 19. Try 20 first and stop at the first success (return value 0).
            for attr in (20, 19):
                if dwm.DwmSetWindowAttribute(hwnd, attr, byref(c_int(1)), 4) == 0:
                    break
        except Exception:
            pass
