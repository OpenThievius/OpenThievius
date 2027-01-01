#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Make the playable Sly 2 program from its source, in one command: what the launcher runs behind its main button.

    python3 port/tools/prepare_sly2.py --out DIRECTORY

Gets the source of sly2-decomp at the revision the port is made for (games/sly2/game.json, project.port_revision) into DIRECTORY/source,
builds it and leaves DIRECTORY/sly2, and beside it what the build had to leave out (gaps.txt, sly2_gaps.py). An earlier program stays in place until the new one is ready. OPENTHIEVIUS_SOURCE_SLY2 names another
checkout to build instead. Nothing of a disc goes into the program: it reads the player's own while it runs.

Lines that start with `::` are for the launcher: `::step TEXT`, `::percent NUMBER` and at the end `::program PATH`.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "port" / "tools"))
import sly2_gaps  # noqa: E402
SOURCE_ENVIRONMENT = "OPENTHIEVIUS_SOURCE_SLY2"
UNIT_SUFFIXES = (".c", ".cpp")
OLDEST_CLANG = 20  # Clang 18 crashes when it is asked for the layouts of the game's structs; 20 is the oldest one tried that does not


def tell(kind, value):
    print("::%s %s" % (kind, value), flush=True)


def project(game="sly2"):
    return json.loads((ROOT / "games" / game / "game.json").read_text())["project"]


def missing_tools(find=shutil.which, has_sdl=None):
    """The programs a build needs that this computer does not have."""
    missing = [name for name in ("git", "clang", "clang++", "pkg-config") if not find(name)]
    if "pkg-config" not in missing:
        found = has_sdl() if has_sdl else subprocess.run(["pkg-config", "--exists", "sdl3"]).returncode == 0
        missing += [] if found else ["SDL3"]
    return missing


def clang_is_too_old(version_text):
    """Whether `clang --version` names an LLVM release before the oldest that builds the game. Apple numbers its own differently."""
    version = re.search(r"clang version (\d+)", version_text)
    return bool(version) and "Apple" not in version_text and int(version[1]) < OLDEST_CLANG


def revision_of(checkout):
    if not (checkout / ".git").exists():
        return None
    done = subprocess.run(["git", "-C", str(checkout), "rev-parse", "HEAD"], capture_output=True, text=True)
    return done.stdout.strip() if done.returncode == 0 else None


def fetch_source(checkout, repository, revision):
    """Bring `checkout` to `revision` of `repository`, with nothing of its history."""
    if revision_of(checkout) == revision:
        return
    checkout.mkdir(parents=True, exist_ok=True)
    for command in (["init", "--quiet"], ["fetch", "--quiet", "--depth", "1", repository, revision],
                    ["checkout", "--quiet", "--force", "--detach", revision]):
        subprocess.run(["git", "-C", str(checkout), *command], check=True)


def count_units(directory, suffixes):
    return sum(1 for path in directory.rglob("*") if path.suffix in suffixes) if directory.is_dir() else 0


def report_progress(build, finished, seconds=1.0):
    """Tell how many of the game's units are compiled, until `finished` is set."""
    told = None
    while not finished.wait(seconds):
        units = count_units(build / "mini" / "src", UNIT_SUFFIXES)
        percent = min(99, 100 * count_units(build / "objects", (".o",)) // units) if units else None
        if percent and percent != told:
            tell("percent", percent)
            told = percent


def install(program, destination):
    """Put the built program in place in one step: a game that runs keeps its own file."""
    waiting = destination.with_name(destination.name + ".new")
    shutil.copy2(program, waiting)
    os.replace(waiting, destination)


def prepare(out):
    out.mkdir(parents=True, exist_ok=True)
    if SOURCE_ENVIRONMENT not in os.environ:
        details = project()
        tell("step", "Getting the game's source code")
        fetch_source(out / "source", details["repository"], details["port_revision"])
        os.environ[SOURCE_ENVIRONMENT] = str(out / "source")
    os.environ.setdefault("SLY2_OBJECT_CACHE", str(out / "cache"))
    import build_sly2  # reads the environment set above
    tell("step", "Compiling the game")
    finished = threading.Event()
    progress = threading.Thread(target=report_progress, args=(out / "build", finished), daemon=True)
    progress.start()
    try:
        program = build_sly2.build(out / "build")
    finally:
        finished.set()
        progress.join()
    tell("step", "Finishing")
    shutil.copy2(out / "build" / sly2_gaps.NAME, out / sly2_gaps.NAME)
    install(program, out / "sly2")
    shutil.rmtree(out / "build")
    tell("program", out / "sly2")


def run(description, prepare_game):
    """The command line of this tool and of prepare_sly1.py: what the build needs is checked before it starts."""
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--out", required=True, type=Path, help="absolute directory for the source, the cache and the program")
    arguments = parser.parse_args()
    if not arguments.out.is_absolute():
        sys.exit("the directory must be an absolute path: %s" % arguments.out)
    missing = missing_tools()
    if missing:
        sys.exit("Building the game needs: %s. Install it and try again." % ", ".join(missing))
    if clang_is_too_old(subprocess.run(["clang", "--version"], capture_output=True, text=True).stdout):
        sys.exit("Building the game needs Clang %d or later. Install it and try again." % OLDEST_CLANG)
    prepare_game(arguments.out)


if __name__ == "__main__":
    run(__doc__.split("\n")[0], prepare)
