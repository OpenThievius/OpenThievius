# SPDX-License-Identifier: AGPL-3.0-or-later
# What the launcher's AppImage needs to be built, for computers that are not Linux x86-64 themselves. Ubuntu 24.04 has an older C library
# than SteamOS, so what is built here starts there.
FROM ubuntu:24.04

RUN apt-get update && apt-get install --yes --no-install-recommends \
        build-essential ca-certificates curl desktop-file-utils file git libayatana-appindicator3-dev librsvg2-dev libssl-dev \
        libwebkit2gtk-4.1-dev libxdo-dev patchelf pkg-config xdg-utils xz-utils \
    && rm -rf /var/lib/apt/lists/*

ARG NODE_VERSION=22
RUN curl --fail --silent --show-error --location "https://nodejs.org/dist/latest-v${NODE_VERSION}.x/SHASUMS256.txt" --output /tmp/sums \
    && archive="$(grep --only-matching "node-v[0-9.]*-linux-x64.tar.xz" /tmp/sums | head --lines 1)" \
    && cd /tmp && curl --fail --silent --show-error --location --remote-name "https://nodejs.org/dist/latest-v${NODE_VERSION}.x/${archive}" \
    && grep " ${archive}\$" /tmp/sums | sha256sum --check \
    && tar --extract --xz --file "${archive}" --directory /usr/local --strip-components 1 && rm "/tmp/${archive}" /tmp/sums

ENV RUSTUP_HOME=/opt/rustup CARGO_HOME=/opt/cargo PATH=/opt/cargo/bin:/usr/local/bin:/usr/bin:/bin
RUN curl --fail --silent --show-error --location https://sh.rustup.rs | sh -s -- -y --profile minimal --default-toolchain stable

# AppImage tools mount themselves, which a container does not allow: they unpack instead.
ENV APPIMAGE_EXTRACT_AND_RUN=1
