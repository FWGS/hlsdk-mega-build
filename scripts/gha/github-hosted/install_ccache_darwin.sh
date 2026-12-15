#!/bin/bash
# SPDX-License-Identifier: AGPL-3.0-or-later

# Sourced by deps_apple.sh and deps_ios.sh: GitHub's macOS images don't ship
# ccache. Use the upstream release, it's a single universal (x86_64 + arm64)
# binary that only depends on system libraries. Homebrew doesn't provide
# bottles for Intel anymore, there it builds ccache with all of its build
# dependencies (cmake, llvm, rust...) from source, which takes hours
CCACHE_VERSION=4.14.4
CCACHE_SHA256=de1429cbcd37d761c5b01153aa99f6f7df7b9a6796d0bd6661bea72782954c72
CCACHE_ARCHIVE="ccache-$CCACHE_VERSION-darwin.tar.gz"

wget "https://github.com/ccache/ccache/releases/download/v$CCACHE_VERSION/$CCACHE_ARCHIVE" || exit 1
echo "$CCACHE_SHA256  $CCACHE_ARCHIVE" | shasum -a 256 -c || exit 1

mkdir -p ccache/bin ccache/libexec
tar -xzf "$CCACHE_ARCHIVE" -C ccache/bin --strip-components=1 "ccache-$CCACHE_VERSION-darwin/ccache" || exit 1
rm -f "$CCACHE_ARCHIVE"

# masquerade directory, build scripts put it in front of PATH
for COMPILER in cc c++ gcc g++ clang clang++; do
	ln -sf ../bin/ccache "ccache/libexec/$COMPILER"
done

# make ccache itself visible to the following workflow steps
if [ -n "$GITHUB_PATH" ]; then
	echo "$PWD/ccache/bin" >> "$GITHUB_PATH"
fi
