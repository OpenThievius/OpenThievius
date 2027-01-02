// SPDX-License-Identifier: AGPL-3.0-or-later
//! What a game printed while it ran: a file for each run, named after its start, for a player to send along with a report.
use serde::Serialize;
use std::{
    env,
    ffi::OsStr,
    fs::{self, File},
    io::{self, Write},
    path::{Path, PathBuf},
    time::{SystemTime, UNIX_EPOCH},
};

const RUNS_KEPT: usize = 20;
const CRASH: &str = "_crash.txt";

pub fn folder(data_root: &Path, game_id: &str) -> PathBuf {
    data_root.join(game_id).join("logs")
}

#[derive(Serialize)]
pub struct LogsSummary {
    pub runs: usize,
    /// Whether the newest run ended in a crash.
    pub crashed: bool,
}

pub fn summary(folder: &Path) -> LogsSummary {
    let mut names = fs::read_dir(folder)
        .into_iter()
        .flatten()
        .filter_map(|entry| entry.ok()?.file_name().into_string().ok())
        .filter(|name| name.ends_with(".txt"))
        .collect::<Vec<_>>();
    // a name starts with the time of its run
    names.sort();
    LogsSummary {
        runs: names.len(),
        crashed: names.last().is_some_and(|name| name.ends_with(CRASH)),
    }
}

/// The time in UTC as `2026-12-31_21-05-09`, which sorts by age and is a file name on every system.
pub fn file_time(time: SystemTime) -> String {
    let seconds = time
        .duration_since(UNIX_EPOCH)
        .map_or(0, |age| age.as_secs());
    let (mut day, mut year) = (seconds / 86_400, 1970);
    let leap = |year: u64| {
        year.is_multiple_of(4) && (!year.is_multiple_of(100) || year.is_multiple_of(400))
    };
    while day >= 365 + u64::from(leap(year)) {
        day -= 365 + u64::from(leap(year));
        year += 1;
    }
    let february = 28 + u64::from(leap(year));
    let mut month = 1;
    for length in [31, february, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31] {
        if day < length {
            break;
        }
        day -= length;
        month += 1;
    }
    let (hour, minute, second) = (seconds / 3600 % 24, seconds / 60 % 60, seconds % 60);
    format!(
        "{year}-{month:02}-{:02}_{hour:02}-{minute:02}-{second:02}",
        day + 1
    )
}

/// The log of one run.
pub struct RunLog {
    path: PathBuf,
}

impl RunLog {
    /// Starts the log of a run and gives the file its output goes to. The oldest logs make room for it.
    pub fn begin(folder: &Path, program: &Path) -> io::Result<(Self, File)> {
        fs::create_dir_all(folder)?;
        let mut logs = fs::read_dir(folder)?
            .filter_map(|entry| Some(entry.ok()?.path()))
            .filter(|path| path.extension() == Some(OsStr::new("txt")))
            .collect::<Vec<_>>();
        logs.sort();
        let extra = (logs.len() + 1).saturating_sub(RUNS_KEPT);
        for old in &logs[..extra] {
            fs::remove_file(old)?;
        }
        let started = file_time(SystemTime::now());
        let path = folder.join(format!("{started}.txt"));
        let mut file = File::create(&path)?;
        writeln!(
            file,
            "OpenThievius {} on {} {}, started {started} UTC\nprogram {}, {} bytes",
            env!("CARGO_PKG_VERSION"),
            env::consts::OS,
            env::consts::ARCH,
            program.display(),
            fs::metadata(program).map_or(0, |metadata| metadata.len()),
        )?;
        Ok((Self { path }, file))
    }

    /// Ends the log with how the run went, and names it a crash if it was one. The player's home folder, which can hold their name,
    /// is written as `~`.
    pub fn end(self, outcome: &str, crashed: bool) -> io::Result<PathBuf> {
        let printed = String::from_utf8_lossy(&fs::read(&self.path)?).into_owned();
        let home = env::var("HOME")
            .or_else(|_| env::var("USERPROFILE"))
            .unwrap_or_default();
        fs::write(
            &self.path,
            format!("{}\n{outcome}\n", without_home(&printed, &home)),
        )?;
        if !crashed {
            return Ok(self.path);
        }
        let name = self.path.file_stem().unwrap_or_default().to_string_lossy();
        let path = self.path.with_file_name(format!("{name}{CRASH}"));
        fs::rename(&self.path, &path)?;
        Ok(path)
    }
}

fn without_home(text: &str, home: &str) -> String {
    if home.len() < 2 {
        return text.to_owned();
    }
    text.replace(home, "~")
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::Duration;

    fn time_of(seconds: u64) -> String {
        file_time(UNIX_EPOCH + Duration::from_secs(seconds))
    }

    #[test]
    fn the_last_second_of_a_year_is_still_in_it() {
        assert_eq!(time_of(1_798_761_599), "2026-12-31_23-59-59");
    }

    #[test]
    fn a_leap_year_has_its_day() {
        assert_eq!(time_of(1_709_164_800), "2024-02-29_00-00-00");
    }

    #[test]
    fn a_crash_says_so_in_its_name_and_text() {
        let directory = tempfile::tempdir().unwrap();
        let (log, mut file) = RunLog::begin(directory.path(), Path::new("sly2")).unwrap();
        writeln!(file, "died of signal 11").unwrap();
        let path = log.end("exit status: 139", true).unwrap();
        assert!(path.to_string_lossy().ends_with(CRASH));
        let text = fs::read_to_string(path).unwrap();
        assert!(text.ends_with("died of signal 11\n\nexit status: 139\n"));
    }

    #[test]
    fn only_the_newest_logs_are_kept() {
        let directory = tempfile::tempdir().unwrap();
        for day in 10..40 {
            File::create(directory.path().join(format!("2025-01-{day}.txt"))).unwrap();
        }
        RunLog::begin(directory.path(), Path::new("sly2")).unwrap();
        assert_eq!(fs::read_dir(directory.path()).unwrap().count(), RUNS_KEPT);
        assert!(!directory.path().join("2025-01-20.txt").exists());
    }

    #[test]
    fn only_the_newest_run_says_whether_the_game_crashed() {
        let directory = tempfile::tempdir().unwrap();
        File::create(directory.path().join("2025-01-01_crash.txt")).unwrap();
        File::create(directory.path().join("2025-01-02.txt")).unwrap();
        let found = summary(directory.path());
        assert_eq!((found.runs, found.crashed), (2, false));
    }

    #[test]
    fn the_home_folder_is_not_named() {
        assert_eq!(
            without_home("disc /home/someone/sly.iso", "/home/someone"),
            "disc ~/sly.iso"
        );
    }
}
