// SPDX-License-Identifier: AGPL-3.0-or-later
//! A game's mods. For now these are texture packs: folders of PNG pictures named by the hash of the texture they replace
//! (docs/port/SLY2_TEXTURE_PACKS.md). Each lies in a folder of its own under the game's `mods` folder.
use crate::config::ModSettings;
use serde::Serialize;
use std::{
    collections::BTreeSet,
    fs, io,
    path::{Path, PathBuf},
};
use walkdir::WalkDir;

const NAME_LENGTH: usize = 16;

#[derive(Serialize)]
pub struct Mod {
    pub name: String,
    pub textures: usize,
    pub bytes: u64,
    pub enabled: bool,
}

/// Whether the port loads mods for this game.
pub fn supported(game_id: &str) -> bool {
    game_id == "sly2"
}

pub fn folder(data_root: &Path, game_id: &str) -> PathBuf {
    data_root.join(game_id).join("mods")
}

fn is_replacement(path: &Path) -> bool {
    path.extension().is_some_and(|extension| extension == "png")
        && path.file_stem().is_some_and(|stem| {
            let stem = stem.to_string_lossy();
            stem.len() == NAME_LENGTH
                && stem
                    .bytes()
                    .all(|letter| matches!(letter, b'0'..=b'9' | b'a'..=b'f'))
        })
}

fn replacements(pack: &Path) -> Vec<PathBuf> {
    WalkDir::new(pack)
        .sort_by_file_name()
        .into_iter()
        .filter_map(Result::ok)
        .filter(|entry| entry.file_type().is_file() && is_replacement(entry.path()))
        .map(|entry| entry.into_path())
        .collect()
}

pub fn list(mods: &Path, settings: &ModSettings) -> Vec<Mod> {
    let mut names = fs::read_dir(mods)
        .into_iter()
        .flatten()
        .filter_map(Result::ok)
        .filter(|entry| entry.file_type().is_ok_and(|kind| kind.is_dir()))
        .filter_map(|entry| entry.file_name().into_string().ok())
        .filter(|name| !name.starts_with('.'))
        .collect::<Vec<_>>();
    names.sort();
    names
        .into_iter()
        .map(|name| {
            let files = replacements(&mods.join(&name));
            Mod {
                textures: files.len(),
                bytes: files
                    .iter()
                    .filter_map(|file| file.metadata().ok())
                    .map(|metadata| metadata.len())
                    .sum(),
                enabled: !settings.switched_off.contains(&name),
                name,
            }
        })
        .collect()
}

/// The folder of the mod with this name, which must be one of `mods` itself.
pub fn existing(mods: &Path, name: &str) -> io::Result<PathBuf> {
    let known = list(mods, &ModSettings::default())
        .iter()
        .any(|item| item.name == name);
    if known {
        Ok(mods.join(name))
    } else {
        Err(io::Error::new(
            io::ErrorKind::NotFound,
            format!("there is no mod named {name}"),
        ))
    }
}

/// Copies the pictures of a texture pack into the game's mods and returns the mod's name.
pub fn add(mods: &Path, source: &Path) -> io::Result<String> {
    let invalid = |text: &str| io::Error::new(io::ErrorKind::InvalidInput, text.to_owned());
    let name = source
        .file_name()
        .and_then(|name| name.to_str())
        .filter(|name| !name.starts_with('.'))
        .ok_or_else(|| invalid("this folder's name cannot be used"))?;
    let files = replacements(source);
    if files.is_empty() {
        return Err(invalid(
            "no replacement textures in this folder (PNG files named by 16 letters and digits)",
        ));
    }
    fs::create_dir_all(mods)?;
    let target = mods.join(name);
    if target.exists() {
        return Err(invalid("a mod with this name is already there"));
    }
    let waiting = mods.join(format!(".adding-{name}"));
    if waiting.exists() {
        fs::remove_dir_all(&waiting)?;
    }
    let copied = files.iter().try_for_each(|file| {
        let destination = waiting.join(file.strip_prefix(source).map_err(io::Error::other)?);
        fs::create_dir_all(destination.parent().unwrap_or(&waiting))?;
        fs::copy(file, destination).map(drop)
    });
    if let Err(error) = copied.and_then(|()| fs::rename(&waiting, &target)) {
        let _ = fs::remove_dir_all(&waiting);
        return Err(error);
    }
    Ok(name.to_owned())
}

/// Puts the pictures of every mod that is on into `active`, the one folder the game reads. Of two pictures for the same texture
/// the first mod's by name wins. Returns whether there is any.
pub fn gather(mods: &Path, settings: &ModSettings, active: &Path) -> io::Result<bool> {
    if active.exists() {
        fs::remove_dir_all(active)?;
    }
    if !settings.enabled {
        return Ok(false);
    }
    let mut taken = BTreeSet::new();
    fs::create_dir_all(active)?;
    for item in list(mods, settings).iter().filter(|item| item.enabled) {
        for file in replacements(&mods.join(&item.name)) {
            let name = file.file_name().unwrap_or_default().to_owned();
            if taken.insert(name.clone()) {
                let destination = active.join(name);
                fs::hard_link(&file, &destination)
                    .or_else(|_| fs::copy(&file, &destination).map(drop))?;
            }
        }
    }
    Ok(!taken.is_empty())
}

#[cfg(test)]
mod tests {
    use super::*;

    const TEXTURE: &str = "0123456789abcdef.png";

    fn pack(root: &Path, name: &str, content: &str) -> PathBuf {
        let folder = root.join(name);
        fs::create_dir_all(folder.join("inner")).unwrap();
        fs::write(folder.join("inner").join(TEXTURE), content).unwrap();
        folder
    }

    #[test]
    fn a_folder_without_replacements_is_not_a_mod() {
        let root = tempfile::tempdir().unwrap();
        fs::write(root.path().join("holiday.png"), "").unwrap();
        assert!(add(&root.path().join("mods"), root.path()).is_err());
    }

    #[test]
    fn an_added_pack_is_listed_and_on() {
        let root = tempfile::tempdir().unwrap();
        let mods = root.path().join("mods");
        add(&mods, &pack(root.path(), "Sharp", "one")).unwrap();
        let listed = list(&mods, &ModSettings::default());
        assert_eq!((listed[0].textures, listed[0].enabled), (1, true));
    }

    #[test]
    fn the_first_of_two_mods_gives_the_picture() {
        let root = tempfile::tempdir().unwrap();
        pack(&root.path().join("mods"), "a", "first");
        pack(&root.path().join("mods"), "b", "second");
        let active = root.path().join("active");
        gather(&root.path().join("mods"), &ModSettings::default(), &active).unwrap();
        assert_eq!(fs::read_to_string(active.join(TEXTURE)).unwrap(), "first");
    }

    #[test]
    fn a_mod_that_is_off_is_left_out() {
        let root = tempfile::tempdir().unwrap();
        pack(&root.path().join("mods"), "a", "first");
        let settings = ModSettings {
            switched_off: ["a".to_owned()].into(),
            ..ModSettings::default()
        };
        let active = root.path().join("active");
        assert!(!gather(&root.path().join("mods"), &settings, &active).unwrap());
    }

    #[test]
    fn mods_switched_off_together_leave_nothing_for_the_game() {
        let root = tempfile::tempdir().unwrap();
        pack(&root.path().join("mods"), "a", "first");
        let settings = ModSettings {
            enabled: false,
            ..ModSettings::default()
        };
        let active = root.path().join("active");
        assert!(!gather(&root.path().join("mods"), &settings, &active).unwrap());
    }

    #[test]
    fn a_name_that_leads_out_of_the_mods_folder_is_refused() {
        let root = tempfile::tempdir().unwrap();
        fs::create_dir_all(root.path().join("mods")).unwrap();
        assert!(existing(&root.path().join("mods"), "../mods").is_err());
    }
}
