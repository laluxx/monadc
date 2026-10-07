#!/usr/bin/env python3
"""Port one upstream Nytrix infrastructure file into src/emit.

Every file that lands in src/emit goes through the same three moves, so the
tree stays diffable against upstream:

  1. swap the upstream include block for the self-contained emit headers;
  2. strip the Nytrix-specific prefixes (nyir_/NYIR_/ny_native_/...);
  3. rewrite user-facing diagnostic prose that names NYIR or the old
     ny_fn_/ny_str_ symbol vocabulary to the shared emit vocabulary.

Usage: port_emit_infra.py <upstream-path> <dest> [--include "h1.h" --include "h2.h"]
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
UPSTREAM_INCLUDE = re.compile(
    r"^\s*#include \"(?:code|base)/(?:ir|native|base)/[^\"]*\"\n", re.M)
ANY_UPSTREAM_INCLUDE = re.compile(
    r"^\s*#include \"(?:code|base)/[^\"]*\"\n", re.M)

PREFIX_MAP = (
    ("ny_native_", "native_"),
    ("nyir_", "ir_"),
    ("NYIR_", "IR_"),
    ("ny_x64_", "x64_"),
    ("ny_i386_", "i386_"),
    ("ny_mach_", "mach_"),
    ("NY_MACH_", "MACH_"),
    # base/common.h + base/util.h + base/compat.h -> emit_compat.h
    ("ny_malloc_array", "native_malloc_array"),
    ("ny_calloc_array", "native_calloc_array"),
    ("ny_realloc_array", "native_realloc_array"),
    ("ny_strndup", "native_strndup"),
    ("ny_env_enabled", "emit_env_enabled"),
    ("ny_env_truthy", "emit_env_truthy"),
    ("ny_env_enabled_default_on", "emit_env_enabled_default_on"),
    ("ny_size_add_ok", "emit_size_add_ok"),
    ("ny_size_mul_ok", "emit_size_mul_ok"),
    ("ny_process_symbol", "emit_process_symbol"),
    ("ny_parallel_for", "emit_parallel_for"),
    ("ny_parallel_stats", "emit_parallel_stats"),
    ("ny_parallel_enabled", "emit_parallel_enabled"),
    ("ny_parallel_task_fn", "emit_parallel_task_fn"),
    ("ny_builtin_alloc_kind_t", "emit_builtin_alloc_kind_t"),
    ("ny_builtin_alloc_kind", "emit_builtin_alloc_kind"),
    ("NY_BUILTIN_ALLOC_", "EMIT_BUILTIN_ALLOC_"),
    ("verbose_enabled", "emit_verbose_level()"),
    ("ny_tick_t", "emit_tick_t"),
    ("ny_ticks_", "emit_ticks_"),
    ("ny_smt_", "smt_"),
    ("ny_z3_", "z3_"),
    ("ny_trace_line", "trace_line"),
    ("ny_trace_enabled", "trace_enabled"),
    ("NY_TRACE_", "TRACE_"),
    ("NY_SEM_REP_", "IR_SEM_REP_"),
    ("NY_SEM_OWN_", "IR_SEM_OWN_"),
    ("NY_NATIVE_OOM", "NATIVE_OOM"),
    ("NY_NATIVE_UNKNOWN_ERR", "NATIVE_UNKNOWN_ERR"),
    ("NYTRIX_HAS_Z3", "MONADC_EMIT_HAS_Z3"),
    ("NYTRIX_FAST_MATH", "MONADC_EMIT_FAST_MATH"),
    ("NY_PAR_", "EMIT_PAR_"),
)

PROSE_MAP = (
    ("NYIR VM", "IR VM"),
    ("NYIR optimizer", "IR optimizer"),
    ("NYIR program", "IR program"),
    ("Canonical NYIR", "Canonical IR"),
    ("pure NYIR", "pure IR"),
    ("* NYIR", "* IR"),
    (" NYIR ", " IR "),
    ("NYIR's", "IR's"),
    ('"nyir bce: ', '"ir bce: '),
    ('"nyir inline: ', '"ir inline: '),
)

# The emit layer routes symbol-name tests through one shared vocabulary instead
# of a literal prefix, so a change of prefix cannot silently desync them.
SYMBOL_PROSE = (
    ('strncmp(in->symbol, "ny_fn_", 6) == 0',
     'native_sym_has_prefix(in->symbol, NATIVE_SYM_FN_PREFIX)'),
)

# Upstream quirks this layer must resolve rather than inherit verbatim, because
# the emit tree builds with -Werror and these do not change generated code.
KNOWN_FIXES = (
    # opt/loop.c keeps a `carried[]` array it fills and never reads. Dropping the
    # write-only array is behavior-preserving; keeping it costs a -Werror build.
    ('''  {
    bool carried[32];
    for (int q = 0; q < phi_count; ++q)
      carried[q] = true;
    for (size_t i = body_begin; i + 1 < lend; ++i) {''',
     '''  {
    for (size_t i = body_begin; i + 1 < lend; ++i) {'''),
    # opt/peephole.c recovers a value range with an empty `if` body. Say what the
    # call is for instead of leaning on a bare `;`.
    ('''              if ((!rr.has_min || !rr.has_max) &&
                  nir_value_range_at(f, facts, shr_src, i, &rr))
                ;''',
     '''              /* Widen a not-yet-tight recorded range; the result only tells
               * us whether the source is provably non-negative. */
              if (!rr.has_min || !rr.has_max)
                (void)nir_value_range_at(f, facts, shr_src, i, &rr);'''),
    # advanced.c re-exports the profile runtime accessors that profile.c owns.
    # Own the runtime state and inlining heuristics in the profile module, and
    # have ir_icp_profile / ir_kernel_hint / ir_polyhedral_nest read them via
    # the public accessors. Behavior is identical; this de-duplicates symbols.
    ('''static uint64_t ny_profile_edges;
static uint64_t ny_profile_steps;

void native_profile_set_runtime(uint64_t edges, uint64_t steps) {
  ny_profile_edges = edges;
  ny_profile_steps = steps;
}

bool native_profile_should_inline(size_t callee_insts) {
  /*
   * Hot profiles allow larger callees (up to 32 insts). NyP-style density.
   */
  size_t lim = 12;
  if (ny_profile_steps > 10000 && ny_profile_edges > 100)
    lim = 32;
  else if (ny_profile_steps > 1000)
    lim = 20;
  return callee_insts > 0 && callee_insts <= lim;
}

/*
 * Dense NyP-style ICP: count monomorphic direct CALL targets in the function.
 * When a single symbol dominates (>= 2 sites, or unique among multi-call),
 * boost profile so inline_small admits that callee's body.
 */
bool ir_icp_profile(ir_func_t *f) {''',
     '''/*
 * Dense profile-style ICP: count monomorphic direct CALL targets in the function.
 * When a single symbol dominates (>= 2 sites, or unique among multi-call),
 * boost profile so inline_small admits that callee's body.
 */
bool ir_icp_profile(ir_func_t *f) {'''),
    ('''  bool mono = (nsym == 1 && total_calls >= 1) ||
              (best * 3 >= (unsigned)total_calls * 2 && best >= 2);
  if (mono) {
    uint64_t steps = ny_profile_steps < 2000 ? 2000 : ny_profile_steps;
    uint64_t edges =
        ny_profile_edges < 200 ? 200 : ny_profile_edges + best * 10;
    native_profile_set_runtime(edges, steps);
  } else if (ny_profile_steps >= 100 && ny_profile_edges < 200) {
    native_profile_set_runtime(ny_profile_edges + 100, ny_profile_steps);
  }
  return true;
}

uint64_t native_profile_edges(void) { return ny_profile_edges; }
uint64_t native_profile_steps(void) { return ny_profile_steps; }''',
     '''  bool mono = (nsym == 1 && total_calls >= 1) ||
              (best * 3 >= (unsigned)total_calls * 2 && best >= 2);
  if (mono) {
    uint64_t steps = native_profile_steps();
    uint64_t edges = native_profile_edges();
    if (steps < 2000)
      steps = 2000;
    if (edges < 200)
      edges = 200;
    else
      edges += best * 10;
    native_profile_set_runtime(edges, steps);
  } else if (native_profile_steps() >= 100 && native_profile_edges() < 200) {
    native_profile_set_runtime(native_profile_edges() + 100,
                               native_profile_steps());
  }
  return true;
}'''),
    ('''    if (trip2 >= 2 && trip >= 2 && trip * trip2 <= 64) {
      if (ny_profile_steps < 3000)
        native_profile_set_runtime(ny_profile_edges + 20, 3000);
    }''',
     '''    if (trip2 >= 2 && trip >= 2 && trip * trip2 <= 64) {
      if (native_profile_steps() < 3000)
        native_profile_set_runtime(native_profile_edges() + 20, 3000);
    }'''),
    ('''    if (strncmp(name, "ny_fn_", 6) == 0 && strcmp(cname, name + 6) == 0)
      return &ir_inline_callees[i];
    if (strncmp(cname, "ny_fn_", 6) == 0 && strcmp(cname + 6, name) == 0)
      return &ir_inline_callees[i];''',
     '''    if (native_sym_has_prefix(name, NATIVE_SYM_FN_PREFIX) &&
        strcmp(cname, name + NATIVE_SYM_PREFIX_LEN(NATIVE_SYM_FN_PREFIX)) == 0)
      return &ir_inline_callees[i];
    if (native_sym_has_prefix(cname, NATIVE_SYM_FN_PREFIX) &&
        strcmp(cname + NATIVE_SYM_PREFIX_LEN(NATIVE_SYM_FN_PREFIX), name) == 0)
      return &ir_inline_callees[i];'''),
    ('''  uint64_t edges = ny_profile_edges + 50 + kernel_calls * 25;
  if (ny_profile_steps < steps)''',
     '''  uint64_t edges = native_profile_edges() + 50 + kernel_calls * 25;
  if (native_profile_steps() < steps)'''),
)


def rewrite(text: str, includes: list[str], origin: str) -> str:
    # Strip the upstream include block, then re-enter through the self-contained
    # emit headers: ir.h is the IR contract, ir_internal.h the shared internals,
    # emit_compat.h the base/ shims, objbuf.h the pooled-symbol lookups.
    text = ANY_UPSTREAM_INCLUDE.sub("", text)
    block = "".join(f'#include "{inc}"\n' for inc in includes)
    # Anchor on the first system include when the file has one; otherwise fall
    # back to just after the leading block comment.
    anchored, n = re.subn(r"\n*#include <", "\n" + block + "\n#include <",
                          text, count=1)
    if not n:
        anchored = re.sub(r"(\A/\*.*?\*/)",
                          lambda m: m.group(1) + "\n" + block.rstrip("\n"),
                          text, count=1, flags=re.S)
    text = anchored
    for old, new in PREFIX_MAP:
        text = text.replace(old, new)
    for old, new in PROSE_MAP:
        text = text.replace(old, new)
    for old, new in SYMBOL_PROSE:
        text = text.replace(old, new)
    for old, new in KNOWN_FIXES:
        text = text.replace(old, new)
    note = f" * Ported from Nytrix {origin} (MIT, Copyright (c) 2026 x3ric)."
    if note not in text:
        text = re.sub(r"(\A/\*.*?\n)( \*/)", lambda m: m.group(1) + " *\n" + note + "\n" + m.group(2),
                      text, count=1, flags=re.S)
    return text


def main(argv: list[str]) -> int:
    if len(argv) < 3:
        print(__doc__, file=sys.stderr)
        return 2
    src, dest = Path(argv[1]), Path(argv[2])
    includes = [argv[i + 1] for i, a in enumerate(argv) if a == "--include"]
    out = rewrite(src.read_text(), includes, str(src).split("/src/code/", 1)[-1])
    dest.write_text(out)

    cmd = [
        "cc", "-std=c99", "-Wall", "-Wextra", "-Werror",
        "-Wno-unused-parameter", "-Isrc/emit", "-D_GNU_SOURCE",
        "-c", str(dest), "-o", "/tmp/opencode/port_check.o",
    ]
    proc = subprocess.run(cmd, cwd=REPO, capture_output=True, text=True)
    residual = sorted(set(re.findall(r"\bny[a-z_0-9]*|\bNY[A-Z_0-9]*", out)))
    print(f"{dest}: {len(out.splitlines())} lines; residual={residual or 'none'}")
    if proc.returncode:
        print(proc.stderr[:4000], file=sys.stderr)
        return 1
    print("compiles clean")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))