"""The window and its dialogs: headline, size presets, placement and keyboard safety."""
import os
import sys
import tkinter as tk
import unittest

from PIL import Image

import helpers as h


def centre(w):
    return w.winfo_rootx() + w.winfo_width() / 2, w.winfo_rooty() + w.winfo_height() / 2


class Window(unittest.TestCase):
    def setUp(self):
        h.reset_data()
        self.pics = h.folder("Killers", ["Alpha", "Bravo", "Charlie"])
        h.write_state(folders=[self.pics])
        self.app = h.start()

    def tearDown(self):
        h.close(self.app)

    def test_the_exe_gets_the_chosen_icon(self):
        """build_exe.bat: your own file, then the icon chosen in Settings, then the default."""
        g, sizes = h.cp.graphics, {"format": "ICO", "sizes": h.cp.graphics.ICON_SIZES}
        out, own = os.path.join(h.TMP, "build", "exe_icon.ico"), os.path.join(h.TMP, "app_icon.ico")
        chosen, other = g.ICON_PRESETS[2][0], g.ICON_PRESETS[3][0]

        def like(key):
            """Does the written file show this icon?"""
            with Image.open(out) as im:
                return im.convert("RGBA").tobytes() == g.app_icon_image(key).convert("RGBA").tobytes()
        if os.path.exists(g.APP_ICO):
            os.remove(g.APP_ICO)
        self.assertIn("default", g.export_icon(out, own))
        self.assertTrue(like(g.DEFAULT_ICON))
        os.makedirs(os.path.dirname(g.APP_ICO), exist_ok=True)
        g.app_icon_image(chosen).save(g.APP_ICO, **sizes)
        g.app_icon_image(g.DEFAULT_ICON).save(own, **sizes)      # left there by an older build
        self.assertIn("Settings", g.export_icon(out, own))
        self.assertTrue(like(chosen))
        g.app_icon_image(other).save(own, **sizes)
        self.assertIn("your own", g.export_icon(out, own))
        self.assertTrue(like(other))

    @unittest.skipUnless(sys.platform == "win32", "Windows only")
    def test_the_taskbar_gets_the_chosen_icon(self):
        """The taskbar asks the main window for its icon (WM_GETICON); it has to have one."""
        from ctypes import WinDLL, c_uint, c_void_p
        u, app = WinDLL("user32"), self.app
        u.SendMessageW.argtypes, u.SendMessageW.restype = [c_void_p, c_uint, c_void_p, c_void_p], c_void_p
        u.GetParent.argtypes, u.GetParent.restype = [c_void_p], c_void_p

        def icons():
            """The handles of the small and the big icon."""
            h.pump(app)
            window = u.GetParent(app.winfo_id())
            return [u.SendMessageW(window, 0x7F, size, None) for size in (0, 1)]
        before = icons()
        self.assertTrue(all(before), "an icon right after the start")
        app.set_icon(h.cp.graphics.ICON_PRESETS[2][0])
        after = icons()
        self.assertTrue(all(after) and after != before, "and another one after a change")

    def test_desktop_shortcut(self):
        """Create Desktop Shortcut (shortcut.py), and the icon that follows the choice."""
        app, sc = self.app, h.cp.fogroulette.shortcut
        path = os.path.join(os.environ["CP_DESKTOP_DIR"], sc.NAME)
        app.open_settings()
        h.pump(app)
        self.assertEqual(app.shortcut_label.cget("text"), "")
        messages = []
        app.ask = lambda title, *args, **more: messages.append(title)
        app.set_icon(h.cp.graphics.ICON_PRESETS[1][0])
        self.assertFalse(os.path.exists(path), "only the button makes one")
        app.create_shortcut()
        if sys.platform != "win32":
            self.assertEqual(messages, ["Could Not Create the Shortcut"])
            return
        self.assertEqual((messages, app.shortcut_label.cget("text")), ([], "On your desktop"))

        def icon():
            """The name of the icon file the shortcut shows."""
            with sc.Link() as link:
                link.load(path)
                self.assertTrue(os.path.exists(link.icon()))
                return os.path.basename(link.icon())
        for key in [row[0] for row in h.cp.graphics.ICON_PRESETS[1:4]]:
            app.set_icon(key)
            self.assertEqual(icon(), key + ".ico")
        self.assertFalse(sc.follow(app.icon_source(), app.icon_choice), "nothing to change")
        # A shortcut of that name that is not ours is left alone, until the button replaces it.
        with sc.Link() as link:
            link.load(path)
            link.call(link.link, "set_icon", sys.executable, 0)
            link.save(path)
        app.set_icon(h.cp.graphics.ICON_PRESETS[1][0])
        self.assertEqual((icon(), sc.exists()), (os.path.basename(sys.executable), False))
        app.create_shortcut()
        self.assertEqual((icon(), sc.exists()), (h.cp.graphics.ICON_PRESETS[1][0] + ".ico", True))
        self.assertTrue(all(os.path.exists(part.strip('"')) for part in sc.target()))

    def test_headline_option(self):
        app = self.app
        app.set_headline("My Title")
        self.assertEqual(app.headline_label.cget("text"), "My Title")
        self.assertEqual(app.title(), "Fog Roulette", "only the headline changes, not the app name")
        self.assertEqual(h.read_state()["headline"], "My Title")
        app.set_headline("W" * 60)
        self.assertLessEqual(len(app.headline), h.cp.HEADLINE_MAX)
        self.assertNotIn("\u2026", app.headline_label.cget("text"), "the text shrinks instead")

    def test_headline_is_saved_after_typing_not_on_every_key(self):
        app = self.app
        app.open_settings()
        h.pump(app, 5)
        for text in ("M", "My", "My T", "My Title"):         # typing
            app.headline_var.set(text)
            app.update()
        self.assertEqual(app.headline_label.cget("text"), "My Title", "shown at once")
        self.assertNotEqual(h.read_state().get("headline"), "My Title", "saved on every key")
        self.assertTrue(h.wait_until(app, lambda: h.read_state().get("headline") == "My Title", 3))
        app.headline_var.set("Closed Quickly")               # closing Settings saves at once
        app.settings_win.destroy()
        h.pump(app, 2)
        self.assertEqual(h.read_state().get("headline"), "Closed Quickly")

    def test_tip_has_its_own_row_under_the_search_box(self):
        app = self.app
        tip, search = app.hint_label, app.search_entry.master
        # 1400 px at 100 % scaling, more at higher scaling (2100 px at 150 %): wide enough
        # for buttons and search box in one row. Narrower windows move the search box into
        # the tip row instead (fit_header, tested in test_extras).
        app.geometry(f"{h.cp.theme.px(1400)}x700")
        h.pump(app, 10)
        self.assertFalse(app.search_in_tip, "wide enough: the search box stays in the header")
        self.assertTrue(tip.winfo_manager(), "shown")
        self.assertGreaterEqual(tip.winfo_rooty(), search.winfo_rooty() + search.winfo_height(),
                                "below the search box, so the buttons can't cover it")
        self.assertLessEqual(tip.winfo_rootx() + tip.winfo_width(),
                             search.winfo_rootx() + search.winfo_width() + 2, "right-aligned")
        top = app.grid_canvas.winfo_rooty()
        tip.master.configure(width=50)                       # far too narrow for the tip
        tip.master.pack_configure(fill="none", anchor="e")
        h.pump(app, 10)
        self.assertFalse(tip.winfo_manager(), "hidden instead of cut off")
        self.assertEqual(app.grid_canvas.winfo_rooty(), top, "the grid does not jump")

    def test_size_preset_stays_on_the_same_monitor(self):
        app = self.app
        before = app.work_area()
        app.set_window_size("1280x720")
        h.pump(app, 10)
        self.assertEqual(app.work_area(), before)
        ax, ay, aw, ah = before
        # The window never gets narrower than its minimum size: px(1000), which is 1500 on a
        # screen at 150 % scaling - wider than this preset. Then the minimum is expected.
        expected = min(max(1280, app.minsize()[0]), aw)
        self.assertLessEqual(abs(app.winfo_width() - expected), 2)
        self.assertGreaterEqual(app.winfo_rootx(), ax - 2)
        self.assertLessEqual(app.winfo_rootx() + app.winfo_width(), ax + aw + 2)

    def test_settings_fits_and_is_centred(self):
        app = self.app
        app.open_settings()
        h.pump(app, 15)
        win = app.settings_win
        ax, ay, aw, ah = app.work_area()
        self.assertLessEqual(win.winfo_height(), ah, "Settings taller than the screen")
        self.assertGreaterEqual(win.winfo_rooty(), ay - 2)
        self.assertLessEqual(win.winfo_rooty() + win.winfo_height(), ay + ah + 2)
        (cx, _), (mx, _) = centre(win), centre(app)
        self.assertLessEqual(abs(cx - mx), 15, "Settings not centred on the main window")
        win.destroy()
        h.pump(app, 5)

    def test_settings_tabs(self):
        app = self.app
        app.open_settings()
        h.pump(app, 10)
        win = app.settings_win
        self.assertEqual(list(app.tab_buttons), ["characters", "gameplay", "sound", "history", "appearance", "data", "about"])
        sizes = set()
        for key in app.tab_buttons:
            app.show_settings_tab(key)
            h.pump(app, 4)
            self.assertTrue(app.settings_pages[key].winfo_ismapped(), key)
            shown = [k for k, p in app.settings_pages.items() if p.winfo_ismapped()]
            self.assertEqual(shown, [key], "exactly one page is shown")
            sizes.add((win.winfo_width(), win.winfo_height()))
        self.assertEqual(len(sizes), 1, "the window changes size between tabs")
        win.destroy()
        h.pump(app, 3)
        app.open_settings()                                  # opens on the last used tab
        h.pump(app, 5)
        self.assertEqual(app.settings_tab, "about")
        app.settings_win.destroy()
        h.pump(app, 3)
        app.open_settings(focus="lists")                     # "Edit lists" goes to Characters
        h.pump(app, 5)
        self.assertEqual(app.settings_tab, "characters")
        app.settings_win.destroy()
        h.pump(app, 3)

    def test_dialog_is_centred_on_the_main_window(self):
        app = self.app
        app.ask = h.cp.FogRoulette.ask.__get__(app)             # the real message box
        seen = {}

        def look():
            for w in app.winfo_children():
                if isinstance(w, tk.Toplevel) and w.winfo_viewable() and w.winfo_width() > 50:
                    seen["dialog"], seen["main"] = centre(w), centre(app)
                    w.event_generate("<Escape>")
                    return
            app.after(50, look)
        app.after(200, look)
        app.ask("Hello", "A test message.", ok="OK", cancel="Cancel")
        (dx, dy), (mx, my) = seen["dialog"], seen["main"]
        self.assertLessEqual(abs(dx - mx), 15)
        self.assertLessEqual(abs(dy - my), 60)

    def test_enter_never_confirms_a_destructive_choice(self):
        app = self.app
        app.ask = h.cp.FogRoulette.ask.__get__(app)
        state = {}

        def press():
            for w in app.winfo_children():
                if isinstance(w, tk.Toplevel) and w.winfo_viewable():
                    w.event_generate("<Return>")
                    app.update()
                    state["open"] = bool(w.winfo_exists())
                    if w.winfo_exists():
                        w.event_generate("<Escape>")
                    return
            app.after(50, press)
        app.after(200, press)
        result = app.ask("Reset Progress", "Really?", ok="Reset", cancel="Cancel", danger=True)
        self.assertTrue(state.get("open"), "Enter closed a destructive dialog")
        self.assertFalse(result)
        state.clear()
        app.after(200, press)
        self.assertTrue(app.ask("Info", "Normal message", ok="OK", cancel="Cancel"),
                        "Enter confirms a normal dialog")


class LoadingWindow(unittest.TestCase):
    """The loading window shows the finer start-up steps."""

    def test_steps_name_the_locations_and_pictures(self):
        h.reset_data()
        a = h.folder("Killers", ["The Trapper", "The Wraith"])
        b = h.folder("Survivors", ["Meg"])
        h.write_state(folders=[a, b])
        h.close(h.start())                           # so there are character files to read
        seen = []
        original = h.cp.widgets.Splash.step

        def step(splash):
            """Records every text the loading window shows."""
            original(splash)
            seen.append(splash.app.loading_state()[1])
        h.cp.widgets.Splash.step = step
        try:
            app = h.start()
        finally:
            h.cp.widgets.Splash.step = original
        try:
            text = "\n".join(seen)
            self.assertIn("Reading locations\u2026  1 / 2  \u00b7  Killers", text)
            self.assertIn("Reading locations\u2026  2 / 2  \u00b7  Survivors", text)
            self.assertIn("Matching characters\u2026", text)
            steps = ("Reading settings", "Reading characters\u2026  1 / 2", "Reading lists",
                     "Reading save files\u2026  3 / 3  \u00b7  Checkpoint Roulette",
                     "Reading statistics\u2026  2 / 3  \u00b7  Matchpoint Roulette", "Building the window",
                     "Preparing gamemodes\u2026  1 / 3  \u00b7  Roulette", "Reading locations", "Matching characters")
            places = [text.find(s) for s in steps]
            self.assertNotIn(-1, places, steps)
            self.assertEqual(places, sorted(places), "in this order")
            self.assertLess(text.index("Reading locations"), text.index("Matching characters"))
            self.assertIsNone(app.loading_detail, "the finer steps end with the pictures")
            app.thumb_total, app.thumb_done, app.thumb_last = 3, 1, "The Wraith"
            self.assertTrue(app.loading_state()[1].endswith("\u00b7  The Wraith"))
        finally:
            h.close(app)


if __name__ == "__main__":
    unittest.main(verbosity=2)
