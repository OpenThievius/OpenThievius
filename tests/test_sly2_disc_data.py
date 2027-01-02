# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for the globals filled from the player's disc (port/tools/disc_data.py, port/sly2/host/disc_data.cpp), on an image made here."""

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOST = ROOT / "port" / "sly2" / "host"
sys.path.insert(0, str(ROOT / "port" / "tools"))

import disc_data  # noqa: E402

ADDRESSES = {"g_speed": 0x100000, "g_name": 0x100008, "g_table": 0x100010, "g_object": 0x100020, "g_count": 0x100030, "g_cleared": 0x100040, "D_002A2900": 0x2A2900,
             "RO_00259DF0": 0x259DF0, "RO_0025A000": 0x25A000, "RO_00262320": 0x262320}
DECLARATIONS = """
extern "C" const float g_speed; // extern void *g_speed;
extern char g_name[];
extern int g_table[4];
extern struct SO *g_object;
extern int g_count;
extern float g_cleared;
extern char D_002A2900[];
"""
STAND_INS = "".join("unsigned char %s[0x%X] __attribute__((aligned(16)));\n" % (name, 0x400 if name == "D_002A2900" else 0x40) for name in ADDRESSES)

PROGRAM = r"""
#include <cstdio>
#include <cstring>
#include "disc_data.h"
extern "C" {
extern unsigned char g_speed[], g_name[], g_table[], g_object[], g_count[], g_cleared[], D_002A2900[], RO_00259DF0[], RO_0025A000[], RO_00262320[];
int sly2_host_cd_find_file(const char *, uint32_t *, uint32_t *) { return 0; }
int sly2_host_cd_read_sectors(uint32_t, uint32_t, void *) { return 0; }
}
static uint8_t g_image[0x200];
static void Word(uint32_t offset, uint32_t value) { memcpy(g_image + offset, &value, 4); }
int main() {
    memcpy(g_image, "\x7F" "ELF\1\1", 6);
    Word(28, 52);           // the program headers
    g_image[44] = 1;
    Word(52, 1); Word(56, 0x100); Word(60, 0x100000); Word(68, 0x40); Word(72, 0x100);
    const float speed = 2.5f;
    memcpy(g_image + 0x100, &speed, 4);
    memcpy(g_image + 0x108, "sly", 4);
    Word(0x110, 0x100020);  // an address: the table is not copied
    Word(0x120, 0x100020);
    Word(0x130, 12);
    memset(g_cleared, 1, 4);
    printf("copied %d\n", sly2_host_copy_disc_data(sly2_host_disc_data, g_image, sizeof g_image));
    float read_speed; int count, table, object;
    memcpy(&read_speed, g_speed, 4); memcpy(&count, g_count, 4); memcpy(&table, g_table, 4); memcpy(&object, g_object, 4);
    printf("%g %s %d table %d object %d cleared %d\n", read_speed, (char *)g_name, count, table, object, g_cleared[0]);
    printf("programs %lx %lx\n", (long)(RO_0025A000 - RO_00259DF0), (long)(RO_00262320 - RO_00259DF0));
    printf("not an executable %d\n", sly2_host_copy_disc_data(sly2_host_disc_data, g_image + 1, 0x100));
}
"""

# Startup code made here that stores 8 colours' bytes: byte N is N * 3, in an order that is not the table's
CODE_PROGRAM = r"""
#include <cstdio>
#include <cstring>
#include <vector>
#include "disc_data.h"
extern "C" {
const Sly2DiscDatum sly2_host_disc_data[] = {{0, 0, 0, 0, 0, 0}};
int sly2_host_cd_find_file(const char *, uint32_t *, uint32_t *) { return 0; }
int sly2_host_cd_read_sectors(uint32_t, uint32_t, void *) { return 0; }
}
static uint8_t g_image[0x400], g_colours[32];
static void Word(uint32_t offset, uint32_t value) { memcpy(g_image + offset, &value, 4); }
static uint32_t Code(uint32_t operation, uint32_t source, uint32_t target, uint32_t immediate) {
    return operation << 26 | source << 21 | target << 16 | (immediate & 0xFFFF);
}
static void Try(const char *name, const std::vector<uint32_t> &code) {
    memset(g_image, 0, sizeof g_image);
    memset(g_colours, 0xEE, sizeof g_colours);
    memcpy(g_image, "\x7F" "ELF\1\1", 6);
    Word(28, 52);
    g_image[44] = 1;
    Word(52, 1); Word(56, 0x100); Word(60, 0x100000); Word(68, 0x300); Word(72, 0x300);
    for (size_t index = 0; index < code.size(); ++index) Word(0x100 + 4 * index, code[index]);
    const Sly2DiscDatum table[] = {{g_colours, 0x2A8010, 32, 0, 0x100000, (uint32_t)(4 * code.size())}, {0, 0, 0, 0, 0, 0}};
    const int copied = sly2_host_copy_disc_data(table, g_image, sizeof g_image);
    int right = 0, untouched = 0;
    for (int index = 0; index < 32; ++index) right += g_colours[index] == index * 3, untouched += g_colours[index] == 0xEE;
    printf("%s: copied %d, right %d, untouched %d\n", name, copied, right, untouched);
}
int main() {
    std::vector<uint32_t> code = {Code(15, 0, 2, 0x2B), Code(9, 2, 2, -0x7FF0)};  // lui, addiu: 0x2A8010
    for (int index = 31; index >= 0; --index) {
        code.push_back(Code(index % 2 ? 9 : 13, 0, 3, index * 3));  // addiu or ori from register 0
        code.push_back(Code(40, 2, 3, index));
    }
    Try("whole", code);
    std::vector<uint32_t> called = code;
    called.insert(called.end() - 1, Code(3, 0, 0, 0));  // jal: the last store is in its delay slot, and runs
    Try("a call before the last store", called);
    called.insert(called.end() - 1, 0);  // the store is after the call
    Try("a call and its slot", called);
    std::vector<uint32_t> missing(code.begin(), code.end() - 1);
    Try("a byte missing", missing);
    std::vector<uint32_t> loaded = code;
    loaded[2] = Code(35, 2, 3, 0);  // lw: not a constant
    Try("a byte loaded", loaded);
}
"""


class DiscDataTests(unittest.TestCase):
    def test_types_are_read_from_declarations_and_not_from_comments(self):
        types = disc_data.declared_types([DECLARATIONS], {"g_speed", "g_object"})
        self.assertEqual(types, {"g_speed": {"float"}, "g_object": {"SO*"}})

    def test_the_tables_the_decompilation_generates_are_named(self):
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / "src" / "font").mkdir(parents=True)
            (Path(directory) / "src" / "font" / "a.cpp").write_text('#include "../build/retail/g_pixels.inc"\n#include "other.inc"\n')
            (Path(directory) / "src" / "font" / "b.c").write_text('#include "../build/retail/eu/g_colours.inc"\n')
            self.assertEqual(disc_data.generated_tables(Path(directory)), {"g_pixels", "g_colours"})

    def test_a_pointer_is_not_in_the_table(self):
        with tempfile.TemporaryDirectory() as directory:
            stubs = Path(directory) / "stubs.c"
            stubs.write_text(STAND_INS)
            names = disc_data.write_table(stubs, [DECLARATIONS], ADDRESSES.get, ADDRESSES.values())
        self.assertEqual(names, [disc_data.MICROCODE_BLOCK, "g_speed", "g_name", "g_table", "g_count", "g_cleared", "D_002A2900"])

    @unittest.skipUnless(shutil.which("clang++"), "needs clang++")
    def test_the_program_copies_the_plain_data(self):
        with tempfile.TemporaryDirectory() as directory:
            build = Path(directory)
            (build / "stubs.c").write_text(STAND_INS)
            disc_data.write_table(build / "stubs.c", [DECLARATIONS], ADDRESSES.get, ADDRESSES.values())
            (build / "main.cpp").write_text(PROGRAM)
            subprocess.run(["clang", "-w", "-fno-common", "-I", str(HOST), "-c", str(build / "stubs.c"), "-o", str(build / "stubs.o")], check=True)
            subprocess.run(["clang++", "-std=c++20", "-w", "-I", str(HOST), str(build / "main.cpp"), str(HOST / "disc_data.cpp"), str(build / "stubs.o"),
                            "-o", str(build / "program")], check=True)
            finished = subprocess.run([str(build / "program")], capture_output=True, text=True, timeout=60)
        self.assertEqual(finished.stdout.splitlines(), ["copied 3", "2.5 sly 12 table 0 object 0 cleared 1", "programs 210 8530", "not an executable -1"])

    @unittest.skipUnless(shutil.which("clang++"), "needs clang++")
    def test_colours_stored_by_startup_code_are_read_whole_or_not_at_all(self):
        with tempfile.TemporaryDirectory() as directory:
            build = Path(directory)
            (build / "main.cpp").write_text(CODE_PROGRAM)
            subprocess.run(["clang++", "-std=c++20", "-w", "-I", str(HOST), str(build / "main.cpp"), str(HOST / "disc_data.cpp"), "-o", str(build / "program")],
                           check=True)
            finished = subprocess.run([str(build / "program")], capture_output=True, text=True, timeout=60)
        self.assertEqual(finished.stdout.splitlines(), ["whole: copied 1, right 32, untouched 0", "a call before the last store: copied 1, right 32, untouched 0",
                                                        "a call and its slot: copied 0, right 0, untouched 32",
                                                        "a byte missing: copied 0, right 0, untouched 32", "a byte loaded: copied 0, right 0, untouched 32"])


if __name__ == "__main__":
    unittest.main()
