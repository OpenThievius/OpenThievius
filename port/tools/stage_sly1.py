#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Stage the game code of sly1-decomp for a 64-bit host build and compile it.

    python3 port/tools/stage_sly1.py --source <sly1-decomp> --out <new directory> [--check]

Writes a copy of include/ and src/game/ under --out, with what docs/PORTING.md there says a port must change made on the copy; the
checkout is only read. `--check` compiles every unit for the host and lists what does not compile, where a pointer is cut to 32 bits and where a value is read unset.
"""
import argparse
import concurrent.futures
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "port" / "tools"))
import sly2_edit_blocks as edit_blocks  # noqa: E402

EDITS = ROOT / "port" / "sly1" / "edits"
HOST_INCLUDE = ROOT / "port" / "sly1" / "host" / "include"
# The libraries' plain C and C++, which the host compiles as it is; the host has services of its own for the others (port/sly1/host).
LIBRARY_UNITS = tuple("src/sdk/" + name for name in ("dma.c", "graph.c", "sort.cpp", "random.cpp", "substring.cpp", "char_class_table.c",
                                                      "library_state.c", "errno.c"))
VU_SECTION = "src/host_vu_section.cpp"
PROGRAM_LABEL = re.compile(r"^extern u8 (g_\w+)\[\];$", re.M)
STAGE_MARKER = ".sly1-stage"
# The headers of PS2 instructions, which the host's own replace.
REPLACED_HEADERS = ("fpu.h", "mul_wide.h", "varargs.h", "system.h")
FLAGS = ["-x", "c++", "-std=gnu++14", "-fno-strict-aliasing", "-fwrapv", "-fsigned-char", "-ffp-contract=off", "-fno-exceptions",
         "-fno-rtti", "-fno-delete-null-pointer-checks", "-fno-strict-return", "-ftrivial-auto-var-init=zero", "-fwritable-strings", "-ferror-limit=0", "-fno-color-diagnostics", "-Wno-everything"]
WARNINGS = ["-Wpointer-to-int-cast", "-Wint-to-pointer-cast", "-Wvoid-pointer-to-int-cast", "-Wreturn-type", "-Wuninitialized",
                  "-Wsometimes-uninitialized"]

ADDRESS_INTEGERS = "typedef s32 sptr;\ntypedef u32 uptr;\n"
LAYOUT_CHECK = re.compile(r"^typedef char check_\w+\s*\[[^;]*\];[ \t]*(?://[^\n]*)?$", re.M)
NAMED_RETURN = re.compile(r"^(?!\s*//)(?P<head>[^\n;{}/]*?(?P<type>[A-Za-z_][\w:]*)\s+[\w:]+\s*\((?:(?!//)[^;{}])*?\))\s*"
                          r"return\s+(?P<name>\w+)\s*\n\{(?P<body>.*?)^\}", re.M | re.S)
FILE_INLINE = re.compile(r"^inline (?=[^;{(]*\bTextBoxLayout::\w+\s*\()", re.M)
HELPER = re.compile(r"(?P<head>^[ \t]*(?:template <[^>]+> )?(?:static |inline )[^;{}()]*?(?P<name>\w+)\((?P<parameters>[^()]*)\)\s*)\{", re.M)


class StageError(Exception):
    pass


def block_end(text, opening):
    """The offset after the brace that closes the one at `opening`."""
    depth = 0
    for offset in range(opening, len(text)):
        depth += {"{": 1, "}": -1}.get(text[offset], 0)
        if depth == 0:
            return offset + 1
    raise StageError("a block is not closed")


def portable_vector_header(text):
    """include/vu0.h with each body of VU0 instructions replaced by a call of sly1_vu0's function of the same name."""
    output, position = [], 0
    particle_step = text.index("struct ParticleStep {")
    particle_end = block_end(text, text.index("{", particle_step))
    for match in HELPER.finditer(text):
        end = block_end(text, match.end() - 1)
        if match.start() < position or "__asm__" not in text[match.end():end]:
            continue
        name = match.group("name")
        if particle_step < match.start() < particle_end:
            name = "Particle" + name
        arguments = [re.search(r"(\w+)$", part.strip()).group(1) for part in match.group("parameters").split(",") if part.strip()]
        explicit = "<N>" if "template <int N>" in match.group("head") else ""
        returned = "" if re.search(r"\bvoid\b", match.group("head").split("(")[0]) else "return "
        output += [text[position:match.end()], " %ssly1_vu0::%s%s(%s); }" % (returned, name, explicit, ", ".join(arguments))]
        position = end
    result = "".join(output) + text[position:]
    if "__asm__" in result:
        raise StageError("include/vu0.h: a body of VU0 instructions was not replaced")
    return result.replace('#include "u128.h"\n', '#include "u128.h"\n#include "vu0_math.h"\n', 1)


def standard_named_returns(text):
    """g++ 2.95's `T F(args) return name {`: the name becomes a local that the body returns."""
    return NAMED_RETURN.sub(lambda match: "%s\n{\n    %s %s;%s    return %s;\n}" % (
        match.group("head"), match.group("type"), match.group("name"), match.group("body"), match.group("name")), text)


def stage_text(relative, text):
    if relative == "include/common.h":
        if text.count(ADDRESS_INTEGERS) != 1:
            raise StageError("include/common.h: the address integers are not where they were")
        text = text.replace(ADDRESS_INTEGERS, "typedef __INTPTR_TYPE__ sptr;\ntypedef __UINTPTR_TYPE__ uptr;\n")
        text = re.sub(r"#define offsetof\(.*", "#define offsetof(type, member) __builtin_offsetof(type, member)", text)
    elif relative == "include/vu0.h":
        text = portable_vector_header(standard_named_returns(text))
    text = standard_named_returns(text)
    text = FILE_INLINE.sub("", text)
    return LAYOUT_CHECK.sub("", text)


def apply_edits(unit, text, edits):
    """The unit's text with its edit file's blocks made; each must match exactly once."""
    for pattern, replacement, _ in edits:
        text, count = re.subn(pattern, replacement, text)
        if count != 1:
            raise StageError("%s: an edit matches %d times:\n%s" % (unit, count, pattern))
    return text


def stage(source, out):
    """Write the staged tree and return its units' paths relative to `out`."""
    if out.exists() and any(out.iterdir()) and not (out / STAGE_MARKER).exists():
        raise StageError("refusing to empty %s: it is not a staged tree" % out)
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    (out / STAGE_MARKER).write_text("written by port/tools/stage_sly1.py: it may be emptied by the next run\n")
    edits = edit_blocks.load(EDITS)
    for folder in ("include", "src/game"):
        for path in sorted((source / folder).rglob("*")):
            relative = path.relative_to(source).as_posix()
            if path.suffix not in (".h", ".cpp", ".c", ".inc") or (folder == "include" and path.name in REPLACED_HEADERS):
                continue
            target = out / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(stage_text(relative, apply_edits(relative, path.read_text(), edits.pop(relative, ()))))
    library = [*LIBRARY_UNITS, *sorted("src/libm/" + path.name for path in (source / "src" / "libm").glob("*.c"))]
    for relative in library:
        target = out / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(stage_text(relative, apply_edits(relative, (source / relative).read_text(), edits.pop(relative, ()))))
    stage_vector_programs(source, out)
    if edits:
        raise StageError("edits of files that are not staged: %s" % ", ".join(sorted(edits)))
    linked = (source / "link" / "us.txt").read_text().split("\n")
    return [line.strip() for line in linked if line.startswith("src/game/")] + library + [VU_SECTION]


def stage_vector_programs(source, out):
    """The vector units' microprograms, assembled by the checkout's own tool: the section as an array of the host's, its labels as places in
    it, and the labels of VU1's programs as their addresses in VU1's memory."""
    image, symbols = out / "vu_section.bin", out / "vu_symbols.tsv"
    subprocess.run([sys.executable, "-B", "tools/vu.py", "asm", "src/vu/section.vsm", "-o", str(image), "--symbols", str(symbols)],
                   cwd=source, check=True, stdout=subprocess.DEVNULL)
    values = {name: (int(value, 0), kind) for name, value, kind in (line.split("\t") for line in symbols.read_text().splitlines()
                                                     if line.startswith("g_"))}

    def label(match):
        value, kind = values[match.group(1)]
        return "#define %s (%s%#x)" % (match.group(1), "(u8*)(uptr)" if kind == "absolute" else "g_hostVuSection + ", value)
    header = out / "include" / "vu_programs.h"
    header.write_text(PROGRAM_LABEL.sub(label, header.read_text()).replace('#include "shapes.h"\n', '#include "shapes.h"\nextern u8 g_hostVuSection[];\n', 1))
    (out / VU_SECTION).write_text('#include "common.h"\nextern u8 g_hostVuSection[];\nu8 g_hostVuSection[] __attribute__((aligned(16))) = {%s};\n'
                                  % ",".join(map(str, image.read_bytes())))


def compiler(unit):
    return ["clang", "-x", "c", *FLAGS[3:]] if unit.endswith(".c") else ["clang++", *FLAGS]


def compile_unit(out, unit, extra):
    command = [*compiler(unit), *extra, "-I", str(HOST_INCLUDE), "-Iinclude", "-Isrc", unit]
    return unit, subprocess.run(command, cwd=out, capture_output=True, text=True)


DIAGNOSTIC = re.compile(r"^(?P<file>[^:\n]+):(?P<line>\d+):\d+: (?P<kind>(?:fatal )?error|warning): (?P<message>.*)$", re.M)


def check(out, units):
    """Compile every unit, syntax only, and print the distinct diagnostics."""
    with concurrent.futures.ThreadPoolExecutor(os.cpu_count() or 4) as pool:
        results = list(pool.map(lambda unit: compile_unit(out, unit, ["-fsyntax-only", *WARNINGS]), units))
    found = {"error": {}, "warning": {}}
    for _, result in results:
        for match in DIAGNOSTIC.finditer(result.stderr):
            kind = "warning" if match.group("kind") == "warning" else "error"
            found[kind][(match.group("file"), int(match.group("line")), match.group("message"))] = True
    for kind in ("warning", "error"):
        for file, line, message in sorted(found[kind]):
            print("%s: %s:%d: %s" % (kind, file, line, message))
    failed = [unit for unit, result in results if result.returncode]
    print("%d of %d units compile; %d errors, %d warnings of pointer width and unset values"
          % (len(units) - len(failed), len(units), len(found["error"]), len(found["warning"])))
    return not failed


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--check", action="store_true")
    arguments = parser.parse_args()
    try:
        units = stage(arguments.source.resolve(), arguments.out.resolve())
    except StageError as error:
        sys.exit("error: %s" % error)
    print("%d units staged" % len(units))
    return 0 if not arguments.check or check(arguments.out.resolve(), units) else 1


if __name__ == "__main__":
    sys.exit(main())
