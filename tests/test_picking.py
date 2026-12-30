"""How characters are chosen: rolling, in order or freely; Free Picking While Rolling."""
import unittest

import helpers as h


class Picking(unittest.TestCase):
    def setUp(self):
        h.reset_data()
        h.write_state(folders=[h.folder("Killers", ["Alpha", "Bravo", "Charlie", "Delta"])])
        self.open()

    def tearDown(self):
        h.close(self.app)

    def open(self):
        """Starts the app; self.c: the character ids in order, self.played: the sounds."""
        self.app = h.start(answer=False)
        self.c, self.played = list(self.app.list_members()), []
        self.app.sound.play = lambda event, *a, **k: self.played.append(event)

    def click(self, n):
        """A real click on card number n (1 = the first)."""
        app = self.app
        x0, y0 = app.cell_xy(app.grid_names.index(self.c[n - 1]))
        app.on_grid_click(type("Event", (), {"x": x0 + 60, "y": y0 + 60, "x_root": 0, "y_root": 0})())

    def turn(self):
        """The number of the selected character, or None."""
        return self.c.index(self.app.current) + 1 if self.app.current else None

    def goes_on_to(self, n):
        """Does the app select character n by itself? It must not be selected already: then the test
        would pass or fail depending on how fast the computer is."""
        self.assertNotEqual(self.turn(), n, "selected already, so there is nothing to wait for")
        return h.wait_until(self.app, lambda: self.turn() == n, 6)

    def shortcut(self):
        """A real click on the button in the lower left corner of the portrait."""
        view = self.app.portrait
        x0, y0, x1, y1 = view.short_rects["pick"]
        view.on_click(type("Event", (), {"x": (x0 + x1) // 2, "y": (y0 + y1) // 2})())

    def test_the_shortcut_goes_round(self):
        app, mode = self.app, self.app.mode
        self.assertEqual((mode.picking, mode.pick_and_roll), ("roll", False), "the default")
        self.shortcut()
        self.assertEqual((mode.picking, self.turn()), ("order", 1), "in order: begins with the first")
        self.assertEqual((mode.roll_button.text, mode.roll_button.enabled), ("Next", True))
        self.shortcut()
        self.assertEqual((mode.picking, mode.roll_button.enabled), ("free", False))
        self.shortcut()
        self.assertEqual((mode.picking, mode.roll_button.enabled), ("roll", True))
        self.assertEqual([p for p in self.played if p.startswith("pick")], ["pick_order", "pick_free", "pick_roll"])
        self.assertEqual(app.modes["matchpoint"].picking, "roll", "every gamemode has its own")

    def test_clicks_while_rolling(self):
        app, mode = self.app, self.app.mode
        self.assertNotIn("Click", app.hint_label.cget("text"))
        self.click(2)
        self.assertIsNone(self.turn())
        self.assertEqual(self.played, ["locked"])
        h.roll(app)
        mode.mark_completed()
        done = self.turn()
        h.roll(app)
        self.click(done)
        self.assertEqual(self.turn(), done, "a completed one, to take its win back")
        mode.set_pick_and_roll(True)
        self.assertIn("Click", app.hint_label.cget("text"))
        other = done % 4 + 1
        self.click(other)
        self.assertEqual(self.turn(), other)
        self.assertTrue(mode.can_roll())

    def test_free_picking(self):
        mode = self.app.mode
        mode.set_picking("free")
        self.click(3)
        self.assertEqual(self.turn(), 3)
        mode.on_space()
        self.assertFalse(self.app.rolling)

    def test_in_order(self):
        app, mode = self.app, self.app.mode
        mode.set_picking("order")
        mode.mark_completed()
        self.assertTrue(self.goes_on_to(2))
        app.undo_last()
        self.assertEqual((self.turn(), mode.completed), (1, set()), "Undo goes back to it")
        mode.mark_completed()
        app.undo_last()                              # before it went on
        h.pump(app, 150)
        self.assertEqual(self.turn(), 1)
        mode.mark_completed()
        mode.on_space()
        self.assertEqual(self.turn(), 2, "Space does not wait")
        self.click(4)
        self.assertEqual(self.turn(), 2)
        self.click(1)
        self.assertEqual((self.turn(), mode.roll_button.enabled), (1, True))
        mode.roll_button.command()
        self.assertEqual(self.turn(), 2)
        for n in (3, 4):
            mode.mark_completed()
            self.assertTrue(self.goes_on_to(n))
        mode.mark_completed()
        self.assertTrue(h.wait_until(app, lambda: "Congratulations" in app.ask.titles, 5))
        mode.reset_run()
        self.assertEqual(self.turn(), 1)

    def test_next_skips_at_any_time(self):
        app, mode = self.app, self.app.mode
        mode.set_picking("order")
        for n in (2, 3, 4, 1, 2):                    # after the last one the first again
            self.assertTrue(mode.roll_button.enabled)
            mode.roll_button.command()
            self.assertEqual(self.turn(), n)
        mode.mark_completed()
        self.assertTrue(self.goes_on_to(3), "after a win on from here, not back to 1")
        app.open_settings()
        h.pump(app, 5)
        app.settings_win.destroy()
        h.pump(app, 30)
        self.assertEqual(self.turn(), 3, "closing Settings does not go back")
        mode.mark_completed()
        self.assertTrue(self.goes_on_to(4))
        mode.mark_completed()
        self.assertTrue(self.goes_on_to(1), "the one that was skipped")
        app.update_buttons()
        self.assertFalse(mode.roll_button.enabled, "no other one is left")

    def test_next_is_only_blocked_by_the_padlock(self):
        app = self.app
        for key in ("matchpoint", "checkpoint"):
            app.switch_mode(key)
            mode = app.mode
            mode.set_picking("order")
            mode.on_space()
            self.assertEqual(self.turn(), 2, key)
            mode.lose_life()
            self.assertTrue(mode.roll_button.enabled)
            mode.toggle_shortcut("required")
            self.assertFalse(mode.roll_button.enabled)
            mode.on_space()
            self.assertEqual(self.turn(), 2)
            mode.toggle_shortcut("required")
            self.assertTrue(mode.roll_button.enabled)
            mode.on_space()
            self.assertEqual(self.turn(), 3)

    def test_checkpoint_loss_after_skipping(self):
        app = self.app
        app.switch_mode("checkpoint")
        mode = app.mode
        mode.set_picking("order")
        mode.on_space()                              # 1 is skipped
        for n in (3, 4):
            mode.mark_completed()
            self.assertTrue(self.goes_on_to(n))
        mode.lose_life()
        self.assertTrue(self.goes_on_to(2), "the first one that was lost, not the skipped one")
        mode.lose_life()
        h.pump(app, 120)
        self.assertEqual(self.turn(), 2, "nothing lost: it stays")

    def test_in_order_follows_the_sorting(self):
        app, mode = self.app, self.app.mode
        mode.set_picking("order")
        app.set_sort("name", True)                   # Delta, Charlie, Bravo, Alpha
        self.assertEqual(self.turn(), 4, "sorted another way: its first one")
        mode.mark_completed()
        self.assertTrue(self.goes_on_to(3))
        app.set_sort("name", False)
        self.assertEqual(self.turn(), 1)
        mode.mark_completed()
        self.assertTrue(self.goes_on_to(2))
        app.set_sort("open", True)                   # completed ones first, then 3, 2
        self.assertEqual(self.turn(), 3)
        mode.mark_completed()
        self.assertTrue(self.goes_on_to(2))
        mode.set_completion_enabled(False)
        app.set_sort("number", True)
        self.assertEqual(self.turn(), 2, "nothing gets completed: it stays, and goes on from there")
        mode.mark_completed()
        self.assertTrue(self.goes_on_to(1))

    def test_the_padlock_keeps_the_character_when_sorting(self):
        app = self.app
        app.switch_mode("checkpoint")
        app.mode.set_picking("order")
        app.mode.mark_completed()
        self.assertTrue(self.goes_on_to(2))
        app.mode.set_completion_required(True)
        app.set_sort("number", True)
        self.assertEqual(self.turn(), 2, "the padlock keeps it")
        app.mode.mark_completed()
        self.assertTrue(self.goes_on_to(4))

    def test_in_order_without_completion_progress(self):
        app, mode = self.app, self.app.mode
        mode.set_completion_enabled(False)
        mode.set_picking("order")
        for n in (2, 3, 4, 1):
            mode.mark_completed()
            self.assertTrue(self.goes_on_to(n), n)
        mode.lose_life()
        h.pump(app, 120)
        self.assertEqual(self.turn(), 1, "after a loss the same one again")

    def test_matchpoint_goes_on_when_all_wins_are_there(self):
        app = self.app
        app.switch_mode("matchpoint")
        app.mode.set_picking("order")
        app.mode.mark_completed()
        h.pump(app, 120)
        self.assertEqual(self.turn(), 1)
        app.mode.mark_completed()
        app.mode.mark_completed()
        self.assertTrue(self.goes_on_to(2))

    def test_checkpoint_goes_back_after_a_loss(self):
        app = self.app
        app.switch_mode("checkpoint")
        mode = app.mode
        mode.change_distance(-3)                     # 2 characters
        h.roll(app)
        rolled = self.turn()
        mode.lose_life()
        mode.set_completion_required(True)
        mode.set_picking("order")
        self.assertEqual(self.turn(), rolled, "the padlock keeps it")
        mode.set_completion_required(False)
        mode.reset_run()
        self.assertEqual(self.turn(), 1)
        for n in (2, 3, 4):
            mode.mark_completed()
            self.assertTrue(self.goes_on_to(n))
        mode.lose_life()                             # 3 is open again
        self.assertTrue(self.goes_on_to(3))
        app.undo_last()
        self.assertEqual((self.turn(), len(mode.completed)), (4, 3))
        mode.set_completion_required(True)
        mode.lose_life()
        h.pump(app, 120)
        self.assertEqual(self.turn(), 4, "padlock: stays until it won")
        mode.mark_completed()
        self.assertTrue(self.goes_on_to(3))

    def test_kept_after_a_restart_and_chosen_in_settings(self):
        app = self.app
        app.settings_tab = "gameplay"
        app.open_settings()
        h.pump(app, 5)
        buttons = app.mode_widgets["checkpoint", "picking"]
        buttons["order"].command()
        app.mode_widgets["checkpoint", "pick_and_roll"].command()
        self.assertEqual([k for k, b in buttons.items() if b.kind == "primary"], ["order"])
        app.settings_win.destroy()
        app.switch_mode("checkpoint")
        self.assertEqual(self.turn(), 1, "opened: the first one is selected")
        h.close(app)
        self.open()
        self.assertEqual((self.app.mode.picking, self.app.mode.pick_and_roll, self.turn()), ("order", True, 1))
        self.assertEqual(self.app.modes["roulette"].picking, "roll")


if __name__ == "__main__":
    unittest.main(verbosity=2)
