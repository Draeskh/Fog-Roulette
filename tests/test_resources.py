"""The resource file (fog_roulette.json), the resource types, and the lists that follow from them."""
import json
import os
import unittest
import zipfile

import helpers as h

rs = h.cp.fogroulette.resources
YES = {"fog_roulette_resource": True}
THREE = ["characters", "perks", "equipment"]
ALL = ["main", "perks", "equipment", "addons"]


class Checking(unittest.TestCase):
    """What a resource file can say, without a window."""

    def check(self, data):
        return rs.check(data if isinstance(data, bytes) else json.dumps(data).encode())

    def test_the_least_and_everything(self):
        info = self.check(dict(YES, type="characters"))
        self.assertEqual((info.state, info.contents, info.extras), ("ok", [("characters", "")], {}))
        info = self.check(b"\xef\xbb\xbf" + json.dumps(dict(YES, format=1, name="  My   Game ", version=1.5, contents=[
            {"type": "Perk", "folder": "a\\b/"}, {"type": "characters"}])).encode())
        self.assertEqual((info.state, info.types), ("ok", ["characters", "perks"]))
        self.assertEqual(info.contents, [("perks", "a/b"), ("characters", "")])
        self.assertEqual(info.extras, {"name": "My Game", "version": "1.5"})

    def test_no_and_mistakes(self):
        for flag in (False, None, "true", 1):
            self.assertEqual(self.check({"fog_roulette_resource": flag, "type": "characters"}).state, "off", flag)
        self.assertEqual(self.check({"type": "characters"}).state, "off")
        self.assertIn("line 2", self.check(b'{"fog_roulette_resource": true,\n "type" "x"}').error)
        self.assertIn("newer version", self.check(dict(YES, format=2, type="characters")).error)
        for data in ([], dict(YES), dict(YES, type="maps"), dict(YES, type=[1]), b"\xff\xfe\x00", b"[" * 200000):
            self.assertEqual(self.check(data).state, "bad", str(data)[:40])
        info = self.check(dict(YES, contents=[{"type": "perks", "folder": "../secret"}, {"type": "maps"}, 5,
                                              {"type": "characters", "folder": "C:/x"},
                                              {"type": "equipment", "folder": "e"}]))
        self.assertEqual((info.contents, len(info.notes)), ([("equipment", "e")], 4))

    def test_making_one(self):
        self.assertEqual(rs.make_data({}, {"perks": ""}, {}), dict(YES, format=1, type="perks"))
        data = rs.make_data({"type": "perks", "name": "Old", "mine": 7}, {"perks": "p", "characters": "c"},
                            {"game": "G"})
        self.assertEqual(data, dict(YES, format=1, game="G", mine=7, contents=[
            {"type": "characters", "folder": "c"}, {"type": "perks", "folder": "p"}]))
        problem = h.cp.FogRoulette.resource_problem
        self.assertEqual(problem({"characters": ""}, {"name": "X"}), "")
        for types, extras in (({}, {}), ({"characters": "", "perks": ""}, {}), ({"characters": "../x"}, {}),
                              ({"characters": "A", "perks": "a"}, {}), ({"characters": ""}, {"name": ""}),
                              ({"characters": ""}, {"name": "x" * 41})):
            self.assertTrue(problem(types, extras), (types, extras))


class Types(unittest.TestCase):
    """The table of resource types, without a window."""

    def tearDown(self):
        rs.set_custom_types([])

    def test_names_and_keys(self):
        for text in ("addons", "Add-Ons", "add-on", "ADD ONS"):
            self.assertEqual(rs.find_type(text), "addons", text)
        for text in ("", "maps", None, 5, "-"):
            self.assertIsNone(rs.find_type(text))
        rs.set_custom_types([
            {"key": "side-objectives", "many": "Side Objectives", "one": "Side Objective"},
            {"key": "maps", "many": "Realms", "one": "Realm"},                    # was renamed
            {"key": "perks", "many": "My Perks", "one": "My Perk"}, {"key": "x"}, 7,        # all wrong
            {"key": "a:b", "many": "A", "one": "A"}, {"key": "new", "many": "Perk", "one": "New"}])
        self.assertEqual(rs.TYPE_KEYS, ["characters", "perks", "equipment", "addons", "side-objectives", "maps"])
        self.assertEqual(rs.make_key("  Side  Objectives! "), "side-objectives")
        self.assertEqual([rs.find_type(t) for t in ("Realm", "maps", "sideobjective")],
                         ["maps", "maps", "side-objectives"])
        self.assertEqual(rs.type_problem("Maps", "Map", "maps"), "")
        for many, one in (("Realms", "X"), ("X", "perk"), ("!", "X"), ("x" * 19, "X")):
            self.assertTrue(rs.type_problem(many, one), (many, one))
        self.assertEqual(len(rs.ALL_LISTS), 6)
        rs.set_custom_types([{"key": f"t{i}", "many": f"T{i}", "one": f"T{i}"} for i in range(20)])
        self.assertEqual(len(rs.custom_types()), rs.MAX_CUSTOM)
        rs.set_custom_types("nonsense")
        self.assertEqual((len(rs.TYPES), list(rs.ALL_LISTS)), (4, ALL))


class Resources(unittest.TestCase):
    """Locations with and without the file, in the app."""

    def setUp(self):
        h.reset_data()
        self.app = None

    def tearDown(self):
        h.close(self.app)

    def start(self, *folders, **state):
        h.write_state(folders=list(folders), **state)
        self.app = h.start()
        return self.app

    def restart(self):
        h.close(self.app)
        self.app = h.start()
        return self.app

    def game(self, zipped=False, top=""):
        """One location with all three types; "01 Same" is in each of them."""
        data = dict(YES, name="My Game", contents=[{"type": t, "folder": t} for t in THREE])
        members = {f"{top}characters/01 Same.png": h.RED, f"{top}characters/02 Bravo.png": h.RED,
                   f"{top}characters/alternates/01 Same.png": h.BLUE, f"{top}Perks/01 Same.png": h.GREEN,
                   f"{top}equipment/01 Same.png": h.GOLD, f"{top}equipment/02 Lamp.png": h.GOLD,
                   f"{top}elsewhere/03 Not Me.png": h.DARK}
        if zipped:
            path = h.make_zip(os.path.join(h.DATA, "Pack.zip"), members, None)
            with zipfile.ZipFile(path, "a") as z:
                z.writestr(top + "fog_roulette.json", json.dumps(data))
            return path
        for name, color in members.items():
            h.image(os.path.join(h.DATA, "Pack", *name.split("/")), color)
        return h.resource(os.path.join(h.DATA, "Pack"), data)

    def names(self, ids):
        return [self.app.base_name(c) for c in ids]

    def menu(self):
        """The names in the list menu above the grid."""
        seen = []
        self.app.open_dropdown = lambda button, entries: seen.extend(e[0] for e in entries if e)
        self.app.open_list_menu()
        del self.app.open_dropdown
        return seen[:-1]

    def test_without_the_file_nothing_is_read_and_progress_is_kept(self):
        pics, other = h.folder("Killers", ["Alpha", "Bravo"]), h.folder("Others", ["Charlie"])
        app = self.start(pics, other)
        alpha, lid = h.cid("01 Alpha.png"), app.folder_list_id(pics)
        app.switch_list(lid)
        h.select(app, alpha)
        app.mode.mark_completed()
        os.remove(os.path.join(pics, "fog_roulette.json"))
        app = self.restart()
        h.wait_until(app, lambda: app.ask.titles, 3)
        self.assertEqual(app.ask.titles, ["Resource Files Needed"], "no word about missing characters")
        self.assertIn("Killers", app.ask.messages[0][1])
        self.assertNotIn("Others", app.ask.messages[0][1])
        self.assertTrue(app.settings_win.winfo_exists(), "Open Settings was chosen")
        self.assertEqual((self.names(app.characters), app.active_list), (["Charlie"], "main"))
        self.assertEqual(self.menu(), ["All Characters", "Others"])
        self.assertEqual(app.loc_status[pics], "No Resource File")
        app = self.restart()
        h.pump(app, 50)
        self.assertEqual(app.ask.titles, [], "said only once")
        h.resource(pics, {"fog_roulette_resource": False, "type": "characters"})
        app.rescan_locations()
        self.assertEqual(self.names(app.characters), ["Charlie"], "false means no")
        h.resource(pics)
        app.rescan_locations()
        self.assertEqual(self.names(app.characters), ["Alpha", "Charlie", "Bravo"])
        app.switch_list(lid)
        self.assertEqual((app.done_set(), app.current), ({alpha}, alpha), "all of it is back")

    def check_game(self, path):
        app = self.app
        self.assertEqual({k: self.names(v) for k, v in app.resources.items() if v},
                         {"characters": ["Same", "Bravo"], "perks": ["Same"], "equipment": ["Same", "Lamp"]})
        self.assertEqual(self.names(app.characters), ["Same", "Bravo"], "the modes only play characters")
        self.assertEqual(list(app.alternates), [app.resources["characters"][0]])
        self.assertEqual((app.pending_dupes, app.twin_tags), ([], {}), "another type is no second character")
        lid = app.folder_list_id(path)
        self.assertEqual((app.lists[lid]["name"], app.list_types(lid)), ("My Game", THREE))
        self.assertEqual(app.list_counts(lid), {"characters": 2, "perks": 1, "equipment": 2, "addons": 0})
        self.assertEqual([app.list_counts(x)[x] for x in ("perks", "equipment")], [1, 2])
        self.assertEqual(self.menu(), ["All Characters", "My Game"])
        for ids in app.resources.values():                 # every picture is really there
            for cid in ids:
                self.assertEqual(app.store.base(app.sources[cid]).size[0] > 0, True)

    def test_three_types_in_a_folder(self):
        path = self.game()
        app = self.start(path)
        self.check_game(path)
        before = {k: list(v) for k, v in app.resources.items()}
        app = self.restart()
        self.assertEqual(app.resources, before, "the ids and types are remembered")
        os.remove(os.path.join(path, "Perks", "01 Same.png"))
        app = self.restart()
        h.wait_until(app, lambda: app.ask.messages, 3)
        self.assertIn("1 perk without an image", app.ask.messages[0][1])

    def test_three_types_in_a_zip(self):
        path = self.game(zipped=True)
        self.start(path)
        self.check_game(path)

    def test_three_types_in_a_zip_with_one_folder_around_it(self):
        path = self.game(zipped=True, top="Pack/")
        self.start(path)
        self.check_game(path)

    def test_a_corrected_type_keeps_the_ids(self):
        pics = h.folder("Things", ["Sprint", "Hide"])
        app = self.start(pics)
        ids = list(app.characters)
        h.select(app, ids[0])
        h.resource(pics, "perks")
        app.rescan_locations()
        self.assertEqual((app.resources["perks"], app.characters, app.current), (ids, [], None))
        self.assertEqual(self.menu(), ["All Characters"])
        self.assertEqual(self.restart().resources["perks"], ids)
        h.resource(pics)
        self.app.rescan_locations()
        self.assertEqual(self.app.characters, ids)

    def test_mixed_and_empty_lists(self):
        path = self.game()
        app = self.start(path)
        chars, perks = app.resources["characters"], app.resources["perks"]
        mixed = app.create_list("Mixed", [chars[0], perks[0]])
        only = app.create_list("Perks Only", perks)
        app.create_list("Empty")
        self.assertEqual((app.list_types(mixed), app.list_types(only)), (["characters", "perks"], ["perks"]))
        self.assertEqual(self.menu(), ["All Characters", "My Game", "Mixed", "Empty"])
        app.switch_list(mixed)
        self.assertEqual(app.characters, [chars[0]], "only the characters of it")
        app.remove_from_list(mixed, chars[0])
        self.assertEqual((app.active_list, app.lists[mixed]["files"]), ("main", set(perks)),
                         "no character left: it can't stay open")
        app.open_settings("lists")
        h.pump(app, 5)
        texts = [w.cget("text") for w in h.widgets(app.list_rows.rows[only]) if w.winfo_class() == "Label"]
        self.assertEqual(texts, ["Perks Only", "1 perk", "Perks"])
        for lid in ("perks", "equipment"):
            app.delete_list(lid)
            app.rename_list_dialog(lid)
            self.assertIn(lid, app.lists)
        backup = app.backup_data()
        app.delete_list(mixed)
        app.apply_backup(backup)
        self.assertEqual((app.list_types(mixed), app.resources["perks"]), (["perks"], perks))

    def test_a_gamemode_shows_other_types(self):
        path = self.game()
        app = self.start(path)
        chars, perks, things = (app.resources[k] for k in THREE)
        mode, played, lid = app.mode, [], app.folder_list_id(path)
        self.assertEqual([m.types() for m in app.modes.values()], [["characters"]] * 4, "at first")
        mode.toggle_slot_type("main", "perks")
        self.assertEqual((mode.types(), app.characters), (["characters", "perks"], chars), "All Characters")
        self.assertEqual(self.menu(), ["All Characters", "All Perks", "My Game"])
        app.switch_list(lid)
        self.assertEqual(app.characters, chars + perks)
        for cid in perks + chars:
            h.select(app, cid)
            app.mode.mark_completed()
        self.assertEqual(app.done_set(), set(chars + perks), "a perk can be won as well")
        # Without characters: their progress waits, and All Characters can't be open.
        mode.toggle_slot_type("main", "characters")
        self.assertEqual((app.characters, app.done_set(), app.current), (perks, set(perks), None))
        app.sound.play = lambda event, *_a, **_k: played.append(event)
        mode.toggle_slot_type("main", "perks")
        self.assertEqual((mode.types(), played), (["perks"], ["locked"]), "one type always stays")
        app.switch_list("perks")
        mode.toggle_slot_type("main", "equipment")
        mode.toggle_slot_type("main", "perks")
        self.assertEqual((app.active_list, app.characters), ("equipment", things))
        self.assertEqual(self.menu(), ["All Equipment", "My Game"])
        # Every gamemode for itself; another one opens a list that fits.
        app.switch_mode("matchpoint")
        self.assertEqual((app.active_list, app.characters), ("main", chars))
        app.modes["roulette"].toggle_slot_type("main", "characters")
        self.assertEqual((app.mode.types(), app.active_list), (["characters"], "main"), "not the open one")
        app = self.restart()
        self.assertEqual([m.types() for m in app.modes.values()],
                         [["characters", "equipment"]] + [["characters"]] * 3, "remembered")
        app.switch_mode("roulette")
        app.switch_list(lid)
        self.assertEqual((app.characters, app.done_set()), (chars + things, set(chars)), "and the progress is back")
        backup = app.backup_data()
        app.mode.toggle_slot_type("main", "characters")
        app.apply_backup(backup)
        self.assertEqual(app.mode.types(), ["characters", "equipment"])

    def test_types_of_your_own(self):
        pics = os.path.join(h.DATA, "Pack")
        h.image(os.path.join(pics, "c", "01 Alpha.png"), h.RED)
        h.image(os.path.join(pics, "m", "01 Harbour.png"), h.BLUE)
        h.image(os.path.join(pics, "a", "01 Lamp.png"), h.GOLD)
        h.resource(pics, dict(YES, contents=[{"type": "characters", "folder": "c"}, {"type": "Maps", "folder": "m"},
                                             {"type": "Add-On", "folder": "a"}]))
        app = self.start(pics)
        lid, loc = app.folder_list_id(pics), app.loc_ids[app.canon(pics)]
        self.assertEqual((self.names(app.resources["addons"]), app.list_types(lid)), (["Lamp"], ["characters", "addons"]))
        self.assertIn("Unknown type \u201cMaps\u201d", app.loc_info[loc].notes[0])
        app.open_settings()
        self.assertEqual(app.tab_buttons["characters"].text, "Resources")
        app.type_window = lambda *a: ("Maps", "Map")
        app.add_type()
        maps = app.resources["maps"]
        all_maps = rs.all_list_id("maps")
        self.assertEqual((self.names(maps), app.list_types(lid)), (["Harbour"], ["characters", "addons", "maps"]))
        self.assertEqual((app.lists[all_maps]["name"], app.list_order[:5]), ("All Maps", ALL + [all_maps]))
        self.assertEqual((len(app.types_box.winfo_children()), app.loc_info[loc].notes), (1, []))
        app.mode_widgets["roulette", ("slot", "main")]["maps"].command()
        self.assertEqual(self.menu(), ["All Characters", "All Maps", "Pack"])
        app.switch_list(lid)
        h.select(app, maps[0])
        app.mode.mark_completed()
        app.switch_list(all_maps)
        app.set_resource_tags(True)
        c = app.grid_canvas
        self.assertIn("Map", [c.itemcget(i, "text") for i in c.find_all() if c.type(i) == "text"])
        app = self.restart()
        self.assertEqual((app.resources["maps"], app.active_list, app.mode.types()),
                         (maps, all_maps, ["characters", "maps"]), "remembered")
        backup = app.backup_data()
        # Another name: the key in the files stays.
        app.open_settings()
        app.type_window = lambda *a: ("Realms", "Realm")
        app.rename_type("maps")
        self.assertEqual((app.lists[all_maps]["name"], app.resources["maps"]), ("All Realms", maps))
        # Removed: nothing turns into another type, and it all comes back.
        app.remove_type("maps")
        self.assertEqual((all_maps in app.lists, app.active_list, app.mode.types()), (False, "main", ["characters"]))
        self.assertEqual((app.list_types(lid), self.names(app.characters)), (["characters", "addons"], ["Alpha"]))
        app = self.restart()
        self.assertEqual(self.names(app.resources["characters"]), ["Alpha"])
        app.save_resource_file(app.loc_for_key(pics), {"characters": "c", "addons": "a"}, {"game": "G"})
        self.assertEqual(h.read_json(os.path.join(pics, "fog_roulette.json"))["contents"][-1],
                         {"type": "Maps", "folder": "m"}, "a part that is not known stays in the file")
        app.type_window = lambda *a: ("Maps", "Map")
        app.add_type()
        app.mode.toggle_slot_type("main", "maps")
        app.switch_list(lid)
        self.assertEqual((app.resources["maps"], app.done_set()), (maps, set(maps)))
        app.remove_type("maps")
        app.apply_backup(backup)
        self.assertEqual((app.resources["maps"], app.active_list), (maps, all_maps), "and from a backup")

    def test_a_type_that_is_taken_out_of_a_file_becomes_nothing_else(self):
        path = self.game()
        app = self.start(path)
        perks = list(app.resources["perks"])
        h.resource(path, dict(YES, contents=[{"type": "characters", "folder": "characters"}]))
        app.rescan_locations()
        self.assertEqual((self.names(app.resources["characters"]), app.missing_ids()), (["Same", "Bravo"], []))
        self.game()
        app.rescan_locations()
        self.assertEqual(app.resources["perks"], perks)

    def test_the_type_window_and_many_types(self):
        app = self.start(self.game())
        found = []

        def work(fill):
            def run():
                win = next(w for w in h.widgets(app) if hasattr(w, "entries") and hasattr(w, "submit"))
                try:
                    fill(win)
                finally:
                    if win.winfo_exists():
                        win.destroy()
            app.after(200, run)

        def wrong_then_right(win):
            win.entries[0].insert(0, "Perk")
            win.submit()
            found.append(win.error.cget("text"))
            win.entries[0].delete(0, "end")
            win.entries[0].insert(0, "  Side   Objectives ")
            win.submit()
        work(wrong_then_right)
        app.add_type()
        self.assertEqual((found, rs.custom_types()), (["There is already a type called Perks."], [
            {"key": "side-objectives", "many": "Side Objectives", "one": "Side Objectives"}]))
        work(lambda win: None)
        app.add_type()
        self.assertEqual(len(rs.custom_types()), 1, "cancelled")
        app.open_settings()
        for i in range(20):
            app.type_window = lambda *a, n=i: (f"Kind {n}", f"Kind {n}")
            app.add_type()
        self.assertEqual((len(rs.custom_types()), app.type_button.enabled), (rs.MAX_CUSTOM, False))
        path = app.all_locations()[0].key

        def fill(win):
            self.assertLess(win.winfo_reqheight(), app.winfo_screenheight() * .8)
            self.tick(win, characters="characters", **{"kind-3": "k3"})
            win.submit()
        self.assertTrue(self.window(path, fill))
        self.assertIn({"type": "kind-3", "folder": "k3"},
                      h.read_json(os.path.join(path, "fog_roulette.json"))["contents"])

    def test_the_resource_types_card_and_several_slots(self):
        app = self.start(self.game())
        app.open_settings()
        buttons = app.mode_widgets["checkpoint", ("slot", "main")]
        buttons["perks"].command()
        self.assertEqual({k: b.kind for k, b in buttons.items()},
                         {"characters": "primary", "perks": "primary", "equipment": "neutral", "addons": "neutral"})
        mode = h.cp.fogroulette.gamemodes.Gamemode.__new__(type("Three", (h.cp.fogroulette.gamemodes.Gamemode,), {
            "key": "three", "SLOTS": [("a", "Character", ("characters",)), ("b", "Perks", ("perks",)),
                                      ("c", "Equipment", ("equipment",))]}))
        mode.__init__(app)
        self.assertEqual((mode.types(), mode.types("b")), (THREE, ["perks"]))
        app.modes["three"] = mode
        try:
            card = app.slots_card(app.lists_card.master, mode)
            mode.toggle_slot_type("b", "equipment")
            self.assertEqual((mode.types("b"), mode.types("c")), (["perks", "equipment"], ["equipment"]))
            mode.load_slots({"a": ["maps"], "b": "x", "c": ["perks", "characters"]})
            self.assertEqual(mode.slot_types, {"a": ["characters"], "b": ["perks"], "c": ["characters", "perks"]})
            card.destroy()
        finally:
            del app.modes["three"]
            for key in [k for k in app.mode_widgets if k[0] == "three"]:
                del app.mode_widgets[key]

    def test_lists_saved_before_there_were_types(self):
        pics = h.folder("Killers", ["Alpha"])
        app = self.start(pics)
        app.create_list("Mine")
        order = [x for x in app.list_order if x == "main" or x not in ALL]
        app.on_close()
        state = h.read_json(h.cp.STATE_FILE)
        state["list_order"] = order
        h.write_json(h.cp.STATE_FILE, state)
        for name in os.listdir(h.cp.config.LISTS_DIR):
            if name.startswith(("All Perks", "All Equipment", "All Add-Ons")):
                os.remove(os.path.join(h.cp.config.LISTS_DIR, name))
        self.app = h.start()
        self.assertEqual(self.app.list_order, ALL + order[1:])

    def test_the_name(self):
        pics = h.folder("Killers", ["Alpha"])
        app = self.start(pics)
        lid, loc = app.folder_list_id(pics), app.loc_ids[app.canon(pics)]
        for name, shown, listed in (("Hunters", "Hunters", "Hunters"), ("Chasers", "Chasers", "Chasers"),
                                    (None, "Killers", "Killers"), ("Again", "Again", "Again")):
            h.resource(pics, dict(YES, type="characters", **({"name": name} if name else {})))
            app.rescan_locations()
            self.assertEqual((app.loc_title(loc), app.lists[lid]["name"]), (shown, listed))
        app = self.restart()
        self.assertEqual(app.lists[lid]["name"], "Again")
        app.lists[lid]["name"] = "Mine Now"
        h.resource(pics, dict(YES, type="characters", name="Other"))
        app.rescan_locations()
        self.assertEqual((app.loc_title(loc), app.lists[lid]["name"]), ("Other", "Mine Now"),
                         "a name you gave stays")
        os.rename(pics, pics + " away")                    # not there: the last name is still shown
        app.rescan_locations()
        self.assertEqual((app.loc_title(loc), app.list_types(lid)), ("Other", ["characters"]))

    def window(self, loc_key, fill):
        """Opens the Create / Edit window, lets fill(window) work in it and waits for its end."""
        app = self.app

        def work():
            win = next(w for w in h.widgets(app) if getattr(w, "rows", None) and hasattr(w, "submit"))
            try:
                fill(win)
            finally:                           # (a mistake in fill must not leave it open)
                if win.winfo_exists():
                    win.destroy()
        app.after(300, work)
        return app.resource_window(app.loc_for_key(loc_key))

    def tick(self, win, **texts):
        """Ticks rows that are not ticked yet and fills in their texts (None: takes the tick away)."""
        for key, text in texts.items():
            on, _text, toggle, entry = win.rows[key]
            if on() != (text is not None):
                toggle()
            if text is not None:
                entry.delete(0, "end")
                entry.insert(0, text)

    def test_create_and_edit_in_a_folder(self):
        pics = h.folder("Killers", ["Alpha"], resource_file=None)
        app = self.start(pics, unread_told=[])
        played = []
        app.sound.play = lambda event, *_a, **_k: played.append(event)

        def first(win):
            self.tick(win, perks="")
            win.submit()
            self.assertIn("different folders", win.error.cget("text"))
            self.tick(win, perks="perks", name="Hunters", game="Fog")
            win.submit()
        self.assertTrue(self.window(pics, first))
        data = h.read_json(os.path.join(pics, "fog_roulette.json"))
        self.assertEqual(data, dict(YES, format=1, name="Hunters", game="Fog", contents=[
            {"type": "characters", "folder": ""}, {"type": "perks", "folder": "perks"}]))
        self.assertTrue(os.path.isdir(os.path.join(pics, "perks")), "the subfolder is made")
        self.assertEqual((self.names(app.characters), played), (["Alpha"], ["restore"]))

        def second(win):
            self.assertTrue(win.rows["game"][0]())
            self.assertEqual(win.rows["perks"][1](), "perks")
            self.tick(win, perks=None, name=None, description="Text")
            win.submit()
        self.assertTrue(self.window(pics, second))
        self.assertEqual(h.read_json(os.path.join(pics, "fog_roulette.json")),
                         dict(YES, format=1, type="characters", game="Fog", description="Text"))
        self.assertFalse(self.window(pics, lambda win: None), "closed: nothing is written")

    def test_create_and_edit_in_a_zip(self):
        path = h.make_zip(os.path.join(h.DATA, "Killers.zip"),
                          {"Top/01 Alpha.png": h.RED, "Top/alternates/01 Alpha.png": h.BLUE}, None)
        app = self.start(path)
        self.assertEqual(app.characters, [])
        for name in ("Hunters", "Chasers"):
            def fill(win):
                self.tick(win, name=name)
                win.submit()
            self.assertTrue(self.window(path, fill))
            with zipfile.ZipFile(path) as z:
                self.assertEqual(sorted(z.namelist()),
                                 ["Top/01 Alpha.png", "Top/alternates/01 Alpha.png", "Top/fog_roulette.json"])
                self.assertIsNone(z.testzip())
            self.assertEqual((self.names(app.characters), len(app.alternates)), (["Alpha"], 1))
            self.assertEqual(app.lists[app.folder_list_id(path)]["name"], name)
        with open(path, "rb") as f:                        # a failure leaves the zip alone
            before = f.read()
        old, rs.json.dumps = rs.json.dumps, lambda *a, **k: 1 / 0
        try:
            self.assertFalse(app.save_resource_file(app.loc_for_key(path), {"perks": ""}, {}))
        finally:
            rs.json.dumps = old
        with open(path, "rb") as f:
            self.assertEqual(f.read(), before)
        self.assertEqual(os.listdir(h.DATA), ["Killers.zip"], "no leftovers")
        self.assertIn("Could Not Write the Resource File", app.ask.titles)
        self.assertEqual(self.names(app.characters), ["Alpha"])

    def test_the_settings_cards_and_the_edit_window(self):
        path = self.game()
        app = self.start(path, h.folder("Nothing", ["X"], resource_file=None))
        h.wait_until(app, lambda: app.ask.titles, 3)
        app.open_settings()
        h.pump(app, 5)
        texts = [w.cget("text") for w in h.widgets(app.locations_box) if w.winfo_class() == "Label"]
        self.assertIn("2 characters, 1 perk, 2 equipment", texts)
        self.assertIn("No Resource File", texts)
        labels = [w.text for w in h.widgets(app.locations_box) if hasattr(w, "set_kind")]
        self.assertEqual((labels.count("Create Resource File"), labels.count("Edit Resource File")), (1, 1))
        self.assertFalse(app.resource_tags)
        rows = {}

        def look():
            win = next(w for w in h.widgets(app) if w.winfo_class() == "Toplevel" and w.title() == "Edit List")
            buttons = {b.text: b for b in h.widgets(win) if hasattr(b, "text") and hasattr(b, "command")}

            def shown():
                """How many rows are visible."""
                win.update()
                return sum(w.cget("text") in ("Same", "Bravo", "Lamp") and w.winfo_ismapped()
                           for w in h.widgets(win) if w.winfo_class() == "Label")
            rows["All"] = shown()
            buttons["Equipment"].command()
            rows["Equipment"] = shown()
            buttons["Select All"].command()
            buttons["Save"].command()
        lid = app.create_list("Mine")

        def safely():
            """A mistake in look must not leave the window open for ever."""
            try:
                look()
            except Exception as err:
                rows["error"] = repr(err)
                app.grab_current().winfo_toplevel().destroy()
        app.after(300, safely)
        app.edit_list_dialog(lid)
        self.assertEqual(rows, {"All": 5, "Equipment": 2})
        self.assertEqual((app.lists[lid]["files"], app.list_types(lid)),
                         (set(app.resources["equipment"]), ["equipment"]))

    def test_tags_on_the_cards(self):
        app = self.start(h.folder("Killers", ["Alpha", "Bravo"]))

        def texts():
            c = app.grid_canvas
            return [c.itemcget(i, "text") for i in c.find_all() if c.type(i) == "text"]
        self.assertNotIn("Character", texts())
        app.set_resource_tags(True)
        self.assertEqual(texts().count("Character"), 2)
        app.set_tags_always(True)
        self.assertEqual((texts().count("Character"), texts().count("Killers")), (2, 2))
        self.assertTrue(self.restart().resource_tags, "remembered")


if __name__ == "__main__":
    unittest.main(verbosity=2)
