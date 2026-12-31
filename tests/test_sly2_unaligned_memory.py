# SPDX-License-Identifier: AGPL-3.0-or-later
"""Test for the flags of the Linux build (link_report.UNALIGNED_MEMORY): a 16-byte value is copied and added at an address that does not suit it."""

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "port" / "tools"))
import link_report  # noqa: E402

PROGRAM = """
typedef float Vector __attribute__((vector_size(16)));
_Alignas(16) char memory[64];
__attribute__((noinline)) void add(Vector *result, const Vector *first, const Vector *second) { *result = *first + *second; }
int main(void)
{
    Vector *place = (Vector *)(memory + 4);
    add(place, place + 1, place + 2);
    return 0;
}
"""


@unittest.skipUnless(link_report.UNALIGNED_MEMORY and shutil.which("clang"), "needs Linux on x86-64 and clang")
class UnalignedMemoryTest(unittest.TestCase):
    def runs(self, level):
        with tempfile.TemporaryDirectory() as directory:
            source, program = Path(directory) / "program.c", Path(directory) / "program"
            source.write_text(PROGRAM)
            subprocess.run(["clang", level, "-w", *link_report.UNALIGNED_MEMORY, str(source), "-o", str(program)], check=True)
            return subprocess.run([str(program)]).returncode

    def test_a_game_unit_reads_any_address(self):
        self.assertEqual(self.runs("-O0"), 0)

    def test_an_optimized_host_unit_reads_any_address(self):
        self.assertEqual(self.runs("-O2"), 0)


if __name__ == "__main__":
    unittest.main()
