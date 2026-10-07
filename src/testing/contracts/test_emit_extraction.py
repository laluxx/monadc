"""Contracts for the src/emit native-emitter layer.

The emitter layer is ported from the Nytrix backend (MIT) and must stay:
warning-clean under -Werror under sanitizers, buildable through BOTH
build frontends, attribution-carrying, and behaviorally sound at the
support-layer level (byte buffer, target table, IR naming).
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
EMIT = ROOT / "src" / "emit"

def emit_sources() -> list[Path]:
    """The whole layer: every translation unit in src/emit participates in
    the sanitizer, smoke and end-to-end contracts."""
    return sorted(EMIT.glob("*.c"))


# Names (not paths) for the attribution contract.
EMIT_SOURCES = [p.name for p in emit_sources()]

SMOKE_DRIVER = r"""
#include "emit_internal.h"
#include "objbuf.h"

#include <stdio.h>
#include <string.h>

int main(void) {
  /* Byte buffer round trip with LE writers and patch points. */
  obj_buf_t buf = {0};
  if (!obj_u32(&buf, 0x01020304u)) return 1;
  if (!obj_u64(&buf, 0x1122334455667788ull)) return 1;
  obj_patch_u32(&buf, 0, 0xAABBCCDDu);
  if (buf.len != 12) return 2;
  if (buf.data[0] != 0xDD || buf.data[3] != 0xAA) return 3;
  if (buf.data[4] != 0x88 || buf.data[11] != 0x11) return 4;
  obj_free(&buf);

  /* Target table: x86-64 SysV argument registers. */
  native_target_info_t info;
  native_target_request_t req = {"x86_64-pc-linux-gnu", NATIVE_BACKEND_X86_64,
                                 NATIVE_ABI_SYSV, false};
  if (!native_target_info_init(&info, &req)) return 5;
  if (info.target != NATIVE_TARGET_X86_64) return 6;
  if (info.abi != NATIVE_ABI_SYSV) return 7;
  if (!info.red_zone) return 8;
  if (info.gp_arg_reg_count < 6) return 9;
  if (strcmp(info.gp_arg_regs[0], "%rdi") != 0) return 10;
  if (info.fp_arg_reg_count < 8) return 11;

  /* IR naming and defensive verification entry. */
  if (strcmp(ir_op_name(IR_ADD_I64), "add.i64") != 0) return 12;
  char err[128];
  if (ir_verify(NULL, err, sizeof err)) return 13;

  /* Writer. */
  native_writer_t w = {0};
  if (!native_printf(&w, "%s=%d", "ok", 42)) return 14;
  if (strcmp(w.data, "ok=42") != 0) return 15;
  native_writer_free(&w);

  printf("emit smoke: ok\n");
  return 0;
}
"""


def _compile(td: Path, *, sanitizers: bool):
    cc = shutil.which(os.environ.get("CC", "clang")) or shutil.which("cc")
    assert cc is not None
    cmd = [cc, "-std=c99", "-Wall", "-Wextra", "-Werror",
           "-I", str(EMIT), "-D_GNU_SOURCE"]
    if sanitizers:
        cmd += ["-fsanitize=address,undefined", "-fno-omit-frame-pointer"]
    cmd += [str(src) for src in emit_sources()]
    cmd += ["-c"] if sanitizers else []
    if sanitizers:
        return cmd, None
    driver = td / "emit-smoke.c"
    driver.write_text(SMOKE_DRIVER, encoding="utf-8")
    binary = td / "emit-smoke"
    cmd += [str(driver), "-lm", "-o", str(binary)]
    return cmd, binary


class EmitExtractionContracts(unittest.TestCase):
    def test_whole_layer_is_warning_clean_under_sanitizers(self):
        """Every emit translation unit must compile warning-clean with
        ASan+UBSan enabled — the same bar the linker layer is held to."""
        with tempfile.TemporaryDirectory(prefix="monadc-emit-") as td:
            cmd, _ = _compile(Path(td), sanitizers=True)
            # Compile to objects only: x86_64.c's disabled AST path must not
            # leak frontend types into the build.
            result = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                                    check=False)
            self.assertEqual(result.returncode, 0,
                             result.stderr[-4000:] or result.stdout[-2000:])

    def test_support_layer_smoke(self):
        with tempfile.TemporaryDirectory(prefix="monadc-emit-") as td:
            cmd, binary = _compile(Path(td), sanitizers=False)
            build = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                                   check=False)
            self.assertEqual(build.returncode, 0, build.stderr[-4000:])
            run = subprocess.run([str(binary)], capture_output=True, text=True,
                                 check=False,
                                 env={**os.environ, "ASAN_OPTIONS": "detect_leaks=1"})
            self.assertEqual(run.returncode, 0,
                             f"smoke failed at step {run.returncode}: {run.stderr[-1000:]}")
            self.assertIn("emit smoke: ok", run.stdout)

    def test_both_build_frontends_pick_up_emit(self):
        make = (ROOT / "make").read_text(encoding="utf-8")
        self.assertIn('for directory in ("qtt", "concurrency", "effects", "tooling", "emit"):',
                      make)
        cmake = (ROOT / "CMakeLists.txt").read_text(encoding="utf-8")
        self.assertIn("file(GLOB MONADC_EMIT_SOURCES CONFIGURE_DEPENDS src/emit/*.c)",
                      cmake)
        self.assertIn("${MONADC_EMIT_SOURCES}", cmake)

    def test_disabled_ast_path_stays_out_of_the_build(self):
        text = (EMIT / "x86_64.c").read_text(encoding="utf-8")
        self.assertIn("#if 0", text)
        # Only real code (comments removed, disabled regions skipped) may
        # not reference the Nytrix frontend types.
        live = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
        kept, disabled = [], False
        for line in live.splitlines():
            stripped = line.strip()
            if stripped == "#if 0":
                disabled = True
                continue
            if disabled and stripped.startswith("#endif"):
                disabled = False
                continue
            if not disabled and not stripped.startswith("#"):
                kept.append(line)
        live = "\n".join(kept)
        self.assertNotIn("program_t", live)
        self.assertNotIn("expr_t", live)
        disabled = (EMIT / "emit_ast_path.disabled.inc").read_text(encoding="utf-8")
        self.assertIn("program_t", disabled)

    def test_end_to_end_ir_to_runnable_object(self):
        """The crown-jewel contract: hand-built IR (CONST 40, CONST 2, ADD,
        RET) must survive verify -> machine lowering -> register allocation
        -> x86-64 byte encoding -> ELF64 object emission -> system link ->
        execution, and print 42."""
        cc = shutil.which(os.environ.get("CC", "clang")) or shutil.which("cc")
        self.assertIsNotNone(cc)
        with tempfile.TemporaryDirectory(prefix="monadc-emit-e2e-") as td:
            temp = Path(td)
            driver = temp / "emit-e2e"
            cmd = [cc, "-std=c99", "-Wall", "-Wextra", "-Werror",
                   "-I", str(EMIT), "-D_GNU_SOURCE",
                   str(ROOT / "src/testing/contracts/fixtures/emit_e2e_test.c")]
            cmd += [str(src) for src in emit_sources()]
            cmd += ["-lm", "-o", str(driver)]
            build = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                                   check=False)
            self.assertEqual(build.returncode, 0, build.stderr[-4000:])

            obj = temp / "emit42.o"
            run = subprocess.run([str(driver), str(obj)], capture_output=True,
                                 text=True, check=False)
            self.assertEqual(run.returncode, 0, run.stderr[-2000:])

            # Structural audit against binutils: a real ELF64 REL object.
            readelf = shutil.which("readelf")
            self.assertIsNotNone(readelf)
            header = subprocess.run([readelf, "-h", str(obj)],
                                    text=True, capture_output=True, check=True)
            self.assertIn("REL (Relocatable file)", header.stdout)
            self.assertIn("Advanced Micro Devices X86-64", header.stdout)
            symbols = subprocess.run([readelf, "-s", str(obj)],
                                     text=True, capture_output=True, check=True)
            self.assertRegex(symbols.stdout, r"FUNC\s+GLOBAL\s+DEFAULT\s+\S+\s+emit42")

            # Behavior audit: link with a C harness and run it.
            harness = temp / "harness.c"
            harness.write_text(
                "#include <stdio.h>\n#include <stdint.h>\n"
                "int64_t emit42(void);\n"
                "int main(void) { printf(\"%lld\\n\", (long long)emit42()); return 0; }\n",
                encoding="utf-8")
            exe = temp / "smoke-run"
            link = subprocess.run([cc, str(harness), str(obj), "-o", str(exe)],
                                  capture_output=True, text=True, check=False)
            self.assertEqual(link.returncode, 0, link.stderr[-2000:])
            executed = subprocess.run([str(exe)], capture_output=True, text=True,
                                      check=False)
            self.assertEqual(executed.stdout.strip(), "42",
                             "emitted machine code must compute 40+2")

    def test_attribution_is_carried(self):
        self.assertTrue((EMIT / "LICENSE").is_file())
        self.assertIn("Copyright (c) 2026 x3ric", (EMIT / "LICENSE").read_text())
        for name in EMIT_SOURCES:
            text = (EMIT / name).read_text(encoding="utf-8")
            self.assertIn("Nytrix", text, f"{name} lacks attribution header")


if __name__ == "__main__":
    unittest.main()
