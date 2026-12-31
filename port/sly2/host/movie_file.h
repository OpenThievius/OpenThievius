// SPDX-License-Identifier: AGPL-3.0-or-later
// A movie of the disc taken apart: an MPEG-2 program stream (ISO/IEC 13818-1) with one video stream and, in the first private stream, one sound track in
// the sound processor's ADPCM. The track begins with a header of two parts, SShd (the kind, the rate, the channels, the interleave) and SSbd (the size).
#ifndef SLY2_HOST_MOVIE_FILE_H
#define SLY2_HOST_MOVIE_FILE_H

#include <cstddef>
#include <cstdint>
#include <vector>

#include "sound_chip.h"

namespace sly2::host {

class MovieFile {
public:
    // Gives the next bytes of the file. What comes out is added to video() and samples(), which the caller empties.
    void feed(const std::uint8_t* bytes, std::size_t count);

    std::vector<std::uint8_t>& video() { return m_video; }
    std::vector<std::int16_t>& samples() { return m_samples; }  // left and right in turn
    int sound_rate() const { return m_rate; }                   // 0 until the track's header is read, or when the kind is not known
    bool ended() const { return m_ended; }                      // the stream's end code was read

private:
    bool take_packet(std::size_t& place);
    void packet(int stream, const std::uint8_t* bytes, std::size_t count);
    void decode_sound();

    std::vector<std::uint8_t> m_bytes, m_video, m_sound;
    std::vector<std::int16_t> m_samples;
    std::uint64_t m_sound_left = 0;
    int m_rate = 0, m_channels = 0, m_interleave = 0;
    bool m_header_read = false, m_ended = false;
    Decoder m_decoders[2];
};

}  // namespace sly2::host
#endif
