cmake_minimum_required(VERSION 3.16)
project(glyph_ir_v07 LANGUAGES C)

set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_C_EXTENSIONS OFF)

set(GLYPH_SOURCES
    src/util.c
    src/sha256.c
    src/hash.c
    src/schema.c
    src/builder.c
    src/seal.c
    src/verify.c
    src/diagnostic.c
    src/qtt_import.c
    src/render.c)

add_library(glyph STATIC ${GLYPH_SOURCES})
target_include_directories(glyph PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include)
target_include_directories(glyph PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/src)

function(glyph_strict target)
    if(CMAKE_C_COMPILER_ID MATCHES "Clang|GNU")
        target_compile_options(${target} PRIVATE -Wall -Wextra -Wpedantic -Werror)
    endif()
endfunction()
glyph_strict(glyph)

# Production Monad bridge. Keep it out of the trusted standalone kernel: callers
# opt in by pointing GLYPH_MONAD_ROOT at the source directory containing qtt/,
# reader.h, types.h and effects/.
set(GLYPH_MONAD_ROOT "" CACHE PATH "Monad source root for the native QTT bridge")
if(GLYPH_MONAD_ROOT)
    add_library(glyph_monad_qtt_bridge STATIC integration/monad_qtt.c)
    target_include_directories(glyph_monad_qtt_bridge PUBLIC
        ${CMAKE_CURRENT_SOURCE_DIR}/include
        ${GLYPH_MONAD_ROOT})
    target_link_libraries(glyph_monad_qtt_bridge PUBLIC glyph)
    glyph_strict(glyph_monad_qtt_bridge)
endif()

# Optional operational backend adapter. Emit remains a sibling compiler
# subsystem; Glyph's trusted kernel does not depend on machine code generation.
# Consumers must provide both an Include root and an independently built Emit
# static archive, not an accidental build-order or relative path assumption.
set(GLYPH_EMIT_ROOT "" CACHE PATH "Monad Emit source directory (contains ir.h)")
set(GLYPH_EMIT_LIBRARY "" CACHE FILEPATH "Compiled Monad Emit static archive")
if(GLYPH_EMIT_ROOT)
    if(NOT EXISTS "${GLYPH_EMIT_ROOT}/ir.h")
        message(FATAL_ERROR "GLYPH_EMIT_ROOT must contain ir.h")
    endif()
    if(NOT EXISTS "${GLYPH_EMIT_LIBRARY}")
        message(FATAL_ERROR "GLYPH_EMIT_LIBRARY must name the built Emit archive")
    endif()
    add_library(glyph_emit_bridge STATIC integration/glyph_emit.c)
    target_include_directories(glyph_emit_bridge PRIVATE ${GLYPH_EMIT_ROOT})
    target_include_directories(glyph_emit_bridge PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include)
    target_link_libraries(glyph_emit_bridge PUBLIC glyph ${GLYPH_EMIT_LIBRARY})
    glyph_strict(glyph_emit_bridge)
    if(GLYPH_MONAD_ROOT)
        add_library(glyph_emit_qtt_artifact STATIC integration/glyph_emit_artifact.c)
        target_include_directories(glyph_emit_qtt_artifact PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include)
        target_link_libraries(glyph_emit_qtt_artifact PUBLIC
            glyph_emit_bridge glyph_monad_qtt_bridge)
        glyph_strict(glyph_emit_qtt_artifact)
    endif()
endif()

include(CTest)
if(BUILD_TESTING)
    foreach(test_name kernel qtt_import render instance_schema)
        add_executable(glyph_${test_name}_tests tests/test_${test_name}.c)
        target_include_directories(glyph_${test_name}_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
            ${CMAKE_CURRENT_SOURCE_DIR}/src)
        target_link_libraries(glyph_${test_name}_tests PRIVATE glyph)
        glyph_strict(glyph_${test_name}_tests)
        add_test(NAME glyph_${test_name}_tests COMMAND glyph_${test_name}_tests)
    endforeach()

    add_executable(glyph_qtt_native_tests
        tests/test_qtt_native.c
        integration/monad_qtt.c)
    target_include_directories(glyph_qtt_native_tests PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/tests/qtt_mock
        ${CMAKE_CURRENT_SOURCE_DIR}/include
        ${CMAKE_CURRENT_SOURCE_DIR}/src)
    target_link_libraries(glyph_qtt_native_tests PRIVATE glyph)
    glyph_strict(glyph_qtt_native_tests)
    add_test(NAME glyph_qtt_native_tests COMMAND glyph_qtt_native_tests)
endif()
