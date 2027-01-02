# SPDX-License-Identifier: AGPL-3.0-or-later
"""The first built-in bitmap initializer must survive host compilation."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "port" / "tools"))

import stage_sly2  # noqa: E402

SOURCE = Path(os.environ.get("OPENTHIEVIUS_SOURCE_SLY2") or ROOT.parent / "sly2-decomp")
UNIT = "puffer-slotheap/InitStaticBitmapA_thunk_file.c"


@unittest.skipUnless((SOURCE / "src" / UNIT).is_file() and shutil.which("clang"), "needs a sly2-decomp checkout and clang")
class StaticBitmapTest(unittest.TestCase):
    def test_initializer_compiles_with_header_pointer_conversions(self):
        source = (SOURCE / "src" / UNIT).read_text()
        edited, count = stage_sly2.apply_typed_edits(source, UNIT)
        self.assertGreater(count, 0)
        staged, _ = stage_sly2.adapt_unit(edited, UNIT)
        with tempfile.TemporaryDirectory() as directory:
            unit = Path(directory) / "bitmap.c"
            unit.write_text(staged)
            result = subprocess.run(
                ["clang", "-x", "c", "-std=gnu89", "-fsyntax-only", "-Werror=incompatible-pointer-types",
                 "-I", str(SOURCE / "include"), "-I", str(SOURCE / "src"), str(unit)],
                capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
