/* SPDX-License-Identifier: AGPL-3.0-or-later */
/* The movie player on a host (movie_services.cpp): CMpeg::Execute, which plays one movie of the queue. The build leaves out the game's own
   object that defines the function because its name is listed here (port/tools/sly2_host_build.py). The game's own FPlayQueuedMovies calls it. C and C++. */
#ifndef SLY2_HOST_MOVIE_SERVICES_H
#define SLY2_HOST_MOVIE_SERVICES_H

#ifdef __cplusplus
extern "C" {
#endif

struct CMpeg;
struct MOVIE;

/* the port's control: 0 passes every movie over, as if it had been skipped at once (1 at the start) */
void sly2_host_movies_play(int play);

void Execute__5CMpeg(struct CMpeg *mpeg, struct MOVIE *movie);

#ifdef __cplusplus
}

#include <string>

namespace sly2::host {
class SoundMixer;
std::string describe_movie(const MOVIE& record); /* its name (movie_names.h), its sector and its number */
void set_movie_mixer(SoundMixer* mixer); /* what plays the movies' sound; without one they are silent */
}
#endif

#endif
