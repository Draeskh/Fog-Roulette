"""Fog Roulette - Dialogs and menus: placement, modality, message boxes, text input.

What this file is responsible for
    The app's own dark dialogs and pop-up menus, and the rules that keep them well behaved:
    * centring a dialog on the main window, on the monitor the main window is on (with
      several monitors Windows sometimes shows a new window somewhere else first; see
      center_window and pin_position),
    * making a dialog "modal": while it is open, the rest of the app cannot be clicked,
    * keeping dialogs in front: clicking the main window or using a Windows file chooser
      must never hide an open dialog behind the main window,
    * two ready-made dialogs: ask() (message box with OK / Cancel) and prompt_text() (asks
      for a line of text), dark pop-up menus for right-clicks and small buttons (make_menu,
      popup_menu), and the big menus of the drop-down buttons (open_dropdown).

Main parts, in the order they appear
    center_window, pin_position (placement); make_modal (modality); ask (message box);
    reclaim_modal, on_main_focus, set_owner (keeping dialogs in front); run_modal (show and
    wait); dialog_parent; prompt_text (text input); make_menu, popup_menu, open_dropdown (menus).

How it connects
    DialogsMixin is one of the mixins of FogRoulette (app.py), so `self` is the main window.
    Almost every file calls self.ask(...) to tell the user something or ask for a yes/no.
    lists.py uses prompt_text/run_modal; settings.py and lists.py use center_window and
    make_modal for their bigger windows; locations.py, settings.py and state.py call
    reclaim_modal after a Windows file chooser closes; grid.py, lists.py, locations.py,
    game.py, settings.py, history.py and characters.py use make_menu/popup_menu. From window.py this file uses work_area, screen_bounds,
    frame_dialog, update_corners and enable_dark_titlebar; user32() comes from widgets.py.

Important ideas for newcomers
    * Toplevel: a second window of the same tkinter app (here: a dialog).
    * transient(parent): tells the system the dialog belongs to parent (stays above it and
      gets no taskbar button of its own).
    * grab_set(): from now on all mouse and keyboard input of the app goes to this window.
      That is what makes a dialog modal. Only one window can hold the grab at a time.
    * wait_window(win): runs tkinter's event loop *inside* this call until win is destroyed.
      So `self.ask(...)` does not return until the user has answered, yet the app keeps
      drawing and reacting meanwhile.
    * The dialogs return their answer through a small dict (result = {"v": ...}), which the
      inner finish() function fills in before it closes the window.
"""
import re
import tkinter as tk
import tkinter.font as tkfont
from .theme import ACCENT, BG, BORDER, CARD, DIM, MUTED, TEXT, font, px
from .widgets import DropDown, RoundButton, user32


class DialogsMixin:
    """Part of the FogRoulette window class: dialogs and menus, placement, modality, message
    boxes and text input. Never used on its own; FogRoulette (app.py) inherits from it."""

    def center_window(self, win):
        """Puts a dialog in the middle of the main window, on the monitor the main window is on.

        The dialog is hidden while it is positioned (Windows would otherwise show it at the top
        left of its owner's monitor first) and its position is checked again once it is shown.

        win: a Toplevel, new (not shown yet) or already on screen. When the main window is
        hidden or minimized, the dialog is centred on the whole desktop instead. The dialog
        is always kept fully inside that area. Called by run_modal, the Settings window, the
        Excluded window and set_window_size (window.py).
        """
        try:
            # A dialog that is not on screen yet is "fresh". Hide it, so it cannot flash up
            # at a wrong place while it is measured and moved.
            fresh = not win.winfo_viewable()
            if fresh:
                win.withdraw()
            # Lets tkinter work out the dialog's layout, so its required size is known.
            win.update_idletasks()
        except tk.TclError:
            return
        # reqwidth/reqheight: the size the dialog's contents ask for (a hidden window has no
        # real size yet).
        w, h = win.winfo_reqwidth(), win.winfo_reqheight()
        if not fresh:                                  # already on screen: its real size counts
            w, h = win.winfo_width(), win.winfo_height()
        # "shown": the main window is on screen, not minimized and has a real size (more than
        # 50 px wide; a window that is not laid out yet reports 1).
        try:
            shown = bool(self.winfo_viewable()) and self.state() != "iconic" and self.winfo_width() > 50
        except tk.TclError:
            shown = False
        if shown:
            x = self.winfo_rootx() + (self.winfo_width() - w) // 2
            y = self.winfo_rooty() + (self.winfo_height() - h) // 2
            ax, ay, aw, ah = self.work_area()          # the monitor the main window is on
        else:                                          # main window hidden/minimized
            ax, ay, aw, ah = self.screen_bounds()
            x, y = ax + (aw - w) // 2, ay + (ah - h) // 2
        # Keep the whole dialog inside the area (no part off the monitor or under the taskbar).
        x = max(ax, min(x, ax + aw - w))
        y = max(ay, min(y, ay + ah - h))
        # A new dialog gets its size and position; one already shown is only moved.
        win.geometry(f"{w}x{h}+{x}+{y}" if fresh else f"+{x}+{y}")
        if fresh:
            win.deiconify()
        self.pin_position(win, x, y)

    def pin_position(self, win, x, y, n=0):
        """Checks a few times after a dialog appeared that it really is where it was put (and
        moves it back if Windows placed it elsewhere).

        x, y: the wanted top-left corner on the screen. n counts the checks: the first runs
        right away (called from center_window), then again after 60, 150 and 400 ms, each
        scheduling the next one with after(). Stops early if the dialog was closed.
        """
        try:
            if not win.winfo_exists():
                return
            nums = [int(v) for v in re.findall(r"-?\d+", win.geometry())]
            # More than 3 px away from the wanted place counts as "moved by Windows".
            if (len(nums) == 4 and win.winfo_viewable()
                    and (abs(nums[2] - x) > 3 or abs(nums[3] - y) > 3)):
                win.geometry(f"+{x}+{y}")
                # A second, direct attempt through Windows itself (SetWindowPos on the real
                # top-level window), in case the move through Tk does not take effect.
                # Arguments: window, z-order (None = unused), x, y, width, height (unused), flags.
                # Flags: 0x0001 SWP_NOSIZE (keep the size), 0x0004 SWP_NOZORDER (keep it in
                # front/behind as it is), 0x0010 SWP_NOACTIVATE (do not steal the focus).
                try:
                    u = user32()[0]
                    from ctypes import c_int, c_uint, c_void_p
                    u.SetWindowPos.argtypes = [c_void_p, c_void_p, c_int, c_int, c_int, c_int, c_uint]
                    u.SetWindowPos(u.GetParent(win.winfo_id()), None, x, y, 0, 0, 0x0001 | 0x0004 | 0x0010)
                except Exception:
                    pass
        except tk.TclError:
            return
        if n < 3:
            win.after((60, 150, 400)[n], self.pin_position, win, x, y, n + 1)

    def make_modal(self, win):
        """Makes win modal: it gets the grab (all input of the app) and the keyboard focus.

        Called by run_modal and directly by the Settings and Excluded windows (which do not
        wait for the window to close). For frameless dialogs it also brings the dialog to the
        front, applies the rounded corners and makes it an owned window (set_owner).
        """
        try:
            # grab_set only works on a window that is visible, so wait until it is on screen.
            win.wait_visibility()
            win.grab_set()
        except tk.TclError:
            pass
        win.focus_set()
        if self.frameless:
            # A window without a Windows frame is not brought forward and focused by Windows
            # on its own, so it is done here.
            try:
                win.lift()
                win.focus_force()
            except tk.TclError:
                pass
            self.update_corners(win)
            self.set_owner(win)

    def ask(self, title, message, ok="OK", cancel=None, danger=False, closed=False):
        """Dark-themed message box. Returns True for the OK button.

        title: shown in bold at the top (and in the title bar); message: the text below.
        ok / cancel: button labels; with cancel=None there is only one button (a notice).
        danger=True makes OK red and turns off the Enter key, for actions that delete or
        overwrite something. Cancel returns False; Escape and the close button return
        `closed` (False unless the caller wants to tell "closed" apart from Cancel, like the
        same-name question in characters.py, which passes None). Buttons grow with their text.
        Blocks until the user answers (see run_modal); the rest of the app is blocked too.
        Called from many places (game.py, lists.py, locations.py, state.py, settings.py...).
        """
        win = tk.Toplevel(self)
        win.title(title)
        win.configure(bg=BG)
        win.resizable(False, False)
        # Belongs to the Settings window when that is open, else to the main window.
        win.transient(self.dialog_parent())
        # Custom title bar in frameless mode. finish is defined further down; that is fine,
        # because the lambda only looks it up when the close button is clicked.
        self.frame_dialog(win, title, lambda: finish(closed))
        body = tk.Frame(win, bg=BG)
        body.pack(padx=px(28), pady=px(24))
        tk.Label(body, text=title, bg=BG, fg=TEXT, font=font(18, True), anchor="w").pack(fill="x")
        # wraplength: long messages wrap at 380 px (scaled) instead of making the box very wide.
        tk.Label(body, text=message, bg=BG, fg=MUTED, font=font(12), justify="left", anchor="w",
                 wraplength=px(380)).pack(fill="x", pady=(px(8), px(20)))
        row = tk.Frame(body, bg=BG)
        row.pack(fill="x")
        result = {"v": False}

        def finish(v):
            """Stores the answer and closes the dialog (which ends run_modal's wait)."""
            result["v"] = v
            win.destroy()
        # Packed from the right: OK ends up at the far right, Cancel to its left.
        measure = tkfont.Font(font=font(12, True)).measure

        def width(text):
            """112 px, or wider for a long button text (with 18 px room on each side)."""
            return max(px(112), measure(text) + px(36))
        RoundButton(row, ok, lambda: finish(True), "danger" if danger else "primary",
                    width=width(ok), height=px(40), size=12).pack(side="right")
        if cancel:
            RoundButton(row, cancel, lambda: finish(False), "neutral",
                        width=width(cancel), height=px(40), size=12).pack(side="right", padx=(0, px(10)))
        win.bind("<Escape>", lambda e: finish(closed))
        if not danger:                       # Enter must never confirm Reset, Remove, Restore...
            win.bind("<Return>", lambda e: finish(True))
        # The Windows close button (normal frame) counts as closed (see `closed`).
        win.protocol("WM_DELETE_WINDOW", lambda: finish(closed))
        self.run_modal(win)
        return result["v"]

    def reclaim_modal(self, win):
        """Puts a modal dialog back in front and gives it the grab again.

        win: the dialog (nothing happens for None or the main window itself). Called by
        on_main_focus, and after a Windows file chooser closes (reclaim_after_chooser).
        """
        if win is None or win is self:
            return
        try:
            if win.winfo_exists():
                win.lift()
                win.focus_force()
                win.grab_set()
        except tk.TclError:
            pass

    def reclaim_after_chooser(self, win):
        """After a Windows file chooser closed: puts the dialog win (Settings) back in front at
        once, and again 150 ms later, because Windows sometimes reorders the windows a moment
        late. Not when another dialog has opened by then, e.g. "Backup Saved": it would lose the
        grab, and its buttons could not be clicked."""
        self.reclaim_modal(win)

        def again():
            """The second time."""
            try:
                holder = self.grab_current()
                if holder is None or holder.winfo_toplevel() is win:
                    self.reclaim_modal(win)
            except (tk.TclError, KeyError):
                pass
        self.after(150, again)

    def on_main_focus(self, e):
        """Clicking the main window while a dialog is open must never bury the dialog.

        Bound to <FocusIn> of the main window in app.py. If another window holds the grab
        (an open modal dialog), that dialog is brought back to the front. Skipped while a
        Windows file chooser is open (native_dialog_open), so the focus is not taken from it.
        """
        if self.native_dialog_open:
            return
        try:
            # Focus events of widgets in other windows are not our business here.
            if e.widget.winfo_toplevel() is not self:
                return
            # grab_current(): the widget that holds the grab right now, or None.
            holder = self.grab_current()
            top = holder.winfo_toplevel() if holder is not None else None
        except (AttributeError, KeyError, tk.TclError):
            return
        if top is not None and top is not self:
            # after_idle: first let Windows finish its own focus change, then take it back.
            self.after_idle(lambda: self.reclaim_modal(top))

    def set_owner(self, win):
        """Windows: makes the dialog an owned window of its master, so that it is always kept
        above it and can never fall behind the main window.

        The master is the window given to win.transient(). Called by make_modal for frameless
        dialogs. Does nothing (silently) when it cannot be done.
        """
        try:
            # wm_transient() returns the master's name (a path like "."); nametowidget turns
            # it back into the widget object.
            master = self.nametowidget(win.wm_transient())
            u, _, put = user32()
            owner = u.GetParent(master.winfo_id())
            if owner:
                # -8 = GWLP_HWNDPARENT. Despite the name, for a top-level window this sets its
                # owner. Windows keeps an owned window above its owner.
                put(u.GetParent(win.winfo_id()), -8, owner)       # GWLP_HWNDPARENT
        except Exception:
            pass

    def run_modal(self, win, focus=None):
        """Shows a dialog modally and gives the grab back to the window below it afterwards.

        win: the finished dialog (all widgets packed). focus: a widget that should get the
        keyboard focus (e.g. the text field), or None. Does not return until win is closed.
        If another dialog held the grab before (e.g. the Settings window), it gets the grab,
        the focus and the front position back afterwards. Used by ask, prompt_text and the
        list editor (lists.py).
        """
        prev = self.grab_current()
        self.enable_dark_titlebar(win)
        self.center_window(win)
        self.make_modal(win)
        if focus is not None:
            try:
                focus.focus_force()
            except tk.TclError:
                pass
        # Waits here (while the app keeps running) until the dialog is destroyed.
        self.wait_window(win)
        if prev is not None:
            try:
                if prev.winfo_exists():
                    prev.winfo_toplevel().lift()
                    prev.grab_set()
                    prev.focus_force()
            except tk.TclError:
                pass

    def dialog_parent(self):
        """The window a new dialog should belong to: the Settings window while it is open
        (so the dialog appears above it), otherwise the main window."""
        sw = self.settings_win
        if sw is not None and sw.winfo_exists():
            return sw
        return self

    def prompt_text(self, title, message, initial="", ok="OK", validate=None):
        """Dark text-input dialog. Returns the text, or None when cancelled.

        initial: text already in the field (selected, so typing replaces it). ok: label of
        the confirm button. validate: optional function that gets the entered text (spaces at
        both ends removed) and returns an error message, or "" when the text is fine. The
        error is shown in red under the field and the dialog stays open. Without validate,
        only an empty text is refused. Blocks until the user answers (see run_modal).
        """
        win = tk.Toplevel(self)
        win.title(title)
        win.configure(bg=BG)
        win.resizable(False, False)
        win.transient(self.dialog_parent())
        self.frame_dialog(win, title, lambda: finish(None))
        body = tk.Frame(win, bg=BG)
        body.pack(padx=px(28), pady=px(24))
        tk.Label(body, text=title, bg=BG, fg=TEXT, font=font(18, True), anchor="w").pack(fill="x")
        tk.Label(body, text=message, bg=BG, fg=MUTED, font=font(12), justify="left", anchor="w",
                 wraplength=px(380)).pack(fill="x", pady=(px(8), px(14)))
        var = tk.StringVar(value=initial)
        # The text field sits in a frame of the border colour; the 1 px padding of the entry
        # inside it shows as a thin border.
        box = tk.Frame(body, bg=BORDER)
        box.pack(fill="x")
        # width=34 is measured in characters; it sets the dialog's minimum width.
        entry = tk.Entry(box, textvariable=var, bg=CARD, fg=TEXT, insertbackground=TEXT,
                         relief="flat", bd=0, highlightthickness=0, font=font(13),
                         selectbackground=ACCENT, selectforeground="#ffffff", width=34)
        entry.pack(fill="x", padx=1, pady=1, ipady=px(8), ipadx=px(8))
        # Empty until validation fails; then it shows the problem in red.
        error = tk.Label(body, text="", bg=BG, fg="#ff7a93", font=font(11), anchor="w")
        error.pack(fill="x", pady=(px(6), px(12)))
        row = tk.Frame(body, bg=BG)
        row.pack(fill="x")
        result = {"v": None}

        def finish(v):
            """Stores the answer (text or None) and closes the dialog."""
            result["v"] = v
            win.destroy()

        def submit():
            """OK button / Enter: checks the text and closes only if it is acceptable."""
            text = var.get().strip()
            problem = validate(text) if validate else ("" if text else "Please enter a name.")
            if problem:
                error.config(text=problem)
                return
            finish(text)
        RoundButton(row, ok, submit, "primary", width=px(112), height=px(40),
                    size=12).pack(side="right")
        RoundButton(row, "Cancel", lambda: finish(None), "neutral", width=px(112),
                    height=px(40), size=12).pack(side="right", padx=(0, px(10)))
        win.bind("<Escape>", lambda e: finish(None))
        win.bind("<Return>", lambda e: submit())
        win.protocol("WM_DELETE_WINDOW", lambda: finish(None))
        # Select the whole starting text and put the cursor at its end.
        entry.select_range(0, "end")
        entry.icursor("end")
        self.run_modal(win, focus=entry)
        return result["v"]

    def make_menu(self, parent=None):
        """A new, empty dark pop-up menu (the caller adds the entries).

        parent: the menu it belongs to when it is a submenu, else the main window.
        tearoff=0 removes the dashed "tear off" line tkinter puts at the top of menus.
        Only one pop-up menu is open at a time, so making a new main menu destroys the
        previous one (and its submenus, which are its children); otherwise every right-click
        would leave a menu behind for good.
        """
        if parent is None:
            old = getattr(self, "last_menu", None)
            if old is not None:
                try:
                    old.destroy()
                except tk.TclError:
                    pass
        menu = tk.Menu(parent or self, tearoff=0, bg=CARD, fg=TEXT, activebackground=ACCENT,
                       activeforeground="#ffffff", disabledforeground=DIM, bd=0,
                       relief="flat", font=font(12))
        if parent is None:
            self.last_menu = menu
        return menu

    def open_dropdown(self, button, entries):
        """Opens the menu of a drop-down button right below it, with rows as big as the button
        (class DropDown in widgets.py, which explains entries). Only one is open at a time."""
        old = getattr(self, "dropdown", None)
        if old is not None:
            old.close()
        self.dropdown = DropDown(self, button, entries)

    def popup_menu(self, menu, x, y):
        """Shows a menu at the screen position (x, y), e.g. at the mouse after a right-click."""
        try:
            menu.tk_popup(x, y)
        finally:
            # The usual tkinter pattern: always release the grab the menu took, also when
            # showing it failed, so the app does not stay blocked.
            menu.grab_release()
