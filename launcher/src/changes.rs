// SPDX-License-Identifier: AGPL-3.0-or-later
//! What a game's port does differently from the console, and that the player can switch. The switches are lines of the port's
//! `settings.txt` in the game's data folder (port/sly2/host/settings.h: the same names and defaults).

use std::{fs, io, path::Path};

use serde::Serialize;

const FILE: &str = "settings.txt";

/// Key, title, description, whether it is on without a file.
type Entry = (&'static str, &'static str, &'static str, bool);

const SLY2: &[Entry] = &[
    (
        "skip_movies",
        "Skip any movie",
        "Hold Start for a second. The console only lets the first movies be skipped, once seen.",
        true,
    ),
    (
        "skip_scenes",
        "Skip binocucom scenes",
        "Hold Start for a second to skip a scripted binocucom scene.",
        true,
    ),
    (
        "camera_reversed",
        "Invert camera left/right",
        "The right stick turns the camera the other way. Also on the game's Options page.",
        false,
    ),
    (
        "widescreen",
        "Widescreen (experimental)",
        "A picture as wide as the display that shows more at the sides, with the HUD at the screen's edges. Videos are stretched.",
        false,
    ),
];

#[derive(Debug, Serialize)]
pub struct Change {
    key: &'static str,
    title: &'static str,
    description: &'static str,
    on: bool,
}

fn entries(game: &str) -> &'static [Entry] {
    match game {
        "sly2" => SLY2,
        _ => &[],
    }
}

fn lines(game_data: &Path) -> io::Result<String> {
    match fs::read_to_string(game_data.join(FILE)) {
        Err(error) if error.kind() == io::ErrorKind::NotFound => Ok(String::new()),
        other => other,
    }
}

fn value(text: &str, key: &str) -> Option<bool> {
    text.lines().rev().find_map(|line| {
        let (name, value) = line.split_once(' ')?;
        (name == key).then(|| value.trim() != "0")
    })
}

/// The switches of `game`, as its port would read them; none for a game without any.
pub fn list(game: &str, game_data: &Path) -> Vec<Change> {
    let text = lines(game_data).unwrap_or_default();
    entries(game)
        .iter()
        .map(|&(key, title, description, default)| Change {
            key,
            title,
            description,
            on: value(&text, key).unwrap_or(default),
        })
        .collect()
}

/// Writes one switch, keeping the file's other lines.
pub fn switch(game: &str, game_data: &Path, key: &str, on: bool) -> io::Result<()> {
    if !entries(game).iter().any(|entry| entry.0 == key) {
        return Err(io::Error::new(
            io::ErrorKind::InvalidInput,
            "there is no such switch",
        ));
    }
    let mut text: String = lines(game_data)?
        .lines()
        .filter(|line| line.split_once(' ').is_none_or(|(name, _)| name != key))
        .map(|line| format!("{line}\n"))
        .collect();
    text.push_str(&format!("{key} {}\n", u8::from(on)));
    fs::create_dir_all(game_data)?;
    let written = game_data.join("settings.txt.new");
    fs::write(&written, text)?;
    fs::rename(written, game_data.join(FILE))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn states(folder: &Path) -> Vec<bool> {
        list("sly2", folder)
            .iter()
            .map(|change| change.on)
            .collect()
    }

    #[test]
    fn without_a_file_the_switches_are_as_the_port_has_them() {
        let folder = tempfile::tempdir().unwrap();
        assert_eq!(states(folder.path()), [true, true, false, false]);
    }

    #[test]
    fn a_switch_is_kept_beside_the_others() {
        let folder = tempfile::tempdir().unwrap();
        switch("sly2", folder.path(), "skip_movies", false).unwrap();
        switch("sly2", folder.path(), "camera_reversed", true).unwrap();
        assert_eq!(states(folder.path()), [false, true, true, false]);
    }

    #[test]
    fn a_switch_that_does_not_exist_is_refused() {
        let folder = tempfile::tempdir().unwrap();
        assert!(switch("sly1", folder.path(), "skip_movies", false).is_err());
    }
}
