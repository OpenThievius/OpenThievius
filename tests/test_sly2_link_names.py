# SPDX-License-Identifier: AGPL-3.0-or-later
"""How the host build of Sly 2 names data for the linker on macOS and on Linux (port/tools/sly2_host_build.py)."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "port" / "tools"))
import sly2_host_build as host_build  # noqa: E402


class LinkNames(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.build = Path(folder.name)

    def on(self, platform):
        return mock.patch.object(host_build.sys, "platform", platform)

    def test_linux_names_an_alias_by_symbol_definition(self):
        with self.on("linux"):
            self.assertEqual(host_build.link_aliases([("B_1", "g_one")]), ["-Wl,--defsym=B_1=g_one"])

    def test_macos_names_an_alias_with_its_underscores(self):
        with self.on("darwin"):
            self.assertEqual(host_build.link_aliases([("B_1", "g_one")]), ["-Wl,-alias,_g_one,_B_1"])

    def test_an_alias_of_an_alias_is_followed_to_the_object(self):
        with self.on("linux"):
            self.assertEqual(host_build.link_aliases([("B_1", "B_2"), ("B_2", "g_one")]), ["-Wl,--defsym=B_1=g_one", "-Wl,--defsym=B_2=g_one"])

    def names_shown(self):
        with mock.patch.object(host_build, "system_names", return_value={"exit"}), \
                mock.patch.object(host_build, "defined_names", return_value=[["UpdateSw", "exit"]]):
            host_build.own_names(self.build, ["unit.o"])
        return (self.build / "own_names.map").read_text()

    def test_a_linux_program_shows_the_game_s_names_to_mods(self):
        self.assertIn("global: UpdateSw;", self.names_shown())

    def test_a_linux_program_keeps_back_a_name_the_system_has(self):
        self.assertNotIn("exit", self.names_shown())

    def test_the_world_has_room_for_its_members(self):
        stubs = self.build / "stubs.c"
        stubs.write_text("unsigned char g_sw[0x1000] __attribute__((aligned(16)));\nunsigned char g_sw_list[0x1000];\n")
        with self.on("linux"):
            host_build.place_world_aliases(stubs, [("g_sw_list", 0x20)], 0x8000)
        self.assertIn("g_sw[0x8000]", stubs.read_text())

    def test_a_member_of_the_world_is_a_place_in_it(self):
        stubs = self.build / "stubs.c"
        stubs.write_text("unsigned char g_sw[0x1000] __attribute__((aligned(16)));\nunsigned char g_sw_list[0x1000];\n")
        with self.on("linux"):
            host_build.place_world_aliases(stubs, [("g_sw_list", 0x20)], 0x8000)
        self.assertIn('.set g_sw_list, g_sw+32', stubs.read_text())


if __name__ == "__main__":
    unittest.main()
