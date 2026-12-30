"""Loadout Randomizer (loadout.py) and resources that belong to a character (assign.py)."""
import os
import unittest
import zipfile
import json

import helpers as h

rs = h.cp.fogroulette.resources
KILLERS = ["The Trapper", "The Wraith", "The Nurse"]


class Base(unittest.TestCase):
    """One location: 3 characters, 8 perks, 3 add-ons for each character and 2 for everybody."""
    OWNED = True

    def setUp(self):
        h.reset_data()
        self.path = os.path.join(h.DATA, "Pack")
        parts = [{"type": t, "folder": t} for t in ("characters", "perks", "addons")]
        for i, name in enumerate(KILLERS, 1):
            h.image(os.path.join(self.path, "characters", f"{i:02d} {name}.png"), h.RED, (60, 60))
            for j in range(1, 4):            # the same names for everyone, as in the game
                h.image(os.path.join(self.path, "addons", name, f"{j:02d} Item {j}.png"), h.GOLD, (60, 60))
            if self.OWNED:
                parts.append({"type": "addons", "folder": f"addons/{name}", "character": name})
        for i in range(1, 9):
            h.image(os.path.join(self.path, "perks", f"{i:02d} Perk {i}.png"), h.BLUE, (60, 60))
        for i in (1, 2):
            h.image(os.path.join(self.path, "addons", f"{i:02d} Common {i}.png"), h.GREEN, (60, 60))
        h.resource(self.path, {"fog_roulette_resource": True, "contents": parts})
        h.write_state(folders=[self.path], gamemode="loadout")
        self.app = h.start()
        self.use()

    def use(self):
        """The things the tests need from a newly started app."""
        self.mode, self.played = self.app.mode, []
        self.app.sound.play = lambda event, *_a, **_k: self.played.append(event)
        self.app.after = self.fast(self.app.after)
        self.killers = {self.app.base_name(c): c for c in self.app.resources["characters"]}

    @staticmethod
    def fast(after):
        """The roll without its pauses."""
        return lambda ms, *args: after(1 if args and ms in range(30, 400) else ms, *args)

    def tearDown(self):
        h.close(self.app)

    def restart(self):
        h.close(self.app)
        self.app = h.start()
        self.use()

    def roll(self):
        self.mode.press_roll()
        self.assertTrue(h.wait_until(self.app, lambda: not self.app.rolling, 30))
        return self.loadout()

    def loadout(self):
        data = self.mode.data()
        return self.app.current, list(data["perks"]), list(data["addons"])

    def option(self, **values):
        for attr, value in values.items():
            self.mode.set_option(attr, value)


class Assigned(Base):
    """Who a resource belongs to."""
    OWNED = False

    def test_a_list_for_a_character(self):
        app, addons = self.app, self.app.resources["addons"]
        self.assertEqual(len(addons), 2, "in a folder, subfolders are only read when they are assigned")
        trapper, wraith = self.killers["The Trapper"], self.killers["The Wraith"]
        lid = app.create_list("Traps", [addons[0], trapper])
        app.choose_character = lambda *a: trapper
        app.assign_list(lid)
        self.assertEqual([app.owner_tag(c) for c in addons + [trapper]], ["The Trapper", "", ""])
        self.assertEqual(app.label_name(addons[0]), "Common 1 (The Trapper)")
        self.assertTrue(app.belongs_to(addons[0], trapper) and not app.belongs_to(addons[0], wraith))
        self.assertTrue(app.belongs_to(addons[1], wraith), "nobody's: for everyone")
        app.add_to_list(lid, addons[1])
        self.assertEqual(app.owner_tag(addons[1]), "The Trapper", "added later")
        second = app.create_list("Bells", [addons[1]])
        app.choose_character = lambda *a: wraith
        app.assign_list(second)
        self.assertEqual(app.owner_tag(addons[1]), "The Trapper +1")
        backup = app.backup_data()
        self.restart()
        app = self.app
        self.assertEqual(app.owner_tag(addons[1]), "The Trapper +1", "remembered")
        app.set_owner_tags(False)
        self.assertEqual((app.owner_tag(addons[0]), app.belongs_to(addons[0], wraith)), ("", False))
        app.set_owner_tags(True)
        app.delete_list(second)
        self.assertEqual(app.owner_tag(addons[1]), "The Trapper")
        app.choose_character = lambda *a: ""
        app.assign_list(lid)
        self.assertEqual(app.owners, {})
        app.apply_backup(backup)
        self.assertEqual(app.owner_tag(addons[1]), "The Trapper +1")
        for all_list in ("main", "addons"):
            self.assertFalse(app.can_assign(all_list))

    def test_the_windows(self):
        app, seen = self.app, []

        def work(attr, fill):
            def run():
                win = next(w for w in h.widgets(app) if hasattr(w, attr))
                try:
                    fill(win)
                finally:
                    if win.winfo_exists():
                        win.destroy()
            app.after(400, run)
        work("pick", lambda win: win.pick(self.killers["The Nurse"]))
        self.assertEqual(app.choose_character("T", "M"), self.killers["The Nurse"])
        work("pick", lambda win: None)
        self.assertIsNone(app.choose_character("T", "M"))

        def fill(win):
            seen.append(dict(win.chosen))
            win.by_name()
            win.submit()
        work("by_name", fill)
        self.assertTrue(app.assign_folders(self.path))
        self.assertEqual(seen[0], {("addons", f"addons/{k}"): "" for k in KILLERS})
        self.assertEqual(sorted(app.owner_tag(c) for c in app.resources["addons"]), [""] * 2 + sorted(KILLERS * 3))
        contents = h.read_json(os.path.join(self.path, "fog_roulette.json"))["contents"]
        self.assertIn({"type": "addons", "folder": "addons/The Wraith", "character": "The Wraith"}, contents)
        self.assertEqual(len(contents), 6)
        ids = list(app.resources["addons"])
        app.save_resource_file(app.loc_for_key(self.path), {"characters": "characters", "perks": "perks",
                                                            "addons": "addons"}, {"game": "G"})
        self.assertEqual((app.resources["addons"], len(app.owners)), (ids, 9), "Edit Resource File keeps them")
        self.restart()
        self.assertEqual((self.app.resources["addons"], len(self.app.owners)), (ids, 9))

    def test_a_zip_keeps_its_ids_when_folders_are_assigned(self):
        path = os.path.join(h.DATA, "Pack.zip")
        members = {f"Top/addons/{k}/{i:02d} {k[4:]} {i}.png": h.RED for k in KILLERS for i in (1, 2)}
        h.make_zip(path, members, None)
        with zipfile.ZipFile(path, "a") as z:
            z.writestr("Top/fog_roulette.json", json.dumps({"fog_roulette_resource": True, "type": "addons"}))
        app = self.app
        app.folders.append(path)
        app.ensure_folder_lists()
        app.scan_folder()
        loc = app.loc_for_key(path)
        ids = set(app.folder_files[loc.id])
        self.assertEqual(len(ids), 6, "a zip is read with its subfolders")
        found = rs.subfolders(path, app.loc_info[loc.id])
        self.assertEqual(found, [("addons", f"addons/{k}", 2) for k in sorted(KILLERS)])
        self.assertTrue(app.save_owners(loc, {(k, f): f[7:] for k, f, _n in found}))
        self.assertEqual((set(app.folder_files[loc.id]), len(app.owners)), (ids, 6))
        self.assertTrue(app.save_owners(app.loc_for_key(path), {}))
        self.assertEqual((set(app.folder_files[loc.id]), app.owners), (ids, {}))


class Loadouts(Base):
    """The gamemode."""

    def test_a_loadout(self):
        app = self.app
        self.assertEqual((len(app.resources["addons"]), app.twin_tags), (11, {}), "same names, other characters")
        for _ in range(6):
            who, perks, addons = self.roll()
            self.assertEqual((len(set(perks)), len(set(addons))), (4, 2))
            for a in addons:
                self.assertEqual(app.owner_tag(a), app.base_name(who), "never one of nobody's")
        self.assertIn("roll_result", self.played)
        self.assertEqual(self.mode.roll_text(), "Reroll All")
        now = self.loadout()
        shared = next(c for c in app.resources["addons"] if app.owner_tag(c) == "The Trapper")
        app.lists[app.create_list("Both", [shared])]["owner"] = self.killers["The Wraith"]
        app.owners_changed()
        fits = [k for k in KILLERS if shared in self.mode.choices("addons", self.killers[k])]
        self.assertEqual((fits, app.owner_tag(shared)), (["The Trapper", "The Wraith"], "The Trapper +1"),
                         "one add-on for two characters: a folder and a list")
        self.restart()
        self.assertEqual(self.loadout(), now, "remembered")
        rects = self.app.portrait.short_rects
        h.pump(self.app, 5)
        p = [rects[f"lock:perks{i}"] for i in range(4)]
        self.assertTrue(all(a[2] < b[0] for a, b in zip(p, p[1:])), "perks side by side")
        self.assertLess(rects["lock:addons0"][3], rects["lock:addons1"][1], "add-ons on top of each other")
        self.assertGreater(p[0][1], rects["focus:main"][3], "perks below the portrait")
        self.assertGreater(rects["focus:addons"][0], rects["focus:main"][2], "add-ons to its right")

    def test_locks(self):
        who, perks, addons = self.roll()
        for key in ("main", "perks1", "addons0"):
            self.mode.toggle_shortcut("lock:" + key)
        for _ in range(4):
            w, p, a = self.roll()
            self.assertEqual((w, p[1], a[0]), (who, perks[1], addons[0]))
            self.assertEqual(len(set(p)), 4)
        self.mode.toggle_shortcut("lock:main")
        for _ in range(12):
            w, p, a = self.roll()
            if w != who:
                break
        self.assertEqual(p[1], perks[1])
        self.assertTrue(all(self.app.belongs_to(x, w) for x in a if x))
        for key in ["main"] + [f"perks{i}" for i in (0, 2, 3)] + [f"addons{i}" for i in (0, 1)]:
            if key not in self.mode.data()["locks"]:
                self.mode.toggle_shortcut("lock:" + key)
        self.assertFalse(self.mode.can_roll(), "everything is locked")

    def test_limited_rerolls(self):
        self.option(limit_rerolls=True, max_rerolls=2)
        self.roll()
        self.assertEqual(self.mode.roll_text(), "Reroll All (2)")
        self.roll()
        self.roll()
        self.assertEqual((self.mode.roll_text(), self.mode.can_roll()), ("Reroll All (0)", False))
        now = self.loadout()
        self.mode.press_roll()
        self.assertEqual(self.loadout(), now)
        self.mode.lose_life()
        self.assertEqual((self.mode.roll_text(), self.mode.can_roll()), ("Roll All", True), "played: a new loadout")
        self.app.undo_last()
        self.assertFalse(self.mode.can_roll())
        self.mode.lose_life()
        self.roll()
        self.assertEqual(self.mode.rerolls_left(), 2)

    def test_the_same_more_than_once(self):
        app = self.app
        for c in app.resources["perks"][2:]:
            app.lists["perks"]["archived"].add(c)
        _who, perks, _addons = self.roll()
        self.assertEqual((len(set(perks[:2])), perks[2:]), (2, [None, None]), "only two perks: two places stay empty")
        self.option(perk_copies=2)
        _who, perks, _addons = self.roll()
        self.assertEqual(sorted(perks.count(p) for p in set(perks)), [2, 2])
        self.option(perk_copies=1)

    def test_no_repetition(self):
        app = self.app
        self.option(no_perk_repeat=1, no_addon_repeat=1)
        _who, first, addons = self.roll()
        self.mode.mark_completed()
        who = app.current
        self.assertEqual(self.mode.used("perks", who) >= set(first), True)
        app.undo_last()
        self.assertEqual(self.mode.used("perks", who), set(), "Undo gives them back")
        self.mode.mark_completed()
        _who, second, more = self.roll()
        self.assertEqual((set(first) & set(second), set(addons) & set(more)), (set(), set()))
        self.mode.lose_life()
        _who, third, _more = self.roll()
        self.assertFalse(set(first) & set(third), "a loss uses nothing up")
        self.mode.mark_completed()
        _who, fourth, _more = self.roll()
        self.assertEqual(fourth, [None] * 4, "all eight perks have won")
        self.mode.set_focus("perks")
        self.assertTrue(all(app.is_done(p) for p in app.characters), "ticked in the grid")
        self.option(no_perk_repeat=0)
        self.assertFalse(app.is_done(first[0]))
        self.mode.set_focus("main")
        self.mode.reset_run()
        self.assertEqual((self.mode.data()["wins"], app.done_set()), ([], set()))

    def test_the_repetition_buttons(self):
        app, mode = self.app, self.mode
        for slot, attr in mode.REPEAT.items():
            press = lambda: mode.toggle_shortcut(f"repeat:{slot}")      # noqa: E731
            self.played.clear()
            seen = [mode.repeat_shortcut(slot)[1:]]
            for _ in range(2):
                press()
                seen.append(mode.repeat_shortcut(slot)[1:])
            self.assertEqual(seen, [("norepeat", False), ("norepeat", True), ("norepeat", False)])
            self.option(match_required=True)
            for _ in range(3):
                press()
                seen.append(mode.repeat_shortcut(slot)[1:])
            self.assertEqual(seen[3:], [("norepeat", True), ("reroll", True), ("norepeat", False)])
            self.assertEqual(self.played, ["repeat_none", "repeat_free", "repeat_none", "repeat_reroll",
                                           "repeat_free"])
            press()
            press()
            self.option(match_required=False)
            self.assertEqual(mode.repeat_shortcut(slot)[1:], ("norepeat", True), "no dice without Matchpoint")
            press()
            self.assertEqual(getattr(mode, attr), 0)
        self.roll()
        h.pump(app, 5)
        rects = app.portrait.short_rects
        self.assertEqual(rects["repeat:perks"][0], rects["completion"][0])
        self.assertLess(rects["repeat:perks"][3], rects["completion"][1], "above the trophy")
        self.assertGreater(rects["repeat:perks"][1], rects["focus:perks"][3] - 1, "below the perks")
        self.assertGreater(rects["repeat:addons"][0], rects["focus:addons"][2] - 1, "next to the add-ons")
        self.assertLessEqual(rects["repeat:addons"][2], app.portrait.winfo_width())
        mode.no_perk_repeat = 2
        mode.load_settings(dict(mode.settings_data(), no_addon_repeat=True))
        self.assertEqual((mode.no_perk_repeat, mode.no_addon_repeat), (2, 1), "True: from 0.2.10")
        mode.load_settings({"no_perk_repeat": 7, "no_addon_repeat": "x"})
        self.assertEqual((mode.no_perk_repeat, mode.no_addon_repeat), (0, 0))

    def test_reroll_allowed(self):
        app, mode = self.app, self.mode
        self.option(match_required=True, match_wins=2, no_perk_repeat=2, no_addon_repeat=1)
        who, perks, addons = self.roll()
        mode.mark_completed()
        self.assertEqual((mode.used("perks", who), mode.used("addons", who) >= set(addons)), (set(), True))
        mode.mark_completed()
        self.assertEqual(app.done_set(), {who})
        self.assertTrue(mode.used("perks", None) >= set(perks), "used up with the last win")
        app.undo_last()
        self.assertEqual(mode.used("perks", who), set())

    def test_perks_once_per_character(self):
        app, mode = self.app, self.mode
        self.option(match_required=True, match_wins=9, no_perk_repeat=3)
        self.assertEqual(mode.repeat_shortcut("perks")[1:], ("once", True))
        who, first, _addons = self.roll()
        mode.toggle_shortcut("lock:main")
        mode.mark_completed()
        same, second, _addons = self.roll()
        self.assertEqual((same, set(first) & set(second)), (who, set()))
        mode.mark_completed()
        self.assertEqual(self.roll()[1], [None] * 4, "this character had all eight")
        other = next(c for c in app.characters if c != who)
        self.assertEqual(len(mode.choices("perks", other)), 8, "the others can still get them")
        self.restart()
        self.assertEqual(self.mode.no_perk_repeat, 3)
        self.mode.toggle_shortcut("repeat:perks")
        self.assertEqual(self.mode.no_perk_repeat, 0)

    def test_add_ons_once_per_character(self):
        mode = self.mode
        self.option(match_required=True, match_wins=9, no_addon_repeat=3, addon_tags=False)
        who, _perks, first = self.roll()
        mode.toggle_shortcut("lock:main")
        mode.mark_completed()
        left = mode.choices("addons", who)
        self.assertEqual((len(left), set(left) & set(first)), (9, set()))
        other = next(c for c in self.app.characters if c != who)
        self.assertEqual(len(mode.choices("addons", other)), 11, "the others can still get them")
        self.assertEqual(mode.repeat_shortcut("addons")[1:], ("once", True))
        self.restart()
        self.assertEqual((self.mode.no_addon_repeat, self.mode.addon_tags), (3, False))

    def part(self, part):
        """Presses one of the three buttons that roll only a part."""
        button = self.mode.part_buttons[part][0]
        self.assertTrue(button.enabled)
        button.command()
        self.assertEqual(button.text, "Rolling...")
        self.assertTrue(h.wait_until(self.app, lambda: not self.app.rolling, 30))
        return self.loadout()

    def enabled(self):
        """Which of the buttons Character, Add-Ons and Perks can be pressed."""
        return [self.mode.part_buttons[p][0].enabled for p in ("main", "addons", "perks")]

    def test_rolling_one_part(self):
        app, mode = self.app, self.mode
        self.option(limit_rerolls=True, max_rerolls=3)
        self.assertEqual(self.enabled(), [True, False, False], "a character comes first")
        who, perks, addons = self.part("main")
        self.assertEqual((perks, addons, mode.rerolls_left()), ([None] * 4, [None] * 2, 3))
        _who, perks, addons = self.part("perks")
        self.assertEqual((_who, None in perks, addons, mode.rerolls_left()), (who, False, [None] * 2, 3))
        same, still, addons = self.part("addons")
        self.assertEqual((same, still, None in addons, mode.rerolls_left()), (who, perks, False, 3), "first ones")
        same, still, more = self.part("addons")
        self.assertEqual((same, still, mode.rerolls_left()), (who, perks, 2), "a reroll")
        other, still, addons = self.part("main")
        self.assertNotEqual(other, who)
        self.assertEqual((still, addons, mode.rerolls_left()), (perks, [None] * 2, 1), "the add-ons go")
        self.part("addons")
        self.assertEqual(mode.rerolls_left(), 1, "the first ones of this character")
        self.part("perks")
        self.assertEqual((mode.rerolls_left(), self.enabled()), (0, [False] * 3))
        mode.lose_life()
        self.assertEqual(self.enabled(), [True] * 3)
        now = self.loadout()
        _who, perks, addons = self.part("perks")
        self.assertEqual((addons, mode.rerolls_left()), (now[2], 3), "nothing is used up: they stay")
        self.part("addons")
        self.assertEqual(mode.rerolls_left(), 3, "their first roll after the match")
        self.restart()
        self.assertEqual(self.mode.data()["rolled"], {"perks", "addons"})
        self.assertTrue(self.mode.is_reroll(("addons",)) and not self.mode.is_reroll(("main",)))

    def test_rolling_one_part_with_locks_and_completed(self):
        app, mode = self.app, self.mode
        self.roll()
        mode.set_addon_tags(False)
        mode.toggle_shortcut("lock:perks2")
        _who, perks, addons = self.loadout()
        _who, now, still = self.part("main")
        self.assertEqual((now, still), (perks, addons), "every add-on fits everyone: they stay")
        self.assertEqual(self.part("perks")[1][2], perks[2], "locked")
        mode.toggle_shortcut("lock:main")
        self.assertEqual(self.enabled(), [False, True, True])
        mode.mark_completed()
        self.assertEqual(self.enabled(), [True, False, False], "a completed one gets nothing new")

    def test_losses_use_them_up(self):
        mode = self.mode
        self.assertTrue(mode.losses_deplete, "the default")
        self.assertFalse(mode.setting_matters("losses_deplete"))
        self.option(no_perk_repeat=3, no_addon_repeat=3)
        self.assertTrue(mode.setting_matters("losses_deplete"))
        who, perks, addons = self.roll()
        mode.toggle_shortcut("lock:main")
        mode.lose_life()
        self.assertEqual((mode.used("perks", who) >= set(perks), mode.can_reset()), (True, True))
        self.app.undo_last()
        self.assertEqual(mode.used("perks", who), set())
        mode.lose_life()
        same, second, empty = self.part("perks")
        self.assertEqual((same, set(perks) & set(second), empty), (who, set(), [None] * 2), "add-ons are used up too")
        self.option(losses_deplete=False)
        self.assertEqual((mode.used("perks", who), mode.can_reset()), (set(), False))
        self.option(losses_deplete=True)
        self.restart()
        self.assertTrue(self.mode.used("addons", who) >= set(addons))
        self.option(no_perk_repeat=1)
        self.assertEqual(self.mode.used("perks", who), set(), "only for Per Character")
        self.mode.reset_run()
        self.assertEqual(self.mode.data()["lost"], [])

    def test_add_ons_by_character(self):
        app, mode = self.app, self.mode
        self.assertTrue(mode.addon_tags, "the default")
        who, *_rest = self.roll()
        self.assertEqual(len(mode.choices("addons", who)), 3)
        mode.set_addon_tags(False)
        self.assertEqual(len(mode.choices("addons", who)), 11, "also those of others and of nobody")
        strange = [c for c in app.resources["addons"] if app.owner_tag(c) != app.base_name(who)]
        mode.data()["addons"] = [mode.choices("addons", who)[0], strange[0]]
        mode.data()["addons"][0] = next(c for c in app.resources["addons"] if c not in strange)
        mode.resources_changed()
        self.assertNotIn(None, mode.data()["addons"], "all of them may stay")
        mode.set_addon_tags(True)
        self.assertEqual(mode.data()["addons"][1], None, "not its own: it goes")
        self.assertNotEqual(mode.data()["addons"][0], None)

    def test_the_character_comes_first(self):
        app, mode, seen = self.app, self.mode, []
        show = app.portrait.show

        def record(name, how, colors):
            """What the portrait and the small cards show in every step."""
            if mode.rolled:
                seen.append((name, [i for s in ("perks", "addons") for i in mode.rolled[s]]))
            show(name, how, colors)
        app.portrait.show = record
        who, perks, addons = self.roll()
        first = next(i for i, (_n, small) in enumerate(seen) if any(small))
        self.assertGreater(first, 5, "the small cards wait")
        self.assertEqual({n for n, _s in seen[first - 1:]}, {who})
        self.assertTrue(all(app.belongs_to(a, who) for _n, small in seen[first:] for a in small if a))
        self.assertEqual(seen[-1][1], perks + addons)
        # Without add-ons of its own, the places of a character stay empty.
        for c in app.resources["addons"]:
            app.lists["addons"]["archived"].add(c) if app.owner_tag(c) == app.base_name(who) else None
        mode.resources_changed()
        mode.toggle_shortcut("lock:main")
        self.assertEqual(self.roll()[2], [None, None])
        self.assertTrue(mode.nothing_fits("addons"))
        self.assertFalse(mode.nothing_fits("perks"))

    def test_progress_lives_and_matchpoints(self):
        app, mode = self.app, self.mode
        self.assertEqual([k for k, _on in mode.shortcuts()], ["completion", "lives", "required", "match"])
        mode.toggle_shortcut("lives")
        mode.toggle_shortcut("match")
        self.assertEqual((mode.wins_needed, mode.lives_enabled), (3, True))
        who, *_rest = self.roll()
        mode.mark_completed()
        self.assertEqual((mode.wins_bar(who), app.done_set()), ((1, 3), set()))
        mode.toggle_shortcut("match")
        self.assertTrue(mode.losses_cost_wins)
        mode.lose_life()
        self.assertEqual((mode.wins_bar(who), mode.lives_left()), ((0, 3), 3), "the loss took the win")
        mode.lose_life()
        self.assertEqual(mode.lives_left(), 2)
        mode.toggle_shortcut("cost")
        self.assertEqual((mode.match_required, mode.wins_bar(who)), (False, None))
        mode.toggle_shortcut("required")
        self.assertEqual(self.roll()[0], who, "Completion Required keeps the character")
        mode.mark_completed()
        self.assertEqual(app.done_set(), {who})
        self.assertNotEqual(self.roll()[0], who)
        for _ in range(2):
            mode.mark_completed()
            if len(app.done_set()) < 3:
                self.roll()
        self.assertEqual(mode.progress()["run"]["result"], "won")
        self.assertEqual([g["mode"] for g in app.games], ["loadout"] * len(app.games))

    def test_the_list_of_each_slot(self):
        app, mode = self.app, self.mode
        who, perks, _addons = self.roll()
        mode.mark_completed()
        lid = app.create_list("Few", app.resources["perks"][:4])
        mode.toggle_shortcut("focus:perks")
        self.assertEqual((app.active_list, len(app.characters), app.current), ("perks", 8, who))
        self.assertEqual((app.done_set(), len(mode.playing), mode.list_id), ({who}, 3, "main"))
        app.switch_list(lid)
        self.assertEqual((mode.slot_lists["perks"], mode.data()["perks"].count(None)),
                         (lid, len(set(perks) - set(app.resources["perks"][:4]))), "what is not on it goes")
        app.archive_character(app.resources["perks"][0])
        self.assertEqual(sorted(p for p in self.roll()[1] if p), sorted(app.resources["perks"][1:4]))
        self.assertEqual(app.games[-1]["lid"], "main", "the match belongs to the characters")
        mode.toggle_shortcut("focus:addons")
        self.assertEqual(app.active_list, "addons")
        self.restart()
        app, mode = self.app, self.app.mode
        self.assertEqual((mode.focus, app.active_list, mode.slot_list("perks")), ("main", "main", lid))
        mode.set_focus("perks")
        app.switch_mode("roulette")
        self.assertEqual((app.active_list, len(app.characters)), ("main", 3), "the other gamemodes see characters")
        app.switch_mode("loadout")
        self.assertEqual((mode.focus, mode.slot_list("perks"), app.current), ("main", lid, mode.current))
        app.delete_list(lid)
        self.assertEqual(mode.slot_list("perks"), "perks")
        app.open_settings()
        self.assertEqual(sum(k[0] == "loadout" and isinstance(k[1], tuple) for k in app.mode_widgets), 3)

    def test_damaged_data_and_removed_resources(self):
        checked = self.mode.checked
        fine = checked({})
        self.assertEqual((fine["perks"], fine["addons"], fine["locks"]), ([None] * 4, [None] * 2, set()))
        self.assertEqual(checked({"perks": 5, "addons": ["a", 7, "b"], "locks": ["main", 3, "x"], "rerolls": "9",
                                  "wins": [["c", ["d", 1]], 5, ["e"]]}),
                         dict(fine, addons=["a", None], locks={"main"}, wins=[["c", ["d"]]]))
        self.mode.load_settings({"perk_copies": 99, "slot_lists": 3, "loadouts": [1], "max_rerolls": True})
        self.assertEqual((self.mode.perk_copies, self.mode.max_rerolls), (1, 3))
        _who, perks, _addons = self.roll()
        number = self.app.char_file(perks[0])
        os.remove(os.path.join(self.path, "perks", number))
        self.app.auto_exclude_missing = True
        self.app.rescan_locations()
        self.assertEqual(self.mode.data()["perks"][0], None)

    def test_the_window_is_high_enough(self):
        app = self.app
        self.assertGreaterEqual(app.winfo_height(), min(h.cp.theme.px(920), app.winfo_screenheight() - 80))
        app.switch_mode("roulette")
        self.assertEqual(app.minsize()[1], h.cp.theme.px(672))


if __name__ == "__main__":
    unittest.main(verbosity=2)
