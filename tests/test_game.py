"""Playing: rolling, completing, lives, the pop-ups and resetting."""
import unittest

import helpers as h


class Game(unittest.TestCase):
    def setUp(self):
        h.reset_data()
        self.pics = h.folder("Killers", ["Alpha", "Bravo", "Charlie"])
        h.write_state(folders=[self.pics], lives_enabled=True, lives_max=2)
        self.app = h.start(answer=False)

    def tearDown(self):
        h.close(self.app)

    def test_roll_never_picks_a_completed_character(self):
        app = self.app
        h.select(app, h.cid("01 Alpha.png"))
        app.mode.mark_completed()
        for _ in range(4):
            self.assertNotEqual(h.roll(app), h.cid("01 Alpha.png"))

    def test_complete_and_undo(self):
        app = self.app
        h.select(app, h.cid("02 Bravo.png"))
        app.mode.complete_action()
        self.assertIn(h.cid("02 Bravo.png"), app.done_set())
        self.assertEqual(app.mode.complete_button.text, "Undo Won")
        app.mode.complete_action()
        self.assertNotIn(h.cid("02 Bravo.png"), app.done_set())

    def test_congratulations_only_when_still_true(self):
        app = self.app
        app.completed.update({h.cid("01 Alpha.png"), h.cid("02 Bravo.png")})
        h.select(app, h.cid("03 Charlie.png"))
        app.mode.mark_completed()
        app.mode.undo_completed()                              # changed one's mind straight away
        h.pump(app, 70)
        self.assertNotIn("Congratulations", app.ask.titles)
        app.mode.mark_completed()
        h.pump(app, 70)
        self.assertIn("Congratulations", app.ask.titles)

    def test_double_click_completes_like_the_button(self):
        self.app.mode.set_pick_and_roll(True)            # cards can be clicked
        app = self.app
        played = []
        app.sound.play = lambda kind, *a: played.append(kind)
        app.completed.update({h.cid("01 Alpha.png"), h.cid("02 Bravo.png")})
        app.mode.toggle_completed(h.cid("03 Charlie.png"))               # double-click on the last card
        self.assertIn(h.cid("03 Charlie.png"), app.done_set())
        self.assertEqual(played, ["won"])
        self.assertTrue(h.wait_until(app, lambda: "Congratulations" in app.ask.titles, 3))
        app.mode.toggle_completed(h.cid("03 Charlie.png"))               # and double-click undoes it
        self.assertNotIn(h.cid("03 Charlie.png"), app.done_set())

    def test_completion_switched_off(self):
        app = self.app
        h.select(app, h.cid("01 Alpha.png"))
        app.mode.set_completion_enabled(False)
        self.assertTrue(app.mode.complete_button.enabled, "Won! works without completion")
        self.assertEqual(app.mode.complete_button.text, "Won!")
        self.assertFalse(app.mode.stats.enabled)                  # greyed out, still there
        self.assertTrue(app.mode.stats.winfo_ismapped())
        app.mode.mark_completed()
        self.assertEqual(app.done_set(), set(), "only the win is recorded")
        self.assertEqual([g["result"] for g in app.games], ["won"])

    def test_lives_and_game_lost(self):
        app = self.app
        app.mode.lose_life()
        self.assertEqual(app.mode.lives_left(), 2, "Lost! needs a selected character")
        self.assertFalse(app.mode.lost_button.enabled)
        h.select(app, h.cid("02 Bravo.png"))
        app.mode.lose_life()
        self.assertEqual(app.mode.lives_left(), 1)
        self.assertTrue(app.mode.lost_button.enabled)
        app.mode.lose_life()
        self.assertEqual(app.mode.lives_left(), 0)
        self.assertFalse(app.mode.lost_button.enabled)
        self.assertTrue(h.wait_until(app, lambda: "Game Lost" in app.ask.titles, 3))
        self.assertEqual(app.mode.lost, 2, "Dismiss changes nothing")

    def test_game_lost_reset(self):
        app = self.app
        app.ask.answer = lambda title: title == "Game Lost"     # choose Reset
        h.select(app, h.cid("01 Alpha.png"))
        app.mode.mark_completed()
        app.mode.lose_life()
        app.mode.lose_life()
        h.wait_until(app, lambda: "Game Lost" in app.ask.titles, 3)
        h.pump(app, 5)
        self.assertEqual(app.mode.lost, 0)
        self.assertEqual(app.done_set(), set())

    def test_game_lost_still_shows_when_rolling_right_away(self):
        app = self.app
        h.select(app, h.cid("02 Bravo.png"))
        app.mode.lose_life()
        app.mode.lose_life()
        app.start_roll()                                      # within the moment before the pop-up
        self.assertTrue(h.wait_until(app, lambda: "Game Lost" in app.ask.titles, 15))

    def test_reset_progress(self):
        app = self.app
        app.ask.answer = True
        h.select(app, h.cid("01 Alpha.png"))
        app.mode.mark_completed()
        app.mode.lose_life()
        app.mode.reset_progress()
        self.assertEqual(app.done_set(), set())
        self.assertEqual(app.mode.lost, 0)

    def test_shortcut_buttons(self):
        app = self.app
        app.mode.toggle_shortcut("lives")
        self.assertFalse(app.mode.lives_enabled)
        self.assertFalse(app.mode.lost_button.enabled)
        app.mode.toggle_shortcut("lives")
        self.assertTrue(app.mode.lives_enabled)
        app.mode.toggle_shortcut("completion")
        self.assertFalse(app.mode.completion_enabled)
        app.mode.toggle_shortcut("completion")
        self.assertTrue(app.mode.completion_enabled)


if __name__ == "__main__":
    unittest.main(verbosity=2)
