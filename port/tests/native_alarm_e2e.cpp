// SPDX-License-Identifier: AGPL-3.0-or-later
// Asset-free end-to-end check of the cross-platform native alarm service.
#include "sly1/native_alarm.h"

#include <SDL3/SDL.h>

#include <atomic>
#include <chrono>
#include <cstdio>

namespace {
std::atomic<unsigned int> g_callback_count{0};
std::atomic<unsigned int> g_callback_ticks{0};
std::atomic<int> g_callback_argument{0};
std::chrono::steady_clock::time_point g_started;
std::chrono::steady_clock::time_point g_completed;

void alarm_handler(int, unsigned short ticks, int argument) {
    g_completed = std::chrono::steady_clock::now();
    g_callback_ticks.store(ticks, std::memory_order_relaxed);
    g_callback_argument.store(argument, std::memory_order_relaxed);
    g_callback_count.fetch_add(1, std::memory_order_release);
}
} // namespace

int main() {
    if (!SDL_Init(0)) {
        std::fprintf(stderr, "SDL timer initialization failed: %s\n", SDL_GetError());
        return 1;
    }

    constexpr unsigned short kTicks = 3;
    constexpr int kArgument = 0x13579;
    g_started = std::chrono::steady_clock::now();
    if (openrac_native_schedule_alarm(kTicks, alarm_handler, kArgument) != 0) {
        std::fprintf(stderr, "native alarm scheduling failed: %s\n", SDL_GetError());
        SDL_Quit();
        return 1;
    }

    const auto deadline = g_started + std::chrono::seconds(2);
    while (g_callback_count.load(std::memory_order_acquire) == 0 &&
           std::chrono::steady_clock::now() < deadline)
        SDL_Delay(1);

    const auto callbacks = g_callback_count.load(std::memory_order_acquire);
    const auto elapsed = std::chrono::duration_cast<std::chrono::milliseconds>(
        g_completed - g_started).count();
    const bool valid = callbacks == 1 &&
        g_callback_ticks.load(std::memory_order_relaxed) == kTicks &&
        g_callback_argument.load(std::memory_order_relaxed) == kArgument &&
        elapsed >= 40 && elapsed < 2000;
    SDL_Quit();
    if (!valid) {
        std::fprintf(stderr,
                     "native alarm mismatch: callbacks=%u ticks=%u argument=%#x elapsed=%lldms\n",
                     callbacks, g_callback_ticks.load(std::memory_order_relaxed),
                     g_callback_argument.load(std::memory_order_relaxed),
                     static_cast<long long>(elapsed));
        return 1;
    }
    std::printf("ok: native alarm callback delivered after %lldms with %u ticks and argument %#x\n",
                static_cast<long long>(elapsed), kTicks, kArgument);
    return 0;
}
