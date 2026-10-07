/*
 * SROA Escape Stage:
 * Delegates to the unified multi-tier SROA engine.
 *
 * Ported from Nytrix ir/opt/escape_sroa.c (MIT, Copyright (c) 2026 x3ric).
 */
#include "opt_util.h"
#include "ir_internal.h"
#include "emit_compat.h"
#include "emit_internal.h"

bool ir_sroa_unified(ir_func_t *f);

bool ir_escape_sroa(ir_func_t *f) {
  return ir_sroa_unified(f);
}
