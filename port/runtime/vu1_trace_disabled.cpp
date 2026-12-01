/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Trace-only VU1 hooks for the direct host-native mesh renderer build. */
#include <cstddef>
#include <cstdint>

extern "C" std::size_t openrac_native_vu_ndc_copy(float*, std::size_t) {
    return 0;
}

extern "C" std::size_t openrac_native_vu_ndc_copy_full(
    float*, std::size_t, unsigned*, std::size_t) {
    return 0;
}

extern "C" std::size_t openrac_native_vu_ndc_copy_group(float*, std::size_t) {
    return 0;
}

extern "C" std::size_t openrac_native_vu_ndc_take(
    float*, std::size_t, unsigned*, std::size_t) {
    return 0;
}

extern "C" void openrac_trace_accepted_kick_xyz(const void*, size_t, const char*) {}

extern "C" void openrac_guest_vu1_set_itop(uint32_t) {}

extern "C" void openrac_guest_vu1_set_trace_context(uint32_t, uint32_t) {}

extern "C" void openrac_guest_vu1_set_trace_target_submission(
    uint32_t, uint32_t, uint32_t) {}

extern "C" int openrac_guest_vu1_trace_target_context_matches(void) {
    return 0;
}
