// SPDX-License-Identifier: AGPL-3.0-or-later
//! A game's save folder: what is in it, and showing it in the system's file manager.
use crate::bundle::system_command;
use serde::Serialize;
use std::{io, path::Path, thread, time::UNIX_EPOCH};
use walkdir::WalkDir;

#[derive(Serialize)]
pub struct SavesSummary {
    pub bytes: u64,
    /// Seconds since 1970 of the newest file.
    pub modified: Option<u64>,
}

/// Empty files are left out: the port marks its save folder with one.
pub fn summary(folder: &Path) -> SavesSummary {
    let files = WalkDir::new(folder)
        .into_iter()
        .filter_map(Result::ok)
        .filter_map(|entry| entry.metadata().ok())
        .filter(|metadata| metadata.is_file() && metadata.len() > 0)
        .collect::<Vec<_>>();
    SavesSummary {
        bytes: files.iter().map(|metadata| metadata.len()).sum(),
        modified: files
            .iter()
            .filter_map(|metadata| metadata.modified().ok()?.duration_since(UNIX_EPOCH).ok())
            .map(|age| age.as_secs())
            .max(),
    }
}

pub fn open_folder(folder: &Path) -> io::Result<()> {
    std::fs::create_dir_all(folder)?;
    let program = if cfg!(target_os = "macos") {
        "open"
    } else if cfg!(windows) {
        "explorer"
    } else {
        "xdg-open"
    };
    let mut child = system_command(program).arg(folder).spawn()?;
    thread::spawn(move || child.wait());
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn an_empty_marker_is_not_a_save() {
        let folder = tempfile::tempdir().unwrap();
        std::fs::write(folder.path().join(".sly2-memory-card"), "").unwrap();
        assert!(summary(folder.path()).modified.is_none());
    }

    #[test]
    fn the_sizes_of_the_files_in_the_folder_are_added_up() {
        let folder = tempfile::tempdir().unwrap();
        std::fs::create_dir(folder.path().join("slot")).unwrap();
        std::fs::write(folder.path().join("slot/one"), [0; 30]).unwrap();
        std::fs::write(folder.path().join("two"), [0; 12]).unwrap();
        assert_eq!(summary(folder.path()).bytes, 42);
    }

    #[test]
    fn a_missing_folder_has_no_saves() {
        assert_eq!(summary(Path::new("/no/such/folder")).bytes, 0);
    }
}
