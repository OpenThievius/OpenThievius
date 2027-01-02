// SPDX-License-Identifier: AGPL-3.0-or-later
//! The launcher and its games outside the launcher's window: in the Steam library and on the desktop.

use std::{env, path::PathBuf};

use tauri::State;

use crate::{LauncherState, lock_error, shortcut, steam, validate_game_id};

const LOGO: &[u8] = include_bytes!("../public/logo.png");

/// The program that starts this launcher again: the AppImage, and not the copy mounted from it.
fn program() -> Result<PathBuf, String> {
    match env::var_os("APPIMAGE").filter(|path| !path.is_empty()) {
        Some(path) => Ok(path.into()),
        None => env::current_exe()
            .map_err(|error| format!("The launcher's own program was not found: {error}.")),
    }
}

fn title_of(game_id: &str) -> Result<&'static str, String> {
    match game_id {
        "sly1" => Ok("Sly Cooper and the Thievius Raccoonus"),
        "sly2" => Ok("Sly 2 Band of Thieves"),
        _ => Err("This game cannot be played yet.".to_owned()),
    }
}

fn target(game_id: Option<&str>) -> Result<steam::Target, String> {
    match game_id {
        None => Ok(steam::Target::launcher()),
        Some(game) => Ok(steam::Target::game(title_of(game)?, game)),
    }
}

fn roots() -> Vec<PathBuf> {
    steam::roots(dirs::home_dir().as_deref(), None)
}

/// Where the launcher, or one of its games, stands in the player's Steam.
#[tauri::command]
pub async fn steam_state(game_id: Option<String>) -> Result<steam::State, String> {
    let target = target(game_id.as_deref())?;
    let program = program()?;
    tauri::async_runtime::spawn_blocking(move || {
        steam::state(&roots(), &program, &target, &steam::Installed)
    })
    .await
    .map_err(|error| error.to_string())
}

#[tauri::command]
pub async fn steam_add(
    game_id: Option<String>,
    state: State<'_, LauncherState>,
) -> Result<steam::State, String> {
    if let Some(game) = &game_id {
        validate_game_id(game)?;
    }
    // Steam is closed for the write, and a game it runs would be closed with it.
    if state
        .game_running
        .load(std::sync::atomic::Ordering::Acquire)
    {
        return Err("Close the game first.".to_owned());
    }
    let target = target(game_id.as_deref())?;
    let program = program()?;
    tauri::async_runtime::spawn_blocking(move || {
        let art = steam::Art {
            cover: &[],
            wide: &[],
            hero: &[],
            logo: &[],
            icon: LOGO,
        };
        steam::add(&roots(), &program, &target, &art, &steam::Installed)
    })
    .await
    .map_err(|error| error.to_string())?
}

/// A shortcut on the desktop that starts the game. Returns where it is.
#[tauri::command]
pub fn create_shortcut(
    game_id: String,
    state: State<'_, LauncherState>,
) -> Result<PathBuf, String> {
    validate_game_id(&game_id)?;
    let _core = state.core.lock().map_err(lock_error)?;
    let desktop = dirs::desktop_dir().ok_or("There is no desktop folder here.")?;
    shortcut::write(&desktop, title_of(&game_id)?, &game_id, &program()?)
        .map_err(|error| format!("The shortcut could not be written: {error}."))
}
