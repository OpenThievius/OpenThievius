// SPDX-License-Identifier: AGPL-3.0-or-later
// The movies of the US disc, named by us from what they show: see movie_names.h. The titles are those that the movies show.

#include "movie_names.h"

namespace sly2::host {

namespace {

struct Movie {
    unsigned number;
    const char* name;
};

constexpr Movie kMovies[] = {
    {0x7D4, "Bonus: the television advert"},
    {0x7D5, "Credits"},
    {0x7D6, "Episode 1, first briefing"},
    {0x7D7, "Episode 1, second briefing"},
    {0x7D8, "Episode 1, third briefing: Operation: Thunder Beak"},
    {0x7D9, "Episode 1, opening: The Black Chateau"},
    {0x7DA, "Episode 1, ending"},
    {0x7DB, "Episode 2, first briefing"},
    {0x7DC, "Episode 2, second briefing"},
    {0x7DD, "Episode 2, third briefing: Operation: Hippo Drop"},
    {0x7DE, "Episode 2, opening: A Starry Eyed Encounter"},
    {0x7DF, "Episode 2, ending"},
    {0x7E0, "Episode 3, first briefing"},
    {0x7E1, "Episode 3, second briefing"},
    {0x7E2, "Episode 3, third briefing: Operation: Wet Tiger"},
    {0x7E3, "Episode 3, opening: The Predator Awakes"},
    {0x7E4, "Episode 3, ending"},
    {0x7E5, "Episode 4, first briefing"},
    {0x7E6, "Episode 4, second briefing"},
    {0x7E7, "Episode 4, opening: Jailbreak"},
    {0x7E8, "Episode 4, ending"},
    {0x7E9, "Episode 5, first briefing"},
    {0x7EA, "Episode 5, second briefing"},
    {0x7EB, "Episode 5, third briefing"},
    {0x7EC, "Episode 5, opening: A Tangled Web"},
    {0x7ED, "Episode 5, ending"},
    {0x7EE, "Episode 6, first briefing"},
    {0x7EF, "Episode 6, second briefing"},
    {0x7F0, "Episode 6, third briefing: Operation: \"Choo-Choo\""},
    {0x7F1, "Episode 6, opening: He Who Tames the Iron Horse"},
    {0x7F2, "Episode 6, ending"},
    {0x7F3, "Episode 7, first briefing"},
    {0x7F4, "Episode 7, second briefing"},
    {0x7F5, "Episode 7, third briefing"},
    {0x7F6, "Episode 7, opening: Menace from the North, Eh!"},
    {0x7F7, "Episode 7, ending"},
    {0x7F8, "Episode 8, first briefing"},
    {0x7F9, "Episode 8, second briefing"},
    {0x7FA, "Episode 8, opening: Anatomy for Disaster"},
    {0x7FB, "Episode 8, ending"},
    {0x801, "Bonus: the making of the game"},
    {0x802, "Bonus: the presenter in Paris"},
    {0x806, "Prologue, ending: the title sequence"},
    {0x808, "Start: the publisher presents"},
    {0x80A, "Start: the developer's logo"},
    {0x80B, "Bonus: the gang's introduction"},
};

}  // namespace

const char* movie_name(unsigned number) {
    for (const Movie& movie : kMovies) {
        if (movie.number == number) return movie.name;
    }
    return "an unknown movie";
}

}  // namespace sly2::host
