// SPDX-License-Identifier: AGPL-3.0-or-later
// MPEG-2 video: see mpeg2_decoder.h. The numbers in the comments are the clauses of ISO/IEC 13818-2.

#include "mpeg2_decoder.h"

#include <algorithm>
#include <cmath>
#include <cstring>

#include "mpeg2_tables.h"

namespace sly2::host {

using namespace mpeg2;

namespace {

constexpr int kPictureStart = 0x00, kLastSlice = 0xAF, kSequenceHeader = 0xB3, kExtension = 0xB5, kSequenceEnd = 0xB7;
constexpr int kSequenceExtension = 1, kMatrixExtension = 3, kPictureExtension = 8;
constexpr int kFieldMotion = 1, kFrameMotion = 2;
constexpr int kFramePicture = 3;
constexpr int kPadding = 16;  // zeros after a unit, so that reading ahead stays inside
constexpr int kShortBits = 9;
constexpr int kLargestSide = 4096;

const Lookup<11> kIncrementLookup(kIncrements);
const Lookup<6> kIntraTypeLookup(kIntraTypes), kPredictedTypeLookup(kPredictedTypes), kBidirectionalTypeLookup(kBidirectionalTypes);
const Lookup<9> kPatternLookup(kPatterns);
const Lookup<10> kMotionLookup(kMotions);
const Lookup<9> kLumaSizeLookup(kLumaSizes);
const Lookup<10> kColourSizeLookup(kColourSizes);

template <int kBits, std::size_t kCount>
Lookup<kBits> coefficient_lookup(const Code (&own)[kCount]) {
    Lookup<kBits> lookup(kCommonCoefficients);
    for (const Code& code : own) lookup.add(code.bits, code.value);
    return lookup;
}
const Lookup<16> kCoefficientLookups[2] = {coefficient_lookup<16>(kFirstCoefficients), coefficient_lookup<16>(kOtherCoefficients)};

// The codes of up to kShortBits bits, which nearly all are: small enough to stay in the processor's cache.
struct ShortLookup {
    std::array<Lookup<16>::Entry, 1u << kShortBits> entries{};
    explicit ShortLookup(const Lookup<16>& lookup) {
        for (unsigned index = 0; index < entries.size(); ++index) {
            const Lookup<16>::Entry entry = lookup.entries[index << (16 - kShortBits)];
            if (entry.length <= kShortBits) entries[index] = entry;
        }
    }
};
const ShortLookup kShortLookups[2] = {ShortLookup(kCoefficientLookups[0]), ShortLookup(kCoefficientLookups[1])};

std::uint8_t clamp_byte(int value) { return static_cast<std::uint8_t>(std::clamp(value, 0, 255)); }

// The inverse cosine transform (Annex A): the sums of the even and of the odd coefficients, for the rows and then for the columns, in whole numbers.
constexpr int kCosineBits = 12, kRowBitsKept = 3;
constexpr int kCosines[8] = {1448, 2009, 1892, 1703, 1448, 1138, 784, 400};  // half the cosine of n * pi / 16, in 4096ths; the first is the mean's

template <int kStep>
void transform_line(const std::int32_t* in, std::int32_t* out, int shift) {
    const std::int32_t rounding = 1 << (shift - 1);
    const std::int32_t mean = in[0] * kCosines[0], middle = in[4 * kStep] * kCosines[4];
    const std::int32_t outer = in[2 * kStep] * kCosines[2] + in[6 * kStep] * kCosines[6], inner = in[2 * kStep] * kCosines[6] - in[6 * kStep] * kCosines[2];
    const std::int32_t even[4] = {mean + middle + outer, mean - middle + inner, mean - middle - inner, mean + middle - outer};
    const std::int32_t first = in[kStep], third = in[3 * kStep], fifth = in[5 * kStep], seventh = in[7 * kStep];
    const std::int32_t odd[4] = {first * kCosines[1] + third * kCosines[3] + fifth * kCosines[5] + seventh * kCosines[7],
                                 first * kCosines[3] - third * kCosines[7] - fifth * kCosines[1] - seventh * kCosines[5],
                                 first * kCosines[5] - third * kCosines[1] + fifth * kCosines[7] + seventh * kCosines[3],
                                 first * kCosines[7] - third * kCosines[5] + fifth * kCosines[3] - seventh * kCosines[1]};
    for (int index = 0; index < 4; ++index) {
        out[index * kStep] = (even[index] + odd[index] + rounding) >> shift;
        out[(7 - index) * kStep] = (even[index] - odd[index] + rounding) >> shift;
    }
}

void inverse_transform(std::int32_t (&block)[64]) {
    std::int32_t rows[64];
    for (int row = 0; row < 64; row += 8) transform_line<1>(block + row, rows + row, kCosineBits - kRowBitsKept);
    for (int column = 0; column < 8; ++column) transform_line<8>(rows + column, block + column, kCosineBits + kRowBitsKept);
}

// An area of a reference picture moved by half samples (7.6.4). `average` takes the mean with what is there: the second prediction of two.
template <int kWidth>
void copy_area(const std::uint8_t* from, std::uint8_t* to, int stride, int rows, bool half_across, bool half_down, bool average) {
    for (int row = 0; row < rows; ++row, from += stride, to += stride) {
        const std::uint8_t* below = from + stride;
        std::uint8_t line[kWidth];
        if (half_across && half_down) {
            for (int index = 0; index < kWidth; ++index) line[index] = static_cast<std::uint8_t>((from[index] + from[index + 1] + below[index] + below[index + 1] + 2) >> 2);
        } else if (half_across) {
            for (int index = 0; index < kWidth; ++index) line[index] = static_cast<std::uint8_t>((from[index] + from[index + 1] + 1) >> 1);
        } else if (half_down) {
            for (int index = 0; index < kWidth; ++index) line[index] = static_cast<std::uint8_t>((from[index] + below[index] + 1) >> 1);
        } else {
            std::memcpy(line, from, kWidth);
        }
        if (average) {
            for (int index = 0; index < kWidth; ++index) to[index] = static_cast<std::uint8_t>((to[index] + line[index] + 1) >> 1);
        } else {
            std::memcpy(to, line, kWidth);
        }
    }
}

}  // namespace

class Mpeg2Decoder::Bits {
public:
    // kPadding readable bytes follow the `count`
    Bits(const std::uint8_t* bytes, std::size_t count) : m_bytes(bytes), m_end(count * 8) {}

    std::uint32_t peek(int count) const {
        std::uint64_t word;
        std::memcpy(&word, m_bytes + (m_place >> 3), sizeof word);
        word = __builtin_bswap64(word) << (m_place & 7);
        return static_cast<std::uint32_t>(word >> (64 - count));
    }
    void skip(int count) { m_place = std::min(m_place + count, m_end + 1); }  // one past the end: over() stays true
    std::uint32_t take(int count) {
        const std::uint32_t value = peek(count);
        skip(count);
        return value;
    }
    template <int kBits>
    int code(const Lookup<kBits>& lookup) {  // -1 for none
        const auto entry = lookup.entries[peek(kBits)];
        skip(entry.length);
        return entry.length != 0 ? entry.value : -1;
    }
    bool over() const { return m_place > m_end; }

private:
    const std::uint8_t* m_bytes;
    std::size_t m_place = 0, m_end;
};

struct Mpeg2Decoder::Macroblock {
    int type = 0;
    bool by_field = false;
    int vectors[2][2][2] = {};  // of the first and the second field (or the frame), by direction, across and down
    int fields[2][2] = {};      // the field a prediction by field reads from
};

struct Mpeg2Decoder::Slice {
    int address = 0;  // of the macroblock before
    bool started = false;
    int scale = 0;
    int means[3] = {};
    int predictions[2][2][2] = {};
    Macroblock last;
};

Mpeg2Decoder::Mpeg2Decoder() {
    std::copy(std::begin(kIntraMatrix), std::end(kIntraMatrix), m_intra_matrix.begin());
    m_other_matrix.fill(16);
}

void Mpeg2Decoder::feed(const std::uint8_t* bytes, std::size_t count) { m_bytes.insert(m_bytes.end(), bytes, bytes + count); }

void Mpeg2Decoder::finish() { m_finished = true; }

std::shared_ptr<const VideoPicture> Mpeg2Decoder::next() {
    if (m_shown.empty()) decode_ready_units();
    if (m_shown.empty()) return nullptr;
    auto picture = std::move(m_shown.front());
    m_shown.pop_front();
    return picture;
}

// Takes the stream apart at its start codes (00 00 01 and a byte that says what follows) until there is a picture to show.
void Mpeg2Decoder::decode_ready_units() {
    std::size_t start = 0;
    while (m_shown.empty() && m_error.empty()) {
        std::size_t end = std::max(m_searched, start + 4);
        const std::uint8_t* found = nullptr;
        while (end + 3 <= m_bytes.size()) {
            found = static_cast<const std::uint8_t*>(std::memchr(m_bytes.data() + end + 2, 1, m_bytes.size() - end - 2));
            if (found == nullptr) break;
            if (found[-1] == 0 && found[-2] == 0) break;
            end = static_cast<std::size_t>(found - m_bytes.data()) - 1;
            found = nullptr;
        }
        if (found != nullptr) {
            end = static_cast<std::size_t>(found - m_bytes.data()) - 2;
        } else if (m_finished && m_bytes.size() > start) {
            end = m_bytes.size();
        } else {
            m_searched = m_bytes.size() > start + 6 ? m_bytes.size() - 2 : 0;
            break;
        }
        m_searched = 0;
        const std::size_t count = end - start;
        if (count >= 4 && m_bytes[start] == 0 && m_bytes[start + 1] == 0 && m_bytes[start + 2] == 1) {
            if (m_bytes.size() < end + kPadding) m_bytes.reserve(end + kPadding);
            // the unit with zeros behind it: what follows is another unit, whose start code ends every code, or the end
            if (end == m_bytes.size()) {
                m_bytes.insert(m_bytes.end(), kPadding, 0);
                unit(m_bytes.data() + start, count);
                m_bytes.resize(end);
            } else {
                if (end + kPadding > m_bytes.size()) {
                    std::vector<std::uint8_t> copy(m_bytes.begin() + static_cast<std::ptrdiff_t>(start), m_bytes.begin() + static_cast<std::ptrdiff_t>(end));
                    copy.resize(count + kPadding);
                    unit(copy.data(), count);
                } else {
                    unit(m_bytes.data() + start, count);
                }
            }
        }
        start = end;
    }
    m_searched -= std::min(m_searched, start);
    m_bytes.erase(m_bytes.begin(), m_bytes.begin() + static_cast<std::ptrdiff_t>(start));
    if (m_finished && m_bytes.empty()) {
        end_picture();
        if (m_held) m_shown.push_back(std::move(m_held));
        m_held = nullptr;
    }
}

void Mpeg2Decoder::unit(const std::uint8_t* bytes, std::size_t count) {
    const int code = bytes[3];
    Bits bits(bytes + 4, count - 4);
    if (code > kPictureStart && code <= kLastSlice) {
        if (m_in_picture && !m_skipped) slice(bits, code - 1);
        return;
    }
    if (code != kExtension) end_picture();
    switch (code) {
        case kSequenceHeader: sequence_header(bits); break;
        case kExtension: extension(bits); break;
        case kPictureStart: picture_header(bits); break;
        case kSequenceEnd:
            if (m_held) m_shown.push_back(std::move(m_held));
            m_held = nullptr;
            break;
        default: break;
    }
}

void Mpeg2Decoder::sequence_header(Bits& bits) {  // 6.2.2.1
    static const double rates[16] = {0, 24000.0 / 1001, 24, 25, 30000.0 / 1001, 30, 50, 60000.0 / 1001, 60};
    const int width = static_cast<int>(bits.take(12)), height = static_cast<int>(bits.take(12));
    bits.skip(4);
    const double rate = rates[bits.take(4)];
    bits.skip(18 + 1 + 10 + 1);
    std::copy(std::begin(kIntraMatrix), std::end(kIntraMatrix), m_intra_matrix.begin());
    m_other_matrix.fill(16);
    if (bits.take(1)) for (std::uint8_t place : kZigZag) m_intra_matrix[place] = static_cast<std::uint8_t>(bits.take(8));
    if (bits.take(1)) for (std::uint8_t place : kZigZag) m_other_matrix[place] = static_cast<std::uint8_t>(bits.take(8));
    if (width == 0 || height == 0 || width > kLargestSide || height > kLargestSide || rate == 0) return fail("a sequence without a size or a rate");
    if (width != m_width || height != m_height) {
        m_references[0] = m_references[1] = nullptr;
        m_width = width;
        m_height = height;
        m_columns = (width + 15) / 16;
        m_rows = (height + 31) / 32 * 2;  // whole macroblocks in each field
    }
    m_rate = rate;
}

void Mpeg2Decoder::extension(Bits& bits) {
    switch (bits.take(4)) {
        case kSequenceExtension:  // 6.2.2.3
            bits.skip(8 + 1);
            if (bits.take(2) != 1) fail("colours that are not 4:2:0");
            break;
        case kMatrixExtension:  // 6.2.3.2
            if (bits.take(1)) for (std::uint8_t place : kZigZag) m_intra_matrix[place] = static_cast<std::uint8_t>(bits.take(8));
            if (bits.take(1)) for (std::uint8_t place : kZigZag) m_other_matrix[place] = static_cast<std::uint8_t>(bits.take(8));
            break;
        case kPictureExtension:  // 6.2.3.1
            for (auto& direction : m_vector_range) for (int& range : direction) range = static_cast<int>(bits.take(4));
            m_dc_precision = static_cast<int>(bits.take(2));
            if (bits.take(2) != kFramePicture) return fail("a field picture");
            bits.skip(1);
            m_frame_only = bits.take(1) != 0;
            m_concealment = bits.take(1) != 0;
            m_other_scale = bits.take(1) != 0;
            m_other_table = bits.take(1) != 0;
            m_other_scan = bits.take(1) != 0;
            begin_picture();
            break;
        default: break;
    }
}

void Mpeg2Decoder::picture_header(Bits& bits) {  // 6.2.3
    bits.skip(10);
    m_kind = static_cast<int>(bits.take(3));
}

void Mpeg2Decoder::begin_picture() {
    if (m_width == 0) return fail("a picture before its size");
    if (m_kind < kIntra || m_kind > kBidirectional) return fail("a picture of an unknown kind");
    m_in_picture = true;
    // after a cut the first pictures can need one from before it: they are left out
    m_skipped = (m_kind == kPredicted && !m_references[1]) || (m_kind == kBidirectional && !m_references[0]);
    if (m_skipped) return;
    m_picture = std::make_shared<VideoPicture>();
    m_picture->width = m_width;
    m_picture->height = m_height;
    m_picture->stride = m_columns * 16;
    const std::size_t size = static_cast<std::size_t>(m_columns) * m_rows * 256;
    // a macroblock that is missing stays as it was
    if (m_references[1]) {
        m_picture->luma = m_references[1]->luma;
        m_picture->blue = m_references[1]->blue;
        m_picture->red = m_references[1]->red;
    } else {
        m_picture->luma.assign(size, 16);
        m_picture->blue.assign(size / 4, 128);
        m_picture->red.assign(size / 4, 128);
    }
}

void Mpeg2Decoder::end_picture() {
    if (!m_in_picture) return;
    m_in_picture = false;
    if (m_skipped) return;
    if (m_kind == kBidirectional) {
        m_shown.push_back(std::move(m_picture));
        return;
    }
    if (m_held) m_shown.push_back(std::move(m_held));
    m_held = m_picture;
    m_references[0] = std::move(m_references[1]);
    m_references[1] = std::move(m_picture);
}

void Mpeg2Decoder::slice(Bits& bits, int row) {  // 6.2.4
    if (row >= m_rows) return;
    Slice slice;
    slice.address = row * m_columns - 1;
    const int code = static_cast<int>(bits.take(5));
    slice.scale = m_other_scale ? kOtherScales[code] : code * 2;
    while (bits.take(1) != 0 && !bits.over()) bits.skip(8);
    std::fill(std::begin(slice.means), std::end(slice.means), 1 << (7 + m_dc_precision));
    // an error costs the rest of the slice
    while (bits.peek(23) != 0 && !bits.over() && macroblock(bits, slice)) {}
}

bool Mpeg2Decoder::macroblock(Bits& bits, Slice& slice) {  // 6.2.5
    int increment = 0;
    for (;;) {
        const int code = bits.code(kIncrementLookup);
        if (code < 0) return false;
        increment += code == kEscape ? 33 : code;
        if (code != kEscape) break;
    }
    const auto reset_vectors = [&] { std::memset(slice.predictions, 0, sizeof slice.predictions); };
    const auto reset_means = [&] { std::fill(std::begin(slice.means), std::end(slice.means), 1 << (7 + m_dc_precision)); };
    if (slice.address + increment >= m_columns * m_rows) return false;
    if (slice.started && increment > 1) {  // 7.6.6: the ones between are the prediction alone
        reset_means();
        Macroblock skipped;
        if (m_kind == kIntra) return false;
        if (m_kind == kPredicted) {
            reset_vectors();
            skipped.type = kForward;
        } else {
            skipped.type = slice.last.type & (kForward | kBackward);
            if (skipped.type == 0) return false;
            std::memcpy(skipped.vectors[0], slice.predictions[0], sizeof skipped.vectors[0]);
        }
        for (int between = 1; between < increment; ++between) {
            const int address = slice.address + between;
            predict(skipped, address % m_columns, address / m_columns);
        }
    }
    slice.address += increment;
    slice.started = true;
    const int column = slice.address % m_columns, row = slice.address / m_columns;

    Macroblock block;
    block.type = bits.code(m_kind == kIntra ? kIntraTypeLookup : m_kind == kPredicted ? kPredictedTypeLookup : kBidirectionalTypeLookup);
    if (block.type < 0) return false;
    const bool intra = (block.type & kIsIntra) != 0;
    if ((block.type & (kForward | kBackward)) != 0 && !m_frame_only) {
        const int motion = static_cast<int>(bits.take(2));
        if (motion != kFieldMotion && motion != kFrameMotion) {
            fail("a dual-prime prediction");
            return false;
        }
        block.by_field = motion == kFieldMotion;
    }
    const bool field_transform = !m_frame_only && (block.type & (kIsIntra | kHasPattern)) != 0 && bits.take(1) != 0;
    if (block.type & kHasScale) {
        const int code = static_cast<int>(bits.take(5));
        slice.scale = m_other_scale ? kOtherScales[code] : code * 2;
    }
    for (int direction = 0; direction < 2; ++direction) {
        const bool concealed = direction == 0 && intra && m_concealment;
        if ((block.type & (direction == 0 ? kForward : kBackward)) == 0 && !concealed) continue;
        if (block.by_field) {
            for (int field = 0; field < 2; ++field) {
                block.fields[field][direction] = static_cast<int>(bits.take(1));
                motion_vector(bits, direction, 2, slice.predictions[field][direction], block.vectors[field][direction]);
            }
        } else {
            motion_vector(bits, direction, 1, slice.predictions[0][direction], block.vectors[0][direction]);
            std::memcpy(slice.predictions[1][direction], slice.predictions[0][direction], sizeof slice.predictions[0][direction]);
        }
    }
    if (intra && m_concealment) bits.skip(1);
    int pattern = 0;
    if (block.type & kHasPattern) {
        pattern = bits.code(kPatternLookup);
        if (pattern < 0) return false;
    }
    if (intra) {
        if (!m_concealment) reset_vectors();
        pattern = 63;
    } else {
        reset_means();
        if (m_kind == kPredicted && (block.type & kForward) == 0) {
            reset_vectors();
            block.type |= kForward;
        }
        predict(block, column, row);
    }
    for (int index = 0; index < 6; ++index) {
        if ((pattern & (32 >> index)) == 0) continue;
        std::int32_t coefficients[64] = {};
        if (!(intra ? intra_block(bits, slice, index < 4 ? 0 : index - 3, coefficients) : other_block(bits, slice.scale, coefficients))) return false;
        put_block(coefficients, index, column, row, field_transform, !intra);
    }
    slice.last = block;
    return !bits.over();
}

void Mpeg2Decoder::motion_vector(Bits& bits, int direction, int vertical_scale, int (&prediction)[2], int (&vector)[2]) {  // 7.6.3.1
    for (int axis = 0; axis < 2; ++axis) {
        const int extra_bits = std::max(m_vector_range[direction][axis] - 1, 0);
        const int range = 16 << extra_bits, scale = axis == 1 ? vertical_scale : 1;
        int change = std::max(bits.code(kMotionLookup), 0);
        if (change != 0) {
            const bool negative = bits.take(1) != 0;
            if (extra_bits != 0) change = ((change - 1) << extra_bits) + static_cast<int>(bits.take(extra_bits)) + 1;
            if (negative) change = -change;
        }
        int value = (scale == 2 ? prediction[axis] >> 1 : prediction[axis]) + change;
        if (value < -range) value += 2 * range;
        if (value >= range) value -= 2 * range;
        vector[axis] = value;
        prediction[axis] = value * scale;
    }
}

void Mpeg2Decoder::predict(const Macroblock& block, int column, int row) {
    bool average = false;
    for (int direction = 0; direction < 2; ++direction) {
        if ((block.type & (direction == 0 ? kForward : kBackward)) == 0) continue;
        const VideoPicture& reference = *m_references[m_kind == kPredicted ? 1 : direction];
        if (block.by_field) {
            for (int field = 0; field < 2; ++field) predict_area(reference, block.vectors[field][direction], column, row, block.fields[field][direction], field, average);
        } else {
            predict_area(reference, block.vectors[0][direction], column, row, -1, -1, average);
        }
        average = true;
    }
}

// One macroblock's prediction from a frame (the fields are -1), or the lines of one field of it from a field.
void Mpeg2Decoder::predict_area(const VideoPicture& reference, const int (&vector)[2], int column, int row, int from_field, int to_field, bool average) {
    const bool by_field = to_field >= 0;
    const int lines = by_field ? 2 : 1;  // from one line of the field to the next
    const auto area = [&](auto width, const std::vector<std::uint8_t>& from, std::vector<std::uint8_t>& to, int across, int down) {
        constexpr int kWidth = decltype(width)::value;
        const int stride = m_columns * kWidth, rows = kWidth / lines, height = m_rows * kWidth / lines;
        const int line_stride = stride * lines;
        const bool half_across = (across & 1) != 0, half_down = (down & 1) != 0;
        const int left = std::clamp(column * kWidth + (across >> 1), 0, stride - kWidth - half_across);
        const int top = std::clamp(row * kWidth / lines + (down >> 1), 0, height - rows - half_down);
        copy_area<kWidth>(from.data() + (by_field ? from_field * stride : 0) + top * line_stride + left,
                          to.data() + (by_field ? to_field * stride : 0) + row * kWidth / lines * line_stride + column * kWidth, line_stride, rows, half_across,
                          half_down, average);
    };
    area(std::integral_constant<int, 16>{}, reference.luma, m_picture->luma, vector[0], vector[1]);
    area(std::integral_constant<int, 8>{}, reference.blue, m_picture->blue, vector[0] / 2, vector[1] / 2);
    area(std::integral_constant<int, 8>{}, reference.red, m_picture->red, vector[0] / 2, vector[1] / 2);
}

namespace {

// The next coefficient (7.2.2): false at the end of the block. `level` is 0 when the code is none.
template <typename BitReader>
bool next_coefficient(BitReader& bits, int table, int& run, int& level) {
    const std::uint32_t ahead = bits.peek(24);
    auto entry = kShortLookups[table].entries[ahead >> (24 - kShortBits)];
    if (entry.length == 0) entry = kCoefficientLookups[table].entries[ahead >> 8];
    if (entry.value == kEndOfBlock) {
        bits.skip(entry.length);
        return false;
    }
    if (entry.value == kEscapedCoefficient) {
        run = static_cast<int>(ahead >> 12) & 63;
        level = static_cast<int>(ahead & 0xFFF);
        if (level >= 2048) level -= 4096;
        bits.skip(24);
        return true;
    }
    run = entry.value >> 6;
    level = entry.value & 63;
    if (entry.length != 0 && (ahead >> (23 - entry.length)) & 1) level = -level;
    bits.skip(entry.length + 1);
    return true;
}

int saturate(int value) { return std::clamp(value, -2048, 2047); }

}  // namespace

bool Mpeg2Decoder::intra_block(Bits& bits, Slice& slice, int component, std::int32_t (&block)[64]) {  // 7.2.1, 7.4
    const int size = component == 0 ? bits.code(kLumaSizeLookup) : bits.code(kColourSizeLookup);
    if (size < 0) return false;
    if (size != 0) {
        const int change = static_cast<int>(bits.take(size));
        slice.means[component] += change >= 1 << (size - 1) ? change : change - (1 << size) + 1;
    }
    block[0] = saturate(slice.means[component] * (8 >> m_dc_precision));
    int sum = block[0];
    const std::uint8_t* scan = m_other_scan ? kAlternateScan : kZigZag;
    int run = 0, level = 0;
    for (int place = 1; next_coefficient(bits, m_other_table, run, level); ++place) {
        place += run;
        if (level == 0 || place > 63) return false;
        const int position = scan[place];
        sum += block[position] = saturate(level * slice.scale * m_intra_matrix[position] / 16);
    }
    if ((sum & 1) == 0) block[63] ^= 1;  // 7.4.4
    return true;
}

bool Mpeg2Decoder::other_block(Bits& bits, int scale, std::int32_t (&block)[64]) {
    const std::uint8_t* scan = m_other_scan ? kAlternateScan : kZigZag;
    int sum = 0, run = 0, level = 0, place = 0;
    const auto put = [&] {
        const int position = scan[place];
        sum += block[position] = saturate((2 * level + (level > 0 ? 1 : -1)) * scale * m_other_matrix[position] / 32);
    };
    // the first one cannot be the end, so a lone 1 is its shortest code
    if (bits.peek(1) == 1) {
        level = (bits.take(2) & 1) != 0 ? -1 : 1;
        put();
        place = 1;
    }
    for (; next_coefficient(bits, 0, run, level); ++place) {
        place += run;
        if (level == 0 || place > 63) return false;
        put();
    }
    if ((sum & 1) == 0) block[63] ^= 1;
    return true;
}

void Mpeg2Decoder::put_block(std::int32_t (&block)[64], int index, int column, int row, bool field_transform, bool add) {
    inverse_transform(block);
    const bool luma = index < 4;
    std::vector<std::uint8_t>& plane = luma ? m_picture->luma : index == 4 ? m_picture->blue : m_picture->red;
    const int side = luma ? 16 : 8, stride = m_columns * side;
    std::uint8_t* to = plane.data() + static_cast<std::ptrdiff_t>(row) * side * stride + column * side;
    int step = stride;
    if (luma) {
        to += (index & 1) * 8 + (index >> 1) * (field_transform ? stride : 8 * stride);
        if (field_transform) step = 2 * stride;
    }
    for (int line = 0; line < 8; ++line, to += step) {
        const std::int32_t* values = block + line * 8;
        if (add) {
            for (int place = 0; place < 8; ++place) to[place] = clamp_byte(to[place] + values[place]);
        } else {
            for (int place = 0; place < 8; ++place) to[place] = clamp_byte(values[place]);
        }
    }
}

}  // namespace sly2::host
