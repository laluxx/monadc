/*
 * IR optimization pipeline: sequences passes in order, manages
 * per-pass verification, statistics, and early-stop diagnostics.
 *
 * O1 passes: const_fold, sccp, copy_prop, cse, peephole, cfg_simplify,
 *   dce, licm, strength_reduce, alias_store_sink, null_align_facts,
 *   bounds_check_elim, redundant_load_elim.
 *
 * O2 adds: loop_rotate, scev_lite, irce, loop_idiom, loop_interchange,
 *   loop_versioning, loop_predication, loop_unswitch, loop_vectorize,
 *   iv_elim, loop_unroll, inline_general, inline_small.
 *
 * O3 adds: slp_vectorize, unroll_jam, softpipe_rewrite,
 *   tbuf_private_object, sroa_scalar, dead_store_elim,
 *   adce, icp_profile, block_layout.
 *
 * NOP bloat: licm and alias_store_sink (the loop-phase NOP producers)
 * are followed by ir_compact_if_sparse, which drains IR_NOPs
 * immediately so the instruction array doesn't grow across loop passes;
 * other phase tails already compact.
 *
 * References:
 *  QBE (https://c9x.me/git/qbe.git, e786f06032fefa2e3790d6b1c9e31ed138f475a6)
 *   — compact, independently verifiable CFG/SSA pass boundaries. This
 *   pipeline is Nytrix-owned; no QBE source is incorporated.
 *  Cooper & Torczon — Engineering a Compiler, 2nd Ed., Ch.9
 *   (pass ordering, dataflow analysis structure).
 *  Muchnick — Advanced Compiler Design and Implementation, Ch.12
 *   (phase coupling, pass dependencies).
 *  LLVM — Pass Manager Documentation (llvm.org/docs/Passes.html)
 *   (canonical O2 pipeline order).
 *
 * Ported from Nytrix ir/opt/pipeline.c (MIT, Copyright (c) 2026 x3ric).
 */
#include "opt_util.h"
#include "opt_loop.h"
#include "ir_internal.h"
#include "emit_compat.h"
#include "emit_internal.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static const char *ir_debug_pass_name(bool (*pass)(ir_func_t *));
static const char *ir_disabled_pass = NULL;
static const char *ir_stop_after_pass = NULL;
static bool ir_pass_stopped = false;
static bool ir_verify_each_pass = false;

bool ir_loop_unswitch(ir_func_t *f);
bool ir_iv_elim(ir_func_t *f);
bool ir_gvn_pre(ir_func_t *f);
bool ir_loop_vectorize(ir_func_t *f);
bool ir_slp_vectorize(ir_func_t *f);
bool ir_memcombine(ir_func_t *f);
bool ir_alias_store_sink(ir_func_t *f);
bool ir_narrow(ir_func_t *f);
bool ir_phi_elim(ir_func_t *f);

void ir_set_pass_controls(const char *disable_pass, const char *stop_after) {
  ir_disabled_pass = disable_pass && disable_pass[0] ? disable_pass : NULL;
  ir_stop_after_pass = stop_after && stop_after[0] ? stop_after : NULL;
}

void ir_set_verify_each_pass(bool enable) {
  ir_verify_each_pass = enable;
}

static bool ir_per_pass_oracle = false;
static ir_per_pass_oracle_fn ir_oracle_fn = NULL;
static void *ir_oracle_userdata = NULL;
static int ir_tv_trials = 0;

void ir_set_per_pass_oracle(bool enable, ir_per_pass_oracle_fn fn,
                                void *userdata) {
  ir_per_pass_oracle = enable;
  ir_oracle_fn = enable ? fn : NULL;
  ir_oracle_userdata = enable ? userdata : NULL;
}

void ir_set_tv_seed(int trials) {
  ir_tv_trials = trials > 0 ? trials : 0;
}

static bool ir_oracle_checkpoint(const ir_func_t *f,
                                     const char *pass_name) {
  if (!ir_per_pass_oracle || !ir_oracle_fn)
    return true;
  bool ok = ir_oracle_fn(f, pass_name, ir_oracle_userdata);
  if (!ok) {
    fprintf(stderr, "native NYIR: per-pass oracle failed after %s\n",
            pass_name ? pass_name : "pass");
  }
  return ok;
}

static bool ir_tv_checkpoint(const ir_func_t *before,
                                 const ir_func_t *after,
                                 const char *pass_name) {
  if (ir_tv_trials <= 0 || !before || !after)
    return true;
  char err[256] = {0};
  /*
   * Prefer SMT (Z3) for pure straight-line; multi-input covers CFG.
   */
  bool ok = ir_tv_smt_equiv(before, after, err, sizeof(err));
  if (!ok && err[0] == '\0')
    ok = ir_tv_equiv_straightline(before, after, ir_tv_trials, err,
                                      sizeof(err));
  if (ok)
    return true;
  fprintf(stderr, "native NYIR: translation validation failed after %s: %s\n",
          pass_name ? pass_name : "pass", err[0] ? err : "mismatch");
  return false;
}

static bool ir_verify_checkpoint(ir_func_t *f, const char *pass_name) {
  if (!ir_verify_each_pass)
    return true;
  char err[256] = {0};
  if (ir_verify(f, err, sizeof(err)))
    return true;
  fprintf(stderr, "native NYIR: verification failed after %s: %s\n",
          pass_name ? pass_name : "pass", err[0] ? err : "unknown error");
  return false;
}

static bool ir_pass_is_skipped(bool (*pass)(ir_func_t *)) {
  if (ir_pass_stopped)
    return true;
  const char *name = ir_debug_pass_name(pass);
  return ir_disabled_pass && strcmp(ir_disabled_pass, name) == 0;
}

static void ir_finish_pass(bool (*pass)(ir_func_t *)) {
  const char *name = ir_debug_pass_name(pass);
  if (ir_stop_after_pass && strcmp(ir_stop_after_pass, name) == 0)
    ir_pass_stopped = true;
}

static bool timed_pass(ir_func_t *f, bool (*pass)(ir_func_t *),
                       double *out_ms) {
  if (ir_pass_is_skipped(pass)) {
    if (out_ms)
      *out_ms = 0;
    /*
     * A stop_after target that is also disabled must still end the
     * pipeline here; otherwise the marker never sets and every later
     * pass silently runs.
     */
    ir_finish_pass(pass);
    return true;
  }
  const char *name = ir_debug_pass_name(pass);
  ir_func_t before = {0};
  bool want_tv = ir_tv_trials > 0;
  if (want_tv && !ir_func_clone(f, &before)) {
    if (out_ms)
      *out_ms = 0;
    return false;
  }
  emit_tick_t t0 = emit_ticks_now();
  bool ok = pass(f);
  if (ok)
    ir_refresh_metadata(f);
  if (ok)
    ok = ir_verify_checkpoint(f, name);
  if (ok)
    ok = ir_tv_checkpoint(&before, f, name);
  if (ok)
    ok = ir_oracle_checkpoint(f, name);
  if (!ok && trace_enabled("TRACE_PASS_FAIL"))
    trace_line("PASS_FAIL", "nyir pass '%s' failed (insts=%zu values=%d)",
                  name, f->len, f->next_value);
  if (out_ms)
    *out_ms = emit_ticks_elapsed_ms(t0);
  if (ok)
    ir_finish_pass(pass);
  ir_func_free(&before);
  return ok;
}

static bool ir_cf_mem2reg_enabled = true;

void ir_set_cf_mem2reg_enabled(bool enable) {
  ir_cf_mem2reg_enabled = enable;
}

static bool ir_preserve_phis = false;

void ir_set_preserve_phis(bool preserve) {
  ir_preserve_phis = preserve;
}

bool ir_get_preserve_phis(void) {
  return ir_preserve_phis;
}

typedef struct {
  bool (*pass)(ir_func_t *);
  const char *name;
} ir_pass_control_t;

static const ir_pass_control_t ir_pass_controls[] = {
    {ir_const_fold, "const_fold"},
    {ir_peephole, "peephole"},
    {ir_copy_prop, "copy_prop"},
    {ir_cse, "cse"},
    {ir_strength_reduce, "strength_reduce"},
    {ir_cfg_simplify, "cfg_simplify"},
    {ir_phiopt, "phiopt"},
    {ir_if_convert, "if_convert"},
    {ir_licm, "licm"},
    {ir_dce, "dce"},
    {ir_dead_arg_elim, "dead_arg_elim"},
    {ir_ipa_constprop, "ipa_constprop"},
    {ir_dead_store_elim, "dead_store_elim"},
    {ir_redundant_load_elim, "redundant_load_elim"},
    {ir_jump_thread, "jump_thread"},
    {ir_compact, "compact"},
    {ir_compact_if_sparse, "compact_sparse"},
    {ir_mem2reg, "mem2reg"},
    {ir_sccp, "sccp"},
    {ir_null_align_facts, "null_align_facts"},
    {ir_iv_simplify, "iv_simplify"},
    {ir_bounds_check_elim, "bounds_check_elim"},
    {ir_egraph_local, "egraph_local"},
    {ir_egraph_rewrite, "egraph_saturate"},
    {ir_apply_rules, "apply_rules"},
    {ir_inline_small, "inline_small"},
    {ir_algebraic_combine, "algebraic_combine"},
    {ir_double_neg, "double_neg"},
    {ir_reassoc_add, "reassoc_add"},
    {ir_memory_ssa_forward, "memory_ssa_forward"},
    {ir_escape_sroa, "escape_sroa"},
    {ir_tbuf_scalar_len, "tbuf_scalar_len"},
    {ir_tbuf_private_object, "tbuf_private_object"},
    {ir_sroa_scalar, "sroa_scalar"},
    {ir_block_layout, "block_layout"},
    {ir_points_to_sroa, "points_to_sroa"},
    {ir_store_sink, "store_sink"},
    {ir_aggregate_sroa, "aggregate_sroa"},
    {ir_polyhedral_nest, "polyhedral_nest"},
    {ir_affine_nest, "affine_nest"},
    {ir_kernel_hint, "kernel_hint"},
    {ir_icp_profile, "icp_profile"},
    {ir_inline_general, "inline_general"},
    {ir_loop_unroll, "loop_unroll"},
    {ir_loop_peel, "loop_peel"},
    {ir_unroll_jam, "unroll_jam"},
    {ir_softpipe_rewrite, "softpipe_rewrite"},
    {ir_scev_lite, "scev_lite"},
    {ir_irce, "irce"},
    {ir_loop_idiom, "loop_idiom"},
    {ir_loop_rotate, "loop_rotate"},
    {ir_loop_interchange, "loop_interchange"},
    {ir_prefetch_insert, "prefetch_insert"},
    {ir_polyhedral_tiling, "polyhedral_tiling"},
    {ir_loop_versioning, "loop_versioning"},
    {ir_loop_predication, "loop_predication"},
    {ir_loop_unswitch, "loop_unswitch"},
    {ir_iv_elim, "iv_elim"},
    {ir_gvn_pre, "gvn_pre"},
    {ir_loop_vectorize, "loop_vectorize"},
    {ir_slp_vectorize, "slp_vectorize"},
    {ir_alias_store_sink, "alias_store_sink"},
    {ir_narrow, "narrow"},
    {ir_phi_elim, "phi_elim"},
    {ir_adce, "adce"},
    {ir_null_check_elim, "null_check_elim"},
    {ir_overflow_check_elim, "overflow_check_elim"},
    {ir_vrp, "vrp"},
    {ir_cvp, "cvp"},
    {ir_memcombine, "memcombine"},
    {ir_alias_analysis, "alias_analysis"},
};

static bool ir_pass_control_valid(const char *name) {
  if (!name || !name[0] || strcmp(name, "scalar_cleanup") == 0)
    return true;
  for (size_t i = 0; i < sizeof(ir_pass_controls) /
                              sizeof(ir_pass_controls[0]); ++i)
    if (strcmp(name, ir_pass_controls[i].name) == 0)
      return true;
  return false;
}

static bool ir_optimize_pipeline(ir_func_t *f, ir_opt_stats_t *stats, int opt_level, FILE *dump);

bool ir_optimize_with_stats(ir_func_t *f, ir_opt_stats_t *stats,
                                int opt_level) {
  return ir_optimize_pipeline(f, stats, opt_level, NULL);
}

bool ir_optimize(ir_func_t *f, int opt_level) {
  return ir_optimize_with_stats(f, NULL, opt_level);
}

static const char *ir_debug_pass_name(bool (*pass)(ir_func_t *)) {
  for (size_t i = 0; i < sizeof(ir_pass_controls) /
                              sizeof(ir_pass_controls[0]); ++i)
    if (pass == ir_pass_controls[i].pass)
      return ir_pass_controls[i].name;
  return "unknown";
}

static bool timed_pass_verified(ir_func_t *f, bool (*pass)(ir_func_t *),
                                 double *out_ms, FILE *dump,
                                 bool *ok) {
  const char *pass_name = ir_debug_pass_name(pass);
  char tag[64];
  ir_pass_tag(tag, sizeof(tag), pass_name);
  if (ir_pass_is_skipped(pass)) {
    if (out_ms)
      *out_ms = 0;
    if (dump)
      fprintf(dump, "· %s  skip\n", tag);
    return true;
  }
  size_t before_insts = f ? f->len : 0;
  int before_values = f ? f->next_value : 0;
  size_t before_blocks = ir_block_count(f);
  uint64_t before = ir_debug_fingerprint(f);
  ir_func_t tv_before = {0};
  ir_func_t dump_before = {0};
  bool want_tv = ir_tv_trials > 0;
  bool want_dump_diff = dump != NULL;
  if (want_tv && !ir_func_clone(f, &tv_before)) {
    *ok = false;
    if (out_ms)
      *out_ms = 0;
    return false;
  }
  if (want_dump_diff && !ir_func_clone(f, &dump_before)) {
    ir_func_free(&tv_before);
    *ok = false;
    if (out_ms)
      *out_ms = 0;
    return false;
  }
  emit_tick_t t0 = emit_ticks_now();
  *ok = pass(f);
  if (*ok)
    ir_refresh_metadata(f);
  if (out_ms)
    *out_ms = emit_ticks_elapsed_ms(t0);
  if (*ok) {
    char vbuf[256] = {0};
    if (!ir_verify(f, vbuf, sizeof(vbuf))) {
      /*
       * A folding pass may make a formerly reachable successor dead. That is
       * a normal transient CFG state, not a verifier escape hatch: normalize
       * it before the checkpoint, then require the strict verifier to pass.
       */
      if (strstr(vbuf, "unreachable CFG block") && ir_cfg_simplify(f)) {
        ir_refresh_metadata(f);
        memset(vbuf, 0, sizeof(vbuf));
      }
      if (!ir_verify(f, vbuf, sizeof(vbuf))) {
        if (dump)
          fprintf(dump, "· %s  VERIFY FAIL: %s\n", tag, vbuf);
        *ok = false;
      }
    }
  }
  if (*ok)
    *ok = ir_tv_checkpoint(&tv_before, f, pass_name);
  if (*ok)
    *ok = ir_oracle_checkpoint(f, pass_name);
  ir_func_free(&tv_before);
  if (dump) {
    size_t after_blocks = ir_block_count(f);
    uint64_t after = ir_debug_fingerprint(f);
    double ms = out_ms ? *out_ms : emit_ticks_elapsed_ms(t0);
    bool changed = before != after;
    /*
     * One compact status line: · <cfg-simplify>  Δ i25 b6→5  0.0ms
     */
    fprintf(dump, "· %s  ", tag);
    if (!changed) {
      fprintf(dump, "·  %.2fms\n", ms);
    } else {
      fprintf(dump, "Δ");
      if (before_insts != (f ? f->len : 0))
        fprintf(dump, " i%zu→%zu", before_insts, f ? f->len : 0);
      int after_values = f ? f->next_value : 0;
      if (before_values != after_values)
        fprintf(dump, " v%d→%d", before_values, after_values);
      if (before_blocks != after_blocks)
        fprintf(dump, " b%zu→%zu", before_blocks, after_blocks);
      if (before_insts == (f ? f->len : 0) && before_values == after_values &&
          before_blocks == after_blocks)
        fprintf(dump, " fp");
      fprintf(dump, "  %.2fms\n", ms);
      /*
       * Compact per-line diff instead of full IR re-dump.
       */
      ir_dump_diff(dump, &dump_before, f, tag);
    }
  }
  ir_func_free(&dump_before);
  if (*ok)
    ir_finish_pass(pass);
  return *ok;
}

static void ir_stats_append(ir_opt_stats_t *stats,
                                const char *name, double ms,
                                size_t before_insts, size_t after_insts,
                                int before_values, int after_values,
                                size_t before_blocks, size_t after_blocks) {
  if (!stats)
    return;
  stats->total_time_ms += ms;
  if (stats->pass_count >= IR_MAX_PASS_STATS)
    return;
  stats->passes[stats->pass_count++] = (ir_pass_stat_t){
      .name = name, .time_ms = ms,
      .before_insts = before_insts, .after_insts = after_insts,
      .before_values = before_values, .after_values = after_values,
      .before_blocks = before_blocks, .after_blocks = after_blocks};
}

/*
 * Shared O0–O3 pipeline. dump!=NULL enables verified+compact-diff mode.
 */
static bool ir_run_pass(ir_func_t *f, bool (*pass)(ir_func_t *),
                            ir_opt_stats_t *stats, FILE *dump, bool *ok) {
  bool skipped = ir_pass_is_skipped(pass);
  size_t before = f ? f->len : 0;
  int before_values = f ? f->next_value : 0;
  size_t before_blocks = ir_block_count(f);
  double ms = 0;
  bool r = dump ? timed_pass_verified(f, pass, &ms, dump, ok)
                : timed_pass(f, pass, &ms);
  if (!r)
    *ok = false;
  if (!skipped)
    ir_stats_append(stats, ir_debug_pass_name(pass), ms, before,
                        f ? f->len : 0, before_values,
                        f ? f->next_value : 0, before_blocks,
                        ir_block_count(f));
  return r;
}

static bool ir_run_seq(ir_func_t *f,
                           bool (*const *passes)(ir_func_t *), int n,
                           ir_opt_stats_t *stats, FILE *dump, bool *ok) {
  for (int i = 0; i < n && *ok; ++i)
    if (!ir_run_pass(f, passes[i], stats, dump, ok))
      return false;
  return *ok;
}

static bool ir_run_finish_scalar(ir_func_t *f,
                                      ir_opt_stats_t *stats, FILE *dump,
                                      bool *ok) {
  if (!*ok || ir_pass_stopped)
    return *ok;
  if (ir_disabled_pass &&
      strcmp(ir_disabled_pass, "scalar_cleanup") == 0) {
    if (dump)
      fprintf(dump, "· <scalar-cleanup>  skip\n");
    return true;
  }

  bool has_cf = ir_has_control_flow(f);
  bool has_locals = ir_has_local_mem(f);
  if (f->len <= 2 && !has_locals && !has_cf) {
    ir_run_pass(f, ir_compact, stats, dump, ok);
  } else {
    static bool (*const base[])(ir_func_t *) = {
        ir_const_fold, ir_strength_reduce, ir_narrow, ir_peephole, ir_apply_rules,
        ir_copy_prop, ir_redundant_load_elim, ir_bounds_check_elim, ir_cse,
        ir_tbuf_scalar_len, ir_tbuf_private_object};
    ir_run_seq(f, base, 11, stats, dump, ok);
    if (*ok && has_locals) {
      static bool (*const memory[])(ir_func_t *) = {
          ir_memory_ssa_forward, ir_points_to_sroa,
          ir_store_sink, ir_aggregate_sroa, ir_escape_sroa,
          ir_tbuf_private_object, ir_sroa_scalar,
          ir_dead_store_elim, ir_dce};
      ir_run_seq(f, memory, 9, stats, dump, ok);
    }
    if (*ok && has_cf) {
      static bool (*const control[])(ir_func_t *) = {
          ir_polyhedral_nest, ir_block_layout};
      ir_run_seq(f, control, 2, stats, dump, ok);
    }
    if (*ok) {
      static bool (*const tail[])(ir_func_t *) = {
          ir_kernel_hint, ir_icp_profile, ir_cfg_simplify,
          ir_dce, ir_const_fold, ir_dce, ir_compact};
      ir_run_seq(f, tail, 7, stats, dump, ok);
    }
  }
  if (*ok && ir_stop_after_pass &&
      strcmp(ir_stop_after_pass, "scalar_cleanup") == 0)
    ir_pass_stopped = true;
  return *ok;
}

static bool ir_optimize_pipeline(ir_func_t *f, ir_opt_stats_t *stats,
                                     int opt_level, FILE *dump) {
  /*
   * Read fast-math mode from env config each pipeline invocation.
   */
  native_set_fast_math(emit_env_enabled("NYTRIX_FAST_MATH"));
  ir_pass_stopped = false;
  if (!ir_pass_control_valid(ir_disabled_pass) ||
      !ir_pass_control_valid(ir_stop_after_pass)) {
    const char *bad = !ir_pass_control_valid(ir_disabled_pass)
                          ? ir_disabled_pass
                          : ir_stop_after_pass;
    fprintf(stderr, "native NYIR: unknown optimizer pass '%s'\n", bad);
    return false;
  }
  if (stats) {
    memset(stats, 0, sizeof(*stats));
    ir_collect_stats(f, &stats->before_insts, &stats->before_values,
                         stats->before_ops, IR_OP_COUNT);
  }
  if (dump && f && f->len > 0)
    ir_dump(dump, f, "<before>");

  bool ok = true;

  if (opt_level <= 0) {
    static bool (*const p0[])(ir_func_t *) = {ir_compact};
    ir_run_seq(f, p0, 1, stats, dump, &ok);
  } else if (opt_level == 1) {
    static bool (*const p1[])(ir_func_t *) = {
        ir_const_fold, ir_peephole, ir_copy_prop, ir_const_fold,
        ir_cfg_simplify, ir_if_convert, ir_dce, ir_cfg_simplify,
        ir_compact};
    ir_run_seq(f, p1, 9, stats, dump, &ok);
    if (ok)
      ir_run_pass(f, ir_inline_small, stats, dump, &ok);
    if (ok)
      ir_run_finish_scalar(f, stats, dump, &ok);
  } else if (opt_level == 2) {
    static bool (*const p2[])(ir_func_t *) = {
        ir_const_fold, ir_peephole, ir_copy_prop, ir_cse,
        ir_cfg_simplify, ir_if_convert, ir_dce, ir_dead_store_elim,
        ir_cfg_simplify, ir_compact_if_sparse};
    ir_run_seq(f, p2, 10, stats, dump, &ok);
    if (ok && !ir_pass_stopped &&
        (!ir_has_control_flow(f) || ir_cf_mem2reg_enabled)) {
      static bool (*const prom[])(ir_func_t *) = {
          ir_mem2reg, ir_sccp, ir_dce,
          ir_dead_store_elim, ir_compact_if_sparse};
      ir_run_seq(f, prom, 5, stats, dump, &ok);
    }
    if (ok && !ir_pass_stopped)
      ir_run_pass(f, ir_inline_general, stats, dump, &ok);
    if (ok && !ir_pass_stopped)
      ir_run_pass(f, ir_inline_small, stats, dump, &ok);
    if (ok && !ir_pass_stopped) {
      static bool (*const post_inline1[])(ir_func_t *) = {
          ir_const_fold, ir_sccp, ir_copy_prop};
      static bool (*const post_inline2[])(ir_func_t *) = {
          ir_cfg_simplify, ir_if_convert, ir_dce};
      /*
       * Inlining exposes constants and dead branch structure recursively.
       */
      uint64_t fp1 = ir_debug_fingerprint(f);
      ir_run_seq(f, post_inline1, 3, stats, dump, &ok);
      if (ok && ir_debug_fingerprint(f) != fp1) {
        ir_run_seq(f, post_inline1, 3, stats, dump, &ok);
      }
      if (ok)
        ir_run_seq(f, post_inline2, 3, stats, dump, &ok);
    }
    if (ok && !ir_pass_stopped) {
      static bool (*const loop_opts[])(ir_func_t *) = {
          ir_loop_rotate, ir_scev_lite, ir_irce,
          ir_loop_idiom, ir_licm, ir_cse,
          ir_scev_lite, ir_irce, ir_alias_store_sink};
      /*
       * LICM/CSE can expose a simpler loop guard and can replace repeated
       * managed-buffer length helpers with one dominating SSA value.  Refresh
       * SCEV and IRCE once after those motions so O2 actually consumes the
       * newly exposed affine/bounds facts before vectorization.
       */
      ir_run_seq(f, loop_opts, 9, stats, dump, &ok);
    }
    /*
     * O2 is the default benchmark tier, so it must not skip the existing
     * vector pipeline entirely.  Keep the canonical induction/address form
     * through vectorization, then let IV elimination and SLP clean up the
     * remaining scalar regions/tails.
     */
    if (ok && !ir_pass_stopped)
      ir_run_pass(f, ir_loop_vectorize, stats, dump, &ok);
    if (ok && !ir_pass_stopped)
      ir_run_pass(f, ir_iv_elim, stats, dump, &ok);
    if (ok && !ir_pass_stopped)
      ir_run_pass(f, ir_loop_peel, stats, dump, &ok);
    if (ok && !ir_pass_stopped)
      ir_run_pass(f, ir_unroll_jam, stats, dump, &ok);
    if (ok && !ir_pass_stopped)
      ir_run_pass(f, ir_softpipe_rewrite, stats, dump, &ok);
    if (ok && !ir_pass_stopped)
      ir_run_pass(f, ir_loop_unroll, stats, dump, &ok);
    if (ok && !ir_pass_stopped) {
      static bool (*const pre_slp[])(ir_func_t *) = {
          ir_redundant_load_elim, ir_memory_ssa_forward,
          ir_tbuf_private_object, ir_sroa_scalar,
          ir_dead_store_elim, ir_dce};
      /*
       * SLP sees better trees after private/local memory has been forwarded
       * into SSA.  Keep this immediately before SLP so later scalar cleanup
       * does not become the first point where load/store chains disappear.
       */
      ir_run_seq(f, pre_slp, 6, stats, dump, &ok);
      if (ok && !ir_pass_stopped)
        ir_run_pass(f, ir_memcombine, stats, dump, &ok);
    }
    if (ok && !ir_pass_stopped)
      ir_run_pass(f, ir_slp_vectorize, stats, dump, &ok);
    if (ok && !ir_pass_stopped)
      ir_run_finish_scalar(f, stats, dump, &ok);
  } else {
    /*
     * O3: build SSA once, keep PHIs through scalar/loop optimization, and
     * destroy them only at machine lowering.
     */
    static bool (*const head[])(ir_func_t *) = {
        ir_const_fold, ir_cfg_simplify, ir_dce, ir_cfg_simplify,
        ir_if_convert};
    ir_run_seq(f, head, 5, stats, dump, &ok);

    /*
     * Run loop vectorization BEFORE mem2reg (in early passes) so that
     * memory accesses are still present for vectorization.
     */
    if (ok && !ir_pass_stopped)
      ir_run_pass(f, ir_loop_vectorize, stats, dump, &ok);

    bool has_cf = ir_has_control_flow(f);
    if (ok && ir_has_local_mem(f) && !ir_pass_stopped &&
        (!has_cf || ir_cf_mem2reg_enabled)) {
      static bool (*const early[])(ir_func_t *) = {
          ir_mem2reg, ir_sccp, ir_cfg_simplify,
          ir_dce, ir_alias_analysis, ir_compact_if_sparse,
          ir_redundant_load_elim, ir_bounds_check_elim};
      ir_run_seq(f, early, 8, stats, dump, &ok);
    }
    if (ok && !ir_pass_stopped)
      ir_run_pass(f, ir_inline_general, stats, dump, &ok);
    if (ok && !ir_pass_stopped)
      ir_run_pass(f, ir_inline_small, stats, dump, &ok);
    if (ok && f->len > 2) {
      static bool (*const mid[])(ir_func_t *) = {
          ir_const_fold, ir_sccp, ir_copy_prop, ir_cse,
          ir_peephole, ir_egraph_rewrite, ir_cfg_simplify, ir_if_convert, ir_dce,
          ir_null_check_elim, ir_overflow_check_elim,
          ir_vrp, ir_cvp};
      ir_run_seq(f, mid, 13, stats, dump, &ok);
    }
    if (ok && !ir_pass_stopped) {
      static bool (*const loop_analysis[])(ir_func_t *) = {
          ir_loop_rotate, ir_scev_lite, ir_null_align_facts,
          ir_bounds_check_elim, ir_irce, ir_loop_idiom, ir_loop_interchange,
          ir_loop_versioning, ir_loop_predication, ir_affine_nest};
      ir_run_seq(f, loop_analysis, 10, stats, dump, &ok);
      /*
       * Polyhedral tiling: annotate hot loops with tile-size hints.
       */
      if (ok && !ir_pass_stopped)
        ir_run_pass(f, ir_polyhedral_tiling, stats, dump, &ok);
      /*
       * Drain NOPs licm left so the array doesn't bloat before further loop
       * passes; sparse-gated so it's a no-op when nothing was removed.
       */
      if (ok && !ir_pass_stopped)
        ir_run_pass(f, ir_compact_if_sparse, stats, dump, &ok);
      if (ok && !ir_pass_stopped)
        ir_run_pass(f, ir_loop_unswitch, stats, dump, &ok);
      /*
       * Prefetch insertion after loop structure is finalized.
       */
      if (ok && !ir_pass_stopped)
        ir_run_pass(f, ir_prefetch_insert, stats, dump, &ok);
      /*
       * Vectorization needs the canonical source IV and affine address
       * expressions.  Run it before IV elimination introduces secondary
       * recurrence PHIs; scalar IV elimination can then clean up the
       * remaining tail loops.
       */
      if (ok && !ir_pass_stopped)
        ir_run_pass(f, ir_loop_vectorize, stats, dump, &ok);
      if (ok && !ir_pass_stopped)
        ir_run_pass(f, ir_iv_elim, stats, dump, &ok);
      if (ok && !ir_pass_stopped)
        ir_run_pass(f, ir_cse, stats, dump, &ok);
      if (ok && !ir_pass_stopped)
        ir_run_pass(f, ir_loop_peel, stats, dump, &ok);
      if (ok && !ir_pass_stopped)
        ir_run_pass(f, ir_unroll_jam, stats, dump, &ok);
      if (ok && !ir_pass_stopped)
        ir_run_pass(f, ir_softpipe_rewrite, stats, dump, &ok);
      if (ok && !ir_pass_stopped)
        ir_run_pass(f, ir_loop_unroll, stats, dump, &ok);
      if (ok && !ir_pass_stopped) {
        static bool (*const pre_slp[])(ir_func_t *) = {
            ir_redundant_load_elim, ir_memory_ssa_forward,
            ir_tbuf_private_object, ir_sroa_scalar,
            ir_dead_store_elim, ir_dce, ir_alias_store_sink};
        ir_run_seq(f, pre_slp, 7, stats, dump, &ok);
        if (ok && !ir_pass_stopped)
          ir_run_pass(f, ir_memcombine, stats, dump, &ok);
      }
      if (ok && !ir_pass_stopped)
        ir_run_pass(f, ir_slp_vectorize, stats, dump, &ok);
      if (ok && !ir_pass_stopped)
        ir_run_pass(f, ir_compact_if_sparse, stats, dump, &ok);
    }
    if (ok && ir_has_control_flow(f))
      ir_run_pass(f, ir_jump_thread, stats, dump, &ok);
    if (ok)
      ir_run_pass(f, ir_icp_profile, stats, dump, &ok);
    if (ok)
      ir_run_pass(f, ir_block_layout, stats, dump, &ok);
    if (ok) {
      static bool (*const cfg[])(ir_func_t *) = {ir_cfg_simplify,
                                                     ir_phiopt, ir_if_convert,
                                                     ir_dce};
      ir_run_seq(f, cfg, 4, stats, dump, &ok);
    }
    if (ok && !ir_pass_stopped)
      ir_run_pass(f, ir_ipa_constprop, stats, dump, &ok);
    if (ok && !ir_pass_stopped)
      ir_run_pass(f, ir_adce, stats, dump, &ok);
    if (ok && !ir_pass_stopped)
      ir_run_pass(f, ir_dead_arg_elim, stats, dump, &ok);
    if (ok && !ir_pass_stopped)
      ir_run_finish_scalar(f, stats, dump, &ok);
  }

  /*
   * Machine-form x86-64/AArch64 lowering resolves SSA PHIs with
   * predecessor-edge parallel copies. Other direct-NYIR encoders still need
   * the local-memory representation.
   */
  if (ok && !ir_pass_stopped && !ir_preserve_phis)
    ir_run_pass(f, ir_phi_elim, stats, dump, &ok);

  /*
   * Final gate: verify the optimized function unconditionally. With
   * verify_each_pass defaulting off, the production path otherwise ships
   * whatever the last pass left behind with no semantic net at all.
   */
  if (ok) {
    char err[256] = {0};
    if (!ir_verify(f, err, sizeof(err))) {
      fprintf(stderr,
              "native NYIR: verification failed after optimization pipeline: "
              "%s\n",
              err[0] ? err : "unknown error");
      ok = false;
    }
  }

  if (stats)
    ir_collect_stats(f, &stats->after_insts, &stats->after_values,
                         stats->after_ops, IR_OP_COUNT);
  if (ok)
    ir_refresh_metadata(f);

  if (dump && stats && stats->total_time_ms > 0.001) {
    fprintf(dump, "nyir timing:");
    for (size_t i = 0; i < stats->pass_count; ++i) {
      const ir_pass_stat_t *r = &stats->passes[i];
      char tag[64];
      ir_pass_tag(tag, sizeof(tag), r->name ? r->name : "unknown");
      size_t len = strlen(tag);
      if (len >= 2 && tag[0] == '<' && tag[len - 1] == '>')
        fprintf(dump, " %.*s=%.2fms", (int)(len - 2), tag + 1, r->time_ms);
      else
        fprintf(dump, " %s=%.2fms", tag, r->time_ms);
      if (r->before_insts != r->after_insts ||
          r->before_values != r->after_values ||
          r->before_blocks != r->after_blocks)
        fprintf(dump, "[i%zu→%zu v%d→%d b%zu→%zu]",
                r->before_insts, r->after_insts,
                r->before_values, r->after_values,
                r->before_blocks, r->after_blocks);
    }
    fprintf(dump, " total=%.2fms\n", stats->total_time_ms);
  } else if (emit_verbose_level() >= 1 && stats && stats->total_time_ms > 0.001) {
    bool grew = stats->after_insts > stats->before_insts;
    size_t delta = grew ? stats->after_insts - stats->before_insts
                        : stats->before_insts - stats->after_insts;
    double pct = stats->before_insts > 0
                     ? (grew ? 1.0 : -1.0) * 100.0 * (double)delta /
                           stats->before_insts
                     : 0.0;
    fprintf(stderr,
            "nyir opt(O%d): %zu->%zu insts (%c%zu, %+.1f%%) in %.2fms\n",
            opt_level, stats->before_insts, stats->after_insts,
            grew ? '+' : '-', delta, pct, stats->total_time_ms);
  }
  return ok;
}

bool ir_optimize_debug(ir_func_t *f, FILE *dump,
                           ir_opt_stats_t *stats, int opt_level) {
  if (!dump)
    dump = stderr;
  return ir_optimize_pipeline(f, stats, opt_level, dump);
}
