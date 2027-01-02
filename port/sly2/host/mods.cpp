// SPDX-License-Identifier: AGPL-3.0-or-later
#include "mods.h"

#include <dlfcn.h>

#include <algorithm>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <map>
#include <set>

#include "common/json.h"
#include "cutscene.h"

struct ot_mod {
    std::string id, folder;
    std::map<std::string, openrac::json::Value> settings;  // the player's value, else the manifest's default
};

namespace sly2::host {
namespace {

namespace json = openrac::json;
namespace fs = std::filesystem;

#if defined(__APPLE__) && defined(__aarch64__)
constexpr const char *kPlatform = "macos-arm64";
#elif defined(__APPLE__)
constexpr const char *kPlatform = "macos-x86_64";
#elif defined(__aarch64__)
constexpr const char *kPlatform = "linux-aarch64";
#else
constexpr const char *kPlatform = "linux-x86_64";
#endif

struct HookPoint {
    std::string signature;
    void **slot;
    void *original;
};

struct PadCallback {
    ot_pad_callback call;
    void *user;
};

std::string escaped(const std::string &text) {
    std::string out;
    for (const char character : text) {
        if (character == '"' || character == '\\') out += '\\';
        if (static_cast<unsigned char>(character) < 0x20) {
            char code[8];
            std::snprintf(code, sizeof code, "\\u%04x", character);
            out += code;
        } else {
            out += character;
        }
    }
    return out;
}

bool valid_id(const std::string &id) {
    if (id.empty() || id.size() > 64 || id.front() == '-' || id.back() == '-') return false;
    return id.find_first_not_of("abcdefghijklmnopqrstuvwxyz0123456789-") == std::string::npos;
}

// A path of the manifest that stays inside the mod's folder.
bool stays_inside(const std::string &path) {
    const fs::path written(path);
    if (written.empty() || written.is_absolute()) return false;
    for (const fs::path &part : written)
        if (part == "..") return false;
    return true;
}

struct CutsceneCallback {
    ot_cutscene_callback call;
    void *user;
};

struct Option {
    std::string off, on;  // the row's two texts
    bool chosen;
    ot_option_callback changed;
    void *user;
};

}  // namespace

struct Mods::Implementation {
    std::string game, version;
    std::map<std::string, HookPoint> hook_points;
    std::vector<std::unique_ptr<ot_mod>> mods;  // the loaded ones: their libraries stay open until the program ends
    std::vector<PadCallback> pad_callbacks;
    std::vector<CutsceneCallback> cutscene_callbacks;
    std::vector<Option> options;
    bool camera_reversed = false;
    std::vector<ModState> states;
    openthievius_api api{};
    bool loading = false;
};

namespace {

Mods::Implementation *g_loader = nullptr;  // the interface's calls carry no table of their own

void api_log(ot_mod *mod, int level, const char *message) {
    const char *kind = level == OT_LOG_ERROR ? "error: " : level == OT_LOG_WARNING ? "warning: " : "";
    std::fprintf(stderr, "mod %s: %s%s\n", mod->id.c_str(), kind, message ? message : "");
}

const char *api_mod_folder(ot_mod *mod) { return mod->folder.c_str(); }

const json::Value *setting(ot_mod *mod, const char *key) {
    const auto found = mod->settings.find(key ? key : "");
    return found == mod->settings.end() ? nullptr : &found->second;
}

int api_setting_bool(ot_mod *mod, const char *key, int fallback) {
    const json::Value *value = setting(mod, key);
    return value ? value->boolean(fallback != 0) : fallback;
}

double api_setting_number(ot_mod *mod, const char *key, double fallback) {
    const json::Value *value = setting(mod, key);
    return value ? value->number(fallback) : fallback;
}

const char *api_setting_string(ot_mod *mod, const char *key, const char *fallback) {
    const json::Value *value = setting(mod, key);
    return value && value->is_string() ? value->string().c_str() : fallback;
}

int api_on_pad(ot_mod *, ot_pad_callback callback, void *user) {
    if (!g_loader->loading) return OT_E_TOO_LATE;
    if (callback) g_loader->pad_callbacks.push_back({callback, user});
    return OT_OK;
}

int api_hook(ot_mod *, const char *name, const char *signature, ot_function replacement, ot_function *original) {
    if (!g_loader->loading) return OT_E_TOO_LATE;
    const auto found = g_loader->hook_points.find(name ? name : "");
    if (found == g_loader->hook_points.end()) return OT_E_UNKNOWN;
    HookPoint &point = found->second;
    if (!signature || point.signature != signature) return OT_E_SIGNATURE;
    if (!replacement || !original) return OT_E_UNKNOWN;
    *original = reinterpret_cast<ot_function>(*point.slot ? *point.slot : point.original);
    *point.slot = reinterpret_cast<void *>(replacement);
    return OT_OK;
}

void *api_symbol(ot_mod *, const char *name) { return name ? dlsym(RTLD_DEFAULT, name) : nullptr; }

int api_add_option(ot_mod *, const char *label, int on, ot_option_callback changed, void *user) {
    if (!g_loader->loading) return OT_E_TOO_LATE;
    if (g_loader->options.size() >= OT_OPTIONS_MOST) return OT_E_FULL;
    const std::string text = label ? label : "";
    g_loader->options.push_back({text + ": Off", text + ": On", on != 0, changed, user});
    return OT_OK;
}

void api_set_camera_reversed(ot_mod *, int reversed) { g_loader->camera_reversed = reversed != 0; }

int api_on_cutscene(ot_mod *, ot_cutscene_callback callback, void *user) {
    if (!g_loader->loading) return OT_E_TOO_LATE;
    if (callback) g_loader->cutscene_callbacks.push_back({callback, user});
    return OT_OK;
}

// Every mod is asked: one that skips wins, and the sign is the fullest and strongest asked for.
CutsceneAnswer ask_mods(unsigned kind, unsigned number, unsigned buttons) {
    CutsceneAnswer answer;
    if (!g_loader) return answer;
    for (const CutsceneCallback &callback : g_loader->cutscene_callbacks) {
        ot_cutscene cutscene{sizeof(ot_cutscene), kind, number, buttons, 0.0f, 0.0f};
        answer.skip |= callback.call(&cutscene, callback.user) != 0;
        answer.held = std::max(answer.held, cutscene.sign_held);
        answer.strength = std::max(answer.strength, cutscene.sign_strength);
    }
    return answer;
}

struct Entry {
    std::string id;
    json::Value settings;
};

// Why the mod cannot be loaded, or empty: then `library` and the mod's settings are filled in.
std::string check(const Mods::Implementation &loader, const Entry &entry, const fs::path &folder, const std::set<std::string> &on,
                  ot_mod &mod, ModState &state, fs::path &library) {
    json::Value manifest;
    std::string error;
    if (!valid_id(entry.id)) return "its id is not lower case letters, digits and hyphens";
    if (!json::parse_file((folder / "openthievius-mod.json").string(), manifest, error)) return error;
    state.version = manifest["version"].string();
    if (manifest["format"].number() != 1) return "its manifest has a format this port does not read";
    if (entry.id == "invert-camera" || entry.id == "skip-movies" || entry.id == "skip-scenes") return "the port has it built in now";
    if (manifest["id"].string() != entry.id) return "its manifest names another id than its folder";
    if (state.version.empty() || manifest["name"].string().empty()) return "its manifest lacks a name or a version";
    const json::Value &discs = manifest["games"][loader.game];
    bool supported = false;
    for (const json::Value &disc : discs.items()) supported |= disc.string() == loader.version;
    if (!supported) return "it is not made for " + loader.game + " " + loader.version;
    const std::string &api = manifest["api"].string();
    int major = 0, minor = 0;
    if (std::sscanf(api.c_str(), "%d.%d", &major, &minor) != 2) return "its manifest does not say which interface it needs";
    if (major != OPENTHIEVIUS_MOD_API_MAJOR || minor > OPENTHIEVIUS_MOD_API_MINOR)
        return "it needs interface " + api + "; this port has " + std::to_string(OPENTHIEVIUS_MOD_API_MAJOR) + "." + std::to_string(OPENTHIEVIUS_MOD_API_MINOR);
    const std::string &path = manifest["plugin"][kPlatform].string();
    if (path.empty()) return std::string("it has no library for ") + kPlatform;
    if (!stays_inside(path)) return "its library's path leaves its folder";
    library = folder / path;
    for (const json::Value &required : manifest["requires"].items()) {
        bool loaded = false;
        for (const auto &other : loader.mods) loaded |= other->id == required["id"].string();
        if (!loaded) return "it needs the mod " + required["id"].string() + ", loaded before it";
    }
    for (const json::Value &conflict : manifest["conflicts"].items())
        if (on.count(conflict["id"].string())) return "it cannot run with the mod " + conflict["id"].string();
    mod.id = entry.id;
    mod.folder = folder.string();
    for (const json::Value &declared : manifest["settings"].items()) {
        const std::string &key = declared["key"].string(), &type = declared["type"].string();
        const json::Value &wanted = declared["default"], &chosen = entry.settings[key];
        bool fits = chosen.type() == wanted.type();
        if (fits && (type == "int" || type == "float")) {
            fits = chosen.number() >= declared["min"].number(chosen.number()) && chosen.number() <= declared["max"].number(chosen.number());
        } else if (fits && type == "choice") {
            fits = false;
            for (const json::Value &choice : declared["choices"].items()) fits |= choice["value"].string() == chosen.string();
        }
        mod.settings[key] = fits ? chosen : wanted;
    }
    return "";
}

void write_status(const Mods::Implementation &loader, const fs::path &path) {
    std::FILE *file = std::fopen(path.string().c_str(), "w");
    if (!file) return;
    std::fprintf(file, "{\n  \"format\": 1,\n  \"game\": \"%s\", \"version\": \"%s\", \"platform\": \"%s\", \"api\": \"%d.%d\",\n  \"mods\": [",
                 loader.game.c_str(), loader.version.c_str(), kPlatform, OPENTHIEVIUS_MOD_API_MAJOR, OPENTHIEVIUS_MOD_API_MINOR);
    const char *between = "\n";
    for (const ModState &state : loader.states) {
        std::fprintf(file, "%s    { \"id\": \"%s\", \"version\": \"%s\", \"state\": \"%s\", \"reason\": \"%s\" }", between,
                     escaped(state.id).c_str(), escaped(state.version).c_str(), state.state.c_str(), escaped(state.reason).c_str());
        between = ",\n";
    }
    std::fprintf(file, "\n  ],\n  \"hook_points\": [");
    between = "";
    for (const auto &[name, point] : loader.hook_points) {
        std::fprintf(file, "%s\"%s\"", between, escaped(name).c_str());
        between = ", ";
    }
    std::fprintf(file, "]\n}\n");
    std::fclose(file);
}

// Opens and loads one checked mod; why it failed, or empty. A failed load leaves no hook and no callback behind.
std::string open_mod(Mods::Implementation &loader, const fs::path &library, std::unique_ptr<ot_mod> &mod) {
    void *handle = dlopen(library.string().c_str(), RTLD_NOW | RTLD_LOCAL);
    if (!handle) return dlerror();
    const auto query = reinterpret_cast<decltype(&openthievius_mod_query)>(dlsym(handle, "openthievius_mod_query"));
    const auto load = reinterpret_cast<decltype(&openthievius_mod_load)>(dlsym(handle, "openthievius_mod_load"));
    std::string reason;
    if (!query || !load) {
        reason = "its library does not export openthievius_mod_query and openthievius_mod_load";
    } else {
        ot_mod_info info{};
        info.size = sizeof info;
        query(&info);
        if (info.api_major != OPENTHIEVIUS_MOD_API_MAJOR || info.api_minor > OPENTHIEVIUS_MOD_API_MINOR)
            reason = "its library was built for another interface";
        else if (!info.id || mod->id != info.id)
            reason = "its library names another id than its manifest";
    }
    if (reason.empty()) {
        std::map<std::string, void *> slots;
        for (const auto &[name, point] : loader.hook_points) slots[name] = *point.slot;
        const std::size_t callbacks = loader.pad_callbacks.size(), cutscenes = loader.cutscene_callbacks.size(), options = loader.options.size();
        const bool camera = loader.camera_reversed;
        loader.loading = true;
        const int result = load(&loader.api, mod.get());
        loader.loading = false;
        if (result == 0) return "";
        for (const auto &[name, point] : loader.hook_points) *point.slot = slots[name];
        loader.pad_callbacks.resize(callbacks);
        loader.cutscene_callbacks.resize(cutscenes);
        loader.options.resize(options);
        loader.camera_reversed = camera;
        reason = "its load returned " + std::to_string(result);
    }
    dlclose(handle);
    return reason;
}

}  // namespace

Mods::Mods(std::string game, std::string version) : m_implementation(std::make_unique<Implementation>()) {
    Implementation &loader = *m_implementation;
    loader.game = std::move(game);
    loader.version = std::move(version);
    loader.api = {sizeof(openthievius_api), OPENTHIEVIUS_MOD_API_MAJOR, OPENTHIEVIUS_MOD_API_MINOR, loader.game.c_str(), loader.version.c_str(),
                  api_log, api_mod_folder, api_setting_bool, api_setting_number, api_setting_string, api_on_pad, api_hook, api_symbol,
                  api_add_option, api_set_camera_reversed, api_on_cutscene};
    g_loader = &loader;
}

Mods::~Mods() {
    if (g_loader != m_implementation.get()) return;
    g_loader = nullptr;
    set_cutscene_judge(nullptr);
}

void Mods::add_hook_point(const std::string &name, const std::string &signature, void **slot, void *original) {
    m_implementation->hook_points[name] = {signature, slot, original};
}

bool Mods::load(const std::string &list, std::string &error) {
    Implementation &loader = *m_implementation;
    std::error_code ignored;
    if (!fs::exists(list, ignored)) return true;
    json::Value document;
    if (!json::parse_file(list, document, error)) return false;
    if (document["format"].number() != 1) {
        error = list + " has a format this port does not read";
        return false;
    }
    std::vector<Entry> entries;
    std::set<std::string> on;
    for (const json::Value &item : document["mods"].items()) {
        const std::string &id = item["id"].string();
        if (item["enabled"].boolean() && on.insert(id).second) entries.push_back({id, item["settings"]});
    }
    const fs::path beside = fs::absolute(list).parent_path();
    for (const Entry &entry : entries) {
        ModState state{entry.id, "", "refused", ""};
        auto mod = std::make_unique<ot_mod>();
        fs::path library;
        state.reason = check(loader, entry, beside / entry.id, on, *mod, state, library);
        if (state.reason.empty()) {
            state.reason = open_mod(loader, library, mod);
            state.state = state.reason.empty() ? "loaded" : "failed";
            if (state.reason.empty()) loader.mods.push_back(std::move(mod));
        }
        std::fprintf(stderr, "mod %s %s: %s%s%s\n", state.id.c_str(), state.version.c_str(), state.state.c_str(),
                     state.reason.empty() ? "" : ", ", state.reason.c_str());
        loader.states.push_back(std::move(state));
    }
    write_status(loader, beside / "status.json");
    if (!loader.cutscene_callbacks.empty()) set_cutscene_judge(ask_mods);
    return true;
}

const std::vector<ModState> &Mods::states() const { return m_implementation->states; }

bool Mods::reads_pad() const { return !m_implementation->pad_callbacks.empty(); }

float mod_camera_pan_sign() { return g_loader && g_loader->camera_reversed ? -1.0f : 1.0f; }

int mod_option_count() { return g_loader ? static_cast<int>(g_loader->options.size()) : 0; }

bool mod_option_chosen(int row) { return row >= 0 && row < mod_option_count() && g_loader->options[row].chosen; }

const char *mod_option_text(int row, bool on) {
    if (row < 0 || row >= mod_option_count()) return nullptr;
    return (on ? g_loader->options[row].on : g_loader->options[row].off).c_str();
}

void choose_mod_option(int row, bool on) {
    if (row < 0 || row >= mod_option_count() || g_loader->options[row].chosen == on) return;
    Option &option = g_loader->options[row];
    option.chosen = on;
    if (option.changed) option.changed(on, option.user);
}

void Mods::change_pad(openrac::platform::Pad &pad) {
    ot_pad seen{sizeof(ot_pad), static_cast<uint32_t>(static_cast<uint16_t>(~pad.buttons)), pad.left_x, pad.left_y, pad.right_x, pad.right_y};
    for (const PadCallback &callback : m_implementation->pad_callbacks) callback.call(&seen, callback.user);
    const uint32_t before = static_cast<uint16_t>(~pad.buttons);
    for (int bit = 0; bit < 16; bit++) {
        // only what a mod changed: a button the player presses keeps its own pressure
        if (((seen.buttons ^ before) >> bit & 1) != 0) pad.set(static_cast<openrac::platform::Button>(1u << bit), (seen.buttons >> bit & 1) != 0);
    }
    pad.left_x = seen.left_x;
    pad.left_y = seen.left_y;
    pad.right_x = seen.right_x;
    pad.right_y = seen.right_y;
}

}  // namespace sly2::host
