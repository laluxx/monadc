/*
 * End-to-end emitter proof: hand-built IR -> machine form -> x86-64 bytes
 * -> ELF64 relocatable object on disk.
 *
 * The IR is `int64_t emit42(void)`: CONST 40, CONST 2, ADD, RET. The
 * Python contract links the produced object against a C harness and runs
 * it, then audits the object with binutils.
 *
 * Pipeline exercised: native_emit_elf64_object_from_nirs ->
 *   mach_lower_nir (machine.c) -> regalloc + x64_mach_build_bundle
 *   (x64_encode.c) -> native_emit_elf64_x64_object_bundle_code
 *   (object_format.c).
 */
#include "emit_internal.h"
#include "objbuf.h"

#include <stdio.h>
#include <stdlib.h>

int main(int argc, char **argv) {
  if (argc < 2) {
    fprintf(stderr, "usage: %s <output.o>\n", argv[0]);
    return 2;
  }

  ir_func_t f = {0};
  ir_inst_t prog[] = {
      {.op = IR_CONST_I64, .dst = 0, .imm = 40},
      {.op = IR_CONST_I64, .dst = 1, .imm = 2},
      {.op = IR_ADD_I64, .dst = 2, .a = 0, .b = 1},
      {.op = IR_RET, .dst = -1, .a = 2, .effects = IR_EFFECT_CONTROL},
  };
  f.data = prog;
  f.len = 4;
  f.next_value = 3;

  /* Verify the IR before emitting: verify-after-every-stage discipline. */
  char err[256];
  if (!ir_verify(&f, err, sizeof err)) {
    fprintf(stderr, "emit-e2e: IR rejected: %s\n", err);
    return 1;
  }

  native_target_info_t target;
  native_target_request_t req = {"x86_64-pc-linux-gnu", NATIVE_BACKEND_X86_64,
                                 NATIVE_ABI_SYSV, false};
  if (!native_target_info_init(&target, &req)) {
    fprintf(stderr, "emit-e2e: target init failed\n");
    return 1;
  }

  if (!native_emit_elf64_object_from_nirs(&f, NULL, NULL, 0, &target, argv[1],
                                          "emit42", false, err, sizeof err)) {
    fprintf(stderr, "emit-e2e: object emission failed: %s\n", err);
    return 1;
  }
  printf("emit-e2e: wrote %s\n", argv[1]);
  return 0;
}
