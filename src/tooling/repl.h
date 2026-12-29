#ifndef REPL_H
#define REPL_H

#include "codegen.h"
#include "compiler_diagnostic.h"
#include "embed/include/monad/compiler.h"
#include "env.h"
#include "infer.h"
#include "module.h"
#include <llvm-c/LLJIT.h>
#include <llvm-c/Orc.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

typedef struct RuntimeValue RuntimeValue;
typedef struct ReplClosureEnvSlot ReplClosureEnvSlot;

typedef struct {
  LLVMOrcLLJITRef jit;             // persistent ORC LLJIT across expressions
  LLVMOrcJITDylibRef jd;           // main JITDylib owned by jit
  LLVMOrcThreadSafeContextRef tsc; // owns the LLVM context used by modules
  CodegenContext cg;               // module/builder replaced per expr
  unsigned int expr_count;
  InferEnv *infer_env; // persistent HM type environment
  TypesPersistentState
      *types_state; // aliases/refinements/finite types across inputs
  void *reload_forms;
  size_t reload_form_count;
  char *reload_source_path;
  bool suppress_result_output;
  bool core_init_failed;
  /* Keep asynchronous backend failures at the embedding boundary instead
   * of letting LLVM's default ORC reporter print implementation details. */
  char backend_error[4096];
  bool backend_error_pending;
  char last_diagnostic[4096];
  /* Immutable observation, not a QTT proof. Strings remain owned until the
   * next evaluation/error or disposal; hosts must copy before reentry.
   * severity is the policy-resolved severity; code retains registry identity.
   */
  monad_compiler_diagnostic_t diagnostic;
  char *diagnostic_source;
  char *diagnostic_message;
  char *diagnostic_output;
  bool batch_active;
  bool batch_failed;
  bool batch_ran; // its code started, so it must not be evaluated again
  char **batch_globals; // variables the open batch defines
  size_t batch_global_count;
  uint8_t jit_cache_build_fingerprint[32];
  uint8_t jit_cache_source_fingerprint[32];
  uint8_t jit_cache_object_fingerprint[32];
  uint8_t jit_cache_pending_fingerprint[32];
  bool jit_cache_build_fingerprint_valid;
  bool jit_cache_source_fingerprint_valid;
  bool jit_cache_object_fingerprint_valid;
  bool jit_cache_pending_fingerprint_valid;
  char jit_cache_pending_path[4096];
  ReplClosureEnvSlot *closure_env_slots;
  /* Retain printed LLVM IR for the `:ir' command.  Embedded hosts have no
   * such command and skip the cost. */
  bool keep_ir;
} REPLContext;

/* Observation points used to build and load a baked live image
 * (live_image.h).  Every member is optional. */
typedef struct ReplImageHooks {
  void *context;
  /* Frontend-only replay: submitted code is analysed but not emitted or run. */
  bool replaying;
  /* Shared library that already holds the machine code of replayed forms. */
  const char *library;
  void (*module)(void *context, const char *library, const char *initializer);
  /* A verified top-level module, before it is compiled and run. */
  void (*code)(void *context, REPLContext *repl, LLVMModuleRef module,
               const char *wrapper);
} ReplImageHooks;

#define REPL_GLOBAL_CELL_SIZE 16u
#define REPL_ADAPTER_NAME_SIZE 64u

void repl_set_image_hooks(const ReplImageHooks *hooks);
/* Prepare CTX to run image code before, or without, a compiler. */
void repl_init_native(REPLContext *ctx);
void repl_reset_diagnostic(REPLContext *ctx);
/* Release what no global or host object refers to.  Has no effect while an
 * evaluation or a callback is running. */
void repl_collect(void);
bool repl_run_native(REPLContext *ctx, void (*wrapper)(void),
                     const char *source_name);
/* True exactly once per library and process. */
bool repl_note_module_initialized(const char *path);
void repl_sequence(const REPLContext *ctx, unsigned int *expression,
                   unsigned int *wrapper);
void repl_set_sequence(REPLContext *ctx, unsigned int expression,
                       unsigned int wrapper);
/* The caller owns the returned module. */
LLVMModuleRef
repl_emit_native_adapters(REPLContext *ctx, EnvEntry *const *entries,
                               size_t count, const char *module_name,
                               char (*names)[REPL_ADAPTER_NAME_SIZE]);

/* Persistent storage of top-level values.  KIND is a TypeKind. */
bool repl_adopt_global_cell(const char *name, void *address, size_t size,
                            int kind);
size_t repl_global_cell_count(void);
bool repl_global_cell(size_t index, const char **name, void **address,
                      size_t *size, int *kind);
size_t repl_global_cell_type_size(Type *type);
bool repl_box_global_cell(const void *address, size_t size, int kind,
                          RuntimeValue **value);
bool repl_assign_global_cell(void *address, size_t size, int kind,
                             RuntimeValue *value);
/* Linker name of the cell holding a publication's host context. */
void repl_closure_environment_symbol(const char *name, const char *symbol,
                                     char *result, size_t capacity);
/* MonadLiveScalarKind of a cell, or zero. */
int repl_scalar_cell_kind(int kind);
/* As above, and MONAD_LIVE_SCALAR_BOXED for a cell that holds a value. */
int repl_cell_kind(int kind);

void repl_init(REPLContext *ctx);
void repl_init_with_policy(REPLContext *ctx,
                           const MonDiagnosticPolicy *diagnostic_policy);
/* Initialize an evaluator embedded in a host that owns process signals.
 * Unlike repl_init, this does not replace the host's SIGINT handler. */
void repl_init_embedded(REPLContext *ctx);
/* Initialize an embedded evaluator without importing or compiling Monad core.
 */
void repl_init_embedded_without_core(REPLContext *ctx);
bool repl_core_loading_disabled(void);
void repl_dispose(REPLContext *ctx);
bool repl_eval_line(REPLContext *ctx, const char *line);
/* Evaluate one complete source unit while preserving its module/file identity
 * in parser, inference, JIT, and runtime diagnostics. */
bool repl_eval_source(REPLContext *ctx, const char *source,
                      const char *source_name);
/* Compile a sequence of complete REPL forms into one live-image module and
 * commit it atomically.  Forms are still parsed/evaluated one at a time so
 * syntax transformers and Wisp arities become visible to the next form, but
 * LLVM/ORC verification and materialization happen once at commit. */
bool repl_eval_batch_begin(REPLContext *ctx);
bool repl_eval_batch_end(REPLContext *ctx, bool commit);
const char *repl_last_diagnostic(const REPLContext *ctx);
bool repl_binding_runtime_value(REPLContext *ctx, const char *name,
                                RuntimeValue **value);
bool repl_binding_runtime_scalar(REPLContext *ctx, const char *name,
                                 const void **address, size_t *size, int *kind);
/* Replace the storage owned by a live top-level value cell.  On success the
 * RuntimeValue becomes owned by the persistent REPL image; callers must not
 * free it.  This is intentionally separate from evaluating a `set!' form so
 * embedding hosts can update one image without introducing a second binding. */
bool repl_binding_runtime_set(REPLContext *ctx, const char *name,
                              RuntimeValue *value);
bool repl_publish_external_global(REPLContext *ctx, const char *name,
                                  const char *symbol, const char *type_name,
                                  void *address);
bool repl_publish_external_function(REPLContext *ctx, const char *name,
                                    const char *symbol, const char *scheme,
                                    void *address, bool closure_abi);
bool repl_publish_external_function_with_context(
    REPLContext *ctx, const char *name, const char *symbol, const char *scheme,
    void *address, void *closure_env, bool closure_abi);
/* Contain a compiled language error at a live callback boundary. This does
 * not catch signals or resume an unwound continuation. RESULT is borrowed
 * from the runtime; LAST_DIAGNOSTIC is owned by CTX until the next operation.
 */
void repl_raise_language_error(const char *message);
bool repl_call_closure_guarded(REPLContext *ctx, RuntimeValue *closure,
                               int argc, RuntimeValue **argv,
                               RuntimeValue **result);

int repl_run(const MonDiagnosticPolicy *diagnostic_policy);
int repl_attach(uint64_t pid, const MonDiagnosticPolicy *diagnostic_policy);
int repl_connect(const char *target,
                 const MonDiagnosticPolicy *diagnostic_policy);

char **repl_completion(const char *text, int start, int end);
char *repl_completion_generator(const char *text, int state);

/*
 * Implemented in main.c — runs compile_one() on the module named by `imp`,
 * then calls declare_externals() to inject its exports into ctx->env.
 * Returns true on success.
 */
bool repl_compile_module(CodegenContext *ctx, ImportDecl *imp);
const char **repl_get_compiled_obj_paths(void);
/* Borrowed paths in a caller-freed, NULL-terminated array. */
const char **repl_get_compiled_source_paths(void);
/* Returns the -l flags for the C headers the compiled modules include. */
const char *monad_ffi_link_flags(void);

#endif
