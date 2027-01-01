// SPDX-License-Identifier: AGPL-3.0-or-later
//! What the launcher's own file picker shows: a controller cannot use the system's.
use serde::Serialize;
use std::{
    env, fs, io,
    path::{Path, PathBuf},
};

/// Where a system mounts memory cards and external drives.
const DRIVE_FOLDERS: [&str; 3] = ["/run/media", "/media", "/Volumes"];

#[derive(Debug, PartialEq, Serialize)]
pub struct Entry {
    pub name: String,
    pub path: PathBuf,
}

#[derive(Debug, PartialEq, Serialize)]
pub struct Listing {
    pub path: PathBuf,
    pub parent: Option<PathBuf>,
    pub folders: Vec<Entry>,
    pub files: Vec<Entry>,
}

fn entry(path: PathBuf) -> Option<Entry> {
    let name = path.file_name()?.to_string_lossy().into_owned();
    Some(Entry { name, path })
}

fn has_extension(path: &Path, extensions: &[String]) -> bool {
    extensions.is_empty()
        || path.extension().is_some_and(|found| {
            extensions
                .iter()
                .any(|wanted| found.eq_ignore_ascii_case(wanted))
        })
}

/// The folders and files in `folder`, by name. Hidden ones are left out, as are files without one of `extensions`, if any is given.
pub fn list(folder: &Path, extensions: &[String]) -> io::Result<Listing> {
    let mut folders = Vec::new();
    let mut files = Vec::new();
    for path in fs::read_dir(folder)?
        .filter_map(Result::ok)
        .map(|found| found.path())
    {
        let Some(found) = entry(path).filter(|found| !found.name.starts_with('.')) else {
            continue;
        };
        if found.path.is_dir() {
            folders.push(found);
        } else if has_extension(&found.path, extensions) {
            files.push(found);
        }
    }
    for entries in [&mut folders, &mut files] {
        entries.sort_by_cached_key(|found| found.name.to_lowercase());
    }
    Ok(Listing {
        path: folder.to_owned(),
        parent: folder.parent().map(Path::to_owned),
        folders,
        files,
    })
}

/// The drives in `mounts`. Some systems keep those of each user in a folder with the user's name.
fn drives(mounts: &Path, user: Option<&str>) -> Vec<Entry> {
    let inside = |folder: &Path| {
        list(folder, &[])
            .map(|found| found.folders)
            .unwrap_or_default()
    };
    inside(mounts)
        .into_iter()
        .flat_map(|found| {
            if Some(found.name.as_str()) == user {
                inside(&found.path)
            } else {
                vec![found]
            }
        })
        .collect()
}

/// Where to start looking: the home folder, the downloads, and every memory card or external drive.
pub fn places() -> Vec<Entry> {
    let named = |name: &str, path: Option<PathBuf>| {
        path.filter(|path| path.is_dir()).map(|path| Entry {
            name: name.to_owned(),
            path,
        })
    };
    let user = env::var("USER").ok();
    named("Home", dirs::home_dir())
        .into_iter()
        .chain(named("Downloads", dirs::download_dir()))
        .chain(
            DRIVE_FOLDERS
                .iter()
                .flat_map(|mounts| drives(Path::new(mounts), user.as_deref())),
        )
        .collect()
}

/// Whether the launcher runs on a Steam Deck or in Steam's Game Mode, where a controller is at hand and a mouse is not.
pub fn on_handheld() -> bool {
    ["SteamDeck", "GAMESCOPE_WAYLAND_DISPLAY"]
        .iter()
        .any(|name| env::var_os(name).is_some_and(|value| !value.is_empty() && value != "0"))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn folder_with(folders: &[&str], files: &[&str]) -> tempfile::TempDir {
        let root = tempfile::tempdir().unwrap();
        for name in folders {
            fs::create_dir_all(root.path().join(name)).unwrap();
        }
        for name in files {
            fs::write(root.path().join(name), "").unwrap();
        }
        root
    }

    fn names(entries: &[Entry]) -> Vec<&str> {
        entries.iter().map(|found| found.name.as_str()).collect()
    }

    #[test]
    fn folders_are_sorted_by_name_without_the_hidden_ones() {
        let root = folder_with(&["beta", "Alpha", ".hidden"], &[]);
        let listing = list(root.path(), &[]).unwrap();
        assert_eq!(names(&listing.folders), ["Alpha", "beta"]);
    }

    #[test]
    fn only_files_with_a_wanted_extension_are_listed() {
        let root = folder_with(&[], &["game.ISO", "notes.txt", "iso"]);
        let listing = list(root.path(), &["iso".to_owned()]).unwrap();
        assert_eq!(names(&listing.files), ["game.ISO"]);
    }

    #[test]
    fn every_file_is_listed_without_extensions() {
        let root = folder_with(&[], &["sly2", "notes.txt"]);
        let listing = list(root.path(), &[]).unwrap();
        assert_eq!(names(&listing.files), ["notes.txt", "sly2"]);
    }

    #[test]
    fn a_folder_that_is_gone_is_an_error() {
        let root = folder_with(&[], &[]);
        assert!(list(&root.path().join("gone"), &[]).is_err());
    }

    #[test]
    fn drives_in_the_folder_of_the_user_are_found_beside_the_others() {
        let root = folder_with(&["card", "player/usb"], &[]);
        assert_eq!(names(&drives(root.path(), Some("player"))), ["card", "usb"]);
    }
}
