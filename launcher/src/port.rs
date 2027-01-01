// SPDX-License-Identifier: AGPL-3.0-or-later
//! How each native port is started. The ports are separate programs with command lines of their own.
use crate::config::DisplayMode;
use std::{
    ffi::OsString,
    ops::RangeInclusive,
    path::{Path, PathBuf},
};

/// The multiples of the console's resolution that a game can be drawn at.
pub const RESOLUTIONS: RangeInclusive<u8> = 1..=8;

pub struct Launch<'a> {
    pub game_id: &'a str,
    pub boot_executable: &'a Path,
    pub image: &'a Path,
    pub game_data: PathBuf,
    pub display_mode: DisplayMode,
    /// Without one, the game chooses for its window.
    pub resolution: Option<u8>,
}

/// Whether a native port plays this version of the game. Those of Sly 1 and Sly 2 do, built from the NTSC-U code.
pub fn runs_version(game_id: &str, version_id: &str) -> bool {
    matches!((game_id, version_id), ("sly1" | "sly2", "us"))
}

impl Launch<'_> {
    pub fn saves(&self) -> PathBuf {
        self.game_data.join("saves")
    }

    pub fn arguments(&self) -> Vec<OsString> {
        if !matches!(self.game_id, "sly1" | "sly2") {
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
        if let Some(times) = self.resolution.filter(|times| RESOLUTIONS.contains(times)) {
            arguments.extend(["--scale".into(), times.to_string().into()]);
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
            resolution: None,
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
    fn sly1_is_started_as_sly2_is() {
        assert_eq!(
            launch("sly1", DisplayMode::Windowed).arguments(),
            launch("sly2", DisplayMode::Windowed).arguments()
        );
    }

    #[test]
    fn sly2_fills_the_screen_unless_a_window_is_asked_for() {
        let arguments = launch("sly2", DisplayMode::BorderlessFullscreen).arguments();
        assert!(!arguments.contains(&"--windowed".into()));
    }

    #[test]
    fn a_chosen_resolution_is_passed_on() {
        let mut launch = launch("sly2", DisplayMode::Windowed);
        launch.resolution = Some(5);
        assert!(
            launch
                .arguments()
                .ends_with(&["--scale".into(), "5".into()])
        );
    }

    #[test]
    fn a_resolution_the_game_does_not_know_is_left_to_it() {
        let mut launch = launch("sly2", DisplayMode::Windowed);
        launch.resolution = Some(9);
        assert!(!launch.arguments().contains(&"--scale".into()));
    }

    #[test]
    fn other_ports_take_the_boot_executable_and_the_image() {
        assert_eq!(
            launch("sly3", DisplayMode::Windowed).arguments(),
            ["/data/boot.elf", "/discs/my game.iso"]
        );
    }

    #[test]
    fn only_the_american_sly1_and_sly2_are_playable() {
        let versions = [
            ("sly1", "us"),
            ("sly1", "eu"),
            ("sly2", "us"),
            ("sly2", "eu"),
            ("sly3", "us"),
        ];
        let playable = versions.map(|(game, version)| runs_version(game, version));
        assert_eq!(playable, [true, false, true, false, false]);
    }
}
