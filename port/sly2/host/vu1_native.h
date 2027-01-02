// SPDX-License-Identifier: AGPL-3.0-or-later
// What a translated VU1 program (port/tools/vu1_translate.cpp) is made of: an instruction at an address, whose operands and stall are known when it is
// compiled, and the ways out of the program.
#pragma once

#include "vu1_instructions.h"

namespace sly2::host {

using namespace vu1_detail;

// Gives the cycles it waited for Q or P, kLatency - 1 when that many or more. `flags_read` is false when nothing can read the flags its upper half sets,
// `old_integer_read` when no branch right behind it can read the integer register it changes. With `all_flags` the status's sticky bits are kept too.
template <uint64_t words, uint32_t address, uint32_t stall, bool flags_read, bool old_integer_read, bool all_flags>
[[gnu::always_inline]] inline uint32_t Do(Machine &machine) {
    static constexpr Instruction instruction = [] {
        Instruction taken_apart = TakeApart(words);
        taken_apart.flags_unread = !flags_read;
        taken_apart.denormals_flushed = true;  // Vu1::run sees to it
        taken_apart.flags_delayed = !all_flags;
        taken_apart.old_integer_unread = !old_integer_read;
        return taken_apart;
    }();
    // Named here, the functions are known where they are called and become part of the program.
    static constexpr Operation upper = instruction.upper, lower = instruction.lower;
    machine.pc = address;
    const auto run_upper = [&] [[gnu::always_inline]] { [[clang::always_inline]] return upper(machine, instruction); };
    const auto run_lower = [&] [[gnu::always_inline]] { [[clang::always_inline]] return lower(machine, instruction); };
    return std::min<uint32_t>(Perform(machine, instruction, stall, kMasks[instruction.upper_mask], kMasks[instruction.mask], run_upper, run_lower), kLatency - 1);
}

[[gnu::always_inline]] inline Vu1End End(Machine &machine, uint32_t next, bool all_flags) {
    machine.end(next, !all_flags);
    machine.keep_registers();
    return Vu1End::kEnded;
}

[[gnu::always_inline]] inline Vu1End Fail(Machine &machine) {
    machine.keep_registers();
    return Vu1End::kFailed;
}

[[gnu::noinline]] inline Vu1End InterpretRest(Machine machine, const Pipeline &before, int32_t branch, bool all_flags) {  // a copy: the caller's stays in registers
    if (!all_flags) machine.queue_flags();
    const bool ended = Interpret(machine, before, branch);
    machine.keep_registers();
    return ended ? Vu1End::kEnded : Vu1End::kFailed;
}

[[gnu::always_inline]] inline Vu1End GoOn(Machine &machine, uint32_t address, const Pipeline &before, int32_t branch, bool all_flags) {
    machine.pc = address;
    return InterpretRest(machine, before, branch, all_flags);
}

void use_translated_vu1_programs();  // the translated file's

}  // namespace sly2::host
