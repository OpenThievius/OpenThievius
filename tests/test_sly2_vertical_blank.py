# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for the wait for the vertical blank as staging leaves it: a frame that is late for its blank does not wait for another one.

Needs a sly2-decomp checkout (OPENTHIEVIUS_SOURCE_SLY2 or ../sly2-decomp) and clang++. The game's interrupt handler and SyncVBlank are taken from the
staged text and run with a semaphore that counts.
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "port" / "tools"))

import stage_sly2  # noqa: E402

UNIT = "gs/BlendDisplayOnBufferMismatch_file.cpp"
SOURCE = Path(os.environ.get("OPENTHIEVIUS_SOURCE_SLY2") or ROOT.parent / "sly2-decomp") / "src" / UNIT
BEFORE = r"""
#include <cstdio>
typedef int s32;
int g_fVBlankWaiting, g_idSemaVBlank, g_2dedbc, g_2dedb0, g_fGsRestorePending, B_002DFB5C, D_002BE594, D_002BE590;
enum { DISPLAY_FIELD_MODE_REARM = 1, DISPLAY_FIELD_MODE_CORRECT, DISPLAY_FIELD_MODE_FLIP_IN_VBLANK };
struct { int disp[2]; } g_dbuff;
void sceGsPutDispEnv(int *) {}
void BlendDisplayOnBufferMismatch() {}
void MemoryBarrier() {}
void EnableInterrupts() {}
int g_waits, g_signals, g_seen = 1;
extern "C" int sly2_host_flip_was_seen() { return g_seen; }
int iSignalSema(int) { return ++g_signals; }
s32 VBlankS_Interrupt(s32 cause);
int WaitSema(int) {  // blanks come while the thread sleeps, until one wakes it
    for (const int before = g_signals; g_signals == before; g_seen = 1) { ++g_waits; VBlankS_Interrupt(2); }
    return 0;
}
"""
AFTER = r"""
static int sleeps() { const int before = g_waits; SyncVBlank(); return g_waits - before; }
int main() {
    std::printf("%d", sleeps());                              // drawn in time
    VBlankS_Interrupt(2);
    std::printf(" %d", sleeps());                             // a blank late
    std::printf(" %d", sleeps());                             // in time again
    VBlankS_Interrupt(2); VBlankS_Interrupt(2); VBlankS_Interrupt(2);
    std::printf(" %d", sleeps());                             // several blanks late
    std::printf(" %d", sleeps());                             // they count once
    g_seen = 0;
    VBlankS_Interrupt(2);
    std::printf(" %d", sleeps());                             // a blank at which the last swap was not seen: that one and the next
    std::printf(" signals %d\n", g_signals);
}
"""


def function(text, signature):
    """The definition that starts with `signature`, to the brace that closes it at the start of a line."""
    return re.search(re.escape(signature) + r"\n\{.*?\n\}\n", text, re.S).group(0)


@unittest.skipUnless(SOURCE.is_file() and shutil.which("clang++"), "needs a sly2-decomp checkout and clang++")
class VerticalBlankTest(unittest.TestCase):
    def test_a_late_frame_does_not_wait_for_another_blank(self):
        staged, edits = stage_sly2.apply_typed_edits(SOURCE.read_text(), UNIT)
        self.assertGreater(edits, 0, "the edits no longer match the source")
        program = "\n".join([
            BEFORE, re.search(r"static int s_vblankPassed;", staged).group(0),
            function(staged, "s32 VBlankS_Interrupt(s32 cause)"), function(staged, "void SyncVBlank(void)"), AFTER])
        with tempfile.TemporaryDirectory() as directory:
            source, binary = Path(directory) / "blank.cpp", Path(directory) / "blank"
            source.write_text(program)
            built = subprocess.run(["clang++", "-std=c++20", str(source), "-o", str(binary)], capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            self.assertEqual(subprocess.run([str(binary)], capture_output=True, text=True).stdout, "1 0 1 0 1 2 signals 4\n")


if __name__ == "__main__":
    unittest.main()
