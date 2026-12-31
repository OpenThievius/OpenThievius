// SPDX-License-Identifier: AGPL-3.0-or-later
// What the sound processor does with a voice, for the mixer's streams and bank sounds: its pitch register, the interpolation between samples, the
// ADPCM decoder and the volume envelope. Decoder and Envelope are adapted from sly1-nx, port/audio/audio.cpp at
// 3e882f249ab5e4684f98a7e5284eb64674210f03 (AGPL-3.0-or-later).
#ifndef SLY2_HOST_SOUND_CHIP_H
#define SLY2_HOST_SOUND_CHIP_H

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstring>

namespace sly2::host {

inline constexpr int kOutputRate = 48000;
inline constexpr int kFrameBytes = 16;
inline constexpr int kFrameSamples = 28;
inline constexpr double kPitchOne = 4096.0;     // the sound processor's pitch for 48 kHz
inline constexpr double kFastestAdvance = 4.0;  // samples for each one played: the pitch goes up to 0x4000

template <typename Number>
Number read_number(const std::uint8_t* bytes) {
    Number value;
    std::memcpy(&value, bytes, sizeof value);
    return value;
}

// The samples of a sound for each one played: the sound processor's pitch register counts in 4096ths of its 48 kHz, so 22050 Hz plays as 22043.
inline double register_pitch(double rate) { return std::min(std::floor(rate * kPitchOne / kOutputRate) / kPitchOne, kFastestAdvance); }

// The last four samples of a sound and the value between them that the sound processor plays: each is weighted by a bell-shaped kernel, a windowed sine
// with 256 places between two samples, which takes away some of the highs. Fitted to a line of speech in a recording of the console, it leaves the same
// gain at all heights; a straight line between two samples was too bright.
struct Interpolator {
    float samples[4] = {};  // the oldest first

    void push(float sample) {
        std::copy(samples + 1, samples + 4, samples);
        samples[3] = sample;
    }
    float at(double phase) const {
        static const std::array<float, 2 * kPlaces> kernel = make_kernel();
        const int place = std::min(static_cast<int>(phase * kPlaces), kPlaces - 1);
        return samples[0] * kernel[kPlaces - 1 - place] + samples[1] * kernel[2 * kPlaces - 1 - place] + samples[2] * kernel[kPlaces + place] +
               samples[3] * kernel[place];
    }

private:
    static constexpr int kPlaces = 256;
    // the rising half of the bell; its highest value on the console is 0x59B3 of 0x8000
    static std::array<float, 2 * kPlaces> make_kernel() {
        std::array<float, 2 * kPlaces> kernel;
        constexpr double pi = 3.14159265358979;
        for (int index = 0; index < 2 * kPlaces; ++index) {
            const double distance = 2 * kPlaces - 1 - index + 0.5;
            const double window = 0.42 + 0.5 * std::cos(2 * pi * distance / 1023) + 0.08 * std::cos(4 * pi * distance / 1023);
            kernel[index] = static_cast<float>(std::sin(pi * distance * 2.048 / 1024) / distance * window);
        }
        const float scale = static_cast<float>(0x59B3) / 0x8000 / kernel.back();
        for (float& weight : kernel) {
            weight *= scale;
        }
        return kernel;
    }
};

// The sound processor's ADPCM: a shift and a filter, a flags byte, and 28 samples of four bits.
struct Decoder {
    int newer = 0, older = 0;
    void frame(const std::uint8_t* bytes, std::int16_t* samples) {
        static const int first[5] = {0, 60, 115, 98, 122}, second[5] = {0, 0, -52, -55, -60};
        const int shift = (bytes[0] & 0xF) > 12 ? 9 : bytes[0] & 0xF;
        const int filter = (bytes[0] >> 4) > 4 ? 0 : bytes[0] >> 4;
        for (int index = 0; index < kFrameSamples; ++index) {
            const int nibble = (bytes[2 + index / 2] >> ((index & 1) * 4)) & 0xF;
            int sample = static_cast<std::int16_t>(nibble << 12) >> shift;
            sample += (newer * first[filter] + older * second[filter] + 32) >> 6;
            sample = std::clamp(sample, -32768, 32767);
            samples[index] = static_cast<std::int16_t>(sample);
            older = newer;
            newer = sample;
        }
    }
};

// The sound processor's volume envelope from its two words. First: exponential attack (15), its shift (14-10) and step (9-8), the decay's shift (7-4), the
// sustain level (3-0). Second: exponential sustain (15), falling (14), its shift (12-8) and step (7-6), exponential release (5), its shift (4-0).
struct Envelope {
    enum Phase { Attack, Decay, Sustain, Release, Off };
    std::uint16_t first = 0, second = 0;
    int level = 0, phase = Attack, wait = 0;

    void release() {
        if (phase != Off) {
            phase = Release;
            wait = 0;
        }
    }
    bool silent() const { return phase == Off || (phase == Sustain && level == 0); }
    float next() {
        if (phase == Decay && level <= ((first & 0xF) + 1) * 0x800) {
            phase = Sustain;
        }
        int shift = 0, step = -8;
        bool exponential = true, falling = true;
        switch (phase) {
            case Off: return 0.0f;
            case Attack:
                exponential = (first & 0x8000) != 0;
                falling = false;
                shift = (first >> 10) & 0x1F;
                step = 7 - ((first >> 8) & 3);
                break;
            case Decay: shift = (first >> 4) & 0xF; break;
            case Sustain:
                exponential = (second & 0x8000) != 0;
                falling = (second & 0x4000) != 0;
                shift = (second >> 8) & 0x1F;
                step = falling ? -8 + ((second >> 6) & 3) : 7 - ((second >> 6) & 3);
                break;
            default:
                exponential = (second & 0x20) != 0;
                shift = second & 0x1F;
                break;
        }
        if (wait > 0) {
            --wait;
            return static_cast<float>(level) / 32767.0f;
        }
        int cycles = 1 << std::max(0, shift - 11);
        int change = step * (1 << std::max(0, 11 - shift));
        if (exponential && !falling && level > 0x6000) {
            cycles *= 4;
        }
        if (exponential && falling) {
            change = -((-change * level + 0x7FFF) >> 15);
        }
        level = std::clamp(level + change, 0, 0x7FFF);
        wait = cycles - 1;
        if (phase == Attack && level == 0x7FFF) {
            phase = Decay;
            wait = 0;
        } else if (phase == Release && level == 0) {
            phase = Off;
        }
        return static_cast<float>(level) / 32767.0f;
    }
};

}  // namespace sly2::host
#endif
