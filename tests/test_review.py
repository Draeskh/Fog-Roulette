"""Mistakes found in the code review of 0.1.25, one test for each, so they do not come back."""
import json
import os
import pathlib
import tkinter as tk
import unittest
from unittest import mock

import helpers as h


class Rules(unittest.TestCase):
    def setUp(self):
        h.reset_data()
        h.write_state(folders=[h.folder("Killers", ["Alpha", "Bravo", "Charlie", "Delta", "Echo", "Foxtrot", "Golf"])])
        self.app = h.start(answer=False)
        self.c = list(self.app.list_members())

    def tearDown(self):
        h.close(self.app)

    def turn(self):
        """The number of the selected character, or None."""
        return self.c.index(self.app.current) + 1 if self.app.current else None

    def win(self, *numbers):
        """Won! for these characters, one after the other."""
        for n in numbers:
            h.select(self.app, self.c[n - 1])
            self.app.mode.mark_completed()

    def test_undo_in_a_new_run_keeps_the_run_before(self):
        app = self.app
        for key in ("roulette", "checkpoint"):
            app.switch_mode(key)
            mode = app.mode
            self.win(*range(1, 8))
            self.assertEqual([r["result"] for r in app.history_runs()], ["won"])
            mode.reset_run()
            self.win(1)
            app.undo_last()
            self.assertEqual([r["result"] for r in app.history_runs()], ["won"], key)
            self.assertIsNone(mode.progress()["run_start"], "nothing was played in the new run")
        app.switch_mode("roulette")
        app.mode.set_lives_enabled(True)
        h.select(app, self.c[0])
        for _ in range(3):
            app.mode.lose_life()
        self.assertEqual(app.history_runs()[-1]["result"], "lost")
        app.undo_last()
        self.assertEqual([r["result"] for r in app.history_runs()], ["won"], "its own end is taken back")
        app.mode.lose_life()
        app.mode.reset_run()
        h.select(app, self.c[0])
        app.mode.lose_life()
        app.undo_last()
        self.assertEqual(app.history_runs()[-1]["result"], "lost")

    def test_a_planned_step_in_order_is_forgotten_when_something_else_happens(self):
        app, mode = self.app, self.app.mode
        mode.set_picking("order")
        mode.mark_completed()
        mode.press_roll()
        app.current = app.shown = self.c[0]          # back to take the win back
        mode.undo_completed()
        h.pump(app, 150)
        self.assertEqual(self.turn(), 1)
        mode.set_completion_enabled(False)
        mode.mark_completed()
        app.undo_last()
        mode.lose_life()
        h.pump(app, 150)
        self.assertEqual(self.turn(), 1)
        app.switch_mode("checkpoint")
        mode = app.mode
        self.win(1, 2)
        mode.set_picking("order")
        mode.lose_life()                             # would go back to 1
        mode.toggle_shortcut("required")
        h.pump(app, 150)
        self.assertEqual(self.turn(), 3, "the padlock was closed in time")

    def test_the_padlock_has_no_way_round_it(self):
        app = self.app
        for key in ("matchpoint", "checkpoint"):
            app.switch_mode(key)
            mode = app.mode
            if key == "matchpoint":
                mode.change_wins_needed(-2)
            for picking in ("roll", "order", "free"):
                mode.reset_run()
                mode.set_picking(picking)
                self.win(1)
                h.select(app, self.c[1])
                mode.lose_life()
                mode.set_completion_required(True)
                self.assertFalse(mode.can_select(self.c[0]) or mode.can_select(self.c[2]), (key, picking))
                self.assertFalse(mode.can_press_roll())
                mode.set_completion_required(False)

    def test_excluded_characters_do_not_count_for_a_checkpoint(self):
        app = self.app
        app.switch_mode("checkpoint")
        mode = app.mode
        self.win(1, 2)
        app.archive_character(self.c[0])
        self.win(3, 4)
        self.assertEqual(mode.wins_bar(None), (3, 5))
        self.win(5)
        self.assertEqual(mode.check["saved"], [])
        self.win(6)
        self.assertEqual(len(mode.check["saved"]), 1)
        mode.set_cost_checkpoints(True)
        h.select(app, self.c[6])
        mode.lose_life()
        self.assertEqual(mode.completed, set())

    def test_not_completed_first_in_order(self):
        app, mode = self.app, self.app.mode
        app.set_sort("open", False)
        mode.set_picking("order")
        mode.press_roll()
        mode.mark_completed()                        # 2; it moves to the end of the grid now
        mode.press_roll()
        self.assertEqual(self.turn(), 3, "on from there, not back to 1")
        mode.mark_completed()
        app.switch_mode("matchpoint")
        app.switch_mode("roulette")
        self.assertEqual(self.turn(), 4, "opened again before it went on")

    def test_holding_enter_and_one_congratulations(self):
        app, mode = self.app, self.app.mode
        mode.set_picking("order")
        for _ in range(5):
            mode.on_enter()
        self.assertEqual(len(mode.completed), 1)
        mode.on_space()
        mode.on_enter()
        self.assertEqual(len(mode.completed), 2, "Space in between: another press")
        self.win(3, 4, 5, 6, 7)
        app.undo_last()
        self.win(7)
        h.pump(app, 300)
        self.assertEqual(app.ask.titles.count("Congratulations"), 1)

    def test_the_winner_is_not_shown_twice(self):
        app, seen = self.app, []
        with mock.patch.object(app, "roll_tick", lambda sequence, i: seen.append(sequence)):
            for _ in range(200):
                app.start_roll()
                app.rolling = False
        self.assertTrue(all(a != b for s in seen for a, b in zip(s, s[1:])))

    def test_undo_does_not_bring_a_removed_character_back(self):
        app = self.app
        app.switch_mode("checkpoint")
        lid = app.create_list("Mine", self.c[:3])
        app.switch_list(lid)
        self.win(1)
        h.select(app, self.c[1])
        app.mode.lose_life()
        app.remove_from_list(lid, self.c[0])
        app.undo_last()
        self.assertEqual(app.mode.completed, set())


class Data(unittest.TestCase):
    """What happens to the progress when files are damaged, locked or strange."""
    def setUp(self):
        h.reset_data()
        h.write_state(folders=[h.folder("Killers", ["Alpha", "Bravo", "Charlie"])])
        self.app = h.start(answer=False)
        self.c = list(self.app.list_members())

    def tearDown(self):
        h.close(self.app)

    def restart(self, change=None):
        """Closes the app, changes files, and starts it again."""
        h.close(self.app)
        if change:
            change()
        self.app = h.start(answer=False)
        return self.app

    def win(self, *numbers):
        """Won! for these characters."""
        for n in numbers:
            h.select(self.app, self.c[n - 1])
            self.app.mode.mark_completed()

    @staticmethod
    def one(folder, part):
        """The path of the only .json file in folder (or below it) with this text in its name."""
        found = [os.path.join(d, f) for d, _, files in os.walk(folder) for f in files
                 if part in f and f.endswith(".json")]
        assert len(found) == 1, found
        return found[0]

    def test_a_damaged_location_file(self):
        app = self.app
        lid = next(i for i in app.lists if app.lists[i].get("folder"))
        app.switch_list(lid)
        self.win(1, 2)
        path = self.one(h.cp.config.LOCATIONS_DIR, "Killers")
        app = self.restart(lambda: pathlib.Path(path).write_text("{broken"))
        self.assertIn(lid, app.lists)
        self.assertEqual((len(app.folders), len(app.list_members(lid))), (1, 3))
        self.assertEqual(app.mode.progress(lid)["completed"], set(self.c[:2]))
        self.assertTrue(os.path.exists(path + ".damaged"))
        app = self.restart()
        self.assertEqual(app.mode.progress(lid)["completed"], set(self.c[:2]))

    def test_a_locked_or_damaged_list_file_is_not_deleted(self):
        lid = self.app.create_list("Mine", self.c[:2])
        path = self.one(h.cp.config.LISTS_DIR, "Mine")
        real = open

        def locked(file, *a, **k):
            """open(), but the list file is in use."""
            if str(file) == path and "w" not in (a[0] if a else k.get("mode", "r")):
                raise PermissionError(13, "in use")
            return real(file, *a, **k)
        with mock.patch("builtins.open", locked):
            app = self.restart()
            app.save_state()
        self.assertNotIn(lid, app.lists)
        self.assertTrue(os.path.exists(path))
        app = self.restart()
        self.assertEqual(app.lists[lid]["files"], set(self.c[:2]), "back again")
        self.restart(lambda: pathlib.Path(path).write_text("[1, 2"))
        self.assertTrue(os.path.exists(path + ".damaged"))

    def test_strange_numbers(self):
        app = self.app
        self.win(1)
        mine = app.create_list("Mine", self.c[:2])
        run = self.one(h.cp.config.SAVES_DIR, "Roulette")

        def change():
            """Numbers that no clock or counter can show."""
            data = h.read_json(run)
            text = json.dumps(dict(data, lost="X", start="Y", running_since="Y"))
            pathlib.Path(run).write_text(text.replace('"X"', "1e999").replace('"Y"', "1e300"))
            state = h.read_json(h.cp.STATE_FILE)
            h.write_json(h.cp.STATE_FILE, dict(state, list_order=[["x"], {}] + state["list_order"],
                                               location_order=[["x"], {}]))
        app = self.restart(change)
        self.assertIn(mine, app.lists)
        self.assertEqual(app.completed, {self.c[0]})
        self.win(2)
        app.save_state()
        self.assertFalse(app.save_failed)

    def test_a_locked_history_file_is_not_overwritten(self):
        self.win(1, 2)
        path = self.one(h.cp.config.STATS_DIR, "All Characters")
        real, on = open, [True]

        def locked(file, *a, **k):
            """open(), but the history file is in use while on[0] is True."""
            if on[0] and str(file).startswith(path):
                raise PermissionError(13, "in use")
            return real(file, *a, **k)
        with mock.patch("builtins.open", locked):
            app = self.restart()
            self.win(3)
            self.assertEqual(len(app.games), 1)
        self.assertEqual(len(h.read_json(path)["games"]), 2)
        on[0] = False
        app.log_game("lost", self.c[0])
        self.assertEqual([g["result"] for g in h.read_json(path)["games"]], ["won", "won", "won", "lost"])

    def test_two_files_of_one_id_after_an_interrupted_rename(self):
        lid = self.app.create_list("Mine", self.c[:1])
        self.app.add_to_list(lid, self.c[1])
        self.win(1)

        def change():
            """The same list and history again under older names."""
            for folder, part, name in ((h.cp.config.LISTS_DIR, "Mine", "A old"),
                                       (h.cp.config.STATS_DIR, "All Characters", "A old")):
                path = self.one(folder, part)
                data = h.read_json(path)
                if "files" in data:
                    data["files"] = []
                old = path.replace(part, name)
                h.write_json(old, data)
                os.utime(old, (1e9, 1e9))
        app = self.restart(change)
        self.assertEqual(app.lists[lid]["files"], set(self.c[:2]))
        self.assertEqual(len(app.games), 1)

    def test_a_reset_that_could_not_be_written_is_tried_again(self):
        app = self.app
        self.win(1)
        with mock.patch.object(app, "write_run", side_effect=PermissionError(13, "in use")):
            app.mode.reset_run()
        app.save_failed = False
        app.save_state()
        self.assertEqual(app.runs_waiting, [])
        app = self.restart()
        self.assertEqual(app.completed, set())

    def test_the_app_starts_with_strange_types(self):
        self.win(1)
        stats = self.one(h.cp.config.STATS_DIR, "All Characters")
        char = self.one(h.cp.config.CHARS_DIR, "02 Bravo")

        def change():
            """Text, null and lists where numbers and names belong."""
            data = h.read_json(stats)
            data["games"] += [dict(data["games"][0], t="yesterday"), dict(data["games"][0], lid=None)]
            h.write_json(stats, data)
            h.write_json(char, dict(h.read_json(char), alt_names=None, alts=3, created="x", name=7))
            h.write_json(h.cp.STATE_FILE + ".bak", h.read_json(h.cp.STATE_FILE))
            h.write_json(h.cp.STATE_FILE, {})
        app = self.restart(change)
        app.set_sort("newest", False)
        self.assertEqual((len(app.games), len(app.characters), app.completed), (1, 3, {self.c[0]}))

    def test_restoring_a_backup_from_another_gamemode(self):
        app = self.app
        app.switch_mode("checkpoint")
        self.win(1)
        data = json.loads(json.dumps(app.backup_data()))
        app.switch_mode("roulette")
        self.win(2)
        app.apply_backup(data)
        self.assertEqual(app.mode.key, "checkpoint")
        self.assertTrue(app.mode.roll_button.winfo_ismapped() or app.mode.panel.winfo_manager())
        self.assertFalse(app.modes["roulette"].panel.winfo_manager())
        app.undo_last()
        self.assertEqual(app.mode.completed, {self.c[0]}, "no Undo from before")


class Windows(unittest.TestCase):
    """Dialogs, Settings, the bars and the speed of the grid."""
    def setUp(self):
        h.reset_data()
        h.write_state(folders=[h.folder("Killers", [f"C{i:02d}" for i in range(1, 31)])], gamemode="checkpoint")
        self.app = h.start(answer=False)
        self.c = list(self.app.list_members())

    def tearDown(self):
        h.close(self.app)

    def win(self, *numbers):
        """Won! for these characters."""
        for n in numbers:
            h.select(self.app, self.c[n - 1])
            self.app.mode.mark_completed()

    def test_a_dialog_after_a_file_chooser_keeps_the_grab(self):
        app = self.app
        app.open_settings()
        h.pump(app, 5)
        app.reclaim_after_chooser(app.settings_win)
        box = tk.Toplevel(app)
        app.make_modal(box)
        h.pump(app, 40)
        self.assertIs(app.grab_current().winfo_toplevel(), box)
        box.destroy()
        app.settings_win.grab_release()
        app.reclaim_after_chooser(app.settings_win)
        h.pump(app, 40)
        self.assertIs(app.grab_current().winfo_toplevel(), app.settings_win)

    def test_ctrl_z_in_the_search_box(self):
        app = self.app
        self.win(1)
        app.search_entry.focus_force()
        h.pump(app, 5)
        app.search_entry.event_generate("<Control-z>")
        h.pump(app, 5)
        self.assertEqual(len(app.completed), 1)
        app.grid_canvas.focus_force()
        app.event_generate("<Control-z>")
        h.pump(app, 5)
        self.assertEqual(len(app.completed), 0)

    def test_settings_without_effect_are_dimmed(self):
        app, mode = self.app, self.app.mode
        app.settings_tab = "gameplay"
        app.open_settings()
        h.pump(app, 5)
        w = app.mode_widgets

        def dimmed(attr):
            """Is the number of this setting grey?"""
            return str(w["checkpoint", attr].cget("fg")) == h.cp.theme.DIM
        self.assertEqual((dimmed("distance"), dimmed("own_max")), (False, True))
        mode.set_own_checkpoints(True)
        self.assertEqual((dimmed("distance"), dimmed("own_max")), (True, False))
        self.assertTrue(w["checkpoint", "pick_and_roll"].enabled)
        mode.set_picking("free")
        self.assertFalse(w["checkpoint", "pick_and_roll"].enabled)

    def test_only_a_new_checkpoint_lights_its_flag(self):
        app, mode = self.app, self.app.mode
        self.win(*range(1, 11))
        self.assertEqual(list(mode.stats.lit), [10])
        lid = app.create_list("Mine", self.c[:8])
        app.switch_list(lid)
        app.switch_list(h.cp.MAIN_LIST)
        self.assertEqual(mode.stats.lit, {})
        mode.set_own_checkpoints(True)
        self.win(11)
        mode.place_checkpoint()
        self.assertEqual(list(mode.stats.lit), [11])

    def test_the_undo_bar_fits_into_a_small_grid(self):
        app = self.app
        app.geometry("%dx%d" % app.minsize())
        h.pump(app, 20)
        app.offer_undo("Lost with The Unspeakable Longname Of Horror \u00b7 99 characters open again " * 2, lambda: None)
        h.pump(app, 5)
        self.assertLessEqual(app.undo_bar.winfo_reqwidth(), app.undo_bar.master.winfo_width())

    def test_text_widths_are_remembered(self):
        app = self.app
        app.draw_grid()
        with mock.patch("tkinter.font.Font.measure", side_effect=AssertionError("asked again")):
            app.draw_grid()


if __name__ == "__main__":
    unittest.main(verbosity=2)
