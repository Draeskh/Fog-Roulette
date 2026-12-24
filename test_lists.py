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
