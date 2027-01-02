// SPDX-License-Identifier: AGPL-3.0-or-later
// The bank sounds of the host's sound module: see sound_blocks.h. Written from the specification of snd989 (MIT, Copyright (c) 2026 Joseph
// DiGiovanni), docs/spec at its tag v3.1.3a. Not done, as no bank of Sly 2 uses them: the steps 6 to 8 and those above 0x2B except as listed below,
// global registers. Not done although the console has them: the 48 voices and their theft, ducking, reverb.

#include "sound_blocks.h"

#include <algorithm>
#include <cmath>
#include <cstdlib>

namespace sly2::host {
namespace {

enum Step {
    kTone = 0x01,
    kOscillator = 0x04,
    kChild = 0x05,
    kNoise = 0x09,
    kLoopStart = 0x15,
    kLoopEnd = 0x16,
    kLoopLeave = 0x17,
    kEnd = 0x18,
    kChooseAtRandom = 0x19,
    kWaitAtRandom = 0x1A,
    kBendAtRandom = 0x1B,
    kBendAdd = 0x1D,
    kRegisterSet = 0x1E,
    kRegisterAtRandom = 0x1F,
    kChooseInTurn = 0x27,
    kRelease = 0x2B,
};

// a tone's flags
constexpr int kToneNoise = 8;
// a sound's flags
constexpr int kStopsItsOwnKind = 2, kNarrowPan = 4, kHasLimit = 8, kQuietestGivesWay = 0x10, kOldestGivesWay = 0x20;

constexpr int kKeepVolume = 0x7FFFFFFF;
constexpr int kBankPan = -1, kKeepPan = -2;
constexpr int kNote = 60;                  // the note bank sounds are played at
constexpr std::size_t kMaximumNotes = 16;  // of one sound
constexpr std::size_t kMaximumSounds = 64;
constexpr int kMaximumDepth = 4;           // of sounds that start sounds
constexpr int kMaximumStepsInTurn = 256;
constexpr double kPi = 3.14159265358979323846;

int squared(int value) { return value * value / 127; }

int wrap_degrees(int degrees) { return (degrees % 360 + 360) % 360; }

}  // namespace

bool SoundBank::load(const ReadSectors& read_sectors, std::uint32_t sector) {
    constexpr std::uint32_t kSectorBytes = 2048;
    std::uint8_t head[kSectorBytes];
    if (!read_sectors(sector, 1, head)) {
        return false;
    }
    const auto block_at = read_number<std::uint32_t>(head + 8), block_bytes = read_number<std::uint32_t>(head + 12);
    const auto samples_at = read_number<std::uint32_t>(head + 16), sample_bytes = read_number<std::uint32_t>(head + 20);
    constexpr std::uint32_t limit = 0x1000000;  // far above the sound processor's 2 MiB: only a wrong sector goes past it
    if (block_at > limit || block_bytes > limit || samples_at > limit || sample_bytes > limit || block_bytes < 0x40) {
        return false;
    }
    const std::uint32_t bytes = std::max(block_at + block_bytes, samples_at + sample_bytes);
    std::vector<std::uint8_t> file((bytes + kSectorBytes - 1) / kSectorBytes * kSectorBytes);
    if (!read_sectors(sector, static_cast<std::uint32_t>(file.size() / kSectorBytes), file.data())) {
        return false;
    }
    block.assign(file.begin() + block_at, file.begin() + block_at + block_bytes);
    samples.assign(file.begin() + samples_at, file.begin() + samples_at + sample_bytes);
    if (std::memcmp(block.data(), "SBlk", 4) != 0) {
        return false;
    }
    sounds = read_number<std::uint16_t>(block.data() + 0x16);
    steps = read_number<std::uint16_t>(block.data() + 0x18);
    sounds_at = read_number<std::uint32_t>(block.data() + 0x1C);
    steps_at = read_number<std::uint32_t>(block.data() + 0x20);
    data_at = read_number<std::uint32_t>(block.data() + 0x34);
    return sounds_at <= block_bytes && steps_at <= block_bytes && data_at <= block_bytes && sounds * 12ull <= block_bytes - sounds_at &&
           steps * 8ull <= block_bytes - steps_at;
}

const std::uint8_t* SoundBank::sound(int index) const {
    return index >= 0 && static_cast<std::uint32_t>(index) < sounds ? block.data() + sounds_at + index * 12 : nullptr;
}

const std::uint8_t* SoundBank::data(std::uint32_t offset, std::uint32_t bytes) const {
    return data_at + static_cast<std::uint64_t>(offset) + bytes <= block.size() ? block.data() + data_at + offset : nullptr;
}

// One voice: a sample or noise being played.
struct BlockSounds::Note {
    std::uint32_t at = 0, loop_at = ~0u;
    int volume = 127, pan = 0;           // the tone's
    int centre = -kNote, centre_fine = 0;
    int below = 0, above = 0;            // the semitones that the whole bend down and up are
    bool noise = false;
    int left = 0, right = 0;             // the two volumes of the voice, of 32767
    double advance = 0.0;                // samples for each frame
    int noise_clock = 0, noise_timer = 0;
    std::uint16_t noise_level = 0;
    int group = 0;                       // once it is loose
    std::shared_ptr<SoundBank> bank;
    Decoder decoder;
    std::int16_t samples[kFrameSamples] = {};
    int sample = kFrameSamples;
    bool last_frame = false, over = false;
    double phase = 1.0;
    Interpolator interpolator;
    Envelope envelope;

    // the flags of a frame: 1 the last one, 2 go on from the loop's start, 4 the loop's start
    bool next(const SoundBank& bank) {
        if (sample >= kFrameSamples) {
            if (last_frame) {
                if (loop_at == ~0u) {
                    return false;
                }
                at = loop_at;
            }
            if (at + static_cast<std::uint64_t>(kFrameBytes) > bank.samples.size()) {
                return false;
            }
            const std::uint8_t* bytes = &bank.samples[at];
            if (bytes[1] & 4) {
                loop_at = at;
            }
            last_frame = (bytes[1] & 1) != 0;
            if (last_frame && !(bytes[1] & 2)) {
                loop_at = ~0u;
            }
            decoder.frame(bytes, samples);
            sample = 0;
            at += kFrameBytes;
        }
        interpolator.push(samples[sample++]);
        return true;
    }

    // the sound processor's noise generator
    float next_noise() {
        const int shift = noise_clock >> 2, period = 0x20000 >> shift;
        noise_timer -= (noise_clock & 3) + 4;
        if (noise_timer < 0) {
            const int parity = ((noise_level >> 15) ^ (noise_level >> 12) ^ (noise_level >> 11) ^ (noise_level >> 10) ^ 1) & 1;
            noise_level = static_cast<std::uint16_t>(noise_level << 1 | parity);
            noise_timer += period;
            if (noise_timer < 0) {
                noise_timer += period;
            }
        }
        return static_cast<std::int16_t>(noise_level);
    }
};

// A slow wave that moves the volume, pan, pitch or bend of a sound, or the step or depth of another such wave.
struct BlockSounds::Oscillator {
    enum Target { Stopped = 0, Volume = 1, Pan = 2, Pitch = 3, Bend = 4, Step = 5, Depth = 6 };
    enum Shape { Sine = 1, Square = 2, Triangle = 3, Saw = 4, Random = 5 };
    int target = Stopped, other = 0, shape = 0, width = 0;
    int depth = 0, set_depth = 0, range = 0;
    std::uint32_t step = 0, set_step = 0;
    std::int32_t position = 0;  // 2048 points to a turn, with 16 bits of fraction
    bool inverted = false;
    int half = -1, held = 0;  // of the random shape: the half of the turn that was drawn for, and what came of it

    template <typename Draw>
    int value(const Draw& draw) {
        const int x = position >> 16;
        position += static_cast<std::int32_t>(step * 2);
        if (position >= 0x8000000) {
            position -= 0x8000000;
        }
        int result = 0;
        switch (shape) {
            case Sine: result = static_cast<int>(32767 * std::cos(2 * kPi * (x & 2047) / 2048)); break;
            case Square: result = x < width ? 32767 : -32767; break;
            case Triangle:
                result = x < 512 ? 32767 * x / 512 : x < 1536 ? 32767 - 65534 * (x - 512) / 1024 : 32767 * (x - 1536) / 512 - 32767;
                break;
            case Saw: result = x < 1024 ? 32767 * x / 1023 : 32767 * (x - 1024) / 1024 - 32767; break;
            case Random: {  // one value for each half of a turn: the first is never above 0
                const int now = x >= 0 && x < 1024 ? 0 : 1;
                if (now != half) {
                    half = now;
                    const int drawn = draw() & 32767;
                    held = now == 0 ? ((draw() & 1) ? -drawn : 0) : (drawn - 16383) * 2;
                }
                result = held;
                break;
            }
            default: break;
        }
        return inverted ? -result : result;
    }
};

struct BlockSounds::Sound {
    std::shared_ptr<SoundBank> bank;
    Sound* parent = nullptr;
    int handle = 0, index = 0;
    std::uint32_t order = 0, started_at = 0;
    // the record
    int base_volume = 127, base_pan = 0, group = 0, flags = 0, limit = 0;
    std::uint32_t first_step = 0, step_count = 0;
    // the program
    std::uint32_t position = 0;
    int countdown = 0, choice_left = 0, choice_skip = 0;
    bool finished = false;  // no step is left to run
    bool stopping = false, paused = false, gives_no_tones = false, looped_in_turn = false;
    // what the game, or the sound above, has set
    int game_volume = 1024, game_pan = 0, game_pitch = 0, game_bend = 0;
    int lfo_volume = 0, lfo_pan = 0, lfo_pitch = 0, lfo_bend = 0;
    int heard_pitch = 0, heard_bend = 0;  // as the voices have them
    int registers[4] = {};
    // a fade
    int fade_goal = 0, fade_step = 0, fade_period = 0, fade_wait = 0;
    bool stops_after_fade = false;
    std::array<Oscillator, 4> oscillators;
    std::vector<std::unique_ptr<Note>> notes;
    Sounds children;

    std::uint32_t word(std::uint32_t step) const { return read_number<std::uint32_t>(bank->block.data() + first_step + step * 8); }
    int delay(std::uint32_t step) const { return read_number<std::int16_t>(bank->block.data() + first_step + step * 8 + 4); }
    int pan() const { return game_pan + lfo_pan; }
    int pitch() const { return game_pitch + lfo_pitch; }
    int bend() const { return std::clamp(game_bend + lfo_bend, -0x8000, 0x7FFF); }
    bool empty() const { return finished && notes.empty() && children.empty(); }
    int own_register(int number) const { return registers[number & 3]; }
};

BlockSounds::BlockSounds() { clear(); }
BlockSounds::~BlockSounds() = default;

void BlockSounds::clear() {
    m_sounds.clear();
    m_loose.clear();
    // the random numbers start the same way each time, as the driver's do
    std::uint32_t state = 12345;
    const auto draw = [&state] {
        state = state * 22695477u + 1u;
        return static_cast<std::uint16_t>((state >> 16) & 0x7FFF);
    };
    for (std::uint16_t& value : m_random) {
        value = draw();
    }
    for (std::uint16_t& value : m_random) {
        if (draw() > 16384) {
            value |= 0x8000;
        }
    }
    for (int bit = 0; bit < 16; ++bit) {
        std::uint16_t& value = m_random[11 * bit + 3];
        value = static_cast<std::uint16_t>((value & (0xFFFF >> bit)) | (0x8000 >> bit));
    }
    m_random_at = 0;
}

std::uint16_t BlockSounds::random() {
    const std::uint16_t value = m_random[m_random_at] ^= m_random[(m_random_at + 103) % 250];
    m_random_at = (m_random_at + 1) % 250;
    return value;
}

void BlockSounds::collect(const Sounds& from, std::vector<Sound*>& into) const {
    for (const auto& sound : from) {
        into.push_back(sound.get());
        collect(sound->children, into);
    }
}

BlockSounds::Sound* BlockSounds::find(int handle) const {
    for (const auto& sound : m_sounds) {
        if (sound->handle == handle && handle != 0) {
            return sound.get();
        }
    }
    return nullptr;
}

std::unique_ptr<BlockSounds::Sound> BlockSounds::make(const std::shared_ptr<SoundBank>& bank, int index) const {
    const std::uint8_t* record = bank ? bank->sound(index) : nullptr;
    if (record == nullptr) {
        return nullptr;
    }
    const auto first = read_number<std::uint32_t>(record + 8);
    const std::uint32_t count = record[4];
    if (count == 0 || first > bank->steps * 8u || count * 8u > bank->steps * 8u - first) {
        return nullptr;
    }
    auto sound = std::make_unique<Sound>();
    sound->bank = bank;
    sound->index = index;
    sound->base_volume = std::min<int>(record[0], 127);
    sound->group = record[1];
    sound->base_pan = read_number<std::int16_t>(record + 2);
    sound->limit = static_cast<std::int8_t>(record[5]);
    sound->flags = read_number<std::uint16_t>(record + 6);
    sound->first_step = bank->steps_at + first;
    sound->step_count = count;
    return sound;
}

// The rules of a sound that stops the others of its kind, and of one that may only play so many times at once.
bool BlockSounds::admit(const Sound& sound) {
    std::vector<Sound*> all, same;
    collect(m_sounds, all);
    for (Sound* other : all) {
        if (other->bank == sound.bank && other->index == sound.index) {
            same.push_back(other);
        }
    }
    if (sound.flags & kStopsItsOwnKind) {
        for (Sound* other : same) {
            stop_sound(*other);
        }
    }
    if (!(sound.flags & kHasLimit) || static_cast<int>(same.size()) < sound.limit) {
        return true;
    }
    std::sort(same.begin(), same.end(), [](const Sound* first, const Sound* second) { return first->order < second->order; });
    Sound* choice = nullptr;
    for (Sound* other : same) {
        if (choice == nullptr || ((sound.flags & kQuietestGivesWay) && other->game_volume < choice->game_volume) ||
            ((sound.flags & kOldestGivesWay) && other->started_at < choice->started_at)) {
            choice = other;
        }
    }
    if (choice == nullptr || (!(sound.flags & kOldestGivesWay) && (!(sound.flags & kQuietestGivesWay) || sound.game_volume <= choice->game_volume))) {
        return false;
    }
    stop_sound(*choice);
    return true;
}

void BlockSounds::begin(Sound& sound) {
    sound.order = m_order++;
    sound.started_at = m_ticks;
    sound.countdown = sound.delay(0);
    for (int count = 0; count < kMaximumStepsInTurn && !sound.finished && !sound.stopping && sound.countdown == 0; ++count) {
        run_step(sound);
    }
    if (sound.empty() && !sound.stopping) {
        stop_sound(sound);
    }
}

bool BlockSounds::play(const std::shared_ptr<SoundBank>& bank, int index, int handle, const SoundStart& start) {
    auto made = make(bank, index);
    if (made == nullptr) {
        return false;
    }
    made->game_volume = start.volume == kKeepVolume ? 1024 : start.volume;
    made->game_pan = start.pan == kBankPan || start.pan == kKeepPan ? made->base_pan : start.pan;
    made->game_pitch = start.pitch;
    made->game_bend = start.bend;
    made->heard_pitch = start.pitch;
    made->heard_bend = start.bend;
    std::copy(std::begin(start.registers), std::end(start.registers), made->registers);
    if (!admit(*made) || m_sounds.size() >= kMaximumSounds) {
        return false;
    }
    made->handle = handle;
    m_sounds.push_back(std::move(made));
    Sound& sound = *m_sounds.back();
    begin(sound);
    const bool sounds = !sound.stopping || !sound.notes.empty() || !sound.children.empty();
    sweep(m_sounds);
    return sounds && find(handle) != nullptr;
}

bool BlockSounds::playing(int handle) const { return find(handle) != nullptr; }

void BlockSounds::play_child(Sound& sound, const std::uint8_t* record) {
    int depth = 0;
    for (const Sound* above = &sound; above != nullptr; above = above->parent) {
        ++depth;
    }
    if (sound.base_volume == 0 || sound.gives_no_tones || depth >= kMaximumDepth) {
        return;
    }
    int volume = read_number<std::int32_t>(record);
    const int pan = read_number<std::int32_t>(record + 4);
    if (volume <= -5) {
        volume = random() & 127;
    } else if (volume < 0) {
        volume = std::min(std::abs(sound.own_register(-1 - volume)), 127);
    }
    if (pan == -5) {
        random();  // the child takes its parent's pan all the same: only the draw counts
    }
    auto child = make(sound.bank, read_number<std::int32_t>(record + 12));
    if (child == nullptr) {
        return;
    }
    child->parent = &sound;
    child->base_volume = std::min(volume, 127);
    child->game_volume = sound.game_volume * sound.base_volume / 127;
    child->game_pan = sound.game_pan;
    child->game_pitch = sound.game_pitch;
    child->game_bend = sound.game_bend;
    child->heard_pitch = sound.game_pitch;
    child->heard_bend = sound.game_bend;
    std::copy(std::begin(sound.registers), std::end(sound.registers), child->registers);
    if (!admit(*child)) {
        return;
    }
    sound.children.push_back(std::move(child));
    begin(*sound.children.back());
}

void BlockSounds::play_tone(Sound& sound, const std::uint8_t* tone) {
    if (sound.gives_no_tones || sound.notes.size() >= kMaximumNotes) {
        return;
    }
    // The sound processor has one noise generator for each half of its voices. A looping sound whose noise still plays does not get another: in the
    // original the voices of the first pass go on alone (read in its state), and are as loud as one of these.
    const bool noise = (read_number<std::uint16_t>(tone + 14) & kToneNoise) != 0;
    if (noise && std::any_of(sound.notes.begin(), sound.notes.end(), [](const std::unique_ptr<Note>& other) { return other->noise; })) {
        return;
    }
    auto note = std::make_unique<Note>();
    note->bank = sound.bank;
    int volume = static_cast<std::int8_t>(tone[1]);
    if (volume <= -5) {
        volume = random() & 127;
    } else if (volume < 0) {
        volume = std::max(sound.own_register(-1 - volume), 0);
    }
    note->volume = volume;
    int pan = read_number<std::int16_t>(tone + 4);
    if (pan <= -5) {
        pan = random() % 360;
    } else if (pan < 0) {
        pan = sound.own_register(-1 - pan) * 360 / 127;
    }
    note->pan = wrap_degrees(pan);
    note->centre = static_cast<std::int8_t>(tone[2]);
    note->centre_fine = tone[3];
    note->below = static_cast<std::int8_t>(tone[8]);
    note->above = static_cast<std::int8_t>(tone[9]);
    note->envelope.first = read_number<std::uint16_t>(tone + 10);
    note->envelope.second = read_number<std::uint16_t>(tone + 12);
    note->noise = noise;
    note->at = read_number<std::uint32_t>(tone + 16);
    update_note(sound, *note);
    sound.notes.push_back(std::move(note));
}

// The two volumes and the pitch of a voice, from what its sound and its tone say. Every volume is squared by itself.
void BlockSounds::update_note(Sound& sound, Note& note) {
    const int bend = sound.heard_bend;
    const int bent = bend >= 0 ? bend * note.above * 128 / 32767 : bend * note.below * 128 / 32768;
    const int total = kNote * 128 + sound.heard_pitch + bent;
    if (note.noise) {
        note.noise_clock = std::clamp(note.centre + bend * 32 / 32767, 0, 63);
    } else {
        const double rate = note.centre < 0 ? kOutputRate : 44100.0;
        note.advance = register_pitch(rate * std::pow(2.0, (total - std::abs(note.centre) * 128 + note.centre_fine) / 1536.0));
    }

    const int lfo = std::clamp(127 + sound.lfo_volume, 0, 127);
    const int game = (sound.game_volume * 127) >> 10;
    std::int64_t level = 258ll * squared(sound.base_volume) * squared(note.volume) / 127;
    level = level * squared(lfo) / 127;
    level = level * squared(game) / 127;
    if (level == 0) {
        note.left = note.right = 0;
        return;
    }
    int pan = note.pan;
    if (sound.flags & kNarrowPan) {
        if (sound.game_volume <= 170) {
            pan = 0;
        } else if (sound.game_volume < 854) {
            pan = pan <= 180 ? pan * (sound.game_volume - 170) / 684 : 360 - (360 - pan) * (sound.game_volume - 170) / 684;
        }
    }
    const int turned = wrap_degrees(sound.pan() + pan + 90);
    const double angle = (turned % 180) * 0.5 * kPi / 180;
    int first = static_cast<int>(16383 * std::cos(angle)), second = static_cast<int>(16383 * std::sin(angle));
    const bool behind = turned >= 180;
    if (behind) {
        std::swap(first, second);
    }
    int left = static_cast<int>(level * first / 16383), right = static_cast<int>(level * second / 16383);
    // behind, one side is turned upside down: which one, and what a voice keeps in front, depends on what it had
    const bool was_left = note.left < 0, was_right = note.right < 0;
    bool turn_left = false, turn_right = false;
    if (!behind) {
        const bool both = (was_left && was_right) || (was_left != was_right && (std::abs(note.left) > std::abs(note.right) ? was_left : was_right));
        turn_left = turn_right = both;
    } else if (was_left != was_right) {
        turn_left = was_left;
        turn_right = was_right;
    } else {
        turn_right = was_left ? right > left : right < left;
        turn_left = !turn_right;
    }
    // the voice's registers have 16 bits: a louder sound turns over
    note.left = static_cast<std::int16_t>(turn_left ? -left : left);
    note.right = static_cast<std::int16_t>(turn_right ? -right : right);
}

void BlockSounds::update_volume(Sound& sound) {
    for (auto& note : sound.notes) {
        update_note(sound, *note);
    }
}

void BlockSounds::update_pitch(Sound& sound) {
    sound.heard_pitch = sound.pitch();
    sound.heard_bend = sound.bend();
    update_volume(sound);
}

void BlockSounds::start_oscillator(Sound& sound, const std::uint8_t* record) {
    if (record[0] >= sound.oscillators.size() || record[1] > Oscillator::Depth) {
        return;
    }
    Oscillator& oscillator = sound.oscillators[record[0]];
    if (record[1] == Oscillator::Stopped) {
        oscillator.target = Oscillator::Stopped;
        return;
    }
    oscillator.target = record[1];
    oscillator.other = record[2] & 3;
    oscillator.shape = record[3];
    oscillator.width = read_number<std::uint16_t>(record + 4);
    oscillator.depth = oscillator.set_depth = read_number<std::uint16_t>(record + 6);
    const int flags = record[8];
    oscillator.inverted = (flags & 1) != 0;
    const int start = (flags & 2) ? random() & 2047 : read_number<std::uint16_t>(record + 10) & 2047;
    oscillator.position = start << 16;
    oscillator.step = oscillator.set_step = read_number<std::uint32_t>(record + 12);
    oscillator.half = -1;
    evaluate(sound, oscillator, false);
}

// One evaluation of an oscillator. With `refresh`, what it changes reaches the voices at once.
void BlockSounds::evaluate(Sound& sound, Oscillator& oscillator, bool refresh) {
    bool volume_changed = false;
    const int pitch = sound.lfo_pitch, bend = sound.lfo_bend;
    if (oscillator.target == Oscillator::Volume) {
        oscillator.range = (sound.base_volume * oscillator.depth) >> 10;
    }
    const std::int64_t value = oscillator.value([this] { return random(); });
    const int depth = oscillator.depth;
    Oscillator& other = sound.oscillators[oscillator.other];
    const auto scaled = [value](std::int64_t range) { return static_cast<int>(static_cast<std::int16_t>((range * value) >> 15)); };
    switch (oscillator.target) {
        case Oscillator::Volume: {
            const int volume = static_cast<int>((oscillator.range * (value - 32767)) >> 16);
            volume_changed = volume != sound.lfo_volume;
            sound.lfo_volume = volume;
            break;
        }
        case Oscillator::Pan: {
            const int pan = scaled((45 * depth) >> 8);
            volume_changed = pan != sound.lfo_pan;
            sound.lfo_pan = pan;
            break;
        }
        case Oscillator::Pitch: sound.lfo_pitch = scaled((381 * depth) >> 6); break;
        case Oscillator::Bend: sound.lfo_bend = scaled((32767ll * depth) >> 10); break;
        case Oscillator::Step: {
            const std::uint32_t part = ((other.set_step / 256) * static_cast<std::uint32_t>(depth)) >> 10;
            other.step = other.set_step + static_cast<std::uint32_t>(256 * ((static_cast<std::int64_t>(part) * value) >> 15));
            break;
        }
        case Oscillator::Depth: {
            const std::uint32_t part = static_cast<std::uint32_t>(other.set_depth * depth) >> 10;
            other.depth = static_cast<std::uint16_t>(other.set_depth + ((static_cast<std::int64_t>(part) * value) >> 15));
            break;
        }
        default: break;
    }
    if (!refresh) {
        return;
    }
    if (sound.lfo_pitch != pitch || sound.lfo_bend != bend) {
        update_pitch(sound);
    } else if (volume_changed) {
        update_volume(sound);
    }
}

// One evaluation of each of a sound's oscillators.
void BlockSounds::oscillate(Sound& sound) {
    for (Oscillator& oscillator : sound.oscillators) {
        if (oscillator.target != Oscillator::Stopped) {
            evaluate(sound, oscillator, !sound.paused);
        }
    }
}

// One step of a sound; false when the sound ends at it. `extra` is added to the wait before the next one.
bool BlockSounds::execute(Sound& sound, std::uint32_t kind, std::uint32_t argument, int& extra) {
    const int first = static_cast<std::int8_t>(argument), second = static_cast<std::int8_t>(argument >> 8),
              third = static_cast<std::int8_t>(argument >> 16);
    SoundBank& bank = *sound.bank;
    switch (kind) {
        case kTone:
        case kNoise:
            if (const std::uint8_t* tone = bank.data(argument, 24)) {
                play_tone(sound, tone);
            }
            break;
        case kOscillator:
            if (const std::uint8_t* record = bank.data(argument, 16)) {
                start_oscillator(sound, record);
            }
            break;
        case kChild:
            if (const std::uint8_t* record = bank.data(argument, 16)) {
                play_child(sound, record);
            }
            break;
        case kLoopEnd: {
            std::uint32_t at = sound.position;
            while (at > 0 && sound.word(at - 1) >> 24 != kLoopStart) {
                --at;
            }
            if (at == 0) {
                return false;
            }
            sound.position = at - 2;  // the step before the loop's start: the caller moves on by one
            extra = sound.looped_in_turn ? 1 : 0;
            sound.looped_in_turn = true;
            break;
        }
        case kLoopLeave: {
            std::uint32_t at = sound.position + 1;
            while (at < sound.step_count && sound.word(at) >> 24 != kLoopEnd) {
                ++at;
            }
            if (at >= sound.step_count) {
                return false;
            }
            sound.position = at;
            break;
        }
        case kEnd: return false;
        case kChooseAtRandom:
        case kChooseInTurn: {
            const int choices = first, size = second;
            if (choices <= 0 || size < 0 || sound.choice_left > 0) {
                return false;
            }
            const std::uint32_t here = sound.first_step + sound.position * 8;
            int& kept = bank.choices.try_emplace(here, third).first->second;
            int chosen = kept;
            if (kind == kChooseAtRandom) {  // never the same twice in a row
                chosen = random() % choices;
                if (chosen == kept) {
                    chosen = (chosen + 1) % choices;
                }
                kept = chosen;
            } else {
                chosen %= choices;
                kept = (chosen + 1) % choices;
            }
            sound.position += static_cast<std::uint32_t>(chosen * size);
            sound.choice_left = size + 1;  // this step counts as one
            sound.choice_skip = (choices - 1 - chosen) * size;
            break;
        }
        case kWaitAtRandom: extra = static_cast<int>(random() % (argument + 1)); break;
        case kBendAtRandom:
        case kBendAdd: {
            if (kind == kBendAtRandom) {
                const int drawn = static_cast<int>((random() % 32767) * 65535ll / 32767) - 32768;
                sound.game_bend = static_cast<std::int16_t>(drawn * first / 100);
            } else {
                sound.game_bend = std::clamp(sound.bend() + first * 32767 / 127, -0x8000, 0x7FFF);
            }
            update_pitch(sound);
            break;
        }
        case kRegisterSet:
            if (first >= 0) {
                sound.registers[first & 3] = second;
            }
            break;
        case kRegisterAtRandom: {
            const int count = std::abs(third - second + 1);
            const int drawn = second + (count != 0 ? random() % count : 0);
            if (first >= 0) {
                sound.registers[first & 3] = static_cast<std::int8_t>(drawn);
            }
            break;
        }
        default: break;  // nothing: some only carry a wait, and kRelease is dealt with by the caller
    }
    return true;
}

void BlockSounds::run_step(Sound& sound) {
    const std::uint32_t word = sound.word(sound.position), kind = word >> 24;
    int extra = 0;
    if (kind == kRelease) {
        sound.position = sound.step_count - 1;  // the end, unless the sound is stopped first
    } else if (!execute(sound, kind, word & 0xFFFFFF, extra)) {
        stop_sound(sound);
        return;
    }
    if (sound.choice_left > 0 && --sound.choice_left == 0) {
        sound.position += static_cast<std::uint32_t>(sound.choice_skip);
    }
    ++sound.position;
    if (sound.position >= sound.step_count) {
        sound.finished = true;
        return;
    }
    sound.countdown = static_cast<std::int16_t>(sound.delay(sound.position) + extra);
}

void BlockSounds::run_due(Sound& sound) {
    sound.looped_in_turn = false;
    for (int count = 0; count < kMaximumStepsInTurn && !sound.finished && !sound.stopping && sound.countdown <= 0; ++count) {
        run_step(sound);
    }
}

// Silence without a release part.
void BlockSounds::silence(Sound& sound) {
    sound.stopping = sound.finished = true;
    sound.notes.clear();
    for (auto& child : sound.children) {
        silence(*child);
    }
    sound.children.clear();
}

void BlockSounds::stop_sound(Sound& sound) {
    for (auto& child : sound.children) {
        stop_sound(*child);
    }
    const bool again = sound.stopping;
    sound.stopping = true;
    for (auto& note : sound.notes) {
        note->group = sound.group;
        note->envelope.release();
        if (!sound.paused) {
            m_loose.push_back(std::move(note));
        }
    }
    sound.notes.clear();
    const bool paused = sound.paused;
    sound.paused = false;
    std::uint32_t release = 0;
    while (release < sound.step_count && sound.word(release) >> 24 != kRelease) {
        ++release;
    }
    if (again || paused || release + 1 >= sound.step_count) {
        sound.finished = true;
        return;
    }
    // the steps after the release mark run at once, without their waits
    sound.choice_left = 0;
    for (sound.position = release + 1; sound.position < sound.step_count; ++sound.position) {
        const std::uint32_t word = sound.word(sound.position);
        int extra = 0;
        if (word >> 24 == kLoopEnd || !execute(sound, word >> 24, word & 0xFFFFFF, extra)) {
            break;
        }
        if (sound.choice_left > 0 && --sound.choice_left == 0) {
            sound.position += static_cast<std::uint32_t>(sound.choice_skip);
        }
    }
    sound.finished = true;
}

void BlockSounds::stop(int handle) {
    if (Sound* sound = find(handle)) {
        stop_sound(*sound);
        sweep(m_sounds);
    }
}

void BlockSounds::pause(int handle, bool paused) {
    if (Sound* sound = find(handle)) {
        std::vector<Sound*> all{sound};
        collect(sound->children, all);
        for (Sound* each : all) {
            each->paused = paused;
        }
    }
}

void BlockSounds::pause_groups(int mask, bool paused) {
    for (const auto& sound : m_sounds) {
        if (mask & (1 << (sound->group & 31))) {
            pause(sound->handle, paused);
        }
    }
}

// A volume or pan, for a sound and all below it: each passes on its own volume.
void BlockSounds::set_volume(Sound& sound, int volume, bool has_pan, int pan) {
    if (volume != kKeepVolume) {
        sound.game_volume = std::abs(volume);
        sound.fade_step = 0;
    }
    if (has_pan && pan != kKeepPan) {
        sound.game_pan = pan == kBankPan ? sound.base_pan : pan;
    }
    update_volume(sound);
    for (auto& child : sound.children) {
        const int passed = sound.game_volume * sound.base_volume / 127;
        set_volume(*child, passed, has_pan, pan);
    }
}

void BlockSounds::set_volume_and_pan(int handle, bool has_volume, int volume, bool has_pan, int pan) {
    if (Sound* sound = find(handle)) {
        set_volume(*sound, has_volume ? volume : kKeepVolume, has_pan, pan);
    }
}

void BlockSounds::set_pitch(int handle, int pitch) {
    if (Sound* sound = find(handle)) {
        std::vector<Sound*> all{sound};
        collect(sound->children, all);
        for (Sound* each : all) {
            each->game_pitch = static_cast<std::int16_t>(pitch);
            update_pitch(*each);
        }
    }
}

void BlockSounds::set_bend(int handle, int bend) {
    if (Sound* sound = find(handle)) {
        std::vector<Sound*> all{sound};
        collect(sound->children, all);
        for (Sound* each : all) {
            each->game_bend = static_cast<std::int16_t>(bend);
            update_pitch(*each);
        }
    }
}

// A ramp of the game volume: a whole step every tick, rounded up on the way down and down on the way up, or a step of 1 every few ticks.
void BlockSounds::fade(int handle, int volume, int ticks) {
    Sound* sound = find(handle);
    if (sound == nullptr) {
        return;
    }
    const bool stops = volume < 0;
    const int goal = stops ? 0 : volume;
    const int distance = goal - sound->game_volume;
    if (ticks <= 0 || distance == 0) {
        sound->fade_step = 0;
        if (stops) {
            stop(handle);
        } else {
            set_volume(*sound, goal, false, 0);
        }
        return;
    }
    sound->fade_goal = goal;
    sound->stops_after_fade = stops;
    if (std::abs(distance) < ticks) {
        sound->fade_step = distance > 0 ? 1 : -1;
        sound->fade_period = ticks / std::abs(distance);
    } else {
        sound->fade_step = distance > 0 ? distance / ticks : -((-distance + ticks - 1) / ticks);
        sound->fade_period = 1;
    }
    sound->fade_wait = sound->fade_period;
}

void BlockSounds::unload(const SoundBank* bank) {
    for (auto& sound : m_sounds) {
        if (sound->bank.get() == bank) {
            silence(*sound);
        }
    }
    sweep(m_sounds);
    std::erase_if(m_loose, [bank](const std::unique_ptr<Note>& note) { return note->bank.get() == bank; });
}

void BlockSounds::stop_all() {
    for (auto& sound : m_sounds) {
        silence(*sound);
    }
    sweep(m_sounds);
    m_loose.clear();
}

// A sound's turn in a tick, after those of the sounds below it.
void BlockSounds::advance(Sound& sound) {
    if (sound.paused) {
        return;
    }
    for (std::size_t index = 0; index < sound.children.size(); ++index) {
        advance(*sound.children[index]);
    }
    if (!sound.finished && !sound.stopping) {
        --sound.countdown;
        run_due(sound);
    }
    if (sound.fade_step != 0 && --sound.fade_wait <= 0) {
        sound.fade_wait = sound.fade_period;
        const int step = sound.fade_step, goal = sound.fade_goal;
        const int next = step > 0 ? std::min(sound.game_volume + step, goal) : std::max(sound.game_volume + step, goal);
        set_volume(sound, next, false, 0);
        sound.fade_step = next == goal ? 0 : step;
        if (next == goal && sound.stops_after_fade) {
            stop_sound(sound);
        }
    }
}

void BlockSounds::sweep(Sounds& sounds) {
    for (auto& sound : sounds) {
        sweep(sound->children);
    }
    std::erase_if(sounds, [](const std::unique_ptr<Sound>& sound) { return sound->empty() && sound->stopping; });
}

void BlockSounds::tick() {
    ++m_ticks;
    for (std::size_t index = 0; index < m_sounds.size(); ++index) {
        advance(*m_sounds[index]);
    }
    std::vector<Sound*> all;
    collect(m_sounds, all);
    for (Sound* sound : all) {
        if (m_ticks % 2 == 0) {
            oscillate(*sound);
        }
        // a sound whose steps have run ends with its last voice, and only then does its release part run
        if (sound->empty() && !sound->stopping) {
            stop_sound(*sound);
        }
    }
    sweep(m_sounds);
}

void BlockSounds::mix(Note& note, const SoundBank& bank, float* sum, int frames, float gain) {
    const float left = static_cast<float>(note.left) / 32768.0f * gain, right = static_cast<float>(note.right) / 32768.0f * gain;
    for (int frame = 0; frame < frames && !note.over; ++frame) {
        float value = 0.0f;
        if (note.noise) {
            value = note.next_noise();
        } else {
            for (; note.phase >= 1.0 && !note.over; note.phase -= 1.0) {
                note.over = !note.next(bank);
            }
            value = note.interpolator.at(note.phase);
            note.phase += note.advance;
        }
        const float envelope = note.envelope.next();
        note.over = note.over || note.envelope.silent();
        if (!note.over) {
            sum[frame * 2] += value * envelope * left;
            sum[frame * 2 + 1] += value * envelope * right;
        }
    }
}

void BlockSounds::render(float* sum, int frames, const std::function<float(int)>& group_gain) {
    for (int done = 0; done < frames;) {
        const int count = std::min(frames - done, m_until_tick);
        std::vector<Sound*> all;
        collect(m_sounds, all);
        for (Sound* sound : all) {
            if (sound->paused) {
                continue;
            }
            for (auto& note : sound->notes) {
                mix(*note, *sound->bank, sum + done * 2, count, group_gain(sound->group));
            }
            const bool had_notes = !sound->notes.empty();
            std::erase_if(sound->notes, [](const std::unique_ptr<Note>& note) { return note->over; });
            if (had_notes && sound->empty() && !sound->stopping) {
                stop_sound(*sound);
            }
        }
        sweep(m_sounds);
        for (auto& note : m_loose) {
            mix(*note, *note->bank, sum + done * 2, count, group_gain(note->group));
        }
        std::erase_if(m_loose, [](const std::unique_ptr<Note>& note) { return note->over; });
        done += count;
        m_until_tick -= count;
        if (m_until_tick == 0) {
            tick();
            m_until_tick = kFramesPerTick;
        }
    }
}

}  // namespace sly2::host
