"""Save files (one per run, with its matches), sound.json and the version file."""
import json
import os
import unittest

import helpers as h
from helpers import cp


class Runs(unittest.TestCase):
    """The saves folder: a subfolder per list, one file per run."""

    def setUp(self):
        h.reset_data()
        self.pics = h.folder("Killers", ["Alpha", "Bravo", "Charlie"])
        h.write_state(folders=[self.pics], lives_enabled=True, lives_max=2)
        self.app = h.start(answer=True)
        self.alpha, self.bravo, self.charlie = (h.cid(f) for f in (
            "01 Alpha.png", "02 Bravo.png", "03 Charlie.png"))

    def tearDown(self):
        h.close(self.app)

    def play(self, char, won):
        """Selects a character and presses Won! or Lost!."""
        h.select(self.app, char)
        if won:
            self.app.mode.mark_completed()
        else:
            self.app.mode.lose_life()

    def files(self, lid="main"):
        """The save files of a list."""
        folder = cp.config.id_folders(h.saves("Roulette")).get(lid)
        return cp.config.id_files(folder) if folder else []

    def test_a_run_from_the_first_match_to_reset(self):
        app = self.app
        app.save_state()
        self.assertEqual(self.files(), [], "no file before the first match")
        self.play(self.alpha, True)
        self.play(self.bravo, False)
        self.assertEqual(len(self.files()), 1)
        run = h.read_run("main")
        self.assertEqual([(m["char"], m["result"]) for m in run["matches"]],
                         [(self.alpha, "won"), (self.bravo, "lost")])
        self.assertEqual((run["completed"], run["lost"], run["lives"], run["total"], run["result"]),
                         ([self.alpha], 1, 2, 3, None))
        lists = h.read_json(cp.config.id_files(cp.config.LISTS_DIR, "main")[0])
        self.assertFalse({"completed", "lost", "run_start"} & set(lists), "not in the list file any more")
        app.mode.reset_run()
        self.assertIsNone(h.read_run("main"))
        past = app.past_runs("main")
        self.assertEqual([(p["result"], p["completed"], len(p["matches"])) for p in past],
                         [("reset", [self.alpha], 2)])
        self.play(self.charlie, True)
        self.assertEqual(len(self.files()), 2, "a new run, a new file")
        self.assertEqual(h.read_run("main")["completed"], [self.charlie])

    def test_undo_takes_the_match_back(self):
        app = self.app
        self.play(self.alpha, False)
        app.undo_last()
        self.assertEqual(self.files(), [], "the run is empty again")
        self.play(self.alpha, True)
        self.play(self.bravo, True)
        h.select(app, self.alpha)
        app.mode.complete_action()                                # Undo Won
        self.assertEqual([m["char"] for m in h.read_run("main")["matches"]], [self.bravo])

    def test_won_and_lost_runs(self):
        app = self.app
        self.play(self.alpha, False)
        self.play(self.alpha, False)
        self.assertEqual(h.read_run("main")["result"], "lost")
        app.mode.restore_life()
        self.assertIsNone(h.read_run("main")["result"], "it goes on")
        for c in (self.alpha, self.bravo, self.charlie):
            self.play(c, True)
        run = h.read_run("main")
        self.assertEqual((run["result"], run["status"]), ("won", "current"), "shown until Reset")
        self.assertGreaterEqual(run["end"], run["start"])
        app.mode.reset_run()
        self.assertEqual(app.past_runs()[0]["result"], "won")

    def test_everything_is_there_after_a_restart(self):
        self.app.history_enabled = False                     # saved with Match History off too
        self.play(self.alpha, True)
        self.play(self.bravo, False)
        before = h.read_run("main")
        h.close(self.app)
        self.app = app = h.start()
        self.assertEqual((app.completed, app.mode.lost), ({self.alpha}, 1))
        self.assertEqual(app.mode.progress()["run_start"], before["running_since"])
        app.save_state()
        self.assertEqual(h.read_run("main"), before)

    def test_renamed_and_deleted_lists(self):
        app = self.app
        lid = app.create_list("Mine", [self.alpha, self.bravo])
        app.switch_list(lid)
        self.play(self.alpha, True)
        app.lists[lid]["name"] = "Renamed"
        app.save_state()
        folder = cp.config.id_folders(h.saves("Roulette"))[lid]
        self.assertEqual(os.path.basename(folder), f"Renamed ({lid})")
        self.assertEqual(len(os.listdir(folder)), 1, "the file with the old name is gone")
        self.assertTrue(os.listdir(folder)[0].startswith("Renamed_Roulette "), os.listdir(folder))
        app.delete_list(lid)
        self.assertNotIn(lid, cp.config.id_folders(h.saves("Roulette")))

    def test_backups_hold_current_and_past_runs(self):
        app = self.app
        self.play(self.alpha, True)
        app.mode.reset_run()
        self.play(self.bravo, True)
        data = json.loads(json.dumps(app.backup_data()))
        app.mode.reset_run()
        self.play(self.charlie, False)
        app.apply_backup(data)
        self.assertEqual(app.completed, {self.bravo})
        self.assertEqual([p["completed"] for p in app.past_runs()], [[self.alpha]])
        self.assertEqual([m["char"] for m in h.read_run("main")["matches"]], [self.bravo])

    def test_progress_from_before_gets_a_save_file(self):
        self.play(self.alpha, True)
        self.play(self.bravo, False)
        app = self.app
        entry = app.full_list_entry("main")
        old = {**entry, **entry.pop("progress")["roulette"], "current": self.bravo}
        old.pop("run")
        h.close(app)
        app.delete_saves("main")
        h.write_json(cp.config.id_files(cp.config.LISTS_DIR, "main")[0], old)   # as in 0.1.3
        self.app = app = h.start()
        self.assertEqual((app.completed, app.mode.lost), ({self.alpha}, 1))
        app.save_state()
        self.assertEqual([m["char"] for m in h.read_run("main")["matches"]], [self.alpha, self.bravo],
                         "the matches come from the Statistics")

    def test_a_damaged_save_file_is_kept_aside(self):
        self.play(self.alpha, True)
        path = self.files()[0]
        h.close(self.app)
        with open(path, "w", encoding="utf-8") as f:
            f.write("{ not json")
        self.app = h.start()
        self.assertEqual(self.app.completed, set())
        self.assertTrue(os.path.isfile(path + ".damaged"))


class SoundFile(unittest.TestCase):
    """The sound settings are in sound.json."""

    def setUp(self):
        h.reset_data()

    def tearDown(self):
        h.close(self.app)

    def test_moved_out_of_state_json_and_read_back(self):
        h.write_state(sound_enabled=False, sound_volume=35, sound_muted=["won"],
                      sound_groups={"rolling": {"on": False, "volume": 50}})       # as in 0.1.3
        self.app = app = h.start()
        app.save_state()
        self.assertFalse([k for k in h.read_json(cp.STATE_FILE) if k.startswith("sound")])
        data = h.read_json(cp.config.SOUND_FILE)
        self.assertEqual((data["enabled"], data["volume"]), (False, 35))
        self.assertEqual(data["groups"]["rolling"], {"on": False, "volume": 50})
        self.assertEqual(data["sounds"]["won"], {"on": False, "file": None})
        h.close(app)
        self.app = app = h.start()
        self.assertEqual((app.sound.enabled, app.sound.volume, app.sound.muted), (False, 35, {"won"}))
        self.assertEqual((app.sound.group_on["rolling"], app.sound.group_volume["rolling"]), (False, 50))

    def test_a_damaged_file_means_the_defaults(self):
        h.write_state()
        self.app = app = h.start()
        app.save_state()
        h.close(app)
        with open(cp.config.SOUND_FILE, "w", encoding="utf-8") as f:
            f.write("{ not json")
        self.app = app = h.start()
        self.assertEqual(app.sound.volume, 60)
        self.assertTrue(os.path.isfile(cp.config.SOUND_FILE + ".damaged"))


class VersionFile(unittest.TestCase):
    """fogroulette/version.py is the only place with the version number."""

    def test_only_there(self):
        folder = os.path.dirname(cp.config.__file__)
        found = [f for f in os.listdir(folder) if f.endswith(".py")
                 and "\nVERSION = " in h.read_text(os.path.join(folder, f))]
        self.assertEqual(found, ["version.py"])
        self.assertIn("fogroulette/version.py", h.read_text(os.path.join(os.path.dirname(folder),
                                                                       "build_exe.bat")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
