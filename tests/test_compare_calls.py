# SPDX-License-Identifier: AGPL-3.0-or-later
"""Laying the calls of two runs side by side (port/tools/compare_calls.py)."""

import array
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "port" / "tools"))

import compare_calls  # noqa: E402

ALIKE = ["Step%d" % number for number in range(20)]


class FirstDifference(unittest.TestCase):
    def test_a_detour_of_one_side_is_stepped_over_and_counted(self):
        (one, other), detours = compare_calls.first_difference(["Load", *ALIKE], ["Load", "Root", *ALIKE])
        self.assertEqual(((one, other), dict(detours)), ((21, 22), {("-", "Root"): 1}))

    def test_lists_that_do_not_meet_again_part_there(self):
        place, _ = compare_calls.first_difference([*ALIKE, *["Draw"] * 30], [*ALIKE, *["Stop"] * 30])
        self.assertEqual(place, (20, 20))


class Names(unittest.TestCase):
    def test_argument_types_are_left_out(self):
        self.assertEqual(compare_calls.without_arguments("_Z6PrintfPcS_"), "Printf")

    def test_a_method_keeps_its_class(self):
        self.assertEqual(compare_calls.without_arguments("_ZN4GIFS6PackADEi"), "GIFS::PackAD")

    def test_a_plain_name_is_kept(self):
        self.assertEqual(compare_calls.without_arguments("UpdateSw"), "UpdateSw")


class ReadCalls(unittest.TestCase):
    def test_only_the_game_s_thread_is_read_from_its_start_on(self):
        names = ([0x1000, 0x2000, 0x3000, 0x4000], ["Early", "__cyg_profile_func_enter", "StartupAll", "Load"])
        words = [0x0FFFF000, 0x1000, 0x10002000, 0x2000, 0, 0]  # Early, StartupAll, another thread's Load, Load, the unused end
        with tempfile.TemporaryDirectory() as directory:
            log = Path(directory) / "calls"
            log.write_bytes(array.array("I", words).tobytes())
            self.assertEqual(compare_calls.read_calls(log, names, "StartupAll"), ["StartupAll", "Load"])


if __name__ == "__main__":
    unittest.main()
