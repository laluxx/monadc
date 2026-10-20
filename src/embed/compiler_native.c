#include "compiler_internal.h"
#include "native_compile.h"

#include <stdio.h>
#include <string.h>

static bool build_native(
    const MonadCompilationUnit *unit, void **product,
    monad_compiler_hook_failure_t *failure) {
    MonadNativeBuildError native = {0};
    if (monad_native_image_build((MonadCompilationUnit *)unit,
                                 (MonadNativeImage **)product, &native))
        return true;
    if (!failure) return false;
    failure->status = native.status;
    failure->definition = native.definition;
    switch (native.stage) {
    case MONAD_NATIVE_BUILD_QTT:
        failure->phase = MONAD_COMPILER_PHASE_QTT;
        failure->code = "MONAD-C0005";
        break;
    case MONAD_NATIVE_BUILD_CODEGEN:
        failure->phase = MONAD_COMPILER_PHASE_CODEGEN;
        failure->code = "MONAD-C0006";
        break;
    case MONAD_NATIVE_BUILD_VERIFY:
        failure->phase = MONAD_COMPILER_PHASE_CODEGEN;
        failure->code = "MONAD-C0007";
        break;
    case MONAD_NATIVE_BUILD_ORC:
        failure->phase = MONAD_COMPILER_PHASE_CODEGEN;
        failure->code = "MONAD-C0008";
        break;
    case MONAD_NATIVE_BUILD_ABI:
    case MONAD_NATIVE_BUILD_NONE:
    default:
        failure->phase = MONAD_COMPILER_PHASE_CODEGEN;
        failure->code = "MONAD-C0004";
        break;
    }
    snprintf(failure->message, sizeof(failure->message), "%s%s%s%s",
             native.message[0] ? native.message : "native compilation failed",
             native.definition ? " (definition: " : "",
             native.definition ? native.definition : "",
             native.definition ? ")" : "");
    return false;
}

monad_status_t monad_compiler_analyze_native_source(
    monad_compiler_session_t *session, const monad_compiler_source_t *source,
    monad_compiler_diagnostic_set_t **diagnostics,
    monad_compiler_environment_t **environment, MonadNativeImage **image,
    const monad_compiler_native_import_t *imports, size_t import_count,
    bool *imported, monad_error_t *error) {
    return monad_compiler_analyze_source_hook_imports(
        session, source, diagnostics, environment, build_native, imports,
        import_count, imported, (void **)image, error);
}
