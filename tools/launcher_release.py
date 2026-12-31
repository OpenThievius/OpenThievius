#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The version of a launcher release and the manifest its updater reads (docs/launcher/RELEASING.md).

    python3 tools/launcher_release.py version [--tag launcher-vX.Y.Z]
    python3 tools/launcher_release.py manifest --version V --url URL --signature FILE [--notes FILE] --out latest.json

`version` prints the version and writes it into launcher/tauri.conf.json, for the build that follows; never commit that. With the tag of a stable
release it is the one already there. Without, it is a development build of the next patch, numbered by the minutes since 2025: the build
started last is always the newest, whatever its branch.
"""
import argparse
import datetime
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIGURATION = ROOT / "launcher" / "tauri.conf.json"
TAG_PREFIX = "launcher-v"
PLATFORM = "linux-x86_64"
NUMBERED_FROM = datetime.datetime(2025, 1, 1, tzinfo=datetime.timezone.utc)


def development_version(version, now):
    major, minor, patch = version_numbers(version)
    return "%d.%d.%d-dev.%d" % (major, minor, patch + 1, (now - NUMBERED_FROM) // datetime.timedelta(minutes=1))


def version_numbers(version):
    found = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", version)
    if not found:
        raise ValueError("%s is not a version like 1.2.3" % version)
    return tuple(int(number) for number in found.groups())


def stable_version(version, tag):
    version_numbers(version)
    if tag != TAG_PREFIX + version:
        raise ValueError("the tag %s is not for the version in tauri.conf.json, %s" % (tag, version))
    return version


def release_version(configuration, tag, now):
    """The version to build. A launcher without the public key could never be updated, so there is no release of one."""
    if not configuration["plugins"]["updater"]["pubkey"]:
        raise ValueError("tauri.conf.json has no public key for updates (docs/launcher/RELEASING.md, \"The key\")")
    version = configuration["version"]
    return stable_version(version, tag) if tag else development_version(version, now)


def manifest(version, url, signature, notes, now):
    return {"version": version, "notes": notes.strip(), "pub_date": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "platforms": {PLATFORM: {"url": url, "signature": signature.strip()}}}


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    version = commands.add_parser("version")
    version.add_argument("--tag", help="the tag of a stable release")
    written = commands.add_parser("manifest")
    written.add_argument("--version", required=True)
    written.add_argument("--url", required=True)
    written.add_argument("--signature", required=True, type=Path)
    written.add_argument("--notes", type=Path)
    written.add_argument("--out", required=True, type=Path)
    arguments = parser.parse_args()
    now = datetime.datetime.now(datetime.timezone.utc)
    if arguments.command == "manifest":
        notes = arguments.notes.read_text() if arguments.notes else ""
        content = manifest(arguments.version, arguments.url, arguments.signature.read_text(), notes, now)
        arguments.out.write_text(json.dumps(content, indent=2) + "\n")
        return
    configuration = json.loads(CONFIGURATION.read_text())
    try:
        configuration["version"] = release_version(configuration, arguments.tag, now)
    except ValueError as error:
        sys.exit(str(error))
    CONFIGURATION.write_text(json.dumps(configuration, indent=2, ensure_ascii=False) + "\n")
    print(configuration["version"])


if __name__ == "__main__":
    main()
