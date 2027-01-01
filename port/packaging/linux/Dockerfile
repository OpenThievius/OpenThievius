# SPDX-License-Identifier: AGPL-3.0-or-later
# What a Linux x86-64 build of the port needs. Ubuntu 24.04 has an older C library than SteamOS, so what is built here starts there.
# SDL is linked in: the player's computer does not need it. No game data goes into this image.
FROM ubuntu:24.04

RUN apt-get update && apt-get install --yes --no-install-recommends \
        ca-certificates clang-20 cmake curl git lld-20 llvm-20 make ninja-build pkg-config python3 \
        libasound2-dev libdbus-1-dev libdecor-0-dev libdrm-dev libegl-dev libgbm-dev libgl-dev libgles-dev libibus-1.0-dev \
        libpipewire-0.3-dev libpulse-dev libudev-dev libwayland-dev libx11-dev libxcursor-dev libxext-dev libxfixes-dev libxi-dev \
        libxkbcommon-dev libxrandr-dev libxss-dev libxtst-dev wayland-protocols \
    && rm -rf /var/lib/apt/lists/*

# Clang 18, the default here, crashes when it is asked for the layouts of the game's structs.
RUN for tool in clang clang++ ld.lld llvm-nm llvm-objcopy llvm-ar llvm-ranlib; do ln --symbolic "/usr/bin/${tool}-20" "/usr/local/bin/${tool}"; done
ENV CC=clang CXX=clang++

ARG SDL_VERSION=3.4.18
ARG SDL_SHA256=9c75cf16330322c217dedd2e0609f1124f1b54b8633e763467b4684d0f4334a3
RUN curl --fail --silent --show-error --location --output /tmp/sdl.tar.gz \
        "https://github.com/libsdl-org/SDL/releases/download/release-${SDL_VERSION}/SDL3-${SDL_VERSION}.tar.gz" \
    && echo "${SDL_SHA256}  /tmp/sdl.tar.gz" | sha256sum --check \
    && mkdir /tmp/sdl && tar --extract --file /tmp/sdl.tar.gz --directory /tmp/sdl --strip-components 1 \
    && cmake -S /tmp/sdl -B /tmp/sdl/build -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/usr \
        -DSDL_SHARED=OFF -DSDL_STATIC=ON -DSDL_TESTS=OFF \
    && cmake --build /tmp/sdl/build && cmake --install /tmp/sdl/build && rm -rf /tmp/sdl /tmp/sdl.tar.gz

# OpenGL without a graphics card, for the tests and the start without a disc (.github/workflows/checks.yml). The build does not use it.
RUN apt-get update && apt-get install --yes --no-install-recommends libgl1-mesa-dri && rm -rf /var/lib/apt/lists/*
