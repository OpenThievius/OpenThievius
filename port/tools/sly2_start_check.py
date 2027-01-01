#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Start a built Sly 2 program without a disc, a window or a graphics card, and check that the game's own code runs.

    python3 port/tools/sly2_start_check.py PROGRAM [--seconds 8]

Without a disc the game still sets itself up, prints its name and draws its first frames. That needs the program to load, its constructors
to run and the display to work, so a build that stops there is caught without anything of the game's data. Exits 1 when it does not get there.
"""
import argparse
import os
import re
import subprocess
import sys

TITLE = "Sly 2: Band of Thieves"


def problems(status, output):
    """What is wrong with a run that ended with `status` (None: it did not end) and printed `output`."""
    found = []
    if status is None:
        found.append("it did not end by itself")
    elif status != 0:
        found.append("it ended with %d" % status)
    if TITLE not in output:
        found.append("the game did not print its name")
    presented = re.search(r"^presented (\d+)$", output, re.MULTILINE)
    if not presented or int(presented[1]) == 0:
        found.append("no frame was shown")
    return found


def run(program, seconds):
    # a card or mods of the player's, or a disc named in the environment, are not for this
    environment = {name: value for name, value in os.environ.items() if not name.startswith("SLY2_")}
    environment.update(SDL_VIDEODRIVER="offscreen", LIBGL_ALWAYS_SOFTWARE="1")
    try:
        done = subprocess.run([program, "--no-mods", "--seconds", str(seconds)], env=environment, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              timeout=seconds + 60)
    except subprocess.TimeoutExpired as stopped:
        return None, (stopped.stdout or b"").decode(errors="replace")
    return done.returncode, done.stdout.decode(errors="replace")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("program")
    parser.add_argument("--seconds", type=int, default=8)
    arguments = parser.parse_args(argv)
    status, output = run(os.path.abspath(arguments.program), arguments.seconds)
    found = problems(status, output)
    if found:
        print("%s\nThe program does not start: %s" % (output[-4000:], "; ".join(found)))
        return 1
    print("ok: the game's code runs and shows frames")
    return 0


if __name__ == "__main__":
    sys.exit(main())
