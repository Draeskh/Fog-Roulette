"""Gamemodes: the drop-down, separate progress per gamemode, and data from before 0.1.6."""
import os
import unittest

import helpers as h
from helpers import cp
from fogroulette import app as app_module
from fogroulette.roulette import Roulette


class SecondMode(Roulette):
    """A second gamemode with Roulette's rules, only for these tests."""
    key, name = "second", "Second Mode"


class Switching(unittest.TestCase):
    """Two gamemodes on the same lists."""

    def setUp(self):
        h.reset_data()
        app_module.GAMEMODES.append(SecondMode)
        self.pics = h.folder("Killers", ["Alpha", "Bravo", "Charlie"])
        h.write_state(folders=[self.pics])
        self.app = h.start(answer=False)
        self.alpha, self.bravo, self.charlie = (h.cid(f) for f in (
            "01 Alpha.png", "02 Bravo.png", "03 Charlie.png"))

    def tearDown(self):
        h.close(self.app)
        app_module.GAMEMODES.remove(SecondMode)

    def win(self, char):
        h.select(self.app, char)
        self.app.mode.mark_completed()

    def test_each_gamemode_has_its_own_progress_and_pick(self):
        app = self.app
        self.assertEqual(app.mode.name, "Roulette", "the first gamemode is open")
        self.assertIn("Roulette", app.mode_button.text)
        self.win(self.alpha)
        app.switch_mode("second")
        h.pump(app, 3)
        self.assertIn("Second Mode", app.mode_button.text)
        self.assertEqual((app.completed, app.current, app.shown), (set(), None, None))
        self.assertTrue(app.modes["second"].panel.winfo_ismapped())
        self.assertFalse(app.modes["roulette"].panel.winfo_ismapped())
        self.assertGreater(app.portrait.winfo_height(), 200)
        self.win(self.bravo)
        app.archive_character(self.charlie)                  # excluded: a matter of the list
        app.switch_mode("roulette")
        self.assertEqual((app.completed, app.current), ({self.alpha}, self.alpha))
        self.assertNotIn(self.charlie, app.characters, "excluded in every gamemode")
        self.assertEqual(h.read_run("main")["completed"], [self.alpha])
        self.assertEqual(h.read_run("main", "Second Mode")["completed"], [self.bravo])

    def test_settings_and_everything_else_survive_a_restart(self):
        app = self.app
        self.win(self.alpha)
        app.switch_mode("second")
        app.mode.set_lives_enabled(True)
        app.mode.change_lives_max(2)
        h.select(app, self.bravo)
        app.mode.lose_life()
        h.close(app)
        self.app = app = h.start()
        self.assertEqual(app.mode.key, "second")
        self.assertEqual((app.mode.lives_enabled, app.mode.lives_max, app.mode.lost), (True, 5, 1))
        self.assertEqual(app.current, self.bravo)
        first = app.modes["roulette"]
        self.assertEqual((first.lives_enabled, first.lives_max, first.completed, first.current),
                         (False, 3, {self.alpha}, self.alpha))

    def test_statistics_show_the_open_gamemode(self):
        app = self.app
        self.win(self.alpha)
        app.switch_mode("second")
        self.assertEqual(app.history_games(), [])
        self.win(self.bravo)
        self.assertEqual([g["char"] for g in app.history_games()], [self.bravo])
        for mode, char in (("Roulette", self.alpha), ("Second Mode", self.bravo)):
            data = h.read_json(os.path.join(cp.STATS_DIR, mode, "All Characters (main).json"))
            self.assertEqual([g["char"] for g in data["games"]], [char])
        app.open_history()
        app.ask.answer = True
        app.reset_history()
        self.assertEqual((len(app.history_games()), len(app.history_games(mode="roulette"))), (0, 1),
                         "Reset Statistics only concerns the open gamemode")
        app.history_win.destroy()

    def test_undo_and_late_pop_ups_keep_to_their_gamemode(self):
        app = self.app
        first = app.modes["roulette"]
        first.set_lives_enabled(True)
        first.change_lives_max(-2)                           # one life
        h.select(app, self.alpha)
        first.lose_life()
        app.switch_mode("second")                            # before the Game Lost pop-up
        h.pump(app, 40)
        self.assertNotIn("Game Lost", app.ask.titles)
        app.undo_last()
        self.assertEqual((first.lost, app.mode.lost, app.games), (0, 0, []))
        self.assertIsNone(first.progress()["run"]["result"] if first.progress()["run"] else None)

    def test_locked_while_rolling(self):
        app = self.app
        app.start_roll()
        self.assertFalse(app.mode_button.enabled)
        app.switch_mode("second")
        self.assertEqual(app.mode.key, "roulette")
        h.wait_until(app, lambda: not app.rolling, 20)
        self.assertTrue(app.mode_button.enabled)

    def test_a_deleted_list_goes_in_every_gamemode(self):
        app = self.app
        lid = app.create_list("Mine", [self.alpha, self.bravo])
        app.switch_list(lid)
        self.win(self.alpha)
        app.switch_mode("second")
        self.win(self.alpha)
        app.remove_from_list(lid, self.alpha)
        self.assertEqual([m.progress(lid)["completed"] for m in app.modes.values()],
                         [set()] * len(app.modes))
        app.ask.answer = True
        app.delete_list(lid)
        for mode in ("Roulette", "Second Mode"):
            self.assertNotIn(lid, cp.config.id_folders(h.saves(mode)))
        self.assertEqual(app.games, [])


class FromBefore(unittest.TestCase):
    """Saves and statistics from before version 0.1.6 become those of Roulette."""

    def test_moved_into_roulette_with_a_copy(self):
        h.reset_data()
        pics = h.folder("Killers", ["Alpha", "Bravo"])
        h.write_state(folders=[pics])
        app = h.start()
        alpha = h.cid("01 Alpha.png")
        h.close(app)
        # As version 0.1.5 wrote them:
        folder = os.path.join(cp.config.SAVES_DIR, "All Characters (main)")
        os.makedirs(folder)
        match = {"char": alpha, "name": "Alpha", "result": "won", "t": 1000}
        run = {"version": 1, "list": "main", "list_name": "All Characters", "total": 2, "lost": 1,
               "lives": 3, "completed": [alpha], "matches": [match]}
        h.write_json(os.path.join(folder, "1970-01-01 01-16 (r1).json"), dict(
            run, id="r1", status="current", result=None, start=1000, end=None, running_since=1000))
        h.write_json(os.path.join(folder, "1970-01-01 01-01 (r0).json"), dict(
            run, id="r0", status="past", result="reset", start=100, end=200, running_since=None))
        os.makedirs(cp.STATS_DIR, exist_ok=True)
        h.write_json(os.path.join(cp.STATS_DIR, "All Characters (main).json"),
                     {"games": [dict(match, lid="main", list="All Characters")], "runs": []})
        path = cp.config.id_files(cp.config.LISTS_DIR, "main")[0]
        h.write_json(path, dict(h.read_json(path), current=alpha))
        state = h.read_json(cp.STATE_FILE)
        del state["gamemodes"], state["gamemode"]
        h.write_json(cp.STATE_FILE, dict(state, lives_enabled=True, lives_max=7, completion_enabled=True))

        app = h.start()
        try:
            self.assertEqual((app.completed, app.mode.lost, app.current), ({alpha}, 1, alpha))
            self.assertEqual((app.mode.lives_enabled, app.mode.lives_max), (True, 7))
            self.assertEqual([p["id"] for p in app.past_runs("main")], ["r0"])
            self.assertEqual(len(app.history_games("main")), 1)
            app.save_state()
            files = os.listdir(os.path.join(h.saves(), "All Characters (main)"))
            self.assertEqual(len(files), 2, files)
            self.assertTrue(all(f.startswith("All Characters_Roulette ") for f in files), files)
            self.assertEqual(os.listdir(cp.config.SAVES_DIR), ["Roulette"])
            self.assertEqual(os.listdir(cp.STATS_DIR), ["Roulette"])
            copies = [f for f in os.listdir(cp.OLD_DATA_DIR) if f.endswith("before gamemodes")]
            self.assertEqual(len(copies), 1)
            copy = os.path.join(cp.OLD_DATA_DIR, copies[0])
            self.assertEqual(sorted(os.listdir(copy)), ["lists", "saves", "state.json", "statistics"])
            self.assertEqual(len(os.listdir(os.path.join(copy, "saves", "All Characters (main)"))), 2)
        finally:
            h.close(app)
        app = h.start()                                      # nothing is left to do
        h.close(app)
        self.assertEqual(len(os.listdir(cp.OLD_DATA_DIR)), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
