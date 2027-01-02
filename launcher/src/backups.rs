// SPDX-License-Identifier: AGPL-3.0-or-later
//! Copies of a game's save folder, each named after the time it was made, to go back to.
use crate::logs::file_time;
use serde::Serialize;
use std::{
    fs, io,
    path::{Path, PathBuf},
    time::SystemTime,
};
use walkdir::WalkDir;

#[derive(Serialize)]
pub struct Backup {
    pub name: String,
    pub bytes: u64,
}

/// A part of what a game takes on the disk.
#[derive(Serialize)]
pub struct Part {
    pub label: &'static str,
    pub bytes: u64,
}

fn saves(game_data: &Path) -> PathBuf {
    game_data.join("saves")
}

fn backups(game_data: &Path) -> PathBuf {
    game_data.join("backups")
}

fn size(folder: &Path) -> u64 {
    WalkDir::new(folder)
        .into_iter()
        .filter_map(|entry| entry.ok()?.metadata().ok())
        .filter(|metadata| metadata.is_file())
        .map(|metadata| metadata.len())
        .sum()
}

/// What `game_data` holds, part by part.
pub fn storage(game_data: &Path) -> Vec<Part> {
    let mut rest = size(game_data);
    let mut parts = [
        ("Saves", "saves"),
        ("Backups", "backups"),
        ("Logs", "logs"),
        ("Mods", "mods"),
    ]
    .map(|(label, folder)| {
        let bytes = size(&game_data.join(folder));
        rest = rest.saturating_sub(bytes);
        Part { label, bytes }
    })
    .into_iter()
    .collect::<Vec<_>>();
    parts.push(Part {
        label: "Game data",
        bytes: rest,
    });
    parts
}

/// The newest first.
pub fn list(game_data: &Path) -> Vec<Backup> {
    let mut found = fs::read_dir(backups(game_data))
        .into_iter()
        .flatten()
        .filter_map(Result::ok)
        .filter(|entry| entry.path().is_dir())
        .filter_map(|entry| {
            let name = entry.file_name().into_string().ok()?;
            let bytes = size(&entry.path());
            // a copy that did not end is left under another name
            (!name.ends_with(".partial")).then_some(Backup { name, bytes })
        })
        .collect::<Vec<_>>();
    found.sort_by(|a, b| b.name.cmp(&a.name));
    found
}

fn copy(from: &Path, to: &Path) -> io::Result<()> {
    for entry in WalkDir::new(from) {
        let entry = entry?;
        let relative = entry.path().strip_prefix(from).map_err(io::Error::other)?;
        let target = to.join(relative);
        if entry.file_type().is_dir() {
            fs::create_dir_all(&target)?;
        } else {
            fs::copy(entry.path(), &target)?;
        }
    }
    Ok(())
}

pub fn create(game_data: &Path) -> io::Result<()> {
    let saves = saves(game_data);
    // the port marks its save folder with an empty file
    if size(&saves) == 0 {
        return Err(io::Error::other("There are no saves to back up yet."));
    }
    let folder = backups(game_data);
    let time = file_time(SystemTime::now());
    let mut name = time.clone();
    let mut number = 2;
    while folder.join(&name).exists() {
        name = format!("{time}_{number}");
        number += 1;
    }
    let partial = folder.join(format!("{name}.partial"));
    copy(&saves, &partial)?;
    fs::rename(partial, folder.join(name))
}

/// The folder of the backup `name`, which is one of the list and so cannot lead elsewhere.
fn find(game_data: &Path, name: &str) -> io::Result<PathBuf> {
    list(game_data)
        .iter()
        .any(|backup| backup.name == name)
        .then(|| backups(game_data).join(name))
        .ok_or_else(|| io::Error::other("That backup is not there anymore."))
}

/// Puts the backup `name` in the place of the saves, which are backed up first.
pub fn restore(game_data: &Path, name: &str) -> io::Result<()> {
    let backup = find(game_data, name)?;
    let saves = saves(game_data);
    if size(&saves) > 0 {
        create(game_data)?;
    }
    let new = game_data.join("saves.new");
    let old = game_data.join("saves.old");
    for leftover in [&new, &old] {
        if leftover.exists() {
            fs::remove_dir_all(leftover)?;
        }
    }
    copy(&backup, &new)?;
    if saves.exists() {
        fs::rename(&saves, &old)?;
    }
    fs::rename(new, saves)?;
    if old.exists() {
        fs::remove_dir_all(old)?;
    }
    Ok(())
}

pub fn delete(game_data: &Path, name: &str) -> io::Result<()> {
    fs::remove_dir_all(find(game_data, name)?)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn with_save(text: &str) -> tempfile::TempDir {
        let directory = tempfile::tempdir().unwrap();
        fs::create_dir_all(saves(directory.path()).join("card")).unwrap();
        fs::write(saves(directory.path()).join("card/save"), text).unwrap();
        directory
    }

    fn save_of(game_data: &Path) -> String {
        fs::read_to_string(saves(game_data).join("card/save")).unwrap()
    }

    #[test]
    fn a_restore_brings_the_saves_back_and_keeps_the_ones_it_replaces() {
        let directory = with_save("first");
        let game_data = directory.path();
        create(game_data).unwrap();
        let first = list(game_data)[0].name.clone();
        fs::write(saves(game_data).join("card/save"), "second").unwrap();
        restore(game_data, &first).unwrap();
        assert_eq!(save_of(game_data), "first");
        let kept = backups(game_data).join(&list(game_data)[0].name);
        assert_eq!(
            fs::read_to_string(kept.join("card/save")).unwrap(),
            "second"
        );
    }

    #[test]
    fn an_empty_save_folder_is_not_backed_up() {
        let directory = tempfile::tempdir().unwrap();
        assert!(create(directory.path()).is_err());
        assert!(list(directory.path()).is_empty());
    }

    #[test]
    fn only_a_listed_backup_is_deleted() {
        let directory = with_save("kept");
        assert!(delete(directory.path(), "../saves").is_err());
        assert_eq!(save_of(directory.path()), "kept");
    }
}
