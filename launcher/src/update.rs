// SPDX-License-Identifier: AGPL-3.0-or-later
//! Which release of the launcher this one is offered. A channel is a release on GitHub that holds a `latest.json`
//! (tools/launcher_release.py); Tauri's updater reads it, checks the signature of what it names and replaces the AppImage.
use crate::config::PutOff;
use semver::Version;
use serde::{Deserialize, Serialize};
use std::{env, time::Duration};
use tauri_plugin_updater::Error;

const RELEASES: &str = "https://github.com/OpenThievius/OpenThievius/releases/download";

/// How long a release that was put off is not offered again by itself.
const PUT_OFF_FOR: Duration = Duration::from_secs(3 * 24 * 60 * 60);

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Channel {
    Stable,
    Dev,
}

impl Channel {
    /// The channel a launcher was released on: a development build has a version like `0.1.1-dev.1051200`.
    pub fn of(version: &Version) -> Self {
        if version.pre.is_empty() {
            Self::Stable
        } else {
            Self::Dev
        }
    }

    pub fn manifest(self) -> String {
        let release = match self {
            Self::Stable => "launcher-stable",
            Self::Dev => "launcher-dev",
        };
        format!("{RELEASES}/{release}/latest.json")
    }
}

/// Whether `latest` is offered to `current`: a newer one, or any other one when it comes from the channel the user changed to,
/// so that a development build can go back to the release before it.
pub fn offered(current: &Version, latest: &Version, chosen: Channel) -> bool {
    latest > current || (chosen != Channel::of(current) && latest != current)
}

/// Whether the launcher asks about `version` by itself, `now` seconds after 1970.
pub fn asks(version: &str, put_off: Option<&PutOff>, now: u64) -> bool {
    put_off.is_none_or(|put_off| {
        put_off.version != version || now.saturating_sub(put_off.at) >= PUT_OFF_FOR.as_secs()
    })
}

/// Whether this launcher can replace itself: only an AppImage can. Others are built from a checkout, and updated with it.
pub fn supported() -> bool {
    cfg!(target_os = "linux") && env::var_os("APPIMAGE").is_some_and(|path| !path.is_empty())
}

pub fn check_error(error: &Error) -> String {
    match error {
        Error::ReleaseNotFound => "Nothing has been released on this channel yet.".to_owned(),
        Error::TargetNotFound(_) | Error::TargetsNotFound(_) => {
            "The newest release has no launcher for this computer.".to_owned()
        }
        error => format!("Could not look for updates: {}", with_causes(error)),
    }
}

/// `error` followed by what caused it: a failed request says only its address, the reason (name, certificate, time out) is underneath.
pub fn with_causes(error: &dyn std::error::Error) -> String {
    std::iter::successors(Some(error), |cause| cause.source())
        .map(ToString::to_string)
        .collect::<Vec<_>>()
        .join(": ")
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn an_error_is_told_with_its_causes() {
        #[derive(Debug)]
        struct Request(std::io::Error);
        impl std::fmt::Display for Request {
            fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
                formatter.write_str("request failed")
            }
        }
        impl std::error::Error for Request {
            fn source(&self) -> Option<&(dyn std::error::Error + 'static)> {
                Some(&self.0)
            }
        }
        let error = Request(std::io::Error::other("unknown certificate"));
        assert_eq!(with_causes(&error), "request failed: unknown certificate");
    }

    fn offers(current: &str, latest: &str, chosen: Channel) -> bool {
        let [current, latest] = [current, latest].map(|text| Version::parse(text).unwrap());
        offered(&current, &latest, chosen)
    }

    #[test]
    fn a_newer_release_is_offered() {
        assert!(offers("0.1.0", "0.2.0", Channel::Stable));
    }

    #[test]
    fn an_older_release_of_the_same_channel_is_not_offered() {
        assert!(!offers("0.2.0", "0.1.0", Channel::Stable));
    }

    #[test]
    fn development_builds_are_ordered_by_number_not_by_text() {
        assert!(offers("0.1.1-dev.9", "0.1.1-dev.10", Channel::Dev));
    }

    #[test]
    fn a_development_build_can_go_back_to_the_older_release() {
        assert!(offers("0.1.1-dev.10", "0.1.0", Channel::Stable));
    }

    #[test]
    fn the_same_version_is_never_offered() {
        assert!(!offers("0.1.0", "0.1.0", Channel::Dev));
    }

    #[test]
    fn a_version_with_a_build_number_is_a_development_build() {
        let channels = ["0.1.0", "0.1.1-dev.5"].map(|text| Channel::of(&text.parse().unwrap()));
        assert_eq!(channels, [Channel::Stable, Channel::Dev]);
    }

    fn put_off() -> PutOff {
        PutOff {
            version: "0.2.0".to_owned(),
            at: 1_000,
        }
    }

    #[test]
    fn a_release_put_off_is_left_alone_for_three_days() {
        let end = 1_000 + PUT_OFF_FOR.as_secs();
        let asked = [end - 1, end].map(|now| asks("0.2.0", Some(&put_off()), now));
        assert_eq!(asked, [false, true]);
    }

    #[test]
    fn a_newer_release_than_the_one_put_off_is_asked_about() {
        assert!(asks("0.3.0", Some(&put_off()), 1_001));
    }
}
