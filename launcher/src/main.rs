// SPDX-License-Identifier: AGPL-3.0-or-later
mod backups;
mod builder;
mod bundle;
mod changes;
mod config;
mod disc;
mod downloads;
mod folders;
mod library;
mod logs;
mod mods;
mod port;
mod saves;
mod shortcut;
mod steam;
mod update;

use backups::{Backup, Part};
use changes::Change;
use config::{DisplayMode, InstalledVersion, LauncherConfig, Preferences, PutOff};
use disc::{FoundVersion, ScanEvent, VersionDefinition};
use downloads::{Offer, Published};
use folders::{Entry, Listing};
use logs::LogsSummary;
use mods::Mod;
use port::Launch;
use saves::SavesSummary;
use serde::Serialize;
use std::{
    collections::BTreeMap,
    path::{Path, PathBuf},
    sync::{
        Arc, Mutex,
        atomic::{AtomicBool, Ordering},
        mpsc,
    },
    thread,
    time::{SystemTime, UNIX_EPOCH},
};
use tauri::{AppHandle, Emitter, Manager, State};
use tauri_plugin_updater::{Update, UpdaterExt};
use update::Channel;

struct Core {
    data_root: PathBuf,
    config: LauncherConfig,
    definitions: Vec<VersionDefinition>,
    startup_status: Option<String>,
    /// Where the launcher's package keeps its files.
    resources: PathBuf,
}

#[derive(Clone)]
struct LauncherState {
    core: Arc<Mutex<Core>>,
    scan_running: Arc<AtomicBool>,
    setup_running: Arc<AtomicBool>,
    build: Arc<Mutex<Option<Build>>>,
    game_running: Arc<AtomicBool>,
    /// The release that was found, for its installation.
    update: Arc<Mutex<Option<Update>>>,
    /// The mods that can be downloaded, once they were asked for.
    published: Arc<Mutex<Option<Vec<Published>>>>,
    /// The game asked for on the command line, until the window has taken it.
    play: Arc<Mutex<Option<String>>>,
}

/// The build that runs: its process and whether the user stopped it.
struct Build {
    process: u32,
    stopped: bool,
}

#[derive(Serialize)]
struct AppSnapshot {
    data_root: PathBuf,
    config: LauncherConfig,
    versions: Vec<VersionDefinition>,
    installed_versions: Vec<String>,
    port_versions: Vec<String>,
    saves: BTreeMap<String, SavesSummary>,
    logs: BTreeMap<String, LogsSummary>,
    backups: BTreeMap<String, Vec<Backup>>,
    storage: BTreeMap<String, Vec<Part>>,
    /// The program that plays each game: the one the user chose, the one the launcher came with, or the one compiled here.
    programs: BTreeMap<String, PathBuf>,
    /// The games whose program the launcher came with: they need no compiler.
    included: Vec<String>,
    /// The mods of each game whose port loads any.
    mods: BTreeMap<String, Vec<Mod>>,
    /// What each game's port does differently that can be switched.
    changes: BTreeMap<String, Vec<Change>>,
    startup_status: Option<String>,
    /// The channel that updates come from.
    update_channel: Channel,
    /// Whether this launcher can replace itself.
    self_updates: bool,
    /// Whether the player has a controller at hand from the start, and no mouse.
    handheld: bool,
}

#[derive(Serialize)]
struct UpdateOffer {
    version: String,
    notes: String,
    /// The channel the user changed to, when the release is from there: it can be older than this launcher.
    switch_to: Option<Channel>,
    /// Whether the user is asked at once, and not only shown that there is one.
    ask: bool,
}

#[derive(Clone, Serialize)]
struct UpdateProgress {
    downloaded: usize,
    total: Option<u64>,
}

#[derive(Clone, Serialize)]
struct ScanFinished {
    inspected: usize,
    errors: Vec<String>,
    found_count: usize,
}

#[derive(Clone, Serialize)]
struct SetupProgress {
    game_id: String,
    version_id: String,
    message: String,
}

#[derive(Clone, Serialize)]
struct SetupFinished {
    game_id: String,
    version_id: String,
    success: bool,
    message: String,
    installed: Option<InstalledVersion>,
}

#[derive(Clone, Serialize)]
struct LaunchFinished {
    game_id: String,
    success: bool,
    message: String,
}

#[derive(Clone, Serialize)]
struct BuildProgress {
    game_id: String,
    step: Option<String>,
    percent: Option<u8>,
    line: Option<String>,
}

#[derive(Clone, Serialize)]
struct BuildFinished {
    game_id: String,
    success: bool,
    stopped: bool,
    message: String,
}

const GAMES: [&str; 3] = ["sly1", "sly2", "sly3"];

fn program_of(core: &Core, game_id: &str) -> Option<PathBuf> {
    core.config
        .game_ports
        .get(game_id)
        .cloned()
        .into_iter()
        .chain([
            // Before one compiled here earlier: it is updated with the launcher, and that one is not.
            builder::included_program(&core.resources, game_id),
            builder::built_program(&core.data_root, game_id),
        ])
        .find(|program| program.is_file())
}

#[tauri::command]
fn get_state(app: AppHandle, state: State<'_, LauncherState>) -> Result<AppSnapshot, String> {
    let mut core = state.core.lock().map_err(lock_error)?;
    let mut changed = false;
    let definitions = core.definitions.clone();
    for definition in &definitions {
        let key = version_key(&definition.game_id, &definition.id);
        let current_is_valid = core.config.installed.get(&key).is_some_and(|installed| {
            disc::boot_executable_matches(&installed.executable, definition)
        });
        if !current_is_valid {
            let executable = core
                .data_root
                .join(&definition.game_id)
                .join(&definition.id)
                .join("boot.elf");
            if disc::boot_executable_matches(&executable, definition) {
                let image = core
                    .config
                    .installed
                    .get(&key)
                    .map(|installed| installed.image.clone())
                    .unwrap_or_default();
                core.config
                    .installed
                    .insert(key, InstalledVersion { image, executable });
                changed = true;
            }
        }
    }
    if changed {
        config::save(&core.data_root, &core.config).map_err(|error| error.to_string())?;
    }
    let installed_versions = core
        .config
        .installed
        .iter()
        .filter_map(|(key, installed)| {
            core.definitions
                .iter()
                .find(|version| version_key(&version.game_id, &version.id) == *key)
                .filter(|version| disc::boot_executable_matches(&installed.executable, version))
                .map(|_| key.clone())
        })
        .collect();
    let port_versions = core
        .definitions
        .iter()
        .filter(|version| port::runs_version(&version.game_id, &version.id))
        .map(|version| version_key(&version.game_id, &version.id))
        .collect();
    // An image that is gone is not offered; the settings keep it, as its drive may come back.
    let mut config = core.config.clone();
    for installed in config.installed.values_mut() {
        if !installed.image.is_file() {
            installed.image = PathBuf::new();
        }
    }
    Ok(AppSnapshot {
        data_root: core.data_root.clone(),
        programs: GAMES
            .iter()
            .filter_map(|game| Some(((*game).to_owned(), program_of(&core, game)?)))
            .collect(),
        included: GAMES
            .iter()
            .filter(|game| builder::included_program(&core.resources, game).is_file())
            .map(|game| (*game).to_owned())
            .collect(),
        mods: GAMES
            .iter()
            .filter(|game| mods::supported(game))
            .map(|game| {
                let settings = core.config.mods.get(*game).cloned().unwrap_or_default();
                let folder = mods::folder(&core.data_root, game);
                ((*game).to_owned(), mods::list(&folder, &settings))
            })
            .collect(),
        config,
        versions: core.definitions.clone(),
        installed_versions,
        port_versions,
        saves: GAMES
            .map(|game| {
                let folder = core.data_root.join(game).join("saves");
                (game.to_owned(), saves::summary(&folder))
            })
            .into(),
        logs: GAMES
            .map(|game| {
                let folder = logs::folder(&core.data_root, game);
                (game.to_owned(), logs::summary(&folder))
            })
            .into(),
        backups: GAMES
            .map(|game| {
                let folder = core.data_root.join(game);
                (game.to_owned(), backups::list(&folder))
            })
            .into(),
        storage: GAMES
            .map(|game| {
                let folder = core.data_root.join(game);
                (game.to_owned(), backups::storage(&folder))
            })
            .into(),
        changes: GAMES
            .map(|game| {
                let folder = core.data_root.join(game);
                (game.to_owned(), changes::list(game, &folder))
            })
            .into(),
        startup_status: core.startup_status.clone(),
        update_channel: chosen_channel(&app, &core.config),
        self_updates: update::supported(),
        handheld: folders::on_handheld(),
    })
}

fn chosen_channel(app: &AppHandle, config: &LauncherConfig) -> Channel {
    config
        .update_channel
        .unwrap_or_else(|| Channel::of(&app.package_info().version))
}

fn seconds_now() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_secs()
}

#[tauri::command]
fn set_update_channel(channel: Channel, state: State<'_, LauncherState>) -> Result<(), String> {
    let mut core = state.core.lock().map_err(lock_error)?;
    core.config.update_channel = Some(channel);
    core.config.update_put_off = None;
    config::save(&core.data_root, &core.config).map_err(|error| error.to_string())
}

#[tauri::command]
fn set_preferences(
    preferences: Preferences,
    state: State<'_, LauncherState>,
) -> Result<(), String> {
    let mut core = state.core.lock().map_err(lock_error)?;
    core.config.preferences = preferences;
    config::save(&core.data_root, &core.config).map_err(|error| error.to_string())
}

/// The game a shortcut asked for with `--play`, once.
#[tauri::command]
fn take_play_request(state: State<'_, LauncherState>) -> Result<Option<String>, String> {
    Ok(state.play.lock().map_err(lock_error)?.take())
}

#[tauri::command]
fn put_off_update(version: String, state: State<'_, LauncherState>) -> Result<(), String> {
    let mut core = state.core.lock().map_err(lock_error)?;
    core.config.update_put_off = Some(PutOff {
        version,
        at: seconds_now(),
    });
    config::save(&core.data_root, &core.config).map_err(|error| error.to_string())
}

/// Looks for a release on the chosen channel, and keeps it for `install_update`.
#[tauri::command]
async fn check_update(
    app: AppHandle,
    state: State<'_, LauncherState>,
) -> Result<Option<UpdateOffer>, String> {
    let (channel, put_off) = {
        let core = state.core.lock().map_err(lock_error)?;
        (
            chosen_channel(&app, &core.config),
            core.config.update_put_off.clone(),
        )
    };
    let manifest = channel
        .manifest()
        .parse()
        .map_err(|error| format!("The address of the updates is wrong: {error}"))?;
    let found = app
        .updater_builder()
        .version_comparator(move |current, release| {
            update::offered(&current, &release.version, channel)
        })
        .endpoints(vec![manifest])
        .and_then(|builder| builder.build())
        .map_err(|error| update::check_error(&error))?
        .check()
        .await
        .map_err(|error| update::check_error(&error))?;
    let offer = found.as_ref().map(|found| UpdateOffer {
        version: found.version.clone(),
        notes: found.body.clone().unwrap_or_default(),
        switch_to: (channel != Channel::of(&app.package_info().version)).then_some(channel),
        ask: update::asks(&found.version, put_off.as_ref(), seconds_now()),
    });
    *state.update.lock().map_err(lock_error)? = found;
    Ok(offer)
}

/// What must end before the launcher is replaced or its data is moved. `action` completes "before …".
fn refuse_while_busy(state: &LauncherState, action: &str) -> Result<(), String> {
    if state.game_running.load(Ordering::Acquire) {
        return Err(format!("Close the game before {action}."));
    }
    if state.build.lock().map_err(lock_error)?.is_some()
        || state.setup_running.load(Ordering::Acquire)
    {
        return Err(format!("Wait for the game to be ready before {action}."));
    }
    Ok(())
}

/// Downloads the release that was found, puts it in this launcher's place and starts it.
#[tauri::command]
async fn install_update(app: AppHandle, state: State<'_, LauncherState>) -> Result<(), String> {
    if !update::supported() {
        return Err("Only the AppImage can replace itself.".to_owned());
    }
    refuse_while_busy(&state, "updating")?;
    let update = state
        .update
        .lock()
        .map_err(lock_error)?
        .clone()
        .ok_or_else(|| "Look for updates first.".to_owned())?;
    let mut downloaded = 0;
    let package = update
        .download(
            |bytes, total| {
                downloaded += bytes;
                let _ = app.emit("update-progress", UpdateProgress { downloaded, total });
            },
            || (),
        )
        .await
        .map_err(|error| {
            format!(
                "Could not download the update: {}",
                update::with_causes(&error)
            )
        })?;
    // Data that is being moved holds this lock: the new launcher starts once that is done.
    let _core = state.core.lock().map_err(lock_error)?;
    // A game can have been started during the download.
    refuse_while_busy(&state, "updating")?;
    update
        .install(package)
        .map_err(|error| format!("Could not install the update: {error}"))?;
    app.restart()
}

#[tauri::command]
fn save_disc_folder(path: String, state: State<'_, LauncherState>) -> Result<(), String> {
    let folder = PathBuf::from(path);
    if !folder.is_dir() {
        return Err(format!("{} is not a folder", folder.display()));
    }
    let mut core = state.core.lock().map_err(lock_error)?;
    core.config.disc_folder = Some(folder);
    config::save(&core.data_root, &core.config).map_err(|error| error.to_string())
}

#[tauri::command]
fn open_saves_folder(game_id: String, state: State<'_, LauncherState>) -> Result<(), String> {
    validate_game_id(&game_id)?;
    let core = state.core.lock().map_err(lock_error)?;
    saves::open_folder(&core.data_root.join(game_id).join("saves"))
        .map_err(|error| format!("Could not open the save folder: {error}"))
}

/// Makes, restores or deletes a backup of a game's saves, which the game must not be writing meanwhile.
fn change_backups(
    state: &LauncherState,
    game_id: &str,
    change: impl FnOnce(&Path) -> std::io::Result<()>,
) -> Result<(), String> {
    validate_game_id(game_id)?;
    refuse_while_busy(state, "changing the backups")?;
    let core = state.core.lock().map_err(lock_error)?;
    change(&core.data_root.join(game_id)).map_err(|error| error.to_string())
}

#[tauri::command]
fn create_backup(game_id: String, state: State<'_, LauncherState>) -> Result<(), String> {
    change_backups(&state, &game_id, backups::create)
}

#[tauri::command]
fn restore_backup(
    game_id: String,
    name: String,
    state: State<'_, LauncherState>,
) -> Result<(), String> {
    change_backups(&state, &game_id, |folder| backups::restore(folder, &name))
}

#[tauri::command]
fn delete_backup(
    game_id: String,
    name: String,
    state: State<'_, LauncherState>,
) -> Result<(), String> {
    change_backups(&state, &game_id, |folder| backups::delete(folder, &name))
}

#[tauri::command]
fn open_logs_folder(game_id: String, state: State<'_, LauncherState>) -> Result<(), String> {
    validate_game_id(&game_id)?;
    let core = state.core.lock().map_err(lock_error)?;
    saves::open_folder(&logs::folder(&core.data_root, &game_id))
        .map_err(|error| format!("Could not open the log folder: {error}"))
}

#[tauri::command]
fn open_mods_folder(game_id: String, state: State<'_, LauncherState>) -> Result<(), String> {
    validate_game_id(&game_id)?;
    let core = state.core.lock().map_err(lock_error)?;
    saves::open_folder(&mods::folder(&core.data_root, &game_id))
        .map_err(|error| format!("Could not open the mods folder: {error}"))
}

#[tauri::command]
async fn add_mod(
    game_id: String,
    path: String,
    state: State<'_, LauncherState>,
) -> Result<String, String> {
    validate_game_id(&game_id)?;
    let folder = mods::folder(
        &state.core.lock().map_err(lock_error)?.data_root.clone(),
        &game_id,
    );
    tauri::async_runtime::spawn_blocking(move || {
        mods::add(&folder, &game_id, Path::new(&path))
            .map_err(|error| format!("Could not add the mod: {error}."))
    })
    .await
    .map_err(|error| format!("Could not add the mod: {error}"))?
}

#[tauri::command]
fn remove_mod(
    game_id: String,
    name: String,
    state: State<'_, LauncherState>,
) -> Result<(), String> {
    validate_game_id(&game_id)?;
    let mut core = state.core.lock().map_err(lock_error)?;
    mods::existing(&mods::folder(&core.data_root, &game_id), &name)
        .and_then(std::fs::remove_dir_all)
        .map_err(|error| format!("Could not remove the mod: {error}"))?;
    if let Some(settings) = core.config.mods.get_mut(&game_id) {
        settings.switched_off.remove(&name);
    }
    config::save(&core.data_root, &core.config).map_err(|error| error.to_string())
}

/// The mods that can be downloaded for a game. They are asked for once, and again when `again` is set.
#[tauri::command]
async fn find_mods(
    game_id: String,
    again: bool,
    state: State<'_, LauncherState>,
) -> Result<Vec<Offer>, String> {
    validate_game_id(&game_id)?;
    let known = state.published.lock().map_err(lock_error)?.clone();
    let published = match known.filter(|_| !again) {
        Some(known) => known,
        None => {
            let found = downloads::find(&downloads::Source::default())
                .await
                .map_err(|error| format!("Could not look for mods: {error}."))?;
            *state.published.lock().map_err(lock_error)? = Some(found.clone());
            found
        }
    };
    let core = state.core.lock().map_err(lock_error)?;
    let installed = mods::list(
        &mods::folder(&core.data_root, &game_id),
        &Default::default(),
    );
    Ok(downloads::offers(&published, &game_id, &installed))
}

/// Downloads a mod that `find_mods` found, or its newer version. Returns its name for people.
#[tauri::command]
async fn install_mod(
    game_id: String,
    id: String,
    state: State<'_, LauncherState>,
) -> Result<String, String> {
    validate_game_id(&game_id)?;
    let folder = mods::folder(&state.core.lock().map_err(lock_error)?.data_root, &game_id);
    let published = state
        .published
        .lock()
        .map_err(lock_error)?
        .clone()
        .unwrap_or_default();
    downloads::install(&published, &id, &folder, &game_id)
        .await
        .map_err(|error| format!("Could not install the mod: {error}."))
}

/// Switches one mod, or all of the game's together when no name is given.
#[tauri::command]
fn switch_mod(
    game_id: String,
    name: Option<String>,
    enabled: bool,
    state: State<'_, LauncherState>,
) -> Result<(), String> {
    validate_game_id(&game_id)?;
    let mut core = state.core.lock().map_err(lock_error)?;
    let settings = core.config.mods.entry(game_id).or_default();
    match name {
        None => settings.enabled = enabled,
        Some(name) if enabled => drop(settings.switched_off.remove(&name)),
        Some(name) => drop(settings.switched_off.insert(name)),
    }
    config::save(&core.data_root, &core.config).map_err(|error| error.to_string())
}

#[tauri::command]
fn switch_change(
    game_id: String,
    key: String,
    on: bool,
    state: State<'_, LauncherState>,
) -> Result<(), String> {
    validate_game_id(&game_id)?;
    // the running game keeps the same file
    if state.game_running.load(Ordering::Acquire) {
        return Err("Close the game before changing this.".to_owned());
    }
    let core = state.core.lock().map_err(lock_error)?;
    changes::switch(&game_id, &core.data_root.join(&game_id), &key, on)
        .map_err(|error| format!("Could not save the change: {error}"))
}

/// Not on the main thread: a drive can take seconds to wake up.
#[tauri::command]
async fn list_folder(path: PathBuf, extensions: Vec<String>) -> Result<Listing, String> {
    tauri::async_runtime::spawn_blocking(move || folders::list(&path, &extensions))
        .await
        .map_err(|error| error.to_string())?
        .map_err(|error| format!("This folder could not be opened: {error}."))
}

#[tauri::command]
async fn list_places() -> Result<Vec<Entry>, String> {
    tauri::async_runtime::spawn_blocking(folders::places)
        .await
        .map_err(|error| error.to_string())
}

#[tauri::command]
async fn identify_disc(
    path: String,
    state: State<'_, LauncherState>,
) -> Result<FoundVersion, String> {
    let definitions = state.core.lock().map_err(lock_error)?.definitions.clone();
    tauri::async_runtime::spawn_blocking(move || {
        disc::identify_image(Path::new(&path), &definitions)
            .map_err(|error| format!("This file could not be read as a disc image: {error}."))?
            .ok_or_else(|| "This disc is not a supported version of a Sly game.".to_owned())
    })
    .await
    .map_err(|error| format!("Could not read the disc image: {error}"))?
}

/// Compiles the game from its source. Its end is told by `build-finished`.
#[tauri::command]
fn build_game(
    app: AppHandle,
    game_id: String,
    version_id: String,
    state: State<'_, LauncherState>,
) -> Result<(), String> {
    if !port::runs_version(&game_id, &version_id) {
        return Err("The native port does not run this version of the game yet.".to_owned());
    }
    let project = builder::project_folder(&game_id).ok_or_else(|| {
        "The port's tools are not here to compile the game. Set OPENTHIEVIUS_ROOT to your OpenThievius folder, or use a game program that is already built (the menu beside the main button).".to_owned()
    })?;
    let core = state.core.lock().map_err(lock_error)?;
    let folder = builder::build_folder(&core.data_root, &game_id);

    let mut build = state.build.lock().map_err(lock_error)?;
    if build.is_some() {
        return Err("A game is being compiled already.".to_owned());
    }
    let mut child = builder::start(&project, &folder, &game_id)
        .map_err(|error| format!("Could not start the build (it needs Python 3): {error}"))?;
    *build = Some(Build {
        process: child.id(),
        stopped: false,
    });
    drop(build);
    drop(core);

    let state = state.inner().clone();
    thread::spawn(move || {
        let last = Mutex::new(String::new());
        builder::follow(&mut child, |line| {
            let mut progress = BuildProgress {
                game_id: game_id.clone(),
                step: None,
                percent: None,
                line: None,
            };
            match line {
                builder::Line::Step(step) => progress.step = Some(step),
                builder::Line::Percent(percent) => progress.percent = Some(percent),
                builder::Line::Output(line) => {
                    if let Ok(mut last) = last.lock()
                        && !line.is_empty()
                    {
                        last.clone_from(&line);
                    }
                    progress.line = Some(line);
                }
            }
            let _ = app.emit("build-progress", progress);
        });
        let success = child.wait().is_ok_and(|status| status.success());
        let stopped = state
            .build
            .lock()
            .is_ok_and(|mut build| build.take().is_some_and(|build| build.stopped));
        let mut message = if stopped {
            "The build was stopped.".to_owned()
        } else {
            let last = last.into_inner().unwrap_or_default();
            format!("The game could not be compiled. {last}")
        };
        if success {
            message = "The game is ready to play.".to_owned();
            // The program just compiled is the one to play, not one chosen before.
            if let Ok(mut core) = state.core.lock()
                && core.config.game_ports.remove(&game_id).is_some()
                && let Err(error) = config::save(&core.data_root, &core.config)
            {
                message = format!("The game is ready, but the settings were not saved: {error}");
            }
        }
        let _ = app.emit(
            "build-finished",
            BuildFinished {
                game_id,
                success,
                stopped,
                message,
            },
        );
    });
    Ok(())
}

fn stop_running_build(state: &LauncherState) {
    if let Ok(mut build) = state.build.lock()
        && let Some(build) = build.as_mut()
    {
        build.stopped = true;
        builder::stop(build.process);
    }
}

#[tauri::command]
fn stop_build(state: State<'_, LauncherState>) {
    stop_running_build(&state);
}

#[tauri::command]
fn set_display_mode(
    game_id: String,
    mode: DisplayMode,
    state: State<'_, LauncherState>,
) -> Result<(), String> {
    validate_game_id(&game_id)?;
    let mut core = state.core.lock().map_err(lock_error)?;
    core.config.display_mode.insert(game_id, mode);
    config::save(&core.data_root, &core.config).map_err(|error| error.to_string())
}

#[tauri::command]
fn set_resolution(
    game_id: String,
    times: Option<u8>,
    state: State<'_, LauncherState>,
) -> Result<(), String> {
    validate_game_id(&game_id)?;
    let mut core = state.core.lock().map_err(lock_error)?;
    match times {
        None => core.config.resolution.remove(&game_id),
        Some(times) if port::RESOLUTIONS.contains(&times) => {
            core.config.resolution.insert(game_id, times)
        }
        Some(times) => return Err(format!("There is no resolution of {times} times")),
    };
    config::save(&core.data_root, &core.config).map_err(|error| error.to_string())
}

#[tauri::command]
fn set_game_port(
    game_id: String,
    path: String,
    state: State<'_, LauncherState>,
) -> Result<(), String> {
    validate_game_id(&game_id)?;
    let path = PathBuf::from(path);
    if !path.is_file() {
        return Err(format!("{} is not a file", path.display()));
    }
    let mut core = state.core.lock().map_err(lock_error)?;
    core.config.game_ports.insert(game_id, path);
    config::save(&core.data_root, &core.config).map_err(|error| error.to_string())
}

/// Goes back from a program the user chose to the launcher's own.
#[tauri::command]
fn forget_game_port(game_id: String, state: State<'_, LauncherState>) -> Result<(), String> {
    let mut core = state.core.lock().map_err(lock_error)?;
    core.config.game_ports.remove(&game_id);
    config::save(&core.data_root, &core.config).map_err(|error| error.to_string())
}

#[tauri::command]
async fn move_data_directory(
    path: String,
    state: State<'_, LauncherState>,
) -> Result<String, String> {
    let requested = PathBuf::from(path);
    let state = state.inner().clone();
    tauri::async_runtime::spawn_blocking(move || {
        let mut core = state.core.lock().map_err(lock_error)?;
        // Asked with the lock held: what starts a game, a build or a setup takes it first, so none can begin during the move.
        refuse_while_busy(&state, "moving the data")?;
        let moved = config::move_data_root(&core.data_root, &requested)
            .map_err(|error| format!("Could not move the data directory: {error}"))?;
        core.data_root = moved.path.clone();
        if let Some(warning) = moved.cleanup_warning {
            Ok(format!("Data moved and verified. {warning}"))
        } else {
            Ok(format!(
                "Data moved and verified to {}.",
                moved.path.display()
            ))
        }
    })
    .await
    .map_err(|error| format!("Data move worker failed: {error}"))?
}

#[tauri::command]
fn scan_discs(app: AppHandle, state: State<'_, LauncherState>) -> Result<(), String> {
    let core = state.core.lock().map_err(lock_error)?;
    let Some(folder) = core.config.disc_folder.clone() else {
        return Err("Choose a disc image folder in Settings first.".to_owned());
    };
    let definitions = core.definitions.clone();
    drop(core);

    if state
        .scan_running
        .compare_exchange(false, true, Ordering::AcqRel, Ordering::Acquire)
        .is_err()
    {
        return Err("A disc scan is already running.".to_owned());
    }
    let scan_running = state.scan_running.clone();
    thread::spawn(move || {
        let _reset = AtomicReset(scan_running);
        let (sender, receiver) = mpsc::channel();
        thread::spawn(move || disc::scan_folder(&folder, &definitions, sender));
        let mut found_count = 0;
        for event in receiver {
            match event {
                ScanEvent::Found(found) => {
                    found_count += 1;
                    let _ = app.emit("scan-version-found", found);
                }
                ScanEvent::Finished { inspected, errors } => {
                    let _ = app.emit(
                        "scan-finished",
                        ScanFinished {
                            inspected,
                            errors,
                            found_count,
                        },
                    );
                }
            }
        }
    });
    Ok(())
}

#[tauri::command]
fn setup_version(
    app: AppHandle,
    game_id: String,
    version_id: String,
    image: String,
    state: State<'_, LauncherState>,
) -> Result<(), String> {
    validate_game_id(&game_id)?;
    let core = state.core.lock().map_err(lock_error)?;
    if state
        .setup_running
        .compare_exchange(false, true, Ordering::AcqRel, Ordering::Acquire)
        .is_err()
    {
        return Err("Another version is being set up.".to_owned());
    }
    drop(core);

    let setup_running = state.setup_running.clone();
    let core = state.core.clone();
    thread::spawn(move || {
        let _reset = AtomicReset(setup_running);
        let image = PathBuf::from(image);
        let definition = match core.lock() {
            Ok(core) => core
                .definitions
                .iter()
                .find(|item| item.game_id == game_id && item.id == version_id)
                .cloned(),
            Err(_) => None,
        };
        let Some(definition) = definition else {
            emit_setup_finished(
                &app,
                game_id,
                version_id.clone(),
                version_id,
                Err("The selected supported version is unavailable.".to_owned()),
            );
            return;
        };
        let label = definition.label.clone();
        let data_root = match core.lock() {
            Ok(core) => core.data_root.clone(),
            Err(_) => {
                emit_setup_finished(
                    &app,
                    game_id,
                    version_id.clone(),
                    version_id,
                    Err("Launcher settings are unavailable.".to_owned()),
                );
                return;
            }
        };

        emit_setup_progress(
            &app,
            &game_id,
            &version_id,
            "Reading and verifying the disc image…",
        );
        let result = (|| {
            let executable =
                disc::read_supported_boot_executable(&image, &definition).map_err(|error| {
                    format!("Could not read the supported boot executable: {error}")
                })?;
            let version_dir = data_root.join(&game_id).join(&version_id);
            std::fs::create_dir_all(&version_dir)
                .map_err(|error| format!("Could not create the game data folder: {error}"))?;
            let executable_path = version_dir.join("boot.elf");
            emit_setup_progress(
                &app,
                &game_id,
                &version_id,
                "Writing the verified executable…",
            );
            config::atomic_write(&executable_path, &executable)
                .map_err(|error| format!("Could not write the boot executable: {error}"))?;
            let installed = InstalledVersion {
                image: image.clone(),
                executable: executable_path,
            };
            let mut core = core
                .lock()
                .map_err(|_| "Launcher settings are unavailable".to_owned())?;
            core.config
                .installed
                .insert(version_key(&game_id, &version_id), installed.clone());
            config::save(&core.data_root, &core.config).map_err(|error| {
                format!("Setup completed but settings could not be saved: {error}")
            })?;
            Ok(installed)
        })();
        emit_setup_finished(&app, game_id, version_id, label, result);
    });
    Ok(())
}

fn emit_setup_progress(app: &AppHandle, game_id: &str, version_id: &str, message: &str) {
    let _ = app.emit(
        "setup-progress",
        SetupProgress {
            game_id: game_id.to_owned(),
            version_id: version_id.to_owned(),
            message: message.to_owned(),
        },
    );
}

fn emit_setup_finished(
    app: &AppHandle,
    game_id: String,
    version_id: String,
    label: String,
    result: Result<InstalledVersion, String>,
) {
    let (success, message, installed) = match result {
        Ok(installed) => (true, format!("{} is set up.", label), Some(installed)),
        Err(error) => (false, format!("Setup failed: {error}"), None),
    };
    let _ = app.emit(
        "setup-finished",
        SetupFinished {
            game_id,
            version_id,
            success,
            message,
            installed,
        },
    );
}

#[tauri::command]
fn launch_game(
    app: AppHandle,
    game_id: String,
    version_id: String,
    image: String,
    state: State<'_, LauncherState>,
) -> Result<(), String> {
    validate_game_id(&game_id)?;
    let mut core = state.core.lock().map_err(lock_error)?;
    if state.game_running.load(Ordering::Acquire) {
        return Err("A game is running already.".to_owned());
    }
    if !port::runs_version(&game_id, &version_id) {
        return Err("The native port does not run this version of the game yet.".to_owned());
    }
    let key = version_key(&game_id, &version_id);
    let installed = core
        .config
        .installed
        .get(&key)
        .cloned()
        .ok_or_else(|| "Set up this version before playing.".to_owned())?;
    let port =
        program_of(&core, &game_id).ok_or_else(|| "Compile the game before playing.".to_owned())?;
    let image = PathBuf::from(image);
    if !image.is_file() {
        return Err("The selected disc image is unavailable. Scan the folder again.".to_owned());
    }
    let definition = core
        .definitions
        .iter()
        .find(|item| item.game_id == game_id && item.id == version_id)
        .cloned()
        .ok_or_else(|| "The selected supported version is unavailable.".to_owned())?;
    let data_root = core.data_root.clone();
    if !disc::boot_executable_matches(&installed.executable, &definition) {
        return Err(
            "The installed boot executable no longer matches. Set up this version again."
                .to_owned(),
        );
    }
    let _ = disc::read_supported_boot_executable(&image, &definition)
        .map_err(|error| format!("The selected disc could not be verified: {error}"))?;
    let mode = core
        .config
        .display_mode
        .get(&game_id)
        .copied()
        .unwrap_or_default();
    let display_mode = match mode {
        DisplayMode::Windowed => "windowed",
        DisplayMode::BorderlessFullscreen => "borderless",
    };
    let previous_image = core
        .config
        .installed
        .get(&key)
        .map(|item| item.image.clone());
    if previous_image.as_deref() != Some(image.as_path()) {
        if let Some(current) = core.config.installed.get_mut(&key) {
            current.image = image.clone();
        }
        if let Err(error) = config::save(&core.data_root, &core.config) {
            let _ = app.emit(
                "launcher-status",
                format!("The selected disc path could not be saved: {error}"),
            );
        }
    }
    let launch = Launch {
        game_id: &game_id,
        boot_executable: &installed.executable,
        image: &image,
        game_data: data_root.join(&game_id),
        display_mode: mode,
        resolution: core.config.resolution.get(&game_id).copied(),
    };
    let active_mods = launch.game_data.join("active-mods");
    let settings = core.config.mods.get(&game_id).cloned().unwrap_or_default();
    let with_mods = mods::supported(&game_id)
        && mods::gather(&mods::folder(&data_root, &game_id), &settings, &active_mods)
            .map_err(|error| format!("Could not prepare the mods: {error}"))?;
    let mut mod_arguments = if mods::supported(&game_id) {
        mods::arguments(&mods::folder(&data_root, &game_id), &settings)
            .map_err(|error| format!("Could not prepare the mods: {error}"))?
    } else {
        Vec::new()
    };
    // Only a program compiled here can be that old: one that came with the launcher is as new as it, and one picked by hand is not ours.
    if !mod_arguments.is_empty()
        && port == builder::built_program(&data_root, &game_id)
        && !mods::taken_by(&port).map_err(|error| format!("Could not read the game: {error}"))?
    {
        if settings.enabled {
            return Err(
                "The game was compiled before it could load mods. Rebuild it, or turn mods off."
                    .to_owned(),
            );
        }
        mod_arguments.clear();
    }
    let mut command = bundle::system_command(&port);
    if with_mods {
        command.env("SLY2_TEXTURE_PACK", &active_mods);
    }
    // a game whose log cannot be written is still played
    let log = logs::RunLog::begin(&logs::folder(&data_root, &game_id), &port)
        .and_then(|(log, file)| Ok((log, file.try_clone()?, file)))
        .map(|(log, output, errors)| {
            command.stdout(output).stderr(errors);
            log
        });
    let mut child = command
        .args(launch.arguments())
        .args(mod_arguments)
        .env("OPENTHIEVIUS_DISPLAY_MODE", display_mode)
        .env("OPENTHIEVIUS_GAME_ID", &game_id)
        .env("OPENTHIEVIUS_GAME_DATA_DIR", &launch.game_data)
        .env("OPENTHIEVIUS_SAVE_DIR", launch.saves())
        .env("OPENTHIEVIUS_WINDOW_WIDTH", "1280")
        .env("OPENTHIEVIUS_WINDOW_HEIGHT", "720")
        .spawn()
        .map_err(|error| format!("Could not launch the native port: {error}"))?;
    let game_running = state.game_running.clone();
    game_running.store(true, Ordering::Release);
    drop(core);
    thread::spawn(move || {
        let result = child.wait();
        game_running.store(false, Ordering::Release);
        let (success, outcome) = match result {
            Ok(status) => (status.success(), format!("The game stopped with {status}.")),
            Err(error) => (
                false,
                format!("Could not monitor the game process: {error}"),
            ),
        };
        let kept = log.and_then(|log| log.end(&outcome, !success));
        let message = match kept {
            Ok(path) if !success => format!("{outcome} Its log is {}.", path.display()),
            _ => outcome,
        };
        let _ = app.emit(
            "launch-finished",
            LaunchFinished {
                game_id,
                success,
                message,
            },
        );
    });
    Ok(())
}

fn validate_game_id(game_id: &str) -> Result<(), String> {
    if GAMES.contains(&game_id) {
        Ok(())
    } else {
        Err(format!("Unknown game: {game_id}"))
    }
}

fn version_key(game_id: &str, version_id: &str) -> String {
    format!("{game_id}:{version_id}")
}

fn lock_error<T>(_: std::sync::PoisonError<T>) -> String {
    "Launcher settings are unavailable.".to_owned()
}

struct AtomicReset(Arc<AtomicBool>);

impl Drop for AtomicReset {
    fn drop(&mut self) {
        self.0.store(false, Ordering::Release);
    }
}

fn main() {
    let (data_root, root_status) = config::data_root_or_recover()
        .unwrap_or_else(|error| panic!("could not initialize launcher data: {error}"));
    let (launcher_config, config_status) = config::load_or_recover(&data_root)
        .unwrap_or_else(|error| panic!("could not load launcher settings: {error}"));
    let startup_messages = root_status
        .into_iter()
        .chain(config_status)
        .collect::<Vec<_>>();
    let startup_status = (!startup_messages.is_empty()).then(|| startup_messages.join("\n"));
    let definitions: Vec<VersionDefinition> = serde_json::from_str(env!("SUPPORTED_VERSIONS"))
        .expect("embedded game version definitions");
    let state = LauncherState {
        core: Arc::new(Mutex::new(Core {
            data_root,
            config: launcher_config,
            definitions,
            startup_status,
            resources: PathBuf::new(),
        })),
        scan_running: Arc::new(AtomicBool::new(false)),
        setup_running: Arc::new(AtomicBool::new(false)),
        build: Arc::new(Mutex::new(None)),
        game_running: Arc::new(AtomicBool::new(false)),
        update: Arc::new(Mutex::new(None)),
        published: Arc::new(Mutex::new(None)),
        play: Arc::new(Mutex::new(shortcut::play_arg(std::env::args()))),
    };
    let running = state.clone();

    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_updater::Builder::new().build())
        .manage(state)
        .setup(|app| {
            if let Ok(resources) = app.path().resource_dir()
                && let Ok(mut core) = app.state::<LauncherState>().core.lock()
            {
                core.resources = resources;
            }
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            get_state,
            set_update_channel,
            set_preferences,
            take_play_request,
            library::steam_state,
            library::steam_add,
            library::create_shortcut,
            put_off_update,
            check_update,
            install_update,
            save_disc_folder,
            open_saves_folder,
            open_logs_folder,
            create_backup,
            restore_backup,
            delete_backup,
            open_mods_folder,
            add_mod,
            remove_mod,
            find_mods,
            install_mod,
            switch_mod,
            switch_change,
            list_folder,
            list_places,
            identify_disc,
            build_game,
            stop_build,
            set_display_mode,
            set_resolution,
            set_game_port,
            forget_game_port,
            move_data_directory,
            scan_discs,
            setup_version,
            launch_game,
        ])
        .build(tauri::generate_context!())
        .expect("error while starting OpenThievius launcher")
        .run(move |_, event| {
            if let tauri::RunEvent::Exit = event {
                stop_running_build(&running);
            }
        });
}

#[cfg(test)]
mod tests {
    use super::*;

    fn idle() -> LauncherState {
        LauncherState {
            core: Arc::new(Mutex::new(Core {
                data_root: PathBuf::new(),
                config: LauncherConfig::default(),
                definitions: Vec::new(),
                startup_status: None,
                resources: PathBuf::new(),
            })),
            scan_running: Arc::default(),
            setup_running: Arc::default(),
            build: Arc::default(),
            game_running: Arc::default(),
            update: Arc::default(),
            published: Arc::default(),
            play: Arc::default(),
        }
    }

    #[test]
    fn an_idle_launcher_is_not_busy() {
        assert!(refuse_while_busy(&idle(), "moving the data").is_ok());
    }

    #[test]
    fn a_running_game_keeps_its_data_in_place() {
        let state = idle();
        state.game_running.store(true, Ordering::Release);
        assert_eq!(
            refuse_while_busy(&state, "moving the data"),
            Err("Close the game before moving the data.".to_owned())
        );
    }

    #[test]
    fn a_setup_keeps_the_data_in_place() {
        let state = idle();
        state.setup_running.store(true, Ordering::Release);
        assert!(refuse_while_busy(&state, "moving the data").is_err());
    }

    #[test]
    fn a_build_keeps_the_data_in_place() {
        let state = idle();
        *state.build.lock().unwrap() = Some(Build {
            process: 0,
            stopped: false,
        });
        assert!(refuse_while_busy(&state, "moving the data").is_err());
    }
}
