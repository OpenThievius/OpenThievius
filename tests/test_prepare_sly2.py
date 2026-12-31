# SPDX-License-Identifier: AGPL-3.0-or-later
"""The one command behind the launcher's main button (port/tools/prepare_sly2.py), without the build itself."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "port" / "tools"))
import prepare_sly2  # noqa: E402


def git(directory, *arguments):
    return subprocess.run(["git", "-C", str(directory), "-c", "user.name=test", "-c", "user.email=test@localhost", "-c", "commit.gpgsign=false",
                           *arguments], check=True, capture_output=True, text=True).stdout.strip()


class PrepareTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)

    def repository(self):
        """A repository with two commits, and the first one's revision."""
        origin = self.directory / "origin"
        origin.mkdir()
        git(origin, "init", "--quiet")
        for text in ("first", "second"):
            (origin / "file").write_text(text)
            git(origin, "add", "file")
            git(origin, "commit", "--quiet", "-m", text)
        return origin, git(origin, "rev-parse", "HEAD~1")

    def test_the_source_is_taken_at_the_named_revision(self):
        origin, revision = self.repository()
        prepare_sly2.fetch_source(self.directory / "my source", str(origin), revision)
        self.assertEqual((self.directory / "my source" / "file").read_text(), "first")

    def test_a_source_already_there_is_not_fetched_again(self):
        origin, revision = self.repository()
        prepare_sly2.fetch_source(self.directory / "source", str(origin), revision)
        prepare_sly2.fetch_source(self.directory / "source", "/no/such/repository", revision)
        self.assertEqual(prepare_sly2.revision_of(self.directory / "source"), revision)

    def test_missing_tools_are_named(self):
        found = prepare_sly2.missing_tools(find=lambda name: None if name == "clang" else name, has_sdl=lambda: False)
        self.assertEqual(found, ["clang", "SDL3"])

    def test_the_new_program_replaces_the_old_one(self):
        (self.directory / "built").write_text("new")
        (self.directory / "sly2").write_text("old")
        prepare_sly2.install(self.directory / "built", self.directory / "sly2")
        self.assertEqual((self.directory / "sly2").read_text(), "new")

    def test_the_port_names_a_full_revision(self):
        self.assertRegex(prepare_sly2.project()["port_revision"], r"^[0-9a-f]{40}$")


class ClangVersion(unittest.TestCase):
    def test_an_old_clang_is_too_old(self):
        self.assertTrue(prepare_sly2.clang_is_too_old("Ubuntu clang version 18.1.3 (1ubuntu1)"))

    def test_the_oldest_tried_clang_is_accepted(self):
        self.assertFalse(prepare_sly2.clang_is_too_old("Ubuntu clang version 20.1.2 (0ubuntu1~24.04.3)"))

    def test_apples_own_numbers_are_accepted(self):
        self.assertFalse(prepare_sly2.clang_is_too_old("Apple clang version 17.0.0 (clang-1700.0.13.5)"))


if __name__ == "__main__":
    unittest.main()
