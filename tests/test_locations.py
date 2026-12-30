"""Resource locations: folders, zips, the resources folder, rescanning and alternate styles."""
import os
import shutil
import unittest

import helpers as h


class Locations(unittest.TestCase):
    def setUp(self):
        h.reset_data()

    def tearDown(self):
        h.close(self.app)

    def test_folder_with_its_own_list_and_skipped_names(self):
        pics = h.folder("Killers", ["Alpha", "Bravo", "Charlie"])
        h.image(os.path.join(pics, "Plain.png"), h.RED)                 # wrong format: skipped
        h.image(os.path.join(pics, "10001 Bad.png"), h.RED)
        h.write_state()
        self.app = h.start()
        self.assertIsNotNone(self.app.add_location(pics))
        self.app.wait_thumbs(60)
        self.assertEqual(self.app.all_files, [h.cid("01 Alpha.png"), h.cid("02 Bravo.png"), h.cid("03 Charlie.png")])
        self.assertEqual(sorted(self.app.loc_skipped[self.app.folders[0]]), ["10001 Bad.png", "Plain.png"])
        names = [self.app.lists[l]["name"] for l in self.app.list_order]
        self.assertEqual(names, ["All Characters", "All Perks", "All Equipment", "All Add-Ons", "Killers"])
        self.assertIsNone(self.app.add_location(pics), "the same folder twice")

    def test_zip_in_the_resources_folder_is_built_in(self):
        h.make_zip(os.path.join(os.environ["CP_RESOURCES_DIR"], "Survivors.zip"),
                   {"01 Dwight.png": h.BLUE, "02 Meg.png": h.GREEN, "readme.txt": h.RED})
        h.write_state()
        self.app = h.start()
        self.assertEqual(self.app.all_files, [h.cid("01 Dwight.png"), h.cid("02 Meg.png")])
        names = [self.app.lists[l]["name"] for l in self.app.list_order]
        self.assertIn("Survivors", names)
        self.assertEqual(len(self.app.thumbs), 2)

    def test_rescan_finds_added_and_deleted_images(self):
        pics = h.folder("Killers", ["Alpha", "Bravo"])
        h.write_state(folders=[pics])
        self.app = h.start()
        h.select(self.app, h.cid("01 Alpha.png"))
        self.app.mode.mark_completed()
        h.image(os.path.join(pics, "03 Charlie.png"), h.GOLD)
        self.app.rescan_locations()
        self.app.wait_thumbs(60)
        self.assertIn(h.cid("03 Charlie.png"), self.app.all_files)
        os.remove(os.path.join(pics, "03 Charlie.png"))
        self.app.rescan_locations()
        self.app.wait_thumbs(60)
        charlie = h.cid("03 Charlie.png")
        self.assertTrue(self.app.is_missing(charlie), "kept, with the placeholder picture")
        self.assertIn(charlie, self.app.characters)
        self.assertEqual(self.app.done_set(), {h.cid("01 Alpha.png")})

    def test_folder_empty_for_a_moment_keeps_its_progress(self):
        a = h.folder("Killers", ["Alpha", "Bravo", "Charlie"])
        b = h.folder("Others", ["Zulu"])
        h.write_state(folders=[a, b])
        self.app = h.start()
        self.app.completed.update({h.cid("01 Alpha.png"), h.cid("02 Bravo.png")})
        self.app.archived.add(h.cid("03 Charlie.png"))
        self.app.save_state()
        hold = a + "_away"
        shutil.move(a, hold)                    # e.g. a sync tool re-copies the folder
        os.makedirs(a)
        self.app.rescan_locations()
        self.app.wait_thumbs(60)
        saved = h.read_state()["lists"][0]
        self.assertEqual(sorted(saved["completed"]), sorted([h.cid("01 Alpha.png"), h.cid("02 Bravo.png")]))
        self.assertEqual(saved["archived"], [h.cid("03 Charlie.png")])
        os.rmdir(a)
        shutil.move(hold, a)
        self.app.rescan_locations()
        self.app.wait_thumbs(60)
        self.assertEqual(self.app.done_set(), {h.cid("01 Alpha.png"), h.cid("02 Bravo.png")})

    def test_missing_folder_keeps_its_progress_after_a_restart(self):
        a = h.folder("Killers", ["Alpha", "Bravo"])
        h.write_state(folders=[a])
        self.app = h.start()
        h.select(self.app, h.cid("01 Alpha.png"))
        self.app.mode.mark_completed()
        h.close(self.app)
        shutil.move(a, a + "_unplugged")          # like a drive that is not connected
        self.app = h.start()
        self.assertEqual(self.app.all_files, [])
        h.close(self.app)
        shutil.move(a + "_unplugged", a)
        self.app = h.start()
        self.assertEqual(self.app.done_set(), {h.cid("01 Alpha.png")})

    def test_zip_files_are_not_kept_open(self):
        h.make_zip(os.path.join(os.environ["CP_RESOURCES_DIR"], "Pack.zip"), {"01 Packed.png": h.GREEN})
        h.write_state()
        self.app = h.start()
        self.assertEqual(self.app.store.handles, [], "zip still open after loading")
        h.select(self.app, h.cid("01 Packed.png"))                    # the big picture opens it again
        self.assertTrue(h.wait_until(self.app, lambda: not self.app.store.handles, 6),
                        "zip still open a few seconds after showing a picture")

    def test_alternate_styles(self):
        pics = h.folder("Killers", ["The Trapper", "The Spirit"], {"The Trapper": h.RED})
        alt = os.path.join(pics, "alternates")
        h.image(os.path.join(alt, "01 The Trapper.png"), h.GREEN)        # 1st alternate
        h.image(os.path.join(alt, "01 The Trapper_.png"), h.BLUE)        # 2nd alternate
        h.image(os.path.join(alt, "01 The Trapper!The Krampus.png"), h.PURPLE)   # its own name
        h.write_state(folders=[pics])
        self.app = h.start()
        name = h.cid("01 The Trapper.png")
        labels = [a[0] for a in self.app.alternates[name]]
        self.assertIn("The Krampus", labels)
        self.assertEqual(len(labels), 3)
        self.assertNotIn(h.cid("02 The Spirit.png"), self.app.alternates)
        self.app.set_style(name, "The Krampus")
        self.assertEqual(self.app.shown_name(name), "The Krampus")
        h.close(self.app)
        self.app = h.start()
        self.assertEqual(self.app.shown_name(name), "The Krampus", "style is remembered")


if __name__ == "__main__":
    unittest.main(verbosity=2)
