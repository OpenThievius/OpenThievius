// SPDX-License-Identifier: AGPL-3.0-or-later
// Native host implementation of the game's asynchronous EE alarm syscall.
#include "sly1/native_alarm.h"

#include <SDL3/SDL.h>

#include <new>

namespace {
struct AlarmRequest {
    OpenRacNativeAlarmHandler handler;
    unsigned int ticks;
    int argument;
};

Uint32 SDLCALL dispatch_alarm(void* userdata, SDL_TimerID, Uint32) {
    auto* request = static_cast<AlarmRequest*>(userdata);
    const auto handler = request->handler;
    const auto ticks = static_cast<unsigned short>(request->ticks);
    const int argument = request->argument;
    delete request;
    handler(0, ticks, argument);
    return 0;
}
} // namespace

extern "C" int openrac_native_schedule_alarm(
    unsigned int ticks, OpenRacNativeAlarmHandler handler, int argument) {
    if (handler == nullptr) return -1;
    auto* request = new (std::nothrow) AlarmRequest{handler, ticks, argument};
    if (request == nullptr) return -1;

    // EE alarm delays are measured in 1/60-second ticks. Round up to avoid
    // waking a waiter before its requested tick interval has elapsed.
    Uint32 milliseconds = static_cast<Uint32>(
        (static_cast<unsigned long long>(ticks) * 1000ull + 59ull) / 60ull);
    if (milliseconds == 0) milliseconds = 1;
    if (SDL_AddTimer(milliseconds, dispatch_alarm, request) == 0) {
        delete request;
        return -1;
    }
    return 0;
}
