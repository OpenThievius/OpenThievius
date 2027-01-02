# SPDX-License-Identifier: AGPL-3.0-or-later
"""Stage the host-ready part of sly2-decomp for the native port's 64-bit build.

    python3 port/tools/stage_sly2.py --source DIR --out DIR [--check] [--json]

The decompilation is never edited (docs/port/DESIGN.md). This copies what a host compiler can take
into <out>/staged/ and rewrites the copy, the way compile_decomp_host32.py does for Sly 1. It is a
skeleton: it stages only the plain C of `sly2.py hostable` and says what it left out and why.

Selection. A source file is staged when every matched function it holds is plain or uses only the
shared inline-assembly helpers (`sly2.py hostable`: plain, helper-vu, helper-mmi, helper-system) and it
carries no assembly of its own. A file holding a function that is also a blocker is left out.

Data. The source files of src/ that hold no matched function (src/data and src/rodata: the globals and
literals the decompilation defines in C) are staged too, since the code refers to them; a link has nothing to
resolve those names with otherwise. The same rule about assembly of their own applies.

Rewrites, each keyed to the text it expects and refusing to run when that text is gone:

    types.h        sptr and uptr become as wide as a pointer (docs/PORTING.md in sly2-decomp)
    padding        a member that pads to a retail offset from sizeof of its base, `u8 pad[0x184 -
                   sizeof(SO)];`, is dropped: the host's base is larger, so the array would have a
                   negative size, and nothing may rely on retail's offsets there
    assertions     a `typedef char check_X[...]` layout assertion is dropped from the headers: it asserts retail's
                   layout, which a host does not have (some are behind `__mips__`, some are not), and the
                   macros SLY2_SIZE_CHECK and SLY2_OFFSET_CHECK, which only lo.h defines and only for the EE,
                   are defined empty in types.h so the headers that use them still compile
    include_asm.h  INCLUDE_ASM(address), which marks a function not matched yet for the decompilation's own build to
                   fill in with assembly, becomes empty: the function is then a missing symbol, not an assembler error
    source files   small mechanical fixes of what clang rejects and gcc 2.95 took, each on plain operands or one named
                   function and counted in the report: GCC's `a <? b` and `a >? b` become conditionals, a call of
                   fabsf or strcpy with no declaration gets one, `operator new(unsigned int, ...)` takes a size_t, and the
                   game's own `main` is renamed sly2_game_main so it cannot clash with the port's
    macros         the decompilation names where the console's addresses enter its code (include/ee.h: EE_REGISTER, DMA_ADDRESS, EE_PHYSICAL,
                   EE_UNCACHED; include/alloc.h: EE_MEMORY_END), each defined as the plain cast under #ifndef. The staged types.h
                   includes include/sly2_host_ee.h, which defines them for the host: a register is the same place in a block of
                   host memory (SLY2_MMIO, sly2_host_mmio.h, that port/sly2/host/mmio.cpp gives its behaviour), a DMA address is
                   the synthetic 31-bit address of port/sly2/host/dma_address.h, the uncached alias is the pointer itself and the
                   end of memory is the end of the host heap
    registers      what the macros do not cover: a cast of a constant in the register space (`(DMACHANNEL *)0x10008000` in the
                   table of the DMA channels, older sources' `*(volatile u32 *)0x1000F590`) becomes the same place in the host block
                   (`SLY2_MMIO(0x10008000)`), and the DMA channel handles older sources keep in ints become pointers
    handlers       the interrupt handlers VBlankS_Interrupt and ResetGs, which the decompilation lists as blockers (retail ends them
                   with `sync; ei`, which the shared helpers MemoryBarrier and EnableInterrupts stand for), are counted as plain:
                   the host kernel calls a handler as a function, and their file (the game's GS and frame code) is staged
    allocator      the game's heap allocator (src/memcard-memory) is typed by the team; staging only unifies the names retail spells
                   with the address of the caller's file (g_2f6384_1AE168), takes the start of its range from
                   port/sly2/host/heap.cpp (one registered block) and drops its stubs malloc and free (they return 0 and nothing, and on
                   a host would replace the C library's); all the edits apply or none does (TYPED_EDITS)
    font pictures  the pixels and colours of the built-in fonts are declared and not defined: the program fills them from the
                   player's disc (disc_data.py), so that no build holds the game's artwork (FONT_PICTURES)
    sound library  989snd's client (the transport that batches commands to the IOP and reads their results, and the data it keeps
                   them in) is left out: port/sly2/host/sound_services.cpp answers the commands, and the game's own
                   wrappers that only pack a command (snd_PlaySoundVolPanPMPB, snd_SetMasterVolume, ...) stay
    varargs        a variadic function's `__builtin_next_arg(last) - N` (a char * to the first 8-byte slot of the EE's register
                   save area, which the printf core, the save path builder and the splice list read) becomes the slots built
                   from the host's own va_list (port/sly2/host/varargs.cpp): by parsing the format string where a format
                   follows, otherwise as pointer-sized slots
    helper headers include/ps2inline.h, vu0inline.h and vu0class.h are the checkout's own: they carry host forms (ordinary
                   host floats) beside the console's. Only include/include_asm.h is replaced by the port's
    refused code   a function that a host compiler refuses (a pointer cut to 32 bits, a VU0 microprogram) becomes a declaration,
                   so the rest of its whole-file unit builds; the build lists how many of each unit it left out

Drafts. A retail function that is still assembly and has a near-miss C draft in nonmatching/ (HOST_DRAFT_UNITS:
sceGsSetDefClear and sceGsSetDefDispEnv, which StartupGs reaches through sceGsSetDefDBuff) is staged from the draft
in the function's place, until the decompilation matches it. The draft is not verified against retail.

--check compiles every staged unit syntax-only with Clang for x86-64 without `__mips__`, which is the
condition a real host build has (the layout assertions are behind it), and lists what still fails.
"""

import argparse
import collections
import concurrent.futures
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sly2  # noqa: E402
import unit_views  # noqa: E402
import width_debt  # noqa: E402
import address_tables  # noqa: E402
import c_views  # noqa: E402
import forwarded_arguments  # noqa: E402
import jt_parts  # noqa: E402
import pointer_words  # noqa: E402
import object_arguments  # noqa: E402
import result_conventions  # noqa: E402
import split_globals  # noqa: E402
import sly2_edit_blocks  # noqa: E402

TYPES_HEADER = "include/types.h"
NARROW_ADDRESS_INTEGERS = "typedef s32 sptr;\ntypedef u32 uptr;\n"
HOST_ADDRESS_INTEGERS = "typedef __INTPTR_TYPE__ sptr;\ntypedef __UINTPTR_TYPE__ uptr;\n"
HOST_ASSERTION_MACROS = (
    "#ifndef SLY2_OFFSET_CHECK\n"
    "#define SLY2_OFFSET_CHECK(type, field, offset)\n"
    "#define SLY2_SIZE_CHECK(type, size)\n"
    "#endif\n"
    "#include \"sly2_host_ee.h\"\n"
)
LAYOUT_ASSERTION_TYPEDEF = re.compile(r"^[ \t]*typedef[ \t]+char[ \t]+check_\w+\[.*\];[ \t]*$", re.MULTILINE)
HOST_HELPERS = Path(__file__).resolve().parents[1] / "sly2" / "host" / "include"
HOST_HELPER_FILES = ("ps2inline.h", "vu0inline.h", "sly2_host_float.h", "sly2_host_varargs.h", "sly2_host_mmio.h", "sly2_host_dma.h", "sly2_host_ee.h",
                     "sly2_host_diranim.h", "sly2_host_frame_clock.h", "sly2_host_text_outline.h")
INCLUDE_ASM_HEADER = "include/include_asm.h"
# headers the port replaces whole: the decompilation's inline assembly, its INCLUDE_ASM marker and its VU0 microprogram helpers
REPLACED_HEADERS = (INCLUDE_ASM_HEADER, "include/microprograms.h")
LIBC_DECLARATIONS = {"fabsf": "float fabsf(float);", "strcpy": "char *strcpy(char *, const char *);"}
# a line shaped like a declaration of NAME (type words, stars, the name, an opening parenthesis), not a call or a return
DECLARATION = (r"^[ \t]*(?:extern\s+(?:\"C\"\s+)?)?(?:static\s+)?(?!return\b|else\b|if\b|while\b|do\b|case\b|goto\b)"
               r"[A-Za-z_]\w*(?:\s+\w+)*[\s*]*\b%s\s*\(")
# A loop with no body that waits on a global another thread or an interrupt sets (FlushFrames waits for the render thread's flag). The EE preempts it;
# the host kernel switches threads and delivers interrupts only inside a kernel call, so the loop calls the host's poll to let them happen.
EMPTY_POLL = re.compile(r"^([ \t]*while \([^()\n]*\)) \{[ \t]*\n[ \t]*\}[ \t]*$", re.MULTILINE)
GCC_MIN_MAX = re.compile(r"<\?|>\?")
# GNU C++'s named return value: `T f(...) return name;` before the body declares `name`, and the function returns it
NAMED_RETURN = re.compile(
    r"^(?P<head>(?:(?:static|inline|__inline__)\s+|extern\s+\"C\"\s+)*)(?P<type>[A-Za-z_]\w*(?:\s*\*)?)"
    r"(?P<signature>\s+\**\w+\s*\((?:[^()]|\([^()]*\))*\))\s*return\s+(?P<name>\w+)\s*;?\s*\{", re.MULTILINE)
OPERAND_CHARACTER = re.compile(r"[\w.]")


def operand_start(text, end):
    """where the unary expression that ends at `end` begins: a name or number with its member accesses, calls and subscripts."""
    position = end
    while position > 0:
        if text[position - 1] in ")]":
            depth = 0
            while position > 0:
                position -= 1
                depth += {")": 1, "]": 1, "(": -1, "[": -1}.get(text[position], 0)
                if depth == 0:
                    break
        elif OPERAND_CHARACTER.match(text[position - 1]):
            position -= 1
        elif text[position - 2:position] == "->":
            position -= 2
        else:
            break
    return position


def operand_end(text, start):
    """where the unary expression that begins at `start` ends."""
    position = start + 1 if text[start:start + 1] == "-" else start
    while position < len(text):
        if text[position] in "([":
            depth = 0
            while position < len(text):
                depth += {"(": 1, "[": 1, ")": -1, "]": -1}.get(text[position], 0)
                position += 1
                if depth == 0:
                    break
        elif OPERAND_CHARACTER.match(text[position]):
            position += 1
        elif text.startswith("->", position):
            position += 2
        else:
            break
    return position


def standard_min_max(text):
    """(text, count) with GNU C++'s `a <? b` (minimum) and `a >? b` (maximum) written as conditionals."""
    count = 0
    searched = 0
    while (match := GCC_MIN_MAX.search(text, searched)) is not None:
        left_end = len(text[:match.start()].rstrip())
        right_start = match.end() + len(text[match.end():]) - len(text[match.end():].lstrip())
        left_start = operand_start(text, left_end)
        right_end = operand_end(text, right_start)
        left, right = text[left_start:left_end], text[right_start:right_end]
        if not left or not right or any(re.search(r"[\w\]]\s*\(", operand) for operand in (left, right)):  # a comment, or a call that would run twice: left alone
            searched = match.end()
            continue
        conditional = "((%s %s %s) ? %s : %s)" % (left, match.group()[0], right, left, right)
        text = text[:left_start] + conditional + text[right_end:]
        searched = left_start
        count += 1
    return text, count


def one_linkage(text):
    """(text, count): a variable a unit declares `extern "C"` somewhere is declared so everywhere (whole-file units repeat the declarations of
    their parts, which a host compiler refuses to see disagree)."""
    count = 0
    for name in set(re.findall(r'^extern "C" (?:[A-Za-z_]\w*[\s*]+)+(\w+)(?:\[\w*\])?;', text, re.MULTILINE)):
        text, changed = re.subn(r"^extern ((?:[A-Za-z_]\w*[\s*]+)+%s(?:\[\w*\])?;)" % name, r'extern "C" \1', text, flags=re.MULTILINE)
        count += changed
    return text, count


def standard_named_returns(text):
    """(text, count) with GNU C++'s named return values written as a local that each return names."""
    count = searched = 0
    while (match := NAMED_RETURN.search(text, searched)) is not None:
        if text[:match.start()].rstrip().endswith("#ifdef __mips__"):  # the console's form beside a host form of its own
            searched = match.end()
            continue
        depth, position = 1, match.end()
        while depth and position < len(text):
            depth += {"{": 1, "}": -1}.get(text[position], 0)
            position += 1
        name = match.group("name")
        body = re.sub(r"\breturn\s*;", "return %s;" % name, text[match.end():position - 1])
        function = "%s%s%s\n{\n    %s %s;%s    return %s;\n}" % (
            match.group("head"), match.group("type"), match.group("signature"), match.group("type"), name, body, name)
        text = text[:match.start()] + function + text[position:]
        count += 1
    return text, count

OPERATOR_NEW_SIZE = re.compile(r"\boperator new\(unsigned int (\w+)")
GAME_MAIN = re.compile(r"^int main\(int (\w+), (?:int |char \*\*)(\w+)\)", re.MULTILINE)
STAGEABLE_CLASSES = frozenset({sly2.CLASS_PLAIN, "helper-vu", "helper-mmi", "helper-system"})
SIZEOF_PADDING = re.compile(
    r"^[ \t]*u8[ \t]+(?P<name>\w+)\[[ \t]*(?P<offset>0x[0-9A-Fa-f]+|\d+)[ \t]*-[ \t]*"
    r"sizeof\([ \t]*(?:struct[ \t]+)?\w+[ \t]*\)[ \t]*\];[ \t]*$",
    re.MULTILINE,
)
LOCAL_ASSEMBLY = re.compile(r"\b__asm__\b|\basm\b")
# An asm label on a declaration (`extern char forward_D_002B0000[] asm("D_002B0000");`: data/brx.cpp names a symbol of its own) is not assembly.
ASM_LABEL = re.compile(r'(\bextern\b[^;{]*?)\basm\s*\(\s*"[\w.$]+"\s*\)')
# so is the label of a function declaration that names the symbol it already has (`void LoadGroupMembers(EXPLG *, void *) __asm__("LoadGroupMembers");`)
# (also a member's: `void Init(CPair *) asm("PairHandle_Init");` in a class; a statement such as `if (x) asm("sync");` is not one)
FUNCTION_ASM_LABEL = re.compile(r'^([ \t]*)(?![ \t]*(?:if|while|for|else|return|do|switch)\b)((?:extern[ \t]+"C"[ \t]+)?[\w:<>,*&~=+\-\[\] \t]+\([^;{}]*\))[ \t]*(?:__asm__|asm)[ \t]*\([ \t]*"[\w.$]+"[ \t]*\)([ \t]*;)', re.MULTILINE)


# what is not code but may hold a brace or the word `asm`: comments and string and character literals
NOT_CODE = re.compile(r"//[^\n]*|/\*.*?\*/|\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'", re.DOTALL)
FUNCTION_HEADER_END = re.compile(r"\)\s*(?:const\s*)?(?:return\s+\w+\s*;?\s*)?\Z")


def without_functions_at(text, offsets):
    """(text, count): each function whose body holds one of the offsets becomes a declaration, so the rest of a whole-file unit stays; the link
    reports the function missing (a trap when it is called) unless the host defines it."""
    masked = NOT_CODE.sub(lambda match: re.sub(r"[^\n]", " ", match.group(0)), text)
    open_braces, bodies, header_start = [], [], 0
    for match in re.finditer(r"[{};]", masked):
        position = match.start()
        if match.group() == "{":
            open_braces.append((position, bool(FUNCTION_HEADER_END.search(masked[header_start:position]))))
        elif match.group() == "}" and open_braces:
            start, is_function = open_braces.pop()
            # a control statement's brace also follows `)`, but sits inside a function: only the outermost such block is a body
            if is_function and any(start < offset < position for offset in offsets) and not any(function for _, function in open_braces):
                bodies.append((start, position + 1))
        header_start = position + 1
    for start, end in reversed(bodies):
        text = text[:start].rstrip() + ";" + text[end:]
    return text, len(bodies)


def without_assembly_functions(text):
    """(text, count): the functions with assembly of their own (a VU0 microprogram's registers, held in `register ... asm("vf1")` locals) left out."""
    masked = NOT_CODE.sub(lambda match: re.sub(r"[^\n]", " ", match.group(0)), text)
    # the labels (`register QW x asm("vf1")`) are inside string literals' quotes, so the word itself is what the mask keeps
    return without_functions_at(text, [match.start() for match in LOCAL_ASSEMBLY.finditer(masked)])


def without_asm_labels(text):
    return FUNCTION_ASM_LABEL.sub(r"\1\2\3", ASM_LABEL.sub(r"\1", text))

ASM_LABEL_TEXT = re.compile(r'(?:__asm__|\basm)\s*\(\s*"([\w.$]+)"\s*\)')


def prefix_asm_labels(text):
    """text with the asm labels of declarations written through SLY2_ASM_LABEL (asmlabel.h), which adds the platform's user-label prefix: a compiler takes
    a label verbatim, while the definition of a C function gets the prefix (`_` on Mach-O)."""
    def relabel(match):
        return ASM_LABEL_TEXT.sub(lambda label: 'SLY2_ASM_LABEL("%s")' % label.group(1), match.group(0))
    relabelled = FUNCTION_ASM_LABEL.sub(relabel, ASM_LABEL.sub(relabel, text))
    return '#include "asmlabel.h"\n' + relabelled if relabelled != text else text


REASON_NOT_STAGEABLE = "holds a function that is also a blocker"
REASON_LOCAL_ASSEMBLY = "carries inline assembly of its own"
REASON_HOST_SOUND = "the sound library's transport, replaced by the host (port/sly2/host/sound_services.cpp)"
# 989snd's client sends its commands in batches over a SIF RPC and reads the results from buffers the IOP writes; its data is
# typed as 32-bit words (callback tables, buffer pointers). The host answers the commands itself, so the transport and its data
# are left out and the game's own wrappers (snd_PlaySoundVolPanPMPB, snd_SetMasterVolume, ...) call the host's.
HOST_SOUND_UNITS = (
    "sdk/snd_StartSoundSystem.cpp", "sdk/snd_FlushSoundCommands.cpp", "sdk/snd_GotReturns__Fv.cpp",
    "sdk/snd_PostMessage__Fv.cpp", "sdk/snd_BankLoadByLoc.cpp", "sdk/snd_StreamSafeCdSync.cpp",
    "sdk/snd_SendIOPCommandNoWait__FiiPcPFiUl_vUl.cpp", "sdk/snd_SendIOPCommandAndWait.cpp", "sdk/snd_InitCommandBuffer.cpp", "data/sdk.cpp",
)


# Interrupt handlers the decompilation lists as blockers (retail ends them with `sync; ei`, which the shared helpers
# MemoryBarrier and EnableInterrupts stand for, and the host kernel calls a handler as a plain function): their C is stageable.
# Retail functions that are still assembly in sly2-decomp but have a near-miss C draft (nonmatching/): the draft is staged in the
# matched function's place so a host build can run what calls them (StartupGs through sceGsSetDefDBuff). A draft is not verified
# against retail; it is used only while the matched file does not exist, and the report says so.
# Three score 0 against retail in nonmatching/MANIFEST.tsv (their whole files do not compile yet, so they are not landed), and
# OnDifficultyEvent, a typed draft that scores 65 (walled: retail keeps four saved registers, the draft five) but is behaviourally the function.
# UpdateCmMat4 (score 93, a VU0 function: the draft follows the camera's matrices step by step with the shared vector helpers) builds the
# camera's matrices, which InitCm needs before the first frame of a level.
HOST_DRAFT_UNITS = ("sdk/sceGsSetDefClear.c", "sdk/sceGsSetDefDispEnv.cpp", "new_118d08/bevy_physics_point_118d08.cpp",
                    "new_1942f0/DtSolveJumpLaunch.cpp", "splice-pair-jump/ResetSaveKeepingOptions.cpp",
                    "new_154a80/OnDifficultyEvent.cpp", "new_161458/UpdatePlayTime.cpp", "new_147f40/UpdateSwActiveRoots.cpp",
                    "light-button/SetSndbankVolumeFactor.cpp", "cm_14d478/UpdateCmMat4.cpp")


# Every other near-miss draft that scores this low (nonmatching/MANIFEST.tsv: the instructions that still differ from retail's) is staged too, so
# a host run goes on through a function that is still assembly instead of stopping at it. The report lists them all as drafts.
HOST_DRAFT_MAX_SCORE = 30


def near_miss_drafts(source):
    """The files of nonmatching/ whose score is at most HOST_DRAFT_MAX_SCORE and that the decompilation has no matched file for."""
    manifest = source / "nonmatching" / "MANIFEST.tsv"
    if not manifest.is_file():
        return []
    host_names = sly2.host_service_names()  # what the host replaces (the sound transport, the pad, the card) has no draft staged
    files = []
    for row in sly2.read_tsv(manifest):
        try:
            score = int(row["score"])
        except (KeyError, ValueError):
            continue
        if score <= HOST_DRAFT_MAX_SCORE and row["file"] not in HOST_DRAFT_UNITS and row["file"] not in HOST_SOUND_UNITS \
                and not row["file"].startswith("sdk/snd_") and row["name"] not in host_names:
            files.append(row["file"])
    return sorted(files)


HOST_STAGEABLE_HANDLERS = frozenset({"VBlankS_Interrupt__Fi", "ResetGs__Fv"})


def with_stageable_handlers(classified):
    """classified, with the interrupt handlers of HOST_STAGEABLE_HANDLERS counted as plain."""
    return [(row, "plain" if row["name"] in HOST_STAGEABLE_HANDLERS else name) for row, name in classified]


def holds_assembly(text):
    """whether a unit is left out for its assembly: some is outside its functions, or no function is left once those with assembly are."""
    remaining, count = without_assembly_functions(without_asm_labels(width_debt.without_comments(text)))
    return bool(LOCAL_ASSEMBLY.search(remaining)) or (count > 0 and re.search(r"\)\s*(?:const\s*)?\{", remaining) is None)


def select_files(classified, read_source):
    """({file: functions}, {file: reason}) from [(row, class)]: the files to stage and the ones left out."""
    classes = collections.defaultdict(set)
    functions = collections.Counter()
    for row, name in classified:
        classes[row["file"]].add(name)
        functions[row["file"]] += 1
    staged, left_out = {}, {}
    for file, names in sorted(classes.items()):
        if not names <= STAGEABLE_CLASSES:
            left_out[file] = REASON_NOT_STAGEABLE
        elif holds_assembly(read_source(file)):
            left_out[file] = REASON_LOCAL_ASSEMBLY
        else:
            staged[file] = functions[file]
    return staged, left_out


# a cast of a constant in the console's register space (0x10000000 to 0x12001FFF), as `*(volatile u32 *)0x1000F590`
MMIO_ADDRESS = re.compile(r"(\(\s*(?:volatile\s+)?(?:unsigned\s+|signed\s+)?[A-Za-z_]\w*\s*(?:volatile\s*)?\*\s*\)\s*)(0[xX]1[0-2][0-9A-Fa-f]{6})\b")
MMIO_LIMIT = 0x12002000


def mmio_address(match):
    return "%sSLY2_MMIO(%s)" % (match.group(1), match.group(2)) if int(match.group(2), 16) < MMIO_LIMIT else match.group(0)


# the DMA channel handles older sources still keep in ints (the typed ones use DMACHANNEL *)
DMA_CHANNEL_HANDLE = re.compile(r"\bs32 sceDmaGetChan\(s32\);")
DMA_CHANNEL_VARIABLE = re.compile(r"\bextern s32 (g_pdmachanVif0|g_2de594|g_2de598|g_2de59c|g_2de5a0);")
NEXT_ARGUMENT = re.compile(r"__builtin_next_arg\(\s*(\w+)\s*\)\s*-\s*(?:0[xX][0-9a-fA-F]+|\d+)")
FORMAT_CONSUMER = re.compile(r"_vformat|vprintf_|vsprintf_")
FORMAT_WINDOW = 400


def host_arguments(match, text):
    """The call that stands for retail's `__builtin_next_arg(last) - N`: the slots of the variable arguments."""
    kind = "FORMAT" if FORMAT_CONSUMER.search(text, max(0, match.start() - FORMAT_WINDOW), match.end() + FORMAT_WINDOW) else "POINTER"
    return "SLY2_%s_ARGUMENTS(%s)" % (kind, match.group(1))


# {source file: edits}, from the files of port/sly2/edits: a file the team has changed so that one no longer matches is left as it is, and counted.
TYPED_EDITS = sly2_edit_blocks.load()

# Views that derive a class from LO and leave XFM's fields as bytes (retail's 0x50 to 0xE0): XFM is 0x98 bytes past a host's LO, so the class's own first
# field sat on the last two words of the world matrix. The bytes start where XFM's own first field does: a host's LO ends in 4 bytes of padding, which a
# class of bytes alone would reuse. A longer run of bytes (an XFM and fields the unit does not name) grows by the same 8 bytes.
LO_VIEW_OF_XFM = re.compile(r"(struct \w+ : (?:public )?LO \{\s+u8 unknown_0x50\[)(0x[0-9A-F]+|0xE0 - 0x50)\];")
XFM_RETAIL_BYTES = 0x90
XFM_HOST_BYTES = 0x98
# The last parameter of the functions that queue and cancel a callback (the host's take the callback as a PMFARG), declared or defined
CALLBACK_ARGUMENT = re.compile(r"(\b(?:QueueSwCallback|QueueSwCallbackOnce|CancelSwCallbacks)\([^;{}()]*\bPMFARG\b[^,;{}()]*, )(?:int|s32)\b")
# An array of pointers sized as retail's 4-byte words: the request's byte count, then the allocation cast to a pointer to pointers in the same block.
POINTER_ARRAY_REQUEST = re.compile(
    r"(\b(?:\w+(?:->|\.)cb|int bytes) = )([^;{}+*/<>]+?)(?: << 2| \* 4);(?=(?:[^;{}]*;){0,3}?[^;{}]*\(\w+ \*\*\)\s*\w*[Aa]lloc\w*\()")
POINTER_ARRAY_ARGUMENT = re.compile(r"(\(\w+ \*\*\)\s*\w*[Aa]lloc\w*\((?:&\w+, )?)([\w.>-]+)(?: << 2| \* 4)\)")


def widen_pointer_arrays(text):
    """(text, count) with the allocations of pointer arrays sized by the host's pointer."""
    text, requests = POINTER_ARRAY_REQUEST.subn(r"\1\2 * (int)sizeof(void *);", text)
    text, arguments = POINTER_ARRAY_ARGUMENT.subn(r"\1\2 * (int)sizeof(void *))", text)
    return text, requests + arguments


def widen_callback_arguments(text):
    """(text, count) with the argument of a queued callback as wide as a pointer: some callers pass an object, others a number."""
    return CALLBACK_ARGUMENT.subn(r"\1sptr", text)


def widen_xfm_padding(text):
    """The text with the bytes an LO view leaves for XFM's fields as many as a host's XFM has."""
    def widened(match):
        size = XFM_RETAIL_BYTES if "-" in match.group(2) else int(match.group(2), 16)
        if size < XFM_RETAIL_BYTES:
            return match.group(0)
        return "%s0x%X] __attribute__((aligned(8)));" % (match.group(1), size - XFM_RETAIL_BYTES + XFM_HOST_BYTES)

    return LO_VIEW_OF_XFM.sub(widened, text)


SKIPPED_EDITS = set()  # the files of the last stage() whose typed edits did not apply


def apply_typed_edits(text, relative):
    """(text, edits applied): the file with its TYPED_EDITS, or unchanged and 0 when one of them does not match as often as it must."""
    edits = TYPED_EDITS.get(relative)
    if edits is None:
        return text, 0
    edited = text
    for pattern, replacement, minimum in edits:
        edited, count = re.subn(pattern, replacement, edited)
        if count < minimum:
            print("typed edits skipped: %s: no match for %s" % (relative, pattern[:110]), file=sys.stderr)  # a team change made this one stale
            SKIPPED_EDITS.add(relative)
            return text, 0
    return edited, len(edits)


# The pictures of the built-in fonts: {source file: the start of each table's definition}. They are the game's artwork, so no build may hold
# them. Without a definition they are stand-ins that the program fills from the player's disc (disc_data.py). The colours have no reader by
# the name of their definition: the bitmap's header names them D_002A2900. The decompilation wrote the values out up to its pull request
# #185; since then it includes them from a file it generates, for the console only, and defines the tables empty for a host.
FONT_PICTURES = {
    "rodata/puffer-slotheap_27a790.cpp": ("extern const QUADWORD D_0027A790[0x2000]",),
    "rodata/puffer-slotheap_29a790.cpp": ("extern const QUADWORD D_0029A8D0[0x800]",),
    "puffer-slotheap/InitStaticBitmapB_file.cpp": ("const RGBA RO_002A2900[256]",),
}


def without_font_pictures(text, relative):
    """(text, count): the file with the tables of FONT_PICTURES declared and not defined. A definition that is not found stops the staging:
    the build would hold the artwork without a word."""
    tables = FONT_PICTURES.get(relative, ())
    for table in tables:
        declaration = table + ";" if table.startswith("extern ") else ""
        text, count = re.subn(r"^%s = \{\n.*?^\};$" % re.escape(table), lambda _: declaration, text, flags=re.MULTILINE | re.DOTALL)
        if "#ifdef __mips__" in text:
            empty = table.replace("extern ", "").replace("const ", "")
            text, count = re.subn(r"^%s;$" % re.escape(empty), lambda _: declaration, text, flags=re.MULTILINE)
        if count != 1:
            raise RuntimeError("expected one definition of `%s` in %s" % (table, relative))
    return text, len(tables)


# {source file: {address}}: pointer casts of a constant that no symbol of the source starts at (port/tools/address_tables.py: the data is
# not defined in the decompilation yet). Each becomes the address of a zero-filled object of the host's own, so the table holds a pointer
# the code can read (as zeros) and not retail's address, which on a host is no memory at all. Filled by stage().
PLACEHOLDER_CASTS = {}
PLACEHOLDER_SIZE = 0x100


def placeholder_data(text, relative):
    """(text, count): the undefined retail addresses a file casts to pointers, replaced by weak zero-filled placeholders."""
    addresses = PLACEHOLDER_CASTS.get(relative)
    if not addresses:
        return text, 0
    count = 0
    names = []
    for address in sorted(addresses):
        name = "sly2_host_data_%06X" % address
        text, replaced = re.subn(r"(\(\s*(?:const\s+)?[A-Za-z_][\w ]*\*\s*\)\s*)0[xX]0*%X\b" % address, r"\1" + name, text, flags=re.IGNORECASE)
        if replaced:
            count += replaced
            names.append(name)
    if names:
        text = "".join('extern "C" __attribute__((weak)) char %s[%d] = {};\n' % (name, PLACEHOLDER_SIZE) for name in names) + text
    return text, count


# Retail's InvertMatrix4Affine takes the result's address in the first argument register, so a caller either passes two pointers (a void
# function) or writes `MATRIX4 InvertMatrix4Affine(const MATRIX4 *)` and the compiler passes the hidden result pointer there. A host has
# two conventions for these and one symbol cannot serve both: a unit that declares the by-value form calls InvertMatrix4AffineByValue.
# The same holds for any function that returns a matrix of quadwords by value: retail passes the result's address in the first argument
# register, an arm64 host in x8. The by-value declarations name the host's wrapper (backfills.h), the pointer ones keep the game's function.
# The sources name such a matrix as they please, so the pattern of three rows and that of four list every name in use.
THREE_ROWS = "(?:MATRIX3Q|MATRIX3|MAT3|Mat3|M3|M4|ROWS3)"
FOUR_ROWS = r"(?:MATRIX4\w*|MATRIX44|M4|Mat_2314D0)"
BY_VALUE_RETURNS = ((FOUR_ROWS, "InvertMatrix4Affine"), (THREE_ROWS, "LoadRotateMatrixRad"),
                    (THREE_ROWS, "LoadRotateMatrix"), (THREE_ROWS, "LoadRotateMatrixEuler__FP6VECTORP7MATRIX3"),
                    (THREE_ROWS, "LoadRotateMatrixPanTilt"), (THREE_ROWS, "LoadLookAtMatrix"),
                    (THREE_ROWS, "ConvertXfMat"), (FOUR_ROWS, "GetXfLocalRateMatrix"), (FOUR_ROWS, "func_0011C288"),
                    (FOUR_ROWS, "GetXfChainRateMatrix"), (FOUR_ROWS, "BuildXfLocalMatrix"), (FOUR_ROWS, "LoadMatrixFromPosRotScale"),
                    # the game itself defines these by value: its definition takes the by-value name and the host has the pointer form
                    (THREE_ROWS, "BuildOrthonormalMatrixY__FP6VECTORT0P7MATRIX3"), (THREE_ROWS, "BuildRotateVectorsMatrix"),
                    (THREE_ROWS, "MatMulMatTransMat"), (FOUR_ROWS, "BuildXfSpinRateMatrix"), (FOUR_ROWS, "ConvertAloMat"))
# InvertMatrix3 is assembly; the sources that take its result by value name it with an assembler label.
INVERSE_LABEL = re.compile(r'(\bMATRIX3Q InverseOf\(const MATRIX3Q &\w*\) SLY2_ASM_LABEL\("InvertMatrix3)("\))')
BY_VALUE_DECLARATIONS = tuple((re.compile(r"^(?:extern \"C\" )?%s\s+%s\(" % (type_name, name), re.MULTILINE), re.compile(r"\b%s\b" % name), name)
                              for type_name, name in BY_VALUE_RETURNS)


def inverse_by_value(text):
    """(text, number of names changed): callers that declare a by-value matrix result use the host's by-value function."""
    total = 0
    for declaration, name_pattern, name in BY_VALUE_DECLARATIONS:
        if declaration.search(text) is not None:
            # the wrapper is a C function whatever the caller's parameter types; the unit that defines the pointer form keeps it
            if re.search(r"^[^\n;=]*\*\s*%s\([^;{]*\)\s*\{" % name, text, re.MULTILINE):
                continue
            text = re.sub(r'^(?!extern "C")(?:extern )?(?=%s\s+%s\()' % (dict((n, t) for t, n in BY_VALUE_RETURNS)[name], name), 'extern "C" ', text, flags=re.MULTILINE)
            text, count = name_pattern.subn(name + "ByValue", text)
            total += count
    text, count = INVERSE_LABEL.subn(r"\1ByValue\2", text)
    return text, total + count


VTABLE_NAME = r"(?:D_[0-9A-F]{8}|g_vtable\w+)"  # a table by its address, or as the decompilation names it
VTABLE_STORE = re.compile(r"(?:pvtbl|vtable|vtbl)\s*=\s*&?(%s)\s*;" % VTABLE_NAME)
VTABLE_DEFINITION = re.compile(r"^void \*(%s)\[(\d+)\]" % VTABLE_NAME, re.M)
FACTORY_ALLOCATION = re.compile(r"__builtin_new\((0x[0-9A-Fa-f]+|\d+)\)")
FACTORY_RETURN = re.compile(r"^([ \t]*)return (\w+);", re.M)
FACTORY_BASIC_STORE = re.compile(r"^[ \t]*\w+->(?:\w+\.)*(?:pvtbl|field_0x0|psidebag)\s*=[^;]*;\n", re.M)
HOST_CONSTRUCTOR = re.compile(r"^[ \t]*Blot_Construct\([^;]*\);\n", re.M)  # a base constructor whose edit writes the host's layout
FACTORY_MODULE = "new_100008/"
HOST_FACTORY_DECLARATIONS = (
    "#ifdef __cplusplus\nextern \"C\" {\n#endif\n"
    "void *sly2_host_object(void *, unsigned);\n"
    "void sly2_host_set_vptr_sized(void *, void *const *, int);\n"
    "#ifdef __cplusplus\n}\n#endif\n")


def vtable_lengths(texts):
    """{table name: words} of the vtables the data files define as `void *D_xxxxxxxx[words]`."""
    return {match.group(1): int(match.group(2)) for text in texts for match in VTABLE_DEFINITION.finditer(text)}


def host_factory(text, lengths):
    """(text, rewrites) of a class factory written for retail's object (the vtable stored by hand at 0xC, then BASIC's two words cleared):
    on a host the object has its vptr first, 8-byte pointers and a different size, so it is allocated twice as large and zeroed, and the
    vptr is built from retail's table (the whole of it) just before the factory returns. Leaves a host form (`__mips__`) and unknown tables alone."""
    stores = VTABLE_STORE.findall(text)
    returns = list(FACTORY_RETURN.finditer(text))
    if "__mips__" in text or not stores or not returns or stores[-1] not in lengths:
        return text, 0
    table = stores[-1]
    sizes = FACTORY_ALLOCATION.findall(text)
    if len(sizes) != 1:
        return text, 0
    text = FACTORY_ALLOCATION.sub(lambda match: "__builtin_new(%s * 2)" % match.group(1), text)
    last = list(FACTORY_RETURN.finditer(text))[-1]  # the allocation's rewrite moved the text
    # retail's stores (the vtable at 0xC, BASIC's two words) land inside the host object's own fields: clear them all, then set the vptr
    clear = "%ssly2_host_object(%s, %s * 2);\n" % (last.group(1), last.group(2), sizes[0])
    vptr = "%ssly2_host_set_vptr_sized(%s, (void *const *)%s, %d);\n" % (last.group(1), last.group(2), table, lengths[table])
    constructor = HOST_CONSTRUCTOR.search(text)
    if constructor:  # it fills the host's layout: clear the object before it runs, and drop retail's stores, which would land on its fields
        head, body = text[:constructor.start()], text[constructor.start():last.start()]
        text = head + clear + FACTORY_BASIC_STORE.sub("", body) + vptr + text[last.start():]
    else:
        text = text[:last.start()] + clear + vptr + text[last.start():]
    return HOST_FACTORY_DECLARATIONS + text, 1


# The animation curve and strip objects (PacrNew, PacpNew) are plain structs with retail's vtable at 0 (`*pobject = &D_xxxxxxxx;`): on a host the vptr is
# built from retail's table, and the object, whose fields are pointer-wide, is allocated twice as large.
HOST_VPTR_FILES = {"new_12ae28/PacrNew.cpp", "ac/PacpNew__F4ACVK.cpp"}
VPTR_STORE = re.compile(r"\*(\w+) = &?(%s);" % VTABLE_NAME)
OBJECT_SIZE = re.compile(r"allocreq\.cb = (0x[0-9A-Fa-f]+|\d+);")


def host_vptr_objects(text, lengths):
    """(text, rewrites) of a factory whose objects keep retail's table at offset 0: the vptr is built from it, the allocation doubled."""
    if "__mips__" in text:
        return text, 0
    total = 0

    def store(match):
        nonlocal total
        if match.group(2) not in lengths:
            return match.group(0)
        total += 1
        return "sly2_host_set_vptr_sized(%s, (void *const *)&%s, %d);" % (match.group(1), match.group(2), lengths[match.group(2)])

    text = VPTR_STORE.sub(store, text)
    if not total:
        return text, 0
    text = OBJECT_SIZE.sub(lambda match: "allocreq.cb = %s * 2;" % match.group(1), text)
    return HOST_FACTORY_DECLARATIONS + text, total


# The Init functions of the transform classes start with `InitXfm();`: retail leaves the object in the argument register, so the source never writes
# it, and a host passes arguments only when they are written. The object is the function's own parameter.
BASE_INIT_DECLARATION = re.compile(r"\b((?:s32|void) InitXfm)\(\);")
BASE_INIT_CALL = re.compile(r"^([ \t]+)InitXfm\(\);", re.MULTILINE)
SINGLE_PARAMETER_HEAD = re.compile(r"\(\s*(?:const\s+)?[\w ]+?[ \*]+(\w+)\)\s*\{")


def pass_object_to_base_init(text):
    """(text, rewrites) with `InitXfm();` given the object, the one parameter of the function it is in."""
    if not BASE_INIT_DECLARATION.search(text):
        return text, 0
    total = 0

    def call(match):
        nonlocal total
        heads = list(SINGLE_PARAMETER_HEAD.finditer(text, 0, match.start()))
        if not heads:
            return match.group(0)
        total += 1
        return "%sInitXfm(%s);" % (match.group(1), heads[-1].group(1))

    rewritten = BASE_INIT_CALL.sub(call, text)
    if not total:
        return text, 0
    return BASE_INIT_DECLARATION.sub(r"\1(void *);", rewritten), total


VOID_FACTORY = re.compile(r"^void (\w+)\((?:void)?\)\s*\{\s*(\w+)\(__builtin_new\((0x[0-9A-Fa-f]+)\)\);\s*\}", re.MULTILINE)


def return_factory_object(text):
    """(text, rewrites) with a class factory that only runs the constructor chain returning what it built. Retail leaves the object in the
    result register, where the class table's caller reads it; a host has nothing there unless the function returns it."""
    return VOID_FACTORY.subn(
        lambda match: "void *%s(void)\n{\n    void *object = __builtin_new(%s);\n    %s(object);\n    return object;\n}" % (
            match.group(1), match.group(3), match.group(2)), text)


CHAIN_FACTORY_UNIT = """// SPDX-License-Identifier: GPL-3.0-or-later
// Host form of class %(cid)s's factory (generated by port/tools/stage_sly2.py): retail's constructor chain stores each class's vtable at 0xC and clears
// BASIC's words; the host object is allocated twice as large, zeroed, and given its vptr from the class's retail table, as the plain factories are.
extern "C" {
void *__builtin_new(unsigned int);
void *sly2_host_object(void *, unsigned);
void sly2_host_set_vptr_sized(void *, void *const *, int);
extern void *%(table)s[];
void *%(factory)s(void)
{
    void *object = __builtin_new(%(size)s * 2);
    sly2_host_object(object, %(size)s * 2);
    sly2_host_set_vptr_sized(object, (void *const *)%(table)s, %(length)d);
    return object;
}
}
"""


# The chains the decompilation keeps in a function of their own (NewSly calls ConstructSly): the class's table is the one the factory stores, or the last
# one that function does. What the chain also builds inside the object, the host's sly2_host_construct_* do on its layout.
CONSTRUCTOR_CALL = re.compile(r"\b(Construct(?:Sly|Murray|Guard))\((?:__builtin_new|pobject)")
CONSTRUCTOR_TABLE = re.compile(r"\bp?(?:vtbl|vptr) = &?(%s)\s*;" % VTABLE_NAME)
CONSTRUCTOR_PARTS = {"ConstructMurray": "sly2_host_construct_murray", "ConstructGuard": "sly2_host_construct_guard"}


def constructor_factory_unit(source, row, lengths):
    """The host factory of a class whose constructor chain is a function (CONSTRUCTOR_CALL), or None."""
    path = source / "src" / row["source"]
    if not path.is_file():
        return None
    text = path.read_text(errors="replace")
    call = CONSTRUCTOR_CALL.search(text)
    if call is None:
        return None
    table = row["vtable"]
    if not table:
        constructor = next((source / "src" / "sdk").glob(call.group(1) + ".c*"), None)
        # the parts of the object have tables too, stored through other names (psub->vptr)
        stored = [match.group(1) for match in CONSTRUCTOR_TABLE.finditer(constructor.read_text(errors="replace"))
                  if constructor.read_text(errors="replace")[:match.start()].rsplit("\n", 1)[-1].strip() != "psub->"] if constructor else []
        table = stored[-1] if stored else ""
    if table not in lengths:
        return None
    unit = CHAIN_FACTORY_UNIT % {"cid": row["cid"], "table": table, "factory": row["factory"], "size": row["size"], "length": lengths[table]}
    parts = CONSTRUCTOR_PARTS.get(call.group(1))
    if parts:
        unit = unit.replace("extern void *", "void %s(void *);\nextern void *" % parts, 1).replace("    return object;", "    %s(object);\n    return object;" % parts, 1)
    return unit if row["source"].endswith(".cpp") else re.sub(r'extern "C" \{\n|\}\n\Z', "", unit)


def chain_factory_units(source, lengths):
    """{source file: text} of the class factories that retail builds through an inlined constructor chain of several classes (the decompilation
    writes them as C++ classes whose virtuals it never defines), each as a host factory when the class's table is known."""
    factories = source / "config" / "us" / "class_factories.tsv"
    differences = source / "config" / "recovered" / "class_diff.tsv"
    if not factories.is_file() or not differences.is_file():
        return {}
    tables = {row["cid"]: row["vtable"] for row in sly2.read_tsv(differences) if row.get("vtable")}
    units = {}
    for row in sly2.read_tsv(factories):
        unit = constructor_factory_unit(source, row, lengths) if row["shape"] == "chain" else None
        if unit is not None:
            units[row["source"]] = unit
            continue
        if row["shape"] != "chain" or not row["vtable"] == "" or row["cid"] not in tables:
            continue
        table = "D_%08X" % int(tables[row["cid"]], 16)
        if table not in lengths:
            continue
        units[row["source"]] = CHAIN_FACTORY_UNIT % {"cid": row["cid"], "table": table, "factory": row["factory"], "size": row["size"],
                                                      "length": lengths[table]}
    return units


PAIR_HANDLE_STRUCT = re.compile(r"^struct PairHandle\b[^;{]*\{", re.MULTILINE)
PAIR_HANDLE_NAME = re.compile(r"\bPairHandle\b")


def private_pair_handle(text, relative):
    """(text, renames) with a file's own `struct PairHandle` named for the file: a dozen sources declare their own counted
    handle with different members under one name, and a linker keeps one copy of each inline constructor, so one source's
    would run on another's object. The assembler labels (`PairHandle_Assign`, `PairHandle_Init`) are other words and stay."""
    if not PAIR_HANDLE_STRUCT.search(text):
        return text, 0
    suffix = re.sub(r"\W", "_", Path(relative).stem)
    return PAIR_HANDLE_NAME.subn("PairHandle_in_" + suffix, text)


UNNAMED_TYPE = re.compile(r"^((?:extern |const )*(?:struct|union))(?=\s*\{)", re.MULTILINE)


def named_data_types(text):
    """(text, count): the globals of an unnamed struct (`struct { ... } g_preent = {...};`) with their type named after them. A C++ global whose
    type has no name is private to its source for Clang, so the linker never saw the data and gave its readers zeros."""
    pieces, position, count = [], 0, 0
    for match in UNNAMED_TYPE.finditer(text):
        end = forwarded_arguments.body_end(text, match.end())
        variable = re.compile(r"\s*(?:__attribute__\s*\(\(.*?\)\)\s*)?(\w+)\s*(?:\[[^\]]*\]\s*)*[=;]").match(text, end) if end else None
        if variable:
            pieces += [text[position:match.end()], " sly2_host_type_" + variable[1]]
            position = match.end()
            count += 1
    return "".join(pieces) + text[position:], count


# The matrix product (operator* on the console) as a function that takes its result's address: the host has that form under a name of its own
# (vu0_services.cpp), since the plain name returns the matrix by value.
PRODUCT_BY_ADDRESS = re.compile(r"\bvoid __ml__FRC7MATRIX4T0\(")


# An entry point of a VU1 microprogram is an absolute symbol on the console, whose address is the offset in the VU's program memory
# (`VU1_ENTRY_C0`: 0xC0, `VU1_START_0`: 0, `D_00003AB0`: 0x3AB0). A host's linker has no such symbol: a stand-in would give the address of the stand-in.
VU1_ENTRY = r"\b(?:VU1_(?:START|ENTRY)_|D_0000)([0-9A-F]+)\b"
VU1_ENTRY_DECLARATION = re.compile(r"^extern (?:\"C\" )?char [^;]*%s[^;]*;" % VU1_ENTRY, re.MULTILINE)


def vu1_entry_points(text):
    """(text, count): the microprogram entry points as the numbers they are."""
    def without_entries(match):
        head, names = match[0][:-1].split("char ", 1)
        kept = [name for name in names.split(",") if not re.search(VU1_ENTRY, name)]
        return "%schar %s;" % (head, ",".join(kept).strip()) if kept else ""

    return re.subn(VU1_ENTRY, r"((char *)0x\1)", VU1_ENTRY_DECLARATION.sub(without_entries, text))


def adapt_unit(text, relative):
    """(text, {rewrite: count}) of a staged source file with the mechanical fixes applied."""
    counts = {}
    text, count = placeholder_data(text, relative)
    if count:
        counts["placeholder data"] = count
    if relative.endswith(".cpp"):
        text, count = named_data_types(text)
        if count:
            counts["data types named"] = count
    text, count = vu1_entry_points(text)
    if count:
        counts["VU1 entry points"] = count
    text, count = inverse_by_value(text)
    if count:
        counts["by-value matrix inverse"] = count
    if PRODUCT_BY_ADDRESS.search(text):
        text, counts["matrix products by address"] = re.subn(r"\b__ml__FRC7MATRIX4T0\b", "__ml__FRC7MATRIX4T0ByAddress", text)
    text, count = one_linkage(text)
    if count:
        counts["declarations given C linkage"] = count
    text, count = standard_min_max(text)
    if count:
        counts["gcc min and max"] = count
    text, count = standard_named_returns(text)
    if count:
        counts["gcc named return values"] = count
    text, count = EMPTY_POLL.subn(r"\1 { sly2_host_poll(); }", text)
    if count:
        counts["empty poll loops"] = count
        text = ('extern "C" ' if relative.endswith(".cpp") else "") + "void sly2_host_poll(void);\n" + text
    text, count = OPERATOR_NEW_SIZE.subn(r"operator new(__SIZE_TYPE__ \1", text)
    if count:
        counts["operator new size"] = count
    text, count = GAME_MAIN.subn(r"int sly2_game_main(int \1, char **\2)", text)
    if count:
        counts["game main renamed"] = count
    text, count = MMIO_ADDRESS.subn(mmio_address, text)
    if count:
        counts["register addresses"] = count
        text = '#include "sly2_host_mmio.h"\n' + text
    text, count = DMA_CHANNEL_HANDLE.subn("void *sceDmaGetChan(s32);", text)
    text, variables = DMA_CHANNEL_VARIABLE.subn(r"extern void *\1;", text)
    if count or variables:
        counts["DMA channel handles"] = count + variables
    text, count = widen_pointer_arrays(text)
    if count:
        counts["pointer arrays"] = count
    text, count = widen_callback_arguments(text)
    if count:
        counts["callback arguments"] = count
    text, count = NEXT_ARGUMENT.subn(lambda match: host_arguments(match, text), text)
    if count:
        counts["variable arguments"] = count
        text = '#include "sly2_host_varargs.h"\n' + text
    declarations = []
    cplusplus = relative.endswith(".cpp")
    for name, prototype in LIBC_DECLARATIONS.items():
        called = re.search(r"\b%s\s*\(" % name, text)
        declared = re.search(DECLARATION % name, text, re.MULTILINE)
        if called and not declared:
            declarations.append(('extern "C" ' if cplusplus else "") + prototype)
    if declarations:
        counts["libc declarations"] = len(declarations)
        text = "\n".join(declarations) + "\n" + text
    return text, counts


# Retail's class table (g_aclassinfo, 199 records of 0x14 bytes: parent, id, a bound, size, factory) is written as one global per record, each
# five 32-bit words or pointers. On a host the records differ in size and sit in separate objects, so indexing the table by class id
# (PloNew, FIsCidDerivedFrom) reads the wrong bytes. The staging replaces the record files by one generated array of CLASSINFO and
# aliases every record's retail name to its element. The last record (class 198) is a longer structure of its own (BSPCLASSDATA, kept as it
# is); the array holds a copy of its first five words for lookups by id.
CLASS_TABLE_ADDRESS = 0x2BAAE8
CLASS_TABLE_SIZE = 0x14
CLASS_TABLE_COUNT = 199
CLASS_HOST_RECORD_SIZE = 0x20  # a host's CLASSINFO: two pointers, three words and the padding before the second pointer
CLASS_TABLE_FILE = "data/host_class_table.cpp"
CLASS_RECORD = re.compile(r"^(?:void \*|unsigned int )(\w+)\[5\] = \{(.*)\};", re.MULTILINE)
SYMBOL_ADDRESS_FILES = ("config/matching/symbol_addrs.txt", "config/recovered/provisional_symbol_addrs.txt")
SYMBOL_ADDRESS = re.compile(r"^\s*([A-Za-z_]\w*)\s*=\s*0x([0-9A-Fa-f]+)\s*;", re.MULTILINE)
CLASS_LAST_RECORD = re.compile(r"^BSPCLASSDATA D_002BBA60 = \{\{((?:[^,]*,){4}[^,]*),", re.MULTILINE)


# The option records (include/eopid.h; data/brx.cpp): retail's index (what a level's stream names, LoadOptionsFromBrx) is the record's place in a table of
# 0x28-byte words from 0x2AC880. A host's records are separate globals of another size (16-byte PMFs), and a record that Splat cut in two is one of them, so
# the host cannot step from the first by the index: the staging builds the table of pointers, by the retail address each record's name carries.
OPTION_TABLE_FIRST = 0x2AC880
OPTION_TABLE_END = 0x2BAAE8
OPTION_TABLE_STRIDE = 0x28
OPTION_TABLE_FILE = "data/host_option_table.cpp"
OPTION_RECORD = re.compile(r"^EOPID D_([0-9A-F]{8})\b", re.MULTILINE)


def option_table_unit(text):
    """The source of the table of pointers to the host's option records by retail index, or None when the text defines none."""
    present = {int(match.group(1), 16) for match in OPTION_RECORD.finditer(text)}
    if not present:
        return None
    count = (OPTION_TABLE_END - OPTION_TABLE_FIRST) // OPTION_TABLE_STRIDE
    addresses = [OPTION_TABLE_FIRST + OPTION_TABLE_STRIDE * index for index in range(count)]
    lines = ['// Generated by port/tools/stage_sly2.py: the host option records by retail index.', '#include "eopid.h"']
    lines += ["extern EOPID D_%08X;" % address for address in addresses if address in present]
    lines.append("EOPID *g_host_option_table[%d] = {" % count)
    lines += ["    %s," % ("&D_%08X" % address if address in present else "0") for address in addresses]
    lines += ["};", "int g_host_option_count = %d;" % count]
    return "\n".join(lines) + "\n"


# The retail offsets of the option records (data/brx.cpp: ibGet, ibSet, ibLoad) name a member of the object's class by where retail laid it out; a host's classes
# (a vptr first, wide pointers) lay the same members out elsewhere. The staging reads each header's `/* 0xNN */ type name;` members, makes per struct the pairs
# (retail offset, host offset) and per vtable table the struct its class's constructor takes, and the host looks an offset up by the object's table
# (option_services.cpp, sly2_host_option_offset).
CLASS_OFFSETS_FILE = "data/host_class_offsets.cpp"
CLASS_OFFSET_STRUCT = re.compile(r"^struct (\w+)(?:\s*:\s*(?:public\s+)?(\w+)(?:\s*,[\s\w,]*)?)?\s*\{", re.MULTILINE)  # of several bases the first, which is where the object starts
MEMBER_MACRO = re.compile(r"(?m)^#define[ \t]+(\w+)[ \t]((?:/\*(?s:.*?)\*/|\\\n|[^\n])*\n?)")  # a comment may run over the end of a line
CLASS_OFFSET_MEMBER = re.compile(r"^\s+/\*\s*(0x[0-9A-Fa-f]+)\s*\*/\s+[A-Za-z_][\w \*&:<>,]*?[\s\*&](?!packed\b)(\w+)(?:\[[^\]]*\])*(?:\s*__attribute__\(\([^()]*(?:\([^()]*\))?\)\))?\s*;",
                                 re.MULTILINE)
RECORD_MEMBER = re.compile(r"\*/\s+(?:struct\s+)?([A-Za-z_]\w*)\s+\w+\s*;")  # a member that is one record, not a pointer or an array
POINTER_ARRAY_MEMBER = re.compile(r"\*\s*\w+\[(\d+|0x[0-9A-Fa-f]+)\]\s*;")
CLASS_OFFSET_TABLE = re.compile(r"^void \*(%s)\[(\d+)\] = \{(.*)\};" % VTABLE_NAME, re.MULTILINE)
CLASS_OFFSET_SLOTS = (7, 14, 15)
INSTALLED_TABLE = re.compile(r"\bsly2_host_set_vptr(?:_sized)?\(\s*(\w+)\s*,[^;]*?\b(g_vtable\w+|D_[0-9A-F]{8})\b")
CLASS_CONSTRUCTOR_METHOD = 6  # slot 7 of a table, counted from its first method (slot 1)
FUNCTION_OPENING = re.compile(r"^[^\n;{}()]*\b\w+\s*\([^;{}()]*\)\s*\{", re.MULTILINE)

CLASS_OFFSET_PRELUDE = """// Generated by port/tools/stage_sly2.py: the host offsets of the members the headers annotate with retail's.
#include <stddef.h>
struct ClassOffsetEntry { int retail; int host; int size; };
struct ClassOffsets { const ClassOffsetEntry *entries; int count; const ClassOffsets *base; };
"""


def cplusplus_view(text):
    """The text as a host C++ compile sees it: `__cplusplus` defined, `__mips__` not, other conditions taken as true."""
    known = {"__cplusplus": True, "__mips__": False, "VERSION_EU": False}
    output = []
    stack = []  # (active before this block, this branch's value, whether a branch was already taken)
    active = True
    for line in text.split("\n"):
        stripped = line.strip()
        if stripped.startswith("#"):
            directive = stripped[1:].strip()
            word = directive.split()[0] if directive.split() else ""
            if word in ("ifdef", "ifndef", "if"):
                condition = None
                names = re.findall(r"\w+", directive[len(word):])
                if word == "ifdef" and names and names[0] in known:
                    condition = known[names[0]]
                elif word == "ifndef" and names and names[0] in known:
                    condition = not known[names[0]]
                elif word == "if" and re.fullmatch(r"\s*defined\s*\(?\s*(\w+)\s*\)?\s*", directive[2:]) and names[-1] in known:
                    condition = known[names[-1]]
                elif word == "if" and re.fullmatch(r"\s*!\s*defined\s*\(?\s*(\w+)\s*\)?\s*", directive[2:]) and names[-1] in known:
                    condition = not known[names[-1]]
                value = True if condition is None else condition
                stack.append((active, value, value))
                active = active and value
                continue
            if word == "else" and stack:
                before, value, taken = stack[-1]
                stack[-1] = (before, not taken, True)
                active = before and not taken
                continue
            if word == "endif" and stack:
                active = stack.pop()[0]
                continue
        if active:
            output.append(line)
    return "\n".join(output)


# The world's lists take the object as an `s32` in some sources: an address on a host.
LIST_ENTRY_AS_WORD = re.compile(r"(\bvoid (?:Append|Remove)DlEntry\w*\(s32 \*, )s32\);")


def widen_pointer_words(staged_root):
    """Widen the parameters, results and variables that hold addresses in 32-bit words (pointer_words.py); the number of words widened."""
    sources = {path: path.read_text() for path in sorted((staged_root / "src").rglob("*.c*")) if path.parent.name != "data"}
    helpers = {Path(name).name for name in (*HOST_HELPER_FILES, *REPLACED_HEADERS)}
    headers = {path: path.read_text() for path in sorted((staged_root / "include").glob("*.h")) if path.name not in helpers}
    changed, words = pointer_words.widen_tree(sources, headers)
    for path, text in changed.items():
        path.write_text(text)
    return words


def widen_object_arguments(staged_root):
    """Give the script bindings pointer-wide variables for their object arguments (object_arguments.py); the number of variables widened."""
    changed, count = object_arguments.widen_objects({path: path.read_text() for path in sorted((staged_root / "src").rglob("*.c*"))})
    for path, text in changed.items():
        path.write_text(text)
    return count


# The script interpreter's own table and the options of the loader: the functions in them return a CRef by value to their caller.
SCRIPT_TABLES = ("data/splice-eval-splice-frame.cpp", OPTION_TABLE_FILE)
RESULT_THUNKS_FILE = "data/sly2_result_conventions.cpp"


def join_result_conventions(staged_root):
    """Join the callers and functions that disagree on where a script value is returned (result_conventions.py); the functions given a second form."""
    sources = staged_root / "src"
    texts = {str(path.relative_to(sources)): path.read_text() for path in sorted(sources.rglob("*.c*"))}
    tables = tuple(table for table in SCRIPT_TABLES if table in texts)
    code = {path: text for path, text in texts.items() if path in tables or not path.startswith("data/")}
    changed, unit, names = result_conventions.join_conventions(code, tables)
    for relative, text in changed.items():
        (sources / relative).write_text(text)
    if unit is not None:
        (sources / RESULT_THUNKS_FILE).write_text(unit)
    return len(names)


def complete_forwarded_arguments(staged_root):
    """Write out the arguments retail's wrappers hand on in registers (forwarded_arguments.py); the number of calls completed."""
    sources = staged_root / "src"
    texts, widened = {}, {}
    for path in sorted(sources.rglob("*.c*")):
        relative = str(path.relative_to(sources))
        if relative.startswith("data/"):
            continue
        text = path.read_text()
        texts[relative], count = LIST_ENTRY_AS_WORD.subn(r"\1sptr);", text)
        if count:
            widened[relative] = texts[relative]
    changed, calls = forwarded_arguments.complete_tree(texts, [path.read_text() for path in sorted((staged_root / "include").rglob("*.h"))])
    for relative, text in {**widened, **changed}.items():
        (sources / relative).write_text(text)
    return calls


def align_c_views(staged_root):
    """Lay the headers' C views out as the host lays out the C++ classes (c_views.py); needs clang, without which nothing compiles anyway."""
    try:
        clang = width_debt.clang_executable()
    except (OSError, RuntimeError, SystemExit):
        return {}
    return c_views.align_c_views(staged_root, clang, cplusplus_view) if clang else {}


def lay_out_player_parts(staged_root):
    """Give the parts of the player a host's layout (jt_parts.py); the number of retail offsets moved. Needs clang, as align_c_views does."""
    try:
        clang = width_debt.clang_executable()
    except (OSError, RuntimeError, SystemExit):
        return 0
    return jt_parts.lay_out_parts(staged_root, clang, cplusplus_view) if clang else 0


def lay_out_unit_views(staged_root, offset_map, class_headers):
    """Lay the units' own views of a class out as the class (unit_views.py), and list those it leaves; the number laid out. Needs clang."""
    try:
        clang = width_debt.clang_executable()
    except (OSError, RuntimeError, SystemExit):
        return 0
    if not clang:
        return 0
    changed, left = unit_views.lay_out_unit_views(staged_root, clang, offset_map, class_headers, cplusplus_view)
    (staged_root.parent / "unit_views_left.txt").write_text("".join("%s %s %s\n" % view for view in left))
    return len(changed)


def without_named_members(body):
    """A class body without the insides of `struct { ... } name;` and `union { ... } name;`: those members belong to `name`, not to the class."""
    opened = []
    for match in re.finditer(r"[{}]", body):
        if match.group() == "{":
            opened.append((match.end(), bool(re.search(r"\b(?:union|struct)\s*$", body[:match.start()]))))
        elif opened:
            start, anonymous_form = opened.pop()
            if anonymous_form and re.match(r"\s*(?!__attribute__)[A-Za-z_]", body[match.end():]):
                body = body[:start] + re.sub(r"[^\n{}]", " ", body[start:match.start()]) + body[match.start():]
    return body


def with_member_macros(text):
    """A header with the macros that hold a class's members (MOUNT_FIELDS, shared by its C and its C++ view) written out where they are used."""
    macros = {match[1]: match[2].replace("\\\n", "\n") for match in MEMBER_MACRO.finditer(text) if CLASS_OFFSET_MEMBER.search(match[2].replace("\\\n", "\n"))}
    if not macros:
        return text
    use = re.compile(r"(?m)^[ \t]*(%s)[ \t]*;?[ \t]*$" % "|".join(map(re.escape, macros)))
    text = MEMBER_MACRO.sub("", text)
    for _ in range(4):  # a derived class's macro may use its base's
        text, count = use.subn(lambda match: macros[match[1]], text)
        if not count:
            break
    return text


def annotated_structs(text):
    """[(name, base or None, [(retail offset, member, its type when it is one value)])] of the structs a C++ view of a source defines at its top level."""
    text = with_member_macros(text)
    blocks = []
    names_seen = set()
    for match in CLASS_OFFSET_STRUCT.finditer(text):
        if match.group(1) in names_seen:
            continue
        names_seen.add(match.group(1))
        depth = 1
        end = match.end()
        while end < len(text) and depth:
            depth += {"{": 1, "}": -1}.get(text[end], 0)
            end += 1
        if depth:
            continue
        members = []
        seen = set()
        blocks_open = []  # whether each open nested block is an anonymous union or struct (its members belong to this struct)
        top_level = []
        for line in without_named_members(text[match.end():end - 1]).split("\n"):
            if all(blocks_open):
                top_level.append(line)
            for character_index, character in enumerate(line):
                if character == "{":
                    blocks_open.append(bool(re.fullmatch(r"\s*(?:union|struct)\s*", line[:character_index])))
                elif character == "}" and blocks_open:
                    blocks_open.pop()
        for member in CLASS_OFFSET_MEMBER.finditer("\n".join(top_level)):
            if member.group(2) in seen or "(" in member.group(0).split("__attribute__")[0]:  # a function
                continue
            seen.add(member.group(2))
            retail = int(member.group(1), 16)
            record = RECORD_MEMBER.search(member.group(0))
            members.append((retail, member.group(2), record.group(1) if record else None))
            array = POINTER_ARRAY_MEMBER.search(member.group(0))
            if array:  # an element is 4 bytes in retail and 8 on a host: each needs an entry of its own
                members += [(retail + 4 * index, "%s[%d]" % (member.group(2), index), None) for index in range(1, int(array.group(1), 0))]
        if members or match.group(2):  # a class that adds no field still leads to its base's
            blocks.append((match.group(1), match.group(2), members))
    return blocks


def with_embedded_members(members, records):
    """The members, each record among them followed by its own: a pointer inside it moves what comes after, so its place alone does not say where
    they are. `records` is {struct: its members}. A record whose header counts from the start of the class that holds it is left as it is."""
    completed = []
    for retail, member, record in members:
        completed.append((retail, member, record))
        inside = [entry for entry in records.get(record, ()) if entry[0] > 0]
        end = min((other for other, _, _ in members if other > retail), default=None)
        if not inside or (retail > 0 and min(offset for offset, _, _ in records[record]) >= retail):
            continue
        for offset, name, kind in with_embedded_members(inside, records):
            if end is None or retail + offset < end:
                completed.append((retail + offset, "%s.%s" % (member, name), kind))
    return completed


def header_records(staged_root):
    """{struct: its members} of the structs the headers define."""
    records = {}
    for header in sorted((staged_root / "include").glob("*.h")):
        for name, _, members in annotated_structs(cplusplus_view(header.read_text(errors="replace"))):
            records.setdefault(name, members)
    return records


def class_offset_tables(blocks, records):
    """The lines that define the offset tables of the structs `blocks` (annotated_structs) names, with the members of the records in them."""
    blocks = [(name, base, with_embedded_members(members, records)) for name, base, members in blocks]
    lines = []
    for name, base, members in blocks:
        if base:
            lines.append("extern const ClassOffsets g_offsets_%s __attribute__((weak));" % base)
    for name, base, members in blocks:
        lines.append("static const ClassOffsetEntry entries_%s[] = {" % name)
        lines += [] if members else ["    {-1, 0, 0},  /* no field of its own */"]
        lines += ["    {0x%X, (int)__builtin_offsetof(%s, %s), (int)sizeof(((%s *)0)->%s)}," % (retail, name, member, name, member) for retail, member, _ in members]
        lines.append("};")
        lines.append("extern const ClassOffsets g_offsets_%s;" % name)
        lines.append("const ClassOffsets g_offsets_%s = {entries_%s, %d, %s};" % (name, name, len(members), ("&g_offsets_%s" % base) if base else "0"))
    return lines


def class_offset_units(staged_root):
    """{relative file: source} of the generated class offset units, and the names of the structs they define."""
    include_dir = staged_root / "include"
    units = {}
    defined = {}
    records = header_records(staged_root)
    for header in sorted(include_dir.glob("*.h")):
        if header.stem.endswith("view") or header.stem.startswith("sly2_host_"):
            continue  # a retail-layout view of a class, or a helper of the host's: not a class the options name
        blocks = annotated_structs(cplusplus_view(header.read_text(errors="replace")))
        if not blocks:
            continue
        lines = [CLASS_OFFSET_PRELUDE, '#include "sly2.h"', '#include "%s"' % header.name] + class_offset_tables(blocks, records)
        defined.update((name, header.name) for name, _, _ in blocks)
        units["data/host_class_offsets_%s.cpp" % header.stem] = "\n".join(lines) + "\n"
    return units, defined


def add_unit_class_offsets(staged_root, defined):
    """Append to each unit the offset tables of the classes only it defines (a class no header has: FRAGILE, ROV, CAMOBJ): their layout is known
    nowhere else. Of the units that define a class of one name, the one that names most members has the table. {class: its base}."""
    best = {}
    for path in sorted((staged_root / "src").rglob("*.cpp")):
        if path.relative_to(staged_root / "src").parts[0] == "data":
            continue
        for name, base, members in annotated_structs(cplusplus_view(path.read_text(errors="replace"))):
            if base and name not in defined and (name not in best or len(members) > len(best[name][2])):
                best[name] = (path, base, members)

    def reaches_header(name):
        visited = set()
        while name in best and name not in visited:
            visited.add(name)
            name = best[name][1]
        return name in defined

    by_unit = collections.defaultdict(list)
    for name, (path, base, members) in sorted(best.items()):
        if reaches_header(name):
            by_unit[path].append((name, base, members))
    records = header_records(staged_root)
    for path, blocks in by_unit.items():
        with path.open("a") as unit:
            unit.write("\n" + "\n".join([CLASS_OFFSET_PRELUDE] + class_offset_tables(blocks, records)) + "\n")
    return {name: base for blocks in by_unit.values() for name, base, _ in blocks}


def first_parameters(sources, defined):
    """{function: the classes of `defined` its definitions and declarations take a pointer to first, in the order they appear}."""
    parameters = collections.defaultdict(list)
    for match in re.finditer(r"\b(\w+)\s*\(\s*(?:struct\s+)?(\w+)\s*\*", sources):
        if match.group(2) in defined and match.group(2) not in parameters[match.group(1)]:
            parameters[match.group(1)].append(match.group(2))
    return parameters


def returned_classes(sources, defined):
    """{function: the class of `defined` its definition returns a pointer to, or else the first a declaration of it does}."""
    returned = {}
    definitions = "\n".join(match.group(0) for match in FUNCTION_OPENING.finditer(sources))
    for match in re.finditer(r"\b(\w+)\s*\*\s*(\w+)\s*\(", definitions + "\n" + sources):
        if match.group(1) in defined:
            returned.setdefault(match.group(2), match.group(1))
    return returned


def derives_from(name, ancestor, bases):
    """Whether class `name` is `ancestor` or derives from it, by {class: its base}."""
    visited = set()
    while name and name not in visited:
        if name == ancestor:
            return True
        visited.add(name)
        name = bases.get(name)
    return False


def refine_class_map(mapping, table_methods, parameters, bases, new_tables=()):
    """Move a table's class down to the one its own methods name. The slots class_offset_map_unit reads may hold an inherited method (an
    explosion that is initialised as any transform), so a method that only this table holds decides: its object is the table's own class,
    when that derives from the class found so far. A table of `new_tables` no class was found for takes any class its own methods name."""
    def depth(name):
        chain = []
        while name and name not in chain:
            chain.append(name)
            name = bases.get(name)
        return chain

    holders = collections.Counter(method for methods in table_methods.values() for method in set(methods))
    for table, current in [*mapping.items(), *((table, None) for table in new_tables if table not in mapping)]:
        named = set().union(*(parameters.get(method, ()) for method in table_methods.get(table, ()) if holders[method] == 1))
        derived = {name for name in named if name != current and (current is None or current in depth(name))}
        deepest = max(derived, key=lambda name: (len(depth(name)), name), default=None)
        if deepest is not None and derived <= set(depth(deepest)):  # two unrelated classes: neither is taken
            mapping[table] = deepest


def installed_classes(sources, defined):
    """{table: class} for the tables a unit puts on an object it declares as a pointer to a class of `defined`; a table that different
    classes are given names none. sources: the text of each unit, as an object's declaration is looked up in its own unit."""
    installed = collections.defaultdict(set)
    for source in sources:
        for match in INSTALLED_TABLE.finditer(source):
            declared = re.findall(r"\b(\w+)\s*\*\s*%s\b" % match.group(1), source[:match.start()])
            if declared and declared[-1] in defined:
                installed[match.group(2)].add(declared[-1])
    return {table: classes.pop() for table, classes in installed.items() if len(classes) == 1}


def method_classes(sources, defined, bases):
    """{method: the class it is of}, by the class its first parameter points to. The method's definition decides. Its declarations in other
    units, which may name a class derived from it, count only without one: then it is the class all of them share."""
    declared = first_parameters(sources, defined)
    own = first_parameters("\n".join(match.group(0) for match in FUNCTION_OPENING.finditer(sources)), defined)
    return {method: own[method][0] if own.get(method) else unit_views.common_class(classes, bases) or classes[0]
            for method, classes in declared.items()}


def class_offset_map_unit(staged_root, defined, unit_bases=None):
    """The source of the table of vtable tables and the structs of their classes, or None. unit_bases: {class only a unit defines: its base}
    (add_unit_class_offsets); such a class is taken where no header's class is, or below the header's class the methods lead to."""
    unit_bases = unit_bases or {}
    source_text = {}
    for path in sorted((staged_root / "src").rglob("*")):  # in one order on every computer: the first of several classes is taken in places
        if path.suffix in (".cpp", ".c") and not path.relative_to(staged_root / "src").parts[0] == "data":
            source_text[path] = path.read_text(errors="replace")
    joined = "\n".join(source_text.values())
    parameters = first_parameters(joined, defined)
    mapping = {}
    table_methods = {}
    bases = {}
    for header in sorted((staged_root / "include").glob("*.h")):
        for match in CLASS_OFFSET_STRUCT.finditer(cplusplus_view(header.read_text(errors="replace"))):
            if match.group(2):
                bases[match.group(1)] = match.group(2)
    classes = method_classes(joined, defined, bases)
    for path in sorted((staged_root / "src" / "data").glob("*.cpp")):
        for match in CLASS_OFFSET_TABLE.finditer(path.read_text(errors="replace")):
            items = [item.strip() for item in match.group(3).split(",")]
            # a table may be followed by others in the same array: its own methods end at the first empty slot after the first
            methods = [item.replace("(void *)", "").strip() for item in items[3::2]]
            table_methods[match.group(1)] = methods[:methods.index("0")] if "0" in methods else methods
            for slot in CLASS_OFFSET_SLOTS:
                if 2 * slot + 1 >= len(items):
                    break
                function = items[2 * slot + 1].replace("(void *)", "").strip()
                if not re.fullmatch(r"[A-Za-z_]\w*", function):
                    continue
                if function in classes:
                    mapping[match.group(1)] = classes[function]
                    break
    if not mapping:
        return None
    refine_class_map(mapping, table_methods, parameters, bases)
    if unit_bases:  # by the definitions only: a unit's declaration may name a view of its own
        definitions = "\n".join(match.group(0) for match in FUNCTION_OPENING.finditer(joined))
        unit_parameters = first_parameters(definitions, unit_bases)
        all_bases = {**bases, **unit_bases}
        for table, methods in table_methods.items():  # the class's own constructor names it outright
            constructed = unit_parameters.get(methods[CLASS_CONSTRUCTOR_METHOD], ()) if len(methods) > CLASS_CONSTRUCTOR_METHOD else ()
            if len(constructed) == 1 and (table not in mapping or derives_from(constructed[0], mapping[table], all_bases)):
                mapping[table] = constructed[0]
        refine_class_map(mapping, table_methods, unit_parameters, all_bases, table_methods)
    for table, name in installed_classes(source_text.values(), {*defined, *unit_bases}).items():
        # only a table of the data units can be declared as one; the constructor that stores it knows a derived class the methods do not show
        if table in table_methods and (table not in mapping or derives_from(name, mapping[table], {**bases, **unit_bases})):
            mapping[table] = name
    lines = [CLASS_OFFSET_PRELUDE]
    lines += ["extern void *%s[];" % table for table in sorted(mapping)]
    lines += ["extern const ClassOffsets g_offsets_%s __attribute__((weak));" % name for name in sorted(set(mapping.values()))]
    lines.append("struct ClassMapEntry { void *const *table; const ClassOffsets *offsets; };")
    lines.append("extern const ClassMapEntry g_host_class_offsets[];")
    lines.append("const ClassMapEntry g_host_class_offsets[] = {")
    lines += ["    {%s, &g_offsets_%s}," % (table, mapping[table]) for table in sorted(mapping)]
    lines.append("    {0, 0}};")
    # the options that name their object through a target function (grf 0x2000): the struct the function returns, from its definition
    brx = staged_root / "src" / "data" / "brx.cpp"
    targets = {}
    returned = returned_classes(joined, defined)
    if brx.is_file():
        for entry in re.finditer(r"(?:void \*|unsigned int )D_[0-9A-F]{8}\[10\] = \{(.*?)\};", brx.read_text(errors="replace")):
            words = [re.sub(r"\(void \*\)", "", word).strip() for word in entry.group(1).split(",")]
            if len(words) < 10 or not re.fullmatch(r"[A-Za-z_]\w*", words[9]):
                continue
            try:
                if not int(words[1], 0) & 0x2000:
                    continue
            except ValueError:
                continue
            if words[9] in returned:
                targets[words[9]] = returned[words[9]]
    lines += ["extern const ClassOffsets g_offsets_%s __attribute__((weak));" % name for name in sorted(set(targets.values()) - set(mapping.values()))]
    lines.append("struct TargetMapEntry { void (*function)(); const ClassOffsets *offsets; };")
    lines += ['extern "C" void %s() __attribute__((weak));' % name for name in sorted(targets)]
    lines.append("extern const TargetMapEntry g_host_target_offsets[];")
    lines.append("const TargetMapEntry g_host_target_offsets[] = {")
    lines += ["    {%s, &g_offsets_%s}," % (name, targets[name]) for name in sorted(targets)]
    lines.append("    {0, 0}};")
    return "\n".join(lines) + "\n"


def symbol_addresses(source):
    """{name: address} of the decompilation's symbol files; the first that names a symbol wins."""
    addresses = {}
    for file in SYMBOL_ADDRESS_FILES:
        if (source / file).is_file():
            for name, address in SYMBOL_ADDRESS.findall((source / file).read_text(errors="replace")):
                addresses.setdefault(name, int(address, 16))
    return addresses


def address_of(name, addresses):
    """The retail address a symbol names: from the symbol files, or in the name itself (D_<address>); None otherwise."""
    if name in addresses:
        return addresses[name]
    return int(name[2:], 16) if re.fullmatch(r"D_[0-9A-F]{8}", name) else None


def class_record_words(text, addresses=None):
    """[(address, name, [five words])] of the class records a data file defines (the words as written, casts and all)."""
    found = []
    for match in CLASS_RECORD.finditer(text):
        address = address_of(match.group(1), addresses or {})
        if address is not None and CLASS_TABLE_ADDRESS <= address < CLASS_TABLE_ADDRESS + CLASS_TABLE_SIZE * CLASS_TABLE_COUNT:
            found.append((address, match.group(1), [word.strip() for word in match.group(2).split(",")]))
    return found


def class_table_unit(records, last_record_words, names=None, addresses=None):
    """The text of the generated class table: records is {address: five words}; last_record_words is the BSP class's first five;
    names is {address: the record's symbol} (D_<address> when absent)."""
    records = dict(records)
    names, addresses = names or {}, addresses or {}
    last = CLASS_TABLE_ADDRESS + CLASS_TABLE_SIZE * (CLASS_TABLE_COUNT - 1)
    records[last] = last_record_words
    assert sorted(records) == [CLASS_TABLE_ADDRESS + CLASS_TABLE_SIZE * index for index in range(CLASS_TABLE_COUNT)], "the class table has a gap"
    table = names.get(CLASS_TABLE_ADDRESS, "D_%08X" % CLASS_TABLE_ADDRESS)
    functions = set()
    rows = []
    for address in sorted(records):
        parent, cid, bound, size, factory = [word.replace("(void *)", "").strip() for word in records[address]]
        if not parent[0].isdigit():
            parent = "&%s[%d]" % (table, (address_of(parent, addresses) - CLASS_TABLE_ADDRESS) // CLASS_TABLE_SIZE)
        if not factory[0].isdigit():
            functions.add(factory)
            factory = "(void *(*)(void))" + factory
        rows.append("    {%s, %s, %s, %s, %s}," % (parent, cid, bound, size, factory))
    lines = ['// SPDX-License-Identifier: GPL-3.0-or-later', '// Generated by port/tools/stage_sly2.py: retail\'s class table as one array of host-sized records.',
             '#include "classinfo.h"', 'extern "C" {']
    lines += ["void %s(void);" % name for name in sorted(functions)]
    lines += ["CLASSINFO %s[%d] = {" % (table, CLASS_TABLE_COUNT)] + rows + ["};", "}",
              "/* the aliases below assume this record size (checked by a typedef: the units build as C++98) */",
              "typedef char class_record_size_check[sizeof(CLASSINFO) == %d ? 1 : -1];" % CLASS_HOST_RECORD_SIZE]
    lines += ['#ifdef __APPLE__', '#define SLY2_PREFIX "_"', '#else', '#define SLY2_PREFIX ""', '#endif']
    for address in sorted(records):
        index = (address - CLASS_TABLE_ADDRESS) // CLASS_TABLE_SIZE
        if 0 < index < CLASS_TABLE_COUNT - 1:
            name = names.get(address, "D_%08X" % address)
            lines.append('__asm__(".globl " SLY2_PREFIX "%s\\n.set " SLY2_PREFIX "%s, " SLY2_PREFIX "%s+%d");'
                         % (name, name, table, index * CLASS_HOST_RECORD_SIZE))
    return "\n".join(lines) + "\n"


def data_files(source, function_files):
    """The source files of src/ that hold no matched function (the data and literals), sorted."""
    found = []
    for path in sorted((source / "src").rglob("*")):
        if path.suffix in (".c", ".cpp"):
            relative = path.relative_to(source / "src").as_posix()
            if relative not in function_files:
                found.append(relative)
    return found


def widen_address_integers(text):
    if NARROW_ADDRESS_INTEGERS not in text:
        raise RuntimeError("expected sptr and uptr as s32 and u32 in " + TYPES_HEADER)
    widened = text.replace(NARROW_ADDRESS_INTEGERS, HOST_ADDRESS_INTEGERS, 1)
    if "#endif" not in widened:
        raise RuntimeError("expected an include guard in " + TYPES_HEADER)
    head, guard_end = widened.rsplit("#endif", 1)
    return head + HOST_ASSERTION_MACROS + "#endif" + guard_end


def drop_layout_assertions(text):
    """(text, number dropped): the `typedef char check_X[...]` assertions, replaced by a comment."""
    return LAYOUT_ASSERTION_TYPEDEF.subn("/* host: layout assertion dropped */", text)


def drop_sizeof_padding(text):
    """(text, number of members dropped): the sizeof-based padding members, replaced by a comment."""
    return SIZEOF_PADDING.subn(lambda match: "/* host: padding %s to %s dropped (sizeof-based) */"
                               % (match.group("name"), match.group("offset")), text)


HELPER_DEFINITION = re.compile(r"^static inline[^\n(]*?\b(\w+)\(", re.MULTILINE)


def helper_names(text):
    return set(HELPER_DEFINITION.findall(text))


def helpers_without_host_version(source):
    """The helpers the decompilation's helper headers define that the port's host headers do not."""
    missing = set()
    for relative in sly2.HELPER_HEADERS + ("include/vu0class.h",):
        decomp_header = source / relative
        if not decomp_header.is_file():
            continue
        host_names = helper_names((HOST_HELPERS / Path(relative).name).read_text())
        missing |= helper_names(decomp_header.read_text(errors="replace")) - host_names
    return sorted(missing)


def stage(source, out, classified):
    """Write <out>/staged and return the report: what was staged, left out and rewritten."""
    staged_root = out / "staged"
    if staged_root.exists():
        shutil.rmtree(staged_root)
    (staged_root / "include").mkdir(parents=True)

    def read_source(file):
        return (source / "src" / file).read_text(errors="replace")

    SKIPPED_EDITS.clear()
    PLACEHOLDER_CASTS.clear()
    for hit in (address_tables.scan(source) if (source / sly2.MANIFEST).is_file() else []):
        if hit.kind == "cast" and hit.target == "undefined":
            PLACEHOLDER_CASTS.setdefault(hit.file, set()).add(hit.value)
    classified = with_stageable_handlers(classified)
    staged_files, left_out = select_files(classified, read_source)
    staged_data = []
    for file in data_files(source, {row["file"] for row, _ in classified}):
        if LOCAL_ASSEMBLY.search(without_asm_labels(width_debt.without_comments(read_source(file)))):
            left_out[file] = REASON_LOCAL_ASSEMBLY
        else:
            staged_data.append(file)

    class_records, class_names = {}, {}
    addresses = symbol_addresses(source)
    class_names[CLASS_TABLE_ADDRESS] = next((name for name, address in addresses.items() if address == CLASS_TABLE_ADDRESS),
                                            "D_%08X" % CLASS_TABLE_ADDRESS)
    for file in list(staged_data):
        records = class_record_words(read_source(file), addresses)
        if records:
            for address, name, words in records:
                class_records[address] = words
                class_names[address] = name
            staged_data.remove(file)
    class_unit = None
    if class_records:
        last_record = CLASS_LAST_RECORD.search(read_source("data/puffer-slotheap_2bba60.cpp"))
        if last_record is None:
            raise RuntimeError("expected the BSP class record in data/puffer-slotheap_2bba60.cpp")
        class_unit = class_table_unit(class_records, [word.strip() for word in last_record.group(1).split(",")],
                                      class_names, addresses)

    for file in HOST_SOUND_UNITS:
        if file in staged_files:
            del staged_files[file]
            left_out[file] = REASON_HOST_SOUND
        elif file in staged_data:
            staged_data.remove(file)
            left_out[file] = REASON_HOST_SOUND

    padding_dropped = collections.Counter()
    assertions_dropped = collections.Counter()
    for header in sorted((source / "include").glob("*.h")):
        relative = "include/" + header.name
        text = header.read_text(errors="replace")
        if relative == TYPES_HEADER:
            text = widen_address_integers(text)
        elif relative in REPLACED_HEADERS:
            text = (HOST_HELPERS / header.name).read_text()
        else:
            text, dropped = drop_sizeof_padding(text)
            if dropped:
                padding_dropped[relative] = dropped
            text, dropped = drop_layout_assertions(text)
            if dropped:
                assertions_dropped[relative] = dropped
            text, _ = apply_typed_edits(widen_xfm_padding(text), relative)
        (staged_root / relative).write_text(text)

    for name in HOST_HELPER_FILES[2:]:
        shutil.copyfile(HOST_HELPERS / name, staged_root / "include" / name)
    unit_rewrites = collections.Counter()
    lengths = vtable_lengths(apply_typed_edits(read_source(file), "data/" + Path(file).name)[0] for file in staged_data)  # an edit can join a cut table
    factory_path = source / "config" / "us" / "class_factories.tsv"
    plain_factories = {row["source"] for row in sly2.read_tsv(factory_path) if row["shape"] == "plain"} if factory_path.is_file() else set()
    chain_units = chain_factory_units(source, lengths)
    for file in list(staged_files) + staged_data:
        destination = staged_root / "src" / file
        destination.parent.mkdir(parents=True, exist_ok=True)
        original, count = without_font_pictures(read_source(file), file)
        if count:
            unit_rewrites["font pictures left to the disc"] += count
        edited, edits = apply_typed_edits(widen_xfm_padding(original), file)
        if file in chain_units:
            destination.write_text(chain_units[file])
            unit_rewrites["chain factories"] += 1
            continue
        edited, count = without_assembly_functions(edited)
        if count:
            unit_rewrites["functions of assembly left out"] += count
        edited = prefix_asm_labels(edited)
        # the table of factories misses the ones decompiled since: every source of the factories' module that has the shape of one is rewritten
        if file in plain_factories or file.startswith(FACTORY_MODULE):
            edited, count = host_factory(edited, lengths)
            if count:
                unit_rewrites["host class factories"] += count
        if file in HOST_VPTR_FILES:
            edited, count = host_vptr_objects(edited, lengths)
            if count:
                unit_rewrites["host vptr objects"] += count
        edited, count = pass_object_to_base_init(edited)
        if count:
            unit_rewrites["base init arguments"] += count
        edited, count = return_factory_object(edited)
        if count:
            unit_rewrites["factories returning their object"] += count
        edited, count = private_pair_handle(edited, file)
        if count:
            unit_rewrites["private pair handles"] += count
        text, counts = adapt_unit(edited, file)
        if edits:
            counts["typed edits"] = 1
        elif file in TYPED_EDITS:
            counts["typed edits skipped"] = 1
        destination.write_text(text)
        unit_rewrites.update(counts)

    if class_unit is not None:
        (staged_root / "src" / CLASS_TABLE_FILE).write_text(class_unit)
        staged_data.append(CLASS_TABLE_FILE)

    option_unit = option_table_unit(read_source("data/brx.cpp")) if "data/brx.cpp" in staged_data else None
    if option_unit is not None:
        (staged_root / "src" / OPTION_TABLE_FILE).write_text(option_unit)
        staged_data.append(OPTION_TABLE_FILE)

    unit_rewrites["calls given the arguments retail left in registers"] = complete_forwarded_arguments(staged_root)
    unit_rewrites["functions given a second result form"] = join_result_conventions(staged_root)
    if (staged_root / "src" / RESULT_THUNKS_FILE).exists():
        staged_data.append(RESULT_THUNKS_FILE)
    unit_rewrites["object arguments in pointer-wide variables"] = widen_object_arguments(staged_root)
    unit_rewrites["words widened to addresses"] = widen_pointer_words(staged_root)
    unit_rewrites["retail offsets moved to the player's parts"] = lay_out_player_parts(staged_root)
    unit_rewrites["C views laid out as their class"] = sum(len(views) for views in align_c_views(staged_root).values())
    offset_units, offset_defined = class_offset_units(staged_root)
    for relative, text in offset_units.items():
        (staged_root / "src" / relative).write_text(text)
        staged_data.append(relative)
    offset_map = class_offset_map_unit(staged_root, offset_defined, add_unit_class_offsets(staged_root, offset_defined)) if offset_units else None
    if offset_map is not None:
        (staged_root / "src" / CLASS_OFFSETS_FILE).write_text(offset_map)
        staged_data.append(CLASS_OFFSETS_FILE)
        unit_rewrites["units' own views laid out as their class"] = lay_out_unit_views(staged_root, offset_map, offset_defined)

    unit_rewrites["split globals joined"] = len(split_globals.join_all(staged_root))

    drafts = []
    for file in (*HOST_DRAFT_UNITS, *near_miss_drafts(source)):
        draft = source / "nonmatching" / file
        if draft.exists() and not (source / "src" / file).exists():
            destination = staged_root / "src" / file
            destination.parent.mkdir(parents=True, exist_ok=True)
            draft_text, _ = apply_typed_edits(draft.read_text(errors="replace"), file)
            text, counts = adapt_unit(draft_text, file)
            destination.write_text(text)
            unit_rewrites.update(counts)
            drafts.append(file)

    reasons = collections.Counter(left_out.values())
    return {
        "host_drafts": drafts,
        "skipped_edits": sorted(SKIPPED_EDITS),
        "staged_files": len(staged_files),
        "staged_functions": sum(staged_files.values()),
        "staged_data_files": len(staged_data),
        "left_out_files": len(left_out),
        "left_out_reasons": dict(reasons),
        "left_out": sorted(left_out),
        "helpers_without_host_version": helpers_without_host_version(source),
        "unit_rewrites": dict(unit_rewrites),
        "padding_members_dropped": sum(padding_dropped.values()),
        "padding_headers": dict(padding_dropped),
        "layout_assertions_dropped": sum(assertions_dropped.values()),
        "assertion_headers": len(assertions_dropped),
        "staged_root": str(staged_root),
    }


def host_flags(staged_root):
    return ["--target=x86_64-linux-gnu", "-fsyntax-only", "-ferror-limit=0", "-fno-color-diagnostics",
            "-Wno-everything", "-I", str(staged_root / "include"), "-I", str(staged_root / "src")]


def check_unit(clang, staged_root, unit):
    language = ["-x", "c", "-std=gnu89"] if unit.suffix == ".c" else ["-x", "c++", "-std=gnu++98"]
    result = subprocess.run([clang] + host_flags(staged_root) + language + [str(unit)],
                            capture_output=True, text=True, cwd=staged_root)
    return str(unit.relative_to(staged_root / "src")), re.findall(r"^[^\n]*: error: (.*)$", result.stderr, re.MULTILINE)


def normalise_message(message):
    return re.sub(r"'[^']*'", "'X'", re.sub(r"\d+", "N", message))


def check(staged_root):
    """{units, clean, failed: {file: first error}, messages: Counter of the first error per failed unit}."""
    clang = width_debt.clang_executable()
    units = sorted(path for path in (staged_root / "src").rglob("*") if path.suffix in (".c", ".cpp"))
    with concurrent.futures.ThreadPoolExecutor(os.cpu_count() or 4) as pool:
        results = list(pool.map(lambda unit: check_unit(clang, staged_root, unit), units))
    failed = {file: errors[0] for file, errors in results if errors}
    return {
        "units": len(units),
        "clean": len(units) - len(failed),
        "failed": failed,
        "messages": collections.Counter(normalise_message(message) for message in failed.values()).most_common(12),
    }


def print_report(report, check_result):
    print("staged %d files (%d matched functions) and %d data files into %s"
          % (report["staged_files"], report["staged_functions"], report["staged_data_files"], report["staged_root"]))
    for reason, count in report["left_out_reasons"].items():
        print("  left out %5d files: %s" % (count, reason))
    if report["host_drafts"]:
        print("  unverified near-miss drafts staged in place of assembly: %s" % ", ".join(report["host_drafts"]))
    if report["helpers_without_host_version"]:
        print("  WARNING: the decompilation has helpers with no host version in port/sly2/host: %s"
              % ", ".join(report["helpers_without_host_version"]))
    print("  %d sizeof-based padding members dropped in %d headers"
          % (report["padding_members_dropped"], len(report["padding_headers"])))
    if report["unit_rewrites"]:
        print("  source rewrites: %s" % ", ".join("%s %d" % item for item in sorted(report["unit_rewrites"].items())))
    print("  %d layout assertions dropped in %d headers"
          % (report["layout_assertions_dropped"], report["assertion_headers"]))
    if check_result:
        print("x86-64 host syntax check (no __mips__): %d of %d units clean"
              % (check_result["clean"], check_result["units"]))
        for message, count in check_result["messages"]:
            print("  %4d %s" % (count, message[:110]))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--source", help="sly2-decomp checkout (or %s)" % sly2.SOURCE_ENVIRONMENT)
    parser.add_argument("--out", required=True, type=Path, help="output directory (staged/ is written in it)")
    parser.add_argument("--check", action="store_true", help="compile every staged unit syntax-only for x86-64")
    parser.add_argument("--json", action="store_true", help="print machine-readable JSON")
    args = parser.parse_args(argv)

    source = Path(args.source or os.environ.get(sly2.SOURCE_ENVIRONMENT) or sly2.DEFAULT_SOURCE).expanduser().resolve()
    classified = sly2.classify_functions(sly2.read_tsv(source / sly2.MANIFEST),
                                         sly2.read_tsv(source / sly2.INLINE_FUNCTIONS),
                                         sly2.read_tsv(source / sly2.BLOCKERS))
    args.out.mkdir(parents=True, exist_ok=True)
    report = stage(source, args.out.expanduser().resolve(), classified)
    check_result = check(Path(report["staged_root"])) if args.check else None
    if args.json:
        print(json.dumps({"report": report, "check": check_result}, indent=2))
    else:
        print_report(report, check_result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
