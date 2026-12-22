"""Pictures: parallel loading, the cache, styles while loading and memory when resizing."""
import os
import time
import unittest

import helpers as h
from helpers import cp


class Pictures(unittest.TestCase):
    def setUp(self):
        h.reset_data()

    def tearDown(self):
        h.close(self.app)

    def test_all_pictures_are_made(self):
        names = [f"Character {i}" for i in range(1, 31)]
        pics = h.folder("Many", names)
        h.write_state(folders=[pics])
        self.app = h.start()
        self.assertEqual(len(self.app.thumbs), 30)
        self.assertEqual(self.app.thumb_done, self.app.thumb_total)

    def test_cache_is_tidied(self):
        pics = h.folder("Killers", ["Alpha", "Bravo"])
        h.write_state(folders=[pics])
        self.app = h.start()
        old = time.time() - 40 * 86400
        unused = os.path.join(cp.CACHE_DIR, "0" * 28 + ".png")
        h.image(unused, h.RED, (8, 8))
        os.utime(unused, (old, old))
        used_key = sorted(self.app.store.used_keys)[0]
        used = os.path.join(cp.CACHE_DIR, used_key + ".png")
        os.utime(used, (old, old))
        cp.tidy_cache(set(self.app.store.used_keys), True)
        self.assertFalse(os.path.exists(unused), "old unused preview not removed")
        self.assertTrue(os.path.exists(used), "a preview in use was removed")
        h.image(unused, h.RED, (8, 8))
        os.utime(unused, (old, old))
        cp.tidy_cache(set(), False)                    # a location could not be read: keep all
        self.assertTrue(os.path.exists(unused))

    def test_style_switched_while_pictures_load(self):
        pics = h.folder("Killers", ["The Trapper"], {"The Trapper": h.RED})
        h.image(os.path.join(pics, "alternates", "01 The Trapper.png"), h.DARK)
        h.write_state(folders=[pics])
        self.app = app = h.start()
        name = h.cid("01 The Trapper.png")
        label = app.alternates[name][0][0]
        for _ in range(10):
            app.styles.pop(name, None)
            app.cancel_thumbs()
            app.thumbs.pop(name, None)
            app.start_thumbs()                         # the picture is being made...
            app.styles[name] = label                   # ...and the style changes meanwhile
            app.wait_thumbs(30)
            colour = h.photo_pixel(app.thumbs[name][0])
            self.assertLess(colour[0], 100, f"the old style is shown: {colour}")

    def test_mouse_moves_do_not_pile_up_pictures(self):
        pics = h.folder("Killers", ["Alpha", "Bravo", "Charlie"])
        h.write_state(folders=[pics])
        self.app = app = h.start()
        before = len(app.grid_refs)
        for _ in range(100):
            for name in app.characters:
                app.set_hover(name)
                app.set_highlight(name)
        self.assertEqual(len(app.grid_refs), before)

    def test_memory_stays_bounded_when_resizing(self):
        pics = h.folder("Killers", ["Alpha", "Bravo"])
        h.write_state(folders=[pics])
        self.app = app = h.start()
        for height in range(640, 900, 2):
            app.geometry(f"1200x{height}")
            app.update()
        self.assertLessEqual(len(app.portrait.sized_images), app.portrait.SIZED_MAX)
        self.assertLess(cp.rounded_img.cache_info().currsize, 80,
                        "a big picture is kept for every window size")


if __name__ == "__main__":
    unittest.main(verbosity=2)
