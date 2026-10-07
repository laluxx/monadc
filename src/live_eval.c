#include "live_eval.h"
#include "tooling/repl.h"
#include "infer.h"
#include "wisp.h"

#include <stdlib.h>
#include <stdio.h>
#include <string.h>

struct MonadLiveEvaluator {
    REPLContext repl;
};

MonadLiveEvaluator *monad_live_evaluator_create(void) {
    MonadLiveEvaluator *evaluator = calloc(1, sizeof(*evaluator));
    if (!evaluator) return NULL;
    /* The editor loads one .mon form at a time, but Syntax transformers are
     * intentionally image-global: a macro definition must remain available
     * when the next module form is evaluated. */
    wisp_set_preserve_macros(true);
    repl_init(&evaluator->repl);
    return evaluator;
}

void monad_live_evaluator_destroy(MonadLiveEvaluator *evaluator) {
    if (!evaluator) return;
    repl_dispose(&evaluator->repl);
    free(evaluator);
}

bool monad_live_evaluator_run(MonadLiveEvaluator *evaluator,
                              const char *source) {
    return monad_live_evaluator_run_named(evaluator, source, "<input>");
}

bool monad_live_evaluator_run_quiet(MonadLiveEvaluator *evaluator,
                                    const char *source) {
    return monad_live_evaluator_run_named_quiet(evaluator, source, "<input>");
}

bool monad_live_evaluator_run_named(MonadLiveEvaluator *evaluator,
                                    const char *source,
                                    const char *source_name) {
    if (!evaluator || !source) return false;
    /* An interactive evaluation can be nested inside a quiet outer form
     * (for example keychord dispatch during --eval). Result visibility
     * belongs to this submitted form, so do not inherit the caller's quiet
     * policy. Restore it on every ordinary return so the outer transaction
     * keeps its own output contract. */
    bool saved = evaluator->repl.suppress_result_output;
    evaluator->repl.suppress_result_output = false;
    bool ok = repl_eval_source(&evaluator->repl, source, source_name);
    evaluator->repl.suppress_result_output = saved;
    return ok;
}

bool monad_live_evaluator_run_named_quiet(MonadLiveEvaluator *evaluator,
                                          const char *source,
                                          const char *source_name) {
    if (!evaluator || !source) return false;
    bool saved = evaluator->repl.suppress_result_output;
    evaluator->repl.suppress_result_output = true;
    bool ok = repl_eval_source(&evaluator->repl, source, source_name);
    evaluator->repl.suppress_result_output = saved;
    return ok;
}

bool monad_live_evaluator_batch_begin(MonadLiveEvaluator *evaluator) {
    return evaluator && repl_eval_batch_begin(&evaluator->repl);
}

bool monad_live_evaluator_batch_end(MonadLiveEvaluator *evaluator, bool commit) {
    return evaluator && repl_eval_batch_end(&evaluator->repl, commit);
}

const char *monad_live_evaluator_last_diagnostic(
    const MonadLiveEvaluator *evaluator) {
    return evaluator ? repl_last_diagnostic(&evaluator->repl) : NULL;
}

bool monad_live_evaluator_include(MonadLiveEvaluator *evaluator,
                                  const char *header, bool system_include) {
    if (!evaluator || !header || !*header) return false;
    size_t size = strlen(header) + 16;
    char *source = malloc(size);
    if (!source) return false;
    snprintf(source, size, system_include ? "include <%s>" : "include \"%s\"",
             header);
    bool ok = repl_eval_line(&evaluator->repl, source);
    free(source);
    return ok;
}

bool monad_live_evaluator_global(MonadLiveEvaluator *evaluator,
                                 const char *name, const char *symbol,
                                 const char *type, void *address) {
    return evaluator && repl_publish_external_global(
        &evaluator->repl, name, symbol, type, address);
}

bool monad_live_evaluator_function_with_context(
    MonadLiveEvaluator *evaluator, const char *name, const char *symbol,
    const char *scheme, void *address, void *closure_env,
    bool closure_abi) {
    return evaluator && repl_publish_external_function_with_context(
        &evaluator->repl, name, symbol, scheme, address, closure_env,
        closure_abi);
}

bool monad_live_evaluator_function(MonadLiveEvaluator *evaluator,
                                   const char *name, const char *symbol,
                                   const char *scheme, void *address,
                                   bool closure_abi) {
    return evaluator && repl_publish_external_function_with_context(
        &evaluator->repl, name, symbol, scheme, address, NULL, closure_abi);
}

bool monad_live_evaluator_bindings(
    MonadLiveEvaluator *evaluator, MonadControlBinding *records,
    uint32_t capacity, uint32_t *count, bool *truncated) {
    if (!evaluator || !records || !count || !truncated) return false;
    *count = 0; *truncated = false;
    /* Program-owned names are the most useful inspection state and must not
     * disappear when a large FFI (Raylib publishes hundreds of declarations)
     * fills the bounded control frame. */
    for (int pass = 0; pass < 2; ++pass) {
        for (Env *scope = evaluator->repl.cg.env; scope; scope = scope->parent) {
            for (size_t bucket = 0; bucket < scope->size; ++bucket) {
                for (EnvEntry *entry = scope->buckets[bucket]; entry;
                     entry = entry->next) {
                bool live_program = entry->module_name &&
                    strcmp(entry->module_name, "<live-program>") == 0;
                if ((pass == 0) != live_program) continue;
                /* Match the ordinary REPL completion namespace: every named
                 * entry visible to evaluation is completable, except private
                 * compiler-generated double-underscore names. */
                if (!entry->name ||
                    (entry->name[0] == '_' && entry->name[1] == '_'))
                    continue;
                bool duplicate = false;
                for (uint32_t i = 0; i < *count; ++i)
                    if (strcmp(records[i].name, entry->name) == 0)
                        duplicate = true;
                if (duplicate) continue;
                if (*count == capacity) { *truncated = true; continue; }
                MonadControlBinding *record = &records[(*count)++];
                memset(record, 0, sizeof(*record));
                snprintf(record->name, sizeof(record->name), "%s", entry->name);
                Type *type = entry->scheme && entry->scheme->type
                    ? entry->scheme->type
                    : (entry->type ? entry->type : entry->return_type);
                snprintf(record->type, sizeof(record->type), "%s",
                         type ? type_to_string(type) : "?");
                snprintf(record->doc, sizeof(record->doc), "%s",
                         entry->docstring ? entry->docstring : "");
                switch (entry->kind) {
                case ENV_FUNC: record->kind = MONAD_CONTROL_BINDING_FUNCTION; break;
                case ENV_LAYOUT: record->kind = MONAD_CONTROL_BINDING_TYPE; break;
                case ENV_ADT_CTOR:
                    record->kind = MONAD_CONTROL_BINDING_CONSTRUCTOR; break;
                default: record->kind = MONAD_CONTROL_BINDING_VAR; break;
                }
                }
            }
        }
    }
    for (uint32_t i = 1; i < *count; ++i) {
        MonadControlBinding value = records[i];
        uint32_t j = i;
        while (j && strcmp(records[j - 1].name, value.name) > 0) {
            records[j] = records[j - 1];
            --j;
        }
        records[j] = value;
    }
    return true;
}

bool monad_live_evaluator_binding_value(
    MonadLiveEvaluator *evaluator, const char *name, RuntimeValue **value) {
    return evaluator && name && value &&
        repl_binding_runtime_value(&evaluator->repl, name, value);
}

bool monad_live_evaluator_binding_scalar(
    MonadLiveEvaluator *evaluator, const char *name, const void **address,
    size_t *size, MonadLiveScalarKind *kind) {
    return evaluator && name && address && size && kind &&
        repl_binding_runtime_scalar(&evaluator->repl, name, address, size,
                                    (int *)kind);
}

bool monad_live_evaluator_binding_set(
    MonadLiveEvaluator *evaluator, const char *name, RuntimeValue *value) {
    return evaluator && name && value &&
        repl_binding_runtime_set(&evaluator->repl, name, value);
}
