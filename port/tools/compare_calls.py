#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Find where two runs of the port part ways, from the logs of every call the game made (host/call_trace.cpp, SLY2_CALLS_LOG).

    python3 port/tools/compare_calls.py FIRST.log FIRST.names SECOND.log SECOND.names [--through FUNCTION]

NAMES is what `nm PROGRAM` prints. Build both programs with SLY2_TRACE_CALLS=1 and give both runs the same input script. Only the game's own
thread is compared: the one that calls --through (StartupAll).
"""
import argparse
import array
import bisect
import collections
import re
from pathlib import Path

HOOK = "__cyg_profile_func_enter"
CONTEXT = 12
DETOUR, ALIKE = 12, 8
# what the timer interrupts call, at another moment in every run
INTERRUPTS = {"VBlankS_Interrupt", "VBlankE_Interrupt", "HandleTimerInterrupt", "MemoryBarrier", "EnableInterrupts", "DisableInterrupts"}
# what one system calls and the other computes in place
IN_PLACE = {"sqrtf", "__ieee754_sqrtf", "func_0024A0C0", "floorf", "CopyQuadwords"}


def without_arguments(name):
    """A function's name without its C++ argument types: some (va_list) are spelled differently on each system."""
    nested = re.match(r"_ZN[LK]*", name)
    at = nested.end() if nested else 3 if name.startswith("_ZL") else 2 if name.startswith("_Z") else None
    parts = []
    while at is not None and (length := re.match(r"\d+", name[at:])):
        start = at + length.end()
        at = start + int(length[0])
        parts.append(name[start:at])
        if not nested:
            break
    return "::".join(parts) or name


def read_names(path):
    """([address], [name]) of the functions in what nm printed, sorted, without the underscore macOS puts before each."""
    rows = [line.split(maxsplit=2) for line in Path(path).read_text().splitlines()]
    rows = sorted((int(row[0], 16), row[2]) for row in rows if len(row) == 3 and row[1] in "tTwW")
    if not any(name == HOOK for _, name in rows):
        rows = [(address, name.removeprefix("_")) for address, name in rows]
    return [address for address, _ in rows], [name for _, name in rows]


def read_calls(log, names, through):
    """The names of the functions one thread called, in order."""
    addresses, labels = names
    hook = addresses[labels.index(HOOK)]
    words = array.array("I", Path(log).read_bytes())
    end = len(words)
    while end and words[end - 1] == 0:
        end -= 1
    by_distance = {}

    def name_of(word):
        distance = word & 0x0FFFFFFF
        if distance not in by_distance:
            address = hook + (distance - 0x10000000 if distance & 0x08000000 else distance)
            by_distance[distance] = without_arguments(labels[bisect.bisect_right(addresses, address) - 1])
        return by_distance[distance]

    threads = collections.defaultdict(list)
    for word in words[:end]:
        threads[word >> 28].append(word)
    for calls in threads.values():
        named = [name_of(word) for word in calls]
        if through in named:
            named = [name for name in named[named.index(through):] if name not in INTERRUPTS | IN_PLACE]
            # a constructor is two calls on macOS and one on Linux: calls that repeat the one before count once
            return [name for index, name in enumerate(named) if index == 0 or name != named[index - 1]]
    raise SystemExit("%s: no thread calls %s" % (log, through))


def first_difference(first, second):
    """Where the lists part for good, and the detours before it: ((place in the first, in the second), Counter of the calls only one of them made).
    A detour is at most DETOUR calls after which both lists go on alike for ALIKE calls (a square root that one compiler computes in place)."""
    one = other = 0
    detours = collections.Counter()
    while one < len(first) and other < len(second):
        if first[one] == second[other]:
            one, other = one + 1, other + 1
            continue
        for total in range(1, DETOUR + 1):
            skip = next((skip for skip in range(total + 1)
                         if first[one + skip:one + skip + ALIKE] == second[other + total - skip:other + total - skip + ALIKE] != []), None)
            if skip is not None:
                break
        else:
            break
        detours[(" ".join(first[one:one + skip]) or "-", " ".join(second[other:other + total - skip]) or "-")] += 1
        one, other = one + skip, other + total - skip
    return (one, other), detours


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for name in ("first_log", "first_names", "second_log", "second_names"):
        parser.add_argument(name)
    parser.add_argument("--through", default="StartupAll", help="the function that marks the game's thread, where the comparison starts")
    arguments = parser.parse_args()
    first = read_calls(arguments.first_log, read_names(arguments.first_names), arguments.through)
    second = read_calls(arguments.second_log, read_names(arguments.second_names), arguments.through)
    (one, other), detours = first_difference(first, second)
    print("%d and %d calls; they part at call %d and %d" % (len(first), len(second), one, other))
    for (only_first, only_second), count in detours.most_common(CONTEXT * 2):
        print("  detour, %d times: %s | %s" % (count, only_first, only_second))
    print("before:", *first[max(0, one - CONTEXT * 2):one], sep="\n    ")
    print("then the first:", *first[one:one + CONTEXT], sep="\n    ")
    print("and the second:", *second[other:other + CONTEXT], sep="\n    ")


if __name__ == "__main__":
    main()
