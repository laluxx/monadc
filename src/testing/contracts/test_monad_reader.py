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

# What each expression reads as: calls in parentheses, chains in angles.
EXPRESSIONS = {
    "if w > 2 then w * h + 1 else h": "(if < w > 2 > < w * h + 1 > h)",
    "f x (g y) [1, 2, 3] -1": "(f x ( (g y) ] [ 1 2 3 ] -1)",
    "λ x y → x ∷ rest": "(λ x y → < x ∷ rest >)",
    "a + b * c - d": "< a + b * c - d >",
    "if a\\n then if b then c else d\\n else (e or not f)": "(if a (if b c d) ( < e or (not f) > ])",
    "(+ 1)": "( < + 1 > ]",
    "f () (a, b)": "(f ( ] ( a b ])",
    "if a then b": "{expected 'else'}",
    "if a else b": "{expected 'then'}",
    "let a = f b in a + a": "(let a (f b) < a + a >)",
    "find a\\n  | Nothing = b\\n  | Just c =\\n      find d\\n        | Nothing = e\\n        | Just g = h c":
        "(match (find a) (| Nothing b) (| (Just c) (match (find d) (| Nothing e) (| (Just g) (h c)))))",
    "λ x": "{expected '→'}",
}
SHOW_EXPRESSIONS = """module ShowExpressions
import Builtin.String
import Compiler.Reader.Scan
import Compiler.Reader.Layout
import Compiler.Reader.Expression

placed-of : Placement → List Placed
placed-of (Placements placed _) = placed

shown : Reading → String
shown (Read expr []) = show-expr expr
shown (Read expr _) = primStringAppend (show-expr expr) " ..."

try : String → String
try text = shown (expression (arrange (placed-of (place (scan (primStringToList text))))))

"""


class MonadReaderContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory(prefix="monadc-reader-")
        cls.work = Path(cls.directory.name)
        cls.laws = cls.work / "laws"
        cls.build(ROOT / "core/Compiler/Reader/Laws.mon", cls.laws)

    @staticmethod
    def build(source, output):
        includes = str(ROOT / "src/embed/include")
        environment = {**os.environ, "MONAD_CORE": str(ROOT / "core"),
                       "CPATH": os.pathsep.join(filter(None, (includes, os.environ.get("CPATH"))))}
        built = subprocess.run(
            [str(MONAD), "-O", str(source), "-o", str(output)],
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

    def test_expressions_read_as_written(self):
        source, program = self.work / "ShowExpressions.mon", self.work / "show"
        source.write_text(SHOW_EXPRESSIONS + "".join(
            f'show (try "{text}")\n' for text in EXPRESSIONS), encoding="utf-8")
        self.build(source, program)
        result = subprocess.run([str(program)], text=True, capture_output=True, timeout=30)
        self.assertEqual(result.stdout.splitlines(), list(EXPRESSIONS.values()), result.stderr)


if __name__ == "__main__":
    unittest.main()
