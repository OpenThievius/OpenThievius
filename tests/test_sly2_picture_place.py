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
#include "widescreen.h"
using sly2::host::PicturePlace;
using sly2::host::display_shape;
using sly2::host::hud_place;
using sly2::host::kWidescreen;
using sly2::host::place_picture;
constexpr bool same(PicturePlace place, int left, int bottom, int right, int top) {
    return place.left == left && place.bottom == bottom && place.right == right && place.top == top;
}
static_assert(same(place_picture(640, 480), 0, 0, 640, 480), "a 4:3 window is filled");
static_assert(same(place_picture(1920, 1080, kWidescreen), 0, 0, 1920, 1080), "widescreen fills a 16:9 display");
static_assert(same(place_picture(1280, 800, kWidescreen), 0, 40, 1280, 760), "and has black above and below on a 16:10 one");
static_assert(sly2::host::picture_wider(kWidescreen) == 4.0f / 3.0f, "a third more is seen across");
static_assert(same(place_picture(1280, 800, display_shape(1280, 800)), 0, 0, 1280, 800), "widescreen takes the display's own shape");
static_assert(same(place_picture(800, 600, display_shape(800, 600)), 0, 0, 800, 600), "a 4:3 display keeps the television's");
static_assert(same(place_picture(3840, 1080, display_shape(3840, 1080)), 640, 0, 3200, 1080), "a display too wide has black at its sides");
constexpr float anchor_of(float first, float second) {
    sly2::host::HudSpread spread;
    spread.add(first);
    spread.add(second);
    return spread.anchor();
}
static_assert(anchor_of(30, 130) == 0.0f, "a movie in the left third keeps to the left side");
static_assert(anchor_of(490, 590) == 640.0f, "one in the right third to the right side");
static_assert(anchor_of(30, 590) == 320.0f, "one spread over the screen stays together in the middle");
static_assert(hud_place(100.0f, 0.0f, 1.25f) == 80.0f, "a piece keeps its distance from the anchor, narrowed");
static_assert(hud_place(640.0f, 640.0f, 1.25f) == 640.0f, "what is at the anchor stays there");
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
