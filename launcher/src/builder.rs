// SPDX-License-Identifier: AGPL-3.0-or-later
//! Compiles a game's native port with the port's own tool for it (port/tools/prepare_sly1.py, prepare_sly2.py).
use crate::bundle::system_command;
use std::{
    env,
    io::{self, BufRead, BufReader},
    path::{Path, PathBuf},
    process::{Child, Command, Stdio},
    thread,
};

/// The port's tool that makes a game's program, in the project's folder.
fn prepare_tool(game_id: &str) -> PathBuf {
    Path::new("port/tools").join(format!("prepare_{game_id}.py"))
}

/// Where a build of the game keeps its source, its cache and its program, under the launcher's data folder.
pub fn build_folder(data_root: &Path, game_id: &str) -> PathBuf {
    data_root.join(game_id).join("port")
}

pub fn built_program(data_root: &Path, game_id: &str) -> PathBuf {
    build_folder(data_root, game_id).join(game_id)
}

/// The game program that comes with a packaged launcher (packaging/build-appimage.sh).
pub fn included_program(resources: &Path, game_id: &str) -> PathBuf {
    resources.join("programs").join(game_id)
}

/// The OpenThievius folder with the port's tool for the game: OPENTHIEVIUS_ROOT, or the one the launcher was built in.
pub fn project_folder(game_id: &str) -> Option<PathBuf> {
    let candidates = [
        env::var_os("OPENTHIEVIUS_ROOT").map(PathBuf::from),
        Path::new(env!("CARGO_MANIFEST_DIR"))
            .parent()
            .map(Path::to_owned),
    ];
    candidates
        .into_iter()
        .flatten()
        .find(|folder| folder.join(prepare_tool(game_id)).is_file())
}

/// What one line of the tool says.
#[derive(Debug, PartialEq)]
pub enum Line {
    Step(String),
    Percent(u8),
    Output(String),
}

pub fn read_line(line: &str) -> Line {
    if let Some(step) = line.strip_prefix("::step ") {
        return Line::Step(step.to_owned());
    }
    match line
        .strip_prefix("::percent ")
        .and_then(|number| number.parse().ok())
    {
        Some(percent) => Line::Percent(percent),
        None => Line::Output(line.to_owned()),
    }
}

/// A program started from the desktop does not have the folders a terminal adds to PATH.
#[cfg(target_os = "macos")]
fn search_path() -> std::ffi::OsString {
    let mut folders = env::var_os("PATH")
        .map(|path| env::split_paths(&path).collect::<Vec<_>>())
        .unwrap_or_default();
    for folder in ["/opt/homebrew/bin", "/usr/local/bin"].map(PathBuf::from) {
        if !folders.contains(&folder) {
            folders.insert(0, folder);
        }
    }
    env::join_paths(folders).unwrap_or_default()
}

pub fn start(project: &Path, folder: &Path, game_id: &str) -> io::Result<Child> {
    let mut command = system_command(if cfg!(windows) { "python" } else { "python3" });
    command
        .arg(project.join(prepare_tool(game_id)))
        .arg("--out")
        .arg(folder)
        .current_dir(project)
        .env("PYTHONUNBUFFERED", "1")
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped());
    #[cfg(target_os = "macos")]
    command.env("PATH", search_path());
    // A group of its own, so that stopping it stops the compilers it started too.
    #[cfg(unix)]
    std::os::unix::process::CommandExt::process_group(&mut command, 0);
    command.spawn()
}

/// Gives each line of the output to `tell`, until the tool closes it.
pub fn follow(child: &mut Child, tell: impl Fn(Line) + Send + Sync) {
    let outputs = [
        child
            .stdout
            .take()
            .map(|output| Box::new(output) as Box<dyn io::Read + Send>),
        child
            .stderr
            .take()
            .map(|output| Box::new(output) as Box<dyn io::Read + Send>),
    ];
    thread::scope(|scope| {
        for output in outputs.into_iter().flatten() {
            let tell = &tell;
            scope.spawn(move || {
                for line in BufReader::new(output).split(b'\n').map_while(Result::ok) {
                    tell(read_line(String::from_utf8_lossy(&line).trim_end()));
                }
            });
        }
    });
}

pub fn stop(process: u32) {
    let result = if cfg!(windows) {
        Command::new("taskkill")
            .args(["/T", "/F", "/PID", &process.to_string()])
            .status()
    } else {
        Command::new("/bin/kill")
            .args(["-TERM", "--", &format!("-{process}")])
            .status()
    };
    if let Err(error) = result {
        eprintln!("could not stop the build: {error}");
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_step_of_the_tool_is_told_apart_from_its_output() {
        let lines = [
            "::step Compiling the game",
            "::percent 42",
            "renaming T in x",
        ]
        .map(read_line);
        assert_eq!(
            lines,
            [
                Line::Step("Compiling the game".to_owned()),
                Line::Percent(42),
                Line::Output("renaming T in x".to_owned())
            ]
        );
    }

    #[cfg(unix)]
    #[test]
    fn stopping_a_build_stops_the_programs_it_started() {
        let mut command = Command::new("sh");
        command.args(["-c", "sleep 60 & wait"]);
        std::os::unix::process::CommandExt::process_group(&mut command, 0);
        let mut child = command.stdout(Stdio::piped()).spawn().unwrap();
        stop(child.id());
        follow(&mut child, |_| ()); // returns once the inner sleep has let go of the output
        assert!(!child.wait().unwrap().success());
    }

    #[test]
    fn the_checkout_the_launcher_is_built_in_has_the_tools() {
        assert!(
            ["sly1", "sly2"]
                .map(project_folder)
                .iter()
                .all(Option::is_some)
        );
    }
}
