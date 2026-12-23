"""Hold the reader written in Monad to its laws on every Monad file here."""

from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from src.testing.self_hosting import closure

try:
    import resource
except ImportError:  # Windows fixes a program's stack when it is linked.
    resource = None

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
    "if a\n then if b then c else d\n else (e or not f)": "(if a (if b c d) ( < e or (not f) > ])",
    "(+ 1)": "( (+ 1) ]",
    "(and (f a) (g b))": "( (and ( (f a) ] ( (g b) ]) ]",
    "f () (a, b)": "(f ( ] ( a b ])",
    "if a then b": "{expected 'else'}",
    "if a else b": "{expected 'then'}",
    "let a = f b in a + a": "(let a (f b) < a + a >)",
    "find a\n  | Nothing = b\n  | Just c =\n      find d\n        | Nothing = e\n        | Just g = h c":
        "(match (find a) (| Nothing b) (| (Just c) (match (find d) (| Nothing e) (| (Just g) (h c)))))",
    "if a + 1 = b then (c = d) else e": "(if < a + 1 = b > ( < c = d > ] e)",
    "(= a b)": "( (= a b) ]",
    "λ x": "{expected '→'}",
}
# Declarations and the lines below them, and what each reads as.
DECLARATIONS = {
    "f : Nat → Nat": "(signature f < Nat → Nat >)",
    "f (S n) = n + 1": "(equation (f ( (S n) ]) < n + 1 >)",
    "f x =\n  g x\n    | Nothing = 0\n    | Just y = y":
        "(equation (f x) (match (g x) (| Nothing 0) (| (Just y) y)))",
    "f x | x > 0 = a\n    | otherwise = b":
        "(equation (f x) (match - (| < x > 0 > a) (| otherwise b)))",
    "data T :: Set\n  A : T\n  B : T → T": "(family T Set (signature A T) (signature B < T → T >))",
    "data T\n  = A\n  | B Nat": "(sum T A (B Nat))",
    "type T a = List a": "(alias (T a) (List a))",
    "infixl 6 _+_ _-_": "(fixity (infixl 6 _+_ _-_))",
    "define f :: I64 -io-> I64\n  x ->\n    show x\n    (I64 2)":
        "(define f < I64 -io-> I64 > (equation x (block - (show x) ( (I64 2) ])))",
    "define f :: A\n  x ->\n    if x then\n      show x\n      1\n    else 2":
        "(define f A (equation x (if x (block - (show x) 1) 2)))",
    "class Eq a => Ord a where\n  type K a\n  | Some prose.\n  less :: a -> Bool\n  less x -> t":
        "(class < (Eq a) => (Ord a) > (alias (K a) -) (note) (signature less < a -> Bool >) (equation (less x) t))",
    "instance Eq Int\n  (eq? x y) => (= x y)":
        "(instance (Eq Int) (equation ( (eq? x y) ] ( (= x y) ]))",
    "tests\n  assert-eq (f 1) 2 \"m\"": '(tests (assert-eq ( (f 1) ] 2 "m"))',
    "define f :: A\n  x y | x = y -> 1\n  | otherwise -> 2":
        "(define f A (equation (x y) (match - (| < x = y > 1))) (equation - (match - (| otherwise 2))))",
    # A mistake stays in its own declaration.
    "f = if a then\ng = 1": "(equation f {expected 'else'}) (equation g 1)",
}
SHOW_EXPRESSIONS = """module ShowExpressions
import Builtin.String
import Compiler.Reader.Scan
import Compiler.Reader.Layout
import Compiler.Reader.Expression
import Compiler.Reader.Declaration

placed-of : Placement → List Placed
placed-of (Placements placed _) = placed

shown : Reading → String
shown (Read expr []) = show-expr expr
shown (Read expr _) = primStringAppend (show-expr expr) " ..."

try : String → String
try text = shown (expression (arrange (placed-of (place (scan (primStringToList text))))))

trees : String → List Tree
trees text = arrange (placed-of (place (scan (primStringToList text))))

try-decls : String → String
try-decls text = show-decls (declarations (trees text))

"""


@unittest.skipIf(resource is None, "the largest sources need a stack limit raised at run time")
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

    def show(self, name, function, cases):
        source, program = self.work / f"{name}.mon", self.work / name
        quoted = (text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") for text in cases)
        source.write_text(SHOW_EXPRESSIONS.replace("ShowExpressions", name) + "".join(
            f'show ({function} "{text}")\n' for text in quoted), encoding="utf-8")
        self.build(source, program)
        result = subprocess.run([str(program)], text=True, capture_output=True, timeout=30)
        self.assertEqual([line.strip() for line in result.stdout.splitlines()],
                         list(cases.values()), result.stderr)

    def test_expressions_read_as_written(self):
        self.show("ShowExpressions", "try", EXPRESSIONS)

    def test_declarations_read_as_written(self):
        self.show("ShowDeclarations", "try-decls", DECLARATIONS)

    def test_every_compiler_module_reads_without_a_fault(self):
        program = self.work / "coverage"
        self.build(ROOT / "core/Compiler/Reader/Coverage.mon", program)
        modules = list(map(str, closure()))
        groups = [modules[start:start + 16] for start in range(0, len(modules), 16)]

        def run(group):
            return subprocess.run([str(program), *group], text=True, capture_output=True,
                                  timeout=120, preexec_fn=raise_stack_limit).stdout.splitlines()

        with ThreadPoolExecutor(min(3, os.cpu_count() or 1)) as pool:
            lines = [line for output in pool.map(run, groups) for line in output]
        faulty = [line for line in lines if ": faults " in line and ": faults 0 of " not in line]
        self.assertEqual([line.split(":")[0].rsplit("/", 1)[-1] for line in faulty], [])
        self.assertEqual(sum(": faults " in line for line in lines), len(modules))

    def test_a_bracket_without_its_partner_is_a_fault(self):
        program = self.work / "brackets"
        self.build(ROOT / "core/Compiler/Reader/Coverage.mon", program)
        cases = {"x = (": "(", "x = (1": "(", "x = (1]": "]", "x = 1)": ")", "x = f [1, (2]": "]",
                 "x = (1\n\ny = 2": "(", "x = #{1)": ")", "x = {1": "{",
                 "x = (f [1, 2] {3})": None, "x = #{1}": None, 'x = "("  ; (': None, "| prose (\nx = 1": None}
        for index, (text, bracket) in enumerate(cases.items()):
            with self.subTest(text):
                path = self.work / f"bracket{index}.mon"
                path.write_text(text + "\n", encoding="utf-8")
                output = subprocess.run([str(program), str(path)], text=True, capture_output=True, timeout=30).stdout
                self.assertIn(": faults ", output)
                if bracket is None:
                    self.assertNotIn("no partner", output)
                else:
                    self.assertIn(f"no partner for {bracket}", output)


if __name__ == "__main__":
    unittest.main()
