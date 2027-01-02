# SPDX-License-Identifier: AGPL-3.0-or-later
# PlayStation Vita toolchain that can build game libraries. Flags must be kept
# in sync with hlsdk-portable's xcompile.py and wscript

include("$ENV{VITASDK}/share/vita.toolchain.cmake")

# the engine gives libc and libstdc++ to the libraries, see vita-rtld
set(GAMELIB_LINK_FLAGS "-Wl,--hash-style=sysv -Wl,-q -Wl,-z,nocopyreloc -mtune=cortex-a9 -mfpu=neon -Wl,-no-enum-size-warning -fno-short-enums -nostdlib -Wl,--unresolved-symbols=ignore-all")
set(GAMELIB_COMPILE_FLAGS "-mtune=cortex-a9 -mfpu=neon -fno-optimize-sibling-calls -fno-short-enums -Wno-attributes")
set(GAMELIB_COMPILE_FLAGS_CXX "-fno-use-cxa-atexit -fno-exceptions")

set(CMAKE_PROJECT_INCLUDE "${CMAKE_CURRENT_LIST_DIR}/shared_libs.cmake")
