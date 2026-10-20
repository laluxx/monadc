/// test_emit_cli.c — MDIR-to-x86-64 CLI emission contract
//// Artifact load, assembly file output, and native execution
#include "ir.h"
#include "native_cli.h"

#include <dlfcn.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#if defined(__x86_64__) && defined(__linux__)
static ir_inst_t instruction(ir_op_t op) {
  ir_inst_t in = {0};
  in.op = op;
  in.dst = in.a = in.b = in.c = in.d = in.e = in.f = -1;
  return in;
}

static int fail(const char *stage, const char *detail) {
  fprintf(stderr, "emit CLI: %s failed%s%s\n", stage,
          detail && *detail ? ": " : "", detail && *detail ? detail : "");
  return 1;
}

int main(void) {
  char directory[] = "/tmp/monad-emit-cli-XXXXXX";
  if (!mkdtemp(directory))
    return fail("temporary directory", "mkdtemp failed");

  char input_path[256], assembly_path[256], shared_path[256];
  snprintf(input_path, sizeof(input_path), "%s/function.mdir", directory);
  snprintf(assembly_path, sizeof(assembly_path), "%s/function.s", directory);
  snprintf(shared_path, sizeof(shared_path), "%s/function.so", directory);

  ir_func_t ir = {0};
  ir_inst_t constant = instruction(IR_CONST_I64);
  constant.imm = 42;
  int value = ir_emit(&ir, constant);
  ir_inst_t ret = instruction(IR_RET);
  ret.a = value;
  FILE *input = fopen(input_path, "wb");
  if (value >= 0 && input)
    (void)ir_emit(&ir, ret);
  bool artifact_written =
      value >= 0 && input && ir_dump_binary(input, &ir, "cli_fixture");
  if (input && fclose(input) != 0)
    artifact_written = false;
  ir_func_free(&ir);
  if (!artifact_written) {
    remove(input_path);
    rmdir(directory);
    return fail("MDIR fixture", "could not serialize verified fixture IR");
  }

  if (native_cli_emit_x86_64(input_path, NULL) != 0) {
    remove(input_path);
    remove(assembly_path);
    rmdir(directory);
    return fail("native emitter CLI", "failed to emit assembly");
  }
  char command[768];
  snprintf(command, sizeof(command), "cc -shared -fPIC -o '%s' '%s'",
           shared_path, assembly_path);
  if (system(command) != 0) {
    remove(input_path);
    remove(assembly_path);
    remove(shared_path);
    rmdir(directory);
    return fail("assembler/linker", "emitted assembly did not build");
  }

  void *image = dlopen(shared_path, RTLD_NOW | RTLD_LOCAL);
  if (!image) {
    const char *error = dlerror();
    remove(input_path);
    remove(assembly_path);
    remove(shared_path);
    rmdir(directory);
    return fail("native load", error);
  }
  dlerror();
  void *address = dlsym(image, "monad_native_entry");
  const char *symbol_error = dlerror();
  int64_t (*entry)(void) = NULL;
  if (!symbol_error)
    memcpy(&entry, &address, sizeof(entry));
  int rc =
      !symbol_error && entry && entry() == 42
          ? 0
          : fail("native result", symbol_error ? symbol_error : "expected 42");

  dlclose(image);
  remove(input_path);
  remove(assembly_path);
  remove(shared_path);
  rmdir(directory);
  if (rc == 0)
    puts("emit CLI: verified MDIR -> x86-64 assembly -> native result 42");
  return rc;
}
#else
int main(void) {
  puts("emit CLI: skipped (requires Linux x86-64)");
  return 0;
}
#endif
