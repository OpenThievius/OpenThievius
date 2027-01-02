// SPDX-License-Identifier: AGPL-3.0-or-later
#include "settings.h"

#include <filesystem>
#include <fstream>

namespace sly2::host {
namespace {
std::string g_path;
}

Settings &settings() {
    static Settings current;
    return current;
}

void open_settings(const std::string &path) {
    g_path = path;
    std::ifstream file(path);
    std::string name;
    int value = 0;
    while (file >> name >> value) {
        if (name == "camera_reversed") settings().camera_reversed = value != 0;
        if (name == "skip_movies") settings().skip_movies = value != 0;
        if (name == "skip_scenes") settings().skip_scenes = value != 0;
        if (name == "widescreen") settings().widescreen = value != 0;
    }
}

bool store_settings() {
    if (g_path.empty()) return true;
    std::error_code error;
    std::filesystem::create_directories(std::filesystem::path(g_path).parent_path(), error);
    const std::string written = g_path + ".new";
    {
        std::ofstream file(written);
        file << "camera_reversed " << settings().camera_reversed << "\n"
             << "skip_movies " << settings().skip_movies << "\n"
             << "skip_scenes " << settings().skip_scenes << "\n"
             << "widescreen " << settings().widescreen << "\n";
        if (!file.flush()) return false;
    }
    std::filesystem::rename(written, g_path, error);
    return !error;
}

}  // namespace sly2::host
