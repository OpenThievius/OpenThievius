# SPDX-License-Identifier: AGPL-3.0-or-later
"""The version and the manifest of a launcher release (tools/launcher_release.py)."""
import datetime
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import launcher_release  # noqa: E402

NOW = datetime.datetime(2025, 1, 2, 0, 1, 30, tzinfo=datetime.timezone.utc)


def configuration(version="0.1.9", key="key"):
    return {"version": version, "plugins": {"updater": {"pubkey": key}}}


class Version(unittest.TestCase):
    def test_a_development_build_comes_after_the_release_it_follows(self):
        self.assertEqual(launcher_release.release_version(configuration(), None, NOW), "0.1.10-dev.1441")

    def test_a_stable_release_has_the_version_of_its_tag(self):
        self.assertEqual(launcher_release.release_version(configuration(), "launcher-v0.1.9", NOW), "0.1.9")

    def test_a_tag_for_another_version_is_refused(self):
        with self.assertRaisesRegex(ValueError, "not for the version"):
            launcher_release.release_version(configuration(), "launcher-v0.2.0", NOW)

    def test_a_launcher_that_could_not_be_updated_is_not_released(self):
        with self.assertRaisesRegex(ValueError, "no public key"):
            launcher_release.release_version(configuration(key=""), None, NOW)


class Manifest(unittest.TestCase):
    def test_the_updater_finds_the_appimage_and_its_signature(self):
        written = launcher_release.manifest("0.1.9", "https://localhost/a.AppImage", "signed\n", "", NOW)
        self.assertEqual(written["platforms"], {"linux-x86_64": {"url": "https://localhost/a.AppImage", "signature": "signed"}})


if __name__ == "__main__":
    unittest.main()
