/*
 * Advanced IR lowering: transforms high-level IR ops into
 * architecture-neutral optimized forms before machine-form conversion.
 *
 * This module owns bounds-check elimination (BCE), loop unrolling,
 * strength reduction, inlining heuristics, block layout, and
 * profile-guided code layout.  It is the main compilation driver
 * after the pure optimizer.
 *
 * References:
 *  Cooper & Torczon — Engineering a Compiler, 2nd Ed., Ch.8-9
 *   (optimization overview, inlining, pass structure).
 *  Fog — Optimizing subroutines in C++ (Vol.1), Ch.12
 *   (loop unrolling, IV classification, vectorization heuristics).
 *  Muchnick — Advanced Compiler Design and Implementation, Ch.14
 *   (loop transforms, loop nests, strength reduction).
 *  Warren — Hacker's Delight, 2nd Ed., Ch.10
 *   (division by constants, Granlund-Montgomery algorithm).
 *  Granlund & Montgomery — "Division by Invariant Integers using
 *   Multiplication" (PLDI 1994).
 *  Pop, Cohen, Silber — "Induction Variable Analysis with Delayed
 *   Abstractions" (INRIA TR, 2004).  SCEV classification.
 *
 * Ported from Nytrix ir/advanced.c (MIT, Copyright (c) 2026 x3ric).
 */
#include "opt_util.h"
#include "opt_loop.h"
#include "ir_internal.h"
#include "emit_compat.h"
#include "emit_internal.h"

#include <inttypes.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/*
 * Advanced optimizer seeds for the tiered-compiler roadmap.
 * Each pass is intentionally bounded, verifier-friendly, and gated by
 * opt level. Full research-scale versions stay future work.
 */

static bool ir_advanced_fact_singleton(const ir_value_fact_t *fact,
                                         int64_t *value) {
  if (!fact || !value)
    return false;
  if (fact->known_const) {
    *value = fact->const_value;
    return true;
  }
  if (fact->range.has_min && fact->range.has_max &&
      fact->range.min == fact->range.max) {
    *value = fact->range.min;
    return true;
  }
  return false;
}

/*
 * Audited runtime-call effects used by optimization and tier diagnostics.
 *
 * Keep this table conservative: `CALL` is always present for a known helper;
 * `UNKNOWN_SIDE_EFFECT` is reserved for helpers whose externally observable
 * behavior cannot be represented by the IR's current effect bits.  Read/write
 * helpers retain MAY_TRAP where an invalid raw pointer could fault.  This
 * gives alias/effect passes useful distinctions without pretending that raw
 * pointer accesses have provenance they do not carry.
 */
typedef struct {
  const char *name;
  unsigned effects;
} ir_runtime_effect_entry_t;

static const ir_runtime_effect_entry_t ir_runtime_effects[] = {
    /*
     * Deterministic scalar helpers: no memory, allocation, or global state.
     */
    {"rt_bool_to_cstr", IR_EFFECT_CALL},
    {"rt_native_is_int", IR_EFFECT_CALL},

    /*
     * Stable process state / clock state.
     */
    {"rt_argc", IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY},
    {"rt_ticks_ns", IR_EFFECT_CALL | IR_EFFECT_VOLATILE | IR_EFFECT_IO},

    /*
     * Read-only raw/managed storage helpers.
     */
    {"rt_cstr_len",
     IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY | IR_EFFECT_MAY_TRAP},
    {"rt_cstr_eq",
     IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY | IR_EFFECT_MAY_TRAP},
    {"rt_tbuf_len_raw",
     IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY | IR_EFFECT_MAY_TRAP},
    {"rt_tbuf_get",
     IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY | IR_EFFECT_MAY_TRAP},
    {"rt_tbuf_tag",
     IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY | IR_EFFECT_MAY_TRAP},
    {"rt_value_to_f64", IR_EFFECT_CALL},
    {"rt_dict_get_raw",
     IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY | IR_EFFECT_MAY_TRAP},
    {"rt_dict_has_raw",
     IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY | IR_EFFECT_MAY_TRAP},
    {"rt_dict_len_raw",
     IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY | IR_EFFECT_MAY_TRAP},
    {"rt_any_to_f64",
     IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY | IR_EFFECT_MAY_TRAP},
    {"rt_bigint_cmp_raw",
     IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY | IR_EFFECT_MAY_TRAP},
    {"rt_bigint_bitlen_raw",
     IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY | IR_EFFECT_MAY_TRAP},
    {"rt_bigint_to_i64_raw",
     IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY | IR_EFFECT_MAY_TRAP},
    {"rt_bigfloat_cmp_raw",
     IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY | IR_EFFECT_MAY_TRAP},
    {"rt_bigfloat_precision_raw",
     IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY | IR_EFFECT_MAY_TRAP},
    {"rt_bigfloat_to_f64_raw",
     IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY | IR_EFFECT_MAY_TRAP},

    /*
     * Allocation-only helpers whose inputs are raw scalars.
     */
    {"rt_tbuf_new_raw", IR_EFFECT_CALL | IR_EFFECT_ALLOCATION},
    {"rt_dict_new_raw", IR_EFFECT_CALL | IR_EFFECT_ALLOCATION},
    {"rt_i64_to_cstr_raw", IR_EFFECT_CALL | IR_EFFECT_ALLOCATION},
    {"rt_bigint_from_i64_raw", IR_EFFECT_CALL | IR_EFFECT_ALLOCATION},

    /*
     * Allocation plus reads from input storage.
     */
    {"rt_cstr_concat", IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY |
                           IR_EFFECT_ALLOCATION | IR_EFFECT_MAY_TRAP},
    {"rt_cstr_repeat", IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY |
                           IR_EFFECT_ALLOCATION | IR_EFFECT_MAY_TRAP},
    {"rt_cstr_builder_new", IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY |
                                IR_EFFECT_ALLOCATION | IR_EFFECT_MAY_TRAP},
    {"rt_cstr_replace", IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY |
                            IR_EFFECT_ALLOCATION | IR_EFFECT_MAY_TRAP},
    {"rt_any_to_cstr", IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY |
                           IR_EFFECT_ALLOCATION | IR_EFFECT_MAY_TRAP},
    {"rt_bigfloat_from_value_raw",
     IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY | IR_EFFECT_ALLOCATION |
         IR_EFFECT_MAY_TRAP},
    {"rt_bigfloat_pow_int_raw", IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY |
                                       IR_EFFECT_ALLOCATION |
                                       IR_EFFECT_MAY_TRAP},

    /*
     * BigInt and BigFloat values own heap-backed limbs. Arithmetic reads
     * operands and allocates a fresh result; division, parsing, conversion,
     * and root operations may also reject malformed or zero inputs.
     */
    {"rt_bigint_from_str", IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY |
                               IR_EFFECT_ALLOCATION | IR_EFFECT_MAY_TRAP},
    {"rt_bigint_add", IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY |
                          IR_EFFECT_ALLOCATION | IR_EFFECT_MAY_TRAP},
    {"rt_bigint_sub", IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY |
                          IR_EFFECT_ALLOCATION | IR_EFFECT_MAY_TRAP},
    {"rt_bigint_mul", IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY |
                          IR_EFFECT_ALLOCATION | IR_EFFECT_MAY_TRAP},
    {"rt_bigint_div", IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY |
                          IR_EFFECT_ALLOCATION | IR_EFFECT_MAY_TRAP},
    {"rt_bigint_mod", IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY |
                          IR_EFFECT_ALLOCATION | IR_EFFECT_MAY_TRAP},
    {"rt_bigfloat_zero", IR_EFFECT_CALL | IR_EFFECT_ALLOCATION},
    {"rt_bigfloat_one", IR_EFFECT_CALL | IR_EFFECT_ALLOCATION},
    {"rt_bigfloat_add", IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY |
                            IR_EFFECT_ALLOCATION | IR_EFFECT_MAY_TRAP},
    {"rt_bigfloat_sub", IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY |
                            IR_EFFECT_ALLOCATION | IR_EFFECT_MAY_TRAP},
    {"rt_bigfloat_mul", IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY |
                            IR_EFFECT_ALLOCATION | IR_EFFECT_MAY_TRAP},
    {"rt_bigfloat_div", IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY |
                            IR_EFFECT_ALLOCATION | IR_EFFECT_MAY_TRAP},
    {"rt_bigfloat_sqrt", IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY |
                             IR_EFFECT_ALLOCATION | IR_EFFECT_MAY_TRAP},
    {"rt_bigfloat_neg", IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY |
                            IR_EFFECT_ALLOCATION | IR_EFFECT_MAY_TRAP},
    {"rt_bigfloat_abs", IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY |
                            IR_EFFECT_ALLOCATION | IR_EFFECT_MAY_TRAP},

    /*
     * Mutating helpers. Some may grow storage and therefore allocate.
     */
    {"rt_tbuf_append_raw",
     IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY | IR_EFFECT_WRITE_MEMORY |
         IR_EFFECT_ALLOCATION | IR_EFFECT_MAY_TRAP},
    {"rt_tbuf_append_i64_raw",
     IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY | IR_EFFECT_WRITE_MEMORY |
         IR_EFFECT_ALLOCATION | IR_EFFECT_MAY_TRAP},
    {"rt_tbuf_pop_raw", IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY |
                            IR_EFFECT_WRITE_MEMORY | IR_EFFECT_MAY_TRAP},
    {"rt_tbuf_set_tagged", IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY |
                               IR_EFFECT_WRITE_MEMORY | IR_EFFECT_MAY_TRAP},
    {"rt_tbuf_swap", IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY |
                         IR_EFFECT_WRITE_MEMORY | IR_EFFECT_MAY_TRAP},
    {"rt_dict_set_raw", IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY |
                               IR_EFFECT_WRITE_MEMORY |
                               IR_EFFECT_ALLOCATION | IR_EFFECT_MAY_TRAP},
    {"rt_dict_get_i64_raw",
     IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY | IR_EFFECT_MAY_TRAP},
    {"rt_dict_set_i64_raw",
     IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY | IR_EFFECT_WRITE_MEMORY |
         IR_EFFECT_ALLOCATION | IR_EFFECT_MAY_TRAP},
    {"rt_dict_merge_raw", IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY |
                                 IR_EFFECT_WRITE_MEMORY |
                                 IR_EFFECT_ALLOCATION | IR_EFFECT_MAY_TRAP},
    {"rt_dict_keys_raw", IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY |
                                IR_EFFECT_ALLOCATION | IR_EFFECT_MAY_TRAP},
    {"rt_dict_values_raw", IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY |
                                  IR_EFFECT_ALLOCATION |
                                  IR_EFFECT_MAY_TRAP},
    {"rt_dict_items_raw", IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY |
                                 IR_EFFECT_ALLOCATION | IR_EFFECT_MAY_TRAP},
    {"rt_dict_get_str_raw",
     IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY | IR_EFFECT_MAY_TRAP},
    {"rt_dict_set_str_raw",
     IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY | IR_EFFECT_WRITE_MEMORY |
         IR_EFFECT_ALLOCATION | IR_EFFECT_MAY_TRAP},
    {"rt_dict_has_str_raw",
     IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY | IR_EFFECT_MAY_TRAP},
    {"rt_dict_delete_str_raw", IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY |
                                      IR_EFFECT_WRITE_MEMORY |
                                      IR_EFFECT_MAY_TRAP},
    {"rt_dict_delete_raw", IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY |
                                  IR_EFFECT_WRITE_MEMORY |
                                  IR_EFFECT_MAY_TRAP},
    {"rt_cstr_builder_append",
     IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY | IR_EFFECT_WRITE_MEMORY |
         IR_EFFECT_ALLOCATION | IR_EFFECT_MAY_TRAP},
    {"rt_cstr_builder_finalize", IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY |
                                     IR_EFFECT_WRITE_MEMORY |
                                     IR_EFFECT_MAY_TRAP},
    /*
     * Tag tests update private runtime lookup caches in some cases.
     */
    {"rt_native_has_tag", IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY |
                              IR_EFFECT_WRITE_MEMORY | IR_EFFECT_MAY_TRAP},
    {"rt_value_tag", IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY |
                             IR_EFFECT_WRITE_MEMORY | IR_EFFECT_MAY_TRAP},

    /*
     * Dedicated externally observable effect classes keep these calls
     * conservative without collapsing unrelated memory into UNKNOWN.
     */
    {"rt_sin_f64", IR_EFFECT_CALL | IR_EFFECT_FENV},
    {"rt_cos_f64", IR_EFFECT_CALL | IR_EFFECT_FENV},
    {"rt_fmod_f64", IR_EFFECT_CALL | IR_EFFECT_FENV},
    {"rt_fmod_f64", IR_EFFECT_CALL | IR_EFFECT_FENV},
    {"rt_assert_cstr", IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY |
                           IR_EFFECT_MAY_TRAP | IR_EFFECT_IO},
    {"rt_thread_spawn_raw",
     IR_EFFECT_CALL | IR_EFFECT_ALLOCATION | IR_EFFECT_THREAD},
    {"rt_print_cstr", IR_EFFECT_CALL | IR_EFFECT_READ_MEMORY |
                          IR_EFFECT_MAY_TRAP | IR_EFFECT_IO},
    {"rt_print_i64_raw", IR_EFFECT_CALL | IR_EFFECT_IO},
    {"rt_print_f64_raw", IR_EFFECT_CALL | IR_EFFECT_IO | IR_EFFECT_FENV},
    {"rt_print_newline", IR_EFFECT_CALL | IR_EFFECT_IO},
};

unsigned ir_call_effect_summary(const ir_inst_t *inst) {
  if (!inst || inst->op != IR_CALL)
    return IR_EFFECT_NONE;
  const char *name = inst->symbol;
  if (!name || !name[0])
    return IR_EFFECT_CALL | IR_EFFECT_FFI | IR_EFFECT_UNKNOWN_SIDE_EFFECT;
  for (size_t i = 0;
       i < sizeof(ir_runtime_effects) / sizeof(ir_runtime_effects[0]); ++i)
    if (strcmp(name, ir_runtime_effects[i].name) == 0)
      return ir_runtime_effects[i].effects;
  return IR_EFFECT_CALL | IR_EFFECT_FFI | IR_EFFECT_UNKNOWN_SIDE_EFFECT;
}

unsigned ir_effective_effects(const ir_inst_t *inst) {
  if (!inst)
    return IR_EFFECT_NONE;
  if (inst->op == IR_CALL) {
    /*
     * The native builder attaches a verified interprocedural summary to
     * calls of user functions (IR_INST_F_EFFECTS_KNOWN).  Trust it over
     * the runtime-symbol table, which would otherwise report
     * CALL|FFI|UNKNOWN_SIDE_EFFECT for every user call and defeat LICM.
     */
    if (inst->flags & IR_INST_F_EFFECTS_KNOWN)
      return inst->effects;
    return ir_call_effect_summary(inst);
  }
  return inst->effects | ir_inst_effects(inst);
}

/*
 * Effect / alias summary: collapse per-instruction effects into one mask.
 */
bool ir_effect_summary(const ir_func_t *f, unsigned *out_mask,
                         size_t *out_reads, size_t *out_writes,
                         size_t *out_calls) {
  if (!f || !out_mask)
    return false;
  unsigned mask = 0;
  size_t reads = 0, writes = 0, calls = 0;
  for (size_t i = 0; i < f->len; ++i) {
    unsigned e = ir_effective_effects(&f->data[i]);
    mask |= e;
    if (e & (IR_EFFECT_READ_LOCAL | IR_EFFECT_READ_MEMORY))
      reads++;
    if (e & (IR_EFFECT_WRITE_LOCAL | IR_EFFECT_WRITE_MEMORY))
      writes++;
    if (e & IR_EFFECT_CALL)
      calls++;
  }
  *out_mask = mask;
  if (out_reads)
    *out_reads = reads;
  if (out_writes)
    *out_writes = writes;
  if (out_calls)
    *out_calls = calls;
  return true;
}

/*
 * Null/alignment fact seed: after `x != 0` / `x > 0` compare+branch, mark the
 * compared value's range as excluding zero when the true edge is taken. We
 * only strengthen instruction-local range metadata on the compare result and
 * on proven non-zero AND masks (low-bit alignment).
 */
bool ir_null_align_facts(ir_func_t *f) {
  if (!f || f->next_value <= 0)
    return true;
  ir_value_fact_t *facts =
      native_calloc_array((size_t)f->next_value, sizeof(*facts));
  if (!facts ||
      !ir_analyze_values(f, facts, (size_t)f->next_value, NULL, 0)) {
    free(facts);
    return false;
  }
  for (size_t i = 0; i < f->len; ++i) {
    ir_inst_t *in = &f->data[i];
    /*
     * (x & (align-1)) == 0 for power-of-two align → alignment fact on range of
     * the AND result is already 0..mask; nothing to rewrite. Strengthen known
     * non-null: if a value is proven > 0 by range, attach min=1 when missing.
     */
    if (in->dst >= 0 && in->dst < f->next_value) {
      const ir_range_t *r = &facts[in->dst].range;
      if (r->has_min && r->min > 0 && !in->range.has_min) {
        in->range.has_min = true;
        in->range.min = r->min;
        if (r->has_max) {
          in->range.has_max = true;
          in->range.max = r->max;
        }
      }
    }
    /*
     * Known-bits upper bound: x & non-negative mask is always in
     * [0, mask], even when the mask is not the all-low-bits form.
     * This is the useful fact for parity/bit-field consumers.
     */
    if (in->op == IR_AND_I64 && in->b >= 0 && in->b < f->next_value &&
        facts[in->b].known_const && facts[in->b].const_value >= 0) {
      int64_t mask = facts[in->b].const_value;
      in->range.has_min = true;
      in->range.has_max = true;
      in->range.min = 0;
      in->range.max = mask;
    }
    int64_t rhs_singleton = 0;
    bool rhs_is_singleton =
        in->b >= 0 && in->b < f->next_value &&
        ir_advanced_fact_singleton(&facts[in->b], &rhs_singleton);
    if (in->op == IR_MOD_I64 && rhs_is_singleton && rhs_singleton != 0 &&
        rhs_singleton != INT64_MIN && facts[in->a].range.has_min &&
        facts[in->a].range.min >= 0) {
      int64_t mod = rhs_singleton < 0 ? -rhs_singleton : rhs_singleton;
      in->range.has_min = true;
      in->range.has_max = true;
      in->range.min = 0;
      in->range.max = mod - 1;
      /*
       * A non-negative dividend that cannot reach the modulus is unchanged
       * by the operation (a % m == a), so keep the tighter dividend bound
       * instead of widening to m-1.
       */
      if (facts[in->a].range.has_max && facts[in->a].range.max < mod - 1)
        in->range.max = facts[in->a].range.max;
    }
    if (in->op == IR_SAR_I64 && rhs_is_singleton && rhs_singleton >= 0 &&
        rhs_singleton < 64 && facts[in->a].range.has_min &&
        facts[in->a].range.min >= 0 && facts[in->a].range.has_max) {
      unsigned shift = (unsigned)rhs_singleton;
      in->range.has_min = true;
      in->range.has_max = true;
      in->range.min = facts[in->a].range.min >> shift;
      in->range.max = facts[in->a].range.max >> shift;
    }
    if (in->op == IR_SHL_I64 && rhs_is_singleton && rhs_singleton >= 0 &&
        rhs_singleton < 63 && facts[in->a].range.has_min &&
        facts[in->a].range.min >= 0 && facts[in->a].range.has_max &&
        facts[in->a].range.max <= (INT64_MAX >> (unsigned)rhs_singleton)) {
      unsigned shift = (unsigned)rhs_singleton;
      in->range.has_min = true;
      in->range.has_max = true;
      in->range.min = facts[in->a].range.min << shift;
      in->range.max = facts[in->a].range.max << shift;
    }
  }
  free(facts);
  return true;
}

/*
 * Induction simplification seed: i = i + C with C const → keep as add (already
 * strength-reduced when C is power-of-two related). Detect `x - x` style and
 * `phi` self-add of constant step already handled by SCCP/peephole. Here we
 * fold `(i + c) - c` and `(i - c) + c` via local e-graph style peep.
 */
bool ir_iv_simplify(ir_func_t *f) {
  if (!f || f->len < 2)
    return true;
  for (size_t i = 0; i < f->len; ++i) {
    ir_inst_t *in = &f->data[i];
    if (in->dst < 0 || in->a < 0 || in->b < 0)
      continue;
    /*
     * (x + c) - c  or  (x - c) + c → x when c is the same SSA const use.
     */
    if (in->op != IR_ADD_I64 && in->op != IR_SUB_I64)
      continue;
    /*
     * Look for def of a as ADD/SUB with same const b.
     */
    for (size_t j = i; j > 0; --j) {
      const ir_inst_t *def = &f->data[j - 1];
      if (def->dst != in->a)
        continue;
      if (def->op == IR_ADD_I64 && in->op == IR_SUB_I64 &&
          def->b == in->b && def->b >= 0) {
        nir_make_copy(in, def->a);
      } else if (def->op == IR_SUB_I64 && in->op == IR_ADD_I64 &&
                 def->b == in->b && def->b >= 0) {
        nir_make_copy(in, def->a);
      }
      break;
    }
  }
  return true;
}

static int ir_value_skip_copies(const ir_func_t *f, const int *defs,
                                  int value) {
  for (int depth = 0;
       f && defs && value >= 0 && value < f->next_value && depth < 16;
       ++depth) {
    int def_i = defs[value];
    if (def_i < 0)
      break;
    const ir_inst_t *def = &f->data[def_i];
    if (def->op != IR_COPY || def->a < 0)
      break;
    value = def->a;
  }
  return value;
}

static bool ir_const_i64_value(const ir_func_t *f, const int *defs,
                                 int value, int64_t *out) {
  value = ir_value_skip_copies(f, defs, value);
  if (!f || !defs || value < 0 || value >= f->next_value)
    return false;
  int def_i = defs[value];
  if (def_i < 0)
    return false;
  const ir_inst_t *def = &f->data[def_i];
  if (def->op != IR_CONST_I64)
    return false;
  if (out)
    *out = def->imm;
  return true;
}

static bool ir_scaled_base(const ir_func_t *f, const int *defs, int value,
                             int *base_out, unsigned *scale_out) {
  value = ir_value_skip_copies(f, defs, value);
  if (!f || !defs || value < 0 || value >= f->next_value)
    return false;
  int def_i = defs[value];
  if (def_i >= 0) {
    const ir_inst_t *def = &f->data[def_i];
    int64_t scale = 0;
    if (def->op == IR_SHL_I64 &&
        ir_const_i64_value(f, defs, def->b, &scale) && scale >= 0 &&
        scale < 31) {
      *base_out = ir_value_skip_copies(f, defs, def->a);
      *scale_out = (unsigned)1u << (unsigned)scale;
      return true;
    }
    if (def->op == IR_MUL_I64) {
      if (ir_const_i64_value(f, defs, def->a, &scale) && scale > 0 &&
          (uint64_t)scale <= UINT_MAX) {
        *base_out = ir_value_skip_copies(f, defs, def->b);
        *scale_out = (unsigned)scale;
        return true;
      }
      if (ir_const_i64_value(f, defs, def->b, &scale) && scale > 0 &&
          (uint64_t)scale <= UINT_MAX) {
        *base_out = ir_value_skip_copies(f, defs, def->a);
        *scale_out = (unsigned)scale;
        return true;
      }
    }
  }
  *base_out = value;
  *scale_out = 1;
  return true;
}

static bool ir_values_same_at(const ir_func_t *f, const int *defs, int a,
                                int b, size_t at) {
  a = ir_value_skip_copies(f, defs, a);
  b = ir_value_skip_copies(f, defs, b);
  return (a >= 0 && a == b) || nir_operands_same_value(f, a, b, at);
}

static bool ir_value_is_minus_one_from(const ir_func_t *f, const int *defs,
                                         int value, int base, size_t at) {
  value = ir_value_skip_copies(f, defs, value);
  base = ir_value_skip_copies(f, defs, base);
  if (!f || !defs || value < 0 || value >= f->next_value)
    return false;
  int def_i = defs[value];
  if (def_i < 0)
    return false;
  const ir_inst_t *def = &f->data[def_i];
  int64_t c = 0;
  if (def->op == IR_SUB_I64 &&
      ir_values_same_at(f, defs, def->a, base, at) &&
      ir_const_i64_value(f, defs, def->b, &c) && c == 1)
    return true;
  if (def->op == IR_ADD_I64 &&
      ir_values_same_at(f, defs, def->a, base, at) &&
      ir_const_i64_value(f, defs, def->b, &c) && c == -1)
    return true;
  if (def->op == IR_ADD_I64 &&
      ir_values_same_at(f, defs, def->b, base, at) &&
      ir_const_i64_value(f, defs, def->a, &c) && c == -1)
    return true;
  return false;
}

static size_t ir_previous_non_nop(const ir_func_t *f, size_t i) {
  while (i > 0) {
    --i;
    if (f->data[i].op != IR_NOP)
      return i;
  }
  return SIZE_MAX;
}

static size_t ir_label_pred_count(const ir_func_t *f, int label,
                                    size_t label_i) {
  size_t count = 0;
  for (size_t i = 0; f && i < f->len; ++i) {
    const ir_inst_t *in = &f->data[i];
    if ((in->op == IR_BR || in->op == IR_BR_IF) && in->imm == label)
      ++count;
  }
  size_t prev = ir_previous_non_nop(f, label_i);
  if (prev != SIZE_MAX) {
    ir_op_t op = f->data[prev].op;
    if (op != IR_BR && op != IR_RET)
      ++count;
  }
  return count;
}

static bool ir_cmp_proves_index_in_len(const ir_func_t *f, const int *defs,
                                         const ir_inst_t *cmp, bool true_edge,
                                         int index, int len, size_t at) {
  if (!cmp || cmp->op != IR_CMP_I64)
    return false;
  int lhs = ir_value_skip_copies(f, defs, cmp->a);
  int rhs = ir_value_skip_copies(f, defs, cmp->b);
  index = ir_value_skip_copies(f, defs, index);
  len = ir_value_skip_copies(f, defs, len);
  if (!ir_values_same_at(f, defs, lhs, index, at))
    return false;
  if (true_edge) {
    if (cmp->cmp == IR_CMP_LT && ir_values_same_at(f, defs, rhs, len, at))
      return true;
    return cmp->cmp == IR_CMP_LE &&
           ir_value_is_minus_one_from(f, defs, rhs, len, at);
  }
  if (cmp->cmp == IR_CMP_GE && ir_values_same_at(f, defs, rhs, len, at))
    return true;
  return cmp->cmp == IR_CMP_GT &&
         ir_value_is_minus_one_from(f, defs, rhs, len, at);
}

static const ir_inst_t *ir_branch_cmp(const ir_func_t *f, const int *defs,
                                          const ir_inst_t *br) {
  if (!f || !defs || !br || br->op != IR_BR_IF)
    return NULL;
  int cond = ir_value_skip_copies(f, defs, br->a);
  if (cond < 0 || cond >= f->next_value)
    return NULL;
  int def_i = defs[cond];
  return def_i >= 0 ? &f->data[def_i] : NULL;
}

static bool ir_guard_proves_index_in_len(const ir_func_t *f,
                                           const int *defs, size_t label_i,
                                           int label, int index, int len,
                                           size_t at) {
  if (ir_label_pred_count(f, label, label_i) != 1)
    return false;
  size_t prev = ir_previous_non_nop(f, label_i);
  if (prev != SIZE_MAX) {
    const ir_inst_t *br = &f->data[prev];
    if (br->op == IR_BR_IF && br->imm != label) {
      const ir_inst_t *cmp = ir_branch_cmp(f, defs, br);
      if (ir_cmp_proves_index_in_len(f, defs, cmp, false, index, len, at))
        return true;
    }
  }
  for (size_t i = 0; i < f->len; ++i) {
    const ir_inst_t *br = &f->data[i];
    if (br->op != IR_BR_IF || br->imm != label)
      continue;
    const ir_inst_t *cmp = ir_branch_cmp(f, defs, br);
    return ir_cmp_proves_index_in_len(f, defs, cmp, true, index, len, at);
  }
  return false;
}

static bool ir_bounds_check_guard_safe(const ir_func_t *f, const int *defs,
                                         size_t check_i, size_t label_i,
                                         int label) {
  const ir_inst_t *check = &f->data[check_i];
  if (check->op != IR_BOUNDS_CHECK || check->c < 0)
    return false;
  int index = -1, len = -1;
  unsigned index_shift = 0, len_shift = 0;
  if (!ir_scaled_base(f, defs, check->b, &index, &index_shift) ||
      !ir_scaled_base(f, defs, check->c, &len, &len_shift) ||
      index_shift != len_shift)
    return false;
  return ir_guard_proves_index_in_len(f, defs, label_i, label, index, len,
                                        check_i);
}

static bool ir_bce_trace_enabled(void) {
  return trace_enabled("TRACE_BCE");
}

static void ir_bce_trace(const ir_func_t *f, size_t pc, const char *status,
                           const char *reason);

static bool ir_bounds_check_same_operands(const ir_inst_t *a,
                                            const ir_inst_t *b) {
  return a && b && a->op == IR_BOUNDS_CHECK && b->op == IR_BOUNDS_CHECK &&
         a->a == b->a && a->b == b->b && a->c == b->c && a->imm == b->imm;
}

/*
 * Remove a bounds check when an identical check dominates it.  SSA operands
 * cannot change between the two checks, and reaching the later check proves
 * the earlier one already succeeded, so this preserves both safety and trap
 * ordering while avoiding repeated checks across common CFG joins/blocks.
 */
static bool ir_remove_dominated_bounds_checks(ir_func_t *f) {
  if (!f || f->len == 0)
    return true;
  ir_cfg_t cfg = {0};
  if (!ir_cfg_build(f, &cfg))
    return false;
  for (size_t i = 0; i < f->len; ++i) {
    ir_inst_t *check = &f->data[i];
    if (check->op != IR_BOUNDS_CHECK)
      continue;
    size_t use_block = cfg.inst_block[i];
    for (size_t j = 0; j < i; ++j) {
      const ir_inst_t *prior = &f->data[j];
      if (!ir_bounds_check_same_operands(prior, check))
        continue;
      size_t def_block = cfg.inst_block[j];
      if (!ir_cfg_dominates(&cfg, def_block, use_block))
        continue;
      ir_bce_trace(f, i, "eliminate",
                     "identical earlier bounds check dominates this check");
      ir_inst_discard(check);
      break;
    }
  }
  ir_cfg_free(&cfg);
  return true;
}

static void ir_bce_trace(const ir_func_t *f, size_t pc, const char *status,
                           const char *reason) {
  if (!ir_bce_trace_enabled())
    return;
  const ir_inst_t *in = f && pc < f->len ? &f->data[pc] : NULL;
  const char *file = in && in->debug.file ? in->debug.file : "<unknown>";
  fprintf(stderr,
          "ir bce: %s pc=%zu at %s:%u:%u block_heat=%" PRIu64
          " loop_heat=%" PRIu64 " reason=%s\n",
          status ? status : "remark", pc, file, in ? in->debug.line : 0,
          in ? in->debug.column : 0, native_profile_block_hot(pc),
          native_profile_loop_hot(pc), reason ? reason : "none");
}

/*
 * Bounds-check elimination. The first case folds simple masked comparisons.
 * The second case removes lowered list/byte-buffer checks on the taken or
 * fall-through edge of a single-predecessor loop guard (`if i < len goto body`,
 * `if i <= len - 1 goto body`, `if i >= len goto exit`, or
 * `if i > len - 1 goto exit`) when the checked offset and dynamic byte length
 * share the same scale.
 */
bool ir_bounds_check_elim(ir_func_t *f) {
  if (!f || f->next_value <= 0)
    return true;
  bool *known = calloc((size_t)f->next_value, sizeof(bool));
  int64_t *value = calloc((size_t)f->next_value, sizeof(int64_t));
  int *defs = ir_build_defs(f);
  ir_value_fact_t *facts = calloc((size_t)f->next_value, sizeof(*facts));
  if (!known || !value || !defs || !facts) {
    free(known);
    free(value);
    free(defs);
    free(facts);
    return false;
  }
  bool have_facts =
      ir_analyze_values(f, facts, (size_t)f->next_value, NULL, 0);
  if (!ir_remove_dominated_bounds_checks(f)) {
    free(known);
    free(value);
    free(defs);
    free(facts);
    return false;
  }
  ir_scev_info_t scev = {0};
  bool have_scev = ir_scev_analyze(f, &scev);

  size_t current_label_i = SIZE_MAX;
  int current_label = -1;
  for (size_t i = 0; i < f->len; ++i) {
    ir_inst_t *in = &f->data[i];
    if (in->op == IR_LABEL) {
      current_label_i = i;
      current_label = (int)in->imm;
    }
    if (in->op == IR_BOUNDS_CHECK && current_label_i != SIZE_MAX &&
        ir_bounds_check_guard_safe(f, defs, i, current_label_i,
                                     current_label)) {
      ir_bce_trace(f, i, "eliminate",
                     "dominating loop guard proves index within length");
      *in = (ir_inst_t){.op = IR_NOP,
                          .dst = -1,
                          .a = -1,
                          .b = -1,
                          .c = -1,
                          .d = -1,
                          .e = -1,
                          .f = -1};
      continue;
    }
    if (in->op == IR_BOUNDS_CHECK && have_scev &&
        ir_scev_tbuf_bounds_check_safe(f, &scev, defs, i, in)) {
      ir_bce_trace(f, i, "eliminate",
                     "bounded affine tbuf offset is within tracked length");
      ir_inst_discard(in);
      continue;
    }

    if (in->op == IR_BOUNDS_CHECK && have_facts && in->b >= 0 &&
        in->b < f->next_value) {
      const ir_range_t *off = &facts[in->b].range;
      bool proven = off->has_min && off->has_max && off->min >= 0;
      if (proven && in->c >= 0 && in->c < f->next_value) {
        const ir_range_t *len = &facts[in->c].range;
        proven = len->has_min && len->min > 0 && off->max < len->min;
      } else if (proven && in->c < 0) {
        proven = in->imm > 0 && off->max < in->imm;
      } else {
        proven = false;
      }
      if (!proven && defs && in->b >= 0 && in->b < f->next_value &&
          defs[in->b] >= 0 && (size_t)defs[in->b] < f->len) {
        const ir_range_t *inst_off = &f->data[defs[in->b]].range;
        if (inst_off->has_min && inst_off->has_max && inst_off->min >= 0) {
          if (in->c >= 0 && in->c < f->next_value) {
            const ir_range_t *inst_len = &facts[in->c].range;
            if (!inst_len->has_min && defs[in->c] >= 0 &&
                (size_t)defs[in->c] < f->len)
              inst_len = &f->data[defs[in->c]].range;
            proven = inst_len->has_min && inst_len->min > 0 &&
                     inst_off->max < inst_len->min;
          } else if (in->c < 0) {
            proven = in->imm > 0 && inst_off->max < in->imm;
          }
        }
      }
      if (proven) {
        ir_bce_trace(f, i, "eliminate",
                       "retained range facts prove byte offset within length");
        ir_inst_discard(in);
        continue;
      }
    }
    if (in->op == IR_CONST_I64 && in->dst >= 0 && in->dst < f->next_value) {
      known[in->dst] = true;
      value[in->dst] = in->imm;
    }
    if (in->op != IR_CMP_I64 || in->a < 0 || in->b < 0)
      continue;
    if (in->cmp != IR_CMP_LT && in->cmp != IR_CMP_LE)
      continue;
    if (!known[in->b])
      continue;
    int64_t lim = value[in->b];
    /*
     * Find if a is AND with const mask.
     */
    for (size_t j = i; j > 0; --j) {
      const ir_inst_t *def = &f->data[j - 1];
      if (def->dst != in->a)
        continue;
      if (def->op == IR_AND_I64 && def->b >= 0 && known[def->b]) {
        int64_t mask = value[def->b];
        if (mask >= 0 && lim > 0 &&
            (in->cmp == IR_CMP_LT ? mask < lim : mask <= lim)) {
          *in = (ir_inst_t){
              .op = IR_CONST_I64,
              .dst = in->dst,
              .a = -1,
              .b = -1,
              .imm = 1,
              .range = {.has_min = true, .has_max = true, .min = 1, .max = 1}};
        }
      }
      break;
    }
  }
  if (ir_bce_trace_enabled()) {
    for (size_t i = 0; i < f->len; ++i) {
      const ir_inst_t *check = &f->data[i];
      if (check->op != IR_BOUNDS_CHECK)
        continue;
      const char *reason =
          "no recognized dominating guard discharges the check";
      if (have_facts && check->b >= 0 && check->b < f->next_value &&
          (!facts[check->b].range.has_min || !facts[check->b].range.has_max)) {
        reason = "checked offset has no retained range fact";
      } else if (have_facts && check->b >= 0 && check->b < f->next_value &&
                 facts[check->b].range.has_min &&
                 facts[check->b].range.min < 0) {
        reason = "checked offset may be negative";
      } else if (check->c >= 0 && have_facts && check->c < f->next_value &&
                 (!facts[check->c].range.has_min ||
                  !facts[check->c].range.has_max)) {
        reason = "dynamic length has no retained range fact";
      } else if (check->c >= 0 && have_facts && check->b >= 0 &&
                 check->b < f->next_value && check->c < f->next_value &&
                 facts[check->b].range.has_max &&
                 facts[check->c].range.has_min &&
                 facts[check->b].range.max >= facts[check->c].range.min) {
        reason = "offset maximum is not proven below the length minimum";
      } else if (check->c < 0 && check->imm <= 0) {
        reason = "check has no positive static or dynamic length proof";
      }
      ir_bce_trace(f, i, "retain", reason);
    }
  }
  ir_scev_free(&scev);
  free(facts);
  free(defs);
  free(known);
  free(value);
  return true;
}

/*
 * Local e-graph seed: reassociate pure (a+b)+c chains and commute consts to
 * the right on ADD/MUL for CSE friendliness. Bounded single forward pass.
 */
bool ir_egraph_local(ir_func_t *f) {
  if (!f || f->next_value <= 0)
    return true;
  int *defs = ir_build_defs(f);
  if (!defs)
    return false;
  for (size_t i = 0; i < f->len; ++i) {
    ir_inst_t *in = &f->data[i];
    if ((in->op != IR_ADD_I64 && in->op != IR_MUL_I64) || in->a < 0 ||
        in->b < 0)
      continue;
    int ad = in->a < f->next_value ? defs[in->a] : -1;
    int bd = in->b < f->next_value ? defs[in->b] : -1;
    bool a_const =
        ad >= 0 && (size_t)ad < i && f->data[ad].op == IR_CONST_I64;
    bool b_const =
        bd >= 0 && (size_t)bd < i && f->data[bd].op == IR_CONST_I64;
    /*
     * Canonicalize commutative scalar ops with constants on the right.
     */
    if (a_const && !b_const) {
      int t = in->a;
      in->a = in->b;
      in->b = t;
    }
  }
  free(defs);
  return true;
}

/*
 * apply_rules / isle_apply_nir live in isle.c (shared IR + machine form).
 */

/*
 * Small pure-function inliner: replace CALL to a known callee with a copy of
 * its straight-line body when body is tiny and pure.
 */
static const ir_inline_callee_t *ir_inline_callees;
static size_t ir_inline_callee_count;

void ir_set_inline_callees(const ir_inline_callee_t *callees,
                             size_t count) {
  ir_inline_callees = callees;
  ir_inline_callee_count = count;
}

static const ir_inline_callee_t *
ir_find_inline_callee_entry(const char *name) {
  if (!name)
    return NULL;
  for (size_t i = 0; i < ir_inline_callee_count; ++i) {
    const char *cname = ir_inline_callees[i].name;
    if (!cname)
      continue;
    if (strcmp(cname, name) == 0)
      return &ir_inline_callees[i];
    const char *dot = strrchr(cname, '.');
    if (dot && strcmp(dot + 1, name) == 0)
      return &ir_inline_callees[i];
    const char *ndot = strrchr(name, '.');
    if (ndot && strcmp(cname, ndot + 1) == 0)
      return &ir_inline_callees[i];
    if (native_sym_has_prefix(name, NATIVE_SYM_FN_PREFIX) &&
        strcmp(cname, name + NATIVE_SYM_PREFIX_LEN(NATIVE_SYM_FN_PREFIX)) == 0)
      return &ir_inline_callees[i];
    if (native_sym_has_prefix(cname, NATIVE_SYM_FN_PREFIX) &&
        strcmp(cname + NATIVE_SYM_PREFIX_LEN(NATIVE_SYM_FN_PREFIX), name) == 0)
      return &ir_inline_callees[i];
  }
  return NULL;
}

static const ir_func_t *ir_find_inline_callee(const char *name) {
  const ir_inline_callee_t *entry = ir_find_inline_callee_entry(name);
  return entry ? entry->func : NULL;
}

static bool ir_func_is_inline_candidate(const ir_func_t *f) {
  if (!f || f->len == 0 || f->len > 48)
    return false;
  if (f->len > 24 && !native_profile_should_inline(f->len))
    return false;
  for (size_t i = 0; i < f->len; ++i) {
    const ir_inst_t *in = &f->data[i];
    if (in->op == IR_CALL || in->op == IR_PHI || in->op == IR_BR ||
        in->op == IR_BR_IF || (in->op == IR_LABEL && i > 0))
      return false;
    if (in->op == IR_STORE_LOCAL &&
        (in->imm < 0 || in->imm >= (int64_t)f->param_count))
      return false;
  }
  return true;
}

static bool ir_func_has_control_flow(const ir_func_t *f) {
  if (!f)
    return false;
  for (size_t i = 0; i < f->len; ++i) {
    ir_op_t op = f->data[i].op;
    if (op == IR_BR || op == IR_BR_IF || op == IR_PHI ||
        (op == IR_LABEL && i > 0))
      return true;
  }
  return false;
}

static bool ir_is_i64_binop(ir_op_t op) {
  return op == IR_ADD_I64 || op == IR_MUL_I64 || op == IR_SUB_I64 ||
         op == IR_AND_I64 || op == IR_OR_I64 || op == IR_XOR_I64 ||
         op == IR_SHL_I64 || op == IR_SAR_I64 || op == IR_DIV_I64 ||
         op == IR_MOD_I64;
}

/*
 * Ensure room for `extra` more instructions at index `at` (shifts tail).
 */
static bool ir_ensure_insert(ir_func_t *f, size_t at, size_t extra) {
  if (!f || extra == 0)
    return true;
  if (f->len + extra > f->cap) {
    size_t nc = f->cap ? f->cap * 2 : 64;
    while (nc < f->len + extra)
      nc *= 2;
    ir_inst_t *nd = native_realloc_array(f->data, nc, sizeof(*nd));
    if (!nd)
      return false;
    f->data = nd;
    f->cap = nc;
  }
  memmove(&f->data[at + extra], &f->data[at],
          (f->len - at) * sizeof(ir_inst_t));
  f->len += extra;
  return true;
}

typedef struct {
  bool known;
  int64_t value;
} ir_ipa_const_fact_t;

static bool ir_ipa_i64_binop(ir_op_t op) {
  return op == IR_ADD_I64 || op == IR_SUB_I64 || op == IR_MUL_I64 ||
         op == IR_AND_I64 || op == IR_OR_I64 || op == IR_XOR_I64 ||
         op == IR_SHL_I64 || op == IR_SAR_I64 || op == IR_ROR32_I64;
}

static bool ir_ipa_const_eval(ir_op_t op, int64_t a, int64_t b,
                                ir_cmp_t cmp, int64_t *out) {
  uint64_t ua = (uint64_t)a;
  uint64_t ub = (uint64_t)b;
  if (!out)
    return false;
  switch (op) {
  case IR_ADD_I64:
    *out = (int64_t)(ua + ub);
    return true;
  case IR_SUB_I64:
    *out = (int64_t)(ua - ub);
    return true;
  case IR_MUL_I64:
    *out = (int64_t)(ua * ub);
    return true;
  case IR_AND_I64:
    *out = (int64_t)(ua & ub);
    return true;
  case IR_OR_I64:
    *out = (int64_t)(ua | ub);
    return true;
  case IR_XOR_I64:
    *out = (int64_t)(ua ^ ub);
    return true;
  case IR_SHL_I64:
    *out = (int64_t)(ua << (ub & 63u));
    return true;
  case IR_SAR_I64:
    *out = (int64_t)(ua >> (ub & 63u));
    if (a < 0 && (ub & 63u) != 0)
      *out |= (int64_t)(UINT64_MAX << (64u - (ub & 63u)));
    return true;
  case IR_ROR32_I64: {
    uint32_t x = (uint32_t)ua;
    unsigned shift = (unsigned)(ub & 31u);
    uint32_t r = shift == 0 ? x : (x >> shift) | (x << (32u - shift));
    *out = (int64_t)r;
    return true;
  }
  case IR_CMP_I64: {
    bool result = false;
    switch (cmp) {
    case IR_CMP_EQ:
      result = a == b;
      break;
    case IR_CMP_NE:
      result = a != b;
      break;
    case IR_CMP_LT:
      result = a < b;
      break;
    case IR_CMP_LE:
      result = a <= b;
      break;
    case IR_CMP_GT:
      result = a > b;
      break;
    case IR_CMP_GE:
      result = a >= b;
      break;
    default:
      return false;
    }
    *out = result ? 1 : 0;
    return true;
  }
  default:
    return false;
  }
}

static bool ir_ipa_body_is_scalar_pure(const ir_func_t *callee) {
  if (!callee || callee->len == 0 || callee->param_count == 0)
    return callee && callee->len != 0;
  for (size_t i = 0; i < callee->len; ++i) {
    const ir_inst_t *in = &callee->data[i];
    unsigned effects = in->effects | ir_inst_effects(in);
    const unsigned forbidden =
        IR_EFFECT_READ_MEMORY | IR_EFFECT_WRITE_MEMORY |
        IR_EFFECT_VOLATILE | IR_EFFECT_MAY_TRAP | IR_EFFECT_ALLOCATION |
        IR_EFFECT_UNKNOWN_SIDE_EFFECT | IR_EFFECT_IO | IR_EFFECT_THREAD |
        IR_EFFECT_FFI | IR_EFFECT_FENV;
    if ((effects & forbidden) != 0)
      return false;
    switch (in->op) {
    case IR_NOP:
    case IR_LABEL:
    case IR_CONST_I64:
    case IR_COPY:
    case IR_LOAD_LOCAL:
    case IR_STORE_LOCAL:
    case IR_RET:
    case IR_ADD_I64:
    case IR_SUB_I64:
    case IR_MUL_I64:
    case IR_AND_I64:
    case IR_OR_I64:
    case IR_XOR_I64:
    case IR_SHL_I64:
    case IR_SAR_I64:
    case IR_ROR32_I64:
    case IR_CMP_I64:
      break;
    default:
      /*
       * In particular reject calls, branches, and every address operation.
       */
      return false;
    }
  }
  return true;
}

static bool ir_ipa_eval_callee(const ir_func_t *callee, const int64_t *args,
                                 size_t arg_count, int64_t *result) {
  if (!callee || !args || !result || arg_count != callee->param_count ||
      !ir_ipa_body_is_scalar_pure(callee))
    return false;
  size_t value_count = callee->next_value > 0 ? (size_t)callee->next_value : 1;
  size_t local_count = callee->param_count;
  for (size_t i = 0; i < callee->len; ++i) {
    const ir_inst_t *in = &callee->data[i];
    if ((in->op == IR_LOAD_LOCAL || in->op == IR_STORE_LOCAL) &&
        in->imm >= 0 && (size_t)in->imm + 1 > local_count)
      local_count = (size_t)in->imm + 1;
  }
  ir_ipa_const_fact_t *facts = calloc(value_count, sizeof(*facts));
  ir_ipa_const_fact_t *locals =
      calloc(local_count ? local_count : 1, sizeof(*locals));
  if (!facts || !locals) {
    free(facts);
    free(locals);
    return false;
  }
  for (size_t i = 0; i < arg_count; ++i) {
    locals[i].known = true;
    locals[i].value = args[i];
  }
  bool found_return = false;
  int64_t return_value = 0;
  bool ok = true;
  for (size_t i = 0; ok && i < callee->len; ++i) {
    const ir_inst_t *in = &callee->data[i];
    int64_t value = 0;
    switch (in->op) {
    case IR_NOP:
    case IR_LABEL:
      break;
    case IR_CONST_I64:
      if (in->dst < 0 || (size_t)in->dst >= value_count) {
        ok = false;
        break;
      }
      facts[in->dst] = (ir_ipa_const_fact_t){true, in->imm};
      break;
    case IR_COPY:
      if (in->dst < 0 || in->a < 0 || (size_t)in->dst >= value_count ||
          (size_t)in->a >= value_count || !facts[in->a].known) {
        ok = false;
        break;
      }
      facts[in->dst] = facts[in->a];
      break;
    case IR_LOAD_LOCAL:
      if (in->dst < 0 || in->imm < 0 || (size_t)in->dst >= value_count ||
          (size_t)in->imm >= local_count || !locals[in->imm].known) {
        ok = false;
        break;
      }
      facts[in->dst] = locals[in->imm];
      break;
    case IR_STORE_LOCAL:
      if (in->imm < 0 || (size_t)in->imm >= local_count || in->a < 0 ||
          (size_t)in->a >= value_count || !facts[in->a].known) {
        ok = false;
        break;
      }
      locals[in->imm] = facts[in->a];
      break;
    case IR_RET:
      if (in->a < 0 || (size_t)in->a >= value_count || !facts[in->a].known) {
        ok = false;
        break;
      }
      return_value = facts[in->a].value;
      found_return = true;
      break;
    default:
      if (ir_ipa_i64_binop(in->op) || in->op == IR_CMP_I64) {
        if (in->dst < 0 || in->a < 0 || in->b < 0 ||
            (size_t)in->dst >= value_count || (size_t)in->a >= value_count ||
            (size_t)in->b >= value_count || !facts[in->a].known ||
            !facts[in->b].known ||
            !ir_ipa_const_eval(in->op, facts[in->a].value, facts[in->b].value,
                                 in->cmp, &value)) {
          ok = false;
          break;
        }
        facts[in->dst] = (ir_ipa_const_fact_t){true, value};
      } else {
        ok = false;
      }
      break;
    }
  }
  free(facts);
  free(locals);
  if (!ok || !found_return)
    return false;
  *result = return_value;
  return true;
}

static bool ir_ipa_collect_constants(const ir_func_t *caller,
                                       ir_ipa_const_fact_t *facts) {
  if (!caller || !facts)
    return false;
  for (size_t i = 0; i < caller->len; ++i) {
    const ir_inst_t *in = &caller->data[i];
    if (in->dst < 0 || (size_t)in->dst >= (size_t)caller->next_value)
      continue;
    int64_t value = 0;
    if (in->op == IR_CONST_I64) {
      facts[in->dst] = (ir_ipa_const_fact_t){true, in->imm};
    } else if (in->op == IR_COPY && in->a >= 0 &&
               (size_t)in->a < (size_t)caller->next_value &&
               facts[in->a].known) {
      facts[in->dst] = facts[in->a];
    } else if ((ir_ipa_i64_binop(in->op) || in->op == IR_CMP_I64) &&
               in->a >= 0 && in->b >= 0 &&
               (size_t)in->a < (size_t)caller->next_value &&
               (size_t)in->b < (size_t)caller->next_value &&
               facts[in->a].known && facts[in->b].known &&
               ir_ipa_const_eval(in->op, facts[in->a].value,
                                   facts[in->b].value, in->cmp, &value)) {
      facts[in->dst] = (ir_ipa_const_fact_t){true, value};
    }
  }
  return true;
}

bool ir_ipa_constprop(ir_func_t *f) {
  if (!f || f->len == 0 || f->next_value <= 0 || ir_inline_callee_count == 0)
    return true;
  ir_ipa_const_fact_t *facts = calloc((size_t)f->next_value, sizeof(*facts));
  if (!facts)
    return false;
  ir_ipa_collect_constants(f, facts);
  for (size_t i = 0; i < f->len; ++i) {
    ir_inst_t *in = &f->data[i];
    if (in->op != IR_CALL || in->dst < 0 || !in->symbol ||
        !(in->flags & IR_INST_F_EFFECTS_KNOWN))
      continue;
    unsigned effects = ir_effective_effects(in);
    if ((effects &
         (IR_EFFECT_READ_MEMORY | IR_EFFECT_WRITE_MEMORY |
          IR_EFFECT_VOLATILE | IR_EFFECT_MAY_TRAP | IR_EFFECT_ALLOCATION |
          IR_EFFECT_UNKNOWN_SIDE_EFFECT | IR_EFFECT_IO |
          IR_EFFECT_THREAD | IR_EFFECT_FFI | IR_EFFECT_FENV)) != 0)
      continue;
    const ir_func_t *callee = ir_find_inline_callee(in->symbol);
    if (!callee || callee == f || in->imm < 0 ||
        in->imm != (int64_t)callee->param_count || in->imm > IR_CALL_MAX_ARGS)
      continue;
    int args[IR_CALL_MAX_ARGS];
    int argc = 0;
    if (!ir_call_args(in, f->next_value, args, IR_CALL_MAX_ARGS, &argc,
                        NULL, 0) ||
        argc != in->imm)
      continue;
    int64_t arg_values[IR_CALL_MAX_ARGS];
    bool args_ok = true;
    for (int j = 0; j < argc; ++j) {
      if (args[j] < 0 || (size_t)args[j] >= (size_t)f->next_value ||
          !facts[args[j]].known) {
        args_ok = false;
        break;
      }
      arg_values[j] = facts[args[j]].value;
    }
    if (!args_ok)
      continue;
    int64_t result = 0;
    if (!ir_ipa_eval_callee(callee, arg_values, (size_t)argc, &result))
      continue;
    int dst = in->dst;
    ir_debug_loc_t debug = in->debug;
    free(in->extra_args);
    free(in->arg_sizes);
    free(in->phi_incoming);
    *in = (ir_inst_t){
        .op = IR_CONST_I64,
        .dst = dst,
        .imm = result,
        .debug = debug,
        .range = {
            .has_min = true, .has_max = true, .min = result, .max = result}};
    facts[dst] = (ir_ipa_const_fact_t){true, result};
    if (trace_enabled("TRACE_IPA_CP"))
      fprintf(stderr, "ipa-cp: %s -> %" PRId64 "\n", in->symbol, result);
  }
  free(facts);
  return true;
}

bool ir_inline_small(ir_func_t *f) {
  if (!f || ir_inline_callee_count == 0)
    return true;
  for (size_t i = 0; i < f->len; ++i) {
    ir_inst_t *in = &f->data[i];
    if (in->op != IR_CALL || !in->symbol)
      continue;
    /*
     * An extern may share its spelling with a Nytrix helper (for example
     * libc's `div`).  Its ABI and side effects belong to the foreign
     * declaration; never inline a same-named local body into it.
     */
    if (in->flags & IR_INST_F_EXTERN)
      continue;
    const ir_func_t *callee = ir_find_inline_callee(in->symbol);
    if (!callee || !ir_func_is_inline_candidate(callee))
      continue;
    size_t callee_ret_count = 0;
    for (size_t k = 0; k < callee->len; ++k)
      callee_ret_count += callee->data[k].op == IR_RET;

    /*
     * Constant-return fast path: replace the call with the constant ONLY
     * when EVERY return in the callee yields that SAME constant and the
     * body contains nothing observable (no calls, stores, or trapping
     * ops). The previous shape fired when ANY ret was constant, so a
     * callee like `if c { return 1 } expensive()` folded to 1 on every
     * path and silently dropped the other return's value.
     */
    int64_t ret_imm = 0;
    bool ret_const = true;
    bool saw_ret = false;
    for (size_t k = 0; k < callee->len && ret_const; ++k) {
      const ir_inst_t *c = &callee->data[k];
      if (c->op == IR_RET) {
        if (c->a < 0) {
          ret_const = false;
          break;
        }
        int64_t this_imm = 0;
        bool this_const = false;
        for (size_t j = 0; j < k; ++j) {
          if (callee->data[j].op == IR_CONST_I64 &&
              callee->data[j].dst == c->a) {
            this_imm = callee->data[j].imm;
            this_const = true;
          }
        }
        if (!this_const || (saw_ret && this_imm != ret_imm)) {
          ret_const = false;
          break;
        }
        ret_imm = this_imm;
        saw_ret = true;
        continue;
      }
      switch (c->op) {
      case IR_NOP:
      case IR_LABEL:
      case IR_BR:
      case IR_BR_IF:
      case IR_CONST_I64:
      case IR_COPY:
        continue;
      default:
        ret_const = false;
        break;
      }
    }
    if (ret_const && saw_ret && in->dst >= 0) {
      *in = (ir_inst_t){.op = IR_CONST_I64,
                          .dst = in->dst,
                          .imm = ret_imm,
                          .range = {.has_min = true,
                                    .has_max = true,
                                    .min = ret_imm,
                                    .max = ret_imm}};
      continue;
    }

    /*
     * Single-expression callees: load.local 0; op; ret — specialize when
     * one arg and pure unary/binary on that arg only.
     */
    if (callee->len == 3 && in->a >= 0 && in->dst >= 0 &&
        callee->data[0].op == IR_LOAD_LOCAL && callee->data[0].imm == 0 &&
        callee->data[2].op == IR_RET &&
        callee->data[2].a == callee->data[1].dst) {
      const ir_inst_t *op = &callee->data[1];
      if (ir_is_i64_binop(op->op)) {
        /*
         * Need const second operand in callee.
         */
        int64_t imm = 0;
        bool has_imm = false;
        if (op->a == callee->data[0].dst && op->b >= 0) {
          for (size_t j = 0; j < callee->len; ++j)
            if (callee->data[j].op == IR_CONST_I64 &&
                callee->data[j].dst == op->b) {
              imm = callee->data[j].imm;
              has_imm = true;
            }
        }
        if (has_imm) {
          /*
           * Expand call to: const imm; op arg, imm → dst
           */
          if (!ir_ensure_insert(f, i, 1))
            return false;
          int cdst = f->next_value++;
          int adst = in->dst;
          int arg = in->a;
          ir_op_t oop = op->op;
          f->data[i] = (ir_inst_t){
              .op = IR_CONST_I64,
              .dst = cdst,
              .imm = imm,
              .range = {
                  .has_min = true, .has_max = true, .min = imm, .max = imm}};
          f->data[i + 1] =
              (ir_inst_t){.op = oop, .dst = adst, .a = arg, .b = cdst};
          i++;
          continue;
        }
      }
    }

    /*
     * Generic two-parameter binary operation callee inlining:
     * trace return value back to an operation on parameters (add, mul, cmp,
     * etc.)
     */
    int b_op = -1, b_p0 = -1, b_p1 = -1;
    ir_cmp_t b_cmp = IR_CMP_EQ;
    int ret_val = -1;
    for (size_t k = 0; k < callee->len; ++k) {
      if (callee->data[k].op == IR_RET) {
        ret_val = callee->data[k].a;
        break;
      }
    }
    if (ret_val >= 0 && in->dst >= 0) {
      for (int depth = 0; depth < 16; ++depth) {
        int def_i = -1;
        for (size_t k = 0; k < callee->len; ++k) {
          if (callee->data[k].dst == ret_val) {
            def_i = (int)k;
            break;
          }
        }
        if (def_i < 0)
          break;
        const ir_inst_t *def = &callee->data[def_i];
        if (def->op == IR_COPY && def->a >= 0) {
          ret_val = def->a;
        } else if (ir_is_i64_binop(def->op) || def->op == IR_ADD_F64 ||
                   def->op == IR_SUB_F64 || def->op == IR_MUL_F64 ||
                   def->op == IR_DIV_F64 || def->op == IR_CMP_I64 ||
                   def->op == IR_CMP_F64) {
          int p0 = def->a, p1 = def->b;
          int param0 = (p0 >= 0 && p0 < (int)callee->param_count) ? p0 : -1;
          int param1 = (p1 >= 0 && p1 < (int)callee->param_count) ? p1 : -1;
          for (size_t k = 0; k < callee->len; ++k) {
            const ir_inst_t *c = &callee->data[k];
            if (c->dst == p0 && c->op == IR_LOAD_LOCAL && c->imm >= 0 &&
                c->imm < (int64_t)callee->param_count)
              param0 = (int)c->imm;
            if (c->dst == p1 && c->op == IR_LOAD_LOCAL && c->imm >= 0 &&
                c->imm < (int64_t)callee->param_count)
              param1 = (int)c->imm;
            if (c->dst == p0 && c->op == IR_COPY && c->a >= 0 &&
                c->a < (int)callee->param_count)
              param0 = c->a;
            if (c->dst == p1 && c->op == IR_COPY && c->a >= 0 &&
                c->a < (int)callee->param_count)
              param1 = c->a;
          }
          if (param0 >= 0 && param1 >= 0) {
            b_op = def->op;
            b_p0 = param0;
            b_p1 = param1;
            b_cmp = def->cmp;
          }
          break;
        } else
          break;
      }
    }
    if (callee_ret_count == 1 && b_op >= 0 && b_p0 >= 0 && b_p1 >= 0 &&
        (in->imm >= 2 || (in->a >= 0 && in->b >= 0))) {
      int call_args[6] = {in->a, in->b, in->c, in->d, in->e, in->f};
      int arg0 = b_p0 < 6 ? call_args[b_p0] : -1;
      int arg1 = b_p1 < 6 ? call_args[b_p1] : -1;
      if (arg0 >= 0 && arg1 >= 0) {
        *in = (ir_inst_t){.op = (ir_op_t)b_op,
                            .dst = in->dst,
                            .a = arg0,
                            .b = arg1,
                            .cmp = b_cmp};
        continue;
      }
    }

    /*
     * Three-inst with const in middle: load0; const; binop; ret (len 4).
     */
    if (callee->len == 4 && in->a >= 0 && in->dst >= 0 &&
        callee->data[0].op == IR_LOAD_LOCAL && callee->data[0].imm == 0 &&
        callee->data[1].op == IR_CONST_I64 &&
        ir_is_i64_binop(callee->data[2].op) &&
        callee->data[2].a == callee->data[0].dst &&
        callee->data[2].b == callee->data[1].dst &&
        callee->data[3].op == IR_RET &&
        callee->data[3].a == callee->data[2].dst) {
      if (!ir_ensure_insert(f, i, 1))
        return false;
      int cdst = f->next_value++;
      int adst = in->dst;
      int arg = in->a;
      int64_t imm = callee->data[1].imm;
      ir_op_t oop = callee->data[2].op;
      f->data[i] = (ir_inst_t){
          .op = IR_CONST_I64,
          .dst = cdst,
          .imm = imm,
          .range = {.has_min = true, .has_max = true, .min = imm, .max = imm}};
      f->data[i + 1] =
          (ir_inst_t){.op = oop, .dst = adst, .a = arg, .b = cdst};
      i++;
      continue;
    }

    /*
     * General pure body splice (≤12 insts): map load.local p → arg, remap
     * temps, replace CALL with inlined stream ending in COPY to call dst.
     */
    if (callee_ret_count == 1 && callee->len <= 14 && callee->len >= 2 &&
        in->dst >= 0) {
      int args[6] = {in->a, in->b, in->c, in->d, in->e, in->f};
      int arity = (int)in->imm;
      if (arity < 0)
        arity = 0;
      if (arity > 6)
        arity = 6;
      bool ok_s = true;
      int max_loc = -1;
      for (size_t k = 0; k < callee->len; ++k) {
        const ir_inst_t *c = &callee->data[k];
        if (c->op == IR_NOP || c->op == IR_RET || c->op == IR_LABEL)
          continue;
        if (c->op == IR_LOAD_LOCAL) {
          if (c->imm > max_loc)
            max_loc = (int)c->imm;
          continue;
        }
        if (c->op == IR_STORE_LOCAL) {
          ok_s = false;
          break;
        }
        if (c->op == IR_CONST_I64 || c->op == IR_CONST_F64 ||
            c->op == IR_COPY || ir_is_i64_binop(c->op) ||
            c->op == IR_ADD_F64 || c->op == IR_SUB_F64 ||
            c->op == IR_MUL_F64 || c->op == IR_DIV_F64 ||
            c->op == IR_CMP_I64 || c->op == IR_CMP_F64)
          continue;
        ok_s = false;
        break;
      }
      if (ok_s && max_loc < arity) {
        size_t body_n = 0;
        for (size_t k = 0; k < callee->len; ++k)
          if (callee->data[k].op != IR_RET &&
              callee->data[k].op != IR_NOP &&
              callee->data[k].op != IR_LABEL)
            body_n++;
        if (body_n > 0 && body_n <= 12) {
          int *vmap = NULL;
          if (callee->next_value > 0) {
            vmap = calloc((size_t)callee->next_value, sizeof(int));
            if (!vmap)
              return false;
            for (int v = 0; v < callee->next_value; ++v)
              vmap[v] = -1;
          }
          if (!ir_ensure_insert(f, i, body_n)) {
            free(vmap);
            return false;
          }
          size_t w = i;
          int call_dst = in->dst;
          for (size_t k = 0; k < callee->len; ++k) {
            const ir_inst_t *c = &callee->data[k];
            if (c->op == IR_NOP || c->op == IR_LABEL)
              continue;
            if (c->op == IR_RET) {
              int src = -1;
              if (c->a >= 0 && vmap && c->a < callee->next_value &&
                  vmap[c->a] >= 0)
                src = vmap[c->a];
              else if (c->a >= 0 && c->a < arity)
                src = args[c->a];
              if (src >= 0)
                f->data[w++] = (ir_inst_t){
                    .op = IR_COPY, .dst = call_dst, .a = src, .b = -1};
              continue;
            }
            if (c->op == IR_LOAD_LOCAL && c->imm >= 0 &&
                (int)c->imm < arity) {
              int nd = f->next_value++;
              if (vmap && c->dst >= 0 && c->dst < callee->next_value)
                vmap[c->dst] = nd;
              f->data[w++] = (ir_inst_t){
                  .op = IR_COPY, .dst = nd, .a = args[c->imm], .b = -1};
              continue;
            }
            ir_inst_t ni = *c;
            if (ni.dst >= 0) {
              int nd = f->next_value++;
              if (vmap && ni.dst < callee->next_value)
                vmap[ni.dst] = nd;
              ni.dst = nd;
            }
            if (ni.a >= 0 && vmap && ni.a < callee->next_value &&
                vmap[ni.a] >= 0)
              ni.a = vmap[ni.a];
            if (ni.b >= 0 && vmap && ni.b < callee->next_value &&
                vmap[ni.b] >= 0)
              ni.b = vmap[ni.b];
            f->data[w++] = ni;
          }
          for (size_t z = w; z <= i + body_n && z < f->len; ++z)
            f->data[z] =
                (ir_inst_t){.op = IR_NOP, .dst = -1, .a = -1, .b = -1};
          free(vmap);
          i = w > 0 ? w - 1 : i;
          continue;
        }
      }
    }
  }
  return true;
}

/*
 * Opt-in inliner remarks.  Keep explanation work off the optimizer fast path
 * unless explicitly requested so normal compilation does not allocate or
 * format diagnostics.
 */
static bool ir_inline_trace_enabled(void) {
  return trace_enabled("TRACE_INLINE");
}

static void ir_inline_trace(const ir_func_t *caller, size_t call_idx,
                              const char *callee, const char *status,
                              const char *reason) {
  if (!ir_inline_trace_enabled())
    return;
  const ir_inst_t *call =
      caller && call_idx < caller->len ? &caller->data[call_idx] : NULL;
  const char *file = call && call->debug.file ? call->debug.file : "<unknown>";
  unsigned line = call ? call->debug.line : 0;
  unsigned column = call ? call->debug.column : 0;
  fprintf(stderr, "ir inline: %s pc=%zu callee=%s at %s:%u:%u reason=%s\n",
          status ? status : "remark", call_idx, callee ? callee : "<unknown>",
          file, line, column, reason ? reason : "none");
}

static bool ir_inline_value_is_const(const ir_func_t *f, size_t before,
                                       int value) {
  if (!f || value < 0)
    return false;
  if (before > f->len)
    before = f->len;
  for (size_t i = before; i-- > 0;) {
    const ir_inst_t *in = &f->data[i];
    if (in->dst != value)
      continue;
    return in->op == IR_CONST_I64 || in->op == IR_CONST_F64 ||
           in->op == IR_CONST_F32;
  }
  return false;
}

/*
 * Cheap structural loop-depth estimate for profitability.  Canonical IR
 * loops carry a backward branch to an earlier label; count the intervals that
 * contain the call.  This is deliberately only a cost-model hint: legality
 * and correctness never depend on the estimate, and deeply nested credit is
 * capped by the caller below.
 */
static size_t ir_inline_static_loop_depth(const ir_func_t *f,
                                            size_t call_idx) {
  if (!f || call_idx >= f->len)
    return 0;
  size_t depth = 0;
  for (size_t i = call_idx + 1; i < f->len; ++i) {
    const ir_inst_t *term = &f->data[i];
    if (term->op != IR_BR && term->op != IR_BR_IF)
      continue;
    size_t target = SIZE_MAX;
    for (size_t j = 0; j <= call_idx; ++j) {
      if (f->data[j].op == IR_LABEL && f->data[j].imm == term->imm) {
        target = j;
        break;
      }
    }
    if (target != SIZE_MAX && target <= call_idx) {
      ++depth;
      if (depth == 3)
        break;
    }
  }
  return depth;
}

typedef size_t ir_inline_expansion_t;

/*
 * Immutable ancestry nodes replace the old fixed six-symbol expansion stack.
 * An instruction stores only a node index; descendants append one node and
 * share their parent's prefix.  Exact cycle detection is therefore O(depth)
 * with no arbitrary call-chain depth limit, while the pass-wide splice budget
 * below remains the sole code-growth bound.
 */
typedef struct {
  const char *symbol;
  size_t parent;
} ir_inline_chain_node_t;

typedef struct {
  ir_inline_chain_node_t *data;
  size_t len;
  size_t cap;
} ir_inline_chain_t;

static bool ir_inline_expansion_allows(const ir_inline_chain_t *chain,
                                         ir_inline_expansion_t expansion,
                                         const char *callee_symbol) {
  if (!chain || !callee_symbol)
    return false;
  for (size_t at = expansion; at != SIZE_MAX;) {
    if (at >= chain->len)
      return false;
    const ir_inline_chain_node_t *node = &chain->data[at];
    if (!node->symbol || strcmp(node->symbol, callee_symbol) == 0)
      return false;
    at = node->parent;
  }
  return true;
}

static bool ir_inline_chain_push(ir_inline_chain_t *chain,
                                   ir_inline_expansion_t parent,
                                   const char *symbol,
                                   ir_inline_expansion_t *out) {
  if (!chain || !symbol || !out)
    return false;
  if (chain->len == chain->cap) {
    size_t next = chain->cap ? chain->cap * 2u : 16u;
    if (next < chain->cap)
      return false;
    ir_inline_chain_node_t *data =
        native_realloc_array(chain->data, next, sizeof(*data));
    if (!data)
      return false;
    chain->data = data;
    chain->cap = next;
  }
  *out = chain->len;
  chain->data[chain->len++] =
      (ir_inline_chain_node_t){.symbol = symbol, .parent = parent};
  return true;
}

static bool ir_inline_expansion_reserve(ir_inline_expansion_t **expansions,
                                          size_t *capacity, size_t needed) {
  if (needed <= *capacity)
    return true;
  size_t next_capacity = *capacity ? *capacity : 16;
  while (next_capacity < needed) {
    if (next_capacity > SIZE_MAX / 2) {
      next_capacity = needed;
      break;
    }
    next_capacity *= 2;
  }
  ir_inline_expansion_t *next =
      native_realloc_array(*expansions, next_capacity, sizeof(*next));
  if (!next)
    return false;
  *expansions = next;
  *capacity = next_capacity;
  return true;
}

static void ir_inline_expansion_splice(ir_inline_expansion_t *expansions,
                                         size_t old_len, size_t call_idx,
                                         size_t inserted,
                                         ir_inline_expansion_t child) {
  memmove(&expansions[call_idx + inserted], &expansions[call_idx + 1],
          (old_len - call_idx - 1) * sizeof(*expansions));
  for (size_t i = 0; i < inserted; ++i)
    expansions[call_idx + i] = child;
}

/*
 * Cost model for inlining.  Profile heat raises the size budget, constants and
 * optimization-exposing operations add a bounded benefit credit, while a high
 * temporary-value count approximates post-inline register-pressure growth.
 */
static bool ir_should_inline_general(const ir_func_t *caller,
                                       const ir_inst_t *call,
                                       const ir_func_t *callee,
                                       size_t call_idx,
                                       const ir_inline_chain_t *chain,
                                       ir_inline_expansion_t expansion,
                                       const char *callee_symbol) {
  const char *symbol = call ? call->symbol : NULL;
  if (!caller || !call || !callee || callee == caller || callee->len == 0 ||
      call->imm < 0 || call->imm > IR_CALL_MAX_ARGS ||
      (call->flags & (IR_INST_F_SRET | IR_INST_F_EXTERN))) {
    ir_inline_trace(caller, call_idx, symbol, "reject",
                      "unsupported call shape or recursive/sret callee");
    return false;
  }

  if (!ir_inline_expansion_allows(chain, expansion, callee_symbol)) {
    ir_inline_trace(caller, call_idx, symbol, "reject",
                      "symbol-recursive inline expansion");
    return false;
  }

  /*
   * Qualified calls are commonly attached-method/module dispatches.  Their
   * names are also intentionally matched by leaf during reachability, while
   * the CFG inliner rewrites labels and continuation edges.  Keeping a
   * control-flow body as a real call preserves the nominal owner and avoids
   * conflating two qualified methods that share a leaf name.  Straight-line
   * qualified helpers remain eligible for the cheap/safe path below.
   */
  if (symbol && strchr(symbol, '.') && ir_func_has_control_flow(callee)) {
    ir_inline_trace(caller, call_idx, symbol, "reject",
                      "qualified control-flow callee remains out of line");
    return false;
  }

  uint64_t block_heat = native_profile_block_hot(call_idx);
  uint64_t loop_heat = native_profile_loop_hot(call_idx);
  uint64_t edge_heat = native_profile_edge_hot(call_idx, call_idx + 1);
  bool hot = (native_profile_steps() > 10000 && edge_heat > 100) ||
             (native_profile_steps() > 1000 && block_heat > 50) ||
             loop_heat >= 32;
  size_t max_callee_size = hot ? 256 : 192;

  int args[IR_CALL_MAX_ARGS];
  int arity = 0;
  if (!ir_call_args(call, caller->next_value, args, IR_CALL_MAX_ARGS,
                      &arity, NULL, 0)) {
    ir_inline_trace(caller, call_idx, symbol, "reject",
                      "malformed call argument vector");
    return false;
  }

  size_t constant_args = 0;
  for (int a = 0; a < arity; ++a)
    if (ir_inline_value_is_const(caller, call_idx, args[a]))
      ++constant_args;
  size_t static_loop_depth = ir_inline_static_loop_depth(caller, call_idx);

  /*
   * A call in a statically-recognizable loop pays its overhead every
   * iteration even when runtime profile data is unavailable (the normal
   * ahead-of-time / warm-no-exec benchmark case).  The old 64-instruction
   * ceiling therefore rejected medium-sized loop helpers before later
   * scalarization/BCE/vectorization could see through the call boundary.
   * Keep straight-line cold callers conservative, but give repeated static
   * loop calls the same first-tier budget as a hot call, and a little more
   * for nested loops where the amortized benefit is larger.
   */
  if (static_loop_depth >= 2 && max_callee_size < 384)
    max_callee_size = 384;
  else if (static_loop_depth >= 1 && max_callee_size < 256)
    max_callee_size = 256;

  size_t optimization_credit = constant_args * 8 + static_loop_depth * 12;
  for (size_t k = 0; k < callee->len; ++k) {
    const ir_inst_t *in = &callee->data[k];
    /*
     * Immutable parameter loads are substituted with caller SSA arguments.
     * Mutable/address-taken formals are legal too: the clone path materializes
     * only those bindings into fresh caller-local slots before entering the
     * cloned body.
     */
    if ((in->op == IR_LOAD_LOCAL || in->op == IR_STORE_LOCAL ||
         in->op == IR_ADDR_LOCAL) &&
        (in->imm < 0 || in->imm >= INT_MAX)) {
      ir_inline_trace(caller, call_idx, symbol, "reject",
                        "callee has an invalid local-slot reference");
      return false;
    }
    if (in->op == IR_ALLOCA)
      optimization_credit += 4;
    else if (in->op == IR_BOUNDS_CHECK)
      optimization_credit += 3;
  }
  if (optimization_credit > 64)
    optimization_credit = 64;

  size_t pressure_penalty = 0;
  if (callee->next_value > 32) {
    pressure_penalty = (size_t)(callee->next_value - 32) / 2;
    /*
     * Register pressure still matters, but an unbounded synthetic penalty
     * used to defeat otherwise-profitable repeated-call inlining.
     */
    if (static_loop_depth && pressure_penalty > 64)
      pressure_penalty = 64;
  }
  size_t effective_size = callee->len;
  if (pressure_penalty > SIZE_MAX - effective_size)
    effective_size = SIZE_MAX;
  else
    effective_size += pressure_penalty;
  size_t budget = max_callee_size;
  if (optimization_credit <= SIZE_MAX - budget)
    budget += optimization_credit;

  if (effective_size > budget) {
    ir_inline_trace(
        caller, call_idx, symbol, "reject",
        "code-size/register-pressure cost exceeds benefit budget");
    return false;
  }

  ir_inline_trace(
      caller, call_idx, symbol, "accept",
      hot ? "hot call is legal and profitable"
          : (static_loop_depth
                 ? "loop nesting raises repeated-call benefit"
                 : (constant_args ? "constant exposure offsets inline cost"
                                  : "legal callee fits inline budget")));
  return true;
}

static bool ir_inline_push(ir_func_t *f, ir_inst_t in) {
  /*
   * Synthesized control-flow/local instructions must carry the same canonical
   * effect mask as instructions emitted through ir_emit().  Recompute here
   * so clone/splice helpers cannot accidentally leave stale metadata behind.
   */
  in.effects = ir_inst_effects(&in);
  if (f->len == f->cap) {
    size_t cap = f->cap ? f->cap * 2 : 32;
    ir_inst_t *data = native_realloc_array(f->data, cap, sizeof(*data));
    if (!data)
      return false;
    f->data = data;
    f->cap = cap;
  }
  f->data[f->len++] = in;
  return true;
}

/*
 * Move instruction-owned arrays from a deep-cloned callee into `body`.
 */
static bool ir_inline_take(ir_func_t *body, ir_inst_t *in) {
  if (!ir_inline_push(body, *in))
    return false;
  in->extra_args = NULL;
  in->extra_args_len = 0;
  in->arg_sizes = NULL;
  in->phi_incoming = NULL;
  in->phi_incoming_len = 0;
  return true;
}

static bool ir_inline_next_label(const ir_func_t *f, int64_t *out) {
  int64_t next = 0;
  for (size_t i = 0; i < f->len; ++i) {
    if (f->data[i].op != IR_LABEL || f->data[i].imm < next)
      continue;
    if (f->data[i].imm == INT64_MAX)
      return false;
    next = f->data[i].imm + 1;
  }
  *out = next;
  return true;
}

static int ir_inline_block_for_label(const ir_cfg_t *cfg, int64_t label) {
  for (size_t b = 0; b < cfg->block_count; ++b)
    if (cfg->block_label[b] == label)
      return (int)b;
  return -1;
}

static int ir_inline_value(const int *vmap, int n, int value) {
  return value < 0 ? value : (!vmap || value >= n ? -1 : vmap[value]);
}

static int ir_inline_local_count(const ir_func_t *f) {
  int max_slot = -1;
  if (!f)
    return 0;
  for (size_t i = 0; i < f->len; ++i) {
    const ir_inst_t *in = &f->data[i];
    if ((in->op == IR_LOAD_LOCAL || in->op == IR_STORE_LOCAL ||
         in->op == IR_ADDR_LOCAL) &&
        in->imm >= 0 && in->imm < INT_MAX && in->imm > max_slot)
      max_slot = (int)in->imm;
  }
  return max_slot + 1;
}

/*
 * Clone a callee with fresh SSA values and labels. PHIs are remapped from a
 * complete value map (including backedges), all RETs converge at a fresh
 * continuation PHI, and nested calls retain deep-copied owned metadata.
 */
static size_t ir_inline_clone_body(ir_func_t *caller, size_t call_idx,
                                     const ir_func_t *callee,
                                     const int *arg_values, int arity,
                                     int call_dst, int *out_ret_dst) {
  if (!caller || !callee || callee->len == 0 || call_idx >= caller->len ||
      arity < 0 || arity > IR_CALL_MAX_ARGS)
    return 0;

  ir_func_t clone = {0}, body = {0};
  ir_cfg_t ccfg = {0}, fcfg = {0};
  int *vmap = NULL, *ret_values = NULL;
  int64_t *labels = NULL, *ret_labels = NULL;
  bool materialized_formal[IR_CALL_MAX_ARGS] = {false};
  int formal_local[IR_CALL_MAX_ARGS];
  int caller_local_count = 0, callee_local_count = 0, local_base = 0;
  int materialized_count = 0;
  int next_value = caller->next_value;
  int64_t next_label = 0, continuation = -1;
  size_t ret_count = 0, ret_at = 0, committed = 0;
  size_t call_block = 0;
  int64_t old_pred_label = -1;
  bool ok = false;

  if (!ir_func_clone(callee, &clone) ||
      !ir_cfg_build_topology(&clone, &fcfg) || fcfg.block_count == 0 ||
      !ir_cfg_build_topology(caller, &ccfg))
    goto done;
  caller_local_count = ir_inline_local_count(caller);
  callee_local_count = ir_inline_local_count(&clone);
  for (int p = 0; p < IR_CALL_MAX_ARGS; ++p)
    formal_local[p] = -1;
  for (size_t i = 0; i < clone.len; ++i) {
    const ir_inst_t *in = &clone.data[i];
    if ((in->op != IR_STORE_LOCAL && in->op != IR_ADDR_LOCAL) ||
        in->imm < 0 || in->imm >= arity)
      continue;
    if (!materialized_formal[in->imm]) {
      materialized_formal[in->imm] = true;
      ++materialized_count;
    }
  }
  int private_count =
      callee_local_count > arity ? callee_local_count - arity : 0;
  if (materialized_count > INT_MAX - private_count ||
      caller_local_count > INT_MAX - (materialized_count + private_count))
    goto done;
  local_base = caller_local_count;
  int next_formal_local = local_base;
  for (int p = 0; p < arity; ++p)
    if (materialized_formal[p])
      formal_local[p] = next_formal_local++;
  call_block = ccfg.inst_block[call_idx];
  old_pred_label = ccfg.block_label[call_block];

  /*
   * Inlining materializes the implicit invocation edge. An entry PHI has no
   * encoded value for that edge, so keep that unusual CFG shape out.
   */
  {
    size_t at = fcfg.block_start[0];
    if (at < fcfg.block_end[0] && clone.data[at].op == IR_LABEL)
      ++at;
    while (at < fcfg.block_end[0] && clone.data[at].op == IR_NOP)
      ++at;
    if (at < fcfg.block_end[0] && clone.data[at].op == IR_PHI)
      goto done;
  }

  /*
   * Do not let the cloned function physically fall through into caller code.
   */
  {
    size_t end = clone.len;
    while (end > 0 && (clone.data[end - 1].op == IR_NOP ||
                       clone.data[end - 1].op == IR_LABEL))
      --end;
    if (end == 0 || (clone.data[end - 1].op != IR_RET &&
                     clone.data[end - 1].op != IR_BR))
      goto done;
  }

  if (!ir_inline_next_label(caller, &next_label) ||
      fcfg.block_count > (size_t)(INT64_MAX - next_label))
    goto done;
  labels = native_malloc_array(fcfg.block_count, sizeof(*labels));
  if (!labels)
    goto done;
  for (size_t b = 0; b < fcfg.block_count; ++b)
    labels[b] = next_label++;
  if (next_label == INT64_MAX)
    goto done;
  continuation = next_label++;

  if (clone.next_value > 0) {
    vmap = native_malloc_array((size_t)clone.next_value, sizeof(*vmap));
    if (!vmap)
      goto done;
    for (int v = 0; v < clone.next_value; ++v)
      vmap[v] = -1;
  }

  /*
   * Allocate every definition up front so PHI backedge values remap even when
   * their defining instruction appears later in linear order.
   */
  for (size_t i = 0; i < clone.len; ++i) {
    ir_inst_t *in = &clone.data[i];
    if (in->dst < 0)
      continue;
    if (!vmap || in->dst >= clone.next_value)
      goto done;
    if (in->op == IR_LOAD_LOCAL && in->imm >= 0 && in->imm < arity &&
        !materialized_formal[in->imm]) {
      int actual = arg_values ? arg_values[in->imm] : -1;
      if (actual < 0 || actual >= caller->next_value)
        goto done;
      vmap[in->dst] = actual;
    } else {
      if (next_value == INT_MAX)
        goto done;
      vmap[in->dst] = next_value++;
    }
  }

  for (size_t i = 0; i < clone.len; ++i)
    if (clone.data[i].op == IR_RET)
      ++ret_count;
  if (call_dst >= 0 && ret_count == 0)
    goto done;
  if (ret_count) {
    ret_labels = native_malloc_array(ret_count, sizeof(*ret_labels));
    if (!ret_labels)
      goto done;
    if (call_dst >= 0) {
      ret_values = native_malloc_array(ret_count, sizeof(*ret_values));
      if (!ret_values)
        goto done;
    }
  }

  for (size_t b = 0; b < fcfg.block_count; ++b) {
    if (!ir_inline_push(&body, (ir_inst_t){.op = IR_LABEL,
                                               .dst = -1,
                                               .a = -1,
                                               .b = -1,
                                               .c = -1,
                                               .d = -1,
                                               .e = -1,
                                               .f = -1,
                                               .imm = labels[b]}))
      goto done;

    if (b == 0) {
      for (int p = 0; p < arity; ++p) {
        if (!materialized_formal[p])
          continue;
        int actual = arg_values ? arg_values[p] : -1;
        if (actual < 0 || actual >= caller->next_value || formal_local[p] < 0)
          goto done;
        if (!ir_inline_push(
                &body, (ir_inst_t){.op = IR_STORE_LOCAL,
                                     .dst = -1,
                                     .a = actual,
                                     .b = -1,
                                     .c = -1,
                                     .d = -1,
                                     .e = -1,
                                     .f = -1,
                                     .imm = formal_local[p],
                                     .effects = IR_EFFECT_WRITE_LOCAL}))
          goto done;
      }
    }

    for (size_t i = fcfg.block_start[b]; i < fcfg.block_end[b]; ++i) {
      ir_inst_t *in = &clone.data[i];
      if (in->op == IR_NOP || in->op == IR_LABEL ||
          (in->op == IR_LOAD_LOCAL && in->imm >= 0 && in->imm < arity &&
           !materialized_formal[in->imm]))
        continue;

      if (in->op == IR_RET) {
        ret_labels[ret_at] = labels[b];
        if (call_dst >= 0) {
          int value = ir_inline_value(vmap, clone.next_value, in->a);
          if (value < 0 || next_value == INT_MAX)
            goto done;
          ret_values[ret_at] = next_value;
          if (!ir_inline_push(&body, (ir_inst_t){.op = IR_COPY,
                                                     .dst = next_value++,
                                                     .a = value,
                                                     .b = -1,
                                                     .c = -1,
                                                     .d = -1,
                                                     .e = -1,
                                                     .f = -1}))
            goto done;
        }
        ++ret_at;
        if (!ir_inline_push(&body, (ir_inst_t){.op = IR_BR,
                                                   .dst = -1,
                                                   .a = -1,
                                                   .b = -1,
                                                   .c = -1,
                                                   .d = -1,
                                                   .e = -1,
                                                   .f = -1,
                                                   .imm = continuation}))
          goto done;
        continue;
      }

      if (in->op == IR_BR || in->op == IR_BR_IF) {
        int target = ir_inline_block_for_label(&fcfg, in->imm);
        if (target < 0)
          goto done;
        in->imm = labels[target];
        if (in->op == IR_BR_IF &&
            (in->a = ir_inline_value(vmap, clone.next_value, in->a)) < 0)
          goto done;
      } else if (in->op == IR_PHI) {
        in->dst = ir_inline_value(vmap, clone.next_value, in->dst);
        if (in->dst < 0)
          goto done;
        for (size_t p = 0; p < in->phi_incoming_len; ++p) {
          int pred = ir_inline_block_for_label(
              &fcfg, in->phi_incoming[p].predecessor_label);
          int value = ir_inline_value(vmap, clone.next_value,
                                        in->phi_incoming[p].value);
          if (pred < 0 || value < 0)
            goto done;
          in->phi_incoming[p].predecessor_label = labels[pred];
          in->phi_incoming[p].value = value;
        }
      } else {
        if ((in->op == IR_LOAD_LOCAL || in->op == IR_STORE_LOCAL ||
             in->op == IR_ADDR_LOCAL) &&
            in->imm >= 0) {
          if (in->imm < arity) {
            if (!materialized_formal[in->imm] || formal_local[in->imm] < 0)
              goto done;
            in->imm = formal_local[in->imm];
          } else {
            int64_t offset = in->imm - arity;
            int64_t mapped = (int64_t)local_base + materialized_count + offset;
            if (mapped < 0 || mapped >= INT_MAX)
              goto done;
            in->imm = mapped;
          }
        }
        if (in->dst >= 0 &&
            (in->dst = ir_inline_value(vmap, clone.next_value, in->dst)) < 0)
          goto done;
        int *ops[] = {&in->a, &in->b, &in->c, &in->d, &in->e, &in->f};
        for (size_t p = 0; p < sizeof(ops) / sizeof(ops[0]); ++p)
          if (*ops[p] >= 0 && (*ops[p] = ir_inline_value(
                                   vmap, clone.next_value, *ops[p])) < 0)
            goto done;
        for (size_t p = 0; p < in->extra_args_len; ++p)
          if ((in->extra_args[p] = ir_inline_value(vmap, clone.next_value,
                                                     in->extra_args[p])) < 0)
            goto done;
      }

      if (!ir_inline_take(&body, in))
        goto done;
    }
  }

  if (!ir_inline_push(&body, (ir_inst_t){.op = IR_LABEL,
                                             .dst = -1,
                                             .a = -1,
                                             .b = -1,
                                             .c = -1,
                                             .d = -1,
                                             .e = -1,
                                             .f = -1,
                                             .imm = continuation}))
    goto done;
  if (call_dst >= 0) {
    ir_phi_incoming_t *incoming =
        native_malloc_array(ret_count, sizeof(*incoming));
    if (!incoming)
      goto done;
    for (size_t r = 0; r < ret_count; ++r)
      incoming[r] = (ir_phi_incoming_t){ret_labels[r], ret_values[r]};
    if (!ir_inline_push(&body,
                          (ir_inst_t){.op = IR_PHI,
                                        .dst = call_dst,
                                        .a = -1,
                                        .b = -1,
                                        .c = -1,
                                        .d = -1,
                                        .e = -1,
                                        .f = -1,
                                        .phi_incoming = incoming,
                                        .phi_incoming_len = ret_count})) {
      free(incoming);
      goto done;
    }
  }

  if (body.len == 0 || body.len > SIZE_MAX - (caller->len - 1))
    goto done;
  size_t new_len = caller->len - 1 + body.len;
  if (new_len > caller->cap) {
    ir_inst_t *data = native_realloc_array(caller->data, new_len, sizeof(*data));
    if (!data)
      goto done;
    caller->data = data;
    caller->cap = new_len;
  }
  if (clone.owned_symbols_len > SIZE_MAX - caller->owned_symbols_len)
    goto done;
  size_t owned_need = caller->owned_symbols_len + clone.owned_symbols_len;
  if (owned_need > caller->owned_symbols_cap) {
    char **owned =
        native_realloc_array(caller->owned_symbols, owned_need, sizeof(*owned));
    if (!owned)
      goto done;
    caller->owned_symbols = owned;
    caller->owned_symbols_cap = owned_need;
  }

  ir_inst_discard(&caller->data[call_idx]);
  size_t tail = caller->len - call_idx - 1;
  memmove(&caller->data[call_idx + body.len], &caller->data[call_idx + 1],
          tail * sizeof(*caller->data));
  memcpy(&caller->data[call_idx], body.data, body.len * sizeof(*caller->data));
  caller->len = new_len;
  caller->next_value = next_value;
  for (size_t i = 0; i < clone.owned_symbols_len; ++i)
    caller->owned_symbols[caller->owned_symbols_len++] = clone.owned_symbols[i];

  /*
   * The original post-call tail is now in the continuation block. Update PHI
   * edges in each old successor to name that block instead of the split one.
   */
  size_t delta = body.len - 1;
  for (size_t e = ccfg.succ_offsets[call_block];
       e < ccfg.succ_offsets[call_block + 1]; ++e) {
    size_t at = ccfg.block_start[ccfg.succ_blocks[e]];
    if (at > call_idx)
      at += delta;
    if (at < caller->len && caller->data[at].op == IR_LABEL)
      ++at;
    while (at < caller->len && (caller->data[at].op == IR_NOP ||
                                caller->data[at].op == IR_PHI)) {
      if (caller->data[at].op == IR_PHI)
        for (size_t p = 0; p < caller->data[at].phi_incoming_len; ++p)
          if (caller->data[at].phi_incoming[p].predecessor_label ==
              old_pred_label)
            caller->data[at].phi_incoming[p].predecessor_label = continuation;
      ++at;
    }
  }

  committed = body.len;
  free(body.data);
  body.data = NULL;
  body.len = body.cap = 0;
  free(clone.owned_symbols);
  clone.owned_symbols = NULL;
  clone.owned_symbols_len = clone.owned_symbols_cap = 0;
  if (out_ret_dst)
    *out_ret_dst = call_dst;
  ok = true;

done:
  ir_func_free(&body);
  ir_func_free(&clone);
  ir_cfg_free(&ccfg);
  ir_cfg_free(&fcfg);
  free(vmap);
  free(labels);
  free(ret_values);
  free(ret_labels);
  return ok ? committed : 0;
}

/*
 * General inliner: inline profitable calls using the above machinery.
 */
bool ir_inline_general(ir_func_t *f) {
  if (!f || ir_inline_callee_count == 0)
    return true;

  ir_inline_expansion_t *expansions = NULL;
  size_t expansion_capacity = 0;
  ir_inline_chain_t chain = {0};
  if (f->len) {
    expansions = native_malloc_array(f->len, sizeof(*expansions));
    if (!expansions)
      return false;
    for (size_t i = 0; i < f->len; ++i)
      expansions[i] = SIZE_MAX;
    expansion_capacity = f->len;
  }

  /*
   * Every acyclic call chain can need one rescan per registered callee.
   */
  size_t max_rounds = ir_inline_callee_count + 1u;
  /*
   * Cumulative growth budget: repeated splices must not expand a body without
   * bound. Cap total inserted instructions at ~4x the original size (plus
   * slack); exceeding it ends the pass — remaining calls stay as real calls,
   * which is always semantically safe.
   */
  const size_t initial_len = f->len;
  const size_t splice_budget = initial_len * 16u + 2048u;
  size_t spliced_total = 0;
  for (size_t iter = 0; iter < max_rounds; ++iter) {
    if (trace_enabled("TRACE_LOWER"))
      fprintf(stderr, "[inline_general] round %zu len=%zu\n", iter, f->len);
    bool changed = false;
    for (size_t i = 0; i < f->len; ++i) {
      ir_inst_t *call = &f->data[i];
      if (call->op != IR_CALL || !call->symbol)
        continue;

      const ir_inline_callee_t *entry =
          ir_find_inline_callee_entry(call->symbol);
      const ir_func_t *callee = entry ? entry->func : NULL;
      if (!callee) {
        ir_inline_trace(f, i, call->symbol, "reject",
                          "no registered monomorphic IR callee body");
        continue;
      }
      const ir_inline_expansion_t expansion = expansions[i];
      if (!ir_should_inline_general(f, call, callee, i, &chain, expansion,
                                      entry->name))
        continue;
      int args[IR_CALL_MAX_ARGS];
      int arity = 0;
      if (!ir_call_args(call, f->next_value, args, IR_CALL_MAX_ARGS, &arity,
                          NULL, 0))
        continue;

      /*
       * A cloned body has at most one replacement label and two replacement
       * instructions per callee instruction, plus six materialized formals
       * and its continuation. Reserve context storage before mutating `f`.
       */
      ir_inline_expansion_t child = SIZE_MAX;
      if (!ir_inline_chain_push(&chain, expansion, entry->name, &child)) {
        free(expansions);
        free(chain.data);
        return false;
      }
      if (callee->len > (SIZE_MAX - 8u) / 2u ||
          f->len - 1 > SIZE_MAX - (callee->len * 2u + 8u) ||
          !ir_inline_expansion_reserve(&expansions, &expansion_capacity,
                                         f->len - 1 + callee->len * 2u + 8u)) {
        free(expansions);
        free(chain.data);
        return false;
      }

      const size_t old_len = f->len;
      const int call_dst = call->dst;
      const char *symbol = call->symbol;
      int ret_dst = -1;
      size_t inserted =
          ir_inline_clone_body(f, i, callee, args, arity, call_dst, &ret_dst);
      if (inserted > 0) {
        ir_inline_expansion_splice(expansions, old_len, i, inserted, child);
        changed = true;
        bool is_tiny_leaf =
            (callee->len <= 24 && !ir_func_has_control_flow(callee));
        if (!is_tiny_leaf)
          spliced_total += inserted;
        if (spliced_total > splice_budget) {
          /*
           * Budget exhausted: keep the remaining calls as calls.  The body
           * is still valid IR; later cleanup passes see the same function.
           */
          if (trace_enabled("TRACE_LOWER"))
            fprintf(stderr, "[inline_general] budget %zu exceeded, stop\n",
                    splice_budget);
          break;
        }
        i += inserted - 1;
      } else {
        ir_inline_trace(f, i, symbol, "reject",
                          "callee clone/CFG splice legality check failed");
      }
    }
    if (!changed)
      break;
  }
  free(expansions);
  free(chain.data);
  return true;
}

/*
 * Loop unrolling is implemented here with the other advanced IR transforms;
 * the pass keeps its local CFG and profile helpers next to its implementation.
 */
bool ir_loop_unroll(ir_func_t *f) {
  /*
   * Full unroll for tiny counted loops with a provably canonical shape:
   * - the compared value is a local slot stored exactly twice in the
   *   function: a constant-zero init before the guard and an add-one
   *   store inside the body;
   * - the guard is `load(slot) < const trip` with trip >= 2;
   * - the body is pure, lies entirely after the guard, and ends in a
   *   latch BR back to this loop's own header;
   * - the exit is an explicit BR whose target exists and is not part of
   *   the loop.
   * With init == 0 proven and trip >= 2, the entry guard is necessarily
   * taken, so replacing the backedge with straight-line copies preserves
   * the executed iteration count exactly.
   *
   * Partial unrolling was removed: its clone insertion wrote directly
   * into the live function tail without shifting it (clobbering the
   * latch and exit blocks), and its trip math silently assumed an entry
   * IV of zero without proof.
   */
  if (!f || f->len < 8)
    return true;
  /*
   * The current cloning algorithm does not rewrite predecessor labels or
   * incoming values. A function containing PHIs therefore needs a dedicated
   * CFG-edge clone, not linear instruction duplication.
   */
  for (size_t i = 0; i < f->len; ++i)
    if (f->data[i].op == IR_PHI)
      return true;

  for (size_t bi = 0; bi < f->len; ++bi) {
    if (f->data[bi].op != IR_BR_IF)
      continue;
    int cond = f->data[bi].a;
    int64_t body_lab = f->data[bi].imm;
    if (cond < 0)
      continue;
    /*
     * Find icmp.lt producing cond with const RHS trip.
     */
    int64_t trip = -1;
    int iv = -1;
    for (size_t j = 0; j < bi; ++j) {
      const ir_inst_t *c = &f->data[j];
      if (c->op == IR_CMP_I64 && c->dst == cond && c->cmp == IR_CMP_LT) {
        iv = c->a;
        for (size_t k = 0; k < j; ++k)
          if (f->data[k].op == IR_CONST_I64 && f->data[k].dst == c->b) {
            trip = f->data[k].imm;
            break;
          }
        break;
      }
    }
    uint64_t loop_heat = native_profile_loop_hot(bi);
    if (trip < 2 || iv < 0 || trip > 64)
      continue;

    /*
     * Body label region. The body must lie entirely after the guard so
     * clone insertion can never reorder the guard itself.
     */
    size_t body_start = 0, body_end = 0;
    bool have = false;
    for (size_t j = bi + 1; j < f->len; ++j) {
      if (f->data[j].op == IR_LABEL && f->data[j].imm == body_lab) {
        body_start = j + 1;
        for (size_t k = body_start; k < f->len; ++k) {
          if (f->data[k].op == IR_BR || f->data[k].op == IR_BR_IF ||
              f->data[k].op == IR_LABEL || f->data[k].op == IR_RET) {
            body_end = k;
            size_t body_limit = loop_heat >= 100 ? 128 : 96;
            have = (body_end - body_start) <= body_limit;
            break;
          }
        }
        break;
      }
    }
    if (!have)
      continue;
    /*
     * Latch must branch back to this loop's own header (the label that
     * directly precedes the guard).
     */
    int64_t header_lab = -1;
    for (size_t j = bi; j-- > 0;) {
      if (f->data[j].op == IR_NOP)
        continue;
      if (f->data[j].op == IR_LABEL) {
        header_lab = f->data[j].imm;
        break;
      }
      break;
    }
    if (header_lab < 0)
      continue;
    if (f->data[body_end].op != IR_BR || f->data[body_end].imm != header_lab)
      continue;
    bool pure = true;
    for (size_t k = body_start; k < body_end; ++k) {
      ir_op_t op = f->data[k].op;
      /*
       * Local loads/stores are safe across sequential copies: each copy keeps
       * the same local slot while the value map remaps its SSA operands.
       * Address-taken memory still needs alias-aware rematerialization.
       */
      if (op == IR_CALL || op == IR_PHI || op == IR_BR ||
          op == IR_BR_IF || op == IR_LABEL || op == IR_RET ||
          op == IR_ADDR_LOCAL || op == IR_ALLOCA) {
        pure = false;
        break;
      }
    }
    if (!pure)
      continue;

    /*
     * Prove the induction shape: the compared value must be a local slot
     * stored exactly twice in the whole function — a constant-zero init
     * before the guard and an add-one store inside this body. Without
     * this proof the unrolled copy count can diverge from the original
     * trip count (loops entered with iv > 0 or IVs stepped by other
     * amounts).
     */
    int64_t iv_slot = -1;
    {
      const ir_inst_t *iv_def = NULL;
      for (size_t j = 0; j < f->len; ++j)
        if (f->data[j].dst == iv) {
          iv_def = &f->data[j];
          break;
        }
      if (!iv_def || iv_def->op != IR_LOAD_LOCAL)
        continue;
      iv_slot = iv_def->imm;

/*
 * Trace a value through COPY chains to its producing instruction.
 */
#define UNROLL_TRACE_TO(v, out)                                                \
  do {                                                                         \
    int _v = (v);                                                              \
    (out) = NULL;                                                              \
    for (int _depth = 0; _depth < 8 && _v >= 0; ++_depth) {                    \
      const ir_inst_t *_def = NULL;                                          \
      for (size_t _j = 0; _j < f->len; ++_j)                                   \
        if (f->data[_j].dst == _v) {                                           \
          _def = &f->data[_j];                                                 \
          break;                                                               \
        }                                                                      \
      if (!_def)                                                               \
        break;                                                                 \
      if (_def->op == IR_COPY) {                                             \
        _v = _def->a;                                                          \
        continue;                                                              \
      }                                                                        \
      (out) = _def;                                                            \
      break;                                                                   \
    }                                                                          \
  } while (0)

      const ir_inst_t *init_def = NULL, *step_def = NULL;
      size_t init_at = 0;
      bool other_store = false;
      for (size_t j = 0; j < f->len; ++j) {
        const ir_inst_t *in = &f->data[j];
        if (in->op != IR_STORE_LOCAL || in->imm != iv_slot)
          continue;
        if (j > bi && j < body_start) {
          /*
           * Store between guard and body label: not a shape we prove.
           */
          other_store = true;
          break;
        }
        if (j >= body_start && j < body_end) {
          if (step_def) {
            other_store = true;
            break;
          }
          UNROLL_TRACE_TO(in->a, step_def);
          continue;
        }
        if (init_def) {
          other_store = true;
          break;
        }
        UNROLL_TRACE_TO(in->a, init_def);
        init_at = j;
      }
      if (other_store || !init_def || !step_def ||
          init_def->op != IR_CONST_I64 || init_def->imm != 0 ||
          init_at > bi || step_def->op != IR_ADD_I64)
        continue;
      const ir_inst_t *step_lhs = NULL, *step_rhs = NULL;
      for (size_t j = 0; j < f->len && !step_lhs; ++j)
        if (f->data[j].dst == step_def->a)
          step_lhs = &f->data[j];
      for (size_t j = 0; j < f->len && !step_rhs; ++j)
        if (f->data[j].dst == step_def->b)
          step_rhs = &f->data[j];
      bool reloads_iv = step_lhs && step_lhs->op == IR_LOAD_LOCAL &&
                        step_lhs->imm == iv_slot;
      const ir_inst_t *one = reloads_iv ? step_rhs : step_lhs;
      if (!reloads_iv || !one || one->op != IR_CONST_I64 || one->imm != 1)
        continue;
#undef UNROLL_TRACE_TO
    }

    size_t body_len = body_end - body_start;
    /*
     * Keep diagnostic and production compilation bounded.  Large unroll
     * expansions amplify SSA remapping and CFG edge risk without a measured
     * benefit; leave those loops in their canonical form.
     */
    if (body_len == 0 || trip > 64 || body_len > SIZE_MAX / (size_t)trip ||
        body_len * (size_t)trip > 4096)
      continue;
    {
      /*
       * Full unroll. The exit target must be an explicit BR after the
       * guard whose label exists and lies outside the loop.
       */
      size_t extra = (size_t)(trip - 1) * (body_end - body_start);
      if (extra == 0)
        continue;
      if (f->len + extra > f->cap) {
        size_t nc = f->cap ? f->cap * 2 : 64;
        while (nc < f->len + extra)
          nc *= 2;
        ir_inst_t *nd = native_realloc_array(f->data, nc, sizeof(*nd));
        if (!nd)
          return false;
        f->data = nd;
        f->cap = nc;
      }
      size_t insert_at = body_end;
      memmove(&f->data[insert_at + extra], &f->data[insert_at],
              (f->len - insert_at) * sizeof(ir_inst_t));
      f->len += extra;
      for (int t = 1; t < (int)trip; ++t) {
        size_t base = insert_at + (size_t)(t - 1) * (body_end - body_start);
        int *vmap = NULL;
        size_t vmap_n =
            (size_t)(f->next_value + (int)(body_end - body_start) + 8);
        if (vmap_n < 8)
          vmap_n = 8;
        vmap = native_malloc_array(vmap_n, sizeof(int));
        if (!vmap)
          return false;
        for (size_t m = 0; m < vmap_n; ++m)
          vmap[m] = -1;
        for (size_t k = 0; k < (size_t)(body_end - body_start); ++k) {
          ir_inst_t in = f->data[body_start + k];
          int old_dst = in.dst;
          if (in.dst >= 0) {
            int nd = f->next_value++;
            if ((size_t)old_dst >= vmap_n) {
              size_t nn = (size_t)old_dst + 8;
              int *nv = native_realloc_array(vmap, nn, sizeof(int));
              if (!nv) {
                free(vmap);
                return false;
              }
              for (size_t m = vmap_n; m < nn; ++m)
                nv[m] = -1;
              vmap = nv;
              vmap_n = nn;
            }
            vmap[old_dst] = nd;
            in.dst = nd;
          }
          if (in.a >= 0 && (size_t)in.a < vmap_n && vmap[in.a] >= 0)
            in.a = vmap[in.a];
          if (in.b >= 0 && (size_t)in.b < vmap_n && vmap[in.b] >= 0)
            in.b = vmap[in.b];
          if (in.c >= 0 && (size_t)in.c < vmap_n && vmap[in.c] >= 0)
            in.c = vmap[in.c];
          if (in.d >= 0 && (size_t)in.d < vmap_n && vmap[in.d] >= 0)
            in.d = vmap[in.d];
          f->data[base + k] = in;
        }
        free(vmap);
      }
      /*
       * After unrolling copies, force exit. The exit must be an explicit
       * BR immediately reachable from the guard whose target exists and
       * lies outside this loop; a LABEL fallback could pick the body
       * label itself and leave an infinite loop behind.
       */
      int64_t exit_lab = -1;
      for (size_t j = bi + 1; j < f->len; ++j) {
        if (f->data[j].op == IR_NOP)
          continue;
        if (f->data[j].op == IR_BR && f->data[j].imm != body_lab &&
            f->data[j].imm != header_lab)
          exit_lab = f->data[j].imm;
        break;
      }
      if (exit_lab >= 0) {
        bool exit_exists = false;
        for (size_t j = 0; j < f->len; ++j)
          if (f->data[j].op == IR_LABEL && f->data[j].imm == exit_lab) {
            exit_exists = true;
            break;
          }
        if (!exit_exists)
          exit_lab = -1;
      }
      if (exit_lab >= 0) {
        size_t latch = body_end + extra;
        if (latch < f->len && f->data[latch].op == IR_BR)
          f->data[latch].imm = exit_lab;
      }
      return true;
    }
  }
  return true;
}

bool ir_algebraic_combine(ir_func_t *f) {
  if (!f || f->next_value <= 0)
    return true;
  bool *known = calloc((size_t)f->next_value, sizeof(bool));
  int64_t *value = calloc((size_t)f->next_value, sizeof(int64_t));
  if (!known || !value) {
    free(known);
    free(value);
    return false;
  }
  for (size_t i = 0; i < f->len; ++i) {
    ir_inst_t *in = &f->data[i];
    if (in->op == IR_CONST_I64 && in->dst >= 0 &&
        (size_t)in->dst < (size_t)f->next_value) {
      known[in->dst] = true;
      value[in->dst] = in->imm;
    }
    /*
     * (x + c1) + c2 → x + (c1+c2)
     */
    if (in->op == IR_ADD_I64 && in->a >= 0 && in->b >= 0 && known[in->b]) {
      for (size_t j = 0; j < i; ++j) {
        ir_inst_t *p = &f->data[j];
        if (p->op == IR_ADD_I64 && p->dst == in->a && p->b >= 0 &&
            known[p->b] && p->a >= 0) {
          int64_t sum = value[p->b] + value[in->b];
          int cdst = f->next_value++;
          if (f->len + 1 > f->cap) {
            size_t nc = f->cap ? f->cap * 2 : 64;
            ir_inst_t *nd = native_realloc_array(f->data, nc, sizeof(*nd));
            if (!nd) {
              free(known);
              free(value);
              return false;
            }
            f->data = nd;
            f->cap = nc;
            in = &f->data[i];
            p = &f->data[j];
          }
          memmove(&f->data[i + 1], &f->data[i],
                  (f->len - i) * sizeof(ir_inst_t));
          f->len++;
          f->data[i] = (ir_inst_t){
              .op = IR_CONST_I64,
              .dst = cdst,
              .imm = sum,
              .range = {
                  .has_min = true, .has_max = true, .min = sum, .max = sum}};
          f->data[i + 1] = (ir_inst_t){
              .op = IR_ADD_I64, .dst = in->dst, .a = p->a, .b = cdst};
          bool *new_known =
              native_realloc_array(known, (size_t)f->next_value, sizeof(bool));
          int64_t *new_value =
              native_realloc_array(value, (size_t)f->next_value, sizeof(int64_t));
          if (!new_known || !new_value) {
            free(new_known ? new_known : known);
            free(new_value ? new_value : value);
            return false;
          }
          known = new_known;
          value = new_value;
          known[cdst] = true;
          value[cdst] = sum;
          i++;
          break;
        }
      }
    }
    /*
     * (x & m1) & m2 → x & (m1&m2)
     */
    if (in->op == IR_AND_I64 && in->a >= 0 && in->b >= 0 && known[in->b]) {
      for (size_t j = 0; j < i; ++j) {
        ir_inst_t *p = &f->data[j];
        if (p->op == IR_AND_I64 && p->dst == in->a && p->b >= 0 &&
            known[p->b] && p->a >= 0) {
          int64_t m = value[p->b] & value[in->b];
          int cdst = f->next_value++;
          if (f->len + 1 > f->cap) {
            size_t nc = f->cap ? f->cap * 2 : 64;
            ir_inst_t *nd = native_realloc_array(f->data, nc, sizeof(*nd));
            if (!nd) {
              free(known);
              free(value);
              return false;
            }
            f->data = nd;
            f->cap = nc;
            in = &f->data[i];
            p = &f->data[j];
          }
          memmove(&f->data[i + 1], &f->data[i],
                  (f->len - i) * sizeof(ir_inst_t));
          f->len++;
          f->data[i] = (ir_inst_t){
              .op = IR_CONST_I64,
              .dst = cdst,
              .imm = m,
              .range = {.has_min = true, .has_max = true, .min = m, .max = m}};
          f->data[i + 1] = (ir_inst_t){
              .op = IR_AND_I64, .dst = in->dst, .a = p->a, .b = cdst};
          bool *new_known =
              native_realloc_array(known, (size_t)f->next_value, sizeof(bool));
          int64_t *new_value =
              native_realloc_array(value, (size_t)f->next_value, sizeof(int64_t));
          if (!new_known || !new_value) {
            free(new_known ? new_known : known);
            free(new_value ? new_value : value);
            return false;
          }
          known = new_known;
          value = new_value;
          known[cdst] = true;
          value[cdst] = m;
          i++;
          break;
        }
      }
    }
  }
  free(known);
  free(value);
  return true;
}

bool ir_double_neg(ir_func_t *f) {
  if (!f)
    return true;
  /*
   * ~(~x) / -(-x) via xor -1 twice or sub 0 patterns: x ^ -1 twice → copy x
   */
  for (size_t i = 0; i < f->len; ++i) {
    ir_inst_t *in = &f->data[i];
    if (in->op != IR_XOR_I64 || in->a < 0 || in->b < 0)
      continue;
    /*
     * find if b is const -1 and a is also xor with -1
     */
    bool b_neg1 = false;
    for (size_t j = 0; j < i; ++j)
      if (f->data[j].op == IR_CONST_I64 && f->data[j].dst == in->b &&
          f->data[j].imm == -1)
        b_neg1 = true;
    if (!b_neg1)
      continue;
    for (size_t j = 0; j < i; ++j) {
      ir_inst_t *p = &f->data[j];
      if (p->op == IR_XOR_I64 && p->dst == in->a && p->a >= 0 && p->b >= 0) {
        bool pb = false;
        for (size_t k = 0; k < j; ++k)
          if (f->data[k].op == IR_CONST_I64 && f->data[k].dst == p->b &&
              f->data[k].imm == -1)
            pb = true;
        if (pb) {
          *in = (ir_inst_t){
              .op = IR_COPY, .dst = in->dst, .a = p->a, .b = -1};
          break;
        }
      }
    }
  }
  /*
   * sub 0, x → neg; sub 0, (sub 0, x) → copy x
   */
  for (size_t i = 0; i < f->len; ++i) {
    ir_inst_t *in = &f->data[i];
    if (in->op != IR_SUB_I64 || in->a < 0 || in->b < 0)
      continue;
    bool a0 = false;
    for (size_t j = 0; j < i; ++j)
      if (f->data[j].op == IR_CONST_I64 && f->data[j].dst == in->a &&
          f->data[j].imm == 0)
        a0 = true;
    if (!a0)
      continue;
    for (size_t j = 0; j < i; ++j) {
      ir_inst_t *p = &f->data[j];
      if (p->op == IR_SUB_I64 && p->dst == in->b && p->a >= 0 && p->b >= 0) {
        bool pa0 = false;
        for (size_t k = 0; k < j; ++k)
          if (f->data[k].op == IR_CONST_I64 && f->data[k].dst == p->a &&
              f->data[k].imm == 0)
            pa0 = true;
        if (pa0) {
          *in = (ir_inst_t){
              .op = IR_COPY, .dst = in->dst, .a = p->b, .b = -1};
          break;
        }
      }
    }
  }
  return true;
}

bool ir_reassoc_add(ir_func_t *f) {
  /*
   * (a + b) + c with c const, b const already handled in algebraic; here
   * reassoc (a + k1) + (b + k2) is out of scope. Reassoc a + (b + k) →
   * (a + b) + k when k const for better fold.
   */
  if (!f || f->next_value <= 0)
    return true;
  bool *known = calloc((size_t)f->next_value, sizeof(bool));
  int64_t *value = calloc((size_t)f->next_value, sizeof(int64_t));
  int *def_idx = malloc((size_t)f->next_value * sizeof(*def_idx));
  if (!known || !value || !def_idx) {
    free(known);
    free(value);
    free(def_idx);
    return false;
  }
  memset(def_idx, -1, (size_t)f->next_value * sizeof(*def_idx));

  for (size_t i = 0; i < f->len; ++i) {
    ir_inst_t *in = &f->data[i];
    if (in->dst >= 0 && (size_t)in->dst < (size_t)f->next_value)
      def_idx[in->dst] = (int)i;
    if (in->op == IR_CONST_I64 && in->dst >= 0 &&
        (size_t)in->dst < (size_t)f->next_value) {
      known[in->dst] = true;
      value[in->dst] = in->imm;
    }
    if (in->op != IR_ADD_I64 || in->a < 0 || in->b < 0)
      continue;
    /*
     * a + (b + k) where right is add with const
     */
    int j = (in->b < f->next_value) ? def_idx[in->b] : -1;
    if (j >= 0 && (size_t)j < i) {
      ir_inst_t *r = &f->data[j];
      if (r->op == IR_ADD_I64 && r->dst == in->b && r->a >= 0 && r->b >= 0 &&
          known[r->b]) {
        int tdst = f->next_value++;
        if (f->len + 1 > f->cap) {
          size_t nc = f->cap ? f->cap * 2 : 64;
          ir_inst_t *nd = native_realloc_array(f->data, nc, sizeof(*nd));
          if (!nd) {
            free(known);
            free(value);
            free(def_idx);
            return false;
          }
          f->data = nd;
          f->cap = nc;
          in = &f->data[i];
          r = &f->data[j];
        }
        memmove(&f->data[i + 1], &f->data[i],
                (f->len - i) * sizeof(ir_inst_t));
        f->len++;
        int adst = in->dst;
        int aa = in->a;
        f->data[i] =
            (ir_inst_t){.op = IR_ADD_I64, .dst = tdst, .a = aa, .b = r->a};
        f->data[i + 1] = (ir_inst_t){
            .op = IR_ADD_I64, .dst = adst, .a = tdst, .b = r->b};
        i++;
      }
    }
  }
  free(known);
  free(value);
  free(def_idx);
  return true;
}

bool ir_rewrite_fuel(ir_func_t *f) {
  /*
   * Run the local rewrite group to a structural fixed point.  Instruction
   * count is not a sufficient progress test: reassociation and algebraic
   * canonicalization can change operands/opcodes without changing f->len,
   * while two individually-correct rules can also oscillate between equal-
   * sized forms.  Fingerprints let us stop on both no-progress and cycles.
   *
   * The bounded history remains a hard safety/resource limit for malformed
   * or unexpectedly adversarial IR, but normal termination is driven by
   * useful structural progress rather than a fixed number of blind repeats.
   */
  if (!f)
    return true;
  enum { IR_REWRITE_HISTORY = 16 };
  uint64_t seen[IR_REWRITE_HISTORY] = {0};
  size_t seen_len = 0;
  seen[seen_len++] = ir_debug_fingerprint(f);

  for (;;) {
    if (!ir_apply_rules(f) || !ir_double_neg(f) ||
        !ir_algebraic_combine(f) || !ir_reassoc_add(f))
      return false;

    uint64_t after = ir_debug_fingerprint(f);
    if (after == seen[seen_len - 1])
      break;

    bool cycle = false;
    for (size_t i = 0; i < seen_len; ++i) {
      if (seen[i] == after) {
        cycle = true;
        break;
      }
    }
    if (cycle)
      break;
    if (seen_len == IR_REWRITE_HISTORY)
      break;
    seen[seen_len++] = after;
  }
  return true;
}

static bool ir_tbuf_const_before(const ir_func_t *f, int value,
                                   size_t before, int64_t *out) {
  if (!f || value < 0 || !out)
    return false;
  for (size_t i = 0; i < before && i < f->len; ++i) {
    const ir_inst_t *in = &f->data[i];
    if (in->dst == value) {
      if (in->op == IR_CONST_I64) {
        *out = in->imm;
        return true;
      }
      if (in->op == IR_COPY)
        return ir_tbuf_const_before(f, in->a, i, out);
      if (in->op == IR_MUL_I64) {
        int64_t ca = 0, cb = 0;
        if (ir_tbuf_const_before(f, in->a, i, &ca) &&
            ir_tbuf_const_before(f, in->b, i, &cb)) {
          *out = ca * cb;
          return true;
        }
      }
      if (in->op == IR_ADD_I64) {
        int64_t ca = 0, cb = 0;
        if (ir_tbuf_const_before(f, in->a, i, &ca) &&
            ir_tbuf_const_before(f, in->b, i, &cb)) {
          *out = ca + cb;
          return true;
        }
      }
    }
  }
  return false;
}

static bool ir_tbuf_uses_exact(const ir_use_def_t *uses, int value,
                                 size_t first, size_t second, bool two) {
  if (!uses || value < 0 || (size_t)value >= uses->value_count)
    return false;
  size_t begin = uses->offsets[value];
  size_t end = uses->offsets[value + 1];
  if (end - begin != (two ? 2u : 1u))
    return false;
  bool have_first = false, have_second = !two;
  for (size_t i = begin; i < end; ++i) {
    if (uses->users[i] == first)
      have_first = true;
    else if (two && uses->users[i] == second)
      have_second = true;
    else
      return false;
  }
  return have_first && have_second;
}

static bool ir_tbuf_linear_between(const ir_func_t *f, size_t begin,
                                     size_t end) {
  if (!f || begin > end || end > f->len)
    return false;
  for (size_t i = begin; i < end; ++i) {
    ir_op_t op = f->data[i].op;
    if (op == IR_CALL || op == IR_LABEL || op == IR_BR ||
        op == IR_BR_IF || op == IR_PHI || op == IR_RET)
      return false;
  }
  return true;
}
/*
 * Scalarize a non-escaping zero-length tbuf append chain followed only by a
 * length query.  Every intermediate pointer must be consumed exactly once by
 * the next append (and the final pointer exactly once by len), so removing the
 * private allocation/mutations cannot change observable state.  Values passed
 * to append remain evaluated normally; only the dead managed-buffer traffic is
 * removed.
 */
bool ir_tbuf_scalar_len(ir_func_t *f) {
  if (!f || f->len == 0)
    return true;
  ir_use_def_t uses = {0};
  if (!ir_build_use_def(f, &uses))
    return false;

  for (size_t ni = 0; ni < f->len; ++ni) {
    ir_inst_t *alloc = &f->data[ni];
    if (alloc->op != IR_CALL || !alloc->symbol ||
        strcmp(alloc->symbol, "rt_tbuf_new_raw") != 0 || alloc->dst < 0)
      continue;
    int64_t count = 0, elem_size = 0;
    if (alloc->a < 0 || alloc->b < 0 ||
        !ir_tbuf_const_before(f, alloc->a, ni, &count) ||
        !ir_tbuf_const_before(f, alloc->b, ni, &elem_size) || count != 0 ||
        elem_size <= 0)
      continue;

    /*
     * new(0, width) followed only by len is exactly zero even when the
     * allocation itself fails (rt_tbuf_len_raw(0) == 0).  Unlike an
     * append-chain fold, this therefore preserves the runtime's null/OOM
     * behavior while eliminating both the dead allocation and helper call.
     */
    if (count == 0 && (size_t)alloc->dst < uses.value_count) {
      size_t begin = uses.offsets[alloc->dst];
      size_t end = uses.offsets[alloc->dst + 1];
      if (end - begin == 1u) {
        size_t user_idx = uses.users[begin];
        if (user_idx < f->len) {
          ir_inst_t *user = &f->data[user_idx];
          if (user->op == IR_CALL && user->symbol &&
              strcmp(user->symbol, "rt_tbuf_len_raw") == 0 &&
              user->a == alloc->dst && user->dst >= 0) {
            int dst = user->dst;
            ir_inst_discard(user);
            f->data[user_idx] = (ir_inst_t){.op = IR_CONST_I64,
                                              .dst = dst,
                                              .a = -1,
                                              .b = -1,
                                              .c = -1,
                                              .d = -1,
                                              .e = -1,
                                              .f = -1,
                                              .imm = 0};
            ir_inst_discard(alloc);
            ir_use_def_free(&uses);
            return true;
          }
        }
      }
    }

    size_t cap = 8, append_len = 0;
    size_t *append_idx = malloc(cap * sizeof(*append_idx));
    int *chain_values = malloc((cap + 1u) * sizeof(*chain_values));
    if (!append_idx || !chain_values) {
      free(append_idx);
      free(chain_values);
      ir_use_def_free(&uses);
      return false;
    }
    chain_values[0] = alloc->dst;
    int current = alloc->dst;
    size_t last = ni;
    bool committed = false;

    for (size_t i = ni + 1; i < f->len; ++i) {
      ir_inst_t *in = &f->data[i];
      if (in->op == IR_LABEL || in->op == IR_BR || in->op == IR_BR_IF ||
          in->op == IR_PHI || in->op == IR_RET)
        break;
      if (in->op != IR_CALL)
        continue;
      if (!in->symbol)
        break;

      bool is_append = strcmp(in->symbol, "rt_tbuf_append_raw") == 0 ||
                       strcmp(in->symbol, "rt_tbuf_append_i64_raw") == 0;
      if (is_append && in->a == current && in->dst >= 0 && in->dst != current &&
          ir_tbuf_linear_between(f, last + 1u, i)) {
        if (append_len == cap) {
          size_t new_cap = cap * 2u;
          size_t *new_idx = realloc(append_idx, new_cap * sizeof(*new_idx));
          if (!new_idx) {
            free(append_idx);
            free(chain_values);
            ir_use_def_free(&uses);
            return false;
          }
          append_idx = new_idx;
          int *new_values =
              realloc(chain_values, (new_cap + 1u) * sizeof(*new_values));
          if (!new_values) {
            free(append_idx);
            free(chain_values);
            ir_use_def_free(&uses);
            return false;
          }
          chain_values = new_values;
          cap = new_cap;
        }
        append_idx[append_len] = i;
        chain_values[append_len + 1u] = in->dst;
        ++append_len;
        current = in->dst;
        last = i;
        continue;
      }

      if (append_len > 0 && strcmp(in->symbol, "rt_tbuf_len_raw") == 0 &&
          in->a == current && in->dst >= 0 &&
          ir_tbuf_linear_between(f, last + 1u, i)) {
        bool safe = true;
        for (size_t a = 0; a < append_len; ++a) {
          size_t user = append_idx[a];
          if (!ir_tbuf_uses_exact(&uses, chain_values[a], user, user,
                                    false)) {
            safe = false;
            break;
          }
        }
        if (safe &&
            !ir_tbuf_uses_exact(&uses, chain_values[append_len], i, i, false))
          safe = false;
        if (!safe)
          break;

        int dst = in->dst;
        ir_inst_discard(in);
        f->data[i] = (ir_inst_t){.op = IR_CONST_I64,
                                   .dst = dst,
                                   .a = -1,
                                   .b = -1,
                                   .c = -1,
                                   .d = -1,
                                   .e = -1,
                                   .f = -1,
                                   .imm = (int64_t)append_len};
        for (size_t a = 0; a < append_len; ++a)
          ir_inst_discard(&f->data[append_idx[a]]);
        ir_inst_discard(alloc);
        committed = true;
        break;
      }

      /*
       * Any other call can observe/perturb state, so this chain is not local.
       */
      break;
    }
    free(append_idx);
    free(chain_values);
    if (committed) {
      ir_use_def_free(&uses);
      return true;
    }
  }
  ir_use_def_free(&uses);
  return true;
}

static bool ir_tbuf_eval_const_offset(const ir_func_t *f, int v, int base,
                                        int64_t *out_off, int depth) {
  if (depth > 16)
    return false;
  if (base >= 0 && v == base) {
    *out_off = 0;
    return true;
  }
  if (v < 0 || v >= f->next_value)
    return false;
  for (size_t i = 0; i < f->len; ++i) {
    if (f->data[i].dst == v) {
      const ir_inst_t *in = &f->data[i];
      if (in->op == IR_COPY && in->a >= 0)
        return ir_tbuf_eval_const_offset(f, in->a, base, out_off, depth + 1);
      if (in->op == IR_ADD_I64) {
        int64_t off1 = 0, off2 = 0;
        if (ir_tbuf_eval_const_offset(f, in->a, base, &off1, depth + 1) &&
            ir_tbuf_eval_const_offset(f, in->b, -1, &off2, depth + 1)) {
          *out_off = off1 + off2;
          return true;
        }
        if (ir_tbuf_eval_const_offset(f, in->b, base, &off1, depth + 1) &&
            ir_tbuf_eval_const_offset(f, in->a, -1, &off2, depth + 1)) {
          *out_off = off1 + off2;
          return true;
        }
      }
      if (in->op == IR_CONST_I64 && base == -1) {
        *out_off = in->imm;
        return true;
      }
      if (in->op == IR_MUL_I64 && base == -1) {
        int64_t c1 = 0, c2 = 0;
        if (ir_tbuf_eval_const_offset(f, in->a, -1, &c1, depth + 1) &&
            ir_tbuf_eval_const_offset(f, in->b, -1, &c2, depth + 1)) {
          *out_off = c1 * c2;
          return true;
        }
      }
      if (in->op == IR_SHL_I64 && base == -1) {
        int64_t c1 = 0, c2 = 0;
        if (ir_tbuf_eval_const_offset(f, in->a, -1, &c1, depth + 1) &&
            ir_tbuf_eval_const_offset(f, in->b, -1, &c2, depth + 1) &&
            c2 >= 0 && c2 < 64) {
          *out_off = c1 << c2;
          return true;
        }
      }
      break;
    }
  }
  return false;
}

static bool ir_tbuf_same_addr(const ir_func_t *f, int a, int b) {
  if (a == b)
    return true;
  if (a < 0 || b < 0 || a >= f->next_value || b >= f->next_value)
    return false;
  for (int depth = 0; depth < 16; ++depth) {
    int def_a = -1;
    for (size_t i = 0; i < f->len; ++i) {
      if (f->data[i].dst == a) {
        def_a = (int)i;
        break;
      }
    }
    if (def_a >= 0 && f->data[def_a].op == IR_COPY && f->data[def_a].a >= 0) {
      a = f->data[def_a].a;
      if (a == b)
        return true;
    } else if (def_a >= 0 && f->data[def_a].op == IR_LOAD_LOCAL &&
               f->data[def_a].imm >= 0) {
      int64_t slot = f->data[def_a].imm;
      int found_val = -1;
      for (size_t k = (size_t)def_a; k > 0; --k) {
        if (f->data[k - 1].op == IR_STORE_LOCAL &&
            f->data[k - 1].imm == slot && f->data[k - 1].a >= 0) {
          found_val = f->data[k - 1].a;
          break;
        }
      }
      if (found_val >= 0) {
        a = found_val;
        if (a == b)
          return true;
      } else
        break;
    } else
      break;
  }
  for (int depth = 0; depth < 16; ++depth) {
    int def_b = -1;
    for (size_t i = 0; i < f->len; ++i) {
      if (f->data[i].dst == b) {
        def_b = (int)i;
        break;
      }
    }
    if (def_b >= 0 && f->data[def_b].op == IR_COPY && f->data[def_b].a >= 0) {
      b = f->data[def_b].a;
      if (a == b)
        return true;
    } else if (def_b >= 0 && f->data[def_b].op == IR_LOAD_LOCAL &&
               f->data[def_b].imm >= 0) {
      int64_t slot = f->data[def_b].imm;
      int found_val = -1;
      for (size_t k = (size_t)def_b; k > 0; --k) {
        if (f->data[k - 1].op == IR_STORE_LOCAL &&
            f->data[k - 1].imm == slot && f->data[k - 1].a >= 0) {
          found_val = f->data[k - 1].a;
          break;
        }
      }
      if (found_val >= 0) {
        b = found_val;
        if (a == b)
          return true;
      } else
        break;
    } else
      break;
  }
  if (a == b)
    return true;

  /*
   * Check offset evaluation against shared base allocation
   */
  for (size_t i = 0; i < f->len; ++i) {
    if (f->data[i].op == IR_CALL && f->data[i].symbol &&
        strcmp(f->data[i].symbol, "rt_tbuf_new_raw") == 0 &&
        f->data[i].dst >= 0) {
      int base = f->data[i].dst;
      int64_t off_a = 0, off_b = 0;
      if (ir_tbuf_eval_const_offset(f, a, base, &off_a, 0) &&
          ir_tbuf_eval_const_offset(f, b, base, &off_b, 0) && off_a == off_b)
        return true;
    }
  }
  return false;
}

/*
 * Remove a private dynamic list object when optimization has already proven
 * that every use is only address formation followed by stores.  This is the
 * named-temporary form of escape scalar replacement: the value loaded from
 * `p[0]` may already have been forwarded, leaving only the allocation and its
 * dead initialization stores behind.
 */
bool ir_tbuf_private_object(ir_func_t *f) {
  if (!f || f->len == 0 || f->next_value <= 0)
    return true;
  ir_use_def_t uses = {0};
  if (!ir_build_use_def(f, &uses))
    return false;
  size_t value_count = (size_t)f->next_value;
  for (size_t alloc_idx = 0; alloc_idx < f->len; ++alloc_idx) {
    ir_inst_t *alloc = &f->data[alloc_idx];
    if (alloc->op != IR_CALL || !alloc->symbol ||
        strcmp(alloc->symbol, "rt_tbuf_new_raw") != 0 || alloc->dst < 0 ||
        (size_t)alloc->dst >= value_count)
      continue;
    bool *derived = calloc(value_count, sizeof(*derived));
    bool *seen = calloc(f->len, sizeof(*seen));
    int *queue = malloc(value_count * sizeof(*queue));
    if (!derived || !seen || !queue) {
      free(derived);
      free(seen);
      free(queue);
      ir_use_def_free(&uses);
      return false;
    }
    size_t queue_len = 0, queue_pos = 0;
    bool has_store = false;
    derived[alloc->dst] = true;
    queue[queue_len++] = alloc->dst;
    bool safe = true;
    while (safe && queue_pos < queue_len) {
      int value = queue[queue_pos++];
      size_t begin = uses.offsets[value];
      size_t end = uses.offsets[value + 1];
      for (size_t ui = begin; ui < end && safe; ++ui) {
        size_t user_idx = uses.users[ui];
        if (user_idx == alloc_idx || user_idx >= f->len)
          continue;
        ir_inst_t *in = &f->data[user_idx];
        bool a = in->a == value;
        bool b = in->b == value;
        bool c = in->c == value;
        if (in->op == IR_COPY && a && !b && !c && in->dst >= 0 &&
            (size_t)in->dst < value_count) {
          if (!derived[in->dst]) {
            derived[in->dst] = true;
            queue[queue_len++] = in->dst;
          }
        } else if ((in->op == IR_ADD_I64 || in->op == IR_SUB_I64) &&
                   (a != b) && (a || b) && in->dst >= 0 &&
                   (size_t)in->dst < value_count) {
          int other = a ? in->b : in->a;
          int64_t constant = 0;
          if (other < 0 ||
              !ir_tbuf_const_before(f, other, user_idx, &constant)) {
            safe = false;
            break;
          }
          if (!derived[in->dst]) {
            derived[in->dst] = true;
            queue[queue_len++] = in->dst;
          }
        } else if (in->op == IR_STORE_I64 && a && in->c >= 0 &&
                   !derived[in->c]) {
          seen[user_idx] = true;
          has_store = true;
        } else if (in->op == IR_CALL && a && !c && in->symbol &&
                   strcmp(in->symbol, "rt_tbuf_index_read_raw") == 0) {
          /*
           * A private list read is just a load from the element address when
           * the slot was initialized earlier in the same straight-line
           * region.  Forward that stored value so the allocation and both
           * runtime helpers can be removed by the scalar replacement pass.
           */
          int64_t index = 0;
          if (in->b < 0 ||
              !ir_tbuf_const_before(f, in->b, user_idx, &index) ||
              index < 0) {
            safe = false;
          } else {
            int stored_val = -1;
            for (size_t k = user_idx; k > alloc_idx; --k) {
              const ir_inst_t *prev = &f->data[k - 1];
              if (prev->op == IR_LABEL || prev->op == IR_BR ||
                  prev->op == IR_BR_IF)
                break;
              if (prev->op == IR_STORE_I64 &&
                  (prev->a == in->a ||
                   ir_tbuf_same_addr(f, prev->a, in->a))) {
                stored_val = prev->c;
                break;
              }
            }
            if (stored_val >= 0 && in->dst >= 0)
              nir_make_copy(in, stored_val);
            else
              safe = false;
          }
        } else if (in->op == IR_CALL && a && !b && !c && in->symbol &&
                   strcmp(in->symbol, "rt_tbuf_len_raw") == 0) {
          int64_t off = 0;
          /*
           * A private tbuf whose only operations are address formation,
           * payload stores/loads and length reads cannot have its count
           * changed.  Replace an exact-base length query with the allocator's
           * count SSA value.  Do not mark the rewritten COPY as dead: it
           * defines the original call result just like forwarded loads below.
           */
          if (ir_tbuf_eval_const_offset(f, in->a, alloc->dst, &off, 0) &&
              off == 0 && alloc->a >= 0) {
            nir_make_copy(in, alloc->a);
          } else {
            safe = false;
          }
        } else if (in->op == IR_LOAD_I64 && a) {
          int stored_val = -1;
          for (size_t k = user_idx; k > alloc_idx; --k) {
            const ir_inst_t *prev = &f->data[k - 1];
            if (prev->op == IR_LABEL || prev->op == IR_BR ||
                prev->op == IR_BR_IF)
              break;
            if (prev->op == IR_STORE_I64 &&
                (prev->a == in->a || ir_tbuf_same_addr(f, prev->a, in->a))) {
              stored_val = prev->c;
              break;
            }
          }
          if (stored_val >= 0) {
            /*
             * Keep the forwarded COPY: it defines the original load result.
             * Only the dead object/address/store scaffolding is discarded.
             */
            nir_make_copy(in, stored_val);
          } else {
            safe = false;
          }
        } else if (in->op == IR_STORE_LOCAL && a && in->imm >= 0) {
          seen[user_idx] = true;
          int64_t slot = in->imm;
          for (size_t k = 0; k < f->len; ++k) {
            if (f->data[k].op == IR_LOAD_LOCAL && f->data[k].imm == slot &&
                f->data[k].dst >= 0 && (size_t)f->data[k].dst < value_count) {
              seen[k] = true;
              if (!derived[f->data[k].dst]) {
                derived[f->data[k].dst] = true;
                queue[queue_len++] = f->data[k].dst;
              }
            }
          }
        } else if (in->op == IR_BOUNDS_CHECK && a) {
          seen[user_idx] = true;
        } else {
          safe = false;
        }
        if (safe && in->dst >= 0 && (size_t)in->dst < value_count &&
            derived[in->dst] &&
            (in->op == IR_COPY || in->op == IR_ADD_I64 ||
             in->op == IR_SUB_I64))
          seen[user_idx] = true;
      }
    }
    if (safe && has_store) {
      for (size_t i = 0; i < f->len; ++i)
        if (i == alloc_idx || seen[i] ||
            (f->data[i].dst >= 0 && (size_t)f->data[i].dst < value_count &&
             derived[f->data[i].dst]))
          ir_inst_discard(&f->data[i]);
    }
    free(derived);
    free(seen);
    free(queue);
    if (!safe || !has_store)
      continue;
  }
  ir_use_def_free(&uses);
  return true;
}

/*
 * Apply NyP1 profile: boost inline candidate size when edge density is high.
 */
/*
 * Dense profile-style ICP: count monomorphic direct CALL targets in the function.
 * When a single symbol dominates (>= 2 sites, or unique among multi-call),
 * boost profile so inline_small admits that callee's body.
 */
bool ir_icp_profile(ir_func_t *f) {
  if (!f || f->len == 0)
    return true;
  /*
   * Collect up to 16 distinct direct call symbols and counts.
   */
  const char *syms[16];
  unsigned counts[16];
  size_t nsym = 0;
  size_t total_calls = 0;
  for (size_t i = 0; i < f->len; ++i) {
    if (f->data[i].op != IR_CALL || !f->data[i].symbol)
      continue;
    total_calls++;
    const char *s = f->data[i].symbol;
    size_t j;
    for (j = 0; j < nsym; ++j)
      if (strcmp(syms[j], s) == 0) {
        counts[j]++;
        break;
      }
    if (j == nsym && nsym < 16) {
      syms[nsym] = s;
      counts[nsym] = 1;
      nsym++;
    }
  }
  if (total_calls == 0)
    return true;
  /*
   * Monomorphic: one target, or one target has >= 2/3 of direct calls.
   */
  unsigned best = 0;
  for (size_t j = 0; j < nsym; ++j)
    if (counts[j] > best)
      best = counts[j];
  bool mono = (nsym == 1 && total_calls >= 1) ||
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
}

/*
 * Aggregate/field SROA: delegates to the unified multi-tier SROA engine.
 */
bool ir_aggregate_sroa(ir_func_t *f) { return ir_sroa_unified(f); }

/*
 * Dead store after store to same non-escaped local with no intervening load.
 */
bool ir_store_sink(ir_func_t *f) { return ir_sroa_unified(f); }

/*
 * Local points-to SROA: delegates to the unified multi-tier SROA engine.
 */
bool ir_points_to_sroa(ir_func_t *f) { return ir_sroa_unified(f); }

static void ir_polyhedral_descending_ranges(ir_func_t *f) {
  if (!f || f->len < 8)
    return;
  for (size_t cmp_i = 0; cmp_i < f->len; ++cmp_i) {
    ir_inst_t *cmp = &f->data[cmp_i];
    if (cmp->op != IR_CMP_I64 || cmp->cmp != IR_CMP_GT || cmp->a < 0 ||
        cmp->b < 0)
      continue;
    int iv = cmp->a;
    int64_t limit = 0;
    bool limit_known = false;
    for (size_t j = 0; j < f->len; ++j) {
      if (f->data[j].dst == cmp->b && f->data[j].op == IR_CONST_I64) {
        limit = f->data[j].imm;
        limit_known = true;
        break;
      }
    }
    if (!limit_known)
      continue;

    int back_value = -1;
    int64_t entry = 0;
    bool entry_known = false;
    for (size_t j = 0; j < cmp_i; ++j) {
      ir_inst_t *phi = &f->data[j];
      if (phi->op != IR_PHI || phi->dst != iv || phi->phi_incoming_len != 2 ||
          !phi->phi_incoming)
        continue;
      for (size_t k = 0; k < phi->phi_incoming_len; ++k) {
        int v = phi->phi_incoming[k].value;
        bool is_const = false;
        int64_t c = 0;
        for (size_t m = 0; m < f->len; ++m) {
          if (f->data[m].dst != v)
            continue;
          if (f->data[m].op == IR_CONST_I64) {
            is_const = true;
            c = f->data[m].imm;
          }
          break;
        }
        if (is_const) {
          entry = c;
          entry_known = true;
        } else if (back_value < 0) {
          back_value = v;
        }
      }
      break;
    }
    if (!entry_known || back_value < 0 || entry <= limit)
      continue;

    int64_t step = 0;
    bool step_known = false;
    for (size_t j = 0; j < f->len; ++j) {
      const ir_inst_t *upd = &f->data[j];
      if (upd->dst != back_value)
        continue;
      int step_v = -1;
      if (upd->op == IR_SUB_I64 && upd->a == iv)
        step_v = upd->b;
      else if (upd->op == IR_ADD_I64) {
        if (upd->a == iv)
          step_v = upd->b;
        else if (upd->b == iv)
          step_v = upd->a;
      }
      if (step_v < 0)
        break;
      for (size_t m = 0; m < f->len; ++m) {
        if (f->data[m].dst != step_v || f->data[m].op != IR_CONST_I64)
          continue;
        int64_t c = f->data[m].imm;
        if (upd->op == IR_SUB_I64 && c > 0) {
          step = c;
          step_known = true;
        } else if (upd->op == IR_ADD_I64 && c < 0 && c != INT64_MIN) {
          step = -c;
          step_known = true;
        }
        break;
      }
      break;
    }
    if (!step_known || step <= 0)
      continue;

    __int128 span = (__int128)entry - (__int128)limit;
    __int128 rounds = (span + step - 1) / step;
    __int128 fail = (__int128)entry - rounds * step;
    if (fail < INT64_MIN || fail > INT64_MAX)
      continue;
    int64_t iv_min = (int64_t)fail;
    for (size_t j = 0; j < f->len; ++j) {
      if (f->data[j].dst != iv && f->data[j].dst != back_value)
        continue;
      if (f->data[j].op != IR_PHI && f->data[j].op != IR_COPY &&
          f->data[j].op != IR_SUB_I64 && f->data[j].op != IR_ADD_I64)
        continue;
      f->data[j].range.has_min = true;
      f->data[j].range.has_max = true;
      f->data[j].range.min = iv_min;
      f->data[j].range.max = entry;
    }
    cmp->range =
        (ir_range_t){.has_min = true, .has_max = true, .min = 0, .max = 1};
  }
}

/*
 * Polyhedral-style nest analysis: counted outer/inner trip, IV ranges, and
 * dependence-free tiling hint (when both trips constant and body is pure
 * affine add/mul on IVs — mark outer IV range so unroll can fire).
 */
bool ir_polyhedral_nest(ir_func_t *f) {
  ir_polyhedral_descending_ranges(f);
  if (!f || f->len < 12)
    return true;
  for (size_t i = 0; i < f->len; ++i) {
    if (f->data[i].op != IR_CMP_I64 || f->data[i].cmp != IR_CMP_LT)
      continue;
    int iv = f->data[i].a;
    int lim = f->data[i].b;
    if (iv < 0 || lim < 0)
      continue;
    int64_t trip = -1;
    for (size_t j = 0; j < i; ++j)
      if (f->data[j].op == IR_CONST_I64 && f->data[j].dst == lim) {
        trip = f->data[j].imm;
        break;
      }
    if (trip < 1 || trip > 1000000)
      continue;
    f->data[i].range.has_min = true;
    f->data[i].range.has_max = true;
    f->data[i].range.min = 0;
    f->data[i].range.max = 1;
    /*
     * Tag the IV defs only for a canonical +1-step induction with a proven
     * non-negative entry value.  The header phi legitimately reaches `trip`
     * on the exit-check iteration (`i == lim` fails `i < lim`), so the sound
     * max is `trip`, never `trip - 1`: a too-low max lets peephole's range
     * fold prove the exit test `i >= lim` always false and delete the loop
     * guard (infinite loop / skipped loop after inlining clones the ranges).
     * Tag the IV defs only for a canonical +1-step induction with a proven
     * non-negative constant start.  The header phi legitimately reaches
     * `trip` on the exit-check iteration (`i == lim` fails `i < lim`), so the
     * sound max is `trip`, never `trip - 1`: a too-low max lets peephole's
     * range fold prove the exit test `i >= lim` always false and delete the
     * loop guard (infinite loop / skipped loop once inlining clones the
     * ranges into the caller).
     *
     * The step add lives in the loop body, AFTER the header's CMP in linear
     * IR order, so the whole function is scanned for the phi's backedge
     * operand instead of only scanning before the CMP.
     */
    int64_t entry_imm = 0;
    bool entry_known = false;
    int64_t step_imm = 0;
    bool positive_step = false;
    int back_op = -1;
    /*
     * Modern IR PHIs carry predecessor/value pairs exclusively in
     * phi_incoming; a/b are normalized to -1.  Reading a/b here made IV range
     * discovery silently fail for every SSA-built loop.
     */
    for (size_t j = 0; j < i; ++j) {
      ir_inst_t *phi = &f->data[j];
      if (phi->dst != iv || phi->op != IR_PHI || phi->phi_incoming_len != 2 ||
          !phi->phi_incoming)
        continue;
      for (size_t k = 0; k < phi->phi_incoming_len; ++k) {
        int op = phi->phi_incoming[k].value;
        if (op < 0 || op >= f->next_value)
          continue;
        bool is_const = false;
        int64_t cval = 0;
        for (size_t m = 0; m < f->len; ++m) {
          if (f->data[m].dst != op)
            continue;
          if (f->data[m].op == IR_CONST_I64) {
            is_const = true;
            cval = f->data[m].imm;
          }
          break;
        }
        if (is_const && cval >= 0) {
          entry_imm = cval;
          entry_known = true;
        } else if (!is_const && back_op < 0) {
          back_op = op;
        }
      }
      if (entry_known && back_op >= 0) {
        for (size_t m = 0; m < f->len && !positive_step; ++m) {
          const ir_inst_t *st = &f->data[m];
          if (st->dst != back_op || st->op != IR_ADD_I64)
            continue;
          int c_op = st->a == iv ? st->b : (st->b == iv ? st->a : -1);
          if (c_op < 0)
            continue;
          for (size_t n = 0; n < f->len; ++n) {
            if (f->data[n].op != IR_CONST_I64 || f->data[n].dst != c_op ||
                f->data[n].imm <= 0)
              continue;
            step_imm = f->data[n].imm;
            positive_step = true;
            break;
          }
        }
      }
      break;
    }
    /*
     * For iv = entry + k*step with iv < limit, the header PHI can reach one
     * failing value at/above the limit.  Compute that exact aligned value
     * rather than assuming unit stride, and attach the same range to the
     * backedge update so derived affine expressions inherit it.
     */
    if (entry_known && positive_step) {
      int64_t iv_max = entry_imm;
      if (entry_imm < trip) {
        uint64_t span = (uint64_t)trip - (uint64_t)entry_imm;
        uint64_t step = (uint64_t)step_imm;
        uint64_t rounds = span / step + (span % step != 0);
        if (rounds <= (uint64_t)INT64_MAX / step) {
          uint64_t advance = rounds * step;
          if (advance <= (uint64_t)INT64_MAX - (uint64_t)entry_imm)
            iv_max = entry_imm + (int64_t)advance;
          else
            positive_step = false;
        } else {
          positive_step = false;
        }
      }
      if (positive_step) {
        for (size_t j = 0; j < f->len; ++j) {
          if (f->data[j].dst != iv && f->data[j].dst != back_op)
            continue;
          if (f->data[j].op == IR_COPY || f->data[j].op == IR_ADD_I64 ||
              f->data[j].op == IR_PHI) {
            f->data[j].range.has_min = true;
            f->data[j].range.has_max = true;
            f->data[j].range.min = entry_imm;
            f->data[j].range.max = iv_max;
          }
        }
      }
    }
    int64_t trip2 = -1;
    for (size_t k = i + 1; k < f->len && k < i + 128; ++k) {
      if (f->data[k].op != IR_CMP_I64 || f->data[k].cmp != IR_CMP_LT)
        continue;
      int lim2 = f->data[k].b;
      if (lim2 < 0)
        continue;
      for (size_t j = 0; j < k; ++j)
        if (f->data[j].op == IR_CONST_I64 && f->data[j].dst == lim2) {
          trip2 = f->data[j].imm;
          break;
        }
      if (trip2 >= 1 && trip2 <= 10000) {
        f->data[k].range.has_min = true;
        f->data[k].range.has_max = true;
        f->data[k].range.min = 0;
        f->data[k].range.max = 1;
        break;
      }
    }
    /*
     * Tiling / unroll hint: small constant trip or nest product ≤ 64 →
     * tag lim const with range so consumers see exact trip; boost profile
     * when product is tile-friendly (power-of-two-ish small).
     */
    if (trip >= 2 && trip <= 8) {
      for (size_t j = 0; j < i; ++j)
        if (f->data[j].op == IR_CONST_I64 && f->data[j].dst == lim) {
          f->data[j].range.has_min = true;
          f->data[j].range.has_max = true;
          f->data[j].range.min = trip;
          f->data[j].range.max = trip;
        }
    }
    if (trip2 >= 2 && trip >= 2 && trip * trip2 <= 64) {
      if (native_profile_steps() < 3000)
        native_profile_set_runtime(native_profile_edges() + 20, 3000);
    }
  }
  return true;
}

/*
 * @kernel autotune: CALL targets matching *kernel* → larger inline budget,
 * profile boost proportional to arg-count (proxy for work item), and
 * polyhedral-friendly step count so nest ranges fire before inline.
 */
bool ir_kernel_hint(ir_func_t *f) {
  if (!f)
    return true;
  size_t kernel_calls = 0;
  size_t kernel_args = 0;
  for (size_t i = 0; i < f->len; ++i) {
    ir_inst_t *in = &f->data[i];
    if (in->op != IR_CALL || !in->symbol)
      continue;
    if (strstr(in->symbol, "kernel") || strstr(in->symbol, "Kernel") ||
        strstr(in->symbol, "KERNEL")) {
      kernel_calls++;
      int args[16];
      int argc = 0;
      if (ir_call_args(in, f->next_value, args, 16, &argc, NULL, 0))
        kernel_args += (size_t)(argc > 0 ? argc : 1);
      else
        kernel_args += 1;
    }
  }
  if (kernel_calls == 0)
    return true;
  /*
   * Target pick: more args / more sites → hotter kernel → denser budget.
   */
  uint64_t steps = 5000 + kernel_calls * 500 + kernel_args * 100;
  if (steps > 20000)
    steps = 20000;
  uint64_t edges = native_profile_edges() + 50 + kernel_calls * 25;
  if (native_profile_steps() < steps)
    native_profile_set_runtime(edges, steps);
  return true;
}

/*
 * Profile-heat block layout.
 *
 * When a native profile is loaded, this pass physically reorders basic blocks
 * in the linear instruction stream so that hot blocks and hot edges sit
 * earlier and adjacent, improving I-cache locality and branch-predictor
 * fall-through.
 *
 * Correctness invariants, all preserved:
 *   - Every block body is moved verbatim (leading label, body, one terminator),
 *     so all branch targets and PHI predecessor labels keep their identity.
 *   - The new block order is validated as a topological order over the
 *     cross-block SSA def-use relation, so no definition is ever placed after
 *     a use (dominance preserved).  If the greedy hot order violates this, the
 *     pass keeps the original layout.
 *   - The transform commits only after `ir_verify` accepts the result;
 *     otherwise the function is left byte-for-byte unchanged.
 *   - Without a loaded profile this pass is a strict no-op.
 */
static uint64_t ir_layout_block_hot(const ir_cfg_t *cfg, size_t block) {
  uint64_t hot = 0;
  for (size_t i = cfg->block_start[block]; i < cfg->block_end[block]; ++i)
    hot += native_profile_block_hot(i);
  return hot;
}

static bool ir_layout_blocks_are_ordered(size_t a, size_t b,
                                           const size_t *order,
                                           size_t block_count) {
  for (size_t i = 0; i < block_count; ++i)
    if (order[i] == a)
      return true;
    else if (order[i] == b)
      return false;
  return false;
}

/*
 * The fallthrough successor of a terminating BR_IF: the CFG successor whose
 * label does not match the branch target.  Returns SIZE_MAX when the layout
 * has no distinct fallthrough edge.
 */
static size_t ir_layout_fallthrough_succ(const ir_func_t *f,
                                           const ir_cfg_t *cfg, size_t block,
                                           const ir_inst_t *term) {
  for (size_t e = cfg->succ_offsets[block]; e < cfg->succ_offsets[block + 1];
       ++e) {
    size_t s = cfg->succ_blocks[e];
    bool is_target = false;
    for (size_t j = cfg->block_start[s]; j < cfg->block_end[s]; ++j) {
      if (f->data[j].op == IR_LABEL && f->data[j].imm == term->imm) {
        is_target = true;
        break;
      }
    }
    if (!is_target)
      return s;
  }
  return SIZE_MAX;
}

/*
 * The canonical lowering of a source conditional is a BR_IF followed by an
 * unlabeled BR for its false edge.  CFG construction quite correctly makes
 * that BR its own fallthrough block, but block layout cannot branch to an
 * unlabeled block after reordering.  Its terminator is the actual false-arm
 * label, so use that label when materialising the now-non-fallthrough edge.
 */
static int64_t ir_layout_block_label(const ir_func_t *f,
                                       const ir_cfg_t *cfg, size_t block) {
  if (!f || !cfg || block >= cfg->block_count)
    return -1;
  for (size_t i = cfg->block_start[block]; i < cfg->block_end[block]; ++i)
    if (f->data[i].op == IR_LABEL)
      return f->data[i].imm;
  size_t end = cfg->block_end[block];
  while (end > cfg->block_start[block] && f->data[end - 1].op == IR_NOP)
    --end;
  if (end > cfg->block_start[block] && f->data[end - 1].op == IR_BR)
    return f->data[end - 1].imm;
  return -1;
}

bool ir_block_layout(ir_func_t *f) {
  if (!f || f->len == 0 || native_profile_steps() == 0)
    return true;

  ir_cfg_t cfg = {0};
  if (!ir_cfg_build(f, &cfg)) {
    ir_cfg_free(&cfg);
    return false;
  }

  const size_t blocks = cfg.block_count;
  if (blocks < 3) {
    ir_cfg_free(&cfg);
    return true;
  }

  for (size_t b = 0; b < blocks; ++b) {
    size_t end = cfg.block_end[b];
    if (end == cfg.block_start[b])
      continue;
    ir_op_t last_op = f->data[end - 1].op;
    /*
     * Conditional branches are permitted: the rebuild stage below inserts an
     * explicit `br` for the fallthrough successor whenever the reordering
     * moves it off the linear path, preserving semantics.
     */
    if (last_op != IR_BR && last_op != IR_RET && last_op != IR_BR_IF) {
      ir_cfg_free(&cfg);
      return true;
    }
  }

  /*
   * Build a per-block heat and a greedy hot-path order: repeatedly step from
   * the current block to its hottest unvisited successor; when no successor is
   * unvisited, jump to the hottest unvisited block.  Block 0 always opens the
   * layout (the entry block need not carry a label and must stay first).
   */
  uint64_t *heat = native_calloc_array(blocks, sizeof(*heat));
  bool *done = native_calloc_array(blocks, sizeof(*done));
  size_t *order = native_malloc_array(blocks, sizeof(*order));
  if (!heat || !done || !order) {
    free(heat);
    free(done);
    free(order);
    ir_cfg_free(&cfg);
    return false;
  }
  for (size_t b = 0; b < blocks; ++b)
    heat[b] = ir_layout_block_hot(&cfg, b);

  size_t placed = 0;
  order[placed++] = 0;
  done[0] = true;
  size_t cur = 0;
  while (placed < blocks) {
    size_t next = SIZE_MAX;
    uint64_t best = 0;
    for (size_t e = cfg.succ_offsets[cur]; e < cfg.succ_offsets[cur + 1]; ++e) {
      size_t succ = cfg.succ_blocks[e];
      if (done[succ] || cfg.backedge_edges[e])
        continue;
      if (heat[succ] > best || (heat[succ] == best && next == SIZE_MAX)) {
        best = heat[succ];
        next = succ;
      }
    }
    if (next == SIZE_MAX) {
      best = 0;
      for (size_t b = 0; b < blocks; ++b) {
        if (done[b])
          continue;
        if (heat[b] > best || (heat[b] == best && next == SIZE_MAX)) {
          best = heat[b];
          next = b;
        }
      }
    }
    if (next == SIZE_MAX) {
      /*
       * All remaining blocks unreachable from the walk; append in order.
       */
      for (size_t b = 0; b < blocks; ++b)
        if (!done[b])
          order[placed++] = b;
      break;
    }
    order[placed++] = next;
    done[next] = true;
    cur = next;
  }

  /*
   * Validate the order is a topological sort of cross-block def-use edges.
   */
  bool topo_ok = true;
  int *block_of_value = NULL;
  {
    int *block_of_def = native_calloc_array(
        (size_t)(f->next_value > 0 ? f->next_value : 1), sizeof(*block_of_def));
    if (!block_of_def) {
      free(heat);
      free(done);
      free(order);
      ir_cfg_free(&cfg);
      return false;
    }
    for (size_t i = 0; i < f->len; ++i) {
      const ir_inst_t *in = &f->data[i];
      if (in->dst >= 0 && in->dst < f->next_value)
        block_of_def[in->dst] = (int)cfg.inst_block[i];
    }
    block_of_value = block_of_def;
  }
  for (size_t i = 0; i < f->len && topo_ok; ++i) {
    const ir_inst_t *in = &f->data[i];
    size_t use_block = cfg.inst_block[i];
    int defs[8];
    size_t defc = 0;
    if (in->op == IR_PHI && in->phi_incoming) {
      for (size_t k = 0; k < in->phi_incoming_len; ++k)
        if (in->phi_incoming[k].value >= 0 && defc < 8)
          defs[defc++] = in->phi_incoming[k].value;
    } else {
      const int vals[6] = {in->a, in->b, in->c, in->d, in->e, in->f};
      for (int k = 0; k < 6 && defc < 8; ++k)
        if (vals[k] >= 0)
          defs[defc++] = vals[k];
    }
    for (size_t k = 0; k < defc && topo_ok; ++k) {
      int d = defs[k];
      if (d < 0 || d >= f->next_value)
        continue;
      size_t def_block = (size_t)block_of_value[d];
      if (def_block == use_block)
        continue; /* intra-block: linear order inside the block is unchanged */
      if (!ir_layout_blocks_are_ordered(def_block, use_block, order, blocks))
        topo_ok = false;
    }
  }
  free(block_of_value);

  bool changed = false;
  if (topo_ok) {
    /*
     * Detect whether the order actually differs from the current layout.
     */
    for (size_t i = 0; i < blocks && !changed; ++i)
      if (order[i] != i)
        changed = true;
  }

  if (changed) {
    /*
     * Rebuild the linear instruction stream in the new block order.  A
     * reordered `br.if` block whose fallthrough successor lands elsewhere in
     * the stream needs an explicit `br <fallthrough>` after it; count those
     * repairs first so the allocation is exact.
     */
    size_t body = 0;
    size_t extra = 0;
    for (size_t i = 0; i < blocks; ++i) {
      size_t b = order[i];
      body += cfg.block_end[b] - cfg.block_start[b];
      const ir_inst_t *last = &f->data[cfg.block_end[b] - 1];
      if (last->op != IR_BR_IF)
        continue;
      size_t fallthrough = ir_layout_fallthrough_succ(f, &cfg, b, last);
      if (i + 1 >= blocks || fallthrough == SIZE_MAX ||
          order[i + 1] != fallthrough)
        ++extra;
    }
    ir_inst_t *reordered =
        native_malloc_array(body + extra ? body + extra : 1, sizeof(*reordered));
    if (!reordered) {
      free(heat);
      free(done);
      free(order);
      ir_cfg_free(&cfg);
      return false;
    }
    size_t w = 0;
    for (size_t i = 0; i < blocks; ++i) {
      size_t b = order[i];
      size_t start = cfg.block_start[b], end = cfg.block_end[b];
      for (size_t j = start; j < end; ++j)
        reordered[w++] = f->data[j];
      const ir_inst_t *last = &f->data[end - 1];
      if (last->op != IR_BR_IF)
        continue;
      size_t fallthrough = ir_layout_fallthrough_succ(f, &cfg, b, last);
      if (i + 1 < blocks && fallthrough != SIZE_MAX &&
          order[i + 1] == fallthrough)
        continue;
      if (fallthrough == SIZE_MAX)
        continue;
      int64_t ft_label = ir_layout_block_label(f, &cfg, fallthrough);
      if (ft_label < 0)
        continue;
      ir_inst_t br = {
          .op = IR_BR, .dst = -1, .a = -1, .b = -1, .imm = ft_label};
      br.effects = ir_inst_effects(&br);
      reordered[w++] = br;
    }
    ir_func_t candidate = {0};
    candidate = *f;
    candidate.data = reordered;
    candidate.len = w;
    candidate.cap = body + extra ? body + extra : 1;
    if (w >= f->len) {
      char err[256] = {0};
      if (ir_verify(&candidate, err, sizeof(err))) {
        free(f->data);
        f->data = candidate.data;
        f->len = candidate.len;
        f->cap = candidate.cap;
      } else {
        free(candidate.data);
      }
    } else {
      free(reordered);
    }
  }

  free(heat);
  free(done);
  free(order);
  ir_cfg_free(&cfg);
  return true;
}
