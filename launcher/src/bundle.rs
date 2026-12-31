// SPDX-License-Identifier: AGPL-3.0-or-later
//! Starting the computer's own programs from inside an AppImage, whose libraries and settings are for the launcher alone.
use std::{
    env,
    ffi::{OsStr, OsString},
    path::Path,
    process::Command,
};

/// What `value` is without its parts inside the bundle: `None` when it has none there, an empty text when nothing is left.
fn outside(value: &OsStr, bundle: &Path) -> Option<OsString> {
    let parts = env::split_paths(value).collect::<Vec<_>>();
    if !parts.iter().any(|part| part.starts_with(bundle)) {
        return None;
    }
    let kept = parts
        .iter()
        .filter(|part| !part.as_os_str().is_empty() && !part.starts_with(bundle));
    Some(env::join_paths(kept).unwrap_or_default())
}

/// A command that finds the computer's libraries, Python and data, not the ones of the AppImage the launcher runs from.
pub fn system_command(program: impl AsRef<OsStr>) -> Command {
    let mut command = Command::new(program);
    if let Some(bundle) = env::var_os("APPDIR").filter(|folder| !folder.is_empty()) {
        for (name, value) in env::vars_os() {
            match outside(&value, Path::new(&bundle)) {
                Some(rest) if rest.is_empty() => drop(command.env_remove(name)),
                Some(rest) => drop(command.env(name, rest)),
                None => (),
            }
        }
    }
    command
}

#[cfg(all(test, unix))]
mod tests {
    use super::*;

    fn outside_bundle(value: &str) -> Option<OsString> {
        outside(OsStr::new(value), Path::new("/tmp/.mount_Open"))
    }

    #[test]
    fn the_folders_of_the_computer_are_kept() {
        assert_eq!(
            outside_bundle("/tmp/.mount_Open/usr/bin/:/usr/bin:/bin"),
            Some("/usr/bin:/bin".into())
        );
    }

    #[test]
    fn a_value_only_for_the_bundle_leaves_nothing() {
        assert_eq!(
            outside_bundle("/tmp/.mount_Open/usr/lib/:/tmp/.mount_Open//lib/:"),
            Some("".into())
        );
    }

    #[test]
    fn a_value_without_the_bundle_is_not_touched() {
        assert_eq!(outside_bundle("unix:path=/run/user/1000/bus"), None);
    }
}
