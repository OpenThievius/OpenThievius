// SPDX-License-Identifier: AGPL-3.0-or-later
// What each movie of the US disc shows, by the number in its record (docs/port/SLY2_MOVIES.md): the disc has no names for them.
#ifndef SLY2_HOST_MOVIE_NAMES_H
#define SLY2_HOST_MOVIE_NAMES_H

namespace sly2::host {

const char* movie_name(unsigned number);  // "an unknown movie" for a number the disc does not have

}  // namespace sly2::host
#endif
