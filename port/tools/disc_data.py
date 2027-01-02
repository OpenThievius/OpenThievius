# SPDX-License-Identifier: AGPL-3.0-or-later
"""The globals the program fills from the player's disc.

The decompilation reads some of the executable's data by address and does not define it: single constants (`extern const float
D_FLT_002BF730;`), light and colour records, strings, and all of the VU1 microprograms. The host's link closes with zero-filled
stand-ins for them (link_report.write_stubs). This module lists the stand-ins that are plain numbers or text, whose bytes mean the
same on a host, with their retail address and size; the program copies them out of the boot executable of the disc it runs
(port/sly2/host/disc_data.cpp), so no byte of the game is in the repository or in the build.

The artwork in the executable, which the decompilation leaves out (the built-in fonts' pictures, the loading logo), is made of such stand-ins
too (stage_sly2.without_empty_tables). The executable has no table of the fonts' colours: its startup code stores them one byte at a time, and the program reads them out of those instructions (BUILT_BY_CODE).

A stand-in declared as a pointer, or as a structure that may hold one, is left as zeros: retail's words would not fit a host's layout.
The microprograms are one block here as in the executable, since the game takes a program's size from the distance between two names.
Standard library only.
"""

import bisect
import re
from pathlib import Path

MICROCODE_FIRST = "RO_00259DF0"  # the VIF packets with the VU1 microprograms, up to the end of the last one
MICROCODE_END = "RO_00262320"
MICROCODE_NAME = re.compile(r"RO_002[56][0-9A-F]{4}")
MICROCODE_BLOCK = "sly2_host_microcode"

# types whose bytes are the same on a host: numbers, text, and the records of floats alone (clq.h, lm.h)
BYTE_TYPES = frozenset(("char", "unsigned char", "signed char", "u8", "s8", "u16", "s16", "short", "unsigned short", "float", "f32", "s64", "u64", "QW",
                        "VECTOR", "CLQ", "LM", "Text8", "Text9", "QUADWORD", "LOGOVERTEX", "LOGOTRI"))
WORD_TYPES = frozenset(("int", "unsigned int", "unsigned", "s32", "u32"))  # may hold an address: the program checks before it copies

# {retail address of a table: (its bytes, the function whose instructions store them, that function's bytes)}
BUILT_BY_CODE = {0x29A7C0: (0x40, 0x1147D8, 0x2E4),  # the first font's 16 colours, InitStaticBitmapA
                 0x2A2900: (0x400, 0x114AE0, 0x1E18)}  # the second font's 256, InitStaticBitmapB
GENERATED_VALUES = re.compile(r'^#include "\.\./build/retail/(?:\w+/)?(\w+)\.inc"', re.MULTILINE)

STAND_IN = re.compile(r"^unsigned char (\w+)\[0x([0-9A-F]+)\] __attribute__\(\(aligned\(16\)\)\);$", re.MULTILINE)
DECLARATION = re.compile(r"\bextern\s+(?:\"C\"\s+)?((?:(?:const|volatile|struct|unsigned|signed)\s+)*\w+)\s*([^;{}()]*);")
DECLARATOR = re.compile(r"(\**)\s*(?:const\s+)?(\w+)\s*(?:\[[^\]]*\]\s*)*$")
COMMENT = re.compile(r"//[^\n]*|/\*.*?\*/", re.DOTALL)


def generated_tables(source):
    """The tables whose values the decompilation generates from an executable and does not hold: each must be filled from the disc."""
    return {name for path in (source / "src").rglob("*.c*") for name in GENERATED_VALUES.findall(path.read_text(errors="replace"))}


def declared_types(texts, names):
    """{name: {type}} of the `extern` declarations of `names`; a pointer's type ends with `*`."""
    types = {}
    for text in texts:
        for match in DECLARATION.finditer(COMMENT.sub("", text)):
            for declarator in match[2].split(","):
                found = DECLARATOR.search(declarator.strip())
                if found and found[2] in names:
                    base = " ".join(word for word in match[1].split() if word not in ("const", "volatile", "struct"))
                    types.setdefault(found[2], set()).add(base + found[1])
    return types


def retail_size(address, ordered):
    """The bytes from an address to the next address the decompilation names, 0 when it is the last."""
    following = bisect.bisect_right(ordered, address)
    return ordered[following] - address if following < len(ordered) else 0


def join_microcode(text, address_of):
    """(text, names): the stand-ins of the microprograms as one block with each name at its retail offset."""
    names = [name for name, _ in STAND_IN.findall(text) if MICROCODE_NAME.fullmatch(name)]
    if MICROCODE_FIRST not in names or MICROCODE_END not in names:
        return text, []
    first, end = address_of(MICROCODE_FIRST), address_of(MICROCODE_END)
    inside = [name for name in names if first <= address_of(name) <= end]
    lines = [line for line in text.splitlines() if not ((match := STAND_IN.match(line)) and match[1] in inside)]
    lines += ["", "/* The VU1 microprograms, one block: a program's size is the distance between two of these names. */",
              "#if defined(__APPLE__)", '#define SLY2_DATA_LABEL(name) "_" name', "#else", "#define SLY2_DATA_LABEL(name) name", "#endif",
              "unsigned char %s[0x%X] __attribute__((aligned(16)));" % (MICROCODE_BLOCK, end - first + 16)]
    for name in inside:
        lines.append('__asm__(".globl " SLY2_DATA_LABEL("%s") "\\n.set " SLY2_DATA_LABEL("%s") ", " SLY2_DATA_LABEL("%s") "+%d");'
                     % (name, name, MICROCODE_BLOCK, address_of(name) - first))
    return "\n".join(lines) + "\n", inside


def write_table(stubs_path, texts, address_of, known_addresses):
    """Joins the microprograms in the stubs file and appends the table disc_data.cpp reads. Returns the names in the table.

    texts: the staged source, for the types; address_of(name): a global's retail address or None; known_addresses: every address the
    decompilation names."""
    text, microcode = join_microcode(Path(stubs_path).read_text(), address_of)
    rooms = {name: int(size, 16) for name, size in STAND_IN.findall(text) if name != MICROCODE_BLOCK}
    addresses = {name: address for name in rooms if (address := address_of(name))}
    ordered = sorted(set(known_addresses) | set(addresses.values()))
    types = declared_types(texts, set(addresses))
    rows = []
    if microcode:
        first = address_of(MICROCODE_FIRST)
        rows.append((MICROCODE_BLOCK, first, address_of(MICROCODE_END) - first, 0, 0, 0))
    for name, address in sorted(addresses.items(), key=lambda item: item[1]):
        if address in BUILT_BY_CODE:
            size, code, code_size = BUILT_BY_CODE[address]
            rows.append((name, address, size, 0, code, code_size))
            continue
        size = min(retail_size(address, ordered), rooms[name])
        if not size or not types.get(name) or not types[name] <= BYTE_TYPES | WORD_TYPES:
            continue
        rows.append((name, address, size, 0 if types[name] <= BYTE_TYPES else 1, 0, 0))
    lines = ["", "/* What the program copies from the boot executable of the player's disc (host/disc_data.h). */", '#include "disc_data.h"',
             "const Sly2DiscDatum sly2_host_disc_data[] = {"]
    lines += ["    {%s, 0x%X, 0x%X, %d, 0x%X, 0x%X}," % row for row in rows]
    lines += ["    {0, 0, 0, 0, 0, 0}", "};", ""]
    Path(stubs_path).write_text(text + "\n".join(lines))
    return [row[0] for row in rows]
