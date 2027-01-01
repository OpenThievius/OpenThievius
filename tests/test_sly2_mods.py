# SPDX-License-Identifier: AGPL-3.0-or-later
"""Native mods (docs/port/MODS.md): the example mods built with the SDK, loaded by the port's loader into a small program with one hook
point written by port/tools/sly2_hooks.py. No game, disc or decompilation is needed."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "port" / "tools"))
import sly2_hooks  # noqa: E402

SDK = ROOT / "port" / "sdk"
HOST = ROOT / "port" / "sly2" / "host"
HOOK = {"id": "sly2.jt.spend_gadget_power", "signature": "void(ptr,i32)", "function": "SpendJtGadgetPower", "unit": "unit.cpp"}
# a unit as the decompilation writes one: the hooked function and a caller in the same file
UNIT = """#include <cstdio>
struct JT;
extern "C" void SpendJtGadgetPower(JT *jt, int gadget)
{
    std::printf("spent %d\\n", gadget);
}
void spend(int gadget) { SpendJtGadgetPower(0, gadget); }
"""
PROGRAM = """#include <cstdio>
#include "cutscene.h"
#include "mods.h"
void spend(int gadget);
int main(int, char **arguments) {
    sly2::host::Mods mods("sly2", "us");
    sly2::host::register_hook_points(mods);
    std::string error;
    if (!mods.load(arguments[1], error)) { std::printf("error %s\\n", error.c_str()); return 0; }
    spend(3);
    openrac::platform::Pad pad;
    pad.set(openrac::platform::Button::Cross, true);
    mods.change_pad(pad);
    std::printf("cross %d circle %d\\n", pad.held(openrac::platform::Button::Cross), pad.held(openrac::platform::Button::Circle));
    if (!sly2::host::mod_option_count()) return 0;
    sly2::host::choose_mod_option(0, true);
    const auto answer = sly2::host::judge_cutscene(1, 1, 0x800);  // the game's Start
    std::printf("%s camera %g skip %d\\n", sly2::host::mod_option_text(0, sly2::host::mod_option_chosen(0)), sly2::host::mod_camera_pan_sign(),
                answer.skip);
}
"""
# a mod that takes a row, turns the camera when it is chosen, and skips on Start
PROBE = """#include <openthievius/mod.h>
static const openthievius_api *port;
static void chosen(int on, void *user) { port->set_camera_reversed((ot_mod *)user, on); }
static int judge(ot_cutscene *cutscene, void *) { return (cutscene->buttons & OT_START) != 0; }
void openthievius_mod_query(ot_mod_info *info) {
    info->api_major = OPENTHIEVIUS_MOD_API_MAJOR;
    info->api_minor = OPENTHIEVIUS_MOD_API_MINOR;
    info->id = OT_MOD_ID;
}
int openthievius_mod_load(const openthievius_api *api, ot_mod *mod) {
    port = api;
    return api->add_option(mod, "Probe", 0, chosen, mod) || api->on_cutscene(mod, judge, 0);
}
"""
PROBE_PROJECT = """cmake_minimum_required(VERSION 3.20)
project(probe C)
find_package(OpenThieviusMod REQUIRED CONFIG PATHS "%s/cmake" NO_DEFAULT_PATH)
openthievius_add_mod(probe MANIFEST openthievius-mod.json SOURCES mod.c)
"""


def run(command, **keywords):
    done = subprocess.run([str(part) for part in command], capture_output=True, text=True, **keywords)
    assert done.returncode == 0, "%s\n%s%s" % (command, done.stdout, done.stderr)
    return done.stdout


class HookPointsTest(unittest.TestCase):
    def test_the_games_code_is_renamed_and_its_name_calls_the_hook(self):
        text = sly2_hooks.hook_text(UNIT, 0, HOOK, False)
        self.assertIn('extern "C" void SpendJtGadgetPower__game(JT *jt, int gadget)\n{', text)

    def test_each_hook_point_of_the_table_is_declared_to_mods(self):
        header = (SDK / "include" / "openthievius" / "sly2.h").read_text()
        for row in sly2_hooks.read():
            self.assertIn('"%s", "%s"' % (row["id"], row["signature"]), header)

    @unittest.skipUnless(shutil.which("clang++"), "needs clang++")
    def test_a_hooked_unit_and_the_hook_table_compile(self):
        for source, flags in ((sly2_hooks.hook_text(UNIT, 0, HOOK, False), []),
                              (sly2_hooks.table_module([HOOK]), ["-I", HOST, "-I", SDK / "include", "-I", ROOT / "port"])):
            run(["clang++", "-std=c++20", "-fsyntax-only", *flags, "-x", "c++", "-"], input=source)


# CI must run these: there a missing tool is a failure, not a skip
@unittest.skipUnless(os.environ.get("CI") or (shutil.which("clang++") and shutil.which("cmake")), "needs clang++ and cmake")
class ModsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory()
        cls.build = build = Path(cls.directory.name)
        for name in ("infinite-gadget-power", "swap-buttons"):
            run(["cmake", "-S", SDK / "examples" / name, "-B", build / name])
            run(["cmake", "--build", build / name])
        source = build / "probe-source"
        source.mkdir()
        (source / "mod.c").write_text(PROBE)
        (source / "CMakeLists.txt").write_text(PROBE_PROJECT % SDK.as_posix())
        manifest = json.loads((SDK / "examples" / "swap-buttons" / "openthievius-mod.json").read_text())
        manifest.update(id="probe", api="1.1", settings=[],
                        plugin={name: path.replace("swap_buttons", "probe") for name, path in manifest["plugin"].items()})
        (source / "openthievius-mod.json").write_text(json.dumps(manifest))
        run(["cmake", "-S", source, "-B", build / "probe"])
        run(["cmake", "--build", build / "probe"])
        (build / "src").mkdir()
        (build / "src" / "unit.cpp").write_text(UNIT)
        sly2_hooks.apply(build, [HOOK])
        (build / "hook_table.cpp").write_text(sly2_hooks.table_module([HOOK]))
        (build / "program.cpp").write_text(PROGRAM)
        run(["clang++", "-std=c++20", "-I", HOST, "-I", SDK / "include", "-I", ROOT / "port", "-I", ROOT / "port" / "common",
             build / "program.cpp", build / "hook_table.cpp", build / "src" / "unit.cpp", HOST / "mods.cpp", HOST / "cutscene.cpp", ROOT / "port" / "common" / "json.cpp",
             ROOT / "port" / "platform" / "pad.cpp", "-o", build / "program", *([] if sys.platform == "darwin" else ["-rdynamic", "-ldl"])])

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def play(self, *entries, change=None):
        """The program's lines and what status.json says, with these entries of plugins.json."""
        folder = Path(tempfile.mkdtemp(dir=self.build))
        for name in ("infinite-gadget-power", "swap-buttons", "probe"):
            shutil.copytree(self.build / name / "package" / name, folder / name)
        if change:
            manifest = folder / change[0] / "openthievius-mod.json"
            manifest.write_text(json.dumps({**json.loads(manifest.read_text()), **change[1]}))
        (folder / "plugins.json").write_text(json.dumps({"format": 1, "mods": list(entries)}))
        output = run([self.build / "program", folder / "plugins.json"]).splitlines()
        return output, {mod["id"]: mod for mod in json.loads((folder / "status.json").read_text())["mods"]}

    def test_without_mods_the_game_runs_its_own_code(self):
        output, _ = self.play()
        self.assertEqual(output, ["spent 3", "cross 1 circle 0"])

    def test_a_hook_replaces_the_function_for_callers_of_its_own_unit(self):
        output, states = self.play({"id": "infinite-gadget-power", "enabled": True})
        self.assertEqual((output, states["infinite-gadget-power"]["state"]), (["cross 1 circle 0"], "loaded"))

    def test_a_pad_callback_changes_what_the_game_reads(self):
        output, _ = self.play({"id": "swap-buttons", "enabled": True})
        self.assertEqual(output[-1], "cross 0 circle 1")

    def test_the_players_setting_is_read(self):
        output, _ = self.play({"id": "swap-buttons", "enabled": True, "settings": {"swap": False}})
        self.assertEqual(output[-1], "cross 1 circle 0")

    def test_a_mods_row_turns_the_camera_and_the_mod_may_skip_a_cutscene(self):
        output, _ = self.play({"id": "probe", "enabled": True})
        self.assertEqual(output[-1], "Probe: On camera -1 skip 1")

    def test_a_mod_that_is_off_is_not_loaded(self):
        output, states = self.play({"id": "infinite-gadget-power", "enabled": False})
        self.assertEqual((output[0], states), ("spent 3", {}))

    def test_a_mod_for_a_newer_interface_is_refused_and_the_game_starts(self):
        output, states = self.play({"id": "infinite-gadget-power", "enabled": True}, change=("infinite-gadget-power", {"api": "1.9"}))
        self.assertEqual((output[0], states["infinite-gadget-power"]["state"]), ("spent 3", "refused"))

    def test_a_library_outside_the_mods_folder_is_refused(self):
        outside = {name: "../x.so" for name in ("macos-arm64", "macos-x86_64", "linux-x86_64", "linux-aarch64")}
        _, states = self.play({"id": "swap-buttons", "enabled": True}, change=("swap-buttons", {"plugin": outside}))
        self.assertIn("leaves its folder", states["swap-buttons"]["reason"])


if __name__ == "__main__":
    unittest.main()
