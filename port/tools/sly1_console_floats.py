# SPDX-License-Identifier: AGPL-3.0-or-later
"""The PS2's arithmetic for the compiled game code of Sly 1, put in at LLVM's intermediate code (build_sly1.py).

The EE's FPU has no infinity and no NaN: a division by zero gives the largest float, with the quotient's sign, and a float too large for an
integer gives the largest integer. The game relies on both (a frame that took no time divides by its length). The compiler is asked for the
code before its optimizations, where each operation of the source is still one instruction, and these two are replaced by calls. Rounding
toward zero and the missing denormals are a mode of the processor, which each of the game's threads sets (port/sly1/host/kernel_services.cpp).

The same text loses its claims that an address is a multiple of 16: the game's structures have another layout here, where a quadword of theirs
may not be at one, and x86-64 stops a program at an aligned load or store there.
"""
import re
import subprocess
from pathlib import Path

DIVISION = re.compile(r"= fdiv (?:[a-z]+ )*float ([^,\n]+), ([^,\s]+)")
CONVERSION = re.compile(r"= fpto([su])i float ([^,\s]+) to (i\d+)")
ALIGNED = re.compile(r"\balign 16\b")
OWN_MEMORY = re.compile(r"= alloca |^@")  # a variable's own alignment, which is kept
DIVIDE = """
define internal float @sly1.divide(float %dividend, float %divisor) alwaysinline nounwind {
  %quotient = fdiv float %dividend, %divisor
  %by.zero = fcmp oeq float %divisor, 0.0
  %dividend.bits = bitcast float %dividend to i32
  %divisor.bits = bitcast float %divisor to i32
  %signs = xor i32 %dividend.bits, %divisor.bits
  %sign = and i32 %signs, -2147483648
  %largest.bits = or i32 %sign, 2139095039
  %largest = bitcast i32 %largest.bits to float
  %result = select i1 %by.zero, float %largest, float %quotient
  ret float %result
}
"""


def console_floats(code):
    """The module's text with the console's division and conversions."""
    code, divisions = DIVISION.subn(r"= call float @sly1.divide(float \1, float \2)", code)
    used = set()

    def saturating(match):
        sign, value, width = match.groups()
        used.add((sign, width))
        return "= call %s @llvm.fpto%si.sat.%s.f32(float %s)" % (width, sign, width, value)
    code = CONVERSION.sub(saturating, code)
    for sign, width in sorted(used):
        declaration = "declare %s @llvm.fpto%si.sat.%s.f32(float)" % (width, sign, width)
        if declaration not in code:
            code += "\n" + declaration + "\n"
    return code + (DIVIDE if divisions else "")


def unaligned_quadwords(code):
    """The module's text with no access that needs an address which is a multiple of 16."""
    return "\n".join(line if OWN_MEMORY.search(line) else ALIGNED.sub("align 1", line) for line in code.split("\n"))


def compile_unit(command, source, target, checks=()):
    """Compile `source` with `command` (a compiler and its flags) to the object `target`. Returns what the compiler says when it fails."""
    code = Path(str(target) + ".ll")
    emitted = subprocess.run([*command, *checks, "-Xclang", "-disable-llvm-passes", "-S", "-emit-llvm", str(source), "-o", str(code)],
                             capture_output=True, text=True)
    if emitted.returncode:
        return emitted.stderr
    code.write_text(unaligned_quadwords(console_floats(code.read_text())))
    built = subprocess.run(["clang", "-O2", "-g", "-Wno-everything", "-ffp-contract=off", *checks, "-c", str(code), "-o", str(target)],
                           capture_output=True, text=True)
    code.unlink()
    return built.stderr if built.returncode else None
