/* SPDX-License-Identifier: AGPL-3.0-or-later */
/* What the host edits of sly1-decomp's units (port/sly1/edits) call. C and C++. */
#ifndef SLY1_HOST_H
#define SLY1_HOST_H

#include <stdarg.h>
#include <stdint.h>

#define SLY1_HOST_FORMAT_SLOTS 64

#ifdef __cplusplus
extern "C" {
#endif
/* prints the reason and stops the program */
__attribute__((noreturn)) void sly1_host_fail(const char *reason);
/* the word that stands for a hardware register (mmio.cpp) */
volatile unsigned int *sly1_host_register(unsigned int address);
/* the game's heap, a block of the host's (heap.cpp) */
void *sly1_host_heap_begin(void);
void *sly1_host_heap_end(void);
/* a format's arguments in eight-byte slots, in the order the format takes them (format_arguments.cpp) */
void sly1_host_format_slots(void *slots, const void *format, va_list arguments);
/* the sound driver's side (sound_commands.cpp) */
void sly1_host_set_shared_packet(void *packet);
void sly1_host_write_iop_memory(int address, const void *source, int size);
/* the movie's video on its way to the decoder (movie_decoder.cpp) */
void sly1_host_movie_video(const void *data, int size);
/* VU1's data memory (port/sly2/host/dma_address.cpp) */
char *sly2_host_vu1_memory(void);
/* the blocks of the game's heap, for a build with -fsanitize=address: a gap after each that nothing may touch, and what was given back */
#if defined(__has_feature)
#if __has_feature(address_sanitizer)
#define SLY1_HOST_CHECKS_ADDRESSES 1
#endif
#endif
#ifdef SLY1_HOST_CHECKS_ADDRESSES
#define SLY1_HOST_BLOCK_GAP 64
void __asan_poison_memory_region(const volatile void *address, __SIZE_TYPE__ size);
void __asan_unpoison_memory_region(const volatile void *address, __SIZE_TYPE__ size);
#define sly1_host_open_block(block, size) __asan_unpoison_memory_region(block, size), __asan_poison_memory_region((char *)(block) + (size), SLY1_HOST_BLOCK_GAP)
#define sly1_host_close_blocks(begin, end) __asan_poison_memory_region(begin, (__SIZE_TYPE__)((char *)(end) - (char *)(begin)))
#else
#define SLY1_HOST_BLOCK_GAP 0
#define sly1_host_open_block(block, size) ((void)0)
#define sly1_host_close_blocks(begin, end) ((void)0)
#endif
/* enters a level at once, for a test (level_entry.cpp): 0 when the game has no such level */
int sly1_host_enter_level(int episode, int level);
void sly1_host_level_entry_step(void);
/* for a loop that waits: lets interrupts and higher threads in, and gives the processor away for a moment */
void sly1_host_wait(void);
/* a pointer's 32-bit short form and back (port/sly2/host/dma_address.cpp) */
uint32_t sly2_host_dma_address(const void *pointer);
void *sly2_host_dma_pointer(uint32_t address);
#ifdef __cplusplus
}
#endif

#endif
