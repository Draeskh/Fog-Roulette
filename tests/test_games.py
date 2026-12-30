"""The drop-down with the games (games.py): only the characters and lists of one game."""
import os
import unittest

import helpers as h


class Games(unittest.TestCase):
    """Two locations of one game (written in two ways), one of another and one without a game."""

    def setUp(self):
        h.reset_data()
        self.paths = {}
        for name, game, who in (("Killers", "Dead by Daylight", ["Trapper", "Wraith"]),
                                ("Survivors", "dead by  daylight", ["Meg"]),
                                ("Heroes", "Another Game", ["Hero", "Rogue"]), ("Loose", None, ["Nobody"])):
            path = self.paths[name] = h.folder(name, who)
            data = {"fog_roulette_resource": True, "type": "characters"}
            h.resource(path, dict(data, game=game) if game else data)
        h.write_state(folders=list(self.paths.values()))
        self.use(h.start())

    def use(self, app):
        """The things the tests need from a newly started app."""
        self.app, self.played = app, []
        app.sound.play = lambda event, *_a, **_k: self.played.append(event)
        self.ids = {app.base_name(c): c for c in app.resources["characters"]}

    def tearDown(self):
        h.close(self.app)

    def menu(self, opener):
        """The entries of a drop-down as [(name, count, checked)], without opening it."""
        seen, real = [], self.app.open_dropdown
        self.app.open_dropdown = lambda _button, entries: seen.extend(entries)
        try:
            opener()
        finally:
            self.app.open_dropdown = real
        return [(e[0], e[3], e[2]) for e in seen if e and e[1:] and e[3]]

    def names(self):
        return sorted(self.app.base_name(c) for c in self.app.characters)

    def test_choosing_a_game(self):
        app = self.app
        self.assertEqual(self.menu(app.open_game_menu), [("All Games", "6", True), ("Another Game", "2", False),
                                                         ("Dead by Daylight", "3", False)])
        mixed = app.create_list("Mixed", [self.ids["Meg"], self.ids["Hero"]])
        heroes = app.create_list("Only Heroes", [self.ids["Hero"]])
        app.create_list("Empty", [])
        app.switch_list(heroes)
        app.switch_game("deadbydaylight")
        self.assertEqual((app.active_list, self.names()), ("main", ["Meg", "Trapper", "Wraith"]))
        self.assertIn("game", self.played)
        self.assertIn("Dead by Daylight", app.game_button.text)
        self.assertEqual(self.menu(app.open_list_menu), [("All Characters", "3", True), ("Killers", "2", False),
                                                         ("Survivors", "1", False), ("Mixed", "1", False)])
        app.switch_list(mixed)
        self.assertEqual(self.names(), ["Meg"])
        app.switch_game("anothergame")
        self.assertEqual((app.active_list, self.names()), (mixed, ["Hero"]), "the list has something of both")
        app.archive_character(self.ids["Hero"])
        self.assertIn("(1)", app.archive_button.text)
        app.switch_game("deadbydaylight")
        self.assertIn("(0)", app.archive_button.text, "excluded, but from another game")
        app.restore_all()
        self.assertEqual(app.archived, {self.ids["Hero"]})
        app.switch_game("")
        self.assertEqual(self.names(), ["Meg"])
        app.switch_list("main")
        self.assertEqual(len(app.characters), 6)

    def test_progress_and_reset(self):
        app, asked = self.app, []
        app.current = self.ids["Hero"]
        app.mode.mark_completed()
        app.switch_game("deadbydaylight")
        self.assertEqual((app.current, app.done_set()), (None, set()))
        app.current = self.ids["Meg"]
        app.mode.mark_completed()
        app.ask = lambda _title, text, **_k: asked.append(text) or False
        app.mode.reset_progress()
        self.assertIn("other games", asked[-1])
        app.switch_game("")
        self.assertEqual(app.done_set(), {self.ids["Hero"], self.ids["Meg"]}, "the same progress")
        app.mode.reset_progress()
        self.assertNotIn("other games", asked[-1])

    def test_kept_and_gone(self):
        app = self.app
        app.switch_game("anothergame")
        h.close(app)
        self.use(h.start())
        app = self.app
        self.assertEqual((app.open_game, self.names()), ("anothergame", ["Hero", "Rogue"]), "after a restart")
        loc = app.loc_for_key(self.paths["Heroes"])
        app.toggle_location(loc.id)
        self.assertEqual((app.open_game, len(app.characters)), ("", 4), "its location is disabled")
        self.assertIn("All Games", app.game_button.text)
        app.toggle_location(loc.id)
        self.assertEqual((app.open_game, len(app.characters)), ("anothergame", 2))
        app.save_resource_file(app.loc_for_key(self.paths["Loose"]), {"characters": ""}, {"game": "Third"})
        self.assertIn("third", app.game_names, "a new game appears at once")
        app.switch_game("third")
        self.assertEqual(self.names(), ["Nobody"])

    def test_a_gamemode_the_game_has_nothing_for(self):
        app = self.app
        app.switch_game("anothergame")
        app.mode.slot_types["main"] = ("perks",) if isinstance(app.mode.slot_types, dict) else None
        app.slots_changed(app.mode)
        self.assertEqual((app.active_list, app.characters), ("perks", []))
        app.switch_mode("loadout")
        app.mode.press_roll()
        self.assertTrue(h.wait_until(app, lambda: not app.rolling, 30))
        self.assertIn(app.current, (self.ids["Hero"], self.ids["Rogue"]))

    def test_the_headline_is_in_the_middle(self):
        app = self.app
        for size in ("1000x800", "1500x800"):
            app.geometry(size)
            h.pump(app, 20)
            label, button = app.headline_label, app.game_button
            middle = label.winfo_rootx() + label.winfo_width() / 2
            self.assertAlmostEqual(middle, app.winfo_rootx() + app.winfo_width() / 2, delta=2)
            self.assertGreater(label.winfo_rootx(), button.winfo_rootx() + button.winfo_width())
            app.set_headline("A Much Longer Headline for It")
            app.update()
            self.assertGreaterEqual(label.winfo_rootx(), button.winfo_rootx() + button.winfo_width())
            app.set_headline("Fog Roulette")


if __name__ == "__main__":
    unittest.main(verbosity=2)
