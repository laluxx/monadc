/* LLVM declarations for the runtime ABI.
 *
 * Only the compiler emits calls into the runtime, so this unit belongs to the
 * compiler. Keeping it out of libmonad.a lets a compiled program link without
 * LLVM on linkers that resolve every reference of a pulled archive member. */

#include <stdio.h>
#include <stdlib.h>

#include "runtime.h"

void declare_runtime_functions(CodegenContext *ctx) {
  LLVMTypeRef ptr = LLVMPointerType(LLVMInt8TypeInContext(ctx->context), 0);
  LLVMTypeRef i64 = LLVMInt64TypeInContext(ctx->context);
  LLVMTypeRef i32 = LLVMInt32TypeInContext(ctx->context);
  LLVMTypeRef i8 = LLVMInt8TypeInContext(ctx->context);
  LLVMTypeRef dbl = LLVMDoubleTypeInContext(ctx->context);
  LLVMTypeRef void_t = LLVMVoidTypeInContext(ctx->context);

#define DECL(name, ret, ...)                                                   \
  do {                                                                         \
    LLVMTypeRef _p[] = {__VA_ARGS__};                                          \
    int _n = sizeof(_p) / sizeof(_p[0]);                                       \
    LLVMAddFunction(ctx->module, name,                                         \
                    LLVMFunctionType(ret, _n ? _p : NULL, _n, 0));             \
  } while (0)
#define DECL0(name, ret)                                                       \
  LLVMAddFunction(ctx->module, name, LLVMFunctionType(ret, NULL, 0, 0))

  DECL("rt_ast_to_runtime_value", ptr, ptr);
  DECL("__rt_directory_names", ptr, ptr, ptr);
  DECL("__rt_join_path", ptr, ptr, ptr);

  // --- Closure ---
  DECL("rt_value_closure", ptr, ptr, ptr, i32,
       i32); // fn_ptr, env, env_size, arity
  DECL("rt_value_closure_named", ptr, ptr, ptr, i32, i32,
       ptr); // fn_ptr, env, env_size, arity, name
  DECL("rt_value_closure_with_context", ptr, ptr, ptr,
       i32); // fn_ptr, host context, arity
  DECL("rt_value_closure_with_context_named", ptr, ptr, ptr, i32, ptr);
  DECL("rt_closure_calln", ptr, ptr, i32, ptr); // closure, n, args_array
  DECL("rt_closure_destroy_unique", void_t, ptr, i64);
  DECL("rt_closure_get_env", ptr, ptr);    // closure -> env ptr
  DECL("rt_closure_tail_env", ptr, ptr);   // same, for a tail dispatch
  DECL("rt_closure_get_fn_ptr", ptr, ptr); // closure -> function ptr

  // --- Thunks ---
  DECL("rt_thunk_of_value", ptr, ptr);
  DECL("rt_thunk_create", ptr, ptr, ptr);
  DECL("rt_force", ptr, ptr);

  // --- List constructors ---
  DECL0("rt_list_new", ptr);
  DECL0("rt_list_empty", ptr);
  DECL("rt_list_lazy_cons", ptr, ptr, ptr);
  DECL("rt_list_cons", ptr, ptr, ptr);
  DECL("rt_list_is_empty_list", i32, ptr);
  DECL("rt_is_pair", i32, ptr);

  // --- List accessors ---
  DECL("rt_list_car", ptr, ptr);
  DECL("rt_list_cdr", ptr, ptr);
  DECL("rt_list_cdr_value", ptr, ptr);
  DECL("rt_value_cons", ptr, ptr, ptr);
  DECL("rt_lisp_string_ref", ptr, ptr, ptr, ptr);
  DECL("rt_lisp_compare", i32, i32, ptr, i64, ptr, i64);
  DECL("rt_lisp_string_length", ptr, ptr, ptr);
  DECL("rt_lisp_character_string", ptr, i64);
  DECL("rt_lisp_to_string", ptr, ptr);
  DECL("rt_lisp_make_string", ptr, i64, i64);
  DECL("rt_list_nth", ptr, ptr, i64);
  DECL("rt_list_length", i64, ptr);

  // --- List mutation/construction ---
  DECL("rt_list_append", void_t, ptr, ptr);
  DECL("rt_list_append_lists", ptr, ptr, ptr);
  DECL("rt_list_copy", ptr, ptr);
  DECL("rt_make_list", ptr, i64, ptr);

  // --- Range / infinite lists ---
  DECL("rt_list_range", ptr, i64, i64);
  DECL("rt_list_from", ptr, i64);
  DECL("rt_list_from_step", ptr, i64, i64);
  DECL("rt_list_take", ptr, ptr, i64);
  DECL("rt_list_drop", ptr, ptr, i64);

  // --- Higher-order list ops ---
  DECL("rt_list_map", ptr, ptr, ptr, ptr);          /* list, env, fn */
  DECL("__rt_coll_map_closure", ptr, ptr, ptr);     /* closure, collection */
  DECL("rt_list_foldl", ptr, ptr, ptr, ptr, ptr);   /* list, init, env, fn */
  DECL("rt_list_foldr", ptr, ptr, ptr, ptr, ptr);   /* list, init, env, fn */
  DECL("rt_list_filter", ptr, ptr, ptr, ptr);       /* list, env, pred */
  DECL("rt_list_zipwith", ptr, ptr, ptr, ptr, ptr); /* a, b, env, fn */
  DECL("rt_list_zip", ptr, ptr, ptr);               // (a, b) -> list

  // --- Equality ---
  DECL("rt_equal_p", i32, ptr, ptr);
  DECL("rt_lisp_equal_p", i32, ptr, ptr);

  // --- Unboxing ---
  DECL("rt_unbox_int", i64, ptr);
  DECL("rt_unbox_float", dbl, ptr);
  DECL("rt_unbox_char", i8, ptr);
  DECL("rt_unbox_string", ptr, ptr);
  DECL("rt_unbox_list", ptr, ptr);
  DECL("rt_unbox_opaque", ptr, ptr);
  DECL("rt_value_is_nil", i32, ptr);
  DECL("rt_value_is_nil_or_empty_list", i32, ptr);
  DECL("rt_value_truthy", i32, ptr);
  DECL("rt_print_value_newline", void_t, ptr);

  // --- Value construction ---
  DECL("rt_value_int", ptr, i64);
  DECL("rt_value_bool", ptr, i32);
  DECL("rt_value_float", ptr, dbl);
  DECL("rt_value_char", ptr, i8);
  DECL("rt_value_string", ptr, ptr);
  DECL("rt_value_string_take", ptr, ptr);
  DECL("rt_value_symbol", ptr, ptr);
  DECL("rt_value_keyword", ptr, ptr);
  DECL("rt_value_list", ptr, ptr);
  DECL0("rt_value_nil", ptr);
  DECL("rt_value_thunk", ptr, ptr);
  DECL("rt_value_proof", ptr, ptr);
  DECL("rt_value_binding", ptr, ptr, ptr, ptr);
  DECL("rt_binding_get", ptr, ptr, ptr, ptr);

  // --- Ratio ---
  DECL("rt_value_ratio", ptr, i64, i64);
  DECL("rt_ratio_from_int", ptr, i64);
  DECL("rt_ratio_add", ptr, ptr, ptr);
  DECL("rt_ratio_sub", ptr, ptr, ptr);
  DECL("rt_ratio_mul", ptr, ptr, ptr);
  DECL("rt_ratio_div", ptr, ptr, ptr);
  DECL("rt_ratio_to_int", i64, ptr);
  DECL("rt_ratio_to_float", dbl, ptr);

  // --- Array ---
  DECL("rt_value_array", ptr, i64);
  DECL("rt_value_opaque", ptr, ptr);
  DECL("rt_array_set", void_t, ptr, i64, ptr);
  DECL("rt_array_get", ptr, ptr, i64);
  DECL("rt_array_length", i64, ptr);

  // --- Set ---
  DECL0("rt_set_new", ptr);
  DECL("rt_set_from_predicate", ptr, ptr);
  DECL("rt_set_of", ptr, ptr, i64);
  DECL("rt_set_from_list", ptr, ptr);
  DECL("rt_set_from_array", ptr, ptr);
  DECL("rt_set_contains", i32, ptr, ptr);
  DECL("rt_set_conj", ptr, ptr, ptr);
  DECL("rt_set_disj", ptr, ptr, ptr);
  DECL("rt_set_conj_mut", ptr, ptr, ptr);
  DECL("rt_set_disj_mut", ptr, ptr, ptr);
  DECL("rt_set_get", ptr, ptr, ptr);
  DECL("rt_set_count", i64, ptr);
  DECL("rt_set_seq", ptr, ptr);
  DECL("rt_set_range", ptr, i64, i64, i64, i32);
  DECL("rt_value_set", ptr, ptr);
  DECL("rt_unbox_set", ptr, ptr);
  DECL("rt_set_foldl", ptr, ptr, ptr, ptr, ptr); /* set, init, env, fn */
  DECL("rt_set_map", ptr, ptr, ptr, ptr);        /* set, env, fn */
  DECL("rt_set_filter", ptr, ptr, ptr, ptr);     /* set, env, pred */

  // --- Map ---
  DECL0("rt_map_new", ptr);
  DECL("rt_map_assoc", ptr, ptr, ptr, ptr);
  DECL("rt_map_assoc_mut", ptr, ptr, ptr, ptr);
  DECL("rt_map_dissoc", ptr, ptr, ptr);
  DECL("rt_map_dissoc_mut", ptr, ptr, ptr);
  DECL("rt_map_get", ptr, ptr, ptr, ptr);
  DECL("rt_map_contains", i32, ptr, ptr);
  DECL("rt_map_find", ptr, ptr, ptr);
  DECL("rt_map_count", i64, ptr);
  DECL("rt_map_keys", ptr, ptr);
  DECL("rt_map_vals", ptr, ptr);
  DECL("rt_map_merge", ptr, ptr, ptr);
  DECL("rt_value_map", ptr, ptr);
  DECL("rt_unbox_map", ptr, ptr);

  // --- Print ---
  DECL("rt_print_value", void_t, ptr);
  DECL("rt_print_int_grouped", void_t, i64, i32);
  DECL("rt_print_uint_grouped", void_t, i64, i32);
  DECL("rt_print_list", void_t, ptr);

  // --- String & Array Helpers ---
  DECL("rt_string_concat", ptr, ptr, ptr);
  DECL("rt_char_string", ptr, i64);
  DECL("rt_int_to_string", ptr, i64);
  DECL("rt_arr_concat", ptr, ptr, i64, ptr, i64, i64);
  DECL("rt_coll_wrap", ptr, ptr, ptr);
  DECL("rt_coll_empty", ptr, ptr);
  DECL("rt_coll_concat", ptr, ptr, ptr);
  DECL("rt_coll_prepend", ptr, ptr, ptr);
  DECL("rt_lisp_append", ptr, ptr, ptr);
  DECL("rt_coll_lazy_cons", ptr, ptr, ptr);
  DECL("rt_coll_drop", ptr, ptr, i64);
  DECL("rt_coll_count", i64, ptr);
  DECL("rt_coll_contains", i32, ptr, ptr);
  DECL("rt_coll_starts_with", i32, ptr, ptr);
  DECL("rt_coll_ends_with", i32, ptr, ptr);
  DECL("rt_coll_is_empty", i32, ptr);

  // --- Assert ---
  {
    LLVMTypeRef ft = LLVMFunctionType(void_t, &ptr, 1, 0);
    LLVMAddFunction(ctx->module, "__monad_assert_fail", ft);
  }

#undef DECL
#undef DECL0
}

LLVMValueRef get_rt_string_take(CodegenContext *ctx) {
  LLVMValueRef fn = LLVMGetNamedFunction(ctx->module, "rt_string_take");
  if (!fn) {
    LLVMTypeRef ptr = LLVMPointerType(LLVMInt8TypeInContext(ctx->context), 0);
    LLVMTypeRef i64 = LLVMInt64TypeInContext(ctx->context);
    LLVMTypeRef args[] = {ptr, i64};
    LLVMTypeRef ft = LLVMFunctionType(ptr, args, 2, 0);
    fn = LLVMAddFunction(ctx->module, "rt_string_take", ft);
  }
  return fn;
}

LLVMValueRef get_rt_string_drop(CodegenContext *ctx) {
  LLVMValueRef fn = LLVMGetNamedFunction(ctx->module, "rt_string_drop");
  if (!fn) {
    LLVMTypeRef ptr = LLVMPointerType(LLVMInt8TypeInContext(ctx->context), 0);
    LLVMTypeRef i64 = LLVMInt64TypeInContext(ctx->context);
    LLVMTypeRef args[] = {ptr, i64};
    LLVMTypeRef ft = LLVMFunctionType(ptr, args, 2, 0);
    fn = LLVMAddFunction(ctx->module, "rt_string_drop", ft);
  }
  return fn;
}

LLVMValueRef get_rt_string_byte(CodegenContext *ctx) {
  LLVMValueRef fn = LLVMGetNamedFunction(ctx->module, "rt_string_byte");
  if (!fn) {
    LLVMTypeRef ptr = LLVMPointerType(LLVMInt8TypeInContext(ctx->context), 0);
    LLVMTypeRef i64 = LLVMInt64TypeInContext(ctx->context);
    LLVMTypeRef args[] = {ptr, i64};
    LLVMTypeRef ft = LLVMFunctionType(i64, args, 2, 0);
    fn = LLVMAddFunction(ctx->module, "rt_string_byte", ft);
  }
  return fn;
}

LLVMValueRef get_rt_char_string(CodegenContext *ctx) {
  LLVMValueRef fn = LLVMGetNamedFunction(ctx->module, "rt_char_string");
  if (!fn) {
    LLVMTypeRef ptr = LLVMPointerType(LLVMInt8TypeInContext(ctx->context), 0);
    LLVMTypeRef i64 = LLVMInt64TypeInContext(ctx->context);
    LLVMTypeRef ft = LLVMFunctionType(ptr, &i64, 1, 0);
    fn = LLVMAddFunction(ctx->module, "rt_char_string", ft);
  }
  return fn;
}

LLVMValueRef get_rt_int_to_string(CodegenContext *ctx) {
  LLVMValueRef fn = LLVMGetNamedFunction(ctx->module, "rt_int_to_string");
  if (!fn) {
    LLVMTypeRef ptr = LLVMPointerType(LLVMInt8TypeInContext(ctx->context), 0);
    LLVMTypeRef i64 = LLVMInt64TypeInContext(ctx->context);
    LLVMTypeRef ft = LLVMFunctionType(ptr, &i64, 1, 0);
    fn = LLVMAddFunction(ctx->module, "rt_int_to_string", ft);
  }
  return fn;
}

///  GET_RUNTIME_FUNCTION macro + definitions

#define GET_RUNTIME_FUNCTION(name)                                             \
  LLVMValueRef get_##name(CodegenContext *ctx) {                               \
    LLVMValueRef fn = LLVMGetNamedFunction(ctx->module, #name);                \
    if (!fn) {                                                                 \
      (void)mon_diag_emit(                                                     \
          stderr, NULL, MON_DIAG_INTERNAL_RUNTIME_FUNCTION_MISSING, NULL, 0,   \
          0, 0, 0, "required runtime function " #name " is not defined");      \
      exit(1);                                                                 \
    }                                                                          \
    return fn;                                                                 \
  }

GET_RUNTIME_FUNCTION(rt_thunk_of_value)
GET_RUNTIME_FUNCTION(rt_thunk_create)
GET_RUNTIME_FUNCTION(rt_force)

GET_RUNTIME_FUNCTION(rt_list_new)
GET_RUNTIME_FUNCTION(rt_list_empty)
GET_RUNTIME_FUNCTION(rt_list_lazy_cons)
GET_RUNTIME_FUNCTION(rt_list_cons)
GET_RUNTIME_FUNCTION(rt_list_is_empty_list)
GET_RUNTIME_FUNCTION(rt_is_pair)

LLVMValueRef get_rt_list_is_empty(CodegenContext *ctx) {
  LLVMValueRef fn = LLVMGetNamedFunction(ctx->module, "rt_list_is_empty_list");
  if (!fn) {
    (void)mon_diag_emit(
        stderr, NULL, MON_DIAG_INTERNAL_RUNTIME_FUNCTION_MISSING, NULL, 0, 0, 0,
        0, "required runtime function rt_list_is_empty_list is not defined");
    exit(1);
  }
  return fn;
}

GET_RUNTIME_FUNCTION(rt_ast_to_runtime_value)

GET_RUNTIME_FUNCTION(rt_value_closure)
GET_RUNTIME_FUNCTION(rt_value_closure_named)
GET_RUNTIME_FUNCTION(rt_value_closure_with_context)
GET_RUNTIME_FUNCTION(rt_value_closure_with_context_named)
GET_RUNTIME_FUNCTION(rt_closure_calln)
GET_RUNTIME_FUNCTION(rt_closure_get_fn_ptr)

GET_RUNTIME_FUNCTION(rt_list_car)
GET_RUNTIME_FUNCTION(rt_list_cdr)
GET_RUNTIME_FUNCTION(rt_list_cdr_value)
GET_RUNTIME_FUNCTION(rt_value_cons)
GET_RUNTIME_FUNCTION(rt_lisp_string_ref)
GET_RUNTIME_FUNCTION(rt_lisp_compare)
GET_RUNTIME_FUNCTION(rt_lisp_string_length)
GET_RUNTIME_FUNCTION(rt_lisp_character_string)
GET_RUNTIME_FUNCTION(rt_lisp_to_string)
GET_RUNTIME_FUNCTION(rt_lisp_make_string)
GET_RUNTIME_FUNCTION(rt_list_nth)
GET_RUNTIME_FUNCTION(rt_list_length)
GET_RUNTIME_FUNCTION(rt_list_append)
GET_RUNTIME_FUNCTION(rt_list_append_lists)
GET_RUNTIME_FUNCTION(rt_list_copy)
GET_RUNTIME_FUNCTION(rt_make_list)

GET_RUNTIME_FUNCTION(rt_list_range)
GET_RUNTIME_FUNCTION(rt_list_from)
GET_RUNTIME_FUNCTION(rt_list_from_step)
GET_RUNTIME_FUNCTION(rt_list_take)
GET_RUNTIME_FUNCTION(rt_list_drop)

static LLVMValueRef equality_function(CodegenContext *ctx, const char *name) {
  LLVMValueRef function = LLVMGetNamedFunction(ctx->module, name);
  if (!function) {
    (void)mon_diag_emit(stderr, NULL, MON_DIAG_INTERNAL_RUNTIME_FUNCTION_MISSING,
                        NULL, 0, 0, 0, 0,
                        "a required runtime equality function is not defined");
    exit(1);
  }
  return function;
}

LLVMValueRef get_rt_equal_p(CodegenContext *ctx) {
  return ctx->lisp_semantics ? equality_function(ctx, "rt_lisp_equal_p")
                             : equality_function(ctx, "rt_equal_p");
}

GET_RUNTIME_FUNCTION(rt_unbox_int)
GET_RUNTIME_FUNCTION(rt_unbox_float)
GET_RUNTIME_FUNCTION(rt_unbox_char)
GET_RUNTIME_FUNCTION(rt_unbox_string)
GET_RUNTIME_FUNCTION(rt_unbox_list)
GET_RUNTIME_FUNCTION(rt_value_is_nil)
GET_RUNTIME_FUNCTION(rt_value_is_nil_or_empty_list)
GET_RUNTIME_FUNCTION(rt_value_truthy)
GET_RUNTIME_FUNCTION(rt_print_value_newline)

GET_RUNTIME_FUNCTION(rt_value_int)
GET_RUNTIME_FUNCTION(rt_value_bool)
GET_RUNTIME_FUNCTION(rt_value_float)
GET_RUNTIME_FUNCTION(rt_value_char)
GET_RUNTIME_FUNCTION(rt_value_string)
GET_RUNTIME_FUNCTION(rt_value_string_take)
GET_RUNTIME_FUNCTION(rt_value_symbol)
GET_RUNTIME_FUNCTION(rt_value_keyword)
GET_RUNTIME_FUNCTION(rt_value_list)
GET_RUNTIME_FUNCTION(rt_value_nil)
GET_RUNTIME_FUNCTION(rt_value_thunk)
GET_RUNTIME_FUNCTION(rt_value_proof)
GET_RUNTIME_FUNCTION(rt_value_binding)
GET_RUNTIME_FUNCTION(rt_binding_get)

GET_RUNTIME_FUNCTION(rt_print_value)
GET_RUNTIME_FUNCTION(rt_print_int_grouped)
GET_RUNTIME_FUNCTION(rt_print_uint_grouped)
GET_RUNTIME_FUNCTION(rt_print_list)

GET_RUNTIME_FUNCTION(rt_value_ratio)
GET_RUNTIME_FUNCTION(rt_ratio_from_int)
GET_RUNTIME_FUNCTION(rt_ratio_add)
GET_RUNTIME_FUNCTION(rt_ratio_sub)
GET_RUNTIME_FUNCTION(rt_ratio_mul)
GET_RUNTIME_FUNCTION(rt_ratio_div)
GET_RUNTIME_FUNCTION(rt_ratio_to_int)
GET_RUNTIME_FUNCTION(rt_ratio_to_float)

GET_RUNTIME_FUNCTION(rt_value_array)
GET_RUNTIME_FUNCTION(rt_value_opaque)
GET_RUNTIME_FUNCTION(rt_unbox_opaque)
GET_RUNTIME_FUNCTION(rt_array_set)
GET_RUNTIME_FUNCTION(rt_array_get)
GET_RUNTIME_FUNCTION(rt_array_length)

GET_RUNTIME_FUNCTION(rt_list_map)
GET_RUNTIME_FUNCTION(__rt_coll_map_closure)
GET_RUNTIME_FUNCTION(rt_list_foldl)
GET_RUNTIME_FUNCTION(rt_list_foldr)
GET_RUNTIME_FUNCTION(rt_list_filter)
GET_RUNTIME_FUNCTION(rt_list_zip)
GET_RUNTIME_FUNCTION(rt_list_zipwith)

GET_RUNTIME_FUNCTION(rt_set_new)
GET_RUNTIME_FUNCTION(rt_set_from_predicate)
GET_RUNTIME_FUNCTION(rt_set_of)
GET_RUNTIME_FUNCTION(rt_set_from_list)
GET_RUNTIME_FUNCTION(rt_set_from_array)
GET_RUNTIME_FUNCTION(rt_set_contains)
GET_RUNTIME_FUNCTION(rt_set_conj)
GET_RUNTIME_FUNCTION(rt_set_disj)
GET_RUNTIME_FUNCTION(rt_set_conj_mut)
GET_RUNTIME_FUNCTION(rt_set_disj_mut)
GET_RUNTIME_FUNCTION(rt_set_get)
GET_RUNTIME_FUNCTION(rt_set_count)
GET_RUNTIME_FUNCTION(rt_set_seq)
GET_RUNTIME_FUNCTION(rt_set_range)
GET_RUNTIME_FUNCTION(rt_value_set)
GET_RUNTIME_FUNCTION(rt_unbox_set)
GET_RUNTIME_FUNCTION(rt_set_foldl)
GET_RUNTIME_FUNCTION(rt_set_map)
GET_RUNTIME_FUNCTION(rt_set_filter)
GET_RUNTIME_FUNCTION(rt_map_new)
GET_RUNTIME_FUNCTION(rt_map_assoc)
GET_RUNTIME_FUNCTION(rt_map_assoc_mut)
GET_RUNTIME_FUNCTION(rt_map_dissoc)
GET_RUNTIME_FUNCTION(rt_map_dissoc_mut)
GET_RUNTIME_FUNCTION(rt_map_get)
GET_RUNTIME_FUNCTION(rt_map_contains)
GET_RUNTIME_FUNCTION(rt_map_find)
GET_RUNTIME_FUNCTION(rt_map_count)
GET_RUNTIME_FUNCTION(rt_map_keys)
GET_RUNTIME_FUNCTION(rt_map_vals)
GET_RUNTIME_FUNCTION(rt_map_merge)
GET_RUNTIME_FUNCTION(rt_value_map)
GET_RUNTIME_FUNCTION(rt_unbox_map)

GET_RUNTIME_FUNCTION(rt_string_concat)
GET_RUNTIME_FUNCTION(rt_arr_concat)
GET_RUNTIME_FUNCTION(rt_coll_wrap)
GET_RUNTIME_FUNCTION(rt_coll_empty)
GET_RUNTIME_FUNCTION(rt_coll_concat)
GET_RUNTIME_FUNCTION(rt_coll_prepend)
GET_RUNTIME_FUNCTION(rt_lisp_append)
GET_RUNTIME_FUNCTION(rt_coll_lazy_cons)
GET_RUNTIME_FUNCTION(rt_coll_drop)
GET_RUNTIME_FUNCTION(rt_coll_count)
GET_RUNTIME_FUNCTION(rt_coll_contains)
GET_RUNTIME_FUNCTION(rt_coll_starts_with)
GET_RUNTIME_FUNCTION(rt_coll_ends_with)
GET_RUNTIME_FUNCTION(rt_coll_is_empty)

LLVMValueRef get___monad_runtime_error(CodegenContext *ctx) {
  LLVMValueRef fn = LLVMGetNamedFunction(ctx->module, "__monad_runtime_error");
  if (!fn) {
    LLVMTypeRef ptr_t = LLVMPointerType(LLVMInt8TypeInContext(ctx->context), 0);
    LLVMTypeRef i64_t = LLVMInt64TypeInContext(ctx->context);
    LLVMTypeRef params[] = {ptr_t, i64_t, i64_t, ptr_t};
    LLVMTypeRef ft =
        LLVMFunctionType(LLVMVoidTypeInContext(ctx->context), params, 4, 0);
    fn = LLVMAddFunction(ctx->module, "__monad_runtime_error", ft);
    LLVMSetLinkage(fn, LLVMExternalLinkage);
  }
  return fn;
}

LLVMValueRef get___print_i128(CodegenContext *ctx) {
  LLVMValueRef fn = LLVMGetNamedFunction(ctx->module, "__print_i128");
  if (!fn) {
    LLVMTypeRef i128 = LLVMInt128TypeInContext(ctx->context);
    LLVMTypeRef ft =
        LLVMFunctionType(LLVMVoidTypeInContext(ctx->context), &i128, 1, 0);
    fn = LLVMAddFunction(ctx->module, "__print_i128", ft);
    LLVMSetLinkage(fn, LLVMExternalLinkage);
  }
  return fn;
}

LLVMValueRef get___print_u128(CodegenContext *ctx) {
  LLVMValueRef fn = LLVMGetNamedFunction(ctx->module, "__print_u128");
  if (!fn) {
    LLVMTypeRef i128 = LLVMInt128TypeInContext(ctx->context);
    LLVMTypeRef ft =
        LLVMFunctionType(LLVMVoidTypeInContext(ctx->context), &i128, 1, 0);
    fn = LLVMAddFunction(ctx->module, "__print_u128", ft);
    LLVMSetLinkage(fn, LLVMExternalLinkage);
  }
  return fn;
}

LLVMTypeRef get_rt_value_type(CodegenContext *ctx) {
  return LLVMPointerType(LLVMInt8TypeInContext(ctx->context), 0);
}

LLVMTypeRef get_rt_list_type(CodegenContext *ctx) {
  return LLVMPointerType(LLVMInt8TypeInContext(ctx->context), 0);
}
