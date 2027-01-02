# SPDX-License-Identifier: AGPL-3.0-or-later
# Included after each project() call. Console SDKs tell CMake that there are no
# shared libraries and it silently makes static ones, so teach it how to link them

# may be included again for nested projects
if(NOT GAMELIB_FLAGS_SET)
	set(GAMELIB_FLAGS_SET TRUE)

	set_property(GLOBAL PROPERTY TARGET_SUPPORTS_SHARED_LIBS TRUE)
	set(CMAKE_SHARED_LIBRARY_SUFFIX ".so")
	set(CMAKE_SHARED_MODULE_SUFFIX ".so")
	set(CMAKE_POSITION_INDEPENDENT_CODE ON)

	foreach(lang C CXX)
		set(CMAKE_SHARED_LIBRARY_${lang}_FLAGS "-fPIC")
		set(CMAKE_SHARED_LIBRARY_CREATE_${lang}_FLAGS "-shared")
		set(CMAKE_SHARED_MODULE_${lang}_FLAGS "-fPIC")
		set(CMAKE_SHARED_MODULE_CREATE_${lang}_FLAGS "-shared")
		# these are for executables, which we don't build
		set(CMAKE_${lang}_STANDARD_LIBRARIES "")
		string(APPEND CMAKE_${lang}_FLAGS " ${GAMELIB_COMPILE_FLAGS}")
	endforeach()
	string(APPEND CMAKE_CXX_FLAGS " ${GAMELIB_COMPILE_FLAGS_CXX}")
	string(APPEND CMAKE_SHARED_LINKER_FLAGS " ${GAMELIB_LINK_FLAGS}")
	string(APPEND CMAKE_MODULE_LINKER_FLAGS " ${GAMELIB_LINK_FLAGS}")
endif()
