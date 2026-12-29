"""The numbers on the character cards: place in the grid (left) and file number (right)."""
import os
import unittest
from unittest import mock

import helpers as h


class Numbers(unittest.TestCase):
    def setUp(self):
        h.reset_data()
        self.pics = h.folder("Killers", ["Alpha", "Bravo", "Charlie"])
        h.image(os.path.join(self.pics, "005 Delta.png"), (90, 160, 90))
        h.write_state(folders=[self.pics])
        self.app = h.start(answer=False)

    def tearDown(self):
        h.close(self.app)

    def shown(self, tag="number"):
        """The numbers on the cards, in the order of the grid ("file_number": those on the right)."""
        c = self.app.grid_canvas
        return [c.itemcget(i, "text") for i in c.find_withtag(tag)]

    def names(self):
        """The names on the cards, in the order of the grid."""
        return [self.app.shown_name(n) for n in self.app.grid_names]

    def test_the_place_in_the_grid(self):
        app = self.app
        self.assertEqual(self.shown(), ["1.", "2.", "3.", "4."])
        app.set_sort("name", True)
        self.assertEqual((self.names()[0], self.shown()), ("Delta", ["1.", "2.", "3.", "4."]), "counted again")
        app.search_var.set("alpha")
        app.apply_search()
        self.assertEqual(self.shown(), ["4."], "a search does not count again")
        app.clear_search()
        app.set_sort("number", False)
        app.archive_character(h.cid("02 Bravo.png"))
        self.assertEqual(self.shown(), ["1.", "2.", "3."])
        lid = app.create_list("Mine", [h.cid("03 Charlie.png"), h.cid("005 Delta.png")])
        app.switch_list(lid)
        self.assertEqual(self.shown(), ["1.", "2."], "of the open list")

    def test_skip_input_zeroes(self):
        app = self.app
        app.settings_tab = "characters"
        app.open_settings()
        h.pump(app, 5)
        self.assertFalse(app.zeroes_toggle.enabled, "only with File Numbers on Cards")
        app.numbers_toggle.command()
        self.assertTrue(app.zeroes_toggle.enabled)
        app.zeroes_toggle.command()
        self.assertEqual(app.zeroes_toggle.text, "On")
        self.assertEqual(self.shown("file_number"), ["1", "2", "3", "5"])
        entry = app.char_entry(app.grid_names[0])
        for file, number in (("000 Alpha.png", "0"), ("0010 Alpha.png", "10"), ("Alpha.png", "")):
            with mock.patch.dict(entry, file=file):
                self.assertEqual(app.shown_digits(app.grid_names[0]), number)
        app.settings_win.destroy()
        h.close(app)
        self.app = app = h.start(answer=False)
        self.assertEqual(self.shown("file_number"), ["1", "2", "3", "5"], "kept after a restart")

    def test_file_numbers(self):
        app = self.app
        app.settings_tab = "characters"
        app.open_settings()
        h.pump(app, 5)
        app.numbers_toggle.command()
        self.assertEqual(app.numbers_toggle.text, "On")
        self.assertEqual(self.shown("file_number"), ["01", "02", "03", "005"])
        app.set_sort("number", True)
        self.assertEqual((self.shown(), self.shown("file_number")),
                         (["1.", "2.", "3.", "4."], ["005", "03", "02", "01"]), "both")
        app.set_sort("number", False)
        app.settings_win.destroy()
        h.close(app)
        self.app = app = h.start(answer=False)
        self.assertEqual(self.shown("file_number"), ["01", "02", "03", "005"], "kept after a restart")
        app.set_file_numbers(False)
        self.assertEqual((self.shown(), self.shown("file_number")), (["1.", "2.", "3.", "4."], []))


if __name__ == "__main__":
    unittest.main(verbosity=2)
