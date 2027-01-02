#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Enter levels of Sly 1 in the port, several at once, play each at random and name the ones that stop or hang.

    python3 port/tools/level_sweep_sly1.py --program <build>/sly1 --disc IMAGE --out DIR [--seconds N] [--together N] [LEVEL ...]

A level is named EPISODE.LEVEL, as `sly1 --level` takes it; without names all of them are entered. Each run keeps its log, its memory card and
a picture of every second in DIR/LEVEL. With a build of `build_sly1.py --sanitize address` the distinct findings of the checks are listed too.
"""
import argparse
import concurrent.futures
import os
import random
import re
import shutil
import subprocess
import sys
from pathlib import Path

# The levels of the game's table (include/level_definition.h in sly1-decomp): the episodes' entrances, hubs, levels and bosses.
LEVELS = ["0.3", "0.4"] + ["%d.%d" % (episode, level) for episode in range(1, 5) for level in range(9)] + ["5.0", "5.2", "5.3", "5.4", "5.5", "5.6", "5.8"]
# What the original game reads past the end of without harm, by the function that does: the console has the same words there.
HARMLESS = {
    "CopyColliderMeshesInFrame": "copies as many vertices as the copy has room for, more than the source has",
    "DrawParticleSystem": "sends a layout of three halfwords as two words",
    "GetTextureTex0": "takes the register of an image past the level's last one, which a few materials of every level name",
    "UpdateChickenFleeGoal": "loads a direction of three words as a quadword",
}
# A picture that stays the same for this many seconds is a game that hangs: everything that waits in this game still moves.
FROZEN_SECONDS = 5
FINDING = re.compile(r"==\d+==ERROR: AddressSanitizer: (?P<kind>\S+)")
FRAME = re.compile(r"#\d+ 0x[0-9a-f]+ in (?P<function>.+?) (?P<place>\S+:\d+)")


def write_play(path, seconds, seed):
    """An input script of random play: the left stick in one direction after another, and a button now and then."""
    choose, lines, time = random.Random(seed), [], 60
    while time < seconds * 60:
        lines.append("%d 80 stick %d %d" % (time, choose.choice((0, 128, 128, 255)), choose.choice((0, 0, 0, 128, 255))))
        lines.append("%d 5 %s" % (time + choose.randrange(40), choose.choice(("cross", "cross", "square", "circle", "triangle"))))
        time += 85
    path.write_text("\n".join(lines) + "\n")


def findings(log):
    """The checks' distinct findings in a log: where each is, and how often."""
    found = {}
    for block in re.split(r"(?===\d+==ERROR: AddressSanitizer)", log)[1:]:
        if any(" in %s(" % function in block for function in HARMLESS):
            continue
        frames = [match.group("place") for match in FRAME.finditer(block)][:3]
        found.setdefault((FINDING.search(block).group("kind"), " < ".join(frames)), []).append(block)
    return ["%s at %s (%d times)" % (kind, place, len(blocks)) for (kind, place), blocks in found.items()]


def frozen_since(folder):
    """The second from which every picture is the same, when those are at least FROZEN_SECONDS, or None."""
    pictures = sorted(folder.glob("*.ppm"))
    if not pictures:
        return None
    last, same = pictures[-1].read_bytes(), 1
    while same < len(pictures) and pictures[-1 - same].read_bytes() == last:
        same += 1
    return len(pictures) - same + 1 if same >= FROZEN_SECONDS else None


def run(arguments, level):
    folder = arguments.out / level
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    write_play(folder / "play.txt", arguments.seconds, level)
    command = [str(arguments.program), "--disc", str(arguments.disc), "--card", str(folder / "card"), "--input", str(folder / "play.txt"),
               "--level", level, "--seconds", str(arguments.seconds), "--screenshots", str(folder)]
    environment = dict(os.environ, ASAN_OPTIONS="halt_on_error=0")
    with open(folder / "log.txt", "w") as log:
        try:
            code = subprocess.run(command, stdout=log, stderr=log, env=environment, timeout=arguments.seconds + 60).returncode
        except subprocess.TimeoutExpired:
            code = "no end"
    text = (folder / "log.txt").read_text(errors="replace")
    frames = re.search(r"^presented (\d+)", text, re.M)
    problems = ["stopped: %s" % code] if code != 0 else []
    if "level: entering" not in text:
        problems.append("never entered")
    frozen = frozen_since(folder)
    if frozen is not None:
        problems.append("the picture stands still from second %d on" % frozen)
    problems += re.findall(r"^(?:sly2: the program died.*|at 0x.*)", text, re.M) + findings(text)
    if code not in (0, "no end") and not findings(text):
        problems += re.findall(r"^\d+\s+sly1\s+0x\w+ (.{1,100})", text, re.M)[1:7]
    return level, int(frames.group(1)) if frames else 0, problems


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("levels", nargs="*", default=LEVELS)
    parser.add_argument("--program", type=Path, required=True)
    parser.add_argument("--disc", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seconds", type=int, default=25)
    parser.add_argument("--together", type=int, default=6)
    arguments = parser.parse_args()
    arguments.out = arguments.out.resolve()
    failed = 0
    with concurrent.futures.ThreadPoolExecutor(arguments.together) as pool:
        for level, frames, problems in pool.map(lambda level: run(arguments, level), arguments.levels):
            failed += bool(problems)
            print("%s: %s, %d frames" % (level, "FAILED" if problems else "ok", frames), flush=True)
            for problem in problems:
                print("    %s" % problem)
    print("%d of %d levels without a problem" % (len(arguments.levels) - failed, len(arguments.levels)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
