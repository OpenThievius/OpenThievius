# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for the movie player's parts (port/sly2/host/movie_*.cpp, mpeg2_decoder.cpp, sound_mixer.cpp), on a movie made here: no game data."""
import re
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOST = ROOT / "port" / "sly2" / "host"
MODULES = ("mpeg2_decoder", "movie_file", "movie_picture", "movie_names", "sound_mixer", "sound_blocks")
SIDE = 32  # of the picture: four macroblocks
LUMA = (50, 90, 130, 170)  # of each macroblock of the first picture
INTRA, PREDICTED, BIDIRECTIONAL = 1, 2, 3
RATE = 44100

PROGRAM = r"""
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
#include "movie_file.h"
#include "movie_names.h"
#include "movie_picture.h"
#include "mpeg2_decoder.h"
#include "sound_mixer.h"
using namespace sly2::host;

static std::vector<uint8_t> Read(const char *path) {
    std::vector<uint8_t> bytes(1 << 20);
    FILE *file = fopen(path, "rb");
    bytes.resize(fread(bytes.data(), 1, bytes.size(), file));
    return bytes;
}

static void Pictures(Mpeg2Decoder &decoder) {
    while (auto picture = decoder.next()) {
        printf("%dx%d", picture->width, picture->height);
        for (int row : {4, 20}) for (int column : {4, 12, 20, 28}) printf(" %d", picture->luma[row * picture->stride + column]);
        printf(" blue %d red %d\n", picture->blue[0], picture->red[0]);
    }
}

static int Loudest(SoundMixer &mixer, int frames = 4800) {
    std::vector<int16_t> samples(frames * 2);
    mixer.render(samples.data(), frames);
    int loudest = 0;
    for (int sample : samples) loudest = abs(sample) > loudest ? abs(sample) : loudest;
    return loudest;
}

int main(int, char **arguments) {
    const char *scenario = arguments[1];
    if (!strcmp(scenario, "video")) {
        const auto bytes = Read(arguments[2]);
        const size_t piece = atoi(arguments[3]);
        Mpeg2Decoder decoder;
        for (size_t place = 0; place < bytes.size(); place += piece) {
            decoder.feed(bytes.data() + place, std::min(piece, bytes.size() - place));
            Pictures(decoder);
        }
        decoder.finish();
        Pictures(decoder);
        printf("error '%s'\n", decoder.error().c_str());
    } else if (!strcmp(scenario, "file")) {
        const auto bytes = Read(arguments[2]);
        MovieFile file;
        for (uint8_t byte : bytes) file.feed(&byte, 1);
        printf("video %.*s\n", static_cast<int>(file.video().size()), reinterpret_cast<const char *>(file.video().data()));
        printf("rate %d frames %d ended %d\n", file.sound_rate(), static_cast<int>(file.samples().size() / 2), file.ended());
        for (int frame : {0, 27, 28, 55}) printf("%d %d\n", file.samples()[frame * 2], file.samples()[frame * 2 + 1]);
    } else if (!strcmp(scenario, "sound")) {
        SoundMixer mixer([](uint32_t, uint32_t, void *) { return false; });
        mixer.add_movie_sound(48000, std::vector<int16_t>(9600, 10000));
        printf("before the start %d\n", Loudest(mixer));
        mixer.start_movie_sound();
        Loudest(mixer, 480);
        const int loudest = Loudest(mixer, 480);
        printf("half as loud %d\n", loudest > 4500 && loudest < 5500);
        printf("played %.3f waiting %.3f\n", mixer.movie_seconds_played(), mixer.movie_seconds_waiting());
        Loudest(mixer, 9600);
        printf("held at %.3f\n", mixer.movie_seconds_played());
        mixer.finish_movie_sound();
        Loudest(mixer, 4800);
        printf("goes on to %.3f\n", mixer.movie_seconds_played());
        mixer.command(0x3C, nullptr, 0);
        printf("closed %.3f\n", mixer.movie_seconds_played());
    } else if (!strcmp(scenario, "picture")) {
        VideoPicture picture;
        picture.width = 32, picture.height = 16, picture.stride = 32;
        picture.luma.assign(512, 16), picture.blue.assign(128, 128), picture.red.assign(128, 128);
        picture.luma[1] = 235;             // the second pixel of the first line
        picture.luma[32 + 16] = 235;       // the second line of the second macroblock
        MoviePixels pixels;
        convert_colours(picture, pixels);
        std::vector<uint32_t> blocks(512);
        write_macroblocks(pixels, reinterpret_cast<uint8_t *>(blocks.data()));
        for (int index = 0; index < 512; ++index) if (blocks[index] != blocks[0]) printf("%d %08X\n", index, blocks[index]);
        printf("the rest %08X\n", blocks[0]);
    } else if (!strcmp(scenario, "edge")) {
        MoviePixels pixels{16, 2, std::vector<uint32_t>(32)};
        for (int index = 0; index < 32; ++index) pixels.pixels[index] = index;
        cover_left_edge(pixels);
        for (int row = 0; row < 2; ++row) printf("%u %u %u %u\n", pixels.pixels[row * 16], pixels.pixels[row * 16 + 1], pixels.pixels[row * 16 + 2], pixels.pixels[row * 16 + 3]);
    } else if (!strcmp(scenario, "sign")) {
        int blue[3];
        for (int step = 0; step < 3; ++step) {
            MoviePixels pixels{640, 480, std::vector<uint32_t>(640 * 480, 0x80000000u)};
            draw_skip_sign(pixels, step * 0.5f, 1.0f);
            blue[step] = 0;
            for (uint32_t pixel : pixels.pixels) blue[step] += (pixel >> 16 & 0xFF) > 200 && (pixel & 0xFF) < 100;
        }
        printf("%d %d %d\n", blue[0] == 0, blue[1] > 100, blue[2] > blue[1] * 3 / 2);
    } else {
        printf("%s\n", movie_name(strtoul(arguments[2], nullptr, 16)));
    }
}
"""


class Bits:
    def __init__(self):
        self.text = ""

    def put(self, value, count):
        self.text += format(value, f"0{count}b")
        return self

    def code(self, text):
        self.text += text
        return self

    def unit(self, kind):
        """The bits as a unit of the stream: a start code, the bits, zeros to the end of the byte."""
        text = self.text + "0" * (-len(self.text) % 8)
        return bytes([0, 0, 1, kind]) + bytes(int(text[place:place + 8], 2) for place in range(0, len(text), 8))


LUMA_SIZES = ("100", "00", "01", "101", "110", "1110", "11110", "111110")
COLOUR_SIZES = ("00", "01", "10", "110", "1110", "11110", "111110", "1111110")
END_OF_BLOCK = "10"


def mean(bits, sizes, change):
    size = abs(change).bit_length()
    bits.code(sizes[size])
    if size:
        bits.put(change if change > 0 else change + (1 << size) - 1, size)
    bits.code(END_OF_BLOCK)


def sequence(chroma=1):
    header = Bits().put(SIDE, 12).put(SIDE, 12).put(1, 4).put(4, 4).put(0, 18).put(1, 1).put(0, 10).put(0, 3).unit(0xB3)
    extension = Bits().put(1, 4).put(0x48, 8).put(1, 1).put(chroma, 2).put(0, 16).put(1, 1).put(0, 16).unit(0xB5)
    return header + extension


def picture(kind, slices, structure=3):
    header = Bits().put(0, 10).put(kind, 3).put(0, 16).put(0, 1 + 4 * (kind - 1)).unit(0x00)
    ranges = {INTRA: (15, 15, 15, 15), PREDICTED: (2, 2, 15, 15), BIDIRECTIONAL: (2, 2, 2, 2)}[kind]
    extension = Bits().put(8, 4)
    for vector_range in ranges:
        extension.put(vector_range, 4)
    extension.put(0, 2).put(structure, 2).code("0100000").put(1, 1).put(1, 1).put(0, 1)
    return header + extension.unit(0xB5) + b"".join(bits.unit(row + 1) for row, bits in enumerate(slices))


def flat_picture():
    """The first picture: a grey for each macroblock, and a little colour in the first."""
    slices = []
    for row in range(2):
        bits, light, blue = Bits().put(8, 5).put(0, 1), 128, 128
        for column in range(2):
            bits.code("1").code("1")
            wanted, colour = LUMA[row * 2 + column], 138 if row + column == 0 else 128
            for block in range(4):
                mean(bits, LUMA_SIZES, wanted - light)
                light = wanted
            mean(bits, COLOUR_SIZES, colour - blue)
            mean(bits, COLOUR_SIZES, 0)
            blue = colour
        slices.append(bits)
    return picture(INTRA, slices)


def moved_picture():
    """The second in the stream: every macroblock is what stands 8 pixels further right in the first."""
    slices = []
    for _ in range(2):
        bits = Bits().put(8, 5).put(0, 1)
        bits.code("1").code("001").code("000001011").code("0").code("1").code("1")  # 16 half pixels across, none down
        bits.code("1").code("001").code("1").code("1")                              # the same vector: no change
        slices.append(bits)
    return picture(PREDICTED, slices)


def mean_picture():
    """The third in the stream, shown between the two: the mean of both."""
    slices = []
    for _ in range(2):
        bits = Bits().put(8, 5).put(0, 1)
        for _ in range(2):
            bits.code("1").code("10").code("1111")
        slices.append(bits)
    return picture(BIDIRECTIONAL, slices)


def packet(kind, payload):
    return bytes([0, 0, 1, kind]) + struct.pack(">H", len(payload) + 3) + b"\x80\x00\x00" + payload


def program_stream():
    """Two packets of video and a track of sound cut in the middle of its header: one frame of ADPCM, of a constant level, for each channel and turn."""
    def frame(nibble):
        return bytes([0x00, 0x00]) + bytes([nibble * 0x11]) * 14
    header = b"SShd" + struct.pack("<7I", 24, 0x10, RATE, 2, 0x10, 0xFFFFFFFF, 0xFFFFFFFF) + b"SSbd" + struct.pack("<I", 64)
    track = header + frame(1) + frame(2) + frame(3) + frame(4) + b"\xAA" * 16
    pack = b"\0\0\x01\xBA" + b"\x44" + bytes(8) + b"\xF8"
    name = b"\xFF\xA1\0\0"
    return (pack + b"\0\0\x01\xBB\0\x02\0\0" + packet(0xE0, b"first ") + packet(0xBD, name + track[:20]) + packet(0xBE, b"padding")
            + packet(0xBD, b"\xFF\xA2\0\0another track") + pack + packet(0xBD, name + track[20:]) + packet(0xE0, b"second") + b"\0\0\x01\xB9" + b"after")


def sanitizer_options(directory):
    """The options of the sanitizers, or none where Clang comes without their libraries."""
    options = ["-fsanitize=address,undefined", "-fno-sanitize-recover=all"]
    (directory / "empty.cpp").write_text("int main() { return 0; }\n")
    linked = subprocess.run(["clang++", *options, str(directory / "empty.cpp"), "-o", str(directory / "empty")], capture_output=True)
    return options if linked.returncode == 0 else []


@unittest.skipUnless(shutil.which("clang++"), "clang++ is not installed")
class MovieTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        directory = Path(cls.folder.name)
        (directory / "test.cpp").write_text(PROGRAM)
        cls.program = directory / "test"
        subprocess.run(["clang++", "-std=c++20", "-O1", "-Wall", "-Wextra", "-Werror", *sanitizer_options(directory),
                        "-I", str(HOST), str(directory / "test.cpp"), *(str(HOST / f"{module}.cpp") for module in MODULES),
                        "-o", str(cls.program), "-pthread"], check=True)

    def output(self, *arguments):
        return subprocess.run([str(self.program), *arguments], check=True, capture_output=True, text=True).stdout.splitlines()

    def video(self, data, piece=1 << 20):
        path = Path(self.folder.name) / "video"
        path.write_bytes(data)
        return self.output("video", str(path), str(piece))

    def test_pictures_come_in_the_order_they_are_shown(self):
        first = "32x32 50 50 90 90 130 130 170 170 blue 138 red 128"
        moved = "32x32 50 90 90 90 130 170 170 170 blue 138 red 128"
        between = "32x32 50 70 90 90 130 150 170 170 blue 138 red 128"
        stream = sequence() + flat_picture() + moved_picture() + mean_picture()
        self.assertEqual(self.video(stream), [first, between, moved, "error ''"])

    def test_the_stream_may_come_in_any_pieces(self):
        stream = sequence() + flat_picture() + moved_picture() + mean_picture()
        self.assertEqual([self.video(stream, piece) for piece in (1, 7, 64)], [self.video(stream)] * 3)

    def test_a_picture_that_lacks_its_reference_is_left_out(self):
        self.assertEqual(len(self.video(sequence() + mean_picture() + moved_picture() + flat_picture())), 2)

    def test_an_unknown_form_of_video_is_named(self):
        self.assertEqual(self.video(sequence() + picture(INTRA, [], structure=1)), ["error 'a field picture'"])
        self.assertEqual(self.video(sequence(chroma=2) + flat_picture())[-1], "error 'colours that are not 4:2:0'")

    def test_damaged_video_does_no_harm(self):
        stream = bytearray(sequence() + flat_picture() + moved_picture() + mean_picture())
        for place in range(24, len(stream), 3):
            damaged = bytearray(stream)
            damaged[place] ^= 0x5A
            self.video(bytes(damaged))

    def test_a_file_gives_its_video_and_its_sound(self):
        path = Path(self.folder.name) / "movie"
        path.write_bytes(program_stream())
        self.assertEqual(self.output("file", str(path)), ["video first second", f"rate {RATE} frames 56 ended 1", "4096 8192", "4096 8192", "12288 16384",
                                                          "12288 16384"])

    def test_the_sound_keeps_the_time(self):
        self.assertEqual(self.output("sound"), ["before the start 0", "half as loud 1", "played 0.020 waiting 0.080", "held at 0.100",
                                                "goes on to 0.200", "closed 0.000"])

    def test_the_picture_goes_out_in_macroblocks(self):
        white = "80FFFFFF"
        self.assertEqual(self.output("picture"), [f"1 {white}", f"{256 + 16} {white}", "the rest 80000000"])

    def test_the_spoiled_columns_at_the_left_take_the_third(self):
        self.assertEqual(self.output("edge"), ["2 2 2 3", "18 18 18 19"])

    def test_the_ring_of_the_sign_fills(self):
        self.assertEqual(self.output("sign"), ["1 1 1"])

    def test_the_list_of_movies_is_the_programs(self):
        rows = re.findall(r"^\| 0x([0-9A-F]+) \| ([^|]+?) \|", (ROOT / "docs" / "port" / "SLY2_MOVIES.md").read_text(), re.MULTILINE)
        self.assertEqual(len(rows), 46)
        self.assertEqual([self.output("name", number) for number, _ in rows], [[name] for _, name in rows])


if __name__ == "__main__":
    unittest.main()
