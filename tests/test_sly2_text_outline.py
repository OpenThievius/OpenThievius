# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for the outline of the pause menu's title (port/sly2/host/text_outline.cpp)."""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HOST = Path(__file__).resolve().parent.parent / "port" / "sly2" / "host"
# each argument is a text: its frame's time, its x and its y; the program prints how often it is drawn besides, and the last of those places
DRIVER = r"""
#include <cstdio>
#include "sly2_host_text_outline.h"
int main(int count, char **arguments) {
    for (int index = 1; index < count; ++index) {
        OUTLINETEXT text{};
        text.xx = text.yy = 1, text.height = 48;
        std::sscanf(arguments[index], "%f,%f,%f", &text.time, &text.x, &text.y);
        float places[OUTLINE_PLACES][2];
        const int more = sly2_host_outline_places(&text, places);
        std::printf("%d", more);
        for (int place = 0; place < more; ++place) std::printf(" %g,%g", places[place][0], places[place][1]);
        std::puts("");
    }
}
"""


@unittest.skipUnless(shutil.which("clang++"), "needs clang++")
class TextOutlineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory()
        source, cls.driver = Path(cls.directory.name) / "driver.cpp", Path(cls.directory.name) / "driver"
        source.write_text(DRIVER)
        subprocess.run(["clang++", "-std=c++20", "-I", str(HOST / "include"), str(source), str(HOST / "text_outline.cpp"), "-o", str(cls.driver)], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def drawn(self, *texts):
        return subprocess.run([str(self.driver), *texts], capture_output=True, text=True, check=True).stdout.splitlines()

    def test_two_copies_side_by_side_are_joined(self):
        self.assertEqual(self.drawn("1,0,0", "1,4,0"), ["0", "3 3,0 2,0 1,0"])

    def test_copies_on_a_slant_are_not_joined(self):
        self.assertEqual(self.drawn("1,0,0", "1,4,4"), ["0", "0"])

    def test_a_copy_is_joined_to_its_neighbour_and_not_past_it(self):
        self.assertEqual(self.drawn("1,0,0", "1,0,4", "1,0,8")[2], "3 0,7 0,6 0,5")

    def test_texts_far_apart_are_not_an_outline(self):
        self.assertEqual(self.drawn("1,0,0", "1,0,40"), ["0", "0"])

    def test_the_text_of_the_next_frame_is_not_a_copy(self):
        self.assertEqual(self.drawn("1,0,0", "2,4,0"), ["0", "0"])

    def test_a_text_at_the_same_place_starts_again(self):
        self.assertEqual(self.drawn("1,0,0", "1,4,0", "1,0,0")[2], "0")


if __name__ == "__main__":
    unittest.main()
