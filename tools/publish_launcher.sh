#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# publish_launcher.sh VERSION APPIMAGE [TAG]: puts a signed AppImage (APPIMAGE.sig beside it) on a channel, for .github/workflows/launcher-release.yml.
# The manifest goes last: until then, launchers are offered the release before.
set -euo pipefail

version="$1" appimage="$2" tag="${3:-}"
repository="${GITHUB_REPOSITORY:?}"
commit="$(git rev-parse HEAD)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

# A channel's own release is made the first time it is needed. It is never the repository's "latest" one.
ensure_channel() {
    gh release view "$1" --repo "$repository" > "$work/view" 2>&1 && return
    grep --quiet "release not found" "$work/view" || { cat "$work/view" >&2; return 1; }
    gh release create "$1" --repo "$repository" --target "$commit" --prerelease --title "$2" --notes "$3"
}

if [[ -n "$tag" ]]; then
    channel="launcher-stable" files="$tag"
    previous="$(git describe --tags --abbrev=0 --match 'launcher-v*' "$tag^" 2>/dev/null || true)"
    git log --max-count 50 --format='- %s' "${previous:+$previous..}$tag" > "$work/notes"
    gh release create "$tag" --repo "$repository" --verify-tag --title "Launcher $version" --notes-file "$work/notes" "$appimage"
    ensure_channel "$channel" "Launcher: stable channel" "What stable launchers read to find updates. Download the launcher from the newest \"Launcher\" release."
else
    channel="launcher-dev" files="launcher-dev"
    printf 'Built from %s (%s).\n\n' "${GITHUB_REF_NAME:-a branch}" "${commit:0:9}" > "$work/notes"
    git log --max-count 10 --format='- %s' >> "$work/notes"
    ensure_channel "$channel" "Launcher: development builds" "The newest development builds, less tested than a release."
    gh release upload "$files" --repo "$repository" "$appimage"
fi

python3 "$(dirname "$0")/launcher_release.py" manifest --version "$version" --signature "$appimage.sig" --notes "$work/notes" \
    --url "https://github.com/$repository/releases/download/$files/$(basename "$appimage")" --out "$work/latest.json"
gh release upload "$channel" --repo "$repository" --clobber "$work/latest.json"

# A launcher that is downloading the build before this one can finish: the newest two stay.
if [[ -z "$tag" ]]; then
    gh release view "$files" --repo "$repository" --json assets \
        --jq '[.assets[] | select(.name | endswith(".AppImage"))] | sort_by(.createdAt) | reverse | .[2:][].name' |
        while read -r old; do gh release delete-asset "$files" "$old" --repo "$repository" --yes < /dev/null; done
fi
