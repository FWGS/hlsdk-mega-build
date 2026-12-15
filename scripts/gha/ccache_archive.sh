#!/bin/bash
# SPDX-License-Identifier: AGPL-3.0-or-later

# Packs the ccache directory into a single archive for actions/cache and back.
#
# actions/cache compresses with plain zstd, and so does ccache for each file
# on its own. Neither can see that the objects of all these mods are mostly the
# same code and debug info over and over again. So ccache is told to keep its
# files uncompressed (CCACHE_NOCOMPRESS), and they are archived here instead:
# ordered by size, which puts near identical objects next to each other, and
# with long distance matching enabled. The result is 1.5 times (GCC) to 3 times
# (Clang) smaller than what per-file compression at level 5 takes.
#
# Run from the workspace root: ccache_archive.sh unpack|pack

set -o pipefail

CACHE_DIR=.ccache # CCACHE_DIR, relative to the workspace
ARCHIVE=ccache.tar.zst

case "$1" in
unpack)
	[ -f "$ARCHIVE" ] || exit 0

	# a broken archive only means a cold build
	if ! zstd -dc "$ARCHIVE" | tar -xf -; then
		echo "::warning::couldn't unpack $ARCHIVE, starting with an empty ccache"
		rm -rf "$CACHE_DIR"
	fi

	# don't let actions/cache save it again if this run doesn't get to pack
	rm -f "$ARCHIVE"
	;;
pack)
	[ -d "$CACHE_DIR" ] || exit 0

	# CCACHE_MAXSIZE is only a guard for the disk space, what really bounds the
	# archive is this: drop everything that recent runs didn't need
	ccache --evict-older-than 5d > /dev/null

	ccache -s

	# wc prints "size path" for each file and a total line for each batch.
	# Absolute paths, so it's never find.exe and sort.exe from Windows
	/usr/bin/find "$CACHE_DIR" -type f ! -path "$CACHE_DIR/tmp/*" -print0 |
		xargs -0 wc -c |
		awk '$2 != "total"' |
		/usr/bin/sort -n |
		sed 's/^ *[0-9]* //' > ccache-files.txt || exit 1

	# an empty list would silently save an empty cache
	[ -s ccache-files.txt ] || exit 1

	# 128 MB window is the largest one that the decompressor accepts without
	# extra flags, and bigger ones don't help with this file order anyway
	tar -cf - -T ccache-files.txt | zstd -q -T0 -10 --long=27 -o "$ARCHIVE" || exit 1
	rm -f ccache-files.txt

	ls -l "$ARCHIVE"
	;;
*)
	echo "usage: $0 unpack|pack" >&2
	exit 1
	;;
esac
