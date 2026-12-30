"""Undo bar, the window (narrow header, menus, title bars), search box, history and runs,
and Relocate."""
import os
import shutil
import tkinter as tk
import unittest

import helpers as h


def descendants(widget):
    """Every widget inside widget, at any depth."""
    out = []
    for child in widget.winfo_children():
        out.append(child)
        out.extend(descendants(child))
    return out


class Undo(unittest.TestCase):
    def setUp(self):
        h.reset_data()
        self.pics = h.folder("Killers", ["Alpha", "Bravo", "Charlie"])
        h.write_state(folders=[self.pics], lives_enabled=True, lives_max=2)
        self.app = h.start(answer=False)

    def tearDown(self):
        h.close(self.app)

    def test_undo_exclude_brings_back_the_pick(self):
        app = self.app
        h.select(app, h.cid("02 Bravo.png"))
        app.archive_character(h.cid("02 Bravo.png"))
        h.pump(app, 3)
        self.assertNotIn(h.cid("02 Bravo.png"), app.characters)
        self.assertTrue(app.undo_bar.winfo_ismapped(), "the Undo bar is shown")
        self.assertIn("Bravo", app.undo_bar.text)
        app.undo_last()
        h.pump(app, 3)
        self.assertIn(h.cid("02 Bravo.png"), app.characters)
        self.assertEqual(app.current, h.cid("02 Bravo.png"), "it is the pick again")
        self.assertFalse(app.undo_bar.winfo_ismapped(), "the bar is gone")
        self.assertNotIn(h.cid("02 Bravo.png"), h.read_state()["lists"][0]["archived"])

    def test_undo_lost_with_ctrl_z_and_on_the_right_list(self):
        app = self.app
        h.select(app, h.cid("02 Bravo.png"))
        app.mode.lose_life()
        self.assertEqual(app.mode.lives_left(), 1)
        lid = app.active_list
        app.switch_list(app.create_list("Other", [h.cid("01 Alpha.png")]))
        app.focus_force()
        h.pump(app, 3)
        app.event_generate("<Control-z>")
        h.pump(app, 3)
        self.assertEqual(app.mode.progress(lid)["lost"], 0, "the life came back on its own list")
        app.undo_last()                                    # nothing left to undo
        self.assertEqual(app.mode.progress(lid)["lost"], 0)

    def test_undo_can_be_switched_off_and_its_time_set(self):
        app = self.app
        app.set_undo_enabled(False)
        h.select(app, h.cid("02 Bravo.png"))
        app.mode.lose_life()
        h.pump(app, 2)
        self.assertFalse(app.undo_bar.winfo_ismapped(), "no bar while Undo is off")
        app.undo_last()
        self.assertEqual(app.mode.lost, 1, "and Ctrl+Z does nothing")
        app.set_undo_enabled(True)
        app.on_undo_seconds(100)
        self.assertEqual(app.undo_seconds, 20)
        app.on_undo_seconds(0)
        self.assertEqual(app.undo_seconds, 2)
        app.save_state()
        state = h.read_state()
        self.assertEqual((state["undo_enabled"], state["undo_seconds"]), (True, 2))

    def test_undo_bar_hides_itself(self):
        app = self.app
        app.undo_seconds = 0.3
        h.select(app, h.cid("02 Bravo.png"))
        app.mode.lose_life()
        h.pump(app, 2)
        self.assertTrue(app.undo_bar.winfo_ismapped())
        self.assertTrue(h.wait_until(app, lambda: not app.undo_bar.winfo_ismapped(), 3))
        app.undo_last()
        self.assertEqual(app.mode.lost, 1, "too late to undo")


class Window(unittest.TestCase):
    """The header row in a narrow window, menus and title bars that are cleaned up."""

    def setUp(self):
        h.reset_data()
        self.pics = h.folder("Killers", ["Alpha", "Bravo"])
        h.write_state(folders=[self.pics])
        self.app = h.start()

    def tearDown(self):
        h.close(self.app)

    def header_fits(self):
        """True when every visible part of the header lies inside it."""
        app = self.app
        head = app.head_row
        for w in head.pack_slaves():
            if w.winfo_ismapped() and w.winfo_x() + w.winfo_width() > head.winfo_width() + 1:
                return False
        return True

    def test_narrow_window_keeps_the_header_whole(self):
        app = self.app
        for width in (app.minsize()[0], 1300, 1900):
            app.geometry(f"{width}x900")
            h.pump(app, 15)
            self.assertTrue(self.header_fits(), f"cut off at {width} px")
            self.assertTrue(app.search_box.winfo_ismapped(), f"no search box at {width} px")
        self.assertFalse(app.search_in_tip, "wide: the search box is back in the header")
        app.geometry(f"{app.minsize()[0]}x900")
        h.pump(app, 15)
        if app.search_in_tip:
            tip = app.hint_label
            if tip.winfo_ismapped():                     # only when it fits next to the box
                self.assertLessEqual(tip.winfo_rootx() + tip.winfo_width(),
                                     app.search_box.winfo_rootx(), "the tip makes room")
            box = app.search_box

            def on_top():
                """Is the search box what the mouse would meet there? The window is raised first:
                other tests run at the same time, and their windows can lie over this one."""
                app.attributes("-topmost", True)
                app.lift()
                app.update_idletasks()
                under = app.winfo_containing(box.winfo_rootx() + box.winfo_width() // 2,
                                             box.winfo_rooty() + box.winfo_height() // 2)
                return str(under).startswith(str(box))
            self.assertTrue(h.wait_until(app, on_top, 5), "the search box is on top, not hidden")

    def test_list_name_and_search_box_fit_a_narrowed_header(self):
        app = self.app
        app.lists[app.active_list]["name"] = "Killers And Survivors Of The Fog Forever"
        app.update_buttons()
        width = app.minsize()[0] + 120
        app.geometry(f"{width}x900")
        h.pump(app, 15)
        btn = app.list_button
        self.assertLessEqual(app.f_list.measure(btn.text), int(btn.cget("width")) - h.cp.theme.px(40),
                             "the list name is cut to the narrowed button")
        placed = app.search_in_tip
        app.search_var.set("al")                          # the x button appears
        h.pump(app, 10)
        self.assertEqual(app.search_in_tip, placed, "typing does not move the search box")
        clear = app.search_clear
        self.assertGreater(clear.winfo_width(), 5, "the x button has room")

    def test_cards_keep_their_height_while_searching(self):
        app = self.app
        app.set_tags_always(True)
        tall = app.cell_size()[1]
        app.search_var.set("zzz")                          # no card matches
        app.apply_search()
        self.assertEqual(app.cell_size()[1], tall)

    def test_menus_do_not_pile_up(self):
        app = self.app
        for _ in range(4):
            menu = app.make_menu()
            app.make_menu(menu)                            # with a submenu
        menus = [w for w in app.winfo_children() if isinstance(w, tk.Menu)]
        self.assertEqual(len(menus), 1, "only the newest menu is kept")

    def test_closed_windows_leave_the_title_bar_list(self):
        app = self.app
        before = len(app.title_bars)
        for _ in range(3):
            app.open_settings()
            h.pump(app, 3)
            app.settings_win.destroy()
            h.pump(app, 3)
        self.assertEqual(len(app.title_bars), before)


class Sorting(unittest.TestCase):
    """The three-dots button above the grid."""

    def test_every_order_and_after_a_restart(self):
        h.reset_data()
        pics = h.folder("Killers", [])
        for f in ("10 Alpha.png", "2 Charlie.png", "001 Bravo.png"):
            h.image(os.path.join(pics, f), h.RED)
        other = h.folder("Survivors", [])
        h.image(os.path.join(other, "1 Zoe.png"), h.RED)
        h.write_state(folders=[pics, other])
        app = h.start()
        try:
            def shown():
                """The names in the grid, in order."""
                return [app.base_name(c) for c in app.grid_names]
            app.draw_grid()
            self.assertEqual(shown(), ["Bravo", "Zoe", "Charlie", "Alpha"], "by the number's value")
            h.select(app, h.cid("001 Bravo.png"))
            app.mode.mark_completed()
            app.char_entry(h.cid("2 Charlie.png"))["created"] += 100
            for mode, order in (("name", ["Alpha", "Bravo", "Charlie", "Zoe"]),
                                ("location", ["Bravo", "Charlie", "Alpha", "Zoe"]),
                                ("open", ["Zoe", "Charlie", "Alpha", "Bravo"]),
                                ("newest", ["Charlie", "Bravo", "Zoe", "Alpha"])):
                app.set_sort(mode)
                self.assertEqual(shown(), order, mode)
            app.set_sort("name", True)
            self.assertEqual(shown(), ["Zoe", "Charlie", "Bravo", "Alpha"], "reversed")
            menus = []
            app.popup_menu = lambda menu, x, y: menus.append(menu)
            app.open_sort_menu()
            self.assertEqual(menus[0].entrycget(menus[0].index("end") - 2, "label").strip(), "\u2713   Reverse Order")
            dots, tip = app.sort_button, app.hint_label
            app.geometry(f"{h.cp.theme.px(1400)}x700")
            h.pump(app, 10)
            self.assertLessEqual(tip.winfo_rootx() + tip.winfo_width(), dots.winfo_rootx(),
                                 "the tip is left of the button")
            h.close(app)
            app = h.start()
            app.draw_grid()
            self.assertEqual(shown(), ["Zoe", "Charlie", "Bravo", "Alpha"], "kept after a restart")
        finally:
            h.close(app)


class Search(unittest.TestCase):
    def setUp(self):
        h.reset_data()
        self.pics = h.folder("Killers", ["The Trapper", "The Wraith", "The Nurse"])
        h.write_state(folders=[self.pics])
        self.app = h.start()

    def tearDown(self):
        h.close(self.app)

    def test_search_filters_the_grid(self):
        app = self.app
        self.assertEqual(len(app.grid_names), 3)
        app.search_var.set("wra")
        app.apply_search()
        self.assertEqual(app.grid_names, [h.cid("02 The Wraith.png")])
        self.assertEqual(len(app.characters), 3, "the search does not change what is in play")
        app.search_var.set("zzz")
        app.apply_search()
        self.assertEqual(app.grid_names, [])
        app.clear_search()
        self.assertEqual(len(app.grid_names), 3)

    def test_clicks_use_the_filtered_cards(self):
        app = self.app
        app.search_var.set("nurse")
        app.apply_search()
        h.pump(app, 3)
        x0, y0 = app.cell_xy(0)
        idx = app.cell_at(x0 + 20, y0 + 20)
        self.assertEqual(app.grid_names[idx], h.cid("03 The Nurse.png"))

    def test_space_types_into_the_box_and_a_roll_clears_it(self):
        app = self.app
        app.search_entry.focus_force()
        h.pump(app, 3)
        app.search_entry.event_generate("<space>")
        h.pump(app, 3)
        self.assertFalse(app.rolling, "Space in the search box must not roll")
        app.search_var.set("trap")
        app.apply_search()
        app.focus_set()
        h.roll(app)
        self.assertEqual(app.search_var.get(), "", "a roll shows every card again")
        self.assertEqual(len(app.grid_names), 3)


class Runs(unittest.TestCase):
    """Finished runs: won (all completed), lost (no lives left), reset (given up)."""

    def setUp(self):
        h.reset_data()
        self.pics = h.folder("Killers", ["Alpha", "Bravo"])
        h.write_state(folders=[self.pics], lives_enabled=True, lives_max=1)
        self.app = h.start(answer=False)

    def tearDown(self):
        h.close(self.app)

    def complete(self, name):
        h.select(self.app, name)
        self.app.mode.mark_completed()

    def test_won_lost_and_reset_runs(self):
        app = self.app
        self.complete(h.cid("01 Alpha.png"))
        self.complete(h.cid("02 Bravo.png"))
        self.assertEqual([e["result"] for e in app.runs], ["won"])
        self.assertEqual((app.runs[0]["done"], app.runs[0]["total"]), (2, 2))
        app.mode.reset_run()
        self.assertEqual(len(app.runs), 1, "resetting a finished run adds nothing")
        h.select(app, h.cid("01 Alpha.png"))
        app.mode.lose_life()                                   # the only life
        self.assertEqual(app.runs[-1]["result"], "lost")
        self.assertEqual((app.runs[-1]["lost"], app.runs[-1]["lives"]), (1, 1))
        app.mode.reset_run()
        self.complete(h.cid("01 Alpha.png"))
        app.mode.reset_run()                                   # given up halfway
        self.assertEqual([e["result"] for e in app.runs], ["won", "lost", "reset"])
        saved = h.read_json(os.path.join(h.cp.STATS_DIR, "Roulette", "All Characters (main).json"))
        self.assertEqual(len(saved["runs"]), 3, "the runs are saved in the list's own file")
        self.assertNotIn("history", h.read_state(), "not in state.json any more")

    def test_undo_takes_the_entry_back(self):
        app = self.app
        h.select(app, h.cid("01 Alpha.png"))
        app.mode.lose_life()
        self.assertEqual(app.runs[-1]["result"], "lost")
        app.undo_last()
        self.assertEqual(app.runs, [], "the loss was undone, so the run goes on")
        self.assertEqual(app.games, [], "and the game is gone too")
        self.assertIsNone(app.mode.progress()["run_start"], "nothing was played yet")
        self.complete(h.cid("01 Alpha.png"))
        self.complete(h.cid("02 Bravo.png"))
        app.mode.complete_action()                             # Undo Won
        self.assertEqual(app.runs, [])
        self.assertEqual([g["char"] for g in app.games], [h.cid("01 Alpha.png")])

    def test_a_run_keeps_its_start_time(self):
        import time
        app = self.app
        app.mode.progress()["run_start"] = time.time() - 3600    # began an hour ago
        app.mode.end_run("reset")
        run = app.runs[-1]
        self.assertAlmostEqual(run["end"] - run["start"], 3600, delta=5)
        self.assertIsNone(app.mode.progress()["run_start"])



class GameHistory(unittest.TestCase):
    """Every Won! and Lost! with its character, per list, also with Lives and Completion off."""

    def setUp(self):
        h.reset_data()
        self.pics = h.folder("Killers", ["Alpha", "Bravo", "Charlie"])
        h.write_state(folders=[self.pics], lives_enabled=False, completion_enabled=False)
        self.app = h.start(answer=False)

    def tearDown(self):
        h.close(self.app)

    def play(self, name, won=True):
        h.select(self.app, name)
        (self.app.mode.mark_completed if won else self.app.mode.lose_life)()

    def test_won_and_lost_are_recorded_without_lives_and_completion(self):
        app = self.app
        self.assertFalse(app.mode.complete_button.enabled, "needs a pick")
        self.play(h.cid("01 Alpha.png"))
        self.play(h.cid("01 Alpha.png"))                          # the same character again
        self.play(h.cid("02 Bravo.png"), won=False)
        self.assertEqual([(g["char"], g["result"]) for g in app.games],
                         [(h.cid("01 Alpha.png"), "won"), (h.cid("01 Alpha.png"), "won"), (h.cid("02 Bravo.png"), "lost")])
        self.assertEqual(app.games[0]["name"], "Alpha")
        self.assertEqual(app.done_set(), set())
        self.assertEqual(app.mode.lost, 0, "no lives taken while Lives are off")
        self.assertEqual(len(h.read_json(os.path.join(h.cp.STATS_DIR, "Roulette", "All Characters (main).json"))["games"]), 3)
        app.undo_last()                                    # the Undo bar after Lost!
        self.assertEqual(len(app.games), 2)

    def test_numbers_and_streaks(self):
        app = self.app
        for name, won in ((h.cid("01 Alpha.png"), True), (h.cid("02 Bravo.png"), False), (h.cid("01 Alpha.png"), True),
                          (h.cid("03 Charlie.png"), True), (h.cid("02 Bravo.png"), True)):
            self.play(name, won)
        st = app.history_stats(app.history_games(app.active_list, ("won", "lost")))
        self.assertEqual((st["won"], st["lost"], st["rate"], st["streak"], st["best"]),
                         (4, 1, 80, 3, 3))
        rows = app.character_stats(app.history_games(app.active_list), "games")
        self.assertEqual(rows[0][:4], (h.cid("01 Alpha.png"), "Alpha", 2, 0))
        self.assertEqual([r[0] for r in app.character_stats(app.games, "name")],
                         [h.cid("01 Alpha.png"), h.cid("02 Bravo.png"), h.cid("03 Charlie.png")])

    def test_rolling_history_and_switching_it_off(self):
        app = self.app
        h.roll(app)
        self.assertEqual(app.games, [], "rolls are only recorded with Rolling history on")
        app.set_roll_history(True)
        h.roll(app)
        self.assertEqual([g["result"] for g in app.games], ["rolled"])
        app.set_history_enabled(False)
        h.roll(app)
        self.play(h.cid("01 Alpha.png"))
        self.assertEqual(len(app.games), 1, "nothing is recorded while History is off")
        self.assertFalse(h.read_state()["history_enabled"])
        self.assertTrue(h.read_state()["roll_history"])

    def test_each_list_has_its_own_history_and_reset(self):
        app = self.app
        self.play(h.cid("01 Alpha.png"))
        mine = app.create_list("Mine", [h.cid("02 Bravo.png"), h.cid("03 Charlie.png")])
        app.switch_list(mine)
        self.play(h.cid("02 Bravo.png"), won=False)
        self.assertEqual(len(app.history_games(mine)), 1)
        self.assertEqual(len(app.history_games(None)), 2)
        app.open_history()
        h.pump(app, 5)
        self.assertEqual(app.history_filter, mine, "opens on the open list")
        for view in ("chars", "runs", "games"):
            app.show_history_view(view)
            h.pump(app, 2)
        rows = app.history_inner.winfo_children()
        self.assertEqual(len(rows), 1)
        self.assertTrue(app.history_reset_button.enabled)
        app.set_history_filter(None)
        self.assertEqual(len(app.history_inner.winfo_children()), 2)
        self.assertFalse(app.history_reset_button.enabled, "only one list at a time")
        app.set_history_filter(mine)
        app.ask.answer = True
        app.reset_history()
        self.assertEqual(app.history_games(mine), [])
        self.assertEqual(len(app.history_games(h.cp.MAIN_LIST)), 1, "the other list keeps it")
        app.history_win.destroy()
        h.pump(app, 3)

    def test_one_file_per_list_named_after_the_list(self):
        app = self.app
        self.play(h.cid("01 Alpha.png"))
        mine = app.create_list("Mine", [h.cid("02 Bravo.png")])
        app.switch_list(mine)
        self.play(h.cid("02 Bravo.png"), won=False)
        files = sorted(os.listdir(os.path.join(h.cp.STATS_DIR, "Roulette")))
        self.assertEqual(files, sorted(["All Characters (main).json", f"Mine ({mine}).json"]))
        data = h.read_json(os.path.join(h.cp.STATS_DIR, "Roulette", f"Mine ({mine}).json"))
        self.assertEqual((data["list"], len(data["games"])), ("Mine", 1))
        app.prompt_text = lambda *a, **k: "Best: of?"          # rename (with forbidden characters)
        app.rename_list_dialog(mine)
        self.assertEqual(sorted(os.listdir(os.path.join(h.cp.STATS_DIR, "Roulette"))),
                         sorted(["All Characters (main).json", f"Best of ({mine}).json"]),
                         "the file is renamed along, the old one is gone")
        app.clear_list_history(mine)
        self.assertEqual(os.listdir(os.path.join(h.cp.STATS_DIR, "Roulette")), ["All Characters (main).json"],
                         "its file is deleted")
        h.close(self.app)
        self.app = h.start()
        self.assertEqual([g["char"] for g in self.app.games], [h.cid("01 Alpha.png")])

    def test_delete_entry_with_right_click(self):
        app = self.app
        self.play(h.cid("01 Alpha.png"))
        self.play(h.cid("02 Bravo.png"), won=False)
        app.open_history()
        h.pump(app, 5)
        rows = app.history_inner.winfo_children()
        self.assertEqual(len(rows), 2)
        menus = []
        app.popup_menu = lambda menu, x, y: menus.append(menu)
        rows[0].event_generate("<Button-3>", x=5, y=5)       # the newest: Bravo, lost
        h.pump(app, 3)
        self.assertEqual(menus[0].entrycget(0, "label"), "Delete Entry")
        menus[0].invoke(0)
        h.pump(app, 3)
        self.assertEqual([(g["char"], g["result"]) for g in app.games], [(h.cid("01 Alpha.png"), "won")])
        self.assertEqual(len(app.history_inner.winfo_children()), 1)
        app.history_win.destroy()
        h.pump(app, 3)

    def test_removing_a_list_asks_about_its_history(self):
        app = self.app
        for keep in (False, True):
            lid = app.create_list("Temp", [h.cid("02 Bravo.png")])
            app.switch_list(lid)
            self.play(h.cid("02 Bravo.png"))
            app.ask.answer = lambda title: title == "Remove List" or (
                title == "Delete Its Statistics Too?" and not keep)
            app.delete_list(lid)
            self.assertIn("Delete Its Statistics Too?", app.ask.titles)
            self.assertEqual(bool(app.history_games(lid)), keep)
            app.ask.titles.clear()
        no_history = app.create_list("Empty", [h.cid("02 Bravo.png")])
        app.ask.answer = True
        app.delete_list(no_history)
        self.assertNotIn("Delete Its Statistics Too?", app.ask.titles, "nothing to ask about")

    def test_export_csv(self):
        app = self.app
        self.play(h.cid("01 Alpha.png"))
        self.play(h.cid("02 Bravo.png"), won=False)
        path = os.path.join(h.TMP, "history.csv")
        app.write_history_csv(path, app.games, "Roulette")
        with open(path, encoding="utf-8-sig") as f:
            lines = f.read().splitlines()
        self.assertEqual(lines[0], "Date;Time;Gamemode;List;Character;Result")
        self.assertTrue(lines[1].endswith(";Roulette;All Characters;Alpha;Won"), lines[1])
        self.assertTrue(lines[2].endswith(";Bravo;Lost"), lines[2])

    def test_history_survives_a_restart_and_goes_into_backups(self):
        self.play(h.cid("01 Alpha.png"))
        h.close(self.app)
        self.app = h.start()
        self.assertEqual([g["char"] for g in self.app.games], [h.cid("01 Alpha.png")])
        self.assertEqual(len(self.app.backup_data()["history"]["games"]), 1)


class Locations(unittest.TestCase):
    def setUp(self):
        h.reset_data()
        self.app = None

    def tearDown(self):
        if self.app is not None:
            h.close(self.app)

    def test_relocate_keeps_the_list_and_progress(self):
        a = h.folder("Killers", ["Alpha", "Bravo"])
        h.write_state(folders=[a])
        self.app = h.start()
        lid = self.app.folder_list_id(a)
        self.app.switch_list(lid)                        # progress on the location's own list
        h.select(self.app, h.cid("01 Alpha.png"))
        self.app.mode.mark_completed()
        h.close(self.app)
        moved = a + " moved"
        shutil.move(a, moved)
        self.app = app = h.start()
        self.assertEqual(app.all_files, [])
        app.settings_tab = "characters"
        app.open_settings()
        h.pump(app, 5)
        buttons = [w for w in descendants(app.locations_box)
                   if getattr(w, "text", None) == "Relocate\u2026"]
        self.assertEqual(len(buttons), 1, "a missing folder offers Relocate")
        self.assertTrue(app.relocate_location(a, moved))
        self.assertEqual(app.folder_list_id(moved), lid, "the same list")
        self.assertIn(h.cid("01 Alpha.png"), app.mode.progress(lid)["completed"])
        self.assertEqual(len(app.all_files), 2)
        self.assertEqual(h.read_state()["folders"], [os.path.normpath(moved)])
        self.assertFalse(app.relocate_location(moved, moved), "can't be added twice")
        app.settings_win.destroy()
        h.pump(app, 3)


if __name__ == "__main__":
    unittest.main()
