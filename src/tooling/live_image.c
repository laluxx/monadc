/* RTLD_DEFAULT */
#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif

#include "live_image.h"
#include "../runtime.h"

#include "wisp.h"

#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <llvm-c/Transforms/PassBuilder.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#define IMAGE_MAGIC "monad-live-image-1"
#define IMAGE_SYMBOL "monad_live_image_data"

#if defined(__ELF__) && defined(__x86_64__)
#define IMAGE_SUPPORTED 1
#define IMAGE_STUB_FORMAT "jmp *.Lslot%zu(%%rip)\n"
#elif defined(__ELF__) && defined(__aarch64__)
#define IMAGE_SUPPORTED 1
#define IMAGE_STUB_FORMAT                                                      \
  "adrp x16, .Lslot%zu\nldr x16, [x16, :lo12:.Lslot%zu]\nbr x16\n"
#else
#define IMAGE_SUPPORTED 0
#define IMAGE_STUB_FORMAT ""
#endif

/* ── File format ─────────────────────────────────────────────────────────
 *
 * The writer emits these records as assembler data.  Every field is eight
 * bytes wide, so the layout is the same on both sides of the boundary. */

typedef struct ImageSource {
  /* Forms arrive with their file position encoded as leading whitespace. */
  uint64_t newlines;
  uint64_t spaces;
  const char *text;
  const char *source_name;
  uint64_t quiet;
} ImageSource;

typedef struct ImageModule {
  const char *library;
  const char *initializer;
} ImageModule;

typedef enum ImageOpKind {
  IMAGE_OP_BOOT = 1,
  IMAGE_OP_PUBLISH,
  IMAGE_OP_RUN,
  IMAGE_OP_BATCH,
} ImageOpKind;

typedef struct ImageOp {
  uint64_t kind;
  uint64_t expression; /* evaluator counters before the operation */
  uint64_t wrapper;
  /* publish */
  const char *name;
  const char *symbol;
  const char *type;
  uint64_t function;
  uint64_t closure_abi;
  void **address_slot;
  void **environment_slot;
  /* run, batch */
  const ImageSource *forms;
  uint64_t form_count;
  void (*const *wrappers)(void);
  uint64_t wrapper_count;
  const ImageModule *modules;
  uint64_t module_count;
} ImageOp;

typedef enum ImageBindingKind {
  IMAGE_BINDING_REMOVED = 0,
  IMAGE_BINDING_PLAIN,   /* reflected, but has no runtime value */
  IMAGE_BINDING_CLOSURE, /* address is a closure-ABI function */
  IMAGE_BINDING_ADAPTER, /* address constructs the closure */
  IMAGE_BINDING_CELL,    /* address is the value's storage */
} ImageBindingKind;

typedef struct ImageBinding {
  const char *name;
  uint64_t op; /* operation that established this version */
  uint64_t kind;
  uint64_t control_kind;
  void *address;
  uint64_t cell_kind;
  uint64_t cell_size;
  const char *type;
  const char *signature;
  const char *doc;
  const char *source_name;
  uint64_t line;
  uint64_t column;
  int64_t minimum_arity;
  int64_t maximum_arity;
  uint64_t parameter_count;
  uint64_t rest_mask;
  const char *const *parameters;
} ImageBinding;

typedef struct ImageCell {
  const char *name;
  void *address;
  uint64_t size;
  uint64_t kind;
} ImageCell;

typedef struct ImageInput {
  const char *path;
  uint64_t size;
  uint64_t seconds;
  uint64_t nanoseconds;
} ImageInput;

typedef struct ImageHeader {
  const char *magic;
  const char *host_id;
  const ImageOp *ops;
  uint64_t op_count;
  const ImageBinding *bindings; /* sorted by name, then op */
  uint64_t binding_count;
  const ImageCell *cells;
  uint64_t cell_count;
  const ImageInput *inputs;
  uint64_t input_count;
  uint64_t final_expression;
  uint64_t final_wrapper;
} ImageHeader;

/* ── Growable arrays ───────────────────────────────────────────────────── */

static void *image_grow(void *items, size_t count, size_t size) {
  if (count & (count - 1))
    return items; /* capacity is the next power of two */
  void *grown = realloc(items, (count ? count * 2 : 1) * size);
  if (!grown) {
    fputs("monad: out of memory while building a live image\n", stderr);
    abort();
  }
  return grown;
}

#define IMAGE_PUSH(items, count)                                               \
  ((items) = image_grow((items), (count), sizeof(*(items))), &(items)[(count)++])

static char *image_strdup(const char *text) {
  char *copy = strdup(text ? text : "");
  if (!copy) {
    fputs("monad: out of memory while building a live image\n", stderr);
    abort();
  }
  return copy;
}

/* ── Recording ─────────────────────────────────────────────────────────── */

typedef struct RecordedForm {
  char *source;
  char *source_name;
  bool quiet;
} RecordedForm;

typedef struct RecordedModule {
  char *library;
  char *initializer;
} RecordedModule;

typedef struct RecordedOp {
  ImageOpKind kind;
  unsigned int expression, wrapper;
  char *name, *symbol, *type;
  bool function, closure_abi, has_environment;
  RecordedForm *forms;
  size_t form_count;
  char **wrappers;
  size_t wrapper_count;
  RecordedModule *modules;
  size_t module_count;
} RecordedOp;

typedef struct RecordedBinding {
  char *name;
  size_t op;
  ImageBindingKind kind;
  MonadControlBindingKind control_kind;
  char *address; /* linker symbol, or empty */
  int cell_kind;
  size_t cell_size;
  char *type, *signature, *doc, *source_name;
  uint32_t line, column;
  int minimum_arity, maximum_arity;
  size_t parameter_count;
  uint64_t rest_mask;
  char *parameters[MONAD_LIVE_MAX_PARAMETERS];
} RecordedBinding;

typedef struct SeenBinding {
  char *name;
  uint64_t fingerprint;
  size_t scan;
  struct SeenBinding *next;
} SeenBinding;

#define SEEN_BUCKETS 4096u

struct MonadLiveRecorder {
  ReplImageHooks hooks;
  char *directory; /* object files */
  RecordedOp *ops;
  size_t op_count;
  size_t current;
  RecordedBinding *bindings;
  size_t binding_count;
  SeenBinding *seen[SEEN_BUCKETS];
  size_t scan;
  size_t object_count;
  size_t adapter_modules;
  unsigned int final_expression, final_wrapper;
  bool frozen; /* an operation failed; the log ends before it */
  bool broken; /* code could not be written */
};

static uint64_t image_hash(uint64_t hash, const char *text) {
  for (const unsigned char *p = (const unsigned char *)(text ? text : ""); *p;
       ++p)
    hash = (hash ^ *p) * UINT64_C(1099511628211);
  return (hash ^ 0xff) * UINT64_C(1099511628211);
}

static void recorder_freeze(MonadLiveRecorder *recorder, size_t count,
                            const char *reason) {
  if (recorder->frozen)
    return;
  recorder->frozen = true;
  fprintf(stderr, "monad: live image ends at operation %zu: %s\n", count,
          reason);
  if (count < recorder->op_count) {
    recorder->final_expression = recorder->ops[count].expression;
    recorder->final_wrapper = recorder->ops[count].wrapper;
    recorder->op_count = count;
  }
}

static RecordedOp *recorder_add(MonadLiveRecorder *recorder, REPLContext *repl,
                                ImageOpKind kind) {
  if (recorder->frozen)
    return NULL;
  RecordedOp *op = IMAGE_PUSH(recorder->ops, recorder->op_count);
  *op = (RecordedOp){.kind = kind};
  repl_sequence(repl, &op->expression, &op->wrapper);
  return op;
}

static void recorder_module(void *context, const char *library,
                            const char *initializer) {
  MonadLiveRecorder *recorder = context;
  if (recorder->frozen || recorder->current >= recorder->op_count)
    return;
  RecordedOp *op = &recorder->ops[recorder->current];
  RecordedModule *module = IMAGE_PUSH(op->modules, op->module_count);
  module->library = image_strdup(library);
  module->initializer = image_strdup(initializer);
}

/* Compile MODULE ahead of time.  The image is built once and run many times,
 * so it gets the optimizer that interactive evaluation skips. */
static void recorder_emit(MonadLiveRecorder *recorder, LLVMModuleRef module) {
  char *triple = LLVMGetDefaultTargetTriple();
  LLVMTargetRef target = NULL;
  char *message = NULL;
  LLVMTargetMachineRef machine = NULL;
  if (LLVMGetTargetFromTriple(triple, &target, &message) == 0)
    machine = LLVMCreateTargetMachine(target, triple, "generic", "",
                                      LLVMCodeGenLevelDefault, LLVMRelocPIC,
                                      LLVMCodeModelDefault);
  bool ok = machine != NULL;
  if (ok) {
    LLVMSetTarget(module, triple);
    const char *passes = getenv("MONAD_LIVE_IMAGE_PASSES");
    LLVMPassBuilderOptionsRef options = LLVMCreatePassBuilderOptions();
    LLVMErrorRef error = LLVMRunPasses(
        module, passes && *passes ? passes : "default<O1>", machine, options);
    LLVMDisposePassBuilderOptions(options);
    if (error) {
      message = LLVMGetErrorMessage(error);
      ok = false;
    }
  }
  if (ok) {
    char path[4096];
    snprintf(path, sizeof(path), "%s/%05zu.o", recorder->directory,
             recorder->object_count++);
    ok = LLVMTargetMachineEmitToFile(machine, module, path, LLVMObjectFile,
                                     &message) == 0;
  }
  if (!ok) {
    recorder->broken = true;
    fprintf(stderr, "monad: could not compile a live image module: %s\n",
            message ? message : "unknown backend error");
  }
  if (message)
    LLVMDisposeMessage(message);
  if (machine)
    LLVMDisposeTargetMachine(machine);
  LLVMDisposeMessage(triple);
}

static Type *entry_type(const EnvEntry *entry) {
  return entry->scheme && entry->scheme->type ? entry->scheme->type
         : entry->type                        ? entry->type
                                              : entry->return_type;
}

static const char *entry_symbol(const EnvEntry *entry) {
  if (entry->llvm_name && entry->llvm_name[0])
    return entry->llvm_name;
  if (entry->kind == ENV_VAR)
    return entry->value && LLVMIsAGlobalVariable(entry->value)
               ? LLVMGetValueName(entry->value)
               : "";
  return entry->func_ref ? LLVMGetValueName(entry->func_ref) : "";
}

/* Operator aliases of core modules exist only for the type checker.  They have
 * no exported symbol, so nothing can hold a pointer to them. */
static bool entry_is_linkable(const EnvEntry *entry) {
  return !entry->module_name ||
         strcmp(entry->module_name, "<live-program>") == 0 ||
         dlsym(RTLD_DEFAULT, LLVMGetValueName(entry->func_ref)) != NULL;
}

static SeenBinding *recorder_seen(MonadLiveRecorder *recorder,
                                  const char *name) {
  SeenBinding **bucket =
      &recorder->seen[image_hash(UINT64_C(14695981039346656037), name) %
                      SEEN_BUCKETS];
  for (SeenBinding *seen = *bucket; seen; seen = seen->next)
    if (strcmp(seen->name, name) == 0)
      return seen;
  SeenBinding *seen = calloc(1, sizeof(*seen));
  if (!seen)
    abort();
  seen->name = image_strdup(name);
  seen->next = *bucket;
  *bucket = seen;
  return seen;
}

static bool recorder_note(MonadLiveRecorder *recorder, EnvEntry *entry) {
  if (!entry->name)
    return false;
  uint64_t hash = image_hash(UINT64_C(14695981039346656037), entry_symbol(entry));
  hash = image_hash(hash, type_to_string(entry_type(entry)));
  hash = image_hash(hash, entry->docstring);
  hash = image_hash(hash, entry->source_name);
  hash ^= (uint64_t)entry->kind << 1 ^ (uint64_t)entry->source_line << 8 ^
          (uint64_t)entry->source_column << 32 ^
          (uint64_t)(uint32_t)entry->arity_max << 40;
  hash |= 1;
  SeenBinding *seen = recorder_seen(recorder, entry->name);
  if (seen->scan == recorder->scan)
    return false; /* shadowed by a nearer or earlier entry */
  seen->scan = recorder->scan;
  if (seen->fingerprint == hash)
    return false;
  seen->fingerprint = hash;

  RecordedBinding *binding =
      IMAGE_PUSH(recorder->bindings, recorder->binding_count);
  *binding = (RecordedBinding){.name = image_strdup(entry->name),
                               .op = recorder->current,
                               .kind = IMAGE_BINDING_PLAIN};
  MonadLiveDefinitionInfo info;
  monad_live_entry_info(entry, &info);
  binding->control_kind = monad_live_entry_control_kind(entry);
  binding->type = image_strdup(type_to_string(entry_type(entry)));
  binding->signature = image_strdup(info.type_signature);
  binding->doc = image_strdup(entry->docstring);
  binding->source_name = image_strdup(info.source_name);
  binding->line = info.line;
  binding->column = info.column;
  binding->minimum_arity = info.minimum_arity;
  binding->maximum_arity = info.maximum_arity;
  binding->parameter_count = info.parameter_count;
  for (size_t i = 0; i < info.parameter_count; ++i) {
    binding->parameters[i] = image_strdup(info.parameter_names[i]);
    if (info.parameter_is_rest[i])
      binding->rest_mask |= UINT64_C(1) << i;
  }
  binding->address = image_strdup("");
  if (entry->kind == ENV_FUNC) {
    binding->kind = entry->is_closure_abi ? IMAGE_BINDING_CLOSURE
                                          : IMAGE_BINDING_ADAPTER;
    if (entry->is_closure_abi) {
      free(binding->address);
      binding->address = image_strdup(entry_symbol(entry));
    }
  } else if (entry->kind == ENV_VAR && entry->type) {
    binding->kind = IMAGE_BINDING_CELL;
    binding->cell_kind = (int)entry->type->kind;
    binding->cell_size = repl_global_cell_type_size(entry->type);
    free(binding->address);
    binding->address = image_strdup(entry_symbol(entry));
  }
  return true;
}

/* Record every binding that changed since the last scan.  ONLY limits the
 * scan to one name after a publication. */
static void recorder_scan(MonadLiveRecorder *recorder, REPLContext *repl,
                          const char *only) {
  if (recorder->frozen)
    return;
  recorder->scan++;
  EnvEntry **native = NULL;
  size_t *native_bindings = NULL;
  size_t native_count = 0, parallel_count = 0;
  for (Env *scope = repl->cg.env; scope; scope = scope->parent) {
    for (size_t bucket = 0; bucket < scope->size; ++bucket) {
      for (EnvEntry *entry = scope->buckets[bucket]; entry;
           entry = entry->next) {
        if (only && (!entry->name || strcmp(entry->name, only) != 0))
          continue;
        if (recorder_note(recorder, entry) && entry->kind == ENV_FUNC &&
            !entry->is_closure_abi && entry->func_ref &&
            entry_is_linkable(entry)) {
          *IMAGE_PUSH(native, native_count) = entry;
          *IMAGE_PUSH(native_bindings, parallel_count) =
              recorder->binding_count - 1;
        }
      }
    }
  }
  if (!only) {
    for (size_t i = 0; i < SEEN_BUCKETS; ++i) {
      for (SeenBinding *seen = recorder->seen[i]; seen; seen = seen->next) {
        if (seen->scan == recorder->scan || !seen->fingerprint)
          continue;
        seen->fingerprint = 0;
        RecordedBinding *binding =
            IMAGE_PUSH(recorder->bindings, recorder->binding_count);
        *binding = (RecordedBinding){.name = image_strdup(seen->name),
                                     .op = recorder->current,
                                     .kind = IMAGE_BINDING_REMOVED,
                                     .address = image_strdup(""),
                                     .type = image_strdup(""),
                                     .signature = image_strdup(""),
                                     .doc = image_strdup(""),
                                     .source_name = image_strdup("")};
      }
    }
  }
  if (native_count) {
    char(*names)[REPL_ADAPTER_NAME_SIZE] =
        calloc(native_count, sizeof(*names));
    if (!names)
      abort();
    char module_name[REPL_ADAPTER_NAME_SIZE / 2];
    snprintf(module_name, sizeof(module_name), "__monad_image_adapter_%zu",
             recorder->adapter_modules++);
    LLVMModuleRef module = repl_emit_native_adapters(
        repl, native, native_count, module_name, names);
    recorder_emit(recorder, module);
    LLVMDisposeModule(module);
    for (size_t i = 0; i < native_count; ++i) {
      RecordedBinding *binding = &recorder->bindings[native_bindings[i]];
      free(binding->address);
      binding->address = image_strdup(names[i]);
    }
    free(names);
  }
  free(native);
  free(native_bindings);
}

static void recorder_code(void *context, REPLContext *repl, LLVMModuleRef module,
                          const char *wrapper) {
  MonadLiveRecorder *recorder = context;
  if (recorder->frozen)
    return;
  LLVMModuleRef copy = LLVMCloneModule(module);
  recorder_emit(recorder, copy);
  LLVMDisposeModule(copy);
  /* The boot operation is scanned once, after every core import. */
  if (recorder->op_count) {
    RecordedOp *op = &recorder->ops[recorder->current];
    *IMAGE_PUSH(op->wrappers, op->wrapper_count) = image_strdup(wrapper);
    if (op->kind != IMAGE_OP_BOOT)
      recorder_scan(recorder, repl, NULL);
  }
}

MonadLiveRecorder *monad_live_recorder_create(void) {
#if IMAGE_SUPPORTED
  MonadLiveRecorder *recorder = calloc(1, sizeof(*recorder));
  if (!recorder)
    return NULL;
  const char *temporary = getenv("TMPDIR");
  char directory[4096];
  snprintf(directory, sizeof(directory), "%s/monad-live-image-XXXXXX",
           temporary && *temporary ? temporary : "/tmp");
  if (!mkdtemp(directory)) {
    fprintf(stderr, "monad: cannot create %s: %s\n", directory,
            strerror(errno));
    free(recorder);
    return NULL;
  }
  recorder->directory = image_strdup(directory);
  recorder->hooks = (ReplImageHooks){.context = recorder,
                                     .module = recorder_module,
                                     .code = recorder_code};
  *IMAGE_PUSH(recorder->ops, recorder->op_count) =
      (RecordedOp){.kind = IMAGE_OP_BOOT};
  repl_set_image_hooks(&recorder->hooks);
  return recorder;
#else
  fputs("monad: live images are not supported on this platform\n", stderr);
  return NULL;
#endif
}

void monad_live_recorder_boot(MonadLiveRecorder *recorder, REPLContext *repl) {
  recorder_scan(recorder, repl, NULL);
}

void monad_live_recorder_publish(MonadLiveRecorder *recorder, REPLContext *repl,
                                 const char *name, const char *symbol,
                                 const char *type, bool function,
                                 bool closure_abi, bool has_environment) {
  RecordedOp *op = recorder_add(recorder, repl, IMAGE_OP_PUBLISH);
  if (!op)
    return;
  op->name = image_strdup(name);
  op->symbol = image_strdup(symbol);
  op->type = image_strdup(type);
  op->function = function;
  op->closure_abi = closure_abi;
  op->has_environment = has_environment;
  size_t outer = recorder->current;
  recorder->current = recorder->op_count - 1;
  recorder_scan(recorder, repl, name);
  recorder->current = outer;
}

static void recorder_add_form(RecordedOp *op, const char *source,
                              const char *source_name, bool quiet) {
  RecordedForm *form = IMAGE_PUSH(op->forms, op->form_count);
  form->source = image_strdup(source);
  form->source_name = image_strdup(source_name);
  form->quiet = quiet;
}

size_t monad_live_recorder_run_begin(MonadLiveRecorder *recorder,
                                     REPLContext *repl, const char *source,
                                     const char *source_name, bool quiet) {
  size_t outer = recorder->current;
  RecordedOp *op = recorder_add(recorder, repl, IMAGE_OP_RUN);
  if (op) {
    recorder_add_form(op, source, source_name, quiet);
    recorder->current = recorder->op_count - 1;
  }
  return outer;
}

void monad_live_recorder_run_end(MonadLiveRecorder *recorder, size_t token,
                                 bool ok) {
  if (!ok)
    recorder_freeze(recorder, recorder->current, "an evaluation failed");
  recorder->current = token;
}

void monad_live_recorder_batch_begin(MonadLiveRecorder *recorder,
                                     REPLContext *repl) {
  (void)recorder_add(recorder, repl, IMAGE_OP_BATCH);
}

void monad_live_recorder_batch_form(MonadLiveRecorder *recorder,
                                    const char *source, const char *source_name,
                                    bool quiet, bool ok) {
  if (recorder->frozen)
    return;
  if (!ok) {
    recorder_freeze(recorder, recorder->op_count - 1, "a batch form failed");
    return;
  }
  recorder_add_form(&recorder->ops[recorder->op_count - 1], source, source_name,
                    quiet);
}

size_t monad_live_recorder_batch_commit(MonadLiveRecorder *recorder,
                                        bool commit) {
  size_t outer = recorder->current;
  if (!recorder->frozen) {
    if (commit)
      recorder->current = recorder->op_count - 1;
    else
      recorder_freeze(recorder, recorder->op_count - 1, "a batch was aborted");
  }
  return outer;
}

/* ── Writing ───────────────────────────────────────────────────────────── */

typedef struct ImageWriter {
  FILE *text;    /* assembler source */
  FILE *strings; /* included string pool */
  size_t offset;
} ImageWriter;

static void write_number(ImageWriter *writer, int64_t value) {
  fprintf(writer->text, ".quad %lld\n", (long long)value);
}

static void write_string(ImageWriter *writer, const char *text) {
  size_t length = strlen(text ? text : "") + 1;
  fwrite(text ? text : "", 1, length, writer->strings);
  fprintf(writer->text, ".quad .Lstrings+%zu\n", writer->offset);
  writer->offset += length;
}

static void write_symbol_name(ImageWriter *writer, const char *symbol) {
  fputc('"', writer->text);
  for (const char *p = symbol; *p; ++p) {
    if (*p == '"' || *p == '\\')
      fputc('\\', writer->text);
    fputc(*p, writer->text);
  }
  fputc('"', writer->text);
}

static void write_symbol(ImageWriter *writer, const char *symbol) {
  if (!symbol || !*symbol) {
    write_number(writer, 0);
    return;
  }
  /* Unresolvable symbols become null and send the query to the compiler. */
  fputs(".weak ", writer->text);
  write_symbol_name(writer, symbol);
  fputs("\n.quad ", writer->text);
  write_symbol_name(writer, symbol);
  fputc('\n', writer->text);
}

static void write_label(ImageWriter *writer, const char *label, size_t index,
                        size_t count) {
  if (count)
    fprintf(writer->text, ".quad .L%s%zu\n", label, index);
  else
    write_number(writer, 0);
}

static void write_form(ImageWriter *writer, const RecordedForm *form) {
  size_t newlines = strspn(form->source, "\n");
  size_t spaces = strspn(form->source + newlines, " ");
  write_number(writer, (int64_t)newlines);
  write_number(writer, (int64_t)spaces);
  write_string(writer, form->source + newlines + spaces);
  write_string(writer, form->source_name);
  write_number(writer, form->quiet);
}

static void write_op_parts(ImageWriter *writer, const RecordedOp *op,
                           size_t index) {
  fprintf(writer->text, ".Lforms%zu:\n", index);
  for (size_t i = 0; i < op->form_count; ++i)
    write_form(writer, &op->forms[i]);
  fprintf(writer->text, ".Lwrappers%zu:\n", index);
  for (size_t i = 0; i < op->wrapper_count; ++i)
    write_symbol(writer, op->wrappers[i]);
  fprintf(writer->text, ".Lmodules%zu:\n", index);
  for (size_t i = 0; i < op->module_count; ++i) {
    write_string(writer, op->modules[i].library);
    write_string(writer, op->modules[i].initializer);
  }
}

static void write_op(ImageWriter *writer, const RecordedOp *op, size_t index) {
  bool publish = op->kind == IMAGE_OP_PUBLISH;
  write_number(writer, op->kind);
  write_number(writer, op->expression);
  write_number(writer, op->wrapper);
  write_string(writer, op->name);
  write_string(writer, op->symbol);
  write_string(writer, op->type);
  write_number(writer, op->function);
  write_number(writer, op->closure_abi);
  write_label(writer, "slot", index, publish && op->function);
  write_label(writer, "environment", index, publish && op->has_environment);
  write_label(writer, "forms", index, op->form_count);
  write_number(writer, (int64_t)op->form_count);
  write_label(writer, "wrappers", index, op->wrapper_count);
  write_number(writer, (int64_t)op->wrapper_count);
  write_label(writer, "modules", index, op->module_count);
  write_number(writer, (int64_t)op->module_count);
}

static void write_binding(ImageWriter *writer, const RecordedBinding *binding,
                          size_t index) {
  write_string(writer, binding->name);
  write_number(writer, (int64_t)binding->op);
  write_number(writer, binding->kind);
  write_number(writer, binding->control_kind);
  write_symbol(writer, binding->address);
  write_number(writer, binding->cell_kind);
  write_number(writer, (int64_t)binding->cell_size);
  write_string(writer, binding->type);
  write_string(writer, binding->signature);
  write_string(writer, binding->doc);
  write_string(writer, binding->source_name);
  write_number(writer, binding->line);
  write_number(writer, binding->column);
  write_number(writer, binding->minimum_arity);
  write_number(writer, binding->maximum_arity);
  write_number(writer, (int64_t)binding->parameter_count);
  write_number(writer, (int64_t)binding->rest_mask);
  write_label(writer, "parameters", index, binding->parameter_count);
}

static int compare_bindings(const void *left, const void *right) {
  const RecordedBinding *a = left, *b = right;
  int names = strcmp(a->name, b->name);
  return names ? names : (a->op > b->op) - (a->op < b->op);
}

static bool stat_input(const char *path, ImageInput *input) {
  struct stat status;
  if (stat(path, &status) != 0)
    return false;
  *input = (ImageInput){.path = path,
                        .size = (uint64_t)status.st_size,
                        .seconds = (uint64_t)status.st_mtim.tv_sec,
                        .nanoseconds = (uint64_t)status.st_mtim.tv_nsec};
  return true;
}

static size_t write_input(ImageWriter *writer, const char *path) {
  ImageInput input;
  if (!stat_input(path, &input))
    return 0;
  write_string(writer, path);
  write_number(writer, (int64_t)input.size);
  write_number(writer, (int64_t)input.seconds);
  write_number(writer, (int64_t)input.nanoseconds);
  return 1;
}

/* The generated code names each publication by its linker symbol.  Route
 * functions through a slot that the loader fills when the host repeats the
 * publication, and give each host context its own cell. */
static void write_publications(ImageWriter *writer,
                               const MonadLiveRecorder *recorder) {
  fputs(".text\n", writer->text);
  for (size_t i = 0; i < recorder->op_count; ++i) {
    const RecordedOp *op = &recorder->ops[i];
    if (op->kind != IMAGE_OP_PUBLISH || !op->function)
      continue;
    fputs(".globl ", writer->text);
    write_symbol_name(writer, op->symbol);
    fputs("\n.hidden ", writer->text);
    write_symbol_name(writer, op->symbol);
    fputc('\n', writer->text);
    write_symbol_name(writer, op->symbol);
    fputs(":\n", writer->text);
#if defined(__aarch64__)
    fprintf(writer->text, IMAGE_STUB_FORMAT, i, i);
#else
    fprintf(writer->text, IMAGE_STUB_FORMAT, i);
#endif
  }
  fputs(".bss\n.balign 16\n", writer->text);
  for (size_t i = 0; i < recorder->op_count; ++i) {
    const RecordedOp *op = &recorder->ops[i];
    if (op->kind != IMAGE_OP_PUBLISH)
      continue;
    if (op->function)
      fprintf(writer->text, ".Lslot%zu: .skip 8\n", i);
    if (op->has_environment) {
      char symbol[96];
      repl_closure_environment_symbol(op->name, op->symbol, symbol,
                                      sizeof(symbol));
      fprintf(writer->text, ".globl %s\n.hidden %s\n%s:\n", symbol, symbol,
              symbol);
      fprintf(writer->text, ".Lenvironment%zu: .skip 8\n", i);
    }
  }
  fputs(".balign 16\n", writer->text);
  for (size_t i = 0; i < repl_global_cell_count(); ++i) {
    const char *name;
    void *address;
    size_t size;
    int kind;
    repl_global_cell(i, &name, &address, &size, &kind);
    fputs(".globl ", writer->text);
    write_symbol_name(writer, name);
    fputs("\n.hidden ", writer->text);
    write_symbol_name(writer, name);
    fputc('\n', writer->text);
    write_symbol_name(writer, name);
    fprintf(writer->text, ": .skip %u\n", REPL_GLOBAL_CELL_SIZE);
  }
}

static void write_tables(ImageWriter *writer, MonadLiveRecorder *recorder,
                         const char *host_id) {
  qsort(recorder->bindings, recorder->binding_count,
        sizeof(*recorder->bindings), compare_bindings);
  fputs(".section .data.rel.ro,\"aw\"\n.balign 16\n", writer->text);
  for (size_t i = 0; i < recorder->op_count; ++i)
    write_op_parts(writer, &recorder->ops[i], i);
  for (size_t i = 0; i < recorder->binding_count; ++i) {
    const RecordedBinding *binding = &recorder->bindings[i];
    if (binding->parameter_count)
      fprintf(writer->text, ".Lparameters%zu:\n", i);
    for (size_t j = 0; j < binding->parameter_count; ++j)
      write_string(writer, binding->parameters[j]);
  }
  fputs(".Lops:\n", writer->text);
  for (size_t i = 0; i < recorder->op_count; ++i)
    write_op(writer, &recorder->ops[i], i);
  fputs(".Lbindings:\n", writer->text);
  size_t binding_count = 0;
  for (size_t i = 0; i < recorder->binding_count; ++i)
    if (recorder->bindings[i].op < recorder->op_count) {
      write_binding(writer, &recorder->bindings[i], i);
      binding_count++;
    }
  fputs(".Lcells:\n", writer->text);
  size_t cell_count = repl_global_cell_count();
  for (size_t i = 0; i < cell_count; ++i) {
    const char *name;
    void *address;
    size_t size;
    int kind;
    repl_global_cell(i, &name, &address, &size, &kind);
    write_string(writer, name);
    write_symbol(writer, name);
    write_number(writer, (int64_t)size);
    write_number(writer, kind);
  }
  fputs(".Linputs:\n", writer->text);
  size_t input_count = 0;
  const char **sources = repl_get_compiled_source_paths();
  for (size_t i = 0; sources && sources[i]; ++i)
    input_count += write_input(writer, sources[i]);
  free(sources);
  for (size_t i = 0; i < recorder->op_count; ++i)
    for (size_t j = 0; j < recorder->ops[i].module_count; ++j)
      input_count += write_input(writer, recorder->ops[i].modules[j].library);

  fputs(".globl " IMAGE_SYMBOL "\n" IMAGE_SYMBOL ":\n", writer->text);
  write_string(writer, IMAGE_MAGIC);
  write_string(writer, host_id);
  fputs(".quad .Lops\n", writer->text);
  write_number(writer, (int64_t)recorder->op_count);
  fputs(".quad .Lbindings\n", writer->text);
  write_number(writer, (int64_t)binding_count);
  fputs(".quad .Lcells\n", writer->text);
  write_number(writer, (int64_t)cell_count);
  fputs(".quad .Linputs\n", writer->text);
  write_number(writer, (int64_t)input_count);
  write_number(writer, recorder->final_expression);
  write_number(writer, recorder->final_wrapper);
}

bool monad_live_recorder_write(MonadLiveRecorder *recorder,
                               const REPLContext *repl, const char *path,
                               const char *host_id) {
  if (!recorder || recorder->broken || !path || !host_id || !*host_id)
    return false;
  if (!recorder->frozen)
    repl_sequence(repl, &recorder->final_expression, &recorder->final_wrapper);
  recorder->frozen = true;
  char text_path[4096], strings_path[4096], partial[4096], command[16384];
  snprintf(text_path, sizeof(text_path), "%s/image.s", recorder->directory);
  snprintf(strings_path, sizeof(strings_path), "%s/strings",
           recorder->directory);
  snprintf(partial, sizeof(partial), "%s.%ld", path, (long)getpid());
  ImageWriter writer = {.text = fopen(text_path, "w"),
                        .strings = fopen(strings_path, "w")};
  bool ok = writer.text && writer.strings;
  if (ok) {
    write_publications(&writer, recorder);
    write_tables(&writer, recorder, host_id);
    fprintf(writer.text,
            ".section .rodata\n.Lstrings: .incbin \"%s\"\n"
            ".section .note.GNU-stack,\"\",%%progbits\n",
            strings_path);
    ok = !ferror(writer.text) && !ferror(writer.strings);
  }
  if (writer.text)
    ok = fclose(writer.text) == 0 && ok;
  if (writer.strings)
    ok = fclose(writer.strings) == 0 && ok;
  if (ok) {
    /* A binding's getter is emitted again with every redefinition; each copy
     * reads the same cell, so the first one is as good as any other. */
    int used = snprintf(command, sizeof(command),
                        "cc -shared -nostdlib -Wl,-Bsymbolic -Wl,-z,muldefs "
                        "-Wl,--hash-style=gnu -o '%s' '%s' '%s'/*.o",
                        partial, text_path, recorder->directory);
    /* Imported modules become dependencies, so the loader maps them first. */
    for (size_t i = 0; i < recorder->op_count; ++i)
      for (size_t j = 0; j < recorder->ops[i].module_count; ++j)
        if (used > 0 && (size_t)used < sizeof(command))
          used += snprintf(command + used, sizeof(command) - (size_t)used,
                           " '%s'", recorder->ops[i].modules[j].library);
    ok = used > 0 && (size_t)used < sizeof(command) && system(command) == 0;
  }
  if (ok) {
    /* Without a slash dlopen searches the library path instead. */
    char loadable[sizeof(partial) + 2];
    snprintf(loadable, sizeof(loadable), "%s%s",
             strchr(partial, '/') ? "" : "./", partial);
    void *library = dlopen(loadable, RTLD_NOW | RTLD_LOCAL);
    if (!library) {
      fprintf(stderr, "monad: the live image does not load: %s\n", dlerror());
      ok = false;
    } else
      dlclose(library);
  }
  if (ok)
    ok = rename(partial, path) == 0;
  if (!ok) {
    fprintf(stderr, "monad: could not write the live image %s\n", path);
    unlink(partial);
  }
  return ok;
}

void monad_live_recorder_destroy(MonadLiveRecorder *recorder) {
  if (!recorder)
    return;
  repl_set_image_hooks(NULL);
  char path[4200];
  bool keep = getenv("MONAD_LIVE_IMAGE_KEEP") != NULL;
  for (size_t i = 0; !keep && i < recorder->object_count; ++i) {
    snprintf(path, sizeof(path), "%s/%05zu.o", recorder->directory, i);
    unlink(path);
  }
  if (!keep) {
    snprintf(path, sizeof(path), "%s/image.s", recorder->directory);
    unlink(path);
    snprintf(path, sizeof(path), "%s/strings", recorder->directory);
    unlink(path);
    rmdir(recorder->directory);
  } else
    fprintf(stderr, "monad: live image inputs kept in %s\n",
            recorder->directory);
  for (size_t i = 0; i < recorder->binding_count; ++i) {
    RecordedBinding *binding = &recorder->bindings[i];
    free(binding->name);
    free(binding->address);
    free(binding->type);
    free(binding->signature);
    free(binding->doc);
    free(binding->source_name);
    for (size_t j = 0; j < binding->parameter_count; ++j)
      free(binding->parameters[j]);
  }
  free(recorder->bindings);
  /* The log itself lives as long as the build process that wrote it. */
  free(recorder->ops);
  free(recorder->directory);
  for (size_t i = 0; i < SEEN_BUCKETS; ++i)
    while (recorder->seen[i]) {
      SeenBinding *seen = recorder->seen[i];
      recorder->seen[i] = seen->next;
      free(seen->name);
      free(seen);
    }
  free(recorder);
}

/* ── Loading and matching ──────────────────────────────────────────────── */

typedef struct Publication {
  void *address;
  void *environment;
} Publication;

struct MonadLiveImage {
  const ImageHeader *header;
  void *library;
  int file;
  char path[64];
  ReplImageHooks hooks;
  size_t cursor; /* operations started so far */
  bool batch;
  size_t batch_forms;
  Publication *publications; /* indexed by operation */
};

static bool image_inputs_current(const ImageHeader *header) {
  for (uint64_t i = 0; i < header->input_count; ++i) {
    const ImageInput *input = &header->inputs[i];
    ImageInput now;
    if (!stat_input(input->path, &now) || now.size != input->size ||
        now.seconds != input->seconds || now.nanoseconds != input->nanoseconds)
      return false;
  }
  return true;
}

static bool image_load_modules(const ImageOp *op) {
  for (uint64_t i = 0; i < op->module_count; ++i) {
    void *library =
        dlopen(op->modules[i].library, RTLD_LAZY | RTLD_GLOBAL);
    if (!library)
      return false;
    void *symbol = dlsym(library, op->modules[i].initializer);
    void (*initialize)(void) = NULL;
    memcpy(&initialize, &symbol, sizeof(initialize));
    if (initialize && repl_note_module_initialized(op->modules[i].library)) {
      RuntimeAllocation previous =
        rt_set_allocation(RT_ALLOCATE_PERMANENT);
      initialize();
      rt_set_allocation(previous);
    }
  }
  return true;
}

static bool image_execute(const ImageOp *op, REPLContext *repl) {
  const char *source_name = op->form_count ? op->forms[0].source_name : NULL;
  bool ok = image_load_modules(op);
  for (uint64_t i = 0; ok && i < op->wrapper_count; ++i)
    ok = op->wrappers[i] && repl_run_native(repl, op->wrappers[i], source_name);
  return ok;
}

MonadLiveImage *monad_live_image_open(const char *path, const char *host_id,
                                      REPLContext *repl) {
  int file = open(path, O_RDONLY | O_CLOEXEC);
  if (file < 0)
    return NULL;
  MonadLiveImage *image = calloc(1, sizeof(*image));
  if (!image) {
    close(file);
    return NULL;
  }
  /* A rebuild replaces PATH.  Naming the open file keeps a later request for
   * the same library, from the compiler's symbol search, on this version. */
  image->file = file;
  snprintf(image->path, sizeof(image->path), "/proc/self/fd/%d", file);
  image->library = dlopen(image->path, RTLD_NOW | RTLD_LOCAL);
  const char *problem = image->library ? NULL : dlerror();
  if (image->library) {
    image->header = dlsym(image->library, IMAGE_SYMBOL);
    if (!image->header || strcmp(image->header->magic, IMAGE_MAGIC) != 0)
      problem = "it has another format";
    else if (!host_id || strcmp(image->header->host_id, host_id) != 0)
      problem = "it was built by another executable";
    else if (!image_inputs_current(image->header))
      problem = "a core module changed";
  }
  if (!problem) {
    image->publications =
        calloc(image->header->op_count, sizeof(*image->publications));
    if (!image->publications || !image_load_modules(&image->header->ops[0]))
      problem = "a core module does not load";
  }
  if (problem) {
    if (getenv("MONAD_LIVE_IMAGE_TRACE"))
      fprintf(stderr, "[live-image] %s not used: %s\n", path, problem);
    monad_live_image_close(image);
    return NULL;
  }
  for (uint64_t i = 0; i < image->header->cell_count; ++i) {
    const ImageCell *cell = &image->header->cells[i];
    (void)repl_adopt_global_cell(cell->name, cell->address, cell->size,
                                 (int)cell->kind);
  }
  image->cursor = 1;
  (void)image_execute(&image->header->ops[0], repl);
  return image;
}

void monad_live_image_close(MonadLiveImage *image) {
  if (!image)
    return;
  /* Closures and cells outlive the evaluator in host-owned values, so a used
   * library stays mapped. */
  if (image->library && !image->cursor)
    dlclose(image->library);
  close(image->file);
  free(image->publications);
  free(image);
}

static const ImageOp *image_next(const MonadLiveImage *image) {
  return image->cursor < image->header->op_count
             ? &image->header->ops[image->cursor]
             : NULL;
}

static bool image_same_form(const ImageSource *form, const char *source,
                            const char *source_name, bool quiet) {
  size_t newlines = strspn(source, "\n");
  if (newlines != form->newlines || quiet != (form->quiet != 0))
    return false;
  size_t spaces = strspn(source + newlines, " ");
  return spaces == form->spaces &&
         strcmp(source + newlines + spaces, form->text) == 0 &&
         strcmp(source_name, form->source_name) == 0;
}

static void image_trace_difference(const MonadLiveImage *image,
                                   const char *call, const char *detail) {
  if (!getenv("MONAD_LIVE_IMAGE_TRACE"))
    return;
  fprintf(stderr, "[live-image] operation %zu of %llu differs: %s %.*s\n",
          image->cursor, (unsigned long long)image->header->op_count, call,
          (int)strcspn(detail + strspn(detail, " \n"), "\n"),
          detail + strspn(detail, " \n"));
  const ImageOp *op = image_next(image);
  if (!op)
    return;
  if (op->kind == IMAGE_OP_PUBLISH) {
    fprintf(stderr, "[live-image] recorded: publish %s\n", op->name);
    return;
  }
  uint64_t at = image->batch ? image->batch_forms : 0;
  const ImageSource *form = at < op->form_count ? &op->forms[at] : NULL;
  fprintf(stderr, "[live-image] recorded: kind %d, form %llu of %llu%s, %s %.*s\n",
          (int)op->kind, (unsigned long long)at,
          (unsigned long long)op->form_count, image->batch ? " (batch)" : "",
          form ? form->source_name : "none",
          form ? (int)strcspn(form->text, "\n") : 0, form ? form->text : "");
}

MonadLiveImageStatus
monad_live_image_publish(MonadLiveImage *image, const char *name,
                         const char *symbol, const char *type, void *address,
                         void *environment, bool function, bool closure_abi) {
  const ImageOp *op = image_next(image);
  if (!op || image->batch || op->kind != IMAGE_OP_PUBLISH || !address ||
      function != (op->function != 0) ||
      closure_abi != (op->closure_abi != 0) || !function ||
      (environment != NULL) != (op->environment_slot != NULL) ||
      strcmp(name, op->name) != 0 || strcmp(symbol, op->symbol) != 0 ||
      strcmp(type, op->type) != 0) {
    image_trace_difference(image, "publish", name);
    return MONAD_LIVE_IMAGE_DIFFERS;
  }
  *op->address_slot = address;
  if (op->environment_slot)
    *op->environment_slot = environment;
  image->publications[image->cursor++] =
      (Publication){.address = address, .environment = environment};
  return MONAD_LIVE_IMAGE_OK;
}

MonadLiveImageStatus monad_live_image_run(MonadLiveImage *image,
                                          REPLContext *repl, const char *source,
                                          const char *source_name, bool quiet) {
  const ImageOp *op = image_next(image);
  if (op && image->batch) {
    if (image->batch_forms < op->form_count &&
        image_same_form(&op->forms[image->batch_forms], source, source_name,
                        quiet)) {
      image->batch_forms++;
      return MONAD_LIVE_IMAGE_OK;
    }
  } else if (op && op->kind == IMAGE_OP_RUN &&
             image_same_form(&op->forms[0], source, source_name, quiet)) {
    image->cursor++;
    return image_execute(op, repl) ? MONAD_LIVE_IMAGE_OK
                                   : MONAD_LIVE_IMAGE_FAILED;
  }
  if (getenv("MONAD_LIVE_IMAGE_TRACE"))
    fprintf(stderr, "[live-image] %s: %s\n", source_name,
            quiet ? "quiet" : "not quiet");
  image_trace_difference(image, "evaluate", source);
  return MONAD_LIVE_IMAGE_DIFFERS;
}

bool monad_live_image_batch_begin(MonadLiveImage *image) {
  const ImageOp *op = image_next(image);
  if (!op || image->batch || op->kind != IMAGE_OP_BATCH)
    return false;
  image->batch = true;
  image->batch_forms = 0;
  return true;
}

bool monad_live_image_batch_open(const MonadLiveImage *image) {
  return image->batch;
}

MonadLiveImageStatus monad_live_image_batch_end(MonadLiveImage *image,
                                                REPLContext *repl,
                                                bool commit) {
  const ImageOp *op = image_next(image);
  if (!image->batch || !op || !commit ||
      image->batch_forms != op->form_count) {
    image_trace_difference(image, "end a batch", "early");
    return MONAD_LIVE_IMAGE_DIFFERS;
  }
  image->batch = false;
  image->cursor++;
  return image_execute(op, repl) ? MONAD_LIVE_IMAGE_OK
                                 : MONAD_LIVE_IMAGE_FAILED;
}

/* ── Hydration ─────────────────────────────────────────────────────────── */

static bool image_replay_form(REPLContext *repl, const ImageSource *form) {
  size_t prefix = form->newlines + form->spaces;
  size_t length = strlen(form->text);
  char *source = malloc(prefix + length + 1);
  if (!source)
    return false;
  memset(source, '\n', form->newlines);
  memset(source + form->newlines, ' ', form->spaces);
  memcpy(source + prefix, form->text, length + 1);
  bool outer = repl->suppress_result_output;
  repl->suppress_result_output = form->quiet != 0;
  bool ok = repl_eval_source(repl, source, form->source_name);
  repl->suppress_result_output = outer;
  free(source);
  return ok;
}

static bool image_replay_op(const ImageOp *op, const Publication *publication,
                            REPLContext *repl) {
  repl_set_sequence(repl, (unsigned int)op->expression,
                    (unsigned int)op->wrapper);
  if (op->kind == IMAGE_OP_PUBLISH)
    return repl_publish_external_function_with_context(
        repl, op->name, op->symbol, op->type, publication->address,
        publication->environment, op->closure_abi != 0);
  if (op->kind == IMAGE_OP_RUN)
    return image_replay_form(repl, &op->forms[0]);
  if (!repl_eval_batch_begin(repl))
    return false;
  bool ok = true;
  for (uint64_t i = 0; ok && i < op->form_count; ++i)
    ok = image_replay_form(repl, &op->forms[i]);
  return repl_eval_batch_end(repl, ok) && ok;
}

void monad_live_image_hydrate(MonadLiveImage *image, REPLContext *repl) {
  struct timespec start, end;
  clock_gettime(CLOCK_MONOTONIC, &start);
  repl_reset_diagnostic(repl);
  image->hooks = (ReplImageHooks){.replaying = true, .library = image->path};
  repl_set_image_hooks(&image->hooks);
  wisp_set_preserve_macros(true);
  repl_init_embedded(repl);
  for (size_t i = 1; i < image->cursor; ++i) {
    const ImageOp *op = &image->header->ops[i];
    if (!image_replay_op(op, &image->publications[i], repl))
      fprintf(stderr, "monad: live image operation %zu did not replay: %s\n", i,
              repl_last_diagnostic(repl) ? repl_last_diagnostic(repl)
                                         : "unknown error");
  }
  repl_set_image_hooks(NULL);
  /* New definitions must not reuse a generation that the image contains. */
  repl_set_sequence(repl, (unsigned int)image->header->final_expression + 1,
                    (unsigned int)image->header->final_wrapper + 1);
  if (image->batch) {
    const ImageOp *op = image_next(image);
    image->batch = false;
    bool ok = repl_eval_batch_begin(repl);
    for (size_t i = 0; ok && op && i < image->batch_forms; ++i)
      ok = image_replay_form(repl, &op->forms[i]);
  }
  clock_gettime(CLOCK_MONOTONIC, &end);
  if (getenv("MONAD_LIVE_IMAGE_TRACE"))
    fprintf(stderr, "[live-image] compiler ready after %.1f ms\n",
            (double)(end.tv_sec - start.tv_sec) * 1e3 +
                (double)(end.tv_nsec - start.tv_nsec) / 1e6);
}

/* ── Reflection ────────────────────────────────────────────────────────── */

/* The newest version of the binding at or before the current operation.
 * FIRST indexes any record of its name group. */
static const ImageBinding *image_current_version(const MonadLiveImage *image,
                                                 uint64_t first,
                                                 uint64_t *next) {
  const ImageBinding *bindings = image->header->bindings;
  const ImageBinding *current = NULL;
  uint64_t i = first;
  for (; i < image->header->binding_count &&
         strcmp(bindings[i].name, bindings[first].name) == 0;
       ++i)
    if (bindings[i].op < image->cursor)
      current = &bindings[i];
  if (next)
    *next = i;
  return current && current->kind != IMAGE_BINDING_REMOVED ? current : NULL;
}

static const ImageBinding *image_binding(const MonadLiveImage *image,
                                         const char *name) {
  uint64_t low = 0, high = image->header->binding_count;
  while (low < high) {
    uint64_t middle = low + (high - low) / 2;
    if (strcmp(image->header->bindings[middle].name, name) < 0)
      low = middle + 1;
    else
      high = middle;
  }
  return low < image->header->binding_count &&
                 strcmp(image->header->bindings[low].name, name) == 0
             ? image_current_version(image, low, NULL)
             : NULL;
}

bool monad_live_image_bindings(MonadLiveImage *image,
                               MonadControlBinding *records, uint32_t capacity,
                               uint32_t *count, bool *truncated) {
  *count = 0;
  *truncated = false;
  for (uint64_t i = 0; i < image->header->binding_count;) {
    const ImageBinding *binding = image_current_version(image, i, &i);
    if (!binding || strncmp(binding->name, "__", 2) == 0)
      continue;
    if (*count == capacity) {
      *truncated = true;
      break;
    }
    MonadControlBinding *record = &records[(*count)++];
    record->kind = (MonadControlBindingKind)binding->control_kind;
    snprintf(record->name, sizeof(record->name), "%s", binding->name);
    snprintf(record->type, sizeof(record->type), "%s", binding->type);
    snprintf(record->doc, sizeof(record->doc), "%s", binding->doc);
  }
  return true;
}

bool monad_live_image_has_binding(const MonadLiveImage *image,
                                  const char *name) {
  return image_binding(image, name) != NULL;
}

MonadLiveImageStatus monad_live_image_value(MonadLiveImage *image,
                                            const char *name,
                                            RuntimeValue **value) {
  *value = NULL;
  const ImageBinding *binding = image_binding(image, name);
  if (!binding || binding->kind == IMAGE_BINDING_PLAIN)
    return MONAD_LIVE_IMAGE_FAILED;
  if (!binding->address)
    return MONAD_LIVE_IMAGE_DIFFERS;
  bool ok = false;
  if (binding->kind == IMAGE_BINDING_CELL) {
    ok = repl_box_global_cell(binding->address, binding->cell_size,
                              (int)binding->cell_kind, value);
  } else if (binding->kind == IMAGE_BINDING_CLOSURE) {
    int64_t arity = binding->maximum_arity >= 0 ? binding->maximum_arity
                                                : -binding->minimum_arity - 1;
    *value = rt_value_closure_with_context_named(binding->address, NULL,
                                                 (int)arity, binding->name);
    ok = *value != NULL;
  } else {
    RuntimeValue *(*construct)(void) = NULL;
    memcpy(&construct, &binding->address, sizeof(construct));
    *value = construct();
    ok = *value != NULL;
  }
  return ok ? MONAD_LIVE_IMAGE_OK : MONAD_LIVE_IMAGE_FAILED;
}

bool monad_live_image_scalar(MonadLiveImage *image, const char *name,
                             const void **address, size_t *size,
                             MonadLiveScalarKind *kind) {
  const ImageBinding *binding = image_binding(image, name);
  if (!binding || binding->kind != IMAGE_BINDING_CELL || !binding->address)
    return false;
  int scalar = repl_cell_kind((int)binding->cell_kind);
  if (!scalar)
    return false;
  *address = binding->address;
  *size = binding->cell_size;
  *kind = (MonadLiveScalarKind)scalar;
  return true;
}

bool monad_live_image_assign(MonadLiveImage *image, const char *name,
                             RuntimeValue *value) {
  const ImageBinding *binding = image_binding(image, name);
  return binding && binding->kind == IMAGE_BINDING_CELL && binding->address &&
         repl_assign_global_cell(binding->address, binding->cell_size,
                                 (int)binding->cell_kind, value);
}

bool monad_live_image_definition(MonadLiveImage *image, const char *name,
                                 MonadLiveDefinitionInfo *info) {
  const ImageBinding *binding = image_binding(image, name);
  if (!binding)
    return false;
  info->source_name = binding->source_name;
  snprintf(info->type_signature, sizeof(info->type_signature), "%s",
           binding->signature);
  info->line = (uint32_t)binding->line;
  info->column = (uint32_t)binding->column;
  info->minimum_arity = (int)binding->minimum_arity;
  info->maximum_arity = (int)binding->maximum_arity;
  info->parameter_count = binding->parameter_count;
  for (size_t i = 0; i < binding->parameter_count; ++i) {
    info->parameter_names[i] = binding->parameters[i];
    info->parameter_is_rest[i] = binding->rest_mask >> i & 1;
  }
  return true;
}
