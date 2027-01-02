// SPDX-License-Identifier: AGPL-3.0-or-later
// The EE kernel's calls under the names sly1-decomp gives them (include/kernel_calls.h), on the kernel model of the Sly 2 host
// (port/sly2/host/kernel.h), whose thread and semaphore records have the same fields; and what include/system.h reads of the processor.

#include <cfenv>
#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <thread>

#if defined(__x86_64__)
#include <xmmintrin.h>
#endif

#include "sly1_host.h"
#include "../../sly2/host/dma_address.h"
#include "../../sly2/host/kernel.h"
#include "../../sly2/host/mmio.h"
#include "../../sly2/host/trap.h"

namespace {
constexpr std::uint32_t kGsInterruptMask = 0x12001010;
}

extern "C" void sly2_host_poll(void);

extern "C" {

int MakeThread(void *parameters) { return CreateThread(parameters); }
void RunThread(int thread, void *argument) { StartThread(thread, argument); }
int EndOwnThread(void) { ExitThread(); return 0; }
int GetCurrentThreadId(void) { return GetThreadId(); }
void SetThreadPriority(int thread, int priority) { ChangeThreadPriority(thread, priority); }

int NewSemaphore(void *parameters) { return CreateSema(parameters); }
int AwaitSemaphore(int semaphore) { return WaitSema(semaphore); }
int PostSemaphore(int semaphore) { return SignalSema(semaphore); }
int PostSemaphoreFromInterrupt(int semaphore) { return iSignalSema(semaphore); }

void AddInterruptHandler(int cause, int (*handler)(int), int next) { AddIntcHandler(cause, handler, next); }
void RemoveInterruptHandler(int cause, int id) { RemoveIntcHandler(cause, id); }
int DisableInterruptCause(int cause) { return DisableIntc(cause); }
unsigned char g_globalPointer[16];  // what a thread of the console's finds small data by: the kernel model ignores it
void SyncCache(int) {}
void SetVideoModeSyscall(int, int, int) {}
int ReadGsInterruptMask(void) { return static_cast<int>(sly2_host_mmio_read64(kGsInterruptMask)); }
int WriteGsInterruptMask(std::uint64_t mask) { sly2_host_mmio_write64(kGsInterruptMask, mask); return 0; }

// The interrupt handlers of the game end by enabling interrupts, which on the console lets the next one in: the kernel model does that itself.
unsigned sly1_host_interrupts_enabled(void) {
    const int were_enabled = DIntr();
    if (were_enabled) EIntr();
    return were_enabled;
}
void sly1_host_enable_interrupts(void) {}
void sly1_host_disable_interrupts(void) {}
std::uint64_t sly1_host_cycle_count(void) { return sly2_host_count_register(); }
int sly1_host_current_thread(void) { return GetThreadId(); }

// Called on each of the game's threads as it starts: its stack is made known to the DMA, and its floats are rounded toward zero, with no
// denormals, as the EE's FPU and VU0 have it.
void sly1_host_enter_thread(const void *stack, std::size_t size) {
    sly2_host_dma_register_region(stack, size);
    std::fesetround(FE_TOWARDZERO);
#if defined(__x86_64__)
    _mm_setcsr(_mm_getcsr() | 0x8040u);  // results and operands
#elif defined(__aarch64__)
    std::uint64_t mode;
    __asm__ volatile("mrs %0, fpcr" : "=r"(mode));
    __asm__ volatile("msr fpcr, %0" : : "r"(mode | std::uint64_t{1} << 24));
#endif
}

void sly1_host_wait(void) {
    sly2_host_poll();
    std::this_thread::sleep_for(std::chrono::microseconds(20));
}

void sly1_host_fail(const char *reason) {
    sly2_host_trap(reason);
    std::abort();
}

}  // extern "C"

int EnableInterruptCause(int cause) { return EnableIntc(cause); }
