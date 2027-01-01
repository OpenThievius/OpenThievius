#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a build of the whole Sly 2 program left out, against the list of what it is known to leave out.

    python3 port/tools/sly2_gaps.py check GAPS     # GAPS: the gaps.txt a build left; exits 1 when it is not the known list
    python3 port/tools/sly2_gaps.py accept GAPS    # make it the known list (port/sly2/known_gaps.txt)

A build goes on without a unit that does not compile, and puts a trap in place of each function nothing defines: the game stops when it
calls one. Each line names one such gap:

    edits UNIT               the host edits of the unit no longer match its source, so none of them is applied
    unit UNIT                the unit does not compile
    functions UNIT COUNT     so many functions of the unit do not compile
    trap FUNCTION            no code for the function

The known list is that of the Linux build, the one that is released. A gap that is closed leaves the list too, so it cannot come back unseen.
"""
import argparse
import re
import sys
from pathlib import Path

NAME = "gaps.txt"
KNOWN = Path(__file__).resolve().parent.parent / "sly2" / "known_gaps.txt"
TRAP = re.compile(r'sly2_host_trap\("([^"]+)"\)')


def lines_of(skipped_edits, left_out_functions, failed_units, stubs):
    """The sorted lines of a build: the units whose edits do not apply, {unit: functions left out}, the units that do not compile and
    the text of the generated traps."""
    return sorted({"edits %s" % unit for unit in skipped_edits}
                  | {"functions %s %d" % (unit, count) for unit, count in left_out_functions.items() if count}
                  | {"unit %s" % unit for unit in failed_units}
                  | {"trap %s" % name for name in TRAP.findall(stubs)})


def write(path, lines):
    Path(path).write_text("".join(line + "\n" for line in lines))


def read(path):
    return Path(path).read_text().splitlines()


def differences(found, known):
    """(gaps that are new, known gaps that are closed), sorted."""
    return sorted(set(found) - set(known)), sorted(set(known) - set(found))


def check(path, known_path=KNOWN):
    new, closed = differences(read(path), read(known_path))
    for line in new:
        print("new gap: %s" % line)
    for line in closed:
        print("closed, still in the list: %s" % line)
    if new or closed:
        print("The build does not leave out what %s says. Close the new gaps, or if the change is meant: "
              "python3 port/tools/sly2_gaps.py accept %s" % (known_path.name, path))
        return 1
    print("ok: the %d known gaps and no other" % len(read(known_path)))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("action", choices=("check", "accept"))
    parser.add_argument("gaps", type=Path)
    arguments = parser.parse_args(argv)
    if arguments.action == "accept":
        write(KNOWN, read(arguments.gaps))
        return 0
    return check(arguments.gaps)


if __name__ == "__main__":
    sys.exit(main())
