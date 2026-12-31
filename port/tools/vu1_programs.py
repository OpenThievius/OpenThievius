# SPDX-License-Identifier: AGPL-3.0-or-later
"""The VU1 microprograms of the game, from their source in sly2-decomp (src/vu/*.vsm) to C++ for the build (vu1_translate.cpp).

The game still uploads the programs of the player's disc: a translated one runs in place of an upload with the same instructions, and the
interpreter (port/sly2/host/vu1.cpp) runs every other."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
HOST = ROOT / "port" / "sly2" / "host"
ASSEMBLER = Path("scripts") / "vu" / "vuasm.py"
# The instructions the game starts each program at (MSCAL), seen while it runs. A start that is not here is interpreted.
STARTS = {"renderer": (0, 1476, 1485, 1494, 1501, 1503, 1520, 1529, 1643, 1733, 1781, 1878), "shadow": (0, 802, 845, 852, 905), "blip": (0, 270),
          "outline": (0, 231, 254), "movie": (0, 6, 12, 18, 24, 32, 40, 202)}


def assemble(source, name, directory):
    """The instructions of src/vu/NAME.vsm in the sly2-decomp checkout `source`, by its own assembler."""
    result = Path(directory) / (name + ".bin")
    subprocess.run([sys.executable, "-B", str(source / ASSEMBLER), "assemble", str(source / "src" / "vu" / (name + ".vsm")), str(result)],
                   check=True, stdout=subprocess.DEVNULL)
    return result.read_bytes()


def write_translation(source, directory, compiler=("clang++", "-std=c++20")):
    """Writes DIRECTORY/vu1_translated.cpp for the programs of a sly2-decomp checkout."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    translate([assemble(Path(source), name, directory) for name in STARTS], list(STARTS.values()), directory / "vu1_translated.cpp", compiler)


def translate(programs, starts, result, compiler=("clang++", "-std=c++20")):
    directory = Path(result).parent
    translator = directory / "vu1_translate"
    subprocess.run([*compiler, "-O1", "-w", "-ffp-contract=off", "-I", str(HOST), str(ROOT / "port" / "tools" / "vu1_translate.cpp"), str(HOST / "vu1.cpp"),
                    "-o", str(translator)], check=True)
    arguments = []
    for number, (program, addresses) in enumerate(zip(programs, starts)):
        path = directory / ("vu1_program_%d.bin" % number)
        path.write_bytes(program)
        arguments += [str(path), ",".join(str(address * 8) for address in addresses)]
    with open(result, "w") as handle:
        subprocess.run([str(translator), *arguments], stdout=handle, stderr=subprocess.DEVNULL, check=True)
