# SPDX-License-Identifier: AGPL-3.0-or-later
"""Run the test modules that need the source of Sly 2, several at once: each builds parts of the game, which takes minutes.

    OPENTHIEVIUS_SOURCE_SLY2=<sly2-decomp> python3 tests/run_game_code.py [--jobs N]

Without the source these tests are skipped by `unittest discover`, and say nothing. Here the source must be there. Prints the output of each
module that fails, and a line for each module.

game_code_known_failures.txt names the tests that fail already. They run too: exits 1 when another test fails, and when one of them no longer
does, so that it leaves the list. That list is to become empty, never longer.
"""
import argparse
import concurrent.futures
import os
import re
import subprocess
import sys
import time
from pathlib import Path

TESTS = Path(__file__).resolve().parent
KNOWN = TESTS / "game_code_known_failures.txt"
FAILURE = re.compile(r"^(?:ERROR|FAIL): (?:test_\w+|setUpClass) \(([\w.]+)\)", re.MULTILINE)
MARK = "a sly2-decomp checkout"  # what the modules say they need when they skip


def modules():
    """The test modules that skip without the source, and the one that refuses to run without what they need."""
    return sorted(path.name for path in TESTS.glob("test_*.py") if MARK in path.read_text() or path.name == "test_sly2_gaps.py")


def failures_of(module, status, output):
    """The names of the tests that failed in a module's output; the module itself when it ended badly without naming one."""
    names = set(FAILURE.findall(output))
    return names or ({module[:-len(".py")]} if status else set())


def verdict(failed, known):
    """What is wrong with the failures of a run, as sentences: those that are new, and the known ones that are gone."""
    return (["fails, and did not before: %s" % name for name in sorted(failed - known)]
            + ["passes now, take it off %s: %s" % (KNOWN.name, name) for name in sorted(known - failed)])


def run(module):
    started = time.monotonic()
    done = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", str(TESTS), "-p", module], cwd=TESTS.parent, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, errors="replace", env=dict(os.environ, OPENTHIEVIUS_TEST_GAME_CODE="1"))
    return module, done.returncode, done.stdout, time.monotonic() - started


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) // 2), help="modules at once (each uses several processors)")
    arguments = parser.parse_args()
    failed = set()
    with concurrent.futures.ThreadPoolExecutor(arguments.jobs) as pool:
        for future in concurrent.futures.as_completed([pool.submit(run, module) for module in modules()]):
            module, status, output, seconds = future.result()
            last = (output.strip().splitlines() or ["no output"])[-1]
            failed |= failures_of(module, status, output)
            if status:
                print("===== %s\n%s" % (module, output[-12000:]))
            print("%s %s, %d s: %s" % ("FAILED" if status else "ok    ", module, seconds, last), flush=True)
    wrong = verdict(failed, set(KNOWN.read_text().split()))
    print("\n".join(wrong) or "ok: %d known failures and no other" % len(failed))
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
