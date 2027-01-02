# SPDX-License-Identifier: AGPL-3.0-or-later
"""The speed of a point of a turning body (VelocityXfAtPos), by the game's own code. When a turn about the vertical axis counts as one about a
level axis, whoever turns while walking gains speed: Dimitri leaves his boat and runs into the water. Needs a sly2-decomp checkout and clang++."""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOST = ROOT / "port" / "sly2" / "host"
sys.path.insert(0, str(ROOT / "port" / "tools"))
import sly2  # noqa: E402
import stage_sly2  # noqa: E402

UNITS = ("vec-alo/VelocityXfAtPos.cpp", "vec-alo/GetXfLocalRateMatrix.cpp", "vec-alo/BuildXfSpinRateMatrix.cpp", "vec-alo/BuildXfLinearRateMatrix.cpp")
LINK_ONLY_WHAT_IS_USED = (("-Wl,-undefined,dynamic_lookup", "-Wl,-dead_strip") if sys.platform == "darwin" else
                          ("-no-pie", "-Wl,--unresolved-symbols=ignore-all", "-ffunction-sections", "-Wl,--gc-sections"))
PROGRAM = """
#include <stdio.h>
#include "sly2.h"
#include "xf.h"
extern "C" QW VelocityXfAtPos(XF *pxf, XF *pxfBase, QW pos);
extern "C" { alignas(16) QW g_2a2dd0; }
/* the game has its own, under a C++ name */
void *memcpy(void *out, const void *in, u32 size) { return __builtin_memcpy(out, in, size); }
/* the inverse of a move without a turn: all that this program needs */
extern "C" MATRIX4 InvertMatrix4AffineByValue(MATRIX4 *pmat) {
    MATRIX4 inverse = *pmat;
    for (int axis = 0; axis < 3; axis++) inverse.mat[3][axis] = -inverse.mat[3][axis];
    return inverse;
}
static void Reset(XF *pxf, int dof, XF *pxfParent) {
    __builtin_memset(pxf, 0, sizeof *pxf);
    for (int axis = 0; axis < 4; axis++) pxf->mat.mat[axis][axis] = pxf->matWorld.mat[axis][axis] = 1.0f;
    pxf->dof = dof, pxf->kind = 2, pxf->pxfParent = pxfParent;
}
int main() {
    alignas(16) XF linear, angular;
    Reset(&linear, 1, 0);
    Reset(&angular, 6, &linear);
    linear.matWorld.mat[3][0] = angular.matWorld.mat[3][0] = 1000.0f;
    angular.mat.mat[3][2] = angular.matWorld.mat[3][2] = 100.0f;
    ((float *)&linear.vel)[0] = 250.0f;
    ((float *)&angular.vel)[2] = 2.0f;
    const float points[3][4] = {{1000, 0, 0, 1}, {1010, 0, 0, 1}, {1000, 10, 0, 1}};
    for (int index = 0; index < 3; index++) {
        QW pos, vel;
        __builtin_memcpy(&pos, points[index], sizeof pos);
        vel = VelocityXfAtPos(&angular, 0, pos);
        const float *lane = (const float *)&vel;
        printf("%.0f %.0f %.0f\\n", lane[0] + 0.0f, lane[1] + 0.0f, lane[2] + 0.0f);
    }
}
"""


def source_checkout():
    candidate = Path(os.environ.get(sly2.SOURCE_ENVIRONMENT) or sly2.DEFAULT_SOURCE).expanduser()
    return candidate if (candidate / sly2.MANIFEST).exists() else None


class OwnVersions(unittest.TestCase):
    def test_the_host_has_none_of_its_own(self):
        names = "GetXfLocalRateMatrix|GetXfLocalRateMatrixByValue|SetXfKind"
        owners = [path.name for path in sorted(HOST.glob("*.cpp")) if re.search(r"\b(%s)\([^;]*\)\s*\{" % names, path.read_text())]
        self.assertEqual(owners, [])


@unittest.skipUnless(shutil.which("clang++") and source_checkout(), "needs a sly2-decomp checkout and clang++")
class MovingPoints(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        directory, source = Path(folder.name), source_checkout().resolve()
        classified = sly2.classify_functions(sly2.read_tsv(source / sly2.MANIFEST), sly2.read_tsv(source / sly2.INLINE_FUNCTIONS),
                                             sly2.read_tsv(source / sly2.BLOCKERS))
        staged = Path(stage_sly2.stage(source, directory, classified)["staged_root"])
        (directory / "program.cpp").write_text(PROGRAM)
        done = subprocess.run(["clang++", "-std=gnu++17", "-w", *LINK_ONLY_WHAT_IS_USED, "-I", str(staged / "include"), "-I", str(HOST),
                               str(directory / "program.cpp"), *(str(staged / "src" / unit) for unit in UNITS), "-o", str(directory / "program")],
                              capture_output=True, text=True)
        if done.returncode:
            raise AssertionError(done.stderr[:3000])
        cls.speeds = subprocess.run([str(directory / "program")], capture_output=True, text=True, check=True).stdout.splitlines()

    def test_a_point_on_the_axis_has_the_speed_of_the_body(self):
        self.assertEqual(self.speeds[0], "250 0 0")

    def test_a_point_ahead_moves_to_the_side(self):
        self.assertEqual(self.speeds[1], "250 20 0")

    def test_a_point_at_the_side_moves_back(self):
        self.assertEqual(self.speeds[2], "230 0 0")


if __name__ == "__main__":
    unittest.main()
