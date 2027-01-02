# SPDX-License-Identifier: AGPL-3.0-or-later
# Nintendo Switch toolchain that can build game libraries. Link flags must be
# kept in sync with hlsdk-portable's xcompile.py and wscript

include("$ENV{DEVKITPRO}/cmake/Switch.cmake")

# the engine gives libc, libstdc++ and libnx to the libraries, see libsolder.
# It only supports SysV hashes
set(GAMELIB_LINK_FLAGS "-fPIE -specs=$ENV{DEVKITPRO}/libnx/switch.specs -Wl,--hash-style=sysv -rdynamic -nostdlib -nostartfiles")
set(GAMELIB_COMPILE_FLAGS "-D_GNU_SOURCE -fvisibility=hidden")
set(GAMELIB_COMPILE_FLAGS_CXX "-fno-exceptions")

set(CMAKE_PROJECT_INCLUDE "${CMAKE_CURRENT_LIST_DIR}/shared_libs.cmake")
