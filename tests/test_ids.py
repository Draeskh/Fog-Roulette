"""Permanent ids for characters and locations (characters.py), and the clean start."""
import json
import os
import shutil
import unittest

import helpers as h

match = h.cp.characters.match_characters


class Matching(unittest.TestCase):
    """The matching rules on their own (no window needed)."""

    ENTRIES = {"c1": {"file": "01 The Trapper.png", "name": "The Trapper", "alt_names": []},
               "c2": {"file": "02 The Wraith.png", "name": "The Wraith",
                      "alt_names": ["The Krampus"]},
               "c3": {"file": "03 The Nurse.png", "name": "The Nurse", "alt_names": []}}

    def test_same_file_name_and_renumbered(self):
        r = match(self.ENTRIES, ["01 the trapper.PNG", "07 The Nurse.png"], {}, {})
        self.assertEqual(r["assigned"], {"01 the trapper.PNG": "c1", "07 The Nurse.png": "c3"})
        self.assertEqual(r["renamed"], [("03 The Nurse.png", "07 The Nurse.png")])
        self.assertEqual(r["missing"], ["c2"])
        self.assertEqual(r["new"], [])

    def test_renamed_character_found_by_its_named_alternate(self):
        r = match(self.ENTRIES, ["02 Wraith.png"], {"02 Wraith.png": {"the krampus"}}, {})
        self.assertEqual(r["assigned"], {"02 Wraith.png": "c2"})

    def test_new_files_and_the_same_name_twice(self):
        files = ["01 The Trapper.png", "04 The Trapper.png", "05 The Hag.png"]
        r = match(self.ENTRIES, files, {}, {})
        self.assertEqual(r["new"], ["05 The Hag.png"])
        self.assertEqual(r["pending"], {"the trapper": ["01 The Trapper.png", "04 The Trapper.png"]})
        r = match(self.ENTRIES, files, {}, {"the trapper": "alternate"})
        self.assertEqual(r["alternate"], {"04 The Trapper.png": "01 The Trapper.png"})
        r = match(self.ENTRIES, files, {}, {"the trapper": "separate"})
        self.assertEqual(sorted(r["new"]), ["04 The Trapper.png", "05 The Hag.png"])

    def test_two_new_files_with_one_name(self):
        r = match({}, ["01 X.png", "02 X.png"], {}, {})
        self.assertEqual(r["new"], ["01 X.png"])
        self.assertEqual(r["pending"], {"x": ["01 X.png", "02 X.png"]})


class Ids(unittest.TestCase):
    def setUp(self):
        h.reset_data()
        self.app = None

    def tearDown(self):
        if self.app is not None:
            h.close(self.app)

    def chars_files(self):
        return sorted(os.listdir(h.cp.CHARS_DIR))

    def test_renumbered_file_keeps_its_progress_lists_and_history(self):
        pics = h.folder("Killers", ["Alpha", "Bravo", "Charlie"])
        h.write_state(folders=[pics])
        self.app = app = h.start()
        bravo = h.cid("02 Bravo.png")
        mine = app.create_list("Mine", [bravo])
        h.select(app, bravo)
        app.mode.mark_completed()
        app.set_style(bravo, "")
        os.rename(os.path.join(pics, "02 Bravo.png"), os.path.join(pics, "09 Bravo.png"))
        app.scan_folder()
        self.assertEqual(h.cid("09 Bravo.png"), bravo, "the same character")
        files = [f for d in h.cp.config.id_folders(h.cp.CHARS_DIR).values() for f in os.listdir(d)]
        self.assertIn(f"09 Bravo ({bravo}).json", files)
        self.assertNotIn(f"02 Bravo ({bravo}).json", files, "the old file is gone")
        self.assertIn(bravo, app.completed)
        self.assertIn(bravo, app.lists[mine]["files"])
        self.assertEqual(app.all_files[-1], bravo, "sorted by its new number")
        self.assertEqual([g["char"] for g in app.games], [bravo])
        h.close(app)
        self.app = app = h.start()
        self.assertEqual(h.cid("09 Bravo.png"), bravo, "and after a restart")

    def test_character_files_per_location(self):
        a = h.folder("Killers", ["Alpha"])
        b = h.folder("More Killers", ["Bravo"])
        h.write_state(folders=[a, b])
        self.app = app = h.start()
        ids = {app.char_loc[h.cid("01 Alpha.png")], app.char_loc[h.cid("01 Bravo.png")]}
        self.assertEqual(self.chars_files(), sorted(f"{app.registry[i]['title']} ({i})" for i in ids),
                         "one subfolder per location")
        alpha = h.cid("01 Alpha.png")
        folder = os.path.join(h.cp.CHARS_DIR, f"Killers ({app.char_loc[alpha]})")
        self.assertEqual(os.listdir(folder), [f"01 Alpha ({alpha}).json"], "one file per character")
        data = h.read_json(os.path.join(folder, f"01 Alpha ({alpha}).json"))
        self.assertEqual((data["id"], data["number"], data["file"], data["name"]),
                         (alpha, 1, "01 Alpha.png", "Alpha"))
        app.save_state()
        with open(h.cp.STATE_FILE, encoding="utf-8") as f:
            state = json.load(f)
        self.assertFalse({"folders", "locations", "disabled_locations", "styles"} & set(state))
        self.assertEqual(state["location_order"], [app.char_loc[alpha], app.char_loc[h.cid("01 Bravo.png")]])
        self.assertEqual(h.read_state()["format"], h.cp.STATE_FORMAT)
        self.assertEqual(len(h.read_state()["locations"]), 2)

    def test_same_name_in_two_locations_is_two_characters_with_a_tag(self):
        dbd = h.folder("Dead by Daylight", ["The Wraith", "The Nurse"])
        apex = h.folder("Apex Legends", ["The Wraith"])
        h.write_state(folders=[dbd, apex])
        self.app = app = h.start()
        self.assertEqual(len(app.all_files), 3)
        wraiths = [c for c in app.all_files if app.base_name(c) == "The Wraith"]
        self.assertEqual(len(wraiths), 2)
        self.assertEqual(sorted(app.location_tag(c) for c in wraiths), ["Apex Legends", "Dead by Daylight"])
        self.assertEqual(app.location_tag(h.cid("02 The Nurse.png")), "", "no tag when unique")
        self.assertIn("The Wraith (Apex Legends)", [app.label_name(c) for c in wraiths])
        app.search_var.set("apex")
        app.apply_search()
        self.assertEqual(len(app.grid_names), 1, "the tag can be searched")

    def test_same_name_twice_in_one_location_is_asked_once(self):
        pics = h.folder("Killers", ["The Trapper", "The Trapper", "The Hag"])   # 01 + 02 Trapper
        for answer, chars, alts in ((None, 2, 0), (False, 2, 1)):
            h.write_state(folders=[pics])
            self.app = app = h.start(answer=lambda title, a=answer: a)
            h.pump(app, 5)
            app.ask_duplicates()
            self.assertIn("Same Name Twice", app.ask.titles)
            self.assertEqual(len(app.all_files), chars, "the second image waits / is an alternate")
            trapper = h.cid("01 The Trapper.png")
            self.assertEqual(len(app.alternates.get(trapper, [])), alts)
            h.close(app)
        self.app = app = h.start(answer=True)          # the answer was saved: no question
        app.ask_duplicates()
        self.assertNotIn("Same Name Twice", app.ask.titles)
        self.assertEqual(len(app.alternates[h.cid("01 The Trapper.png")]), 1)

    def test_two_characters_answer(self):
        pics = h.folder("Killers", ["The Trapper", "The Trapper"])
        h.write_state(folders=[pics])
        self.app = app = h.start(answer=True)
        app.ask_duplicates()
        self.assertEqual(len(app.all_files), 2)
        self.assertNotEqual(h.cid("01 The Trapper.png"), h.cid("02 The Trapper.png"))
        tags = sorted(app.location_tag(h.cid(f)) for f in ("01 The Trapper.png", "02 The Trapper.png"))
        self.assertEqual(tags, ["Killers #01", "Killers #02"], "same location: the digits tell them apart")
        app.set_tags_numbers(False)
        self.assertEqual(app.location_tag(h.cid("01 The Trapper.png")), "Killers", "numbers off")
        self.assertFalse(h.read_state()["tags_numbers"], "saved")
        app.set_tags_always(True)
        self.assertEqual(app.location_tag(h.cid("02 The Trapper.png")), "Killers")
        app.set_tags_numbers(True)
        self.assertEqual(app.location_tag(h.cid("02 The Trapper.png")), "Killers #02")

    def test_id_files_in_a_folder_with_brackets(self):
        folder = os.path.join(h.TMP, "odd [name]")
        os.makedirs(folder, exist_ok=True)
        h.write_json(os.path.join(folder, "List [1] (abc).json"), {})
        self.assertEqual(len(h.cp.config.id_files(folder)), 1)
        self.assertEqual(len(h.cp.config.id_files(folder, "abc")), 1)
        self.assertEqual(h.cp.config.id_files(folder, "xyz"), [])

    def test_ids_survive_when_state_was_not_saved(self):
        pics = h.folder("Killers", ["Alpha"])
        h.write_state(folders=[pics])                     # (has no location ids)
        self.app = h.start()
        alpha = h.cid("01 Alpha.png")
        h.close(self.app)
        h.write_state(folders=[pics])                     # as if the app had crashed
        self.app = h.start()
        self.assertEqual(h.cid("01 Alpha.png"), alpha, "found again via its character file")

    def test_remove_and_add_again_keeps_the_ids(self):
        pics = h.folder("Killers", ["Alpha"])
        h.write_state(folders=[pics])
        self.app = app = h.start()
        alpha, loc = h.cid("01 Alpha.png"), app.char_loc[h.cid("01 Alpha.png")]
        app.ask.answer = True
        app.remove_location(pics)
        self.assertEqual(app.all_files, [])
        app.add_location(pics)
        self.assertEqual((h.cid("01 Alpha.png"), app.char_loc[alpha]), (alpha, loc))

    def test_relocate_keeps_location_and_character_ids(self):
        pics = h.folder("Killers", ["Alpha"])
        h.write_state(folders=[pics])
        self.app = app = h.start()
        alpha, loc = h.cid("01 Alpha.png"), app.char_loc[h.cid("01 Alpha.png")]
        moved = pics + " (new drive)"
        shutil.move(pics, moved)
        app.scan_folder()
        self.assertTrue(app.relocate_location(pics, moved))
        self.assertEqual((h.cid("01 Alpha.png"), app.char_loc[alpha]), (alpha, loc))
        self.assertEqual(len(h.read_state()["locations"]), 1, "the old path has no id any more")

    def test_relocate_onto_a_known_path_leaves_one_id(self):
        pics = h.folder("Killers", ["Alpha"])
        other = h.folder("Other", ["Bravo"])
        h.write_state(folders=[pics, other])
        self.app = app = h.start()
        loc = app.char_loc[h.cid("01 Alpha.png")]
        app.ask.answer = True
        app.remove_location(other)                        # its id is still remembered
        shutil.rmtree(other)
        shutil.move(pics, other)                          # Killers now lives at Other's path
        app.scan_folder()
        self.assertTrue(app.relocate_location(pics, other))
        same = [i for i, k in app.loc_keys.items() if app.canon(k) == app.canon(other)]
        self.assertEqual(same, [loc], "only the moved location owns that path")

    def test_old_settings_are_moved_aside(self):
        pics = h.folder("Killers", ["Alpha"])
        os.makedirs(h.cp.APP_DIR, exist_ok=True)
        with open(h.cp.STATE_FILE, "w", encoding="utf-8") as f:          # no "format": old
            json.dump({"folders": [pics], "lists": []}, f)
        os.makedirs(os.path.join(h.cp.STATS_DIR, "Roulette"), exist_ok=True)
        h.write_json(os.path.join(h.cp.STATS_DIR, "Roulette", "All Characters (main).json"), {"games": []})
        self.app = app = h.start()
        self.assertEqual(app.folders, [], "a fresh start")
        self.assertFalse(os.path.exists(h.cp.STATS_DIR))
        moved = os.listdir(h.cp.OLD_DATA_DIR)
        self.assertEqual(len(moved), 1)
        self.assertEqual(sorted(os.listdir(os.path.join(h.cp.OLD_DATA_DIR, moved[0]))),
                         ["state.json", "statistics"])
        self.assertTrue(h.wait_until(app, lambda: "Fresh Start" in app.ask.titles, 3))

    def test_backups_carry_the_ids_and_old_backups_are_refused(self):
        pics = h.folder("Killers", ["Alpha"])
        h.write_state(folders=[pics])
        self.app = app = h.start()
        alpha = h.cid("01 Alpha.png")
        data = app.backup_data()
        self.assertIn(alpha, json.dumps(data["characters"]))
        shutil.rmtree(h.cp.CHARS_DIR)                     # e.g. another PC
        app.registry = {}
        app.apply_backup(data)
        self.assertEqual(h.cid("01 Alpha.png"), alpha)
        old = os.path.join(h.TMP, "old backup.json")
        data["state"].pop("format")
        h.write_json(old, data)
        h.cp.state.filedialog.askopenfilename = lambda **k: old
        app.ask.titles.clear()
        app.restore_dialog()
        self.assertEqual(app.ask.titles, ["Older Backup"])



class Step2(unittest.TestCase):
    """Characters without an image, the warning, the Unmatched window, tags and the version."""

    def setUp(self):
        h.reset_data()
        self.pics = h.folder("Killers", ["Alpha", "Bravo", "Charlie"])
        h.write_state(folders=[self.pics])
        self.app = h.start()
        self.bravo = h.cid("02 Bravo.png")

    def tearDown(self):
        h.close(self.app)

    def restart(self, answer=False):
        h.close(self.app)
        self.app = h.start(answer=answer)
        return self.app

    def test_missing_image_shows_the_placeholder_and_one_warning(self):
        os.remove(os.path.join(self.pics, "02 Bravo.png"))
        app = self.restart()
        self.assertTrue(app.is_missing(self.bravo))
        self.assertIn(self.bravo, app.characters, "still in play")
        self.assertEqual(app.sources[self.bravo], h.cp.MISSING_SOURCE)
        self.assertTrue(h.wait_until(app, lambda: "Characters Changed" in app.ask.titles, 3))
        self.assertEqual(app.ask.titles.count("Characters Changed"), 1)
        before = h.cp.placeholder_image()
        self.assertEqual(app.store.base(h.cp.MISSING_SOURCE).size, before.size)
        self.assertEqual(sorted(os.listdir(self.pics)), ["01 Alpha.png", "03 Charlie.png", "fog_roulette.json"],
                         "nothing is written into the folder")
        app = self.restart()                                  # still missing: no new warning
        h.pump(app, 60)
        self.assertNotIn("Characters Changed", app.ask.titles)

    def test_location_card_counts_its_characters(self):
        app = self.app
        os.remove(os.path.join(self.pics, "02 Bravo.png"))
        app.scan_folder()
        app.settings_tab = "characters"
        app.open_settings()
        h.pump(app, 5)
        texts = [w.cget("text") for w in _all(app.locations_box) if w.winfo_class() == "Label"]
        self.assertIn("2 characters", texts)
        self.assertTrue(any(t.startswith("1 character without an image") for t in texts), texts)
        app.settings_win.destroy()
        h.pump(app, 3)

    def test_start_up_messages_come_one_after_another(self):
        os.remove(os.path.join(self.pics, "01 Alpha.png"))                 # one goes missing
        h.image(os.path.join(self.pics, "04 Bravo.png"), h.RED)             # Bravo twice
        app = self.app = (h.close(self.app), h.start(answer=True))[1]
        # They come by themselves 600 ms after the start; on a busy PC h.start takes longer.
        messages = app.ask.messages
        h.wait_until(app, lambda: len(messages) >= 2)
        h.pump(app)                                          # and no third one
        self.assertEqual([t for t, _ in messages], ["Same Name Twice", "Characters Changed"])
        self.assertNotIn("new character", messages[1][1], "the answered image is not 'new'")
        self.assertIn("1 character without an image", messages[1][1])

    def test_auto_exclude(self):
        app = self.app
        os.remove(os.path.join(self.pics, "02 Bravo.png"))
        app.scan_folder()
        app.set_auto_exclude(True)
        self.assertNotIn(self.bravo, app.characters)
        self.assertEqual(app.archive_button.text, "Excluded (1)")
        self.assertNotIn(self.bravo, app.archived, "not written into the list")
        h.image(os.path.join(self.pics, "02 Bravo.png"), h.RED)   # the image is back
        app.scan_folder()
        self.assertIn(self.bravo, app.characters)
        self.assertTrue(h.read_state()["auto_exclude_missing"])

    def test_link_renamed_image_to_its_character(self):
        app = self.app
        h.select(app, self.bravo)
        app.mode.mark_completed()
        # Renamed so that nothing matches: becomes a new character, Bravo has no image.
        os.rename(os.path.join(self.pics, "02 Bravo.png"), os.path.join(self.pics, "02 Brave One.png"))
        app.scan_folder()
        new = h.cid("02 Brave One.png")
        self.assertNotEqual(new, self.bravo)
        self.assertTrue(app.is_missing(self.bravo))
        app.open_unmatched()
        h.pump(app, 5)
        self.assertTrue(app.link_character(self.bravo, new))
        self.assertEqual(h.cid("02 Brave One.png"), self.bravo, "the old id has the image now")
        self.assertIn(self.bravo, app.completed)
        self.assertNotIn(new, app.char_loc)
        self.assertEqual([g["char"] for g in app.games], [self.bravo])
        app.unmatched_win.destroy()
        h.pump(app, 3)

    def test_forget_character(self):
        app = self.app
        mine = app.create_list("Mine", [self.bravo])
        os.remove(os.path.join(self.pics, "02 Bravo.png"))
        app.scan_folder()
        app.ask.answer = True
        self.assertTrue(app.forget_character(self.bravo))
        self.assertNotIn(self.bravo, app.all_files)
        self.assertNotIn(self.bravo, app.lists[mine]["files"])

    def test_unmatched_window_scrolls_like_the_others(self):
        app = self.app
        app.open_unmatched()
        h.pump(app, 5)
        self.assertTrue(any(c in app.scroll_areas for c in _all(app.unmatched_win)))
        app.unmatched_win.destroy()
        h.pump(app, 3)

    def test_tag_options(self):
        app = self.app
        alpha = h.cid("01 Alpha.png")
        self.assertEqual(app.location_tag(alpha), "", "unique name: no tag by default")
        short = app.cell_size()[1]
        self.assertFalse(app.grid_tag_row, "no tags: the cards keep their usual height")
        app.set_tags_always(True)
        self.assertEqual(app.location_tag(alpha), "Killers")
        self.assertTrue(app.grid_tag_row, "a row under the name plate for the tag")
        self.assertGreater(app.cell_size()[1], short)
        self.assertEqual(app.label_name(alpha), "Alpha (Killers)")
        app.set_tags_always(False)
        other = h.folder("Other", ["Alpha"])
        app.add_location(other)
        self.assertEqual(app.location_tag(alpha), "Killers", "same name twice: tagged")
        app.set_tags_doublets(False)
        self.assertEqual(app.location_tag(alpha), "")
        state = h.read_state()
        self.assertEqual((state["tags_doublets"], state["tags_always"]), (False, False))

    def test_version_and_about(self):
        app = self.app
        self.assertEqual(h.cp.VERSION.count("."), 2)
        self.assertEqual(app.version_label.cget("text"), "v" + h.cp.VERSION)
        app.settings_tab = "about"
        app.open_settings()
        h.pump(app, 5)
        texts = [w.cget("text") for w in _all(app.settings_pages["about"]) if w.winfo_class() == "Label"]
        self.assertIn("Version " + h.cp.VERSION, texts)
        self.assertIn("Made by Draeskh and ClaudeAI", texts)
        self.assertIn(h.cp.config.LICENSE_TEXT, texts)
        win, card = app.settings_win, app.settings_pages["about"].winfo_children()[0]
        card_mid = card.winfo_rootx() + card.winfo_width() / 2
        self.assertLessEqual(abs(card_mid - (win.winfo_rootx() + win.winfo_width() / 2)), 4,
                             "the About card is centred in the window")
        app.settings_win.destroy()
        h.pump(app, 3)


def _all(widget):
    out, todo = [], [widget]
    while todo:
        w = todo.pop()
        out.append(w)
        todo.extend(w.winfo_children())
    return out

class CharacterFiles(unittest.TestCase):
    """One file per character and per location (since version 0.1.3)."""

    def setUp(self):
        h.reset_data()
        self.pics = h.folder("Killers", ["Alpha", "Bravo"])

    def tearDown(self):
        h.close(self.app)

    def files(self):
        """Every character file's name."""
        return sorted(os.path.basename(p) for d in h.cp.config.id_folders(h.cp.CHARS_DIR).values()
                      for p in h.cp.config.id_files(d))

    def test_files_from_before_are_converted(self):
        key = os.path.normpath(self.pics)
        os.makedirs(h.cp.CHARS_DIR, exist_ok=True)
        h.write_json(os.path.join(h.cp.CHARS_DIR, "Killers (k111111).json"),
                     {"version": 1, "loc": "k111111", "title": "Killers", "key": key,
                      "dupes": {"alpha": "separate"},
                      "chars": {"c00000001": {"file": "01 Alpha.png", "name": "Alpha", "created": 5},
                                "c00000002": {"file": "02 Bravo.png", "name": "Bravo", "created": 5}}})
        h.write_state(folders=[key], locations=[{"id": "k111111", "key": key}],
                      disabled_locations=[], styles={"c00000001": "Alternate 1"})
        self.app = app = h.start()
        self.assertEqual([h.cid("01 Alpha.png"), h.cid("02 Bravo.png")], ["c00000001", "c00000002"])
        self.assertEqual(self.files(), ["01 Alpha (c00000001).json", "02 Bravo (c00000002).json"])
        self.assertEqual(h.cp.config.id_files(h.cp.CHARS_DIR), [], "the old file is gone")
        loc = h.read_json(h.cp.config.id_files(h.cp.LOCATIONS_DIR)[0])
        self.assertEqual((loc["id"], loc["key"], loc["added"], loc["same_name"]),
                         ("k111111", key, True, {"alpha": "separate"}))
        app.save_state()
        h.close(app)
        self.app = app = h.start()
        self.assertEqual(app.folders, [key])
        self.assertEqual(app.styles, {"c00000001": "Alternate 1"}, "in the character's file now")

    def test_only_changed_characters_are_written(self):
        h.write_state(folders=[self.pics])
        self.app = app = h.start()
        os.makedirs(os.path.join(self.pics, "alternates"))
        h.image(os.path.join(self.pics, "alternates", "1 Alpha.png"), h.BLUE)
        app.scan_folder()
        written = []
        real = h.cp.characters.write_json_safely
        h.cp.characters.write_json_safely = lambda p, d: (written.append(d["name"]), real(p, d))
        try:
            app.set_style(h.cid("01 Alpha.png"), "Alternate 1")
            app.save_state()
        finally:
            h.cp.characters.write_json_safely = real
        self.assertEqual(written, ["Alpha"])

    def test_a_damaged_character_file_keeps_the_id(self):
        h.write_state(folders=[self.pics])
        self.app = app = h.start()
        alpha = h.cid("01 Alpha.png")
        path = app.chars_written[app.char_loc[alpha]][alpha][0]
        app.save_state()
        h.close(app)
        with open(path, "w", encoding="utf-8") as f:
            f.write("{ not json")
        self.app = h.start()
        self.assertEqual(h.cid("01 Alpha.png"), alpha, "read from the file's name")
        self.assertTrue(os.path.isfile(path + ".damaged"))
        self.assertEqual(h.read_json(path)["id"], alpha, "written anew")

    def test_lost_files_do_not_lose_the_ids(self):
        h.write_state(folders=[self.pics])
        self.app = app = h.start()
        alpha = h.cid("01 Alpha.png")
        app.save_state()
        h.close(app)
        for p in (h.cp.STATE_FILE, h.cp.BACKUP_STATE):       # the settings are gone
            if os.path.exists(p):
                os.remove(p)
        self.app = app = h.start()
        self.assertEqual(app.all_files[0], alpha, "locations and characters are still there")
        h.close(app)
        os.remove(h.cp.config.id_files(h.cp.LOCATIONS_DIR)[0])   # a location file is gone
        self.app = app = h.start()
        self.assertEqual(app.all_files, [])
        app.add_location(self.pics)
        self.assertEqual(h.cid("01 Alpha.png"), alpha, "added again: found by its name")

    def test_forgotten_character_loses_its_file(self):
        h.write_state(folders=[self.pics])
        self.app = app = h.start(answer=True)
        alpha = h.cid("01 Alpha.png")
        os.remove(os.path.join(self.pics, "01 Alpha.png"))
        app.scan_folder()
        self.assertTrue(app.forget_character(alpha))
        self.assertEqual(len(self.files()), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
