// SPDX-License-Identifier: AGPL-3.0-or-later
//! The mods that the project publishes: releases of OpenThievius-mods, one for each version of a mod, tagged `<id>-v<version>`, with
//! an archive for each platform and a `SHA256SUMS` (its tools/mod_release.py).
use crate::{
    mods::{self, Kind, MANIFEST, Mod},
    update::with_causes,
};
use reqwest::{Client, StatusCode};
use semver::Version;
use serde::{Deserialize, Serialize};
use serde_json::Value;
use sha2::{Digest, Sha256};
use std::{
    collections::BTreeMap,
    fs,
    io::{self, Cursor},
    path::Path,
    time::Duration,
};

const CHECKSUMS: &str = "SHA256SUMS";
/// How many releases GitHub gives at once, at most.
const PAGE: usize = 100;

/// The mod interface of the port that this launcher was made with, as `MAJOR.MINOR` (port/sdk/include/openthievius/mod.h).
const INTERFACE: &str = env!("MOD_INTERFACE");

/// Where a repository's releases and files are read.
pub struct Source {
    releases: String,
    files: String,
}

impl Default for Source {
    fn default() -> Self {
        Self::of("OpenThievius/OpenThievius-mods")
    }
}

impl Source {
    fn of(repository: &str) -> Self {
        Self {
            releases: format!("https://api.github.com/repos/{repository}/releases"),
            files: format!("https://raw.githubusercontent.com/{repository}"),
        }
    }
}

#[derive(Clone, Debug, Deserialize)]
struct Asset {
    name: String,
    browser_download_url: String,
    size: u64,
}

#[derive(Debug, Deserialize)]
struct Release {
    tag_name: String,
    draft: bool,
    prerelease: bool,
    assets: Vec<Asset>,
}

/// The newest version of a mod that has an archive for this computer.
#[derive(Clone, Debug)]
pub struct Published {
    id: String,
    version: Version,
    tag: String,
    archive: Asset,
    checksums: Asset,
    manifest: Value,
}

/// A published mod as the Mods page shows it.
#[derive(Debug, Serialize)]
pub struct Offer {
    id: String,
    title: String,
    description: Option<String>,
    version: String,
    bytes: u64,
    /// The version the player has.
    installed: Option<String>,
    /// Whether the published version is newer than the player's.
    update: bool,
    /// Why this launcher's games cannot load it.
    problem: Option<String>,
}

#[expect(
    deprecated,
    reason = "the updater installs this one: both use the same"
)]
fn client() -> Result<Client, String> {
    // The updater does the same: reqwest comes without a default of its own.
    if rustls::crypto::CryptoProvider::get_default().is_none() {
        let _ = rustls::crypto::ring::default_provider().install_default();
    }
    Client::builder()
        .user_agent("openthievius-launcher")
        .connect_timeout(Duration::from_secs(15))
        .read_timeout(Duration::from_secs(30))
        .build()
        .map_err(|error| with_causes(&error))
}

/// What is at `address`, or nothing when there is no such thing.
async fn get(client: &Client, address: &str) -> Result<Option<Vec<u8>>, String> {
    let response = client
        .get(address)
        .send()
        .await
        .map_err(|error| with_causes(&error))?;
    match response.status() {
        StatusCode::NOT_FOUND => Ok(None),
        StatusCode::FORBIDDEN | StatusCode::TOO_MANY_REQUESTS => {
            Err("GitHub takes no more questions for now, try again in an hour".to_owned())
        }
        status if !status.is_success() => Err(format!("{address} answered {status}")),
        _ => response
            .bytes()
            .await
            .map(|bytes| Some(bytes.to_vec()))
            .map_err(|error| with_causes(&error)),
    }
}

async fn need(client: &Client, address: &str) -> Result<Vec<u8>, String> {
    get(client, address)
        .await?
        .ok_or_else(|| format!("{address} is not there"))
}

/// The newest version of each mod among `releases` that has an archive for `platform`.
fn newest(releases: Vec<Release>, platform: &str) -> Vec<Published> {
    let mut newest = BTreeMap::<String, Published>::new();
    for release in releases {
        if release.draft || release.prerelease {
            continue;
        }
        let Some((id, version)) = release.tag_name.rsplit_once("-v") else {
            continue;
        };
        let Ok(version) = Version::parse(version) else {
            continue;
        };
        let asset = |name: &str| release.assets.iter().find(|asset| asset.name == name);
        let archive = asset(&format!("{id}-{version}-{platform}.zip"));
        let (Some(archive), Some(checksums)) = (archive, asset(CHECKSUMS)) else {
            continue;
        };
        if newest.get(id).is_none_or(|known| known.version < version) {
            let published = Published {
                id: id.to_owned(),
                version,
                tag: release.tag_name.clone(),
                archive: archive.clone(),
                checksums: checksums.clone(),
                manifest: Value::Null,
            };
            newest.insert(id.to_owned(), published);
        }
    }
    newest.into_values().collect()
}

/// Asks the repository for its mods. There are none when it has no release, or is not public.
pub async fn find(source: &Source) -> Result<Vec<Published>, String> {
    let client = client()?;
    let mut releases = Vec::new();
    for page in 1.. {
        let address = format!("{}?per_page={PAGE}&page={page}", source.releases);
        let Some(answer) = get(&client, &address).await? else {
            break;
        };
        let more: Vec<Release> = serde_json::from_slice(&answer)
            .map_err(|error| format!("the list of releases cannot be read ({error})"))?;
        let last = more.len() < PAGE;
        releases.extend(more);
        if last {
            break;
        }
    }
    let mut found = newest(releases, &mods::platform());
    for published in &mut found {
        let address = format!(
            "{}/{}/{}/{MANIFEST}",
            source.files, published.tag, published.id
        );
        published.manifest = serde_json::from_slice(&need(&client, &address).await?)
            .map_err(|error| format!("{address} cannot be read ({error})"))?;
    }
    Ok(found)
}

/// Whether a port of interface `ours` loads a mod made for `theirs`, both `MAJOR.MINOR`.
fn loads(ours: &str, theirs: &str) -> bool {
    let numbers = |text: &str| {
        let (major, minor) = text.split_once('.')?;
        Some((major.parse::<u32>().ok()?, minor.parse::<u32>().ok()?))
    };
    match (numbers(ours), numbers(theirs)) {
        (Some(ours), Some(theirs)) => ours.0 == theirs.0 && ours.1 >= theirs.1,
        _ => false,
    }
}

/// The published mods of a game, beside those the player has.
pub fn offers(published: &[Published], game_id: &str, installed: &[Mod]) -> Vec<Offer> {
    published
        .iter()
        .filter(|item| {
            item.manifest["games"][game_id]
                .as_array()
                .is_some_and(|versions| !versions.is_empty())
        })
        .map(|item| {
            let text = |key: &str| item.manifest[key].as_str().map(str::to_owned);
            let mine = installed
                .iter()
                .find(|known| known.kind == Kind::Native && known.name == item.id);
            let version = mine.map(|known| known.version.clone().unwrap_or_default());
            Offer {
                id: item.id.clone(),
                title: text("name").unwrap_or_else(|| item.id.clone()),
                description: text("description"),
                version: item.version.to_string(),
                bytes: item.archive.size,
                update: version.as_deref().is_some_and(|version| {
                    Version::parse(version).map_or(true, |version| version < item.version)
                }),
                installed: version,
                problem: (!loads(INTERFACE, &text("api").unwrap_or_default()))
                    .then(|| "It needs a newer launcher".to_owned()),
            }
        })
        .collect()
}

/// Whether `checksums`, lines of a SHA-256 and a file's name, has this content for this name.
fn is_intact(checksums: &str, name: &str, content: &[u8]) -> bool {
    let digest = Sha256::digest(content)
        .iter()
        .map(|byte| format!("{byte:02x}"))
        .collect::<String>();
    checksums
        .lines()
        .filter_map(|line| line.split_once("  "))
        .any(|(expected, file)| file == name && expected.eq_ignore_ascii_case(&digest))
}

fn unpack(archive: &[u8], folder: &Path) -> io::Result<()> {
    let mut archive = zip::ZipArchive::new(Cursor::new(archive)).map_err(io::Error::other)?;
    for index in 0..archive.len() {
        let mut entry = archive.by_index(index).map_err(io::Error::other)?;
        if entry.is_dir() {
            continue;
        }
        // Nothing but files, and none outside of the folder.
        let path = entry
            .enclosed_name()
            .filter(|_| !entry.is_symlink())
            .ok_or_else(|| io::Error::other("its archive names a file it must not"))?;
        let destination = folder.join(path);
        fs::create_dir_all(destination.parent().unwrap_or(folder))?;
        io::copy(&mut entry, &mut fs::File::create(destination)?)?;
    }
    Ok(())
}

/// Unpacks a downloaded archive aside, checks that it is the mod that was offered, and adds it as a folder picked by hand is.
fn put(mods: &Path, game_id: &str, item: &Published, archive: &[u8]) -> io::Result<()> {
    let waiting = mods.join(format!(".downloading-{}", item.id));
    if waiting.exists() {
        fs::remove_dir_all(&waiting)?;
    }
    let added = unpack(archive, &waiting).and_then(|()| {
        let manifest = mods::manifest(&waiting)?;
        if manifest["id"] != item.id.as_str() || manifest["version"] != item.version.to_string() {
            return Err(io::Error::other("its archive holds another mod"));
        }
        mods::add(mods, game_id, &waiting).map(drop)
    });
    let _ = fs::remove_dir_all(&waiting);
    added
}

/// Downloads the mod with this id and adds it, or writes it over the version that is there. Returns its name for people.
pub async fn install(
    published: &[Published],
    id: &str,
    mods: &Path,
    game_id: &str,
) -> Result<String, String> {
    let item = published
        .iter()
        .find(|item| item.id == id)
        .cloned()
        .ok_or_else(|| format!("{id} is not published"))?;
    let client = client()?;
    let checksums = need(&client, &item.checksums.browser_download_url).await?;
    let archive = need(&client, &item.archive.browser_download_url).await?;
    if !is_intact(
        &String::from_utf8_lossy(&checksums),
        &item.archive.name,
        &archive,
    ) {
        return Err("what was downloaded is not what was published, try again".to_owned());
    }
    let title = item.manifest["name"].as_str().unwrap_or(id).to_owned();
    let (mods, game_id) = (mods.to_owned(), game_id.to_owned());
    tauri::async_runtime::spawn_blocking(move || put(&mods, &game_id, &item, &archive))
        .await
        .map_err(|error| error.to_string())?
        .map_err(|error| error.to_string())?;
    Ok(title)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::config::ModSettings;
    use serde_json::json;
    use std::{
        io::{BufRead, BufReader, Write},
        net::TcpListener,
        thread,
    };
    use tauri::async_runtime::block_on;
    use zip::write::SimpleFileOptions;

    fn release(tag: &str, platform: &str) -> Release {
        let name = tag.replacen("-v", "-", 1);
        let asset = |name: String| json!({ "name": name, "browser_download_url": "", "size": 1 });
        serde_json::from_value(json!({
            "tag_name": tag, "draft": false, "prerelease": false,
            "assets": [asset(format!("{name}-{platform}.zip")), asset(CHECKSUMS.to_owned())],
        }))
        .unwrap()
    }

    fn versions(releases: Vec<Release>) -> Vec<String> {
        newest(releases, "here")
            .iter()
            .map(|item| format!("{} {}", item.id, item.version))
            .collect()
    }

    #[test]
    fn the_newest_version_of_each_mod_is_found_by_number() {
        let tags = ["skip-v1.9.0", "skip-v1.10.0", "swap-v1.0.0"];
        let releases = tags.map(|tag| release(tag, "here")).into();
        assert_eq!(versions(releases), ["skip 1.10.0", "swap 1.0.0"]);
    }

    #[test]
    fn a_version_without_an_archive_for_this_computer_is_passed_over() {
        let releases = vec![
            release("skip-v1.0.0", "here"),
            release("skip-v1.1.0", "there"),
        ];
        assert_eq!(versions(releases), ["skip 1.0.0"]);
    }

    #[test]
    fn drafts_and_prereleases_are_not_offered() {
        let mut draft = release("skip-v1.0.0", "here");
        draft.draft = true;
        let mut early = release("swap-v1.0.0", "here");
        early.prerelease = true;
        assert!(versions(vec![draft, early]).is_empty());
    }

    #[test]
    fn a_mod_loads_on_its_interface_and_on_later_minor_ones() {
        let answers = ["1.0", "1.1", "1.2", "2.0", ""].map(|theirs| loads("1.1", theirs));
        assert_eq!(answers, [true, true, false, false, false]);
    }

    fn manifest(version: &str) -> Value {
        json!({ "format": 1, "id": "skip", "name": "Skip it", "version": version, "api": INTERFACE,
            "games": { "sly2": ["us"] }, "plugin": { mods::platform(): "lib/skip.so" } })
    }

    fn published(version: &str) -> Published {
        let mut item = newest(vec![release(&format!("skip-v{version}"), "here")], "here").remove(0);
        item.manifest = manifest(version);
        item
    }

    fn archive(files: &[(&str, &str)]) -> Vec<u8> {
        let mut written = zip::ZipWriter::new(Cursor::new(Vec::new()));
        for (name, content) in files {
            written
                .start_file(*name, SimpleFileOptions::default())
                .unwrap();
            written.write_all(content.as_bytes()).unwrap();
        }
        written.finish().unwrap().into_inner()
    }

    fn mod_archive(version: &str) -> Vec<u8> {
        let manifest = manifest(version).to_string();
        archive(&[(MANIFEST, &manifest), ("lib/skip.so", "library")])
    }

    fn installed(mods: &Path) -> Vec<Mod> {
        mods::list(mods, &ModSettings::default())
    }

    fn offer_after(installed_version: &str, published_version: &str) -> Offer {
        let root = tempfile::tempdir().unwrap();
        let old = mod_archive(installed_version);
        put(root.path(), "sly2", &published(installed_version), &old).unwrap();
        offers(
            &[published(published_version)],
            "sly2",
            &installed(root.path()),
        )
        .remove(0)
    }

    #[test]
    fn a_newer_version_than_the_players_is_an_update() {
        assert!(offer_after("1.9.0", "1.10.0").update);
    }

    #[test]
    fn the_version_the_player_has_is_not_an_update() {
        let offer = offer_after("1.0.0", "1.0.0");
        assert_eq!(
            (offer.update, offer.installed.as_deref()),
            (false, Some("1.0.0"))
        );
    }

    #[test]
    fn a_mod_of_another_game_is_not_offered() {
        assert!(offers(&[published("1.0.0")], "sly1", &[]).is_empty());
    }

    #[test]
    fn a_mod_for_a_later_interface_is_offered_with_the_reason_it_cannot_be_used() {
        let mut item = published("1.0.0");
        item.manifest["api"] = "99.0".into();
        assert!(offers(&[item], "sly2", &[])[0].problem.is_some());
    }

    #[test]
    fn an_archive_that_holds_another_version_is_refused() {
        let root = tempfile::tempdir().unwrap();
        let other = mod_archive("2.0.0");
        assert!(put(root.path(), "sly2", &published("1.0.0"), &other).is_err());
        assert_eq!(fs::read_dir(root.path()).unwrap().count(), 0);
    }

    #[test]
    fn an_archive_that_leads_out_of_its_folder_is_refused() {
        let root = tempfile::tempdir().unwrap();
        let folder = root.path().join("folder");
        assert!(unpack(&archive(&[("../outside", "x")]), &folder).is_err());
        assert!(!root.path().join("outside").exists());
    }

    /// A repository with one mod on this computer, whose archive is served as `served`.
    fn serve(served: Vec<u8>, checksum_of: &[u8]) -> Source {
        let listener = TcpListener::bind("127.0.0.1:0").unwrap();
        let address = format!("http://{}", listener.local_addr().unwrap());
        let name = format!("skip-1.0.0-{}.zip", mods::platform());
        let asset = |name: &str| json!({ "name": name, "browser_download_url": format!("{address}/{name}"), "size": 1 });
        let releases = json!([{ "tag_name": "skip-v1.0.0", "draft": false, "prerelease": false,
            "assets": [asset(&name), asset(CHECKSUMS)] }]);
        let digest = Sha256::digest(checksum_of)
            .iter()
            .map(|byte| format!("{byte:02x}"))
            .collect::<String>();
        let answers = BTreeMap::from([
            (
                "/releases?per_page=100&page=1".to_owned(),
                releases.to_string().into_bytes(),
            ),
            (
                format!("/files/skip-v1.0.0/skip/{MANIFEST}"),
                manifest("1.0.0").to_string().into_bytes(),
            ),
            (
                format!("/{CHECKSUMS}"),
                format!("{digest}  {name}\n").into_bytes(),
            ),
            (format!("/{name}"), served),
        ]);
        thread::spawn(move || {
            for stream in listener.incoming() {
                let mut stream = stream.unwrap();
                let mut lines = BufReader::new(stream.try_clone().unwrap()).lines();
                let request = lines.next().unwrap().unwrap();
                while lines.next().is_some_and(|line| !line.unwrap().is_empty()) {}
                let path = request.split(' ').nth(1).unwrap();
                let (status, body) = match answers.get(path) {
                    Some(body) => ("200 OK", body.as_slice()),
                    None => ("404 Not Found", &[][..]),
                };
                write!(
                    stream,
                    "HTTP/1.1 {status}\r\nContent-Length: {}\r\nConnection: close\r\n\r\n",
                    body.len()
                )
                .unwrap();
                stream.write_all(body).unwrap();
            }
        });
        Source {
            releases: format!("{address}/releases"),
            files: format!("{address}/files"),
        }
    }

    fn find_and_install(source: &Source, mods: &Path) -> Result<String, String> {
        block_on(async { install(&find(source).await?, "skip", mods, "sly2").await })
    }

    #[test]
    fn a_published_mod_is_downloaded_and_listed() {
        let root = tempfile::tempdir().unwrap();
        let archive = mod_archive("1.0.0");
        find_and_install(&serve(archive.clone(), &archive), root.path()).unwrap();
        assert_eq!(installed(root.path())[0].version.as_deref(), Some("1.0.0"));
    }

    #[test]
    fn a_download_that_is_not_what_was_published_is_refused() {
        let root = tempfile::tempdir().unwrap();
        let source = serve(mod_archive("1.0.0"), b"something else");
        assert!(find_and_install(&source, root.path()).is_err());
        assert!(installed(root.path()).is_empty());
    }

    #[test]
    fn a_repository_that_is_not_public_has_no_mods() {
        let mut source = serve(Vec::new(), b"");
        source.releases += "/private";
        assert!(block_on(find(&source)).unwrap().is_empty());
    }

    /// GitHub itself, on a public repository with the same names of tags: `cargo test -- --ignored github`.
    #[test]
    #[ignore = "needs the network"]
    fn releases_are_read_from_github() {
        let address = "https://api.github.com/repos/OpenRAC/openrac-mods/releases?per_page=100";
        let answer = block_on(async { need(&client()?, address).await }).unwrap();
        let releases = serde_json::from_slice(&answer).unwrap();
        assert!(!newest(releases, "linux-x86_64").is_empty());
    }
}
