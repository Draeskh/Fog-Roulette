"""Checkpoint Roulette: checkpoints, losses, the options, Undo and what is saved."""
import unittest

import helpers as h

NAMES = [f"C{i:02d}" for i in range(1, 13)]


class Checkpoint(unittest.TestCase):
    def setUp(self):
        h.reset_data()
        h.write_state(folders=[h.folder("Killers", NAMES)], gamemode="checkpoint")
        self.open()

    def tearDown(self):
        h.close(self.app)

    def open(self):
        """Starts the app; self.c: the character ids in order, self.played: the sounds."""
        self.app = h.start(answer=False)
        self.mode, self.c = self.app.mode, [h.cid(f"{i:02d} {n}.png") for i, n in enumerate(NAMES, 1)]
        self.played = []
        self.app.sound.play = lambda event, *a, **k: self.played.append(event)

    def win(self, *numbers):
        for n in numbers:
            h.select(self.app, self.c[n - 1])
            self.mode.mark_completed()

    def lose(self, n):
        h.select(self.app, self.c[n - 1])
        self.mode.lose_life()

    def done(self):
        return sorted(self.c.index(x) + 1 for x in self.mode.completed)

    def test_fifth_win_sets_a_checkpoint_and_a_loss_goes_back_to_it(self):
        self.win(3, 1, 7, 2)
        self.assertEqual(self.mode.wins_bar(None), (4, 5))
        self.assertTrue(self.mode.risk_shown(self.c[0]))
        self.win(9)
        self.assertEqual(self.played[-1], "checkpoint")
        self.assertEqual(self.app.portrait.player.key, "flag")
        self.assertFalse(self.mode.risk_shown(self.c[0]))
        self.assertEqual(self.mode.wins_bar(None), (0, 5))
        self.win(10, 11)
        self.lose(12)
        self.assertEqual(self.done(), [1, 2, 3, 7, 9])
        self.assertEqual(self.played[-1], "progress_lost")
        self.lose(12)
        self.assertEqual(self.done(), [1, 2, 3, 7, 9], "nothing to lose: the checkpoint stays")
        self.assertEqual(self.played[-1], "lost")

    def test_undo_of_a_loss_and_of_the_win_that_set_a_checkpoint(self):
        app = self.app
        self.win(1, 2, 3, 4, 5)
        app.undo_last()
        self.assertEqual((self.done(), self.mode.check["saved"], len(self.mode.check["risk"])), ([1, 2, 3, 4], [], 4))
        before = self.mode.snapshot()
        self.lose(6)
        self.assertEqual(self.done(), [])
        app.undo_last()
        self.assertEqual(self.mode.snapshot(), before)
        self.assertEqual([g["result"] for g in app.games], ["won"] * 4)

    def test_undo_won_only_for_characters_at_risk(self):
        app = self.app
        self.win(1, 2, 3, 4, 5, 6)
        h.select(app, self.c[0])
        app.update_buttons()
        self.assertFalse(self.mode.complete_button.enabled)
        self.mode.complete_action()
        self.mode.on_double_click(self.c[0])
        self.assertEqual(self.done(), [1, 2, 3, 4, 5, 6])
        h.select(app, self.c[5])
        app.update_buttons()
        self.assertTrue(self.mode.complete_button.enabled)
        self.mode.complete_action()
        self.assertEqual(self.done(), [1, 2, 3, 4, 5])

    def test_reroll_at_any_time_unless_the_padlock_is_on(self):
        app, mode = self.app, self.mode
        mode.set_pick_and_roll(True)
        for _ in range(3):                           # off: roll after roll, without a match
            h.roll(app)
            self.assertTrue(mode.can_roll() and mode.roll_button.enabled)
        other = next(x for x in self.c if x != app.current)
        self.assertTrue(mode.can_select(other))
        mode.lose_life()
        self.assertTrue(mode.can_roll() and mode.can_select(other))
        mode.toggle_shortcut("required")
        self.assertEqual(self.played[-1], "lock_on")
        self.assertFalse(mode.can_roll() or mode.can_select(other) or mode.roll_button.enabled)
        mode.select_refused()
        self.assertEqual((self.played[-1], app.portrait.short_hover), ("locked", "required"))
        mode.lose_life()
        self.assertFalse(mode.can_roll(), "until it won")
        mode.toggle_shortcut("required")
        self.assertTrue(mode.can_roll())
        mode.toggle_shortcut("required")
        mode.mark_completed()
        self.assertTrue(mode.can_roll() and mode.can_select(other))
        h.roll(app)
        self.assertFalse(mode.can_roll(), "on: the next one as well, right after the roll")

    def test_losses_cost_checkpoints(self):
        self.mode.toggle_shortcut("cost_check")
        self.win(*range(1, 11))
        self.assertEqual(len(self.mode.check["saved"]), 2)
        self.lose(11)
        self.assertEqual(self.done(), [1, 2, 3, 4, 5])
        self.lose(11)
        self.lose(11)
        self.assertEqual(self.done(), [])

    def test_growing_distance_and_changing_the_number(self):
        app, mode = self.app, self.mode
        app.settings_tab = "gameplay"
        for _ in range(3):
            mode.change_distance(-1)                 # 2 characters
        self.win(1, 2)
        mode.toggle_shortcut("growing")
        self.assertEqual(mode.flags(), [(2, True), (5, False), (9, False)])
        self.win(3, 4)
        self.assertEqual(len(mode.check["saved"]), 1)
        self.win(5)
        self.assertEqual(len(mode.check["saved"]), 2)
        self.assertEqual(mode.stats.flags, [(2, True), (5, True), (9, False)])
        self.assertIn(5, mode.stats.lit, "the flag just reached lights up")
        mode.toggle_shortcut("growing")
        mode.change_distance(+2)                     # reached ones stay, 4 more to the next
        self.assertEqual(mode.flags(), [(2, True), (5, True), (9, False)])

    def test_own_checkpoints(self):
        app, mode = self.app, self.mode
        mode.set_growing(True)
        mode.toggle_shortcut("flag")
        self.assertFalse(mode.growing, "not both")
        mode.toggle_shortcut("place")
        self.assertEqual(mode.check["placed"], 0, "nothing to save yet")
        self.win(1, 2, 3, 4, 5, 6)
        self.assertEqual(mode.check["saved"], [], "none by itself")
        h.pump(app)
        x0, y0, x1, y1 = app.portrait.short_rects["place"]
        rects = app.portrait.short_rects
        self.assertLess(y1, min(rects["flag"][1], rects["growing"][1]), "above the shortcuts")
        self.assertEqual((x0, x1), (rects["growing"][0], rects["flag"][2]))
        self.assertEqual(rects["pick"][1], rects["required"][1], "the dice stay in the corner")
        app.portrait.event_generate("<Button-1>", x=(x0 + x1) // 2, y=(y0 + y1) // 2)
        h.pump(app)
        self.assertEqual((len(mode.check["saved"]), mode.own_left()), (1, 2))
        app.undo_last()
        self.assertEqual((len(mode.check["saved"]), mode.own_left()), (0, 3))
        mode.place_checkpoint()
        self.win(7)
        self.lose(8)
        self.assertEqual((self.done(), mode.own_left()), ([1, 2, 3, 4, 5, 6], 2))
        mode.reset_run()
        self.assertEqual((self.done(), mode.own_left()), ([], 3))

    def test_run_is_won_and_in_the_statistics(self):
        app, mode = self.app, self.mode
        self.win(1)
        self.lose(2)
        self.win(*range(1, 13))
        self.assertEqual(app.runs[-1]["result"], "won")
        self.assertEqual((app.runs[-1]["checkpoints"], app.runs[-1]["reopened"]), (2, 1))
        self.assertFalse(mode.risk_shown(self.c[11]), "won: nothing is at risk")
        self.assertTrue(h.wait_until(app, lambda: "Congratulations" in app.ask.titles, 5))
        app.open_history()
        app.show_history_view("runs")
        texts = []

        def collect(widget):
            """Every label text in the window."""
            for w in widget.winfo_children():
                if "text" in w.keys():
                    texts.append(str(w.cget("text")))
                collect(w)
        collect(app.history_inner)
        self.assertTrue(any("2 checkpoints" in t and "1 character lost" in t for t in texts), texts)

    def test_orange_ticks_fall(self):
        app = self.app
        self.win(1, 2)
        self.lose(3)
        self.assertEqual(len(app.grid_canvas.find_withtag("drop")), 2)
        self.assertTrue(h.wait_until(app, lambda: not app.grid_canvas.find_withtag("drop"), 4))

    def test_matchpoint_required(self):
        app, mode = self.app, self.mode
        self.win(1)
        mode.set_match_required(True)
        self.assertEqual(self.done(), [1], "completed ones stay")
        for played in (["partial_win"], ["partial_win", "partial_win"]):
            self.win(2)
            self.assertEqual(self.played, ["won"] + played)
        self.assertEqual((mode.wins_bar(self.c[1]), mode.wins_bar_text(2, 3)), ((2, 3), "2 / 3  Wins"))
        self.assertEqual((mode.second_bar(), mode.card_badge(self.c[1])), ((1, 5, "1 / 5 to Checkpoint"), "2/3"))
        h.pump(app)
        above, below = app.portrait.bbox("winsbar"), app.portrait.bbox("secondbar")
        self.assertLessEqual(above[3], below[1], "one below the other")
        self.assertIn("(2 of 3)", app.undo_bar.text)
        self.win(2)
        self.assertEqual((self.done(), self.played[-1]), ([1, 2], "won"))
        self.assertEqual(app.portrait.second_anim[3], +1)
        app.undo_last()
        self.assertEqual((self.done(), mode.shown_wins(self.c[1])), ([1], 2))
        self.win(2, 3, 4, 4)
        before = mode.snapshot()
        self.lose(5)
        self.assertEqual((self.done(), mode.progress()["wins"]), ([], {}), "everything since the start")
        self.assertIn("2 characters open again", app.undo_bar.text)
        self.assertEqual(app.portrait.second_anim[3], -2)
        self.assertIn("3 wins gone", app.undo_bar.text)
        app.undo_last()
        self.assertEqual(mode.snapshot(), before)

    def test_losses_cost_wins(self):
        app, mode = self.app, self.mode
        view, seen = app.portrait, []

        def click():
            """A real click on the button next to the dice."""
            x0, y0, x1, y1 = view.short_rects["match"]
            self.assertEqual((y0, x0 > view.short_rects["pick"][2]), (view.short_rects["pick"][1], True))
            view.on_click(type("Event", (), {"x": (x0 + x1) // 2, "y": (y0 + y1) // 2})())
            seen.append((mode.match_required, mode.losses_cost_wins, *mode.side_shortcut()[1:]))
        self.assertEqual(mode.side_shortcut(), ("match", "match", False), "grey")
        for _ in range(4):
            click()
        self.assertEqual(seen, [(True, False, "match", True), (True, True, "cost", True),
                                (False, False, "match", False), (True, False, "match", True)])
        self.assertEqual(self.played, ["match_on", "cost_on", "match_off", "match_on"])
        click()
        self.win(1, 1, 1, 2, 3, 3)
        before = mode.snapshot()
        self.lose(3)
        self.assertEqual((self.done(), mode.shown_wins(self.c[2])), ([1], 1), "only one win")
        self.assertIn("(1 of 3)", app.undo_bar.text)
        app.undo_last()
        self.assertEqual(mode.snapshot(), before)
        self.lose(3)
        self.lose(3)
        self.assertEqual((self.done(), mode.progress()["wins"]), ([1], {self.c[0]: 3, self.c[1]: 1}))
        self.lose(3)
        self.assertEqual((self.done(), mode.progress()["wins"]), ([], {}), "at 0 wins: back to the checkpoint")
        self.assertTrue(self.mode.settings_data()["losses_cost_wins"])

    def test_matchpoint_required_with_checkpoints(self):
        mode = self.mode
        for _ in range(3):
            mode.change_distance(-1)                 # 2 characters
        mode.change_match_wins(-1)                   # 2 wins
        mode.set_match_required(True)
        mode.set_cost_checkpoints(True)
        self.win(1, 1, 2)
        self.assertEqual(mode.check["saved"], [])
        self.win(2)
        self.assertEqual((len(mode.check["saved"]), self.played[-1]), (1, "checkpoint"))
        self.win(3)
        self.lose(3)
        self.assertEqual((self.done(), mode.progress()["wins"].get(self.c[2])), ([1, 2], None),
                         "there was a win to lose, so the checkpoint stays")
        self.assertEqual(mode.shown_wins(self.c[0]), 2)
        self.lose(3)
        self.assertEqual((self.done(), mode.progress()["wins"]), ([], {}), "now the checkpoint")

    def test_matchpoint_required_changed_during_a_run_and_kept(self):
        app, mode = self.app, self.mode
        app.settings_tab = "gameplay"
        app.open_settings()
        h.pump(app, 5)
        app.mode_widgets["checkpoint", "match_required"].command()
        self.assertTrue(mode.match_required)
        app.settings_win.destroy()
        self.win(1, 1, 2)
        lid = app.active_list
        self.assertEqual(h.read_run(lid, "Checkpoint Roulette")["wins"], {self.c[0]: 2, self.c[1]: 1})
        mode.change_match_wins(-1)
        mode.opened()                                # as when Settings closes
        self.assertEqual(self.done(), [1])
        self.assertEqual(mode.check["risk"], [self.c[0]])
        h.close(app)
        self.open()
        mode = self.mode
        self.assertEqual((mode.match_required, mode.match_wins, self.done()), (True, 2, [1]))
        self.assertEqual(mode.shown_wins(self.c[1]), 1)
        mode.set_match_required(False)
        self.assertIsNone(mode.card_badge(self.c[1]))
        self.win(2)
        self.assertEqual(self.done(), [1, 2], "off: one win is enough")
        mode.set_match_required(True)
        h.select(self.app, self.c[1])
        mode.complete_action()                       # Undo Won
        self.assertEqual((self.done(), mode.shown_wins(self.c[1])), ([1], 1))

    def test_animation_chosen_in_settings(self):
        app = self.app
        self.assertEqual(app.checkpoint_animation, "flag", "the default")
        app.settings_tab = "appearance"
        app.open_settings()
        h.pump(app, 5)
        app.anim_buttons["checkpoint"].command()
        self.assertEqual([e[0] for e in app.dropdown.entries],
                         ["Raised Flag", "Shield", "Beacon", "Fireworks", "Golden Seal", "Confetti (Legacy)", "Off"])
        app.dropdown.choose(1)
        self.assertEqual(app.anim_player.key, "shield", "the preview")
        app.settings_win.destroy()
        self.win(1, 2, 3, 4)
        app.portrait.player.stop()
        self.win(5)
        self.assertEqual(app.portrait.player.key, "shield")
        h.close(app)
        self.open()
        self.assertEqual(self.app.checkpoint_animation, "shield")
        self.app.checkpoint_animation = "confetti"
        self.win(6, 7, 8, 9)
        self.app.portrait.player.stop()
        self.win(10)
        self.assertTrue(self.app.portrait.find_withtag("confetti"))
        self.assertFalse(self.app.portrait.player.running)
        self.mode.set_own_checkpoints(True)
        self.app.checkpoint_animation = "off"
        self.win(11)
        self.app.portrait.player.stop()
        self.mode.place_checkpoint()
        self.assertFalse(self.app.portrait.player.running)

    def test_what_the_ticks_do_is_chosen_in_settings(self):
        app, grid = self.app, self.app.grid_canvas
        app.settings_tab = "appearance"
        app.open_settings()
        h.pump(app, 5)
        app.anim_buttons["progress"].command()
        app.dropdown.choose(1)
        self.assertEqual(app.progress_animation, "shatter")
        shown = app.anim_preview
        self.assertTrue(h.wait_until(app, lambda: shown.find_withtag("drop"), 3), "the preview")
        app.settings_win.destroy()                   # in the middle of it
        h.pump(app, 10)
        for key, pieces in (("fall", 1), ("shatter", 6), ("blown", 1), ("fogged", 1), ("off", 0)):
            app.progress_animation = key
            self.win(1, 2)
            self.lose(3)
            self.assertEqual(len(grid.find_withtag("drop")), 2 * pieces, key)
            h.pump(app, 10)
            self.assertTrue(h.wait_until(app, lambda: not grid.find_withtag("drop"), 4), key)
        app.save_state()
        h.close(app)
        self.open()
        self.assertEqual(self.app.progress_animation, "off")

    def test_kept_after_a_restart(self):
        self.mode.set_cost_checkpoints(True)
        self.win(*range(1, 8))
        self.lose(8)
        self.win(9)
        lid, check = self.app.active_list, self.mode.snapshot()[1]
        self.assertEqual(h.read_run(lid, "Checkpoint Roulette")["check"], check)
        h.close(self.app)
        self.open()
        self.assertEqual(self.mode.check, check)
        self.assertTrue(self.mode.cost_checkpoints)
        self.assertEqual(self.done(), [1, 2, 3, 4, 5, 9])

    def test_linked_and_removed_characters(self):
        app, mode = self.app, self.mode
        self.win(*range(1, 7))
        app.replace_char_everywhere(self.c[0], "new")
        app.replace_char_everywhere(self.c[5], None)
        self.assertIn("new", mode.check["saved"][0])
        self.assertEqual(mode.check["risk"], [])
        self.assertEqual(set().union(*mode.check["saved"]), mode.completed)

    def test_damaged_data_is_repaired(self):
        check = h.cp.config.checked_check
        got = check({"saved": [["a", "x", 3], "no", ["a"]], "risk": None, "placed": "2", "lost": True}, {"a", "b"})
        self.assertEqual((got["saved"], got["risk"], got["placed"], got["lost"]), ([["a"]], ["b"], 0, 0))
        self.assertEqual(check(None, set()), h.cp.config.new_check())


if __name__ == "__main__":
    unittest.main(verbosity=2)
