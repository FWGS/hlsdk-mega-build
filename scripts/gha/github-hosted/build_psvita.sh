#!/bin/bash
# SPDX-License-Identifier: AGPL-3.0-or-later

export VITASDK=/usr/local/vitasdk
export PATH="$VITASDK/bin:$PATH"

WAF_CONFIGURE_OPTS="--psvita"
CMAKE_CONFIGURE_OPTS="-DCMAKE_TOOLCHAIN_FILE=$PWD/scripts/gha/cmake/psvita.cmake"

# the compilers are already wrapped with ccache, see the deps script
CCACHE_WRAPPED=1

source scripts/gha/build_common.sh
