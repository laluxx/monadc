#ifndef MONAD_LIVE_IMAGE_H
#define MONAD_LIVE_IMAGE_H

/* Baked live images.
 *
 * An embedding host drives its evaluator with a deterministic sequence of
 * operations: publish a primitive, evaluate a form, load a file as one batch.
 * A recorder logs that sequence while the ordinary compiler runs it, then
 * links the generated machine code, the source of every operation and the
 * reflection metadata into one shared library.
 *
 * A later process opens the library and repeats the same calls.  Each call is
 * compared with the next logged operation, source text included; on a match
 * its machine code runs directly, with no parsing, inference or LLVM.  The
 * first call that differs replays the log through the frontend alone, which
 * rebuilds the compiler's state without running anything twice, and the
 * evaluator continues as an ordinary compiler.  A stale image can therefore
 * cost time but never changes a result. */

#include "live_eval.h"
#include "repl.h"

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

typedef struct MonadLiveImage MonadLiveImage;
typedef struct MonadLiveRecorder MonadLiveRecorder;

typedef enum MonadLiveImageStatus {
  MONAD_LIVE_IMAGE_DIFFERS = 0, /* not the logged operation; use the compiler */
  MONAD_LIVE_IMAGE_OK,
  MONAD_LIVE_IMAGE_FAILED, /* the logged operation ran and reported an error */
} MonadLiveImageStatus;

/* Recording */
MonadLiveRecorder *monad_live_recorder_create(void);
void monad_live_recorder_destroy(MonadLiveRecorder *recorder);
/* Log the state left by evaluator initialization.  Call once, first. */
void monad_live_recorder_boot(MonadLiveRecorder *recorder, REPLContext *repl);
void monad_live_recorder_publish(MonadLiveRecorder *recorder, REPLContext *repl,
                                 const char *name, const char *symbol,
                                 const char *type, bool function,
                                 bool closure_abi, bool has_environment);
/* Bracket one evaluation outside a batch. */
size_t monad_live_recorder_run_begin(MonadLiveRecorder *recorder,
                                     REPLContext *repl, const char *source,
                                     const char *source_name, bool quiet);
void monad_live_recorder_run_end(MonadLiveRecorder *recorder, size_t token,
                                 bool ok);
void monad_live_recorder_batch_begin(MonadLiveRecorder *recorder,
                                     REPLContext *repl);
void monad_live_recorder_batch_form(MonadLiveRecorder *recorder,
                                    const char *source, const char *source_name,
                                    bool quiet, bool ok);
size_t monad_live_recorder_batch_commit(MonadLiveRecorder *recorder,
                                        bool commit);
/* Link the image.  HOST_ID identifies the executable that must load it. */
bool monad_live_recorder_write(MonadLiveRecorder *recorder,
                               const REPLContext *repl, const char *path,
                               const char *host_id);

/* Loading.  REPL is prepared with repl_init_native. */
MonadLiveImage *monad_live_image_open(const char *path, const char *host_id,
                                      REPLContext *repl);
void monad_live_image_close(MonadLiveImage *image);
/* Rebuild compiler state for everything executed so far.  An open batch is
 * reopened with the forms already submitted.  The image then only supplies
 * machine code and must not be used for matching or reflection. */
void monad_live_image_hydrate(MonadLiveImage *image, REPLContext *repl);

MonadLiveImageStatus
monad_live_image_publish(MonadLiveImage *image, const char *name,
                         const char *symbol, const char *type, void *address,
                         void *environment, bool function, bool closure_abi);
MonadLiveImageStatus monad_live_image_run(MonadLiveImage *image,
                                          REPLContext *repl, const char *source,
                                          const char *source_name, bool quiet);
bool monad_live_image_batch_begin(MonadLiveImage *image);
bool monad_live_image_batch_open(const MonadLiveImage *image);
MonadLiveImageStatus monad_live_image_batch_end(MonadLiveImage *image,
                                                REPLContext *repl, bool commit);

/* Reflection over the operations executed so far.  VALUE and DEFINITION
 * report DIFFERS when only the compiler can answer. */
bool monad_live_image_bindings(MonadLiveImage *image,
                               MonadControlBinding *records, uint32_t capacity,
                               uint32_t *count, bool *truncated);
bool monad_live_image_has_binding(const MonadLiveImage *image,
                                  const char *name);
MonadLiveImageStatus monad_live_image_value(MonadLiveImage *image,
                                            const char *name,
                                            RuntimeValue **value);
bool monad_live_image_scalar(MonadLiveImage *image, const char *name,
                             const void **address, size_t *size,
                             MonadLiveScalarKind *kind);
bool monad_live_image_assign(MonadLiveImage *image, const char *name,
                             RuntimeValue *value);
bool monad_live_image_definition(MonadLiveImage *image, const char *name,
                                 MonadLiveDefinitionInfo *info);

#endif
