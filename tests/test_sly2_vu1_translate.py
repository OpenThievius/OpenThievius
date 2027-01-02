# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for the translated VU1 programs (port/tools/vu1_programs.py, vu1_translate.cpp), with a program written here: they do what the interpreter does."""

import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOST = ROOT / "port" / "sly2" / "host"
SOURCE = Path(os.environ.get("OPENTHIEVIUS_SOURCE_SLY2", ROOT.parent / "sly2-decomp"))
sys.path.insert(0, str(ROOT / "port" / "tools"))
import vu1_programs  # noqa: E402

NOP, UPPER_NOP, END = 0x8000033C, 0x2FF, 0x40000000


def lower(operation, target=0, source=0, immediate=0, mask=0):
    return operation << 25 | mask << 21 | target << 16 | source << 11 | (immediate & 0x7FF)


def program():
    """Doubles the vectors of a count in a subroutine that also divides, keeps the address to go on at in the memory and ends; started at 1 it jumps
    there and stores Q and the flags."""
    add = 0xF << 21 | 1 << 16 | 1 << 11 | 2 << 6 | 0x28              # vf2 = vf1 + vf1
    add_q = 0xF << 21 | 2 << 11 | 3 << 6 | 0x20                      # vf3 = vf2 + Q
    divide = 0x80000000 | 3 << 21 | 1 << 16 | 0x3BC                  # Q = vf0.w / vf1.x
    code = [
        (lower(0x20, immediate=3), UPPER_NOP),                       # 0: to 4
        (lower(0x04, 5, 0, 40, 8), UPPER_NOP),                       # 1: the address kept (also behind the branch)
        (lower(0x24, 0, 5), UPPER_NOP),                              # 2: jump there
        (NOP, UPPER_NOP),
        (lower(0x04, 1, 0, 0, 8), UPPER_NOP),                        # 4: the count, from quadword 0
        (lower(0x08, 2, 0, 1), UPPER_NOP),                           # 5: vi2 = 1
        (lower(0x21, 15, 0, 9), UPPER_NOP),                          # 6: call 16
        (lower(0x00, 1, 2, 0, 15), UPPER_NOP),                       # 7: vf1 from vi2, in the slot behind the call
        (lower(0x09, 1, 1, 1), UPPER_NOP),                           # 8: one less
        (NOP, UPPER_NOP),
        (lower(0x29, 1, 0, -5), UPPER_NOP),                          # 10: again from 6
        (lower(0x08, 2, 2, 1), UPPER_NOP),
        (lower(0x08, 6, 0, 22), UPPER_NOP),                          # 12: the address to go on at
        (lower(0x05, 6, 0, 40, 8), UPPER_NOP),
        (NOP, UPPER_NOP | END),                                      # 14
        (NOP, UPPER_NOP),
        (divide, UPPER_NOP),                                         # 16: the subroutine
        (NOP, add),
        (NOP, add_q),                                                # reads vf2 (waits for it) and the Q there is by then
        (lower(0x01, 2, 3, 20, 15), UPPER_NOP),                      # 19: vf3 to vi2 + 20
        (lower(0x24, 0, 15), UPPER_NOP),
        (NOP, UPPER_NOP),
        (0x800003BF, UPPER_NOP),                                     # 22: WAITQ
        (NOP, add_q),
        (lower(0x1A, 7, 1, 0), UPPER_NOP),                           # the flags of what came before
        (lower(0x01, 0, 3, 41, 15), UPPER_NOP),
        (lower(0x05, 7, 0, 42, 15), UPPER_NOP | END),
        (NOP, UPPER_NOP),
    ]
    code += [(NOP, UPPER_NOP)] * (258 - len(code))                   # longer than one upload
    return b"".join(struct.pack("<II", *words) for words in code)


def mark_program():
    """Moves the integer 0xFFFF9000 through the float unit, times one and plus zero: MULAw, MADDx and then MULw, ADDx."""
    every, one_w, zero_x = 0xF << 21, 0 << 16, 0 << 16
    code = [
        (lower(0x09, 1, 0, 0) | 0xE << 21, UPPER_NOP),               # vi1 = -0x7000
        (NOP, UPPER_NOP),
        (0x80000000 | every | 1 << 16 | 1 << 11 | 0x3FD, UPPER_NOP),  # vf1 = vi1, its sign extended
        (NOP, every | one_w | 1 << 11 | 0x1BF),                      # ACC = vf1 * vf0.w
        (NOP, every | zero_x | 1 << 11 | 2 << 6 | 0x08),             # vf2 = ACC + vf1 * vf0.x
        (NOP, every | one_w | 1 << 11 | 3 << 6 | 0x1B),              # vf3 = vf1 * vf0.w
        (NOP, every | zero_x | 3 << 11 | 3 << 6 | 0x00),             # vf3 = vf3 + vf0.x
        (lower(0x01, 0, 2, 20, 15), UPPER_NOP),
        (lower(0x01, 0, 3, 21, 15), UPPER_NOP | END),
        (NOP, UPPER_NOP),
    ]
    return b"".join(struct.pack("<II", *words) for words in code)


EDGES = (0, 0x80000000, 1, 0x807FFFFF, 0x00800000, 0x80800001, 0x1F800000, 0x9F900000, 0x3F800000, 0xBFC00000, 0x4B7FFFFF, 0xCF000000, 0x5F800000, 0x7F7FFFFF,
         0xFF7FFFFF, 0x7F800000, 0xFFFF9000, 0x7FC00000)


def edge_program(reads_flags=False):
    """Every arithmetic operation, and the conversions to whole numbers, on two vectors from the memory: 2 and 3 come from vi1 and vi2, and the
    results go to 100 and on. With `reads_flags` the flags of each operation go to 200 and on; without, nothing reads them."""
    every = 0xF << 21
    special = lambda number: (number & 0x7C) << 4 | 0x3C | number & 3  # noqa: E731
    operations = [every | 2 << 16 | 1 << 11 | 3 << 6 | code for code in (*range(0x00, 0x10), *range(0x18, 0x1C), 0x28, 0x29, 0x2A, 0x2C, 0x2D)]
    operations.append(0xE << 21 | 2 << 16 | 1 << 11 | 3 << 6 | 0x2E)
    code = [(lower(0x00, 1, 1, 0, 15), UPPER_NOP), (lower(0x00, 2, 2, 0, 15), UPPER_NOP), (lower(0x00, 4, 3, 0, 15), UPPER_NOP)]
    if reads_flags:
        code.append((lower(0x09, 8, 0, 1), UPPER_NOP))                    # vi8 = 0xFFFF
    for number, operation in enumerate(operations):
        code += [(NOP, every | 0 << 16 | 4 << 11 | special(0x03)),        # ACC = vf4 + vf0.w
                 (NOP, operation), (lower(0x01, 0, 3, 100 + number, 15), UPPER_NOP)]
        if reads_flags:
            code += [(NOP, UPPER_NOP)] * 4 + [(lower(0x1A, 7, 8), UPPER_NOP), (lower(0x05, 7, 0, 200 + number, 15), UPPER_NOP)]
    for number in range(4):
        code += [(NOP, every | 3 << 16 | 1 << 11 | special(0x14 + number)), (lower(0x01, 0, 3, 140 + number, 15), UPPER_NOP)]
    code += [(NOP, UPPER_NOP | END), (NOP, UPPER_NOP)]
    code += [(NOP, UPPER_NOP)] * (300 - len(code))
    return b"".join(struct.pack("<II", *words) for words in code)


def timing_program(leaves=True):
    """What shows late: the clip, MAC and status flags, each read one to six cycles after they change, and an integer register that a branch compares right
    after it changes, or later. The last flags are still on their way when it ends or, if it `leaves`, jumps to an address that only the interpreter knows."""
    every = 0xF << 21
    clip = 0xE << 21 | 2 << 16 | 1 << 11 | 0x1FF                          # CLIP vf1 by vf2.w
    add, take = every | 2 << 16 | 1 << 11 | 3 << 6 | 0x28, every | 3 << 6 | 0x2C  # vf3 = vf1 + vf2, and vf0 - vf0: zeros
    code = [(lower(0x00, 1, 1, 0, 15), UPPER_NOP), (lower(0x00, 2, 2, 0, 15), UPPER_NOP), (lower(0x09, 8, 0, 1), UPPER_NOP)] + [(NOP, UPPER_NOP)] * 4
    place = 100

    def keep(read):
        nonlocal place
        code.extend([(read, UPPER_NOP)] + [(NOP, UPPER_NOP)] * 4 + [(lower(0x05, 7, 0, place, 15), UPPER_NOP)])
        place += 1

    for wait in range(6):
        for changes, read in (((clip, clip), lower(0x1C, 7)), ((add, take), lower(0x1A, 7, 8)), ((add, take), lower(0x16, 7, 0, 0xF))):
            code.extend([(NOP, change) for change in changes] + [(NOP, UPPER_NOP)] * wait)
            keep(read)
    for wait in range(3):
        code.extend([(lower(0x08, 9, 0, 1), UPPER_NOP)] + [(NOP, UPPER_NOP)] * 4 + [(lower(0x08, 9, 9, 1), UPPER_NOP)] + [(NOP, UPPER_NOP)] * wait)
        code.extend([(lower(0x08, 10, 0, 1), UPPER_NOP)] if wait == 2 else [])
        code.extend([(lower(0x28, 9, 11, 2), UPPER_NOP), (NOP, UPPER_NOP), (lower(0x08, 7, 0, 5 + wait), UPPER_NOP)])   # vi11 is 1: skips the next
        keep(NOP)
    settled = [(NOP, take)] + [(NOP, UPPER_NOP)] * 4
    for between in range(3):                                              # the read waits for vi8, which shows when the flags do
        code.extend(settled + [(lower(0x04, 8, 0, 91, 8), add)] + [(NOP, UPPER_NOP)] * between)
        keep(lower(0x1A, 7, 8))
    for between in range(6):                                              # a wait for Q before the read
        code.extend(settled + [(0x80000000 | 3 << 21 | 3 << 23 | 0x3BC, UPPER_NOP)] + [(NOP, UPPER_NOP)] * between + [(NOP, add), (0x800003BF, UPPER_NOP)])
        keep(lower(0x1A, 7, 8))
    if not leaves:
        code += [(NOP, take), (NOP, 0xE << 21 | 0x1FF)] + [(NOP, UPPER_NOP)] * 4 + [(NOP, add | END), (NOP, clip), (NOP, UPPER_NOP)]  # CLIP vf0 by vf0.w
        return b"".join(struct.pack("<II", *words) for words in code), 0
    code += [(lower(0x04, 12, 0, 90, 8), add)] + [(NOP, UPPER_NOP)] * 4 + [(NOP, clip), (lower(0x24, 0, 12), take), (NOP, clip)]
    target = len(code) + 3
    code += [(NOP, UPPER_NOP | END), (NOP, UPPER_NOP), (NOP, UPPER_NOP)]
    for read in (lower(0x1C, 7), lower(0x1A, 7, 8), lower(0x1C, 7)):
        code.extend([(read, UPPER_NOP), (lower(0x05, 7, 0, place, 15), UPPER_NOP)])
        place += 1
    code += [(NOP, UPPER_NOP | END), (NOP, UPPER_NOP)]
    return b"".join(struct.pack("<II", *words) for words in code), target


EDGE_DRIVER = r"""
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include "vu1_native.h"
using namespace sly2::host;
int main(int argument_count, char **arguments) {
    if (!strcmp(arguments[2], "native")) use_translated_vu1_programs();
    static Vu1 vu;
    FILE *file = fopen(arguments[1], "rb");
    if (argument_count < 3 || file == nullptr) return 1;
    fread(vu.program, 1, sizeof vu.program, file);
    fclose(file);
    static const uint32_t edges[] = {EDGES};
    constexpr uint32_t kCount = sizeof edges / sizeof edges[0];
    for (uint32_t index = 0; index < kCount; index++) for (uint32_t lane = 0; lane < 4; lane++) vu.data[index][lane] = edges[(index + lane * 5) % kCount];
    for (uint32_t one = 0; one < kCount; one++) for (uint32_t two = 0; two < kCount; two++) {
        vu.vi[1] = one, vu.vi[2] = two, vu.vi[3] = (one + two) % kCount, vu.vi[11] = 1;
        vu.data[90][0] = argument_count > 3 ? atoi(arguments[3]) : 0, vu.data[91][0] = 0xFFFF;
        printf("%u %u %d:", one, two, vu.run(0));
        for (uint32_t first : {100, 200}) for (uint32_t index = first; index < first + 44; index++) for (uint32_t word : vu.data[index]) printf(" %x", word);
        printf(" %x %x %x\n", vu.mac, vu.status & 0xF, vu.clip);
    }
    fprintf(stderr, "%d", vu.native != nullptr);
}
""".replace("EDGES", ", ".join("%#x" % edge for edge in EDGES))

DRIVER = r"""
#include <cstdio>
#include <cstring>
#include "vu1_native.h"
using namespace sly2::host;
int main(int argument_count, char **arguments) {
    if (!strcmp(arguments[2], "native")) use_translated_vu1_programs();
    Vu1 vu;
    FILE *file = fopen(arguments[1], "rb");
    if (argument_count < 3 || file == nullptr) return 1;
    size_t size = fread(vu.program, 1, sizeof vu.program, file);
    fclose(file);
    for (int index = 1; index < 12; index++) for (int lane = 0; lane < 4; lane++) { float value = index * 1.5f - lane; memcpy(&vu.data[index][lane], &value, 4); }
    vu.data[0][0] = 7;
    for (uint32_t start : {0u, 8u, 0u, 8u, 32u}) {  // 32 is not among the starts the translator is given
        printf("%d", vu.run(start));
        // the status without its sticky bits: no program here reads them, and a translated one then does not keep them
        printf(" %x %x %x %x %x", vu.mac, vu.status & 0x3F, vu.clip, vu.pc, vu.vi[7]);
        for (const auto &quadword : vu.data) for (uint32_t word : quadword) if (word != 0) printf(" %x", word);
        printf("\n");
    }
    fprintf(stderr, "%d", size != 0 && vu.native != nullptr);
}
"""


@unittest.skipUnless((SOURCE / "src" / "vu").is_dir() and shutil.which("clang++"), "needs a sly2-decomp checkout with src/vu and clang++")
class SourceProgramsTest(unittest.TestCase):
    def test_every_program_of_the_source_is_translated(self):
        with tempfile.TemporaryDirectory() as directory:
            vu1_programs.write_translation(SOURCE, directory)
            text = (Path(directory) / "vu1_translated.cpp").read_text()
        self.assertEqual(len(set(re.findall(r"\bProgram\d+\b", text))), len(vu1_programs.STARTS))


@unittest.skipUnless(shutil.which("clang++"), "needs clang++")
class TranslatedProgramTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory()
        cls.build = Path(cls.directory.name)
        vu1_programs.translate([program(), edge_program(), edge_program(reads_flags=True), timing_program()[0],
                                 timing_program(leaves=False)[0]], [(0, 1), (0,), (0,), (0,), (0,)], cls.build / "vu1_translated.cpp")
        for name, text in (("driver", DRIVER), ("edge_driver", EDGE_DRIVER)):
            (cls.build / (name + ".cpp")).write_text(text)
            subprocess.run(["clang++", "-std=c++20", "-O1", "-w", "-ffp-contract=off", "-I", str(HOST), str(cls.build / (name + ".cpp")), str(cls.build / "vu1_translated.cpp"),
                            str(HOST / "vu1.cpp"), "-o", str(cls.build / name)], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def run_driver(self, how):
        done = subprocess.run([str(self.build / "driver"), str(self.build / "vu1_program_0.bin"), how], capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done

    def test_it_leaves_what_the_interpreter_leaves(self):
        interpreted = self.run_driver("interpreted")
        self.assertTrue(interpreted.stdout.startswith("1 "))
        self.assertEqual(self.run_driver("native").stdout, interpreted.stdout)

    def test_an_integer_that_looks_like_a_huge_number_passes_the_float_unit(self):
        path = self.build / "mark.bin"
        path.write_bytes(mark_program())
        done = subprocess.run([str(self.build / "driver"), str(path), "interpreted"], capture_output=True, text=True, timeout=60)
        self.assertEqual(done.stdout.splitlines()[0].split().count("ffff9000"), 8)

    def test_numbers_at_the_limits_come_out_as_the_interpreter_has_them(self):
        ways = [subprocess.run([str(self.build / "edge_driver"), str(self.build / "vu1_program_1.bin"), how], capture_output=True, text=True, timeout=60)
                for how in ("interpreted", "native")]
        self.assertEqual([way.stderr for way in ways], ["0", "1"])
        self.assertEqual(ways[1].stdout.splitlines(), ways[0].stdout.splitlines())

    def test_flags_at_the_limits_come_out_as_the_interpreter_has_them(self):
        ways = [subprocess.run([str(self.build / "edge_driver"), str(self.build / "vu1_program_2.bin"), how], capture_output=True, text=True, timeout=60)
                for how in ("interpreted", "native")]
        self.assertEqual([way.stderr for way in ways], ["0", "1"])
        flags = {word for line in ways[0].stdout.splitlines() for word in line.split()[2 + 44 * 4 + 1:]}
        self.assertGreater(len(flags), 100)  # the vectors bring about many of them
        self.assertEqual(ways[1].stdout.splitlines(), ways[0].stdout.splitlines())

    def test_what_shows_late_does_so_as_in_the_interpreter(self):
        for number, leaves in ((3, True), (4, False)):
            with self.subTest(leaves=leaves):
                self.check_timing(number, timing_program(leaves)[1])

    def check_timing(self, number, target):
        ways = [subprocess.run([str(self.build / "edge_driver"), str(self.build / f"vu1_program_{number}.bin"), how, str(target)], capture_output=True, text=True, timeout=60)
                for how in ("interpreted", "native")]
        self.assertEqual([way.stderr for way in ways], ["0", "1"])
        kept = [line.split()[3:3 + 4 * 24:4] for line in ways[0].stdout.splitlines()]
        for first in range(3):  # early and late reads differ
            self.assertTrue(any(len(set(row[first:18:3])) > 1 for row in kept))
        self.assertTrue(all(row[18:21] == [row[17], "6", "7"] for row in kept))  # only the branch right behind the change sees the old number
        self.assertEqual(ways[1].stdout.splitlines(), ways[0].stdout.splitlines())

    def test_flags_are_left_out_only_where_nothing_reads_them(self):
        translated = (self.build / "vu1_translated.cpp").read_text()
        self.assertIn("1", translated.split("kFlagsRead0[] = {")[1].split("}")[0].split(","))
        edges = translated.split("kFlagsRead1[] = {")[1].split("}")[0].split(",")
        self.assertEqual(edges.count("1"), 1)  # of the last operation, which the next program may read

    def test_the_program_in_the_memory_is_recognized(self):
        self.assertEqual((self.run_driver("interpreted").stderr, self.run_driver("native").stderr), ("0", "1"))

    def test_the_jump_to_the_kept_address_is_foreseen(self):
        translated = (self.build / "vu1_translated.cpp").read_text()
        self.assertIn("switch (taken) { case 176: goto", translated)


if __name__ == "__main__":
    unittest.main()
