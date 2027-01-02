# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for the place of the game's picture in a window and the size it is drawn at (port/sly2/host/picture_place.h)."""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HOST = Path(__file__).resolve().parent.parent / "port" / "sly2" / "host"
CHECKS = r"""
#include "picture_place.h"
using sly2::host::PicturePlace;
using sly2::host::kWidescreen;
using sly2::host::place_picture;
constexpr bool same(PicturePlace place, int left, int bottom, int right, int top) {
    return place.left == left && place.bottom == bottom && place.right == right && place.top == top;
}
static_assert(same(place_picture(640, 480), 0, 0, 640, 480), "a 4:3 window is filled");
static_assert(same(place_picture(1920, 1080, kWidescreen), 0, 0, 1920, 1080), "widescreen fills a 16:9 display");
static_assert(same(place_picture(1280, 800, kWidescreen), 0, 40, 1280, 760), "and has black above and below on a 16:10 one");
static_assert(sly2::host::picture_wider(kWidescreen) == 4.0f / 3.0f, "a third more is seen across");
static_assert(same(place_picture(1280, 800), 107, 0, 1173, 800), "a wide display has black beside the picture");
static_assert(same(place_picture(1920, 1080), 240, 0, 1680, 1080), "a wider one has more");
static_assert(same(place_picture(600, 800), 0, 175, 600, 625), "a tall window has black above and below");
using sly2::host::PictureScale;
constexpr PictureScale scale_of(int width, int height) { return sly2::host::covering_scale(place_picture(width, height)); }
static_assert(scale_of(512, 384) == PictureScale{1, 2}, "a scale that fits exactly is not passed");
static_assert(scale_of(1280, 800) == PictureScale{3, 4}, "a Steam Deck's display is covered");
static_assert(scale_of(3840, 2160) == PictureScale{6, 10}, "a display of 2160 lines is covered");
static_assert(scale_of(7680, 4320) == PictureScale{10, 10}, "a larger one is not: it stops there");
static_assert(scale_of(0, 0) == PictureScale{1, 1}, "a window put away has the least");
"""


@unittest.skipUnless(shutil.which("clang++"), "needs clang++")
class PicturePlaceTest(unittest.TestCase):
    def test_the_picture_keeps_its_shape_in_the_middle_of_any_window(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "checks.cpp"
            source.write_text(CHECKS)
            done = subprocess.run(["clang++", "-std=c++20", "-fsyntax-only", "-I", str(HOST), str(source)], capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr)


if __name__ == "__main__":
    unittest.main()
