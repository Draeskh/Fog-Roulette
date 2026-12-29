"""Matchpoint Roulette: several wins complete a character, and its options."""
import unittest

import helpers as h


class Matchpoint(unittest.TestCase):
    """The rules of the gamemode, played in a real window."""

    def setUp(self):
        h.reset_data()
        self.pics = h.folder("Killers", ["Alpha", "Bravo", "Charlie"])
        h.write_state(folders=[self.pics], gamemode="matchpoint")
        self.app = h.start(answer=False)
        self.mode = self.app.mode
        self.alpha, self.bravo, self.charlie = (h.cid(f) for f in (
            "01 Alpha.png", "02 Bravo.png", "03 Charlie.png"))

    def tearDown(self):
        h.close(self.app)

    def win(self, char, times=1):
        h.select(self.app, char)
        for _ in range(times):
            self.mode.mark_completed()

    def lose(self, char, times=1):
        h.select(self.app, char)
        for _ in range(times):
            self.mode.lose_life()

    def wins(self, char):
        return self.mode.progress()["wins"].get(char, 0)

    def test_three_wins_complete_a_character(self):
        app, mode = self.app, self.mode
        self.assertEqual((mode.key, mode.wins_needed), ("matchpoint", 3))
        self.win(self.alpha, 2)
        self.assertEqual((mode.wins_bar(self.alpha), mode.card_badge(self.alpha)), ((2, 3), "2/3"))
        self.assertEqual((app.completed, mode.stats.done), (set(), 0))
        self.win(self.bravo)
        self.assertEqual(self.wins(self.alpha), 2, "the wins stay when another one is played")
        self.win(self.alpha)
        self.assertEqual((app.completed, mode.stats.done), ({self.alpha}, 1))
        self.assertIsNone(mode.card_badge(self.alpha))
        self.win(self.alpha)
        self.assertEqual(self.wins(self.alpha), 3, "a completed character is finished")
        self.assertFalse(mode.lost_button.enabled)
        self.assertEqual(mode.complete_button.text, "Undo Won")
        mode.complete_action()
        self.assertEqual((app.completed, self.wins(self.alpha)), (set(), 2))
        self.assertEqual(len(app.history_games(results=("won",))), 3)
        mode.undo_last_win(self.alpha)
        self.assertEqual(self.wins(self.alpha), 1)

    def test_run_is_won_and_reset(self):
        app, mode = self.app, self.mode
        mode.change_wins_needed(-1)
        for char in (self.alpha, self.bravo, self.charlie):
            self.win(char, 2)
        h.wait_until(app, lambda: "Congratulations" in app.ask.titles, 5)
        self.assertEqual([r["result"] for r in app.history_runs()], ["won"])
        app.undo_last()
        self.assertEqual((len(app.completed), self.wins(self.charlie), app.history_runs()), (2, 1, []))
        self.assertTrue(mode.can_reset())
        app.ask.answer = True
        mode.reset_progress()
        self.assertEqual((app.completed, mode.progress()["wins"]), (set(), {}))
        past = app.past_runs("main")[0]
        self.assertEqual((past["mode"], past["wins_needed"], past["wins"][self.alpha]), ("matchpoint", 2, 2))

    def test_reset_works_with_wins_only(self):
        self.win(self.alpha)
        self.assertTrue(self.mode.reset_button.enabled)

    def test_losses_cost_wins(self):
        app, mode = self.app, self.mode
        mode.set_lives_enabled(True)
        self.win(self.alpha)
        self.lose(self.alpha)
        self.assertEqual((self.wins(self.alpha), mode.lost), (1, 1), "switched off: like Roulette")
        mode.set_losses_cost_wins(True)
        self.lose(self.alpha)
        self.assertEqual((self.wins(self.alpha), mode.lost), (0, 1), "the first loss takes the win")
        app.undo_last()
        self.assertEqual((self.wins(self.alpha), mode.lost), (1, 1))
        self.lose(self.alpha, 2)
        self.assertEqual((self.wins(self.alpha), mode.lost), (0, 2), "two losses after one win")
        app.undo_last()
        self.assertEqual((self.wins(self.alpha), mode.lost), (0, 1))
        self.lose(self.bravo)
        self.assertEqual(mode.lost, 2, "losing the first match costs a life")
        mode.set_lives_enabled(False)
        self.lose(self.bravo)
        self.assertEqual((self.wins(self.bravo), mode.lost), (0, 2))

    def test_completion_required_locks_the_reroll(self):
        app, mode = self.app, self.mode
        mode.change_wins_needed(-1)
        mode.toggle_shortcut("required")
        self.assertTrue(mode.roll_button.enabled, "nobody is selected yet")
        self.win(self.alpha)
        self.assertFalse(mode.roll_button.enabled)
        mode.on_space()
        self.assertFalse(app.rolling)
        self.win(self.alpha)
        self.assertTrue(mode.roll_button.enabled)
        self.win(self.bravo)
        mode.reset_run()
        self.assertIsNone(app.current)
        self.assertTrue(mode.roll_button.enabled, "a new run starts with a roll")
        h.select(app, self.bravo)
        self.assertFalse(mode.roll_button.enabled)
        mode.toggle_shortcut("required")
        self.assertTrue(mode.roll_button.enabled)

    def test_padlock_also_locks_the_cards(self):
        app, mode = self.app, self.mode

        def click(char, times=1):
            """A real click (or double-click) on the card of a character."""
            x0, y0 = app.cell_xy(app.grid_names.index(char))
            event = type("Event", (), {"x": x0 + 60, "y": y0 + 60, "x_root": 0, "y_root": 0})()
            app.on_grid_click(event)
            if times == 2:
                app.on_grid_double_click(event)
        mode.set_pick_and_roll(True)
        mode.change_wins_needed(-1)
        mode.set_completion_required(True)
        click(self.alpha)
        click(self.bravo)
        self.assertEqual(app.current, self.bravo, "free choice before the first match")
        mode.mark_completed()
        click(self.alpha)
        click(self.charlie, 2)
        self.assertEqual((app.current, self.wins(self.charlie)), (self.bravo, 0))
        self.assertFalse(mode.can_select(self.alpha))
        h.pump(app, 40)                                      # the padlock flashes and stops
        self.assertIsNone(app.portrait.short_hover)
        mode.mark_completed()
        click(self.alpha)
        self.assertEqual(app.current, self.alpha, "free again when it is completed")
        click(self.bravo)
        self.assertEqual(app.current, self.alpha, "also not back to a completed one")
        mode.set_completion_required(False)
        click(self.charlie)
        self.assertEqual(app.current, self.charlie)

    def test_the_padlock_has_its_own_sounds(self):
        app, mode, played = self.app, self.mode, []
        app.sound.play = lambda event, *_a, **_k: played.append(event)
        mode.toggle_shortcut("required")
        h.select(app, self.alpha)
        mode.mark_completed()
        app.on_grid_click(type("Event", (), dict(zip(("x", "y"), (
            v + 60 for v in app.cell_xy(app.grid_names.index(self.bravo)))), x_root=0, y_root=0))())
        mode.toggle_shortcut("required")
        app.switch_mode("roulette")
        self.assertEqual(played, ["lock_on", "partial_win", "locked", "lock_off", "gamemode"])

    def test_the_won_sound_only_when_completed(self):
        app, played = self.app, []
        app.sound.play = lambda event, *_a, **_k: played.append(event)
        self.win(self.alpha, 3)
        self.assertEqual(played, ["partial_win", "partial_win", "won"])
        app.switch_mode("roulette")
        h.select(app, self.bravo)
        app.mode.mark_completed()
        self.assertEqual(played[-1], "won", "in Roulette one win completes the character")

    def test_big_animation_only_when_completed(self):
        app, view = self.app, self.app.portrait
        h.select(app, self.alpha)
        self.mode.mark_completed()
        self.assertIsNotNone(view.win_anim)
        self.assertFalse(view.player.running)
        texts = [view.itemcget(i, "text") for i in view.find_withtag("winsbar") if view.type(i) == "text"]
        self.assertEqual(sorted(texts), ["+1", "1 / 3  Wins"])
        app.undo_last()                                      # in the middle of the animation
        h.wait_until(app, lambda: view.win_anim is None, 3)
        self.mode.mark_completed()
        h.wait_until(app, lambda: view.win_anim is None, 3)
        texts = [view.itemcget(i, "text") for i in view.find_withtag("winsbar") if view.type(i) == "text"]
        self.assertEqual(texts, ["1 / 3  Wins"], "nothing is left of it")
        self.mode.mark_completed()
        self.mode.mark_completed()
        self.assertEqual(view.player.key, "embers")

    def test_shortcut_for_losses_cost_wins(self):
        app, mode, view, played = self.app, self.mode, self.app.portrait, []
        app.sound.play = lambda event, *_a, **_k: played.append(event)
        view.redraw()
        x0, y0, x1, y1 = view.short_rects["cost"]
        view.on_click(type("Event", (), {"x": (x0 + x1) // 2, "y": (y0 + y1) // 2})())
        self.assertTrue(mode.losses_cost_wins)
        self.assertIn(("cost", True), mode.shortcuts())
        mode.toggle_shortcut("cost")
        self.assertFalse(mode.losses_cost_wins)
        self.assertEqual(played, ["cost_on", "cost_off"])
        rects = [r for kind, r in view.short_rects.items() if kind != "pick"]
        self.assertEqual((len(rects), len({r[1] for r in rects})), (4, 2), "two rows of two")
        bar = view.bbox("winsbar")
        self.assertFalse(any(r[0] < bar[2] for r in rects), "none of them touches the wins bar")
        app.switch_mode("roulette")
        self.assertEqual(list(app.mode.shortcuts())[1][0], "lives")
        self.assertNotIn("cost", view.short_rects)

    def test_a_lost_win_drains_from_the_bar(self):
        app, view = self.app, self.app.portrait

        def signs():
            """The texts next to and on the wins bar."""
            return sorted(view.itemcget(i, "text") for i in view.find_withtag("winsbar") if view.type(i) == "text")
        self.mode.set_losses_cost_wins(True)
        self.win(self.alpha, 2)
        h.wait_until(app, lambda: view.win_anim is None, 3)
        self.lose(self.alpha)
        self.assertEqual(signs(), ["1 / 3  Wins", "\u22121"])
        h.wait_until(app, lambda: view.win_anim is None, 3)
        self.assertEqual(signs(), ["1 / 3  Wins"])
        self.lose(self.alpha, 2)                             # the last win, then a loss at 0 wins
        h.wait_until(app, lambda: view.win_anim is None, 3)
        self.lose(self.alpha)
        self.assertIsNone(view.win_anim, "no win was taken")

    def test_trophy_only_switches_the_big_bar_off(self):
        app, mode = self.app, self.mode
        mode.toggle_shortcut("completion")
        self.assertFalse(mode.stats.enabled)
        self.win(self.alpha, 3)
        self.assertTrue(app.is_done(self.alpha))
        self.assertEqual(mode.wins_bar(self.alpha), (3, 3))
        for _ in range(3):
            app.start_roll()
            h.wait_until(app, lambda: not app.rolling, 20)
            self.assertNotEqual(app.current, self.alpha, "completed characters are not rolled")

    def test_changing_wins_needed_during_a_run(self):
        app, mode = self.app, self.mode
        self.win(self.alpha, 3)
        self.win(self.bravo, 2)
        app.open_settings()
        mode.change_wins_needed(-1)
        h.pump(app, 5)
        self.assertEqual(app.completed, {self.alpha}, "not before Settings is closed")
        app.settings_win.destroy()
        h.wait_until(app, lambda: self.bravo in app.completed, 3)
        self.assertEqual(app.completed, {self.alpha, self.bravo})
        mode.change_wins_needed(3)
        mode.opened()
        self.assertEqual(app.completed, {self.alpha, self.bravo}, "completed stays completed")
        self.assertEqual(mode.wins_bar(self.alpha), (5, 5))
        mode.change_wins_needed(-3)
        h.select(app, self.alpha)
        mode.complete_action()                               # had 3 wins, needs 2: 1 is left
        mode.opened()
        self.assertEqual((app.completed, self.wins(self.alpha)), ({self.bravo}, 1))

    def test_kept_after_a_restart_and_in_backups(self):
        app, mode = self.app, self.mode
        mode.change_wins_needed(2)
        mode.set_losses_cost_wins(True)
        mode.set_completion_required(True)
        self.win(self.alpha, 2)
        data = app.backup_data()
        h.close(app)
        self.app = app = h.start(answer=False)
        self.mode = mode = app.mode
        self.assertEqual((mode.key, mode.wins_needed, mode.losses_cost_wins, mode.completion_required),
                         ("matchpoint", 5, True, True))
        self.assertEqual((self.wins(self.alpha), app.current), (2, self.alpha))
        self.assertEqual(app.modes["roulette"].progress()["wins"], {})
        mode.reset_run()
        app.apply_backup(data)
        h.pump(app, 10)
        self.assertEqual(self.wins(self.alpha), 2)

    def test_holding_enter_is_one_win(self):
        h.select(self.app, self.alpha)
        for _ in range(5):
            self.mode.on_enter()
        self.assertEqual(self.wins(self.alpha), 1)

    def test_wins_follow_a_linked_character_and_leave_with_a_removed_one(self):
        app = self.app
        lid = app.create_list("Mine", [self.alpha, self.bravo])
        app.switch_list(lid)
        self.win(self.alpha, 2)
        app.remove_from_list(lid, self.alpha)
        self.assertEqual(self.mode.progress(lid)["wins"], {})
        self.win(self.bravo, 2)
        app.replace_char_everywhere(self.bravo, self.charlie)
        self.assertEqual(self.mode.progress(lid)["wins"], {self.charlie: 2})

    def test_settings_show_every_gamemode(self):
        app = self.app
        app.settings_tab = "gameplay"
        app.open_settings()
        h.pump(app, 5)
        app.mode_widgets["matchpoint", "losses_cost_wins"].command()
        app.mode_widgets["roulette", "lives_enabled"].command()
        self.assertTrue(self.mode.losses_cost_wins)
        self.assertEqual((self.mode.lives_enabled, app.modes["roulette"].lives_enabled), (False, True))
        self.assertEqual(app.mode_widgets["roulette", "lives_enabled"].text, "On")
        self.mode.change_wins_needed(1)
        self.assertEqual(app.mode_widgets["matchpoint", "wins_needed"].cget("text"), "4")
        app.settings_win.destroy()


if __name__ == "__main__":
    unittest.main(verbosity=2)
