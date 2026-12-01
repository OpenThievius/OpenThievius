# SPDX-License-Identifier: AGPL-3.0-or-later
"""Build and run the native packet-to-framebuffer E2E without game assets."""

import os
import re
import subprocess
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from time import monotonic


ROOT = Path(__file__).resolve().parents[1]


class NativeRendererE2E(unittest.TestCase):
    def test_gif_packet_renders_in_headless_opengl(self):
        cmake = os.environ.get("CMAKE", "cmake")
        build_dir = os.environ.get("OPENTHIEVIUS_E2E_BUILD_DIR")
        context = nullcontext(build_dir) if build_dir else tempfile.TemporaryDirectory(
            prefix="openthievius-renderer-e2e-"
        )
        with context as temporary:
            build = Path(temporary) if temporary else Path(build_dir)
            subprocess.run(
                [cmake, "-S", str(ROOT / "port"), "-B", str(build),
                 "-DCMAKE_BUILD_TYPE=Release"],
                check=True,
                timeout=120,
            )
            subprocess.run(
                [cmake, "--build", str(build), "--target", "port_renderer_e2e", "-j2"],
                check=True,
                timeout=600,
            )
            executable = build / "port_renderer_e2e"
            result = subprocess.run(
                [str(executable)],
                capture_output=True,
                text=True,
                timeout=30,
                env={**os.environ, "LIBGL_ALWAYS_SOFTWARE": "1"},
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("ok:", result.stdout)
            self.assertIn("decoded one GS point into 6 vertices", result.stdout)
            self.assertIn("red framebuffer pixels", result.stdout)

    def test_native_sly_starts_and_draws_headlessly(self):
        launcher = _native_launcher()
        elf = _retail_elf()
        disc = os.environ.get("OPENTHIEVIUS_SLY_DISC")
        missing = [name for name, value in (
            ("native 32-bit SDL launcher", launcher),
            ("retail Sly ELF", elf),
            ("retail Sly disc image", Path(disc) if disc else None),
        ) if value is None or not value.is_file()]
        if missing:
            self.skipTest("set OPENTHIEVIUS_NATIVE_LAUNCHER, OPENTHIEVIUS_SLY_ELF, and "
                           "OPENTHIEVIUS_SLY_DISC; unavailable: " + ", ".join(missing))

        launcher = Path(launcher)
        elf = Path(elf)
        disc = Path(disc)
        self.assertEqual(launcher.read_bytes()[:5], b"\x7fELF\x01",
                         "native launcher must be a 32-bit ELF, not an emulator")
        output = ROOT / "build" / "port" / "native-e2e"
        frames = output / "frames"
        frames.mkdir(parents=True, exist_ok=True)
        log_path = output / "native-e2e.log"
        for stale in frames.glob("sly1-native-frame-*.ppm"):
            stale.unlink()
        environment = {
            **os.environ,
            "SDL_VIDEODRIVER": "offscreen",
            "OPENRAC_STARTUP_TRACE": "1",
            "OPENRAC_TEST_EXIT_AFTER_PRESENTS": "600",
            "OPENRAC_DUMP_NATIVE_FRAMES": "1",
            "OPENRAC_DUMP_NATIVE_FRAME_DIR": str(frames),
            "OPENRAC_DUMP_NATIVE_FRAME_MIN_BYTES": "1",
            "OPENRAC_DUMP_NATIVE_FRAME_SKIP": "300",
            "OPENRAC_DUMP_NATIVE_FRAME_STRIDE": "30",
        }
        started = monotonic()
        timed_out = False
        with log_path.open("wb") as log:
            try:
                result = subprocess.run([str(launcher), str(elf), str(disc)], cwd=ROOT,
                                        env=environment, stdout=log, stderr=subprocess.STDOUT,
                                        timeout=120)
            except subprocess.TimeoutExpired:
                timed_out = True
        elapsed = monotonic() - started
        transcript = log_path.read_text(errors="replace")
        self.assertFalse(timed_out, "native launcher exceeded 120 seconds; see " + str(log_path))
        self.assertEqual(result.returncode, 0, transcript[-12000:])
        self.assertIn("native host32: retail data and ISO mapped", transcript)
        self.assertIn("[native startup]", transcript)
        frame_counts = [int(value) for value in re.findall(r"game_frames=(\d+)", transcript)]
        self.assertTrue(frame_counts, "native startup status was not recorded:\n" + transcript[-12000:])
        cd_reads = [int(value) for value in re.findall(r"cd_reads=(\d+)", transcript)]
        accepted_dma = [int(value) for value in re.findall(r"accepted=(\d+)", transcript)]
        self.assertTrue(cd_reads and max(cd_reads) > 0, "the game did not read its disc")
        self.assertTrue(accepted_dma and max(accepted_dma) > 0,
                        "the native graphics path accepted no DMA packets")

        captures = sorted(frames.glob("sly1-native-frame-*.ppm"))
        self.assertTrue(captures, "no native frames were captured; see log:\n" + transcript[-12000:])
        best_nonblack = best_bright = best_blue = 0
        for capture in captures:
            width, height, rgb = _read_ppm(capture)
            self.assertEqual((width, height), (960, 720), f"unexpected frame size: {capture}")
            nonblack = bright = blue_border = 0
            for red, green, blue in zip(rgb[0::3], rgb[1::3], rgb[2::3]):
                nonblack += red > 8 or green > 8 or blue > 8
                bright += red > 140 and green > 140 and blue > 140
                blue_border += blue > 60 and blue > red * 1.5 and blue > green * 1.15
            best_nonblack = max(best_nonblack, nonblack)
            best_bright = max(best_bright, bright)
            best_blue = max(best_blue, blue_border)
        self.assertGreater(best_nonblack, 960 * 720 // 100,
                           "captured frames are black or nearly black")
        self.assertGreater(best_bright, 960 * 720 // 100,
                           "captured frame has no substantial visible text")
        self.assertGreater(best_blue, 500, "captured frame lacks the expected blue UI border")
        print(f"native E2E: cd_reads={max(cd_reads)}, accepted_dma={max(accepted_dma)}, "
              f"reported_game_frames={max(frame_counts)}, captures={len(captures)}, "
              f"bright_pixels={best_bright}, blue_border_pixels={best_blue}, {elapsed:.1f}s; "
              f"{output}")

    def test_native_sly_loads_multiple_levels_headlessly(self):
        """Probe one level from each world and require gameplay to start."""
        launcher = _native_launcher()
        elf = _retail_elf()
        disc = os.environ.get("OPENTHIEVIUS_SLY_DISC")
        missing = [name for name, value in (
            ("native 32-bit SDL launcher", launcher),
            ("retail Sly ELF", elf),
            ("retail Sly disc image", Path(disc) if disc else None),
        ) if value is None or not value.is_file()]
        if missing:
            self.skipTest("set OPENTHIEVIUS_NATIVE_LAUNCHER, OPENTHIEVIUS_SLY_ELF, and "
                           "OPENTHIEVIUS_SLY_DISC; unavailable: " + ", ".join(missing))

        launcher = Path(launcher)
        elf = Path(elf)
        disc = Path(disc)
        self.assertEqual(launcher.read_bytes()[:5], b"\x7fELF\x01",
                         "native launcher must be a 32-bit ELF, not an emulator")
        levels = [value.strip() for value in os.environ.get(
            "OPENTHIEVIUS_TEST_LEVELS", "0x0101,0x0200,0x0300").split(",") if value.strip()]
        self.assertTrue(levels, "OPENTHIEVIUS_TEST_LEVELS did not contain any level keys")
        output = ROOT / "build" / "port" / "native-e2e" / "levels"
        for key in levels:
            with self.subTest(level=key):
                level_output = output / key
                frames = level_output / "frames"
                frames.mkdir(parents=True, exist_ok=True)
                for stale in frames.glob("sly1-native-frame-*.ppm"):
                    stale.unlink()
                log_path = level_output / "native-e2e.log"
                environment = {
                    **os.environ,
                    "SDL_VIDEODRIVER": "offscreen",
                    "OPENRAC_STARTUP_TRACE": "1",
                    "OPENRAC_DEFAULT_LEVEL": key,
                    "OPENRAC_BOOT_LEVEL": key,
                    "OPENRAC_TEST_DRIVE_MENU": "1",
                    "OPENRAC_TEST_STICK_AFTER_GAMEPLAY": "1",
                    "OPENRAC_TRACE_TURN_HEADING": "1",
                    "OPENRAC_TEST_EXIT_AFTER_PRESENTS": "1800",
                    "OPENRAC_DUMP_GAMEPLAY_ONLY": "1",
                    "OPENRAC_TRACE_SLY_GL_COVERAGE": "1",
                    "OPENRAC_DUMP_NATIVE_FRAMES": "1",
                    "OPENRAC_DUMP_NATIVE_FRAME_DIR": str(frames),
                    "OPENRAC_DUMP_NATIVE_FRAME_MIN_BYTES": "1",
                    "OPENRAC_DUMP_NATIVE_FRAME_SKIP": "0",
                    "OPENRAC_DUMP_NATIVE_FRAME_STRIDE": "60",
                }
                started = monotonic()
                with log_path.open("wb") as log:
                    try:
                        result = subprocess.run(
                            [str(launcher), str(elf), str(disc), "--trace"], cwd=ROOT,
                            env=environment, stdout=log, stderr=subprocess.STDOUT,
                            timeout=120,
                        )
                    except subprocess.TimeoutExpired:
                        self.fail(f"level {key} exceeded 120 seconds; see {log_path}")
                elapsed = monotonic() - started
                transcript = log_path.read_text(errors="replace")
                self.assertEqual(result.returncode, 0, transcript[-12000:])
                self.assertIn("[menu-driver] gameplay reached", transcript)
                self.assertIn("[test-input] injected left stick", transcript)
                self.assertRegex(
                    transcript,
                    r"poll pad stick x bits 0x3f[0-9a-f]{6}",
                    f"retail PollPadInput did not decode the injected stick; see {log_path}",
                )
                player_stick_delivered = re.search(
                    r"\[native control state\].*?stick_x=0x(?:3f[0-9a-f]{6}|bf[0-9a-f]{6})",
                    transcript,
                ) is not None
                entry_queues = re.findall(
                    r"\[native control state\].*?entry_queue=(0x[0-9a-f]+|0+)",
                    transcript,
                )
                self.assertTrue(entry_queues,
                                f"ControlPlayer entry-queue state was not traced; see {log_path}")
                player_entry_queue_active = int(entry_queues[-1], 16) != 0
                frames_seen = [int(value) for value in re.findall(
                    r"game_frames=(\d+)", transcript)]
                self.assertTrue(frames_seen, "no native startup status; see " + str(log_path))
                self.assertGreater(max(frames_seen), 0,
                                   f"level {key} never advanced the game frame; see {log_path}")
                self.assertRegex(transcript, r"native host32: forcing level entry 0x[0-9a-fA-F]+")
                self.assertNotIn("native host32: level key not in catalog", transcript)
                world_coverage = [int(value) for value in re.findall(
                    r"\[native sly GL coverage\].*?visible_triangles=(\d+)",
                    transcript,
                )]
                self.assertTrue(world_coverage,
                                f"level {key} submitted no measurable world geometry; "
                                f"see {log_path}")
                visible_world_draws = sum(value > 0 for value in world_coverage)
                self.assertGreater(visible_world_draws, 0,
                                   f"level {key} has no world triangles in the camera; "
                                   f"see {log_path}")
                worlds = [int(value, 16) for value in re.findall(
                    r"\bworld=(0x[0-9a-fA-F]+)", transcript)]
                self.assertTrue(worlds and max(worlds) > 0,
                                f"level {key} never installed a world; see {log_path}")
                cd_reads = [int(value) for value in re.findall(r"cd_reads=(\d+)", transcript)]
                sectors = [int(value) for value in re.findall(r"sectors=(\d+)", transcript)]
                accepted_dma = [int(value) for value in re.findall(r"accepted=(\d+)", transcript)]
                self.assertTrue(cd_reads and max(cd_reads) > 6,
                                f"level {key} did not read its level resource; see {log_path}")
                self.assertTrue(sectors and max(sectors) > 2426,
                                f"level {key} disc sectors did not advance beyond the Paris boot; see {log_path}")
                self.assertTrue(accepted_dma and max(accepted_dma) > 0,
                                f"level {key} produced no graphics DMA; see {log_path}")
                captures = sorted(frames.glob("sly1-native-frame-*.ppm"))
                self.assertTrue(captures, f"level {key} produced no captures; see {log_path}")
                # The startup menu and previous world can render correctly even
                # when the requested level produces a black scene. The native
                # dumper latches gameplay state, so inspect its latest frame.
                width, height, rgb = _read_ppm(captures[-1])
                self.assertEqual((width, height), (960, 720),
                                 f"unexpected gameplay frame size: {captures[-1]}")
                visible_pixels = sum(
                    red > 8 or green > 8 or blue > 8
                    for red, green, blue in zip(rgb[0::3], rgb[1::3], rgb[2::3])
                )
                self.assertGreater(
                    visible_pixels, width * height // 100,
                    f"level {key} gameplay frame is black or nearly black: "
                    f"{visible_pixels} visible pixels in {captures[-1]}; see {log_path}",
                )
                print(f"native level E2E {key}: game_frames={max(frames_seen)}, "
                      f"cd_reads={max(cd_reads)}, accepted_dma={max(accepted_dma)}, "
                      f"captures={len(captures)}, "
                      f"visible_world_draws={visible_world_draws}/"
                      f"{len(world_coverage)}, gameplay_pixels={visible_pixels}, "
                      f"player_stick_delivered={player_stick_delivered}, "
                      f"entry_queue_active={player_entry_queue_active}, "
                      f"{elapsed:.1f}s; {level_output}")


def _native_launcher():
    configured = os.environ.get("OPENTHIEVIUS_NATIVE_LAUNCHER")
    if configured:
        return Path(configured).expanduser().resolve()
    matches = sorted((ROOT / "build" / "port").glob(
        "*/host32/sdl-launcher/sly1_native_sdl32"))
    return matches[-1] if matches else None


def _retail_elf():
    configured = os.environ.get("OPENTHIEVIUS_SLY_ELF")
    if configured:
        return Path(configured).expanduser().resolve()
    source = Path(os.environ.get("OPENTHIEVIUS_SOURCE_SLY1", ROOT.parent / "sly1-decomp"))
    candidate = source.expanduser() / "baserom" / "us" / "SCUS_971.98"
    return candidate.resolve() if candidate.is_file() else None


def _read_ppm(path):
    with path.open("rb") as image:
        header = image.readline().split()
        if len(header) != 4 or header[0] != b"P6" or header[3] != b"255":
            raise AssertionError(f"invalid PPM header in {path}")
        width, height = int(header[1]), int(header[2])
        rgb = image.read()
    if len(rgb) != width * height * 3:
        raise AssertionError(f"truncated PPM image: {path}")
    return width, height, rgb


if __name__ == "__main__":
    unittest.main()
