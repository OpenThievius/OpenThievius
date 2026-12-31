// SPDX-License-Identifier: AGPL-3.0-or-later
// The bank sounds of the host's sound module: what each step of a sound does, its tones, volumes, pans and pitches. Written from the specification of
// snd989's version 3.1.3, the sound driver of Sly 2 (THIRD_PARTY_NOTICES.md).
//
// A bank holds an "SBlk" block and its samples. The block has 12-byte sounds (volume of 127, volume group, pan, number of steps, limit, flags, first
// step), 8-byte steps (a kind in the top byte and its argument, then the wait before it in 240ths of a second) and the steps' data: 24-byte tones,
// 16-byte oscillators and 32-byte records that name another sound.
#ifndef SLY2_HOST_SOUND_BLOCKS_H
#define SLY2_HOST_SOUND_BLOCKS_H

#include <cstdint>
#include <functional>
#include <map>
#include <memory>
#include <vector>

#include "sound_chip.h"

namespace sly2::host {

struct SoundBank {
    std::vector<std::uint8_t> block, samples;
    std::uint32_t sounds = 0, steps = 0;                      // how many
    std::uint32_t sounds_at = 0, steps_at = 0, data_at = 0;   // where, in the block
    std::map<std::uint32_t, int> choices;                     // for each step that chooses: the choice it made last, or makes next

    using ReadSectors = std::function<bool(std::uint32_t first, std::uint32_t count, void* buffer)>;
    bool load(const ReadSectors& read_sectors, std::uint32_t sector);
    const std::uint8_t* sound(int index) const;
    const std::uint8_t* data(std::uint32_t offset, std::uint32_t bytes) const;
};

// What a start gives: a volume of 1024 for the bank's, a pan in degrees (-1: the bank's), a pitch in 128ths of a semitone and a bend of 32767.
struct SoundStart {
    int volume = 1024, pan = -1, pitch = 0, bend = 0;
    std::int8_t registers[4] = {};
};

class BlockSounds {
public:
    static constexpr int kFramesPerTick = kOutputRate / 240;

    BlockSounds();
    ~BlockSounds();

    // False when no sound comes of it.
    bool play(const std::shared_ptr<SoundBank>& bank, int index, int handle, const SoundStart& start);
    bool playing(int handle) const;
    void stop(int handle);
    void pause(int handle, bool paused);
    void pause_groups(int mask, bool paused);
    void set_volume_and_pan(int handle, bool has_volume, int volume, bool has_pan, int pan);
    void set_pitch(int handle, int pitch);
    void set_bend(int handle, int bend);
    void fade(int handle, int volume, int ticks);  // a negative volume is silence and then the end
    void unload(const SoundBank* bank);
    void stop_all();  // silence at once: no release part runs
    void clear();

    // Adds the next `frames` frames to `sum` (interleaved left, right). `group_gain` is the amplitude that a volume group gives.
    void render(float* sum, int frames, const std::function<float(int)>& group_gain);

private:
    struct Note;
    struct Oscillator;
    struct Sound;
    using Sounds = std::vector<std::unique_ptr<Sound>>;

    Sound* find(int handle) const;
    std::unique_ptr<Sound> make(const std::shared_ptr<SoundBank>& bank, int index) const;
    bool admit(const Sound& sound);
    void begin(Sound& sound);
    void tick();
    void advance(Sound& sound);
    void run_due(Sound& sound);
    void run_step(Sound& sound);
    bool execute(Sound& sound, std::uint32_t kind, std::uint32_t argument, int& extra);
    void play_tone(Sound& sound, const std::uint8_t* tone);
    void play_child(Sound& sound, const std::uint8_t* record);
    void start_oscillator(Sound& sound, const std::uint8_t* record);
    void oscillate(Sound& sound);
    void evaluate(Sound& sound, Oscillator& oscillator, bool refresh);
    void update_pitch(Sound& sound);
    void stop_sound(Sound& sound);
    void silence(Sound& sound);
    void set_volume(Sound& sound, int volume, bool has_pan, int pan);
    void update_volume(Sound& sound);
    void update_note(Sound& sound, Note& note);
    void mix(Note& note, const SoundBank& bank, float* sum, int frames, float gain);
    std::uint16_t random();
    void collect(const Sounds& from, std::vector<Sound*>& into) const;
    void sweep(Sounds& sounds);

    Sounds m_sounds;                             // those the game started; the ones they start hang below them
    std::vector<std::unique_ptr<Note>> m_loose;  // voices that no sound holds any more, dying away
    std::uint16_t m_random[250];
    int m_random_at = 0;
    int m_until_tick = kFramesPerTick;
    std::uint32_t m_ticks = 0, m_order = 0;
};

}  // namespace sly2::host
#endif
