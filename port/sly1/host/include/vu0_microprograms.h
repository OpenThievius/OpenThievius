// SPDX-License-Identifier: AGPL-3.0-or-later
// VU0 in micro mode (port/sly1/host/vu0_microprograms.cpp): its registers and memories, and an interpreter
// that runs the game's own microcode (loaded by VIF0's MPG, the DMA services) when the game
// starts a microprogram (vcallms, VIF0's MSCAL). The game's VU0 microcode is three small programs:
// the particle filter (0x010) and the two light tests (0x060, 0x168).
#ifndef SLY1_HOST_VU0_MICROPROGRAMS_H
#define SLY1_HOST_VU0_MICROPROGRAMS_H

#include <cstdint>

namespace sly1_host {
namespace vu0 {

struct State {
    float vf[32][4];
    std::uint16_t vi[16];
    float acc[4];
    float q, i;
    std::uint32_t mac;    // the MAC flags the last arithmetic left
    std::uint32_t pc;     // where MSCNT goes on (in 64-bit instructions)
    alignas(16) std::uint8_t data[4096];
    std::uint32_t micro[1024];   // 512 instructions: lower word, upper word
};

State& Vu0();

// Runs the microprogram at byte address addr until its end bit.
void Run(std::uint32_t addr);

// Carries out the VIF codes from word to end as VIF0 does: uploads of microprograms (MPG) and of whole quadwords
// (UNPACK V4-32), and starts of a microprogram (MSCAL). The game sends VIF0 no others; one is reported and ends the packet.
void FeedVif(const std::uint32_t* word, const std::uint32_t* end);

}  // namespace vu0
}  // namespace sly1_host

#endif
