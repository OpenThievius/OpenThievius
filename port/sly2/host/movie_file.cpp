// SPDX-License-Identifier: AGPL-3.0-or-later
// The movies' container: see movie_file.h.

#include "movie_file.h"

#include <algorithm>
#include <cstring>

namespace sly2::host {

namespace {

constexpr int kEndCode = 0xB9, kPackHeader = 0xBA, kPrivateStream = 0xBD, kFirstVideoStream = 0xE0, kLastVideoStream = 0xEF;
constexpr std::size_t kPackHeaderBytes = 14, kPacketHeaderBytes = 6, kTrackNameBytes = 4, kSoundHeaderBytes = 40;
constexpr std::uint32_t kProcessorAdpcm = 0x10;

}  // namespace

void MovieFile::feed(const std::uint8_t* bytes, std::size_t count) {
    m_bytes.insert(m_bytes.end(), bytes, bytes + count);
    std::size_t place = 0;
    while (!m_ended && take_packet(place)) {}
    m_bytes.erase(m_bytes.begin(), m_bytes.begin() + static_cast<std::ptrdiff_t>(m_ended ? m_bytes.size() : place));
}

// Moves `place` past one pack header or packet; false when the rest of it has not come yet.
bool MovieFile::take_packet(std::size_t& place) {
    const std::uint8_t* bytes = m_bytes.data() + place;
    const std::size_t left = m_bytes.size() - place;
    if (left < 4) return false;
    if (bytes[0] != 0 || bytes[1] != 0 || bytes[2] != 1 || bytes[3] < kEndCode) {
        ++place;  // not at a start code: look for the next
        return true;
    }
    const int stream = bytes[3];
    if (stream == kEndCode) {
        m_ended = true;
        return false;
    }
    if (stream == kPackHeader) {
        if (left < kPackHeaderBytes) return false;
        const std::size_t size = kPackHeaderBytes + (bytes[13] & 7);
        if (left < size) return false;
        place += size;
        return true;
    }
    if (left < kPacketHeaderBytes) return false;
    const std::size_t size = kPacketHeaderBytes + (static_cast<std::size_t>(bytes[4]) << 8 | bytes[5]);
    if (left < size) return false;
    place += size;
    if (stream == kPrivateStream || (stream >= kFirstVideoStream && stream <= kLastVideoStream)) {
        packet(stream, bytes + kPacketHeaderBytes, size - kPacketHeaderBytes);
    }
    return true;
}

void MovieFile::packet(int stream, const std::uint8_t* bytes, std::size_t count) {
    if (count < 3) return;
    const std::size_t header = 3 + static_cast<std::size_t>(bytes[2]);
    if (header > count) return;
    bytes += header;
    count -= header;
    if (stream != kPrivateStream) {
        m_video.insert(m_video.end(), bytes, bytes + count);
        return;
    }
    static const std::uint8_t track[kTrackNameBytes] = {0xFF, 0xA1, 0x00, 0x00};
    if (count < kTrackNameBytes || std::memcmp(bytes, track, kTrackNameBytes) != 0) return;
    m_sound.insert(m_sound.end(), bytes + kTrackNameBytes, bytes + count);
    decode_sound();
}

void MovieFile::decode_sound() {
    if (!m_header_read) {
        if (m_sound.size() < kSoundHeaderBytes) return;
        m_header_read = true;
        const std::uint8_t* header = m_sound.data();
        const auto rate = read_number<std::uint32_t>(header + 12), channels = read_number<std::uint32_t>(header + 16);
        const auto interleave = read_number<std::uint32_t>(header + 20);
        if (std::memcmp(header, "SShd", 4) == 0 && std::memcmp(header + 32, "SSbd", 4) == 0 && read_number<std::uint32_t>(header + 8) == kProcessorAdpcm &&
            rate >= 4000 && rate <= 96000 && (channels == 1 || channels == 2) && interleave >= kFrameBytes && interleave <= 0x10000 &&
            interleave % kFrameBytes == 0) {
            m_rate = static_cast<int>(rate);
            m_channels = static_cast<int>(channels);
            m_interleave = static_cast<int>(interleave);
            m_sound_left = read_number<std::uint32_t>(header + 36);
        }
        m_sound.erase(m_sound.begin(), m_sound.begin() + kSoundHeaderBytes);
    }
    if (m_rate == 0) {
        m_sound.clear();
        return;
    }
    const std::size_t block = static_cast<std::size_t>(m_interleave) * static_cast<std::size_t>(m_channels);
    std::size_t place = 0;
    for (; m_sound.size() - place >= block && m_sound_left >= block; place += block, m_sound_left -= block) {
        const int frames = m_interleave / kFrameBytes;
        const std::size_t first = m_samples.size();
        m_samples.resize(first + static_cast<std::size_t>(frames) * kFrameSamples * 2);
        for (int channel = 0; channel < m_channels; ++channel) {
            for (int frame = 0; frame < frames; ++frame) {
                std::int16_t decoded[kFrameSamples];
                m_decoders[channel].frame(m_sound.data() + place + static_cast<std::size_t>(channel * m_interleave + frame * kFrameBytes), decoded);
                for (int index = 0; index < kFrameSamples; ++index) {
                    std::int16_t* to = m_samples.data() + first + static_cast<std::size_t>(frame * kFrameSamples + index) * 2;
                    to[channel] = decoded[index];
                    if (m_channels == 1) to[1] = decoded[index];
                }
            }
        }
    }
    if (m_sound_left < block) {
        m_sound.clear();
    } else {
        m_sound.erase(m_sound.begin(), m_sound.begin() + static_cast<std::ptrdiff_t>(place));
    }
}

}  // namespace sly2::host
