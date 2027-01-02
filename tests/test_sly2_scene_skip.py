# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for skipping a scripted binocucom scene (port/sly2/host/scene_skip.cpp): when the mods are asked, and what follows."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

PORT = Path(__file__).resolve().parent.parent / "port"
HOST = PORT / "sly2" / "host"

PROGRAM = r"""
#include <cstdio>
#include <cstring>
#include <unistd.h>
#include "cutscene.h"
#include "scene_skip.h"

constexpr unsigned kGameStart = 0x800;  // the game's bit; a mod sees OT_START, 0x0008

static sly2::host::CutsceneAnswer SkipOnStart(unsigned kind, unsigned number, unsigned buttons) {
    printf("asked %u %u\n", kind, number);
    return {(buttons & 0x0008) != 0};
}

static void Tick(int binoculars, unsigned buttons) {
    const int taken = sly2_host_scene_skip_update(binoculars, buttons);
    printf("%d %d\n", taken, sly2_host_scene_skipping());
}

int main(int, char **arguments) {
    const char *scenario = arguments[1];
    if (!strcmp(scenario, "port")) {  // the port's own skip: Start held for a second, no mod
        sly2::host::set_port_skips(false, true);
        sly2_host_scene_binoculars(1);
        Tick(1, 0);
        Tick(1, kGameStart);
        usleep(1100000);
        Tick(1, kGameStart);
        return 0;
    }
    if (strcmp(scenario, "no mod")) sly2::host::set_cutscene_judge(SkipOnStart);
    if (!strcmp(scenario, "keypad")) {  // the world's count alone is not a scene
        Tick(1, kGameStart);
        return 0;
    }
    sly2_host_scene_binoculars(1);
    if (!strcmp(scenario, "skipped") || !strcmp(scenario, "no mod")) {
        Tick(1, 0);
        Tick(1, kGameStart);
        Tick(1, 0);  // stays skipped until the binoculars are away
        sly2_host_scene_binoculars(-1);
        Tick(0, 0);
    } else if (!strcmp(scenario, "next")) {
        Tick(1, 0);
        sly2_host_scene_binoculars(-1);
        sly2_host_scene_binoculars(1);
        Tick(1, 0);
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
        subprocess.run(["clang++", "-std=c++20", "-I", str(HOST), "-I", str(PORT / "sdk" / "include"), str(source), str(HOST / "scene_skip.cpp"),
                        str(HOST / "cutscene.cpp"), "-o", str(cls.program)], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def lines(self, scenario):
        """What the judge was asked, and each tick's (Start is taken from the game, the scene is being skipped)."""
        return subprocess.run([str(self.program), scenario], check=True, capture_output=True, text=True).stdout.splitlines()

    def ticks(self, scenario):
        return [line for line in self.lines(scenario) if not line.startswith("asked")]

    def test_a_skipped_scene_stays_skipped_until_the_binoculars_are_away(self):
        self.assertEqual(self.ticks("skipped"), ["1 0", "1 1", "1 1", "0 0"])

    def test_without_a_mod_the_scene_and_start_are_the_games(self):
        self.assertEqual(self.lines("no mod"), ["0 0"] * 4)

    def test_start_held_for_a_second_skips_without_a_mod_when_the_port_skips_scenes(self):
        self.assertEqual(self.ticks("port"), ["1 0", "1 0", "1 1"])

    def test_each_scene_has_another_number(self):
        self.assertEqual([line for line in self.lines("next") if line.startswith("asked")], ["asked 2 1", "asked 2 2"])

    def test_the_keypad_is_not_a_scene(self):
        self.assertEqual(self.lines("keypad"), ["0 0"])

    def test_a_world_left_with_the_binoculars_up_forgets_them(self):
        self.assertEqual(self.lines("world left"), ["0 0"] * 2)


if __name__ == "__main__":
    unittest.main()
