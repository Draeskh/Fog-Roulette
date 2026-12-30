"""Lists: each list keeps its own progress, lives and excluded characters."""
import unittest

import helpers as h


class Lists(unittest.TestCase):
    def setUp(self):
        h.reset_data()
        self.pics = h.folder("Killers", ["Alpha", "Bravo", "Charlie", "Delta"])
        h.write_state(folders=[self.pics])
        self.app = h.start()

    def tearDown(self):
        h.close(self.app)

    def test_own_list_with_its_own_progress(self):
        app = self.app
        lid = app.create_list("Favourites", [h.cid("01 Alpha.png"), h.cid("02 Bravo.png")])
        app.switch_list(lid)
        h.pump(app, 3)
        self.assertEqual(app.characters, [h.cid("01 Alpha.png"), h.cid("02 Bravo.png")])
        h.select(app, h.cid("01 Alpha.png"))
        app.mode.mark_completed()
        app.archive_character(h.cid("02 Bravo.png"))
        self.assertEqual(app.characters, [h.cid("01 Alpha.png")])
        app.switch_list(h.cp.MAIN_LIST)                  # other lists are not affected
        h.pump(app, 3)
        self.assertEqual(app.done_set(), set())
        self.assertEqual(len(app.characters), 4)
        h.close(app)
        self.app = app = h.start()                       # and it is all remembered
        app.switch_list(lid)
        h.pump(app, 3)
        self.assertEqual(app.done_set(), {h.cid("01 Alpha.png")})
        self.assertIn(h.cid("02 Bravo.png"), app.archived)

    def names(self):
        """The names of the lists in the order shown (without the two that are empty here)."""
        return [self.app.lists[lid]["name"] for lid in self.app.lists_in_order()
                if lid not in ("perks", "equipment", "addons")]

    def three_lists(self):
        """Three lists besides All Characters and Killers (4 characters each)."""
        app, chars = self.app, sorted(self.app.characters)
        for name, n in (("Part 10", 3), ("part 2", 1), ("Alpha", 2)):
            app.create_list(name, chars[:n])

    def test_sorting_the_lists(self):
        self.three_lists()
        own = ["All Characters", "Killers", "Part 10", "part 2", "Alpha"]
        self.assertEqual(self.names(), own)
        app = self.app
        app.open_settings("lists")
        h.pump(app, 5)
        for sort, expected in (("name", ["Alpha", "Killers", "part 2", "Part 10"]),
                               ("name_down", ["Part 10", "part 2", "Killers", "Alpha"]),
                               ("most", ["Killers", "Part 10", "Alpha", "part 2"]),
                               ("fewest", ["part 2", "Alpha", "Part 10", "Killers"])):
            app.set_list_sort(sort)
            self.assertEqual(self.names(), ["All Characters"] + expected, sort)
            self.assertEqual(list(app.list_rows.rows), app.lists_in_order(), "the rows as well")
        self.assertTrue(h.wait_until(app, lambda: not app.list_rows.job, 5), "the rows come to rest")
        app.set_list_sort("name")
        h.close(app)
        self.app = app = h.start()
        self.assertEqual((app.list_sort, self.names()[1]), ("name", "Alpha"), "remembered")
        app.set_list_sort("own")
        self.assertEqual(self.names(), own, "the own order was kept")

    def drag(self, lid, steps):
        """Pulls the row of a list down by so many rows (up when negative) and lets it go."""
        app, rows = self.app, self.app.list_rows
        page, holder, row = app.settings_canvas, app.settings_holder, rows.rows[lid]
        page.yview_moveto(max(0, row.winfo_rooty() - holder.winfo_rooty() - page.winfo_height() // 2)
                          / holder.winfo_height())            # a mouse can only take what is visible
        h.wait_until(app, lambda: not rows.job, 5)
        h.pump(app, 2)
        frame = list(rows.rows.values())
        pitch, y = frame[1].winfo_y() - frame[0].winfo_y(), rows.rows[lid].winfo_rooty() + 8
        rows.press(lid, y)
        for part in (.3, .7, 1):
            rows.motion(round(y + part * steps * pitch))
            h.pump(app, 3)
        self.assertTrue(rows.dragging)
        rows.release()

    def test_dragging_a_list(self):
        self.three_lists()
        app, played = self.app, []
        app.open_settings("lists")
        h.pump(app, 5)
        app.sound.play = lambda event, *_a, **_k: played.append(event)
        ids = {app.lists[lid]["name"]: lid for lid in app.list_order}
        height, frames = app.lists_box.winfo_height(), dict(app.list_rows.rows)
        hidden = []                                       # a row that is hidden for a moment flashes
        for frame in frames.values():
            frame.bind("<Unmap>", lambda e: hidden.append(e), add="+")
        self.drag(ids["Alpha"], -3)
        own = ["All Characters", "Alpha", "Killers", "Part 10", "part 2"]
        self.assertEqual((self.names(), played), (own, ["list_moved"]))
        self.assertTrue(h.wait_until(app, lambda: not app.list_rows.job, 5))
        h.pump(app, 3)
        self.assertEqual(app.lists_box.winfo_height(), height, "nothing below it moves")
        self.assertEqual((app.list_rows.rows, hidden), (frames, []), "the same rows, always visible")
        self.assertEqual(sorted(app.list_rows.rows.values(), key=lambda f: f.winfo_y()),
                         list(app.list_rows.rows.values()))
        # A click only selects; a small movement of the hand is still a click.
        app.list_rows.press(ids["Killers"], 100)
        app.list_rows.motion(101)
        app.list_rows.release()
        self.assertEqual((app.settings_list_sel, self.names(), len(played)), (ids["Killers"], own, 1))
        # Dragged while sorted: what is seen becomes the own order. All Characters moves as well.
        app.set_list_sort("name_down")
        h.wait_until(app, lambda: not app.list_rows.job, 5)
        self.drag(h.cp.MAIN_LIST, 9)                      # far beyond the end
        own = ["Part 10", "part 2", "Killers", "Alpha", "All Characters"]
        self.assertEqual((app.list_sort, self.names()), ("own", own))
        # Put back to the same place: nothing changes. Redrawn during a drag: the drag ends.
        self.drag(ids["Alpha"], 0.3)
        self.assertEqual((self.names(), len(played)), (own, 2))
        app.list_rows.press(ids["Alpha"], 100)
        app.list_rows.motion(300)
        app.refresh_lists_card()
        app.list_rows.release()
        h.pump(app, 3)
        self.assertEqual((self.names(), app.list_rows.job), (own, None))
        backup = app.backup_data()
        h.close(app)
        self.app = app = h.start()
        self.assertEqual(self.names(), own, "remembered, All Characters too")
        app.list_order.reverse()
        app.apply_backup(backup)
        self.assertEqual(self.names(), own, "and in a backup")

    def test_membership_and_names(self):
        app = self.app
        lid = app.create_list("Mine")
        app.toggle_list_member(lid, h.cid("03 Charlie.png"))
        self.assertIn(h.cid("03 Charlie.png"), app.lists[lid]["files"])
        app.toggle_list_member(lid, h.cid("03 Charlie.png"))
        self.assertNotIn(h.cid("03 Charlie.png"), app.lists[lid]["files"])
        self.assertEqual(app.list_name_error("Mine"), "", "the same name is allowed (ids tell them apart)")
        self.assertFalse(app.list_name_error("Other"))

    def test_delete_list(self):
        app = self.app
        lid = app.create_list("Temporary", [h.cid("01 Alpha.png")])
        app.switch_list(lid)
        app.delete_list(lid)
        h.pump(app, 3)
        self.assertNotIn(lid, app.lists)
        self.assertEqual(app.active_list, h.cp.MAIN_LIST)

    def test_restore_all_keeps_characters_whose_image_is_missing(self):
        app = self.app
        app.archive_character(h.cid("01 Alpha.png"))
        app.archived.add("09 Away For Now.png")              # its image is missing right now
        app.restore_all()
        self.assertNotIn(h.cid("01 Alpha.png"), app.archived)
        self.assertIn("09 Away For Now.png", app.archived)
        self.assertIn("09 Away For Now.png", h.read_state()["lists"][0]["archived"])

    def test_excluded_characters_are_never_rolled(self):
        app = self.app
        app.archive_character(h.cid("01 Alpha.png"))
        app.archive_character(h.cid("02 Bravo.png"))
        for _ in range(4):
            self.assertIn(h.roll(app), (h.cid("03 Charlie.png"), h.cid("04 Delta.png")))
        app.restore_character(h.cid("01 Alpha.png"))
        self.assertIn(h.cid("01 Alpha.png"), app.characters)


if __name__ == "__main__":
    unittest.main(verbosity=2)
