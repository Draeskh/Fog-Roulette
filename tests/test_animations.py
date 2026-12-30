"""The animations of the big portrait: every one of them, when they play, and the choice."""
import unittest

import helpers as h
from fogroulette import animations as an


class Animations(unittest.TestCase):
    def setUp(self):
        h.reset_data()
        self.pics = h.folder("Killers", ["Alpha", "Bravo", "Charlie"])
        h.write_state(folders=[self.pics])
        self.app = h.start(answer=False)
        self.view = self.app.portrait
        self.alpha, self.bravo, self.charlie = (h.cid(f) for f in (
            "01 Alpha.png", "02 Bravo.png", "03 Charlie.png"))

    def tearDown(self):
        h.close(self.app)

    def click(self, char):
        """A click on the card of a character."""
        x0, y0 = self.app.cell_xy(self.app.grid_names.index(char))
        self.app.on_grid_click(type("Event", (), {"x": x0 + 60, "y": y0 + 60, "x_root": 0, "y_root": 0})())

    def test_every_choice_exists_and_ends_like_the_normal_portrait(self):
        keys = [k for choices, _ in an.CHOICES.values() for k, _ in choices]
        self.assertEqual({k for k in keys if k not in ("confetti", "off")}, set(an.EFFECTS) | set(an.TICK_EFFECTS))
        h.select(self.app, self.alpha)
        for key, (effect, seconds) in an.EFFECTS.items():
            self.view.animate(key)
            stage = self.view.player.stage
            for t in (0, .1, .3, .5, .7, .9):
                self.assertEqual(effect(stage, t).size, stage.back.size, (key, t))
            last = an.ImageChops.difference(effect(stage, .9999), stage.full).convert("L")
            self.assertLess(last.getextrema()[1], 12, key)
            self.assertLess(seconds, 2.5)
        self.view.player.stop()
        self.assertEqual(self.view.find_withtag("anim"), ())

    def test_a_click_plays_the_quick_version_and_it_goes_away(self):
        self.app.mode.set_pick_and_roll(True)            # cards can be clicked
        app, view, played = self.app, self.view, []
        app.sound.play = lambda event, *_a, **_k: played.append(event)
        self.click(self.alpha)
        self.assertEqual((view.player.key, played), ("shockwave", ["select"]))
        order = view.find_all()
        self.assertGreater(order.index(view.find_withtag("anim")[0]),
                           max(order.index(i) for i in view.find_withtag("base")))
        self.assertLess(order.index(view.find_withtag("anim")[0]), order.index(view.find_withtag("ui")[-1]))
        view.set_short_hover("lives")                        # drawn again: the animation goes on
        self.assertTrue(view.player.running)
        self.click(self.bravo)                               # another one: a new animation
        self.assertEqual(view.anim_for[0], self.bravo)
        self.assertEqual(len(view.find_withtag("anim")), 1)
        self.assertTrue(h.wait_until(app, lambda: not view.player.running, 3))
        self.assertEqual(view.find_withtag("anim"), ())
        self.assertLess(app.animate("select", quick=True), app.animate("select"))
        self.click(self.bravo)
        app.mode.mark_completed()
        app.undo_last()
        self.assertFalse(view.player.running, "undone: the green animation stops")

    def test_a_roll_and_a_win(self):
        app, view, played = self.app, self.view, []
        play = view.player.play
        # What was started counts: on a busy PC one app.update() can last a whole animation,
        # and then it is over before the test looks.
        view.player.play = lambda key, *args, **more: played.append(key) or play(key, *args, **more)
        app.start_roll()
        self.assertTrue(h.wait_until(app, lambda: not app.rolling, 60), "the roll ends")
        self.assertEqual(played, ["shockwave"])
        app.mode.mark_completed()
        self.assertEqual(played, ["shockwave", "embers"])

    def test_lost(self):
        app, view = self.app, self.view
        h.select(app, self.alpha)
        app.mode.lose_life()
        self.assertEqual(view.player.key, "hit")
        app.undo_last()
        self.assertFalse(view.player.running)
        app.lost_animation = "off"
        app.mode.lose_life()
        self.assertFalse(view.player.running)
        app.lost_animation = "crack"
        app.switch_mode("matchpoint")
        h.select(app, self.alpha)
        app.mode.set_losses_cost_wins(True)
        app.mode.mark_completed()
        app.mode.lose_life()
        self.assertFalse(view.player.running, "the loss only took a win: just the wins bar moves")
        app.mode.lose_life()
        self.assertEqual(view.player.key, "crack", "lost at 0 wins")

    def test_confetti_and_off(self):
        self.app.mode.set_pick_and_roll(True)            # cards can be clicked
        app, view = self.app, self.view
        app.select_animation = app.complete_animation = "confetti"
        self.click(self.alpha)
        self.assertEqual(view.find_withtag("confetti"), (), "as in earlier versions")
        app.mode.mark_completed()
        self.assertTrue(view.find_withtag("confetti"))
        view.delete("confetti")
        app.select_animation = app.complete_animation = "off"
        self.click(self.bravo)
        app.mode.mark_completed()
        self.assertEqual((view.find_withtag("confetti"), view.player.running), ((), False))

    def test_chosen_in_settings_and_kept(self):
        app = self.app
        app.settings_tab = "appearance"
        app.open_settings()
        h.pump(app, 5)
        app.anim_buttons["complete"].command()
        menu = app.dropdown
        self.assertEqual([e[0] for e in menu.entries], [n for _, n in an.COMPLETE_ANIMATIONS])
        menu.choose(1)
        self.assertEqual(app.complete_animation, "stamp")
        self.assertIn("Stamp", app.anim_buttons["complete"].text)
        self.assertEqual(app.anim_player.key, "stamp", "the preview")
        app.anim_buttons["complete"].command()
        app.dropdown.choose(4)                               # Confetti (Legacy)
        self.assertEqual(app.complete_animation, "confetti")
        self.assertTrue(app.anim_preview.find_withtag("confetti"), "it has a preview too")
        h.wait_until(app, lambda: not app.anim_preview.find_withtag("confetti"), 4)
        self.assertEqual(app.anim_preview.find_withtag("confetti"), ())
        app.anim_buttons["complete"].command()
        app.dropdown.choose(1)
        app.settings_win.destroy()                           # in the middle of it
        h.pump(app, 20)
        h.close(app)
        state = h.read_json(h.cp.STATE_FILE)
        self.assertEqual((state["select_animation"], state["complete_animation"]), ("shockwave", "stamp"))
        h.write_json(h.cp.STATE_FILE, dict(state, select_animation="nonsense"))
        self.app = app = h.start()
        self.assertEqual((app.select_animation, app.complete_animation), ("shockwave", "stamp"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
