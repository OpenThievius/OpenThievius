# SPDX-License-Identifier: AGPL-3.0-or-later
"""Pointer types that do not match in the staged code. The build's compiler only warns about them, a newer Clang refuses them and leaves the
function out. sly2_pointer_types_known.txt names the units that have one already: that list is to become empty, never longer. Needs a
sly2-decomp checkout and clang."""

import concurrent.futures
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KNOWN = Path(__file__).resolve().parent / "sly2_pointer_types_known.txt"
sys.path.insert(0, str(ROOT / "port" / "tools"))
import sly2  # noqa: E402
import stage_sly2  # noqa: E402
import width_debt  # noqa: E402

FLAG = "-Wincompatible-pointer-types"


def refused(clang, staged, unit):
    language = ["-x", "c", "-std=gnu89"] if unit.suffix == ".c" else ["-x", "c++", "-std=gnu++98"]
    result = subprocess.run([clang, *stage_sly2.host_flags(staged), "-Werror=incompatible-pointer-types", *language, str(unit)],
                            capture_output=True, text=True, errors="replace", cwd=staged)
    return FLAG in result.stderr


def refused_units(source, build):
    classified = sly2.classify_functions(sly2.read_tsv(source / sly2.MANIFEST), sly2.read_tsv(source / sly2.INLINE_FUNCTIONS),
                                         sly2.read_tsv(source / sly2.BLOCKERS))
    staged = Path(stage_sly2.stage(source, build, classified)["staged_root"])
    units = sorted(path for path in (staged / "src").rglob("*") if path.suffix in (".c", ".cpp"))
    clang = width_debt.clang_executable()
    with concurrent.futures.ThreadPoolExecutor(os.cpu_count() or 4) as pool:
        found = pool.map(lambda unit: refused(clang, staged, unit), units)
        return {unit.relative_to(staged / "src").as_posix() for unit, is_refused in zip(units, found) if is_refused}


def source_checkout():
    candidate = Path(os.environ.get(sly2.SOURCE_ENVIRONMENT) or sly2.DEFAULT_SOURCE).expanduser()
    return candidate if (candidate / sly2.MANIFEST).exists() else None


@unittest.skipUnless(source_checkout() and shutil.which("clang"), "needs a sly2-decomp checkout and clang")
class PointerTypesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as directory:
            cls.found = refused_units(source_checkout().resolve(), Path(directory).resolve())
        cls.known = set(KNOWN.read_text().split())

    def test_no_unit_gains_a_mismatched_pointer_type(self):
        self.assertEqual(sorted(self.found - self.known), [], "convert the pointer in port/sly2/edits")

    def test_the_known_list_names_only_units_that_still_have_one(self):
        self.assertEqual(sorted(self.known - self.found), [], "take these off %s" % KNOWN.name)


if __name__ == "__main__":
    unittest.main()
