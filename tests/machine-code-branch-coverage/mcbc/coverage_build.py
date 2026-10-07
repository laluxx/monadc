"""Layer A step 1: the instrumented compiler build.

Configures an out-of-tree CMake build of the compiler with GCC arc
instrumentation (--coverage = -fprofile-arcs -ftest-coverage) plus
-fcondition-coverage (GCC 14+ MC/DC-style condition recording). The
coverage build dir (build-coverage/) is a cache: incremental rebuilds
only recompile what changed.
"""
from __future__ import annotations

from .util import COVERAGE_BUILD_DIR, ROOT, have_tool, log, run

COVERAGE_CFLAGS = "--coverage -fcondition-coverage -fprofile-arcs -fno-omit-frame-pointer"


def build_coverage_compiler(*, skip: bool = False, jobs: int = 8, opt: str = "-O1"):
    """Return the path to the instrumented monad binary, building if needed."""
    from pathlib import Path

    binary = COVERAGE_BUILD_DIR / "monad"
    archives_ok = all(
        (COVERAGE_BUILD_DIR / name).exists()
        for name in ("libmonad.a", "libmonad-live.a")
    )
    if skip and binary.exists() and archives_ok:
        log("instrument", f"reusing existing coverage build: {binary}")
        return binary

    if not have_tool("cmake"):
        raise RuntimeError("cmake is required for the instrumented coverage build")
    if not have_tool("gcov"):
        raise RuntimeError("gcov is required for branch-arc coverage")

    configure = run(
        [
            "cmake", "-S", str(ROOT), "-B", str(COVERAGE_BUILD_DIR),
            "-DCMAKE_BUILD_TYPE=RelWithDebInfo",
            f"-DCMAKE_C_FLAGS={COVERAGE_CFLAGS} {opt} -g",
        ],
        capture=True,
    )
    if configure.returncode != 0:
        raise RuntimeError(
            "cmake configure failed for build-coverage:\n"
            + (configure.stderr or configure.stdout)[-4000:]
        )
    build = run(
        # monad_live produces libmonad-live.a beside libmonad.a; the emitted-program
        # link step expects both archives next to the compiler binary.
        ["cmake", "--build", str(COVERAGE_BUILD_DIR), "--target", "monad",
         "--target", "monad_live", "-j", str(jobs)],
        timeout=3600,
        capture=True,
    )
    if build.returncode != 0 or not binary.exists():
        raise RuntimeError(
            "coverage build failed:\n" + (build.stderr or build.stdout)[-4000:]
        )
    log("instrument", f"coverage compiler ready: {binary}")
    return binary


def reset_counters() -> int:
    """Delete accumulated .gcda files so a run measures exactly one corpus."""
    count = 0
    for gcda in COVERAGE_BUILD_DIR.rglob("*.gcda"):
        gcda.unlink()
        count += 1
    return count
