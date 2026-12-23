"""Import smoke contract: every supported native module compiles as a dependency.

The core test runner verifies each module in isolation as the active test
file, which exercises a different elaboration path than being imported by
user code. Data.Vec once passed its own module suite while breaking every
program that imported it. This contract is the missing half: for every
importable native module, a trivial importer must compile against the shipped
core tree. Research sources and registered test entrypoints are inventoried
separately.

Conditions match the supported toolchain surface: one shared core-object
cache warmed once (as ./make test and the install prewarm phase do), and a
fresh output path per module so incremental-link state never carries over.
The compiler currently also exhibits order- and cache-state-dependent
inference under other conditions; those are compiler-level defects tracked
separately and deliberately outside this contract's contract.
"""

import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from src.testing.core_inventory import NATIVE_IMPORT_DEFECTS, native_import_modules
from src.testing.monad_binary import resolve_monad_binary


ROOT = Path(__file__).resolve().parents[3]
MONAD = resolve_monad_binary()

PREWARM_MODULE = "Data.Traversable"


def core_modules() -> list[tuple[str, Path]]:
    return native_import_modules(ROOT / "core")


class ImportSmokeTests(unittest.TestCase):
    def test_excluded_modules_are_known(self):
        names = {name for name, _ in core_modules()}
        unknown = sorted(set(NATIVE_IMPORT_DEFECTS) - names)
        self.assertEqual(
            unknown, [], "exclusions name modules that no longer exist"
        )

    def test_every_importable_native_core_module_imports_cleanly(self):
        modules = core_modules()
        self.assertGreater(len(modules), 50)

        with tempfile.TemporaryDirectory(prefix="monadc-import-smoke-") as temp_name:
            temp = Path(temp_name)
            home = temp / "home"
            home.mkdir()
            env = os.environ.copy()
            env["HOME"] = str(home)

            def compile_importer(module_name: str) -> subprocess.CompletedProcess:
                importer = temp / "importer.mon"
                importer.write_text(
                    f"(module Main)\n\nimport {module_name}\n", encoding="utf-8"
                )
                return subprocess.run(
                    [
                        str(MONAD),
                        str(importer),
                        "-q",
                        "-o",
                        # A fresh output path per module: the incremental
                        # linker writes state beside the output, and reuse
                        # across unrelated imports is not a user condition.
                        str(temp / f"out-{module_name}"),
                    ],
                    cwd=temp,
                    env=env,
                    text=True,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    check=False,
                    timeout=120,
                )

            # Warm the shared core-object cache exactly once, the same way
            # the suite runner and the install prewarm phase do.
            prewarm = compile_importer(PREWARM_MODULE)
            self.assertEqual(
                prewarm.returncode,
                0,
                f"core cache prewarm failed: {prewarm.stdout[-2000:]}",
            )

            failures: list[str] = []
            for module_name, source_path in modules:
                if module_name in NATIVE_IMPORT_DEFECTS:
                    continue
                result = compile_importer(module_name)
                if result.returncode != 0:
                    lines = [line for line in result.stdout.splitlines() if line.strip()]
                    first_error = next(
                        (line for line in lines if "error" in line.lower()),
                        lines[-1] if lines else "no output",
                    )
                    failures.append(
                        f"{module_name} ({source_path.relative_to(ROOT)}): {first_error}"
                    )

            self.assertEqual(
                failures,
                [],
                "core modules that fail to import:\n" + "\n".join(failures),
            )


if __name__ == "__main__":
    unittest.main()
