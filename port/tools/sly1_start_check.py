#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Start a built Sly 1 program without a disc and check that it loads and says that it needs one.

    python3 port/tools/sly1_start_check.py PROGRAM

Sly 1 reads its first level before it draws anything, so without a disc there is no frame to see: this catches a program that does not load,
whose constructors stop, or that crashes as it leaves. The games' own code runs in level_sweep_sly1.py, which needs a disc. Exits 1 when it fails.
"""
import argparse
import os
import subprocess
import sys

NO_DISC = "no disc image"
NO_DISC_STATUS = 2


def problems(status, output):
    """What is wrong with a run without a disc that ended with `status` (None: it did not end) and printed `output`."""
    found = []
    if status is None:
        found.append("it did not end by itself")
    elif status != NO_DISC_STATUS:
        found.append("it ended with %d" % status)
    if NO_DISC not in output:
        found.append("it did not say that it needs a disc")
    return found


def run(program):
    environment = {name: value for name, value in os.environ.items() if not name.startswith("SLY1_")}  # no disc named there
    try:
        done = subprocess.run([program], env=environment, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
    except subprocess.TimeoutExpired as stopped:
        return None, (stopped.stdout or b"").decode(errors="replace")
    return done.returncode, done.stdout.decode(errors="replace")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("program")
    status, output = run(os.path.abspath(parser.parse_args(argv).program))
    found = problems(status, output)
    if found:
        print("%s\nThe program does not start: %s" % (output[-4000:], "; ".join(found)))
        return 1
    print("ok: the program loads and asks for a disc")
    return 0


if __name__ == "__main__":
    sys.exit(main())
