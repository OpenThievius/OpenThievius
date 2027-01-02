# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for what VIF0 brings VU0 in Sly 1 (port/sly1/host/vu0_microprograms.cpp), with VIF codes written here."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOST = ROOT / "port" / "sly1" / "host"
PROGRAM = r"""
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
#include "vu0_microprograms.h"
using namespace sly1_host::vu0;

int main(int count, char** arguments)
{
    std::vector<std::uint32_t> words;
    for (int index = 1; index < count; index++) words.push_back(static_cast<std::uint32_t>(std::strtoul(arguments[index], nullptr, 16)));
    FeedVif(words.data(), words.data() + words.size());
    for (int quadword = 0; quadword < 256; quadword++) {
        std::uint32_t lanes[4];
        std::memcpy(lanes, Vu0().data + quadword * 16, 16);
        if (lanes[0] | lanes[1] | lanes[2] | lanes[3]) std::printf("data %d: %x %x %x %x\n", quadword, lanes[0], lanes[1], lanes[2], lanes[3]);
    }
    for (int index = 0; index < 512; index++) {
        if (Vu0().micro[index * 2] | Vu0().micro[index * 2 + 1]) std::printf("micro %d: %x %x\n", index, Vu0().micro[index * 2], Vu0().micro[index * 2 + 1]);
    }
}
"""


@unittest.skipUnless(shutil.which("clang++"), "needs a compiler")
class Vif0(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        source, cls.program = Path(cls.folder.name) / "test.cpp", Path(cls.folder.name) / "test"
        source.write_text(PROGRAM)
        subprocess.run(["clang++", "-std=c++17", "-Wall", "-Werror", "-I", HOST / "include", source, HOST / "vu0_microprograms.cpp", "-o", cls.program], check=True)

    def feed(self, *words):
        return subprocess.run([self.program, *("%x" % word for word in words)], capture_output=True, text=True, check=True)

    def test_quadwords_reach_the_data_memory(self):
        """The lights' volumes, without which no point light reaches anything."""
        self.assertEqual(self.feed(0x6C020003, 1, 2, 3, 4, 5, 6, 7, 8).stdout, "data 3: 1 2 3 4\ndata 4: 5 6 7 8\n")

    def test_data_is_not_read_as_codes(self):
        self.assertEqual(self.feed(0x6C010000, 0x4A010000, 9, 9, 9).stdout, "data 0: 4a010000 9 9 9\n")

    def test_a_program_reaches_the_program_memory(self):
        self.assertEqual(self.feed(0, 0, 0x4A010002, 5, 6).stdout, "micro 2: 5 6\n")

    def test_an_unknown_code_is_reported(self):
        self.assertIn("50000001 is not carried out", self.feed(0x50000001).stderr)

    def test_data_past_the_packet_is_not_read(self):
        self.assertIn("more data than its packet", self.feed(0x6C020000, 1, 2, 3, 4).stderr)


if __name__ == "__main__":
    unittest.main()
