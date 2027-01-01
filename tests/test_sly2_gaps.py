# SPDX-License-Identifier: AGPL-3.0-or-later
"""The list of what a build of Sly 2 leaves out (port/tools/sly2_gaps.py)."""
import contextlib
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "port" / "tools"))
import link_report  # noqa: E402
import sly2_gaps  # noqa: E402
import sly2_host_build  # noqa: E402
import stage_sly2  # noqa: E402


class GapsTest(unittest.TestCase):
    def check(self, found, known):
        with tempfile.TemporaryDirectory() as directory:
            paths = [Path(directory) / name for name in ("found.txt", "known.txt")]
            for path, lines in zip(paths, (found, known)):
                sly2_gaps.write(path, lines)
            with contextlib.redirect_stdout(io.StringIO()):
                return sly2_gaps.check(*paths)

    def test_each_kind_of_gap_has_its_line(self):
        with tempfile.TemporaryDirectory() as directory:
            stubs = Path(directory) / "stubs.c"
            link_report.write_stubs(stubs, {"missing": [{"symbol": "Jump", "category": link_report.FAKEABLE[0]}]}, placeholders=False)
            lines = sly2_gaps.lines_of(["a/A.cpp"], {"b/B.cpp": 2, "c/C.cpp": 0}, {"d/D.cpp": "error"}, stubs.read_text())
        self.assertEqual(lines, ["edits a/A.cpp", "functions b/B.cpp 2", "trap Jump", "unit d/D.cpp"])

    def test_the_known_gaps_pass(self):
        self.assertEqual(self.check(["trap Jump"], ["trap Jump"]), 0)

    def test_a_new_gap_fails(self):
        self.assertEqual(self.check(["trap Jump", "unit d/D.cpp"], ["trap Jump"]), 1)

    def test_a_closed_gap_must_leave_the_list(self):
        self.assertEqual(self.check([], ["trap Jump"]), 1)

    def test_an_edit_that_does_not_match_is_noted(self):
        unit = next(iter(stage_sly2.TYPED_EDITS))
        self.addCleanup(stage_sly2.SKIPPED_EDITS.clear)
        with contextlib.redirect_stderr(io.StringIO()):
            stage_sly2.apply_typed_edits("", unit)
        self.assertIn(unit, stage_sly2.SKIPPED_EDITS)

    @unittest.skipUnless(os.environ.get("OPENTHIEVIUS_TEST_GAME_CODE") == "1", "only where the tests of the game's code must run (CI)")
    def test_nothing_the_tests_of_the_games_code_need_is_missing(self):
        self.assertTrue(sly2_host_build.available())


if __name__ == "__main__":
    unittest.main()
