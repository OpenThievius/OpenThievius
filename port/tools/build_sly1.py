#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Build the native Sly 1 program: the game code of sly1-decomp staged for a 64-bit host (stage_sly1.py), its own host services
(port/sly1/host), the devices and the renderer of the Sly 2 port (port/sly2/host) and port/sly1/program.cpp.

    python3 port/tools/build_sly1.py --source <sly1-decomp> --out <absolute build directory>

Writes <out>/sly1. Needs clang, clang++ and SDL3 (pkg-config). The retail disc image is needed to run (`sly1 --disc IMAGE`), not to build.
A later build into the same directory compiles what changed.
"""
import argparse
import concurrent.futures
import hashlib
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "port" / "tools"))
import sly2_host_build as host_build  # noqa: E402  (the renderer's files, SDL3's flags)
import sly1_console_floats  # noqa: E402
import stage_sly1  # noqa: E402

PORT = ROOT / "port"
SLY1_HOST = PORT / "sly1" / "host"
SLY2_HOST = PORT / "sly2" / "host"
SHARED_MODULES = ("mmio", "kernel", "dma_address", "vif1", "vu1", "trap", "gs_bridge", "display_window", "widescreen", "software_gs", "texture_check", "gpu_gs",
                  "gs_thread", "movie_picture", "scene_skip", "cutscene", "macos_app", "display_driver", "input_script", "pad_source", "pad_services",
                  "player_input", "cd_services", "texture_files")
SHADERS = ("direct.vert", "direct.frag", "upscaled_texture_colours.glsl")


def newest_header(directories):
    return max((path.stat().st_mtime for directory in directories for path in directory.rglob("*.h")), default=0)


def compile_file(command, source, target):
    done = subprocess.run([*command, "-c", str(source), "-o", str(target)], capture_output=True, text=True)
    return done.stderr if done.returncode else None


class Build:
    def __init__(self, out):
        self.out, self.jobs, self.objects = out, [], []

    def add(self, source, command, headers):
        """Compile `source` unless its object is newer than it, its command and its headers."""
        name = hashlib.sha256(("%s %s" % (source, command)).encode()).hexdigest()[:16]
        target = self.out / "objects" / ("%s.%s.o" % (Path(source).stem, name))
        self.objects.append(target)
        if not target.exists() or target.stat().st_mtime < max(Path(source).stat().st_mtime, headers):
            self.jobs.append(lambda: compile_file(command, source, target))

    def add_game_code(self, source, command, checks, headers):
        """The same for a unit of the game, whose floats are the console's (sly1_console_floats.py)."""
        name = hashlib.sha256(("%s %s %s console" % (source, command, checks)).encode()).hexdigest()[:16]
        target = self.out / "objects" / ("%s.%s.o" % (Path(source).stem, name))
        self.objects.append(target)
        if not target.exists() or target.stat().st_mtime < max(Path(source).stat().st_mtime, headers, Path(sly1_console_floats.__file__).stat().st_mtime):
            self.jobs.append(lambda: sly1_console_floats.compile_unit(command, source, target, checks))

    def run(self, progress):
        """Do the work; `progress` is given the percentage that is done, each time it changes."""
        (self.out / "objects").mkdir(parents=True, exist_ok=True)
        failed, told = [], 0
        with concurrent.futures.ThreadPoolExecutor(os.cpu_count() or 4) as pool:
            for done, errors in enumerate(pool.map(lambda job: job(), self.jobs), 1):
                if errors is not None:
                    failed.append(errors)
                percent = min(99, 100 * done // len(self.jobs))
                if percent != told:
                    progress(percent)
                    told = percent
        if failed:
            sys.exit("\n".join(text[:3000] for text in failed[:5]) + "\n%d files do not compile" % len(failed))


def stage_changes(source, out):
    """Stage into a new tree and bring over the files that differ, so that the others keep their times. Returns the units."""
    fresh, staged = out / "stage.new", out / "stage"
    units = stage_sly1.stage(source, fresh)
    for path in fresh.rglob("*"):
        target = staged / path.relative_to(fresh)
        if path.is_file() and (not target.exists() or target.read_bytes() != path.read_bytes()):
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(path.read_bytes())
    return staged, units


def build(source, out, sanitize=None, progress=lambda percent: None):
    staged, units = stage_changes(source, out)
    shaders = out / "shaders"
    if not (shaders / "renderer_shaders.cpp").exists():
        shaders.mkdir(parents=True, exist_ok=True)
        subprocess.run([sys.executable, str(PORT / "tools" / "embed_renderer_shaders.py"), "--out", str(shaders),
                        *(str(PORT / "renderer" / "shaders" / name) for name in SHADERS)], check=True, stdout=subprocess.DEVNULL)
    compile_flags, link_flags = host_build.sdl3_flags()
    work = Build(out)
    checks = ["-fsanitize=" + sanitize, "-fsanitize-recover=" + sanitize, "-fno-omit-frame-pointer"] if sanitize else []
    game_include = ["-I", str(SLY1_HOST / "include"), "-I", str(staged / "include"), "-I", str(staged / "src")]
    game_headers = newest_header([staged / "include", SLY1_HOST / "include"])
    for unit in units:
        work.add_game_code(staged / unit, [*stage_sly1.compiler(unit), "-O2", "-g", *game_include], checks, game_headers)
    host_include = [item for path in (SLY2_HOST, SLY2_HOST / "include", PORT / "runtime" / "include", PORT / "common", PORT, PORT / "sdk" / "include", shaders)
                    for item in ("-I", str(path))]
    host = ["clang++", "-std=c++20", "-w", "-O2", "-g", "-ffp-contract=off", *checks]
    host_headers = newest_header([SLY1_HOST, SLY2_HOST, PORT / "runtime" / "include", PORT / "common", PORT / "renderer", PORT / "platform"])
    for path in sorted(SLY1_HOST.glob("*.cpp")):
        work.add(path, [*host, "-fno-strict-aliasing", "-I", str(SLY1_HOST), *game_include, "-I", str(SLY2_HOST / "include")], max(host_headers, game_headers))
    shared = [SLY2_HOST / (name + ".cpp") for name in SHARED_MODULES]
    shared += [PORT / "runtime" / "gs_stream.cpp", PORT / "runtime" / "disc_reader.cpp", PORT / "platform" / "pad.cpp", PORT / "platform" / "audio.cpp"]
    shared += [PORT / name for name in host_build.RENDERER_SOURCES] + [shaders / "renderer_shaders.cpp", PORT / "sly1" / "program.cpp"]
    for path in shared:
        work.add(path, [*host, *host_include, *compile_flags], host_headers)
    work.run(progress)
    program = out / "sly1"
    system = ["-framework", "OpenGL", "-framework", "Cocoa"] if sys.platform == "darwin" else ["-lGL", "-ldl", "-lpthread", "-rdynamic"]
    linked = subprocess.run(["clang++", *checks, *map(str, work.objects), *link_flags, *system, "-o", str(program)], capture_output=True, text=True)
    if linked.returncode:
        sys.exit(linked.stderr[:20000])
    return program


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--source", type=Path, required=True, help="the sly1-decomp checkout")
    parser.add_argument("--out", type=Path, required=True, help="absolute build directory")
    parser.add_argument("--sanitize", help="checks for the compiler to put in, such as address (in a build directory of its own)")
    arguments = parser.parse_args()
    if not arguments.out.is_absolute():
        sys.exit("the build directory must be an absolute path: %s" % arguments.out)
    try:
        print(build(arguments.source.resolve(), arguments.out, arguments.sanitize))
    except stage_sly1.StageError as error:
        sys.exit("error: %s" % error)


if __name__ == "__main__":
    main()
