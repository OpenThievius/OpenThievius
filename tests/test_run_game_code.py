# SPDX-License-Identifier: AGPL-3.0-or-later
"""How the runner of the tests of Sly 2's code reads their results (tests/run_game_code.py)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_game_code  # noqa: E402

OUTPUT = """ERROR: setUpClass (test_a.First)
FAIL: test_b (test_a.Second.test_b)
FAIL: test_c (test_a.Second.test_c) (scenario='x')
"""


class RunGameCodeTest(unittest.TestCase):
    def test_failures_are_named(self):
        self.assertEqual(run_game_code.failures_of("test_a.py", 1, OUTPUT), {"test_a.First", "test_a.Second.test_b", "test_a.Second.test_c"})

    def test_a_module_that_dies_is_named_itself(self):
        self.assertEqual(run_game_code.failures_of("test_a.py", 139, ""), {"test_a"})

    def test_known_failures_are_accepted(self):
        self.assertEqual(run_game_code.verdict({"a"}, {"a"}), [])

    def test_a_new_failure_is_not(self):
        self.assertEqual(len(run_game_code.verdict({"a", "b"}, {"a"})), 1)

    def test_a_test_that_passes_again_must_leave_the_list(self):
        self.assertEqual(len(run_game_code.verdict(set(), {"a"})), 1)


if __name__ == "__main__":
    unittest.main()
