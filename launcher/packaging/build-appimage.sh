#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# build-appimage.sh [PROGRAM ...]: builds the launcher's AppImage. With the games' programs for Linux x86-64, each named as its game
# (sly1, sly2), the player needs no compiler. They (prepare_sly1.py, prepare_sly2.py) hold nothing read from a disc: the player's own is
# read while the game runs.
set -euo pipefail

programs=()
for program in "$@"; do
    programs+=("$(realpath "$program")")
done
repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$repo_root/launcher"
options=()
rm -rf target/programs
if [[ ${#programs[@]} -gt 0 ]]; then
    mkdir -p target/programs
    install --mode=755 "${programs[@]}" target/programs/
    options=(--config packaging/included-program.json)
fi
npm ci
npm run tauri -- build --bundles appimage ${options[@]+"${options[@]}"}

artifact_dir="$repo_root/launcher/target/release/bundle/appimage"
artifact="$(find "$artifact_dir" -maxdepth 1 -type f -name '*.AppImage' -print -quit)"
if [[ -z "$artifact" || ! -s "$artifact" ]]; then
    printf 'Tauri did not produce an AppImage in %s\n' "$artifact_dir" >&2
    exit 1
fi
chmod +x "$artifact"
printf 'Built %s\n' "$artifact"
