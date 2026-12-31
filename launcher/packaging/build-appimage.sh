#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# build-appimage.sh [PROGRAM]: builds the launcher's AppImage. With PROGRAM, the Sly 2 program for Linux x86-64, the player needs no compiler.
# Never share an AppImage whose program was built with a disc (build_sly2.py --disc, prepare_sly2.py): it holds code translated from that disc.
set -euo pipefail

program="${1:+$(realpath "$1")}"
repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$repo_root/launcher"
options=()
rm -rf target/programs
if [[ -n "$program" ]]; then
    install -D --mode=755 "$program" target/programs/sly2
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
