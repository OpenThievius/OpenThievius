// SPDX-License-Identifier: AGPL-3.0-or-later
//! A game's mods, each in a folder of its own under the game's `mods` folder. A texture pack is a folder of PNG pictures named by
//! the hash of the texture they replace (docs/port/SLY2_TEXTURE_PACKS.md). A native mod is a folder with an
//! `openthievius-mod.json` and a library the game loads (docs/port/MODS.md).
use crate::config::ModSettings;
use serde::Serialize;
use serde_json::{Value, json};
use std::{
    collections::{BTreeMap, BTreeSet},
    ffi::OsString,
    fs, io,
    path::{Component, Path, PathBuf},
};
use walkdir::WalkDir;

const NAME_LENGTH: usize = 16;
pub const MANIFEST: &str = "openthievius-mod.json";
/// The list the game reads (`--mods`), and what it writes beside it about each mod.
const LIST: &str = "plugins.json";
const STATUS: &str = "status.json";

#[derive(Debug, Default, PartialEq, Eq, Serialize)]
#[serde(rename_all = "lowercase")]
pub enum Kind {
    #[default]
    Textures,
    Native,
}

#[derive(Default, Serialize)]
pub struct Mod {
    /// The name of its folder, which for a native mod is its id.
    pub name: String,
    pub kind: Kind,
    /// What a native mod calls itself, and says it does.
    pub title: Option<String>,
    pub description: Option<String>,
    pub version: Option<String>,
    /// Why the game left a native mod out, the last time it ran.
    pub problem: Option<String>,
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
    let mut refused = refusals(mods);
    names
        .into_iter()
        .map(|name| {
            let folder = mods.join(&name);
            let enabled = !settings.switched_off.contains(&name);
            if folder.join(MANIFEST).is_file() {
                let manifest = manifest(&folder).unwrap_or_default();
                let text = |key: &str| manifest[key].as_str().map(str::to_owned);
                return Mod {
                    kind: Kind::Native,
                    title: text("name"),
                    description: text("description"),
                    version: text("version"),
                    problem: refused.remove(&name),
                    bytes: size(&files(&folder)),
                    enabled,
                    name,
                    textures: 0,
                };
            }
            let pictures = replacements(&folder);
            Mod {
                textures: pictures.len(),
                bytes: size(&pictures),
                enabled,
                name,
                ..Mod::default()
            }
        })
        .collect()
}

fn files(folder: &Path) -> Vec<PathBuf> {
    WalkDir::new(folder)
        .sort_by_file_name()
        .into_iter()
        .filter_map(Result::ok)
        .filter(|entry| entry.file_type().is_file())
        .map(|entry| entry.into_path())
        .collect()
}

fn size(files: &[PathBuf]) -> u64 {
    files
        .iter()
        .filter_map(|file| file.metadata().ok())
        .map(|metadata| metadata.len())
        .sum()
}

fn invalid(text: impl Into<String>) -> io::Error {
    io::Error::new(io::ErrorKind::InvalidInput, text.into())
}

pub fn manifest(folder: &Path) -> io::Result<Value> {
    serde_json::from_slice(&fs::read(folder.join(MANIFEST))?)
        .map_err(|error| invalid(format!("its {MANIFEST} cannot be read ({error})")))
}

/// The name the manifest's `plugin` table has for this computer.
pub fn platform() -> String {
    let arch = match (std::env::consts::OS, std::env::consts::ARCH) {
        ("macos", "aarch64") => "arm64",
        (_, arch) => arch,
    };
    format!("{}-{arch}", std::env::consts::OS)
}

/// The mods the game left out the last time it ran, and why.
fn refusals(mods: &Path) -> BTreeMap<String, String> {
    let status: Value = fs::read(mods.join(STATUS))
        .ok()
        .and_then(|text| serde_json::from_slice(&text).ok())
        .unwrap_or_default();
    status["mods"]
        .as_array()
        .into_iter()
        .flatten()
        .filter(|item| item["state"] != "loaded")
        .filter_map(|item| {
            Some((
                item["id"].as_str()?.to_owned(),
                item["reason"].as_str()?.to_owned(),
            ))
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

/// Copies a native mod or the pictures of a texture pack into the game's mods and returns its name.
pub fn add(mods: &Path, game_id: &str, source: &Path) -> io::Result<String> {
    if source.join(MANIFEST).is_file() {
        return add_native(mods, game_id, source);
    }
    let name = source
        .file_name()
        .and_then(|name| name.to_str())
        .filter(|name| !name.starts_with('.'))
        .ok_or_else(|| invalid("this folder's name cannot be used"))?;
    let files = replacements(source);
    if files.is_empty() {
        return Err(invalid(
            "no mod in this folder: neither an openthievius-mod.json nor replacement textures (PNG files named by 16 letters and digits)",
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

/// Copies a built native mod. One that is there already is written over, so that it keeps what it stored in its folder.
fn add_native(mods: &Path, game_id: &str, source: &Path) -> io::Result<String> {
    let manifest = manifest(source)?;
    let id = manifest["id"].as_str().unwrap_or_default();
    let named_well = !id.is_empty()
        && id.len() <= 64
        && id
            .bytes()
            .all(|letter| matches!(letter, b'a'..=b'z' | b'0'..=b'9' | b'-'));
    if manifest["format"] != 1 || !named_well {
        return Err(invalid(
            "its openthievius-mod.json is not one this launcher reads",
        ));
    }
    if manifest["games"][game_id]
        .as_array()
        .is_none_or(Vec::is_empty)
    {
        return Err(invalid("it is a mod of another game"));
    }
    let library = Path::new(manifest["plugin"][platform()].as_str().unwrap_or_default());
    let inside = library
        .components()
        .all(|part| matches!(part, Component::Normal(_)));
    if library.as_os_str().is_empty() || !inside || !source.join(library).is_file() {
        return Err(invalid(format!(
            "it has no library for this computer ({}): add the built mod, not its source",
            platform()
        )));
    }
    let target = mods.join(id);
    if target.exists() && !target.join(MANIFEST).is_file() {
        return Err(invalid("a texture pack with this name is already there"));
    }
    for file in files(source) {
        let destination = target.join(file.strip_prefix(source).map_err(io::Error::other)?);
        fs::create_dir_all(destination.parent().unwrap_or(&target))?;
        // a new file, so that a game which has the old library open keeps it
        match fs::remove_file(&destination) {
            Err(error) if error.kind() != io::ErrorKind::NotFound => return Err(error),
            _ => fs::copy(&file, destination)?,
        };
    }
    Ok(id.to_owned())
}

/// What the game is started with for the native mods: the list of those that are on, or that none is to be loaded. Nothing when
/// there is no native mod, so that a program that knows no mods still starts.
pub fn arguments(mods: &Path, settings: &ModSettings) -> io::Result<Vec<OsString>> {
    let native = list(mods, settings)
        .into_iter()
        .filter(|item| item.kind == Kind::Native)
        .collect::<Vec<_>>();
    if native.is_empty() {
        return Ok(Vec::new());
    }
    // what the game says this time replaces what it said the last
    let _ = fs::remove_file(mods.join(STATUS));
    if !settings.enabled {
        return Ok(vec!["--no-mods".into()]);
    }
    let entries = native
        .iter()
        .map(|item| json!({ "id": item.name, "enabled": item.enabled }))
        .collect::<Vec<_>>();
    let written = mods.join(LIST);
    fs::write(
        &written,
        json!({ "format": 1, "mods": entries }).to_string(),
    )?;
    Ok(vec!["--mods".into(), written.into()])
}

/// Whether a program compiled here is recent enough to take the arguments for native mods. An older one stops at them.
pub fn taken_by(program: &Path) -> io::Result<bool> {
    let option = b"--no-mods";
    Ok(fs::read(program)?
        .windows(option.len())
        .any(|bytes| bytes == option))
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
    let on = list(mods, settings);
    for item in on
        .iter()
        .filter(|item| item.enabled && item.kind == Kind::Textures)
    {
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
        assert!(add(&root.path().join("mods"), "sly2", root.path()).is_err());
    }

    #[test]
    fn an_added_pack_is_listed_and_on() {
        let root = tempfile::tempdir().unwrap();
        let mods = root.path().join("mods");
        add(&mods, "sly2", &pack(root.path(), "Sharp", "one")).unwrap();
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

    fn native(root: &Path, id: &str, games: &str) -> PathBuf {
        let folder = root.join("built").join(id);
        fs::create_dir_all(folder.join("lib")).unwrap();
        fs::write(folder.join("lib/mod.so"), "library").unwrap();
        let manifest = json!({ "format": 1, "id": id, "name": "A mod", "games": { games: ["us"] },
            "plugin": { platform(): "lib/mod.so" } });
        fs::write(folder.join(MANIFEST), manifest.to_string()).unwrap();
        folder
    }

    #[test]
    fn a_built_native_mod_is_listed_under_its_id() {
        let root = tempfile::tempdir().unwrap();
        let mods = root.path().join("mods");
        add(&mods, "sly2", &native(root.path(), "skip", "sly2")).unwrap();
        let listed = list(&mods, &ModSettings::default());
        assert_eq!(
            (&listed[0].kind, listed[0].title.as_deref()),
            (&Kind::Native, Some("A mod"))
        );
    }

    #[test]
    fn a_native_mod_of_another_game_is_refused() {
        let root = tempfile::tempdir().unwrap();
        let mods = root.path().join("mods");
        assert!(add(&mods, "sly2", &native(root.path(), "skip", "sly1")).is_err());
    }

    #[test]
    fn a_native_mod_that_is_not_built_is_refused() {
        let root = tempfile::tempdir().unwrap();
        let source = native(root.path(), "skip", "sly2");
        fs::remove_file(source.join("lib/mod.so")).unwrap();
        assert!(add(&root.path().join("mods"), "sly2", &source).is_err());
    }

    #[test]
    fn adding_a_native_mod_again_keeps_what_it_stored() {
        let root = tempfile::tempdir().unwrap();
        let mods = root.path().join("mods");
        let source = native(root.path(), "skip", "sly2");
        add(&mods, "sly2", &source).unwrap();
        fs::write(mods.join("skip/choice"), "1").unwrap();
        add(&mods, "sly2", &source).unwrap();
        assert_eq!(fs::read_to_string(mods.join("skip/choice")).unwrap(), "1");
    }

    #[test]
    fn the_game_is_given_the_native_mods_and_which_are_on() {
        let root = tempfile::tempdir().unwrap();
        let mods = root.path().join("mods");
        add(&mods, "sly2", &native(root.path(), "skip", "sly2")).unwrap();
        let settings = ModSettings {
            switched_off: ["skip".to_owned()].into(),
            ..ModSettings::default()
        };
        assert_eq!(arguments(&mods, &settings).unwrap()[0], "--mods");
        let written: Value = serde_json::from_slice(&fs::read(mods.join(LIST)).unwrap()).unwrap();
        assert_eq!(
            written["mods"][0],
            json!({ "id": "skip", "enabled": false })
        );
    }

    #[test]
    fn with_mods_off_the_game_is_told_to_load_none() {
        let root = tempfile::tempdir().unwrap();
        let mods = root.path().join("mods");
        add(&mods, "sly2", &native(root.path(), "skip", "sly2")).unwrap();
        let settings = ModSettings {
            enabled: false,
            ..ModSettings::default()
        };
        assert_eq!(arguments(&mods, &settings).unwrap(), ["--no-mods"]);
    }

    #[test]
    fn a_game_without_native_mods_is_started_as_before() {
        let root = tempfile::tempdir().unwrap();
        assert!(
            arguments(root.path(), &ModSettings::default())
                .unwrap()
                .is_empty()
        );
    }

    #[test]
    fn a_program_from_before_native_mods_is_recognized() {
        let root = tempfile::tempdir().unwrap();
        let taken = ["usage: [--show]", "usage: [--no-mods]"].map(|usage| {
            let program = root.path().join("program");
            fs::write(&program, usage).unwrap();
            taken_by(&program).unwrap()
        });
        assert_eq!(taken, [false, true]);
    }

    #[test]
    fn why_the_game_left_a_mod_out_is_listed() {
        let root = tempfile::tempdir().unwrap();
        let mods = root.path().join("mods");
        add(&mods, "sly2", &native(root.path(), "skip", "sly2")).unwrap();
        let status = json!({ "mods": [{ "id": "skip", "state": "refused", "reason": "too new" }] });
        fs::write(mods.join(STATUS), status.to_string()).unwrap();
        let listed = list(&mods, &ModSettings::default());
        assert_eq!(listed[0].problem.as_deref(), Some("too new"));
    }
}
