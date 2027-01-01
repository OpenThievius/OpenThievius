// SPDX-License-Identifier: AGPL-3.0-or-later
// The sound module's playing half: takes the commands of the game's sound library (sound_services.h) and mixes the streams and the bank sounds they
// name, read from the player's disc, to 48 kHz stereo. The formats below were checked on Sly 2's disc and against the game's code.
//
// A stream (command 0x68, sub-command 1, of the driver extension 0x524B5553) starts at a sector with a 0x800-byte header: the four characters " KPV",
// a channel's bytes, the header's size, twice the interleave, the rate, the number of channels, and four bytes for each channel: its volume of 127, its
// slot and its pan in degrees. The channels follow in turn, 0x1000 bytes each. The game sets a volume and a pan for each slot (sub-command 6): its three
// music mixes are the slots 0 to 2 of one stream. A line of speech is a stream of another form: the characters "VAGp", then, the high byte first, the
// bytes of its samples (at 0x0C) and its rate (at 0x10), and one channel from 0x30 on without gaps.
//
// A bank (command 3) and its sounds: see sound_blocks.h.
//
// The sound of a movie comes decoded, from the movie player (movie_services.cpp), and starts when its first picture shows. The game's commands 0x3C and
// 0x3D end it.
#ifndef SLY2_HOST_SOUND_MIXER_H
#define SLY2_HOST_SOUND_MIXER_H

#include <atomic>
#include <cstdint>
#include <cstdio>
#include <functional>
#include <map>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

#include "sound_blocks.h"

namespace sly2::host {

struct SoundStream;

class SoundMixer {
public:
    static constexpr int kRate = 48000;
    using ReadSectors = std::function<bool(std::uint32_t first, std::uint32_t count, void* buffer)>;
    using Sink = std::function<void(const std::int16_t* samples, int frames)>;  // interleaved left, right

    explicit SoundMixer(ReadSectors read_sectors);
    ~SoundMixer();

    // One command of the sound library; its result, 0 for those that have none.
    int command(int command, const void* payload, int size);

    // The next `frames` frames.
    void render(std::int16_t* samples, int frames);

    // A movie's sound: left and right in turn, at the movie's rate. It waits for start_movie_sound; what is missing later holds the clock of the movie
    // (movie_seconds_played), until finish_movie_sound says that there is no more.
    void add_movie_sound(int rate, const std::vector<std::int16_t>& samples);
    void start_movie_sound();
    void finish_movie_sound();
    double movie_seconds_waiting();
    double movie_seconds_played();

    // Render in real time on a thread of its own, to `sink` (may be empty) and to a 16-bit WAV file (may be null) whose header is kept current, so that
    // the file is whole when the program dies. False when the file cannot be written.
    bool start(const char* wave_path, Sink sink);
    void stop();

private:
    struct MovieSound {
        int rate = 0;
        bool started = false, finished = false;
        std::vector<std::int16_t> samples;
        std::size_t place = 0;      // of the next sample of `samples`
        std::uint64_t played = 0;
        double phase = 1.0;
        Interpolator left, right;
    };

    int extension(int subcommand, const std::int32_t* words, int count);
    int start_stream(const std::int32_t* words, int count);
    int start_voice(const std::int32_t* words, int count);
    float group_volume(int group) const;
    void mix_movie(int frames);
    void run();
    void write_wave(const std::int16_t* samples, int frames);

    ReadSectors m_read_sectors;
    std::mutex m_mutex;
    std::map<int, std::shared_ptr<SoundBank>> m_banks;
    std::map<int, std::unique_ptr<SoundStream>> m_streams;
    BlockSounds m_blocks;
    MovieSound m_movie;
    std::map<int, float> m_group_volumes;
    int m_next_bank = 1;
    int m_next_sound = 1;
    std::vector<float> m_sum;

    std::thread m_thread;
    std::atomic<bool> m_stop{false};
    Sink m_sink;
    std::FILE* m_wave = nullptr;
    std::uint32_t m_wave_bytes = 0;
};

}  // namespace sly2::host
#endif
