"""The big menus of the drop-down buttons: gamemode, list and the list filter of Statistics."""
import unittest

import helpers as h


class DropDowns(unittest.TestCase):
    def setUp(self):
        h.reset_data()
        self.pics = h.folder("Killers", ["Alpha", "Bravo", "Charlie"])
        h.write_state(folders=[self.pics])
        self.app = h.start(answer=False)
        self.app.geometry("1280x800+20+20")
        h.pump(self.app, 10)

    def tearDown(self):
        h.close(self.app)

    def opened(self, button):
        """Presses a drop-down button and returns its menu."""
        button.command()
        h.pump(self.app, 5)
        return self.app.dropdown

    def click(self, menu, row):
        """A real mouse click on a row."""
        y = menu.tops[row] + menu.row_h // 2 - int(menu.canvas.canvasy(0))
        for event in ("<ButtonPress-1>", "<ButtonRelease-1>"):
            menu.canvas.event_generate(event, x=40, y=y)
        h.pump(self.app, 5)

    def test_as_big_as_the_button(self):
        app = self.app
        for button in (app.mode_button, app.list_button):
            menu = self.opened(button)
            self.assertEqual(menu.winfo_width(), button.winfo_width())
            self.assertEqual(menu.row_h, button.winfo_height())
            self.assertEqual(menu.winfo_rootx(), button.winfo_rootx())
            self.assertGreater(menu.winfo_rooty(), button.winfo_rooty() + button.winfo_height())
            menu.close()

    def test_choosing_with_the_mouse(self):
        app = self.app
        menu = self.opened(app.mode_button)
        self.assertEqual([e[2] for e in menu.entries], [True, False, False], "a check mark on the open one")
        self.click(menu, 1)
        self.assertEqual(app.mode.key, "matchpoint")
        self.assertFalse(menu.winfo_exists())
        self.assertIsNone(app.grab_current())
        lid = app.create_list("Mine", [])
        menu = self.opened(app.list_button)
        self.assertEqual([e and (e[0], e[3]) for e in menu.entries],
                         [("All Characters", "3"), ("Killers", "3"), ("Mine", "0"), None,
                          ("Manage Lists\u2026", "")])
        self.click(menu, 2)
        self.assertEqual(app.active_list, lid)

    def test_a_click_next_to_it_and_escape_only_close_it(self):
        app = self.app
        menu = self.opened(app.mode_button)
        menu.event_generate("<ButtonPress-1>", x=5, y=-100)
        self.assertFalse(menu.winfo_exists())
        menu = self.opened(app.mode_button)
        menu.on_key(type("Event", (), {"keysym": "Escape"})())
        self.assertFalse(menu.winfo_exists())
        self.assertEqual((app.mode.key, app.grab_current()), ("roulette", None))

    def test_keyboard(self):
        app = self.app
        menu = self.opened(app.mode_button)
        for key in ("Down", "Down", "Down", "Down", "Return"):       # begins at the open one, stops at the end
            menu.on_key(type("Event", (), {"keysym": key})())
        self.assertEqual(app.mode.key, "checkpoint")

    def test_many_lists_scroll(self):
        app = self.app
        lids = [app.create_list(f"List {i}", []) for i in range(30)]
        app.switch_list(lids[-1])
        menu = self.opened(app.list_button)
        self.assertLessEqual(menu.winfo_rooty() + menu.winfo_height(),
                             app.winfo_rooty() + app.winfo_height(), "never longer than the window")
        self.assertIn(menu.canvas, app.scroll_areas)
        self.assertGreater(menu.canvas.canvasy(0), 0, "the open list is visible")
        event = type("Event", (), {"x_root": menu.winfo_rootx() + 20, "y_root": menu.winfo_rooty() + 60})()
        self.assertIs(app.scroll_target(event), menu.canvas)
        app.scroll_under_mouse(-500, event)
        h.pump(app, 3)
        self.assertEqual(menu.canvas.canvasy(0), 0)
        self.click(menu, 0)
        self.assertEqual(app.active_list, "main")
        self.assertIsNot(app.scroll_target(event), menu.canvas)

    def test_statistics_filter_keeps_the_window_modal(self):
        app = self.app
        app.open_history()
        h.pump(app, 10)
        menu = self.opened(app.history_filter_button)
        self.assertIs(app.grab_current(), menu)
        self.click(menu, 0)
        self.assertIsNone(app.history_filter)
        self.assertIs(app.grab_current(), app.history_win)
        app.history_win.destroy()


if __name__ == "__main__":
    unittest.main(verbosity=2)
