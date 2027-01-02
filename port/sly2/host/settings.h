// SPDX-License-Identifier: AGPL-3.0-or-later
// The port's own settings, which the game's save has no variable for: a text file of `name value` lines, which the launcher writes too
// (launcher/src/changes.rs: the same names and defaults). Without a file they last as long as the program.
#pragma once

#include <string>

namespace sly2::host {

struct Settings {
    bool camera_reversed = false;  // the right stick turns the camera the other way, left and right only
    bool skip_movies = true;       // Start held for a second skips any movie
    bool skip_scenes = true;       // Start held for a second skips a scripted binocucom scene
    bool widescreen = false;      // a 16:9 picture with more of the world at the sides
};

Settings &settings();
void open_settings(const std::string &path);  // reads the file, if there is one, and stores there from now on
bool store_settings();                        // false when the file could not be written

}  // namespace sly2::host
