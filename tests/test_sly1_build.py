# SPDX-License-Identifier: AGPL-3.0-or-later
"""The tools that build, start and sweep the native Sly 1 (port/tools/*sly1*.py), without its source, a compiler or a disc."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "port" / "tools"))
import level_sweep_sly1  # noqa: E402
import prepare_sly1  # noqa: E402
import prepare_sly2  # noqa: E402
import sly1_console_floats as console_floats  # noqa: E402
import sly1_start_check  # noqa: E402
import sly2_edit_blocks  # noqa: E402

FINDING = """==7==ERROR: AddressSanitizer: heap-buffer-overflow on address 0x1
    #0 0x10 in %s(Thing*) thing.cpp:%d
    #1 0x20 in Caller() caller.cpp:5
"""


class ConsoleFloats(unittest.TestCase):
    def test_a_division_goes_through_the_consoles(self):
        code = console_floats.console_floats("  %3 = fdiv contract float %1, %2\n")
        self.assertIn("%3 = call float @sly1.divide(float %1, float %2)", code)

    def test_a_double_division_is_left_alone(self):
        self.assertEqual(console_floats.console_floats("  %3 = fdiv double %1, %2\n"), "  %3 = fdiv double %1, %2\n")

    def test_a_conversion_to_an_integer_saturates(self):
        self.assertIn("%2 = call i32 @llvm.fptosi.sat.i32.f32(float %1)", console_floats.console_floats("  %2 = fptosi float %1 to i32\n"))

    def test_an_access_needs_no_address_that_is_a_multiple_of_16(self):
        self.assertEqual(console_floats.unaligned_quadwords("  %2 = load <4 x i32>, ptr %1, align 16"), "  %2 = load <4 x i32>, ptr %1, align 1")

    def test_a_variable_keeps_its_alignment(self):
        for line in ("  %1 = alloca [64 x i8], align 16", "@g_matrix = global [16 x float] zeroinitializer, align 16"):
            self.assertEqual(console_floats.unaligned_quadwords(line), line)


class Prepare(unittest.TestCase):
    def test_the_port_names_a_full_revision(self):
        self.assertRegex(prepare_sly2.project("sly1")["port_revision"], r"^[0-9a-f]{40}$")

    def test_the_environment_names_another_source(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(os.environ, {prepare_sly1.SOURCE_ENVIRONMENT: folder}):
            self.assertEqual(prepare_sly1.source_for(Path("/nowhere")), Path(folder).resolve())


class Edits(unittest.TestCase):
    def test_every_edit_file_has_blocks(self):
        files = sorted((ROOT / "port" / "sly1" / "edits").glob("*.edit"))
        self.assertTrue(files)
        for path in files:
            with self.subTest(path.name):
                self.assertTrue(sly2_edit_blocks.parse(path.read_text()))


class StartCheck(unittest.TestCase):
    def test_asking_for_a_disc_is_a_start(self):
        self.assertEqual(sly1_start_check.problems(2, "no disc image: name one with --disc\n"), [])

    def test_a_crash_on_the_way_out_is_not(self):
        self.assertEqual(sly1_start_check.problems(-6, "no disc image\n"), ["it ended with -6"])

    def test_a_program_that_does_not_load_is_not(self):
        self.assertEqual(sly1_start_check.problems(2, "symbol not found\n"), ["it did not say that it needs a disc"])


class LevelSweep(unittest.TestCase):
    def test_a_finding_is_told_once_with_its_place(self):
        self.assertEqual(level_sweep_sly1.findings(FINDING % ("Draw", 9) * 2), ["heap-buffer-overflow at thing.cpp:9 < caller.cpp:5 (2 times)"])

    def test_what_the_original_reads_too_is_not_told(self):
        self.assertEqual(level_sweep_sly1.findings(FINDING % ("DrawParticleSystem", 9)), [])

    def frozen_since(self, pictures):
        with tempfile.TemporaryDirectory() as name:
            for second, picture in enumerate(pictures, 1):
                (Path(name) / ("%04d.ppm" % second)).write_bytes(picture)
            return level_sweep_sly1.frozen_since(Path(name))

    def test_a_picture_that_stands_still_to_the_end_is_a_hang(self):
        self.assertEqual(self.frozen_since([b"a", b"b"] + [b"c"] * level_sweep_sly1.FROZEN_SECONDS), 3)

    def test_a_picture_that_stands_still_and_moves_again_is_no_hang(self):
        self.assertIsNone(self.frozen_since([b"a"] * level_sweep_sly1.FROZEN_SECONDS + [b"b"]))

    def test_no_picture_is_no_hang(self):
        self.assertIsNone(self.frozen_since([]))

    def test_a_level_is_played_the_same_way_each_time(self):
        with tempfile.TemporaryDirectory() as folder:
            first, second = Path(folder) / "first", Path(folder) / "second"
            level_sweep_sly1.write_play(first, 20, "1.1")
            level_sweep_sly1.write_play(second, 20, "1.1")
            self.assertEqual(first.read_text(), second.read_text())


if __name__ == "__main__":
    unittest.main()
