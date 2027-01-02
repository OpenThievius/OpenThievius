/* SPDX-License-Identifier: AGPL-3.0-or-later */
/* The host's include/system.h, in place of sly1-decomp's: its processor instructions as calls of the host kernel services. */
#ifndef SYSTEM_H
#define SYSTEM_H

#include "common.h"

#ifdef __cplusplus
extern "C" {
#endif
u32 sly1_host_interrupts_enabled(void);
void sly1_host_enable_interrupts(void);
void sly1_host_disable_interrupts(void);
u64 sly1_host_cycle_count(void);
s32 sly1_host_current_thread(void);
#ifdef __cplusplus
}
#endif

/* The Status register's bit that enables interrupts. */
#define COP0_STATUS_EIE 0x10000

static __inline__ void Sync(void) { __sync_synchronize(); }
static __inline__ void SyncPipeline(void) { __sync_synchronize(); }
static __inline__ void SyncAndEnableInterrupts(void) { sly1_host_enable_interrupts(); }
static __inline__ void SetStatusEie(void) { sly1_host_enable_interrupts(); }
static __inline__ void ClearStatusEie(void) { sly1_host_disable_interrupts(); }
static __inline__ u32 ReadCop0Status(void) { return sly1_host_interrupts_enabled() ? COP0_STATUS_EIE : 0; }
/* The cycle counter: 32 bits, sign extended. */
static __inline__ u64 ReadCop0Count(void) { return (u64)(s64)(s32)sly1_host_cycle_count(); }
static __inline__ s32 CurrentThreadIdFromInterrupt(void) { return sly1_host_current_thread(); }

#endif
