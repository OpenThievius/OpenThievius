# SPDX-License-Identifier: AGPL-3.0-or-later
"""The divisions of the game's code and its conversions to integers answer as the console's: the largest number where the host's answer is no
number, the largest integer where a number is too large for one (port/tools/console_float.py)."""
import ctypes
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "port" / "tools"))
import console_float  # noqa: E402

LARGEST = 3.4028234663852886e38
SOURCE = """
float divide(float first, float second) { return first / second; }
float half(float value) { return value / 2.0f; }
double divide_doubles(double first, double second) { return first / second; }
int divide_whole(int first, int second) { return first / second; }
float place_on_segment(float along, float length) { float place = along / length; return place < 0.0f ? 0.0f : place > 1.0f ? 1.0f : place; }
int whole(float value) { return (int)value; }
int whole_of_double(double value) { return (int)value; }
unsigned whole_unsigned(float value) { return (unsigned)value; }
short low_part(float value) { return (short)value; }
short negative_short(long filler) { short value = (short)filler; return value; }
unsigned short unsigned_short(long filler) { unsigned short value = (unsigned short)filler; return value; }
"""


@unittest.skipUnless(shutil.which("clang"), "needs clang")
class ConsoleDivision(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        source, built, library = (Path(folder.name) / name for name in ("unit.c", "unit.o", "unit.so"))
        source.write_text(SOURCE)
        done = console_float.compile_unit(["clang", "-c", "-O0", "-fPIC", str(source), "-o", str(built)], capture_output=True, text=True)
        assert done.returncode == 0, done.stderr
        subprocess.run(["clang", "-shared", str(built), "-o", str(library)], check=True)
        cls.unit = ctypes.CDLL(str(library))
        for name, kind in (("divide", ctypes.c_float), ("half", ctypes.c_float), ("place_on_segment", ctypes.c_float), ("divide_doubles", ctypes.c_double)):
            getattr(cls.unit, name).restype = kind
            getattr(cls.unit, name).argtypes = [kind] * (1 if name == "half" else 2)
        for name, taken, given in (("whole", ctypes.c_float, ctypes.c_int), ("whole_of_double", ctypes.c_double, ctypes.c_int),
                                   ("whole_unsigned", ctypes.c_float, ctypes.c_uint), ("low_part", ctypes.c_float, ctypes.c_short)):
            getattr(cls.unit, name).restype = given
            getattr(cls.unit, name).argtypes = [taken]
        for name in ("negative_short", "unsigned_short"):  # called as functions that give an int, as the game does
            getattr(cls.unit, name).restype = ctypes.c_int
            getattr(cls.unit, name).argtypes = [ctypes.c_long]

    def test_an_ordinary_division_is_unchanged(self):
        self.assertEqual(self.unit.divide(-7.5, 2.5), -3.0)

    def test_a_division_by_a_constant_is_unchanged(self):
        self.assertEqual(self.unit.half(5.0), 2.5)

    def test_a_number_over_zero_is_the_largest_number(self):
        self.assertEqual(self.unit.divide(1.0, 0.0), LARGEST)

    def test_the_largest_number_has_the_sign_of_both_operands(self):
        self.assertEqual([self.unit.divide(-1.0, 0.0), self.unit.divide(-1.0, -0.0)], [-LARGEST, LARGEST])

    def test_zero_over_zero_is_the_largest_number(self):
        self.assertEqual(self.unit.divide(0.0, 0.0), LARGEST)

    def test_a_result_too_large_is_the_largest_number(self):
        self.assertEqual(self.unit.divide(1e30, -1e-30), -LARGEST)

    def test_a_limit_catches_the_place_on_a_segment_without_length(self):
        self.assertEqual(self.unit.place_on_segment(0.0, 0.0), 1.0)

    def test_doubles_keep_the_answer_of_the_host(self):
        self.assertEqual(self.unit.divide_doubles(1.0, 4.0), 0.25)

    def test_whole_numbers_are_unchanged(self):
        self.assertEqual(self.unit.divide_whole(7, 2), 3)

    def test_an_ordinary_conversion_drops_the_fraction(self):
        self.assertEqual([self.unit.whole(7.9), self.unit.whole(-7.9)], [7, -7])

    def test_a_number_too_large_is_the_largest_integer(self):
        self.assertEqual(self.unit.whole(1e30), 0x7FFFFFFF)

    def test_a_number_too_small_is_the_smallest_integer(self):
        self.assertEqual(self.unit.whole(-1e30), -0x80000000)

    def test_a_double_too_large_is_the_largest_integer(self):
        self.assertEqual(self.unit.whole_of_double(1e300), 0x7FFFFFFF)

    def test_a_number_too_large_is_the_largest_unsigned_integer(self):
        self.assertEqual(self.unit.whole_unsigned(1e30), 0xFFFFFFFF)

    def test_a_short_is_the_low_part_of_the_whole_integer(self):
        self.assertEqual(self.unit.low_part(65537.0), 1)

    def test_an_unsigned_short_result_fills_a_whole_integer(self):
        self.assertEqual(self.unit.unsigned_short(0x7123FFFF), 0xFFFF)

    def test_a_negative_short_result_fills_a_whole_integer(self):
        self.assertEqual(self.unit.negative_short(0x7123FFFE), -2)

    def test_a_unit_that_does_not_compile_says_why(self):
        done = console_float.compile_unit(["clang", "-c", "-x", "c", "/dev/null", "-include", "no such file.h", "-o", "/dev/null"],
                                          capture_output=True, text=True)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("no such file.h", done.stderr)


if __name__ == "__main__":
    unittest.main()
