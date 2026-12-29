#include "live_eval.h"
#include "compiler_diagnostic.h"
#include "infer.h"
#include "tooling/live_image.h"
#include "tooling/repl.h"
#include "wisp.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

struct MonadLiveEvaluator {
  REPLContext repl;
  MonadLiveImage *image;
  /* The image still answers for the compiler.  Cleared by the first
   * operation it does not contain. */
  bool native;
  MonadLiveRecorder *recorder;
};

static MonadLiveEvaluator *
monad_live_evaluator_create_internal(bool disable_core, bool record) {
  MonadLiveEvaluator *evaluator = calloc(1, sizeof(*evaluator));
  if (!evaluator)
    return NULL;
  if (record && !(evaluator->recorder = monad_live_recorder_create())) {
    free(evaluator);
    return NULL;
  }
  /* The editor loads one .mon form at a time, but Syntax transformers are
   * intentionally image-global: a macro definition must remain available
   * when the next module form is evaluated. */
  wisp_set_preserve_macros(true);
  if (disable_core)
    repl_init_embedded_without_core(&evaluator->repl);
  else
    repl_init_embedded(&evaluator->repl);
  if (!disable_core && evaluator->repl.core_init_failed) {
    monad_live_evaluator_destroy(evaluator);
    return NULL;
  }
  if (evaluator->recorder)
    monad_live_recorder_boot(evaluator->recorder, &evaluator->repl);
  return evaluator;
}

MonadLiveEvaluator *monad_live_evaluator_create(void) {
  return monad_live_evaluator_create_internal(false, false);
}

MonadLiveEvaluator *monad_live_evaluator_create_without_core(void) {
  return monad_live_evaluator_create_internal(true, false);
}

MonadLiveEvaluator *monad_live_evaluator_create_recording(void) {
  return monad_live_evaluator_create_internal(false, true);
}

MonadLiveEvaluator *
monad_live_evaluator_create_from_image(const char *path, const char *host_id) {
  MonadLiveEvaluator *evaluator = calloc(1, sizeof(*evaluator));
  if (!evaluator)
    return NULL;
  repl_init_native(&evaluator->repl);
  evaluator->image = monad_live_image_open(path, host_id, &evaluator->repl);
  if (!evaluator->image) {
    free(evaluator);
    return NULL;
  }
  evaluator->native = true;
  rt_set_allocation(RT_ALLOCATE_COLLECTED);
  return evaluator;
}

bool monad_live_evaluator_write_image(MonadLiveEvaluator *evaluator,
                                      const char *path, const char *host_id) {
  return evaluator && evaluator->recorder &&
         monad_live_recorder_write(evaluator->recorder, &evaluator->repl, path,
                                   host_id);
}

bool monad_live_evaluator_is_native(const MonadLiveEvaluator *evaluator) {
  return evaluator && evaluator->native;
}

void monad_live_evaluator_prepare_compiler(MonadLiveEvaluator *evaluator) {
  if (!evaluator || !evaluator->native)
    return;
  evaluator->native = false;
  monad_live_image_hydrate(evaluator->image, &evaluator->repl);
}

void monad_live_evaluator_destroy(MonadLiveEvaluator *evaluator) {
  if (!evaluator)
    return;
  if (evaluator->native)
    repl_reset_diagnostic(&evaluator->repl);
  else
    repl_dispose(&evaluator->repl);
  monad_live_image_close(evaluator->image);
  monad_live_recorder_destroy(evaluator->recorder);
  free(evaluator);
}

/* Result visibility belongs to the submitted form.  An interactive evaluation
 * nested inside a quiet one must still print, and the outer form keeps its own
 * policy when the inner one returns. */
static bool live_run(MonadLiveEvaluator *evaluator, const char *source,
                     const char *source_name, bool quiet) {
  if (!evaluator || !source)
    return false;
  if (!source_name)
    source_name = "<input>";
  if (evaluator->native) {
    MonadLiveImageStatus status = monad_live_image_run(
        evaluator->image, &evaluator->repl, source, source_name, quiet);
    if (status != MONAD_LIVE_IMAGE_DIFFERS)
      return status == MONAD_LIVE_IMAGE_OK;
    monad_live_evaluator_prepare_compiler(evaluator);
  }
  MonadLiveRecorder *recorder = evaluator->recorder;
  bool in_batch = evaluator->repl.batch_active;
  size_t token = recorder && !in_batch
                     ? monad_live_recorder_run_begin(recorder, &evaluator->repl,
                                                     source, source_name, quiet)
                     : 0;
  bool outer = evaluator->repl.suppress_result_output;
  evaluator->repl.suppress_result_output = quiet;
  bool ok = repl_eval_source(&evaluator->repl, source, source_name);
  evaluator->repl.suppress_result_output = outer;
  if (recorder && in_batch)
    monad_live_recorder_batch_form(recorder, source, source_name, quiet, ok);
  else if (recorder)
    monad_live_recorder_run_end(recorder, token, ok);
  return ok;
}

bool monad_live_evaluator_run(MonadLiveEvaluator *evaluator,
                              const char *source) {
  return live_run(evaluator, source, "<input>", false);
}

bool monad_live_evaluator_run_quiet(MonadLiveEvaluator *evaluator,
                                    const char *source) {
  return live_run(evaluator, source, "<input>", true);
}

bool monad_live_evaluator_run_named(MonadLiveEvaluator *evaluator,
                                    const char *source,
                                    const char *source_name) {
  return live_run(evaluator, source, source_name, false);
}

bool monad_live_evaluator_run_named_quiet(MonadLiveEvaluator *evaluator,
                                          const char *source,
                                          const char *source_name) {
  return live_run(evaluator, source, source_name, true);
}

bool monad_live_evaluator_batch_begin(MonadLiveEvaluator *evaluator) {
  if (!evaluator)
    return false;
  if (evaluator->native) {
    if (monad_live_image_batch_open(evaluator->image))
      return false;
    if (monad_live_image_batch_begin(evaluator->image))
      return true;
    monad_live_evaluator_prepare_compiler(evaluator);
  }
  if (evaluator->repl.batch_active)
    return false;
  if (evaluator->recorder)
    monad_live_recorder_batch_begin(evaluator->recorder, &evaluator->repl);
  return repl_eval_batch_begin(&evaluator->repl);
}

bool monad_live_evaluator_batch_end(MonadLiveEvaluator *evaluator,
                                    bool commit) {
  if (!evaluator)
    return false;
  if (evaluator->native) {
    if (!monad_live_image_batch_open(evaluator->image))
      return false;
    MonadLiveImageStatus status = monad_live_image_batch_end(
        evaluator->image, &evaluator->repl, commit);
    if (status != MONAD_LIVE_IMAGE_DIFFERS)
      return status == MONAD_LIVE_IMAGE_OK;
    monad_live_evaluator_prepare_compiler(evaluator);
  }
  MonadLiveRecorder *recorder = evaluator->recorder;
  size_t token =
      recorder ? monad_live_recorder_batch_commit(recorder, commit) : 0;
  bool ok = repl_eval_batch_end(&evaluator->repl, commit);
  if (recorder)
    monad_live_recorder_run_end(recorder, token, ok);
  return ok;
}

bool monad_live_evaluator_batch_ran(const MonadLiveEvaluator *evaluator) {
  return evaluator && (evaluator->native || evaluator->repl.batch_ran);
}

void monad_live_evaluator_hold_diagnostics(MonadLiveEvaluator *evaluator) {
  if (evaluator)
    mon_diag_hold();
}

void monad_live_evaluator_release_diagnostics(MonadLiveEvaluator *evaluator,
                                              bool emit) {
  if (evaluator)
    mon_diag_release(emit);
}

const char *
monad_live_evaluator_last_diagnostic(const MonadLiveEvaluator *evaluator) {
  return evaluator ? repl_last_diagnostic(&evaluator->repl) : NULL;
}

const monad_compiler_diagnostic_t *
monad_live_evaluator_diagnostic(const MonadLiveEvaluator *evaluator) {
  return evaluator && evaluator->repl.diagnostic.message
             ? &evaluator->repl.diagnostic
             : NULL;
}
const char *
monad_live_evaluator_diagnostic_output(const MonadLiveEvaluator *evaluator) {
  return evaluator ? evaluator->repl.diagnostic_output : NULL;
}

bool monad_live_evaluator_include(MonadLiveEvaluator *evaluator,
                                  const char *header, bool system_include) {
  if (!evaluator || !header || !*header)
    return false;
  size_t size = strlen(header) + 16;
  char *source = malloc(size);
  if (!source)
    return false;
  snprintf(source, size, system_include ? "include <%s>" : "include \"%s\"",
           header);
  bool ok = live_run(evaluator, source, "<input>",
                     evaluator->repl.suppress_result_output);
  free(source);
  return ok;
}

bool monad_live_evaluator_global(MonadLiveEvaluator *evaluator,
                                 const char *name, const char *symbol,
                                 const char *type, void *address) {
  if (!evaluator)
    return false;
  monad_live_evaluator_prepare_compiler(evaluator);
  if (!repl_publish_external_global(&evaluator->repl, name, symbol, type,
                                    address))
    return false;
  if (evaluator->recorder)
    monad_live_recorder_publish(evaluator->recorder, &evaluator->repl, name,
                                symbol, type, false, false, false);
  return true;
}

bool monad_live_evaluator_function_with_context(
    MonadLiveEvaluator *evaluator, const char *name, const char *symbol,
    const char *scheme, void *address, void *closure_env, bool closure_abi) {
  if (!evaluator || !name || !symbol || !scheme)
    return false;
  if (evaluator->native) {
    if (monad_live_image_publish(evaluator->image, name, symbol, scheme,
                                 address, closure_env, true,
                                 closure_abi) == MONAD_LIVE_IMAGE_OK)
      return true;
    monad_live_evaluator_prepare_compiler(evaluator);
  }
  /* The recorder needs the evaluator counters from before the operation;
   * publication does not advance them. */
  if (!repl_publish_external_function_with_context(&evaluator->repl, name,
                                                   symbol, scheme, address,
                                                   closure_env, closure_abi))
    return false;
  if (evaluator->recorder)
    monad_live_recorder_publish(evaluator->recorder, &evaluator->repl, name,
                                symbol, scheme, true, closure_abi,
                                closure_env != NULL);
  return true;
}

bool monad_live_evaluator_function(MonadLiveEvaluator *evaluator,
                                   const char *name, const char *symbol,
                                   const char *scheme, void *address,
                                   bool closure_abi) {
  return monad_live_evaluator_function_with_context(
      evaluator, name, symbol, scheme, address, NULL, closure_abi);
}

MonadControlBindingKind
monad_live_entry_control_kind(const EnvEntry *entry) {
  const Type *type = entry->scheme && entry->scheme->type ? entry->scheme->type
                     : entry->type                        ? entry->type
                                                   : entry->return_type;
  switch (entry->kind) {
  case ENV_FUNC:
  case ENV_BUILTIN:
    return MONAD_CONTROL_BINDING_FUNCTION;
  case ENV_VAR:
    return type && (type->kind == TYPE_FN || type->kind == TYPE_ARROW)
               ? MONAD_CONTROL_BINDING_FUNCTION
               : MONAD_CONTROL_BINDING_VAR;
  case ENV_LAYOUT:
    return MONAD_CONTROL_BINDING_TYPE;
  case ENV_ADT_CTOR:
    return MONAD_CONTROL_BINDING_CONSTRUCTOR;
  default:
    return MONAD_CONTROL_BINDING_VAR;
  }
}

typedef struct {
  EnvEntry *entry;
  size_t order;
} LiveBindingCandidate;

static int live_binding_candidate_compare(const void *left, const void *right) {
  const LiveBindingCandidate *a = left;
  const LiveBindingCandidate *b = right;
  int names = strcmp(a->entry->name, b->entry->name);
  if (names)
    return names;
  return (a->order > b->order) - (a->order < b->order);
}

bool monad_live_evaluator_bindings(MonadLiveEvaluator *evaluator,
                                   MonadControlBinding *records,
                                   uint32_t capacity, uint32_t *count,
                                   bool *truncated) {
  if (!evaluator || !records || !count || !truncated)
    return false;
  if (evaluator->native)
    return monad_live_image_bindings(evaluator->image, records, capacity, count,
                                     truncated);
  *count = 0;
  *truncated = false;

  LiveBindingCandidate *candidates = NULL;
  size_t candidate_count = 0, candidate_capacity = 0;
  /* Preserve the old shadowing preference: live-program entries first,
   * then nearer scopes and earlier bucket-chain entries. The discovery
   * ordinal provides that tie-break after one O(n log n) name sort. */
  for (int pass = 0; pass < 2; ++pass) {
    for (Env *scope = evaluator->repl.cg.env; scope; scope = scope->parent) {
      for (size_t bucket = 0; bucket < scope->size; ++bucket) {
        for (EnvEntry *entry = scope->buckets[bucket]; entry;
             entry = entry->next) {
          bool live_program = entry->module_name &&
                              strcmp(entry->module_name, "<live-program>") == 0;
          if ((pass == 0) != live_program)
            continue;
          /* Match the ordinary REPL completion namespace: every
           * named entry is completable except compiler internals. */
          if (!entry->name || (entry->name[0] == '_' && entry->name[1] == '_'))
            continue;
          if (candidate_count == candidate_capacity) {
            size_t next_capacity =
                candidate_capacity ? candidate_capacity * 2 : 256;
            if (next_capacity < candidate_capacity ||
                next_capacity > SIZE_MAX / sizeof(*candidates)) {
              free(candidates);
              return false;
            }
            LiveBindingCandidate *grown =
                realloc(candidates, next_capacity * sizeof(*candidates));
            if (!grown) {
              free(candidates);
              return false;
            }
            candidates = grown;
            candidate_capacity = next_capacity;
          }
          candidates[candidate_count] =
              (LiveBindingCandidate){entry, candidate_count};
          candidate_count++;
        }
      }
    }
  }

  if (candidate_count > 1)
    qsort(candidates, candidate_count, sizeof(*candidates),
          live_binding_candidate_compare);
  const char *previous_name = NULL;
  for (size_t i = 0; i < candidate_count; ++i) {
    EnvEntry *entry = candidates[i].entry;
    if (previous_name && strcmp(previous_name, entry->name) == 0)
      continue;
    previous_name = entry->name;
    if (*count == capacity) {
      *truncated = true;
      continue;
    }

    MonadControlBinding *record = &records[(*count)++];
    memset(record, 0, sizeof(*record));
    snprintf(record->name, sizeof(record->name), "%s", entry->name);
    Type *type = entry->scheme && entry->scheme->type
                     ? entry->scheme->type
                     : (entry->type ? entry->type : entry->return_type);
    const char *type_text = type ? type_to_string(type) : NULL;
    snprintf(record->type, sizeof(record->type), "%s",
             type_text ? type_text : "?");
    snprintf(record->doc, sizeof(record->doc), "%s",
             entry->docstring ? entry->docstring : "");
    record->kind = monad_live_entry_control_kind(entry);
  }
  free(candidates);
  return true;
}

bool monad_live_evaluator_has_binding(const MonadLiveEvaluator *evaluator,
                                      const char *name) {
  if (!evaluator || !name || strncmp(name, "__", 2) == 0)
    return false;
  return evaluator->native
             ? monad_live_image_has_binding(evaluator->image, name)
             : env_lookup(evaluator->repl.cg.env, name) != NULL;
}

bool monad_live_evaluator_binding_value(MonadLiveEvaluator *evaluator,
                                        const char *name,
                                        RuntimeValue **value) {
  if (!evaluator || !name || !value)
    return false;
  if (evaluator->native) {
    MonadLiveImageStatus status =
        monad_live_image_value(evaluator->image, name, value);
    if (status != MONAD_LIVE_IMAGE_DIFFERS)
      return status == MONAD_LIVE_IMAGE_OK;
    monad_live_evaluator_prepare_compiler(evaluator);
  }
  return repl_binding_runtime_value(&evaluator->repl, name, value);
}

bool monad_live_evaluator_binding_scalar(MonadLiveEvaluator *evaluator,
                                         const char *name, const void **address,
                                         size_t *size,
                                         MonadLiveScalarKind *kind) {
  if (!evaluator || !name || !address || !size || !kind)
    return false;
  if (evaluator->native)
    return monad_live_image_scalar(evaluator->image, name, address, size, kind);
  int scalar = 0;
  if (!repl_binding_runtime_scalar(&evaluator->repl, name, address, size,
                                   &scalar))
    return false;
  *kind = (MonadLiveScalarKind)scalar;
  return true;
}

bool monad_live_evaluator_binding_set(MonadLiveEvaluator *evaluator,
                                      const char *name, RuntimeValue *value) {
  if (!evaluator || !name || !value)
    return false;
  return evaluator->native
             ? monad_live_image_assign(evaluator->image, name, value)
             : repl_binding_runtime_set(&evaluator->repl, name, value);
}

void monad_live_evaluator_raise_language_error(const char *message) {
  repl_raise_language_error(message);
}

bool monad_live_evaluator_call_closure_guarded(MonadLiveEvaluator *evaluator,
                                               RuntimeValue *closure, int argc,
                                               RuntimeValue **argv,
                                               RuntimeValue **result) {
  return evaluator && repl_call_closure_guarded(&evaluator->repl, closure, argc,
                                                argv, result);
}

void monad_live_entry_info(const EnvEntry *entry,
                           MonadLiveDefinitionInfo *info) {
  *info = (MonadLiveDefinitionInfo){0};
  info->source_name = entry->source_name;
  info->line = entry->source_line;
  info->column = entry->source_column;
  info->minimum_arity = entry->arity_min;
  info->maximum_arity = entry->arity_max;
  Type *type =
      entry->scheme && entry->scheme->type ? entry->scheme->type : entry->type;
  if (type) {
    const char *type_text = type_to_string(type);
    if (type_text) {
      snprintf(info->type_signature, sizeof(info->type_signature), "%s",
               type_text);
    }
  }
  if (entry->params && entry->param_count > 0) {
    size_t declared = (size_t)entry->param_count;
    size_t lifted = entry->lifted_count > 0 ? (size_t)entry->lifted_count : 0;
    if (lifted > declared)
      lifted = declared;
    size_t count = declared - lifted;
    if (count > MONAD_LIVE_MAX_PARAMETERS)
      count = MONAD_LIVE_MAX_PARAMETERS;
    info->parameter_count = count;
    for (size_t i = 0; i < count; ++i) {
      info->parameter_names[i] = entry->params[i].name;
      if (entry->source_ast && entry->source_ast->type == AST_LAMBDA &&
          i < (size_t)entry->source_ast->lambda.param_count)
        info->parameter_is_rest[i] =
            entry->source_ast->lambda.params[i].is_rest;
    }
    if (count && info->parameter_is_rest[count - 1]) {
      info->minimum_arity = (int)count - 1;
      info->maximum_arity = -1;
    }
  }
}

bool monad_live_evaluator_definition_info(MonadLiveEvaluator *evaluator,
                                          const char *name,
                                          MonadLiveDefinitionInfo *info) {
  if (info)
    *info = (MonadLiveDefinitionInfo){0};
  if (!evaluator || !name || !info)
    return false;
  if (evaluator->native)
    return monad_live_image_definition(evaluator->image, name, info);
  const EnvEntry *entry = env_lookup(evaluator->repl.cg.env, name);
  if (!entry)
    return false;
  monad_live_entry_info(entry, info);
  return true;
}
