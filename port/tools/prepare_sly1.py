#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Make the playable Sly 1 program from its source, in one command: what the launcher runs behind its main button.

    python3 port/tools/prepare_sly1.py --out DIRECTORY

Gets the source of sly1-decomp at the revision the port is made for (games/sly1/game.json, project.port_revision) into DIRECTORY/source,
builds it in DIRECTORY/build, which a later build starts from, and leaves DIRECTORY/sly1. An earlier program stays in place until the new one
is ready. OPENTHIEVIUS_SOURCE_SLY1 names another checkout to build instead. Nothing of a disc goes into the program: it reads the player's own
while it runs.

The lines for the launcher are those of prepare_sly2.py.
"""
import os
from pathlib import Path

import build_sly1
import prepare_sly2
from prepare_sly2 import tell

SOURCE_ENVIRONMENT = "OPENTHIEVIUS_SOURCE_SLY1"


def source_for(out):
    """The checkout to build: the one the environment names, or the port's revision, fetched."""
    if os.environ.get(SOURCE_ENVIRONMENT):
        return Path(os.environ[SOURCE_ENVIRONMENT]).resolve()
    details = prepare_sly2.project("sly1")
    tell("step", "Getting the game's source code")
    prepare_sly2.fetch_source(out / "source", details["repository"], details["port_revision"])
    return out / "source"


def prepare(out):
    out.mkdir(parents=True, exist_ok=True)
    source = source_for(out)
    tell("step", "Compiling the game")
    program = build_sly1.build(source, out / "build", progress=lambda percent: tell("percent", percent))
    tell("step", "Finishing")
    prepare_sly2.install(program, out / "sly1")
    tell("program", out / "sly1")


if __name__ == "__main__":
    prepare_sly2.run(__doc__.split("\n")[0], prepare)
