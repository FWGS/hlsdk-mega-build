#!/bin/bash
# SPDX-License-Identifier: AGPL-3.0-or-later

# transparently route compilers through ccache
if [ -d "$PWD/ccache/libexec" ]; then
	export PATH="$PWD/ccache/libexec:$PATH"
fi

source scripts/gha/build_common.sh
