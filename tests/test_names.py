"""The file-name format: "01 The Trapper.png" is shown as "The Trapper"."""
import unittest

import helpers  # noqa: F401  (sets up the temporary folders first)
from helpers import cp


class NamingFormat(unittest.TestCase):
    def test_valid_names(self):
        for name in ("01 The Trapper.png", "02 The Spirit.jpg", "10 - Dash Name.png",
                     "99 Someone.webp", "3 One Digit.png", "001 Zeros.png", "0 Zero.png",
                     "10000 The Highest.png", "7_Underscore.png", "7-Dash.png", "7.Dot.png", "07 A Very Long Character Name Indeed Wow.png"):
            self.assertTrue(cp.valid_name(name), name)

    def test_names_that_are_skipped(self):
        for name in ("Plain.png", "12th Man.png", "12Name.png", "Trapper 01.png", "7.png",
                     "7 .png", "10001 Too High.png", "99999999999999999999 Too High.png"):
            self.assertFalse(cp.valid_name(name), name)

    def test_display_names(self):
        self.assertEqual(cp.display_name("01 The Trapper.png"), "The Trapper")
        self.assertEqual(cp.display_name("10 - Dash Name.png"), "Dash Name")
        self.assertEqual(cp.display_name("03 The Singularity Of Everything.png"),
                         "The Singularity Of Everything")

    def test_numbers_sort_by_value_and_keep_their_zeros(self):
        images = cp.images
        self.assertEqual(sorted(["10 B.png", "2 A.png", "001 C.png"], key=images.sort_key),
                         ["001 C.png", "2 A.png", "10 B.png"])
        self.assertEqual(images.file_digits("001 C.png"), "001")
        self.assertEqual(images.file_number("001 C.png"), 1)

    def test_alternates_match_the_number_by_value(self):
        found = cp.images.parse_alternates(["1 The Trapper.png", "2 St. John.png"],
                                           [("01_The Trapper!Krampus.png", "a"), ("02 St. John.png", "b"),
                                            ("11 The Trapper.png", "c")])
        self.assertEqual({k: [a[0] for a in v] for k, v in found.items()},
                         {"1 The Trapper.png": ["Krampus"], "2 St. John.png": ["Alternate 1"]})


if __name__ == "__main__":
    unittest.main(verbosity=2)
