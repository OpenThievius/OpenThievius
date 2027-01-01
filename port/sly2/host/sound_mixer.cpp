// SPDX-License-Identifier: AGPL-3.0-or-later
// The mixer of the host's sound module: see sound_mixer.h. pan_gains is adapted from sly1-nx, port/audio/audio.cpp at
// 3e882f249ab5e4684f98a7e5284eb64674210f03 (AGPL-3.0-or-later). The bank sounds are in sound_blocks.cpp.

#include "sound_mixer.h"

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdlib>
#include <cstring>

namespace sly2::host {
namespace {

enum Command {
    kInit = 0,
    kBankLoad = 0x03,
    kBankUnload = 0x06,
    kSetMasterVolume = 0x09,
    kPauseSound = 0x13,
    kContinueSound = 0x14,
    kStopSound = 0x15,
    kPauseGroup = 0x16,
    kContinueGroup = 0x17,
    kStopAll = 0x18,
    kIsStillPlaying = 0x19,
    kDoesSoundLoop = 0x1A,
    kCloseMovie = 0x3C,
    kResetMovie = 0x3D,
    kSetSoundParameters = 0x21,
    kFadeSound = 0x22,
    kExtension = 0x4C,
    kPlaySound = 0x5C,
    kExtensionWithData = 0x68,
};

enum Extension {
    kStreamStart = 1,
    kStreamStop = 2,
    kStreamPause = 3,
    kStreamContinue = 4,
    kStreamParameters = 5,
    kStreamSlot = 6,
    kStreamIsReady = 7,
    kStreamIsPlaying = 8,
    kStreamsStopAll = 10,
};

// which values a command that sets parameters carries
constexpr int kHasVolume = 1, kHasPan = 4, kHasPitch = 8;
// the same for a sound's start (SNDPLAY::grf)
constexpr int kStartHasVolume = 4, kStartHasPan = 8, kStartHasPitch = 0x10, kStartHasBend = 0x20, kStartHasRegisters = 0x40;
// what command 0x21 sets: the flag 2 sets a pan at once, 4 moves to it
constexpr int kSetsVolume = 1, kSetsPan = 2 | 4, kSetsPitch = 8, kSetsBend = 16;
constexpr int kStreamLoops = 4;             // the start flag of the emitters the game never asks about
constexpr int kEverything = 0x10;           // the volume group over all the others
constexpr float kFullVolume = 1024.0f;
constexpr int kSectorBytes = 2048;
constexpr int kVoiceHeaderBytes = 0x30;
constexpr int kInterleave = 0x1000;
constexpr int kBlockSamples = kInterleave / kFrameBytes * kFrameSamples;
constexpr int kChunkFrames = 480;           // 10 ms, what the thread renders at a time
constexpr int kMaximumChannels = 32;
// The amplitude of a stream at full volume, measured in recordings of the console (docs/port/SLY2_PROGRESS.md).
constexpr float kStreamGain = 0.5f;
constexpr float kMovieGain = 0.5f;          // measured the same way, with the publisher's movie
constexpr int kMovieGroup = 2;              // the volume group that the movie player sets for its movies

std::uint32_t read_big_endian(const std::uint8_t* bytes) {
    return static_cast<std::uint32_t>(bytes[0]) << 24 | static_cast<std::uint32_t>(bytes[1]) << 16 | static_cast<std::uint32_t>(bytes[2]) << 8 | bytes[3];
}

// The left and right gains of an angle in degrees: 0 ahead, 90 to the right, 270 to the left.
void pan_gains(float degrees, float& left, float& right) {
    const float side = std::sin(degrees * 3.14159265f / 180.0f);
    left = std::sqrt(0.5f * (1.0f - side));
    right = std::sqrt(0.5f * (1.0f + side));
}

// The amplitude of a volume, the product of all that apply: the sound processor's program squares it. Measured: a stream's slot at 0.8 is heard at 0.65,
// and sounds of the bank whose record and tone give 0.82, 0.68 and 0.55 at 0.67, 0.46 and 0.30.
float amplitude(float volume) { return volume * volume; }

float semitones(float count) { return std::pow(2.0f, count / 12.0f); }

}  // namespace

struct SoundStream {
    struct Channel {
        float volume = 1.0f, pan = 0.0f;
        int slot = 0;
        Decoder decoder;
        std::vector<std::int16_t> samples = std::vector<std::int16_t>(kBlockSamples);
        Interpolator interpolator;
        float left = 0.0f, right = 0.0f;     // the gains the last frame had
    };
    std::uint32_t sector = 0, channel_bytes = 0, rate = 0;
    std::uint32_t first_byte = kSectorBytes;  // where the samples start, from the first sector
    std::vector<Channel> channels;
    float slot_volumes[6] = {1, 1, 1, 1, 1, 1}, slot_pans[6] = {};
    float volume = 1.0f, pan = 0.0f, pitch = 1.0f;
    int group = 0;
    bool loops = false, paused = false, over = false, heard = false;
    std::uint32_t block = 0;                 // the next block of every channel
    int sample = kBlockSamples, samples_in_block = kBlockSamples;
    double phase = 1.0;

    bool open(const SoundMixer::ReadSectors& read_sectors, std::uint32_t first_sector) {
        std::uint8_t head[kSectorBytes];
        if (!read_sectors(first_sector, 1, head)) {
            return false;
        }
        sector = first_sector;
        if (std::memcmp(head, "VAGp", 4) == 0) {
            return open_voice(head);
        }
        if (std::memcmp(head, " KPV", 4) != 0) {
            return false;
        }
        channel_bytes = read_number<std::uint32_t>(head + 4);
        rate = read_number<std::uint32_t>(head + 16);
        const auto count = read_number<std::uint32_t>(head + 20);
        if (read_number<std::uint32_t>(head + 8) != kSectorBytes || read_number<std::uint32_t>(head + 12) != 2 * kInterleave || count == 0 ||
            count > kMaximumChannels || rate < 4000 || rate > 96000 || channel_bytes < kFrameBytes) {
            return false;
        }
        channels.resize(count);
        for (std::uint32_t index = 0; index < count; ++index) {
            const std::uint8_t* entry = head + 24 + index * 4;
            channels[index].volume = static_cast<float>(entry[0]) / 127.0f;
            channels[index].slot = std::min<int>(entry[1], 5);
            channels[index].pan = static_cast<float>(read_number<std::int16_t>(entry + 2));
        }
        return true;
    }

    // a line of speech: one channel, whose frames follow a short header at once
    bool open_voice(const std::uint8_t* head) {
        channel_bytes = read_big_endian(head + 12);
        rate = read_big_endian(head + 16);
        if (rate < 4000 || rate > 96000 || channel_bytes < kFrameBytes) {
            return false;
        }
        first_byte = kVoiceHeaderBytes;
        channels.resize(1);
        return true;
    }

    bool next_block(const SoundMixer::ReadSectors& read_sectors) {
        if (block * static_cast<std::uint64_t>(kInterleave) >= channel_bytes) {
            if (!loops) {
                return false;
            }
            block = 0;
            for (Channel& channel : channels) {
                channel.decoder = Decoder();
            }
        }
        const std::uint32_t block_bytes = static_cast<std::uint32_t>(channels.size()) * kInterleave;
        const std::uint32_t position = first_byte + block * block_bytes;
        const std::uint32_t skipped = position % kSectorBytes;
        const std::uint32_t sectors = (skipped + block_bytes + kSectorBytes - 1) / kSectorBytes;
        std::vector<std::uint8_t> bytes(static_cast<std::size_t>(sectors) * kSectorBytes);
        if (!read_sectors(sector + position / kSectorBytes, sectors, bytes.data())) {
            return false;
        }
        const std::uint32_t frames = std::min<std::uint32_t>(kInterleave, channel_bytes - block * kInterleave) / kFrameBytes;
        for (std::size_t index = 0; index < channels.size(); ++index) {
            for (std::uint32_t frame = 0; frame < frames; ++frame) {
                channels[index].decoder.frame(&bytes[skipped + index * kInterleave + frame * kFrameBytes], &channels[index].samples[frame * kFrameSamples]);
            }
        }
        samples_in_block = static_cast<int>(frames) * kFrameSamples;
        sample = 0;
        ++block;
        return samples_in_block > 0;
    }

    void mix(const SoundMixer::ReadSectors& read_sectors, float* sum, int frames, float master) {
        if (paused || over) {
            return;
        }
        struct Gain { float left, right, left_step, right_step; };
        std::vector<Gain> gains(channels.size());
        for (std::size_t index = 0; index < channels.size(); ++index) {
            Channel& channel = channels[index];
            float left, right;
            pan_gains(channel.pan + pan + slot_pans[channel.slot], left, right);
            const float level = kStreamGain * amplitude(master * volume * channel.volume * slot_volumes[channel.slot]);
            if (!heard) {
                channel.left = level * left;
                channel.right = level * right;
            }
            gains[index] = {channel.left, channel.right, (level * left - channel.left) / static_cast<float>(frames),
                            (level * right - channel.right) / static_cast<float>(frames)};
            channel.left = level * left;
            channel.right = level * right;
        }
        heard = true;
        const double step = register_pitch(static_cast<double>(rate) * pitch);
        for (int frame = 0; frame < frames; ++frame) {
            for (; phase >= 1.0; phase -= 1.0) {
                if (sample >= samples_in_block && !next_block(read_sectors)) {
                    over = true;
                    return;
                }
                for (Channel& channel : channels) {
                    channel.interpolator.push(channel.samples[sample]);
                }
                ++sample;
            }
            for (std::size_t index = 0; index < channels.size(); ++index) {
                const Channel& channel = channels[index];
                const float value = channel.interpolator.at(phase);
                sum[frame * 2] += value * (gains[index].left += gains[index].left_step);
                sum[frame * 2 + 1] += value * (gains[index].right += gains[index].right_step);
            }
            phase += step;
        }
    }
};

SoundMixer::SoundMixer(ReadSectors read_sectors) : m_read_sectors(std::move(read_sectors)) {}
SoundMixer::~SoundMixer() { stop(); }

float SoundMixer::group_volume(int group) const {
    float volume = 1.0f;
    for (int each : {group, kEverything}) {
        const auto found = m_group_volumes.find(each);
        volume *= found != m_group_volumes.end() ? found->second : 1.0f;
    }
    return volume;
}

int SoundMixer::command(int command, const void* payload, int size) {
    std::int32_t words[16] = {};
    const int count = payload != nullptr ? std::min<int>(size / 4, 16) : 0;
    if (count > 0) std::memcpy(words, payload, static_cast<std::size_t>(count) * 4);
    std::lock_guard<std::mutex> lock(m_mutex);
    switch (command) {
        case kInit:
            m_streams.clear();
            m_blocks.clear();
            m_banks.clear();
            m_group_volumes.clear();
            m_movie = {};
            return 0;
        case kCloseMovie:
        case kResetMovie: m_movie = {}; return 0;
        case kBankLoad: {
            auto bank = std::make_shared<SoundBank>();
            if (!bank->load(m_read_sectors, static_cast<std::uint32_t>(words[0]))) {
                return 0;
            }
            m_banks[m_next_bank] = bank;
            return m_next_bank++;
        }
        case kBankUnload: {
            const auto found = m_banks.find(words[0]);
            if (found != m_banks.end()) {
                m_blocks.unload(found->second.get());
                m_banks.erase(found);
            }
            return 0;
        }
        case kSetMasterVolume: m_group_volumes[words[0]] = static_cast<float>(words[1]) / kFullVolume; return 0;
        case kPauseSound:
        case kContinueSound: m_blocks.pause(words[0], command == kPauseSound); return 0;
        case kStopSound: m_blocks.stop(words[0]); return 0;
        case kPauseGroup:
        case kContinueGroup: m_blocks.pause_groups(words[0], command == kPauseGroup); return 0;  // a mask of the groups
        case kStopAll:  // streams and bank sounds alike
            m_streams.clear();
            m_blocks.stop_all();
            return 0;
        case kIsStillPlaying: return m_blocks.playing(words[0]) ? words[0] : 0;
        case kDoesSoundLoop: {
            const auto found = m_banks.find(words[0]);
            const std::uint8_t* record = found != m_banks.end() ? found->second->sound(words[1]) : nullptr;
            return record != nullptr ? record[6] & 1 : 0;
        }
        case kSetSoundParameters:
            m_blocks.set_volume_and_pan(words[0], (words[1] & kSetsVolume) != 0, words[2], (words[1] & kSetsPan) != 0, words[3]);
            if (words[1] & kSetsPitch) m_blocks.set_pitch(words[0], words[4]);
            if (words[1] & kSetsBend) m_blocks.set_bend(words[0], words[5]);
            return 0;
        case kFadeSound: m_blocks.fade(words[0], words[1], words[2]); return 0;  // to a volume in some ticks
        case kPlaySound: return start_voice(words, count);
        case kExtension: return extension(words[1], words + 2, count - 2);
        case kExtensionWithData: return words[1] == kStreamStart ? start_stream(words + 3, count - 3) : 0;
        default: return 0;
    }
}

int SoundMixer::extension(int subcommand, const std::int32_t* words, int count) {
    if (subcommand == kStreamsStopAll) {
        m_streams.clear();
        return 0;
    }
    const auto found = count > 0 ? m_streams.find(words[0]) : m_streams.end();
    if (found == m_streams.end()) {
        return 0;
    }
    SoundStream& stream = *found->second;
    switch (subcommand) {
        case kStreamStop: m_streams.erase(found); return 0;
        case kStreamPause: stream.paused = true; return 0;
        case kStreamContinue: stream.paused = false; return 0;
        case kStreamParameters:
            if (words[1] & kHasVolume) stream.volume = static_cast<float>(words[2]) / kFullVolume;
            if (words[1] & kHasPan) stream.pan = static_cast<float>(words[3]);
            if (words[1] & kHasPitch) stream.pitch = semitones(static_cast<float>(words[4]));
            return 0;
        case kStreamSlot:
            if (words[1] >= 0 && words[1] < 6) {
                stream.slot_volumes[words[1]] = static_cast<float>(words[2]) / kFullVolume;
                stream.slot_pans[words[1]] = static_cast<float>(words[3]);
            }
            return 0;
        case kStreamIsReady: return 1;
        case kStreamIsPlaying:
            if (stream.over) {
                m_streams.erase(found);
                return 0;
            }
            return words[0];
        default: return 0;
    }
}

int SoundMixer::start_stream(const std::int32_t* words, int count) {
    if (count < 5) {
        return 0;
    }
    auto stream = std::make_unique<SoundStream>();
    if (!stream->open(m_read_sectors, static_cast<std::uint32_t>(words[0]))) {
        return 0;
    }
    stream->volume = static_cast<float>(words[1]) / kFullVolume;
    stream->pan = static_cast<float>(words[2]);
    stream->group = words[3];
    stream->loops = (words[4] & kStreamLoops) != 0;
    stream->paused = (words[4] & 1) != 0;  // the game lets it go once it has been told that the stream is ready
    m_streams[m_next_sound] = std::move(stream);
    return m_next_sound++;
}

int SoundMixer::start_voice(const std::int32_t* words, int count) {
    if (count < 11) {
        return 0;
    }
    const auto bank = m_banks.find(words[0]);
    if (bank == m_banks.end()) {
        return 0;
    }
    const int flags = words[10];
    SoundStart start;
    if (flags & kStartHasVolume) start.volume = words[2];
    if (flags & kStartHasPan) start.pan = words[3];
    if (flags & kStartHasPitch) start.pitch = static_cast<std::int16_t>(words[8] & 0xFFFF);
    if (flags & kStartHasBend) start.bend = static_cast<std::int16_t>(words[8] >> 16);
    if (flags & kStartHasRegisters) std::memcpy(start.registers, &words[9], sizeof start.registers);
    if (!m_blocks.play(bank->second, static_cast<std::int16_t>(words[4] & 0xFFFF), m_next_sound, start)) {
        return 0;
    }
    return m_next_sound++;
}

void SoundMixer::render(std::int16_t* samples, int frames) {
    std::lock_guard<std::mutex> lock(m_mutex);
    m_sum.assign(static_cast<std::size_t>(frames) * 2, 0.0f);
    for (auto& entry : m_streams) {
        entry.second->mix(m_read_sectors, m_sum.data(), frames, group_volume(entry.second->group));
    }
    mix_movie(frames);
    m_blocks.render(m_sum.data(), frames, [this](int group) { return amplitude(group_volume(group)); });
    for (std::size_t index = 0; index < m_sum.size(); ++index) {
        samples[index] = static_cast<std::int16_t>(std::clamp(m_sum[index], -32768.0f, 32767.0f));
    }
}

void SoundMixer::mix_movie(int frames) {
    MovieSound& movie = m_movie;
    if (!movie.started || movie.rate == 0) {
        return;
    }
    const float level = kMovieGain * amplitude(group_volume(kMovieGroup));
    const double step = register_pitch(movie.rate);
    for (int frame = 0; frame < frames; ++frame) {
        for (; movie.phase >= 1.0; movie.phase -= 1.0) {
            const bool missing = movie.place + 2 > movie.samples.size();
            if (missing && !movie.finished) {
                return;
            }
            movie.left.push(missing ? 0.0f : movie.samples[movie.place]);
            movie.right.push(missing ? 0.0f : movie.samples[movie.place + 1]);
            movie.place += missing ? 0 : 2;
            ++movie.played;
        }
        m_sum[static_cast<std::size_t>(frame) * 2] += level * movie.left.at(movie.phase);
        m_sum[static_cast<std::size_t>(frame) * 2 + 1] += level * movie.right.at(movie.phase);
        movie.phase += step;
    }
}

void SoundMixer::add_movie_sound(int rate, const std::vector<std::int16_t>& samples) {
    std::lock_guard<std::mutex> lock(m_mutex);
    m_movie.rate = rate;
    m_movie.samples.erase(m_movie.samples.begin(), m_movie.samples.begin() + static_cast<std::ptrdiff_t>(m_movie.place));
    m_movie.place = 0;
    m_movie.samples.insert(m_movie.samples.end(), samples.begin(), samples.end());
}

void SoundMixer::start_movie_sound() {
    std::lock_guard<std::mutex> lock(m_mutex);
    m_movie.started = true;
}

void SoundMixer::finish_movie_sound() {
    std::lock_guard<std::mutex> lock(m_mutex);
    m_movie.finished = true;
}

double SoundMixer::movie_seconds_waiting() {
    std::lock_guard<std::mutex> lock(m_mutex);
    return m_movie.rate != 0 ? static_cast<double>((m_movie.samples.size() - m_movie.place) / 2) / m_movie.rate : 0.0;
}

double SoundMixer::movie_seconds_played() {
    std::lock_guard<std::mutex> lock(m_mutex);
    return m_movie.rate != 0 ? static_cast<double>(m_movie.played) / m_movie.rate : 0.0;
}

bool SoundMixer::start(const char* wave_path, Sink sink) {
    stop();
    m_sink = std::move(sink);
    if (wave_path != nullptr) {
        m_wave = std::fopen(wave_path, "wb");
        if (m_wave == nullptr) {
            return false;
        }
        m_wave_bytes = 0;
        write_wave(nullptr, 0);
    }
    m_stop = false;
    m_thread = std::thread([this] { run(); });
    return true;
}

void SoundMixer::stop() {
    m_stop = true;
    if (m_thread.joinable()) {
        m_thread.join();
    }
    if (m_wave != nullptr) {
        std::fclose(m_wave);
        m_wave = nullptr;
    }
}

void SoundMixer::run() {
    auto due = std::chrono::steady_clock::now();
    std::int16_t samples[kChunkFrames * 2];
    while (!m_stop) {
        render(samples, kChunkFrames);
        if (m_sink) {
            m_sink(samples, kChunkFrames);
        }
        if (m_wave != nullptr) {
            write_wave(samples, kChunkFrames);
        }
        due += std::chrono::microseconds(1000000LL * kChunkFrames / kRate);
        std::this_thread::sleep_until(due);
    }
}

// Appends the samples and brings the header's sizes up to date.
void SoundMixer::write_wave(const std::int16_t* samples, int frames) {
    m_wave_bytes += static_cast<std::uint32_t>(frames) * 4;
    struct {
        char riff[4] = {'R', 'I', 'F', 'F'};
        std::uint32_t riff_bytes;
        char kind[8] = {'W', 'A', 'V', 'E', 'f', 'm', 't', ' '};
        std::uint32_t format_bytes = 16;
        std::uint16_t format = 1, channels = 2;
        std::uint32_t rate = kRate, bytes_per_second = kRate * 4;
        std::uint16_t frame_bytes = 4, sample_bits = 16;
        char data[4] = {'d', 'a', 't', 'a'};
        std::uint32_t data_bytes;
    } header;
    header.riff_bytes = 36 + m_wave_bytes;
    header.data_bytes = m_wave_bytes;
    if (frames > 0) {
        std::fseek(m_wave, 0, SEEK_END);
        std::fwrite(samples, 4, static_cast<std::size_t>(frames), m_wave);
    }
    std::fseek(m_wave, 0, SEEK_SET);
    std::fwrite(&header, sizeof header, 1, m_wave);
    std::fflush(m_wave);
}

}  // namespace sly2::host
