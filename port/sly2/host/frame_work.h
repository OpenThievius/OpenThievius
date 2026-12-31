// SPDX-License-Identifier: AGPL-3.0-or-later
// How much processor time each of the port's threads takes, for SLY2_TRACE_FRAMES: a machine that keeps up shows 60 frames a second whether it has
// a tenth or nine tenths of a frame to spare, and one that is busy with something else shows fewer. Off until wanted() is set, before the threads start.
#pragma once

#include <time.h>

#include <atomic>
#include <cstdint>

namespace sly2::host::frame_work {

enum Part { kGame, kVu1, kGs, kWindow, kParts };
constexpr const char *kNames[kParts] = {"game", "vu1", "gs", "window"};

inline bool &wanted() {
    static bool is_wanted = false;
    return is_wanted;
}

inline std::atomic<std::uint64_t> &nanoseconds(Part part) {
    static std::atomic<std::uint64_t> counts[kParts];
    return counts[part];
}

// Adds what the calling thread has used since it last called this. For a thread that does one part's work, now and then.
inline void note(Part part) {
    if (!wanted()) return;
    thread_local std::uint64_t before = 0;
    timespec now{};
    clock_gettime(CLOCK_THREAD_CPUTIME_ID, &now);
    const std::uint64_t used = static_cast<std::uint64_t>(now.tv_sec) * 1000000000 + static_cast<std::uint64_t>(now.tv_nsec);
    nanoseconds(part) += used - before;
    before = used;
}

}  // namespace sly2::host::frame_work
