"""Saving, the safety copy, backup & restore and the problem log: your progress must survive."""
import os
import unittest

import helpers as h
from helpers import cp


class Saving(unittest.TestCase):
    def setUp(self):
        h.reset_data()
        self.pics = h.folder("Killers", ["Alpha", "Bravo", "Charlie", "Delta"])
        h.write_state(folders=[self.pics])
        self.app = h.start()

    def tearDown(self):
        h.close(self.app)

    def complete_first(self):
        h.select(self.app, self.app.all_files[0])
        self.app.mode.mark_completed()

    def test_saved_safely_with_a_safety_copy(self):
        self.complete_first()
        self.app.save_state()
        self.assertTrue(os.path.isfile(cp.BACKUP_STATE))
        self.assertFalse([f for f in os.listdir(cp.APP_DIR) if f.endswith(".tmp")])
        self.assertEqual(h.read_state()["lists"][0]["completed"], [self.app.all_files[0]])

    def test_damaged_settings_file_uses_the_safety_copy(self):
        self.complete_first()
        self.app.save_state()
        h.close(self.app)
        with open(cp.STATE_FILE, "w", encoding="utf-8") as f:
            f.write('{"folders": ["C:/half-writ')                  # like a power cut while saving
        self.app = h.start()
        self.assertTrue(self.app.used_backup)
        self.assertEqual(self.app.done_set(), {self.app.all_files[0]})
        h.wait_until(self.app, lambda: "Settings Restored" in self.app.ask.titles, 3)
        self.assertIn("Settings Restored", self.app.ask.titles)

    def test_damaged_file_never_replaces_a_good_copy(self):
        self.app.save_state()
        self.app.save_state()
        good = h.read_text(cp.BACKUP_STATE)
        with open(cp.STATE_FILE, "w", encoding="utf-8") as f:
            f.write("{{{ broken")
        cp.FogRoulette.keep_backup()
        self.assertEqual(h.read_text(cp.BACKUP_STATE), good)

    def test_file_with_byte_order_mark_loads(self):
        self.app.set_headline("Edited By Hand")
        h.close(self.app)
        text = h.read_text(cp.STATE_FILE)
        with open(cp.STATE_FILE, "w", encoding="utf-8-sig") as f:
            f.write(text)
        self.app = h.start()
        self.assertFalse(self.app.used_backup)
        self.assertEqual(self.app.headline, "Edited By Hand")

    def test_save_retries_when_the_file_is_locked_for_a_moment(self):
        real = os.replace
        fails = [2]

        def flaky(a, b):
            if fails[0]:
                fails[0] -= 1
                raise PermissionError("locked by another program")
            return real(a, b)
        os.replace = flaky
        try:
            self.app.set_headline("Saved Anyway")
        finally:
            os.replace = real
        self.assertEqual(h.read_state()["headline"], "Saved Anyway")
        self.assertNotIn("Save Failed", self.app.ask.titles)

    def test_failed_save_is_reported_once(self):
        real = os.replace

        def locked(a, b):
            raise PermissionError("locked for good")
        os.replace = locked
        try:
            for _ in range(5):
                self.app.save_state()
        finally:
            os.replace = real
        self.assertEqual(self.app.ask.titles.count("Save Failed"), 1)

    def test_backup_and_restore(self):
        app = self.app
        self.complete_first()
        app.archive_character(app.all_files[2])
        app.mode.change_lives_max(4)
        app.set_headline("Backup Title")
        path = os.path.join(h.TMP, "backup.json")
        cp.write_json_safely(path, app.backup_data())
        data = h.read_json(path)
        self.assertEqual(data["app"], cp.BACKUP_MARKER)
        # change everything, then restore
        app.set_headline("Changed")
        app.completed.clear()
        app.archived.clear()
        app.save_state()
        app.apply_backup(data)
        app.wait_thumbs(60)
        h.pump(app, 5)
        self.assertEqual(app.headline, "Backup Title")
        self.assertEqual(app.done_set(), {app.all_files[0]})
        self.assertIn(app.all_files[2], app.archived)
        self.assertEqual(h.read_state()["headline"], "Backup Title")

    def test_restore_keeps_a_restorable_copy_of_before(self):
        app = self.app
        path = os.path.join(h.TMP, "old.json")
        app.set_headline("Old Backup")
        cp.write_json_safely(path, app.backup_data())
        app.set_headline("Before")
        app.apply_backup(h.read_json(path))
        app.wait_thumbs(60)
        for _ in range(3):
            app.save_state()                                  # later saves must not touch it
        before = h.read_json(cp.BEFORE_RESTORE)
        self.assertEqual(before["app"], cp.BACKUP_MARKER)
        self.assertEqual(before["state"]["headline"], "Before")
        app.apply_backup(before)
        app.wait_thumbs(60)
        self.assertEqual(app.headline, "Before")

    def test_a_file_that_is_not_a_backup_is_refused(self):
        path = os.path.join(h.TMP, "not_a_backup.json")
        h.write_json(path, {"hello": 1})
        import tkinter.filedialog as fd
        real = fd.askopenfilename
        fd.askopenfilename = lambda **k: path
        try:
            self.app.restore_dialog()
        finally:
            fd.askopenfilename = real
        self.assertEqual(self.app.ask.titles, ["Not a Backup File"])

    def test_problem_log(self):
        app = self.app
        app.report_callback_exception(ValueError, ValueError("boom in a button"), None)
        h.pump(app, 5)
        count, last = cp.log_info()
        self.assertGreaterEqual(count, 1)
        self.assertIn("boom in a button", h.read_text(cp.LOG_FILE))
        self.assertIn("Something Went Wrong", app.ask.titles)
        app.clear_log()
        self.assertEqual(cp.log_info()[0], 0)


class RenamedFolders(unittest.TestCase):
    """Version 0.1.2: "history" became "statistics" and errors.log moved into "logs"."""

    def test_old_places_are_moved_on_start(self):
        h.reset_data()
        old_stats = os.path.join(cp.APP_DIR, "history")
        os.makedirs(old_stats)
        h.write_json(os.path.join(old_stats, "All Characters (main).json"),
                     {"games": [{"lid": "main", "char": "c1", "name": "X", "result": "won", "t": 1}],
                      "runs": []})
        with open(os.path.join(cp.APP_DIR, "errors.log"), "w", encoding="utf-8") as f:
            f.write("[2026-12-01 10:00:00] an old problem\n")
        h.write_state()
        app = h.start()
        try:
            self.assertFalse(os.path.exists(old_stats), "the old folder is gone")
            self.assertTrue(os.path.isfile(os.path.join(cp.STATS_DIR, "Roulette", "All Characters (main).json")))
            self.assertEqual(len(app.games), 1, "the Statistics were read from the new place")
            self.assertFalse(os.path.exists(os.path.join(cp.APP_DIR, "errors.log")))
            self.assertIn("an old problem", h.read_text(cp.LOG_FILE))
            self.assertEqual(os.path.basename(os.path.dirname(cp.LOG_FILE)), "logs")
        finally:
            h.close(app)


class ListFiles(unittest.TestCase):
    """Every list has its own file in the lists folder; names may repeat."""

    def setUp(self):
        h.reset_data()
        pics = h.folder("Killers", ["Alpha", "Bravo"])
        h.write_state(folders=[pics])
        self.app = h.start()

    def tearDown(self):
        h.close(self.app)

    def files(self):
        return sorted(os.path.basename(p) for p in h.cp.config.id_files(h.cp.config.LISTS_DIR))

    def test_one_file_per_list_renamed_and_removed_with_it(self):
        app = self.app
        app.save_state()
        state = h.read_state()
        with open(h.cp.STATE_FILE, encoding="utf-8") as f:
            self.assertNotIn('"lists"', f.read(), "state.json holds only the order")
        self.assertIn("All Characters (main).json", self.files())
        self.assertEqual(len(self.files()), len(state["list_order"]))
        lid = app.create_list("Mine", [h.cid("01 Alpha.png")])
        self.assertIn(f"Mine ({lid}).json", self.files())
        app.lists[lid]["name"] = "Renamed"
        app.save_state()
        self.assertIn(f"Renamed ({lid}).json", self.files())
        self.assertNotIn(f"Mine ({lid}).json", self.files(), "the old name's file is gone")
        app.drop_list(lid)
        app.save_state()
        self.assertFalse(any(lid in f for f in self.files()), "a removed list's file goes too")

    def test_two_lists_may_share_a_name_and_survive_a_restart(self):
        app = self.app
        self.assertEqual(app.list_name_error("Mine"), "")
        a = app.create_list("Mine", [h.cid("01 Alpha.png")])
        b = app.create_list("Mine", [h.cid("02 Bravo.png")])
        self.assertEqual(app.list_name_error("mine"), "", "the same name is allowed")
        h.close(app)
        self.app = app = h.start()
        self.assertEqual(app.lists[a]["files"], {h.cid("01 Alpha.png")})
        self.assertEqual(app.lists[b]["files"], {h.cid("02 Bravo.png")})
        self.assertEqual(app.list_order[-2:], [a, b], "the order is kept")

    def test_backups_hold_the_lists_and_restore_them_into_files(self):
        app = self.app
        lid = app.create_list("Mine", [h.cid("01 Alpha.png")])
        data = app.backup_data()
        self.assertIn(lid, [e["id"] for e in data["state"]["lists"]])
        app.drop_list(lid)
        app.create_list("Other")
        app.save_state()
        app.apply_backup(data)
        self.assertIn(lid, app.lists)
        self.assertIn(f"Mine ({lid}).json", self.files())
        self.assertFalse(any(f.startswith("Other (") for f in self.files()))

    def test_a_damaged_list_file_does_not_stop_the_others(self):
        app = self.app
        lid = app.create_list("Mine", [h.cid("01 Alpha.png")])
        bad = app.create_list("Broken")
        h.close(app)
        path = h.cp.config.id_files(h.cp.config.LISTS_DIR, bad)[0]
        with open(path, "w", encoding="utf-8") as f:
            f.write("{ not json")
        self.app = app = h.start()
        self.assertIn(lid, app.lists)
        self.assertNotIn(bad, app.lists)


if __name__ == "__main__":
    unittest.main(verbosity=2)
