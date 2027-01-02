# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for the bank sounds of the host's sound module (port/sly2/host/sound_blocks.cpp), on a bank made here: no game data."""
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOST = ROOT / "port" / "sly2" / "host"
SECTOR = 2048

PROGRAM = r"""
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "sound_mixer.h"

static FILE *g_disc;
static sly2::host::SoundMixer g_mixer([](uint32_t first, uint32_t count, void *buffer) {
    return fseek(g_disc, first * 2048L, SEEK_SET) == 0 && fread(buffer, 2048, count, g_disc) == count;
});

template <typename... Words> static int Send(int command, Words... words) {
    int payload[] = {static_cast<int>(words)..., 0};
    return g_mixer.command(command, payload, sizeof...(words) * 4);
}
static int Play(int bank, int sound, int pitch = 0) { return Send(0x5C, bank, 0, 1024, 0, sound, 0, 0, 0, pitch & 0xFFFF, 0, pitch ? 0x14 : 4, 0); }
static int Loudest(int frames = 480) {
    static int16_t samples[20];
    int loudest = 0;
    for (int done = 0; done < frames; done += 10) {
        g_mixer.render(samples, 10);
        for (int index = 0; index < 20; index += 2) loudest = abs(samples[index]) > loudest ? abs(samples[index]) : loudest;
    }
    return loudest;
}
// the frames a sound plays for, to the next 10
static int Frames(int sound) {
    static int16_t samples[20];
    int frames = 0;
    for (; Send(0x19, sound) != 0 && frames < 96000; frames += 10) g_mixer.render(samples, 10);
    return frames;
}

int main(int, char **arguments) {
    g_disc = fopen(arguments[1], "rb");
    const char *scenario = arguments[2];
    const int bank = Send(3, 0, 0), index = atoi(arguments[3]);
    if (!strcmp(scenario, "lengths")) {
        for (int play = 0; play < 12; ++play) printf("%d\n", Frames(Play(bank, index)));
    } else if (!strcmp(scenario, "loudness")) {
        for (int play = 0; play < 12; ++play) {
            const int sound = Play(bank, index);
            printf("%d\n", Loudest());
            Send(0x15, sound);
            Loudest(9600);
        }
    } else if (!strcmp(scenario, "pitched")) {
        const int pitch = atoi(arguments[4]);
        printf("%d %d\n", Frames(Play(bank, index)), Frames(Play(bank, index, pitch)));
    } else if (!strcmp(scenario, "stopped")) {
        const int sound = Play(bank, index);
        Loudest();
        Send(0x15, sound);
        printf("%d\n", Send(0x19, sound) != 0);
    } else if (!strcmp(scenario, "stop_all")) {
        const int sound = Play(bank, index);
        Loudest();
        Send(0x18);
        const int playing = Send(0x19, sound) != 0;
        printf("%d %d\n", playing, Loudest(9600));
    } else if (!strcmp(scenario, "twice")) {
        const int first = Play(bank, index), second = Play(bank, index);
        printf("%d %d\n", Send(0x19, first) != 0, second != 0);
    }
    return 0;
}
"""

ONCE, LOOPED, LONG = 0, 0, 0  # where the samples are, set by make_samples


def adpcm_frame(flags):
    return bytes([1, flags]) + bytes([0x44] * 7 + [0xCC] * 7)


def make_samples():
    """A short sample, a looping one and a long one: (the bytes, where each starts)."""
    once = adpcm_frame(0) * 20 + adpcm_frame(1)
    looped = adpcm_frame(4) + adpcm_frame(0) * 20 + adpcm_frame(3)
    long = adpcm_frame(0) * 199 + adpcm_frame(1)
    return once + looped + long, (0, len(once), len(once) + len(looped))


SAMPLES, (ONCE, LOOPED, LONG) = make_samples()


def tone(at, volume=127, note=-60, flags=0):
    """An envelope that is up at once, held, and down at once."""
    return struct.pack("<BbbBhBBbbHHHI4x", 0, volume, note, 0, 0, 0, 0, 2, 2, 0x80FF, 0x1FC0, flags, at)[:24]


def oscillator(target, shape, start=0, width=0, depth=1024, step=0):
    return struct.pack("<4B2H2BHI", 0, target, 0, shape, width, depth, 0, 0, start, step)


def child(volume, sound):
    return struct.pack("<iiii16x", volume, 0, 0, sound)


class Bank:
    def __init__(self):
        self.sounds, self.steps, self.data = [], [], b""

    def sound(self, *steps, volume=127, limit=0, flags=0):
        """A step is (kind, argument or the bytes of its data, the ticks before it)."""
        self.sounds.append(struct.pack("<BBhBbHI", volume, 0, 0, len(steps), limit, flags, len(self.steps) * 8))
        for kind, argument, *delay in steps:
            if isinstance(argument, bytes):
                argument, self.data = len(self.data), self.data + argument.ljust((len(argument) + 3) & ~3, b"\0")
            self.steps.append(struct.pack("<IhH", kind << 24 | argument, delay[0] if delay else 0, 0))
        return len(self.sounds) - 1

    def bytes(self):
        sounds, steps = b"".join(self.sounds), b"".join(self.steps)
        header = bytearray(0x40)
        header[0:4] = b"SBlk"
        struct.pack_into("<HH", header, 0x16, len(self.sounds), len(self.steps))
        struct.pack_into("<II", header, 0x1C, 0x40, 0x40 + len(sounds))
        struct.pack_into("<I", header, 0x34, 0x40 + len(sounds) + len(steps))
        block = bytes(header) + sounds + steps + self.data
        return struct.pack("<6I", 3, 2, 24, len(block), 24 + len(block), len(SAMPLES)) + block + SAMPLES


def three(first, second, third):
    """Three signed bytes as one step's argument."""
    return (first & 0xFF) | (second & 0xFF) << 8 | (third & 0xFF) << 16


def make_bank():
    bank, names = Bank(), {}
    full, held = (1, tone(ONCE)), (1, tone(LOOPED))
    names["full"] = bank.sound(held)
    names["short"] = bank.sound(full)
    names["random volume"] = bank.sound((1, tone(LOOPED, volume=-5)))
    names["register volume"] = bank.sound((0x1E, three(0, 64, 0)), (1, tone(LOOPED, volume=-1)))
    choices = [(1, tone(ONCE), delay) for delay in (10, 30, 50)]
    names["at random"] = bank.sound((0x19, three(3, 1, 0)), *choices)
    names["in turn"] = bank.sound((0x27, three(3, 1, 0)), *choices)
    names["ended"] = bank.sound((0x18, 0), held)
    names["release"] = bank.sound(held, (0x2B, 0), (1, tone(LOOPED)))
    names["quiet record"] = bank.sound(held, volume=40)
    names["child"] = bank.sound((5, child(127, names["quiet record"])))
    names["positive note"] = bank.sound((1, tone(LONG, note=60)))
    names["long"] = bank.sound((1, tone(LONG)))
    names["silenced"] = bank.sound((4, oscillator(target=1, shape=2)), held)
    names["triangle"] = bank.sound((4, oscillator(target=4, shape=3, start=512)), (0x1B, 0), (1, tone(LONG)))
    wave = oscillator(target=4, shape=5, start=1024)
    names["random wave"] = bank.sound((4, wave), (0x1B, 0), (1, tone(LONG)))
    names["random wave unheard"] = bank.sound((4, wave), (1, tone(LONG)))
    names["noise"] = bank.sound((9, tone(0xFFFFF0, note=56, flags=8)))
    hiss = tone(0xFFFFF0, volume=40, note=56, flags=8)
    names["quiet noise"] = bank.sound((9, hiss))
    names["looped noise"] = bank.sound((0x15, 0), (9, hiss), (0x16, 0, 1))
    names["only one"] = bank.sound(held, limit=1, flags=8)
    names["oldest goes"] = bank.sound(held, (0x1A, 0), limit=1, flags=8 | 0x20)
    return bank.bytes(), names


@unittest.skipUnless(shutil.which("clang++"), "needs clang++")
class SoundBlocksTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.build = Path(tempfile.mkdtemp())
        disc, cls.names = make_bank()
        (cls.build / "disc").write_bytes(disc.ljust((len(disc) // SECTOR + 1) * SECTOR, b"\0"))
        (cls.build / "program.cpp").write_text(PROGRAM)
        done = subprocess.run(["clang++", "-std=c++20", "-O1", "-w", "-I", str(HOST), str(cls.build / "program.cpp"),
                               str(HOST / "sound_mixer.cpp"), str(HOST / "sound_blocks.cpp"), "-o", str(cls.build / "program")],
                              capture_output=True, text=True)
        assert done.returncode == 0, done.stderr[:2000]

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.build, ignore_errors=True)

    def run_scenario(self, scenario, name, *more):
        done = subprocess.run([str(self.build / "program"), str(self.build / "disc"), scenario, str(self.names[name]), *more],
                              capture_output=True, text=True, timeout=30)
        self.assertEqual(done.returncode, 0, done.stderr)
        return [[int(word) for word in line.split()] for line in done.stdout.splitlines()]

    def values(self, scenario, name):
        return [line[0] for line in self.run_scenario(scenario, name)]

    def test_a_tone_volume_of_minus_five_is_drawn_at_random(self):
        self.assertGreater(len(set(self.values("loudness", "random volume"))), 6)

    def test_a_tone_volume_of_minus_one_is_the_first_register(self):
        ratio = self.values("loudness", "register volume")[0] / self.values("loudness", "full")[0]
        self.assertAlmostEqual(ratio, (64 * 64 // 127) / 127, delta=0.01)

    def choices_made(self, name):
        """Which of the three choices each play took: their waits are 10, 30 and 50 ticks of 200 frames."""
        return [length // 4000 for length in self.values("lengths", name)]

    def test_a_choice_at_random_is_never_the_same_twice_in_a_row(self):
        made = self.choices_made("at random")
        self.assertEqual((set(made), any(first == second for first, second in zip(made, made[1:]))), ({0, 1, 2}, False))

    def test_a_chosen_step_keeps_its_wait(self):
        self.assertGreaterEqual(min(self.values("lengths", "at random")), 9 * 200)

    def test_a_choice_in_turn_takes_each_after_the_other(self):
        self.assertEqual(self.choices_made("in turn"), [0, 1, 2] * 4)

    def test_a_step_that_ends_the_sound_leaves_the_later_ones_out(self):
        self.assertEqual(self.values("loudness", "ended")[0], 0)

    def test_a_stopped_sound_plays_what_follows_its_release_mark(self):
        self.assertEqual(self.values("stopped", "release"), [1])

    def test_stopping_everything_silences_bank_sounds_without_their_release_part(self):
        self.assertEqual(self.run_scenario("stop_all", "release"), [[0, 0]])

    def test_a_childs_volume_takes_the_place_of_its_records(self):
        self.assertAlmostEqual(self.values("loudness", "child")[0], self.values("loudness", "full")[0], delta=2)

    def test_a_tone_with_a_positive_note_is_a_sample_of_44100(self):
        ratio = self.values("lengths", "positive note")[0] / self.values("lengths", "long")[0]
        self.assertAlmostEqual(ratio, 48000 / 44100, delta=0.01)

    def test_a_pitch_of_1536_below_is_an_octave(self):
        note, lower = self.run_scenario("pitched", "long", "-1536")[0]
        self.assertAlmostEqual(lower / note, 2.0, delta=0.01)

    def test_an_oscillator_can_take_the_volume_away(self):
        self.assertEqual(self.values("loudness", "silenced")[0], 0)

    def test_the_third_shape_of_an_oscillator_is_a_triangle(self):
        ratio = self.values("lengths", "long")[0] / self.values("lengths", "triangle")[0]
        self.assertAlmostEqual(ratio, 2 ** (2 / 12), delta=0.01)

    def test_the_fifth_shape_of_an_oscillator_is_drawn_at_random(self):
        self.assertGreater(len(set(self.values("lengths", "random wave"))), 8)

    def test_a_new_oscillators_bend_is_not_heard_before_the_bend_is_set(self):
        self.assertLess(max(self.values("lengths", "random wave unheard")) - min(self.values("lengths", "random wave unheard")), 300)

    def test_a_tone_marked_as_noise_reads_no_sample(self):
        self.assertGreater(self.values("loudness", "noise")[0], 1000)

    def test_a_loop_does_not_pile_up_noise(self):
        ratio = self.values("loudness", "looped noise")[0] / self.values("loudness", "quiet noise")[0]
        self.assertAlmostEqual(ratio, 1, delta=0.1)

    def test_a_sound_at_its_limit_is_not_started(self):
        self.assertEqual(self.run_scenario("twice", "only one"), [[1, 0]])

    def test_the_oldest_gives_way_where_the_record_says_so(self):
        self.assertEqual(self.run_scenario("twice", "oldest goes"), [[0, 1]])


if __name__ == "__main__":
    unittest.main()
