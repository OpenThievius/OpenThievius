// SPDX-License-Identifier: AGPL-3.0-or-later
// A decoder of MPEG-2 video, written from the public standard (ISO/IEC 13818-2), for what the movies of the disc use: 4:2:0 frame pictures of the kinds I,
// P and B, progressive or interlaced (field prediction and field transforms). A picture of another form (a field picture, dual-prime prediction, 4:2:2)
// ends the video: error() says why.
//
// Give it the video stream in pieces of any size with feed(), and finish() after the last. next() gives the pictures in the order they are shown.
#ifndef SLY2_HOST_MPEG2_DECODER_H
#define SLY2_HOST_MPEG2_DECODER_H

#include <array>
#include <cstddef>
#include <cstdint>
#include <deque>
#include <memory>
#include <string>
#include <vector>

namespace sly2::host {

struct VideoPicture {
    int width = 0, height = 0;  // of the picture shown; the planes are as wide as `stride`, and half of it
    int stride = 0;
    std::vector<std::uint8_t> luma, blue, red;
};

class Mpeg2Decoder {
public:
    Mpeg2Decoder();
    void feed(const std::uint8_t* bytes, std::size_t count);
    void finish();
    std::shared_ptr<const VideoPicture> next();  // null when it needs more of the stream, or at the end
    const std::string& error() const { return m_error; }
    double pictures_a_second() const { return m_rate; }

private:
    enum Kind { kIntra = 1, kPredicted = 2, kBidirectional = 3 };
    class Bits;
    struct Macroblock;
    struct Slice;

    void decode_ready_units();
    void unit(const std::uint8_t* bytes, std::size_t count);
    void sequence_header(Bits& bits);
    void extension(Bits& bits);
    void picture_header(Bits& bits);
    void begin_picture();
    void end_picture();
    void slice(Bits& bits, int row);
    bool macroblock(Bits& bits, Slice& slice);
    void motion_vector(Bits& bits, int direction, int vertical_scale, int (&prediction)[2], int (&vector)[2]);
    void predict(const Macroblock& block, int column, int row);
    void predict_area(const VideoPicture& reference, const int (&vector)[2], int column, int row, int from_field, int to_field, bool average);
    bool intra_block(Bits& bits, Slice& slice, int component, std::int32_t (&block)[64]);
    bool other_block(Bits& bits, int scale, std::int32_t (&block)[64]);
    void put_block(std::int32_t (&block)[64], int index, int column, int row, bool field_transform, bool add);
    void fail(const char* reason) { if (m_error.empty()) m_error = reason; }

    std::vector<std::uint8_t> m_bytes;  // what is not decoded yet: from the start code of a unit on
    std::size_t m_searched = 0;         // no start code of the next unit before this place
    bool m_finished = false;
    std::string m_error;

    int m_width = 0, m_height = 0, m_columns = 0, m_rows = 0;
    double m_rate = 30000.0 / 1001.0;
    std::array<std::uint8_t, 64> m_intra_matrix, m_other_matrix;

    // the picture being decoded
    int m_kind = 0;
    int m_vector_range[2][2] = {};  // f_code, by direction and by horizontal or vertical
    int m_dc_precision = 0;
    bool m_frame_only = true, m_other_scale = false, m_other_table = false, m_other_scan = false, m_concealment = false;
    bool m_in_picture = false, m_skipped = false;
    std::shared_ptr<VideoPicture> m_picture;
    std::shared_ptr<const VideoPicture> m_references[2];  // the older and the newer
    std::shared_ptr<const VideoPicture> m_held;           // the newer one, until its turn to be shown
    std::deque<std::shared_ptr<const VideoPicture>> m_shown;
};

}  // namespace sly2::host
#endif
