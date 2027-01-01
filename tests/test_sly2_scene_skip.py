# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for skipping a scripted binocucom scene (port/sly2/host/scene_skip.cpp): when Start skips, and when it does not."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HOST = Path(__file__).resolve().parent.parent / "port" / "sly2" / "host"

PROGRAM = r"""
#include <chrono>
#include <cstdio>
#include <cstring>
#include <thread>
#include "scene_skip.h"

constexpr unsigned kStart = 0x800;

static void Wait(int milliseconds) { std::this_thread::sleep_for(std::chrono::milliseconds(milliseconds)); }
static void Tick(int binoculars, unsigned buttons) {
    const int taken = sly2_host_scene_skip_update(binoculars, buttons);
    printf("%d %d\n", taken, sly2_host_scene_skipping());
}

int main(int, char **arguments) {
    const char *scenario = arguments[1];
    if (!strcmp(scenario, "keypad")) {  // the world's count alone is not a scene
        Tick(1, 0);
        Tick(1, kStart);
        Wait(1100);
        Tick(1, kStart);
        return 0;
    }
    sly2_host_scene_binoculars(1);
    if (!strcmp(scenario, "held")) {
        Tick(1, 0);
        Tick(1, kStart);
        Wait(1100);
        Tick(1, kStart);
        Tick(1, 0);  // stays skipped until the binoculars are away
        sly2_host_scene_binoculars(-1);
        Tick(0, 0);
    } else if (!strcmp(scenario, "tapped")) {
        Tick(1, 0);
        Tick(1, kStart);
        Tick(1, 0);
        Wait(1100);
        Tick(1, 0);
    } else if (!strcmp(scenario, "held before")) {
        Tick(1, kStart);
        Wait(1100);
        Tick(1, kStart);
    } else if (!strcmp(scenario, "world left")) {
        Tick(0, 0);
        Tick(1, 0);  // a keypad later: the raise of the world that was left does not count
    }
}
"""


@unittest.skipUnless(shutil.which("clang++"), "needs clang++")
class SceneSkipTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory()
        source = Path(cls.directory.name) / "program.cpp"
        source.write_text(PROGRAM)
        cls.program = Path(cls.directory.name) / "program"
        subprocess.run(["clang++", "-std=c++20", "-I", str(HOST), str(source), str(HOST / "scene_skip.cpp"), "-o", str(cls.program)], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def ticks(self, scenario):
        """(Start is taken from the game, the scene is being skipped) of each tick."""
        output = subprocess.run([str(self.program), scenario], check=True, capture_output=True, text=True).stdout
        return [tuple(map(int, line.split())) for line in output.splitlines()]

    def test_start_held_skips_until_the_binoculars_are_away(self):
        self.assertEqual(self.ticks("held"), [(1, 0), (1, 0), (1, 1), (1, 1), (0, 0)])

    def test_a_tap_does_not_skip(self):
        self.assertEqual(self.ticks("tapped"), [(1, 0)] * 4)

    def test_start_held_from_before_the_scene_does_not_skip(self):
        self.assertEqual(self.ticks("held before"), [(1, 0)] * 2)

    def test_the_keypad_is_not_a_scene(self):
        self.assertEqual(self.ticks("keypad"), [(0, 0)] * 3)

    def test_a_world_left_with_the_binoculars_up_forgets_them(self):
        self.assertEqual(self.ticks("world left"), [(0, 0)] * 2)


if __name__ == "__main__":
    unittest.main()
