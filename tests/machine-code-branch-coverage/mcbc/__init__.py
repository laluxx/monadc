"""Machine-code branch coverage suite for MonadC (mcbc).

Layers:
  A. instrumented — GCC --coverage (+ -fcondition-coverage) build of the
     compiler, corpus run, gcov JSON aggregation into branch-arc and
     condition-term coverage with per-subsystem rollups.
  B. hwtrace — zero-instrumentation branch coverage via perf hardware
     traces (Intel PT > LBR > AMD IBS), decoded to seen-branch sites.
  C. disasm — objdump census of every conditional-branch site in the
     linked compiler binary, with redacted review snapshots and an audit
     join against layer A.
  C2. generated — branch census of executables the compiler emits, to
     prove that control-flow constructs produce real machine branches.

Named after the Zig 0.14+ fuzzer-coverage architecture (inline counters
+ PC tables + content-hashed seen-bitmaps + DWARF resolution) and Zig
0.17's redacted objdump snapshot testing; see research/ for the full
survey.  Suite-internal; import paths assume tests/ on sys.path via run.py.
"""

__version__ = "1.0.0"
