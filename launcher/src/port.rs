// SPDX-License-Identifier: AGPL-3.0-or-later
//! How each native port is started. The ports are separate programs with command lines of their own.
use crate::config::DisplayMode;
use std::{
    ffi::OsString,
    path::{Path, PathBuf},
};

pub struct Launch<'a> {
    pub game_id: &'a str,
    pub boot_executable: &'a Path,
    pub image: &'a Path,
    pub game_data: PathBuf,
    pub display_mode: DisplayMode,
}

/// Whether the native port of the game runs this version of it. The Sly 2 port is built from the NTSC-U code only.
pub fn runs_version(game_id: &str, version_id: &str) -> bool {
    game_id != "sly2" || version_id == "us"
}

impl Launch<'_> {
    pub fn saves(&self) -> PathBuf {
        self.game_data.join("saves")
    }

    pub fn arguments(&self) -> Vec<OsString> {
        if self.game_id != "sly2" {
            return vec![self.boot_executable.into(), self.image.into()];
        }
        let mut arguments: Vec<OsString> = vec![
            "--disc".into(),
            self.image.into(),
            "--card".into(),
            self.saves().into(),
            "--show".into(),
        ];
        if self.display_mode == DisplayMode::Windowed {
            arguments.push("--windowed".into());
        }
        arguments
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn launch(game_id: &str, display_mode: DisplayMode) -> Launch<'_> {
        Launch {
            game_id,
            boot_executable: Path::new("/data/boot.elf"),
            image: Path::new("/discs/my game.iso"),
            game_data: PathBuf::from("/data/game"),
            display_mode,
        }
    }

    #[test]
    fn sly2_takes_its_disc_and_saves_by_name_and_opens_a_window() {
        assert_eq!(
            launch("sly2", DisplayMode::Windowed).arguments(),
            [
                "--disc",
                "/discs/my game.iso",
                "--card",
                "/data/game/saves",
                "--show",
                "--windowed"
            ]
        );
    }

    #[test]
    fn sly2_fills_the_screen_unless_a_window_is_asked_for() {
        let arguments = launch("sly2", DisplayMode::BorderlessFullscreen).arguments();
        assert!(!arguments.contains(&"--windowed".into()));
    }

    #[test]
    fn other_ports_take_the_boot_executable_and_the_image() {
        assert_eq!(
            launch("sly1", DisplayMode::Windowed).arguments(),
            ["/data/boot.elf", "/discs/my game.iso"]
        );
    }

    #[test]
    fn the_sly2_port_runs_the_american_version_only() {
        assert!(runs_version("sly2", "us"));
        assert!(!runs_version("sly2", "eu"));
    }
}
