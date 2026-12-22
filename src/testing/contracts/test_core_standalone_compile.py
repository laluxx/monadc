import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from src.testing.monad_binary import resolve_monad_binary
from src.testing.core_manifest import NATIVE_MODULES


ROOT = Path(__file__).resolve().parents[3]
MONAD = resolve_monad_binary()


class CoreStandaloneCompileTests(unittest.TestCase):
    def test_all_native_core_modules_compile_with_a_fresh_compiler_home(self):
        modules = tuple(
            Path("core") / relative_path
            for relative_path in sorted(NATIVE_MODULES)
        )

        self.assertGreater(len(modules), 50)
        missing = [str(path) for path in modules if not (ROOT / path).is_file()]
        self.assertEqual(missing, [], "native Core manifest references missing sources")

        for module in modules:
            with self.subTest(module=module):
                with tempfile.TemporaryDirectory(prefix="monadc-standalone-parent-") as parent:
                    compiler_home = Path(parent) / "new-home"
                    output = Path(parent) / "compiled-module"
                    env = os.environ.copy()
                    env["HOME"] = str(compiler_home)

                    result = subprocess.run(
                        [str(MONAD), str(module), "-o", str(output)],
                        cwd=ROOT,
                        env=env,
                        text=True,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT,
                        check=False,
                    )

                    self.assertEqual(result.returncode, 0, result.stdout)


if __name__ == "__main__":
    unittest.main()
