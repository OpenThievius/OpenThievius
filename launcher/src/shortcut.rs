// SPDX-License-Identifier: GPL-3.0-or-later
//! Starting one game straight from a shortcut: the launcher's `--play <game>` argument, which Steam's entries for a
//! game (steam.rs) and the `.desktop` file on a Linux desktop pass. Adapted from OpenRAC's
//! launcher/core/src/shortcut.rs at 294bb624a647d0d5395a0b1554922fa75c3a502d (THIRD_PARTY_NOTICES.md).

use std::{
    fs, io,
    path::{Path, PathBuf},
};

const FLAG: &str = "--play";

/// The launch options that start `game`.
pub fn play_options(game: &str) -> String {
    format!("{FLAG} {game}")
}

/// The game a start asks for: the value after `--play`.
pub fn play_arg(arguments: impl IntoIterator<Item = String>) -> Option<String> {
    let mut arguments = arguments
        .into_iter()
        .skip_while(|argument| argument != FLAG);
    arguments.nth(1).filter(|game| !game.starts_with('-'))
}

fn entry(title: &str, program: &Path, game: &str) -> String {
    // The Desktop Entry rules: a path in double quotes, with these four escaped.
    let mut quoted = String::new();
    for character in program.to_string_lossy().chars() {
        match character {
            '"' | '`' | '$' | '\\' => quoted.extend(['\\', '\\', character]),
            '%' => quoted.push_str("%%"),
            other => quoted.push(other),
        }
    }
    format!(
        "[Desktop Entry]\nType=Application\nName={title}\nComment=Play {title} with OpenThievius\nExec=\"{quoted}\" {}\nIcon=openthievius\nTerminal=false\nCategories=Game;\n",
        play_options(game)
    )
}

/// Writes the shortcut into `folder`, executable as some desktops want it. Returns its path.
pub fn write(folder: &Path, title: &str, game: &str, program: &Path) -> io::Result<PathBuf> {
    fs::create_dir_all(folder)?;
    let path = folder.join(format!("{title}.desktop"));
    fs::write(&path, entry(title, program, game))?;
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        fs::set_permissions(&path, fs::Permissions::from_mode(0o755))?;
    }
    Ok(path)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn asked(arguments: &[&str]) -> Option<String> {
        play_arg(arguments.iter().map(|argument| (*argument).to_owned()))
    }

    #[test]
    fn the_game_is_read_after_play() {
        assert_eq!(
            asked(&["launcher", "--play", "sly2"]),
            Some("sly2".to_owned())
        );
    }

    #[test]
    fn a_play_without_a_game_asks_for_none() {
        assert_eq!(asked(&["launcher", "--play", "--other"]), None);
    }

    #[test]
    fn the_shortcut_starts_the_launcher_with_the_game() {
        let folder = tempfile::tempdir().unwrap();
        let path = write(
            folder.path(),
            "Sly 2",
            "sly2",
            Path::new("/a b/Open.AppImage"),
        )
        .unwrap();
        let text = fs::read_to_string(path).unwrap();
        assert!(
            text.contains("Exec=\"/a b/Open.AppImage\" --play sly2\n"),
            "{text}"
        );
    }
}
