"""Hold the reader written in Monad to its laws on every Monad file here."""

from __future__ import annotations

import os
import resource
import subprocess
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MONAD = Path(os.environ.get("MONAD_BINARY", ROOT / "build" / "bin" / "monad"))
# Generated tail calls still use stack, so the largest sources need more.
STACK = 256 << 20


def raise_stack_limit() -> None:
    _, hard = resource.getrlimit(resource.RLIMIT_STACK)
    limit = STACK if hard == resource.RLIM_INFINITY else min(STACK, hard)
    resource.setrlimit(resource.RLIMIT_STACK, (limit, hard))


class MonadReaderContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory(prefix="monadc-reader-")
        cls.work = Path(cls.directory.name)
        cls.laws = cls.work / "laws"
        includes = str(ROOT / "src/embed/include")
        environment = {**os.environ, "MONAD_CORE": str(ROOT / "core"),
                       "CPATH": os.pathsep.join(filter(None, (includes, os.environ.get("CPATH"))))}
        built = subprocess.run(
            [str(MONAD), "-O", str(ROOT / "core/Compiler/Reader/Laws.mon"), "-o", str(cls.laws)],
            env=environment, text=True, capture_output=True, timeout=300)
        if built.returncode != 0:
            raise AssertionError(built.stdout + built.stderr)

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def check(self, paths):
        result = subprocess.run([str(self.laws), *map(str, paths)], text=True, errors="replace",
                                capture_output=True, timeout=300, preexec_fn=raise_stack_limit)
        return result.returncode, result.stdout.splitlines()

    def test_every_source_reads_back_exactly(self):
        sources = sorted(path for top in ("core", "tests", "how_to")
                         for path in (ROOT / top).rglob("*.mon"))
        self.assertGreater(len(sources), 4000)
        groups = [sources[start:start + 20] for start in range(0, len(sources), 20)]
        with ThreadPoolExecutor(min(3, os.cpu_count() or 1)) as pool:
            results = list(pool.map(self.check, groups))
        lines = [line for _, output in results for line in output]
        self.assertEqual([line for line in lines if "loses text" in line or "cannot read" in line], [])
        self.assertEqual([status for status, _ in results if status], [])
        self.assertEqual(len(lines), len(sources))

    def test_malformed_text_reads_back_too(self):
        # No text is outside the laws, whatever a later stage says about it.
        texts = ["", "\n", "(", ")", "([)]", "}{", '"open', '"open\\', "-| open", "-", "-|", "'", "'a",
                 "'\\", "#", "#{", "#'x", "`,", "a\n b\n  c\nd", "(a\n b\nc", "| prose\nx", "|", ":",
                 ";;; Commentary:\nnever ends", ";;; Commentary:\nx (\n;;; Code:\ny", "a\r\nb\t c ",
                 "λ → ∷ ⌜x⌝", "• note\nx", "\"a\nb\" c", "x'y 'z' '\\n'", ")\n)\nx", "  \n  "]
        paths = []
        for index, text in enumerate(texts):
            paths.append(self.work / f"text{index}.mon")
            paths[-1].write_bytes(text.encode())
        status, lines = self.check(paths)
        self.assertEqual([line for line in lines if "loses text" in line], [])
        self.assertEqual((status, len(lines)), (0, len(texts)))
        broken = {texts[index] for index, line in enumerate(lines) if "broken" in line}
        self.assertEqual(broken, {'"open', '"open\\', "-| open", "-|"})


if __name__ == "__main__":
    unittest.main()
