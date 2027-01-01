# SPDX-License-Identifier: AGPL-3.0-or-later
"""What counts as a start of the Sly 2 program (port/tools/sly2_start_check.py)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "port" / "tools"))
import sly2_start_check  # noqa: E402

GOOD = "Sly 2: Band of Thieves\nvblanks 480\npresented 3\n"


class StartCheckTest(unittest.TestCase):
    def test_a_run_that_shows_frames_is_a_start(self):
        self.assertEqual(sly2_start_check.problems(0, GOOD), [])

    def test_a_crash_is_not(self):
        self.assertEqual(sly2_start_check.problems(139, GOOD), ["it ended with 139"])

    def test_a_run_that_hangs_is_not(self):
        self.assertEqual(sly2_start_check.problems(None, GOOD), ["it did not end by itself"])

    def test_a_program_that_shows_nothing_is_not(self):
        self.assertEqual(sly2_start_check.problems(0, GOOD.replace("presented 3", "presented 0")), ["no frame was shown"])

    def test_a_program_that_never_reaches_the_game_is_not(self):
        self.assertEqual(sly2_start_check.problems(0, "presented 3\n"), ["the game did not print its name"])


if __name__ == "__main__":
    unittest.main()
