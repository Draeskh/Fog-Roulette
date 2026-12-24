"""Scrolling with the mouse wheel and the touchpad: the area under the mouse scrolls.

Windows may hand a wheel event to a different widget than the one under the mouse (the one with
the keyboard focus, depending on the Tk version). These tests send the events to a "wrong"
widget on purpose and check that the right area scrolls anyway, and that the wheel over a
scrollbar scrolls exactly once.
"""
import tkinter as tk
import unittest

import helpers as h


def centre_of(widget):
    widget.update_idletasks()
    return (widget.winfo_rootx() + widget.winfo_width() // 2,
            widget.winfo_rooty() + widget.winfo_height() // 2)


def wheel(app, receiver, over, delta=-120):
    """A wheel turn (delta -120 = one notch down) that `receiver` gets while the mouse is over
    the widget `over`."""
    x, y = centre_of(over)
    receiver.event_generate("<MouseWheel>", delta=delta, rootx=x, rooty=y, x=1, y=1)
    app.update()


class Scrolling(unittest.TestCase):
    def setUp(self):
        h.reset_data()
        pics = h.folder("Many", [f"Character {i}" for i in range(1, 61)])   # a long grid
        h.write_state(folders=[pics])
        self.app = h.start()

    def tearDown(self):
        h.close(self.app)

    def test_grid_scrolls_wherever_the_event_arrives(self):
        app = self.app
        self.assertGreater(app.grid_height, app.grid_canvas.winfo_height(), "grid too short")
        top = app.grid_canvas.yview()[0]
        wheel(app, app.headline_label, app.grid_canvas)        # event at another widget
        self.assertGreater(app.grid_canvas.yview()[0], top, "the grid did not scroll down")
        down = app.grid_canvas.yview()[0]
        wheel(app, app.portrait, app.grid_canvas, delta=120)   # and back up
        self.assertLess(app.grid_canvas.yview()[0], down)

    def test_settings_scroll_under_the_mouse(self):
        app = self.app
        app.open_settings()
        app.show_settings_tab("characters")
        h.pump(app, 8)
        canvas = app.settings_canvas
        if canvas.yview() == (0.0, 1.0):
            self.skipTest("the Settings page fits this screen: nothing to scroll")
        page = app.settings_pages["characters"]
        wheel(app, page, page)                                  # over the page content
        self.assertGreater(canvas.yview()[0], 0.0, "Settings did not scroll over its content")
        canvas.yview_moveto(0)
        app.update()
        wheel(app, app.settings_win, page)                      # event at the window (focus)
        self.assertGreater(canvas.yview()[0], 0.0, "Settings did not scroll (event at window)")
        canvas.yview_moveto(0)
        app.update()
        wheel(app, app.settings_sb, app.settings_sb)            # over the scrollbar: once
        by_scrollbar = canvas.yview()[0]
        canvas.yview_moveto(0)
        app.update()
        wheel(app, page, page)
        self.assertAlmostEqual(by_scrollbar, canvas.yview()[0], places=6,
                               msg="the scrollbar scrolls a different distance (twice?)")
        app.settings_win.destroy()
        h.pump(app, 3)

    def test_a_click_gives_the_window_the_keyboard_focus(self):
        app = self.app
        app.open_settings()
        h.pump(app, 5)
        app.focus_force()                                       # focus somewhere else
        app.update()
        page = app.settings_pages[app.settings_tab]
        app.on_any_press(type("E", (), {"widget": page})())     # a click on the Settings page
        app.update()
        self.assertIs(app.focus_get().winfo_toplevel(), app.settings_win)
        app.settings_win.destroy()
        h.pump(app, 3)

    def test_small_touchpad_steps_add_up(self):
        app = self.app
        top = app.grid_canvas.yview()[0]
        for _ in range(4):                                      # 4 x 30 = one notch
            wheel(app, app.grid_canvas, app.grid_canvas, delta=-30)
        self.assertGreater(app.grid_canvas.yview()[0], top)

    def test_excluded_window_scrolls(self):
        app = self.app
        for name in list(app.characters)[:40]:
            app.archive_character(name)
        app.open_archive()
        h.pump(app, 8)
        canvas = app.archive_canvas
        if canvas.yview() == (0.0, 1.0):
            self.skipTest("the Excluded list fits this screen")
        start = canvas.yview()[0]
        wheel(app, app.headline_label, canvas)
        self.assertGreater(canvas.yview()[0], start)
        app.archive_win.destroy()
        h.pump(app, 3)


class EveryWindow(unittest.TestCase):
    """Every window with a scrolling list must be registered (register_scroll in grid.py),
    or the wheel and touchpad do not reach it. This once broke the new History window."""

    def setUp(self):
        h.reset_data()
        pics = h.folder("Many", [f"Character {i}" for i in range(1, 41)])
        h.write_state(folders=[pics])
        self.app = h.start(answer=False)

    def tearDown(self):
        h.close(self.app)

    def scrolling_canvases(self, top):
        """The canvases in window top that have a scrollbar."""
        out, todo = [], [top]
        while todo:
            w = todo.pop()
            todo.extend(w.winfo_children())
            if w.winfo_class() == "Canvas" and str(w.cget("yscrollcommand")):
                out.append(w)
        return out

    def check(self, top):
        canvases = self.scrolling_canvases(top)
        self.assertTrue(canvases, f"no scrolling list found in {top.title()}")
        for c in canvases:
            self.assertIn(c, self.app.scroll_areas,
                          f"{top.title()}: a scrolling list is not registered (register_scroll)")

    def test_settings_excluded_and_history_are_registered(self):
        app = self.app
        app.open_settings()
        h.pump(app, 5)
        self.check(app.settings_win)
        app.settings_win.destroy()
        h.pump(app, 3)
        app.open_archive()
        h.pump(app, 5)
        self.check(app.archive_win)
        app.archive_win.destroy()
        h.pump(app, 3)
        app.open_history()
        h.pump(app, 5)
        self.check(app.history_win)
        app.history_win.destroy()
        h.pump(app, 3)

    def test_history_window_scrolls_under_the_mouse(self):
        app = self.app
        for name in app.characters[:30]:                  # enough rows to scroll
            h.select(app, name)
            app.mode.mark_completed()
        app.open_history()
        h.pump(app, 8)
        canvas = app.history_canvas
        self.assertNotEqual(canvas.yview(), (0.0, 1.0), "the list should be longer than its view")
        row = app.history_inner.winfo_children()[0]
        wheel(app, app.history_win, row)                   # event at the window, mouse over a row
        self.assertGreater(canvas.yview()[0], 0.0, "the History list did not scroll")
        app.history_win.destroy()
        h.pump(app, 3)

    def test_list_editor_is_registered(self):
        app = self.app
        seen = []

        def look():
            for top in [w for w in app.winfo_children() if isinstance(w, tk.Toplevel)]:
                seen.append(all(c in app.scroll_areas for c in self.scrolling_canvases(top)))
                top.destroy()
        app.after(800, look)
        app.edit_list_dialog(app.create_list("Some", []))
        self.assertEqual(seen, [True])


if __name__ == "__main__":
    unittest.main(verbosity=2)
