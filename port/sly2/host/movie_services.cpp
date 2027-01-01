// SPDX-License-Identifier: AGPL-3.0-or-later
// CMpeg::Execute on a host.
//
// The game's own takes a movie apart with the SDK's MPEG library, decodes it with the console's picture decoder (the IPU) and sends its sound to the
// sound module's memory by DMA. A host has none of the three: movie_file.h, mpeg2_decoder.h and the mixer (sound_mixer.h) stand in for them. The rest is
// the game's: the queue (FPlayQueuedMovies), the controller and the card in the meantime, the silence around a movie (CMpegAudio::Init and Close), the
// packets that upload and draw a picture (UploadMovieFrame, DrawMpegFrame, with the subtitles) and the thread that shows them (MpegDisplayThread).
//
// The thread shows each picture for two vertical blanks. That is a little faster than the movie (60 instead of 59.94 a second) and wrong at another
// rate, so the sound keeps the time: a picture that is early waits, one that is late is left out.
//
// On the console only the first movies can be skipped, and only once they have been seen. That stays, and Start held for a second skips every movie.

#include "movie_services.h"

#include <algorithm>
#include <chrono>
#include <cstdio>
#include <memory>
#include <string>
#include <vector>

#include "alloc.h"
#include "cd_services.h"
#include "clock.h"
#include "cmpeg.h"
#include "joy.h"
#include "kernel.h"
#include "memcard.h"
#include "mpeg2_decoder.h"
#include "movie_file.h"
#include "movie_names.h"
#include "movie_picture.h"
#include "sound_mixer.h"
#include "stackframe.h"

void UpdateSave(SAVE* save);

extern "C" {
void DrawMpegFrame(CMpeg* mpeg);
int FJoyButtonPressed(JOY* joy, int buttons);
void* AllocateZeroedBackMemory(ALLOCREQ* request);
void UpdateCd__Fv();
void UpdateJoy__FP3JOY(JOY* joy);
void UploadMovieFrame(CMpeg* mpeg);
extern JOY g_joy;
extern SAVE g_save;
extern int g_fMpegSkipUnlocked;  // set once the developer's logo has played
extern int D_002C0268;           // set: every movie can be skipped
extern int g_2bd4c0;             // the disc check's state
extern int g_2dedbc;             // what the vertical blank does to the display
extern MOVIE RO_002A3968;
extern MOVIE RO_002A39A8;
}

namespace {

using Seconds = std::chrono::duration<double>;

constexpr int kBufferBytes = 0x41FC00, kBufferAlignment = 0x40, kPicturePlace = 0x285A80, kMostMacroblocks = 0x5CD;  // CMpeg::pbBuffer
constexpr int kDisplayOff = 0, kDisplayFlipsInVblank = 3;       // g_2dedbc
constexpr int kDisplayIdle = 0, kDisplayUploading = 1;          // CMpeg::pending
constexpr int kDiscReady = 3;
constexpr int kSkipButtons = 0x91F;  // what skips a movie of the start that has been seen
constexpr int kSectorBytes = 2048, kSectorsAtOnce = 32, kFirstSector = 0xCA0;
constexpr double kSecondsOfSoundAhead = 0.5;
constexpr double kSecondsToSkip = 1.0, kSecondsOfSign = 2.5, kSecondsOfFade = 0.4;
constexpr int kWaitMicroseconds = 1000;

bool g_play = true;
sly2::host::SoundMixer* g_mixer = nullptr;

// A movie on the disc, read as it is needed.
class Movie {
public:
    Movie(std::uint32_t sector, std::uint32_t bytes) : m_sector(sector), m_left(bytes) {}

    std::shared_ptr<const sly2::host::VideoPicture> next_picture() {
        for (;;) {
            auto picture = m_decoder.next();
            if (picture || m_finished) return picture;
            read();
        }
    }
    void read_ahead() {
        while (!m_finished && g_mixer != nullptr && m_file.sound_rate() != 0 && g_mixer->movie_seconds_waiting() < kSecondsOfSoundAhead) read();
    }
    bool silent() const { return g_mixer == nullptr || m_file.sound_rate() == 0; }
    double seconds_a_picture() const { return 1.0 / m_decoder.pictures_a_second(); }
    const std::string& error() const { return m_decoder.error(); }

private:
    void read() {
        const std::uint32_t sectors = std::min<std::uint32_t>(kSectorsAtOnce, (m_left + kSectorBytes - 1) / kSectorBytes);
        if (sectors == 0 || m_file.ended() || sly2_host_cd_read_sectors(m_sector, sectors, m_buffer.data()) == 0) {
            m_decoder.finish();
            if (g_mixer != nullptr) g_mixer->finish_movie_sound();
            m_finished = true;
            return;
        }
        const std::uint32_t bytes = std::min<std::uint32_t>(sectors * kSectorBytes, m_left);
        m_sector += sectors;
        m_left -= bytes;
        m_file.feed(m_buffer.data(), bytes);
        m_decoder.feed(m_file.video().data(), m_file.video().size());
        m_file.video().clear();
        if (g_mixer != nullptr && m_file.sound_rate() != 0) g_mixer->add_movie_sound(m_file.sound_rate(), m_file.samples());
        m_file.samples().clear();
    }

    std::uint32_t m_sector, m_left;
    bool m_finished = false;
    std::vector<std::uint8_t> m_buffer = std::vector<std::uint8_t>(kSectorsAtOnce * kSectorBytes);
    sly2::host::MovieFile m_file;
    sly2::host::Mpeg2Decoder m_decoder;
};

// Start held down, and the sign that tells of it, which any button brings up.
class SkipSign {
public:
    // True when Start has been held long enough. A press from before the movie does not count.
    bool update(unsigned buttons) {
        const auto now = std::chrono::steady_clock::now();
        const unsigned pressed = buttons & ~m_buttons;
        m_buttons = buttons;
        if (pressed != 0) m_shown = now;
        if ((buttons & JOYBTN_Start) == 0) m_holding = false;
        if ((pressed & JOYBTN_Start) != 0) {
            m_holding = true;
            m_since = now;
        }
        m_held = m_holding ? static_cast<float>(Seconds(now - m_since).count() / kSecondsToSkip) : 0.0f;
        if (m_holding) m_shown = now;
        return m_held >= 1.0f;
    }
    void draw(sly2::host::MoviePixels& pixels) const {
        const double left = kSecondsOfSign - Seconds(std::chrono::steady_clock::now() - m_shown).count();
        if (left > 0) sly2::host::draw_skip_sign(pixels, m_held, static_cast<float>(std::min(1.0, left / kSecondsOfFade)));
    }

private:
    unsigned m_buttons = ~0u;
    bool m_holding = false;
    float m_held = 0.0f;
    std::chrono::steady_clock::time_point m_since, m_shown;
};

// the words of a record hide each other
std::uint32_t first_sector(const MOVIE& record) { return static_cast<std::uint32_t>(record.field_0x0 ^ record.field_0x34) + kFirstSector; }
std::uint32_t byte_size(const MOVIE& record) { return static_cast<std::uint32_t>(record.field_0x4 ^ record.field_0x3C); }
unsigned number_of(const MOVIE& record) { return static_cast<unsigned>(record.field_0x8 ^ record.field_0x38); }

bool same_movie(const MOVIE& left, const MOVIE& right) { return number_of(left) == number_of(right); }

bool may_skip_at_once(const MOVIE& movie) {
    return D_002C0268 != 0 || (g_fMpegSkipUnlocked != 0 && (same_movie(movie, RO_002A3968) || same_movie(movie, RO_002A39A8)));
}

void wait_a_moment() { func_00235518(kWaitMicroseconds); }

struct Outcome {
    bool skipped = false;
    int shown = 0, left_out = 0;
};

// Plays the movie to its end or until it is skipped.
Outcome play(CMpeg& mpeg, const MOVIE& record, Movie& movie) {
    Outcome outcome;
    sly2::host::MoviePixels pixels;
    SkipSign sign;
    const auto started = std::chrono::steady_clock::now();
    for (int number = 0;; ++number) {
        const auto picture = movie.next_picture();
        if (!picture) return outcome;
        movie.read_ahead();
        MarkClockTick__FP5CLOCK(&g_2dded0, 1);
        UpdateJoy__FP3JOY(&g_joy);
        if (g_save.pslotCur == 0) UpdateSave(&g_save);
        if (sign.update(static_cast<unsigned>(g_joy.grfbtnLatest)) || (may_skip_at_once(record) && FJoyButtonPressed(&g_joy, kSkipButtons) != 0)) {
            outcome.skipped = true;
            return outcome;
        }
        UpdateCd__Fv();
        if (g_2bd4c0 != kDiscReady) return outcome;

        const double length = movie.seconds_a_picture(), due = number * length;
        const auto clock = [&] { return movie.silent() ? Seconds(std::chrono::steady_clock::now() - started).count() : g_mixer->movie_seconds_played(); };
        if (outcome.shown != 0 && clock() > due + 1.5 * length) {
            ++outcome.left_out;
            continue;
        }
        while (outcome.shown != 0 && clock() < due - length) {
            movie.read_ahead();
            wait_a_moment();
        }
        // the packet of the picture before reads the buffer until it is uploaded
        while (mpeg.pending == kDisplayUploading) wait_a_moment();
        sly2::host::convert_colours(*picture, pixels);
        if (pixels.width * pixels.height > kMostMacroblocks * 256) return outcome;
        sign.draw(pixels);
        sly2::host::write_macroblocks(pixels, mpeg.pbBuffer + kPicturePlace);
        mpeg.uFrame = pixels.width;
        mpeg.vFrame = pixels.height;
        mpeg.tPicture = g_2dded0.tReal;
        UploadMovieFrame(&mpeg);
        DrawMpegFrame(&mpeg);
        while (mpeg.pending != kDisplayIdle) wait_a_moment();
        SignalSema(mpeg.sema);
        if (outcome.shown == 0 && g_mixer != nullptr) g_mixer->start_movie_sound();
        ++outcome.shown;
    }
}

}  // namespace

namespace sly2::host {
void set_movie_mixer(SoundMixer* mixer) { g_mixer = mixer; }

std::string describe_movie(const MOVIE& record) {
    char text[160];
    std::snprintf(text, sizeof text, "%s (sector %u, number 0x%X)", movie_name(number_of(record)), first_sector(record), number_of(record));
    return text;
}
}  // namespace sly2::host

void sly2_host_movies_play(int play) { g_play = play != 0; }

void Execute__5CMpeg(CMpeg* mpeg, MOVIE* movie) {
    if (!g_play || movie == nullptr || byte_size(*movie) == 0) {
        mpeg->fSkippable = 0;
        return;
    }
    std::fprintf(stderr, "movie: %s\n", sly2::host::describe_movie(*movie).c_str());
    CSTACKFRAME frame;
    CStackFrame_Construct(&frame);
    ALLOCREQ request{kBufferBytes, kBufferAlignment};
    mpeg->pbBuffer = static_cast<u8*>(AllocateZeroedBackMemory(&request));
    Movie file(first_sector(*movie), byte_size(*movie));
    mpeg->pbas = reinterpret_cast<CBinaryAsyncStream*>(&file);  // only compared with 0: a movie plays (IsMoviePlaying)
    mpeg->tPicture = 0;
    mpeg->audio.Init();
    g_2dedbc = kDisplayOff;

    const Outcome outcome = play(*mpeg, *movie, file);
    std::fprintf(stderr, "movie: %s after %d pictures, %d left out\n", outcome.skipped ? "skipped" : "ended", outcome.shown, outcome.left_out);

    if (outcome.skipped) mpeg->fSkippable = 0;
    if (!file.error().empty()) {
        std::fprintf(stderr, "movie: stopped at %s\n", file.error().c_str());
        mpeg->fSkippable = 0;  // not again and again
    }
    if (same_movie(*movie, RO_002A39A8)) g_fMpegSkipUnlocked = 1;
    mpeg->pbas = nullptr;
    mpeg->tPicture = 0;
    mpeg->audio.Reset();
    mpeg->audio.Close();
    while (mpeg->pending != kDisplayIdle) wait_a_moment();
    g_2dedbc = kDisplayFlipsInVblank;
    mpeg->pbBuffer = nullptr;
    CStackFrame_Destructor(&frame, 2);
}
