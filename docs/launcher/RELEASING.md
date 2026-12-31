# Releasing the launcher

The launcher is released as an AppImage for Linux x86-64, the Steam Deck's system, with the Sly 2 program in it. An installed
launcher finds the next release and replaces itself. `.github/workflows/launcher-release.yml` does all of it on GitHub.

## Channels

| Channel | Release that launchers read | What is on it | How it gets there |
|---|---|---|---|
| Stable | `launcher-stable` | the versions tagged `launcher-vX.Y.Z` | push the tag |
| Development | `launcher-dev` | builds of any branch, `X.Y.Z-dev.N` | run the workflow by hand |

A channel is a GitHub release with a fixed name that holds `latest.json`: the version, the notes, the address of the AppImage and its
signature. A launcher starts on the channel it was released on, and **Settings → Updates** changes it. On its own channel it is only
offered a newer version. After a change it is offered whatever is on the other channel, so a development build can go back to an older
stable release.

`X.Y.Z` of a development build is the next patch after the version in `launcher/tauri.conf.json`. `N` is the number of minutes from
2025-01-01 to the start of the release job. The build started last is therefore always the newest, also when its branch is older.

## Try a branch on a Steam Deck

1. Push the branch, then run the workflow on it:

   ```sh
   gh workflow run launcher-release.yml --ref my-branch
   gh run watch
   ```

   GitHub only knows the workflow once it is on `master`.
2. The first time, download the AppImage from the
   [`launcher-dev` release](https://github.com/OpenThievius/OpenThievius/releases/tag/launcher-dev) and install it as the
   [README](../../README.md#linux-and-steam-deck) says. It must be in a folder you can write to.
3. From then on, start the launcher: it offers the build. After **Later** it asks about that build again in three days; the **Update**
   button in the header stays.

There is one development channel: everyone on it gets the build made last. The builds are public.

If you once picked a game program by hand, the launcher keeps playing that one. The **Game program** tile then says *Your own*, and
**Use the included one** goes back to the program that is updated.

## Make a stable release

1. Set the version in `launcher/tauri.conf.json` and merge it. Try a development build of that commit first.
2. Tag the commit on `master` and push the tag, which must name the same version:

   ```sh
   git tag launcher-v0.2.0 && git push origin launcher-v0.2.0
   ```

The release's notes are its commits since the tag before. If the workflow fails after it made the release `launcher-vX.Y.Z`, delete
that release (not the tag) and run the failed job again.

## What the workflow does

1. **program**: builds the Sly 2 program in the image of `port/packaging/linux`, with `prepare_sly2.py` and no disc.
2. **release**: names the version (`tools/launcher_release.py`), builds the AppImage around the program
   (`launcher/packaging/build-appimage.sh`), signs it, and publishes it (`tools/publish_launcher.sh`). `latest.json` goes last, so
   a run that fails leaves the channel as it was. The development channel keeps its two newest builds.

**Never release a program that was built with a disc**: it can hold code translated from that disc. The workflow has no disc, and none may
be added to it. As long as the port translates the VU1 programs from the disc, a released program interprets them and is slower than
one you build yourself.

## The key

Every AppImage is signed, together with its version. The launcher refuses one that is not signed with the key it knows, or that is signed
for another version than `latest.json` says. The public half is `plugins.updater.pubkey` in `launcher/tauri.conf.json`; without it the
workflow stops. The private half is only in the repository's secrets and with the maintainer.

**If the private key is lost, installed launchers cannot be updated any more**: everyone has to download the launcher again.

To make it, once, on a Mac, in `launcher/`:

```sh
key="$HOME/openthievius-launcher.key"
npx tauri signer generate --write-keys "$key"        # asks for a password
gh secret set TAURI_SIGNING_PRIVATE_KEY < "$key"
gh secret set TAURI_SIGNING_PRIVATE_KEY_PASSWORD     # asks for the same password
security add-generic-password -s openthievius-launcher -a TAURI_SIGNING_PRIVATE_KEY -w "$(cat "$key")"
security add-generic-password -s openthievius-launcher -a TAURI_SIGNING_PRIVATE_KEY_PASSWORD -w
cat "$key.pub"                                       # goes into tauri.conf.json
```

Check that the Keychain gives the key back (`security find-generic-password -s openthievius-launcher -a TAURI_SIGNING_PRIVATE_KEY -w`
prints the same text as the file), then delete the file `openthievius-launcher.key`.

## Take a bad release back

Upload the `latest.json` of the version before to the channel again, or delete it from the channel to offer nothing. Launchers that
already took the bad version stay on it: they are only offered a newer one, so release a fixed version.

```sh
gh release delete-asset launcher-stable latest.json
```
