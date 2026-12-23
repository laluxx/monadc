"""Execute the source-owned backend and its mathematical representation boundary."""

import os
from pathlib import Path
import platform
import signal
import struct
import subprocess
import sys
import tempfile
import unittest

from src.testing.monad_binary import resolve_monad_binary


ROOT = Path(__file__).resolve().parents[3]
MONAD = resolve_monad_binary()


class NativeNaturalContracts(unittest.TestCase):
    @unittest.skipIf(os.name == "nt", "executable publication uses POSIX file modes")
    def test_binary_publication_preserves_nuls_and_existing_output_on_error(self):
        with tempfile.TemporaryDirectory(prefix="monadc-binary-publication-") as td:
            work = Path(td)
            source = work / "Main.mon"
            binary = work / "writer"
            output = work / "binary with ' quotes"
            source.write_text('''module BinaryPublication
include <monad/process.h>
define argument :: I64 -foreign-> String
  index -> monad_process_argument index
show (monad_binary_write_hex_file (argument (I64 1)) "007fff")
show (monad_binary_write_hex_file (argument (I64 1)) "00xz")
''')
            env = os.environ.copy()
            env["CPATH"] = str(ROOT / "src/embed/include")
            built = subprocess.run([str(MONAD), str(source), "-o", str(binary)],
                                   cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            ran = subprocess.run([str(binary), str(output)], capture_output=True,
                                 text=True, timeout=10)
            self.assertEqual(ran.returncode, 0, ran.stderr)
            self.assertEqual(ran.stdout.splitlines()[0], "0")
            self.assertLess(int(ran.stdout.splitlines()[1]), 0)
            self.assertEqual(output.read_bytes(), b"\x00\x7f\xff")
            self.assertEqual(output.stat().st_mode & 0o777, 0o755)
            self.assertEqual(list(work.glob("*.tmp.*")), [])

    def test_compact_optimization_respects_changed_nat_source(self):
        with tempfile.TemporaryDirectory(prefix="monadc-nat-source-") as td:
            work = Path(td)
            override = work / "Data"
            override.mkdir()
            original = (ROOT / "core/prelude/Data/Nat.mon").read_text()
            changed = original.replace("[S left] right -> S (nat-add left right)",
                                       "[S left] right -> right")
            self.assertNotEqual(original, changed)
            (override / "Nat.mon").write_text(changed)
            source = work / "Main.mon"
            source.write_text("import Data.Nat\nmodule NatOverride\n"
                              "show (nat-to-int (nat-add 2 10))\n")
            binary = work / "program"
            env = os.environ.copy()
            env["MONAD_MODULE_PATH"] = str(work)
            built = subprocess.run([str(MONAD), str(source), "-o", str(binary)],
                                   cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            ran = subprocess.run([str(binary)], capture_output=True, text=True, timeout=10)
            self.assertEqual(ran.returncode, 0, ran.stderr)
            self.assertEqual(ran.stdout, "10\n")

    def test_guarded_equation_falls_through_to_the_next_pattern(self):
        source = '''import Data.Maybe
module GuardFallthrough
choose : Maybe Int → Int
choose Nothing = 0
choose (Just value)
  | value < 0 -> 1
choose (Just value) = 2
clamp : Maybe Int → Int
clamp Nothing = 0
clamp (Just value)
  | value < 0 -> 1
  | otherwise -> 2
data Operation :: Set
  Pop : Operation
  Other : Operation
data Instruction :: Set
  Unary : Operation → Instruction
select : Bool → Instruction → Int
select True (Unary Pop) = 3
select _ _ = 4
limit : Int
limit = 10
below : Int → Int → Bool
below value bound = value < bound
bounded : Int → Int
bounded value
  | not (below value limit) -> 1
  | otherwise -> 2
show (choose Nothing)
show (choose (Just -3))
show (choose (Just 3))
show (clamp (Just -3))
show (clamp (Just 3))
show (bounded 20)
show (bounded 3)
show (select True (Unary Pop))
show (select False (Unary Pop))
show (select True (Unary Other))
'''
        with tempfile.TemporaryDirectory(prefix="monadc-guard-fallthrough-") as td:
            path = Path(td) / "Main.mon"
            binary = Path(td) / "program"
            path.write_text(source)
            built = subprocess.run([str(MONAD), str(path), "-o", str(binary)],
                                   cwd=ROOT, capture_output=True, text=True, timeout=120)
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            ran = subprocess.run([str(binary)], capture_output=True, text=True, timeout=10)
            self.assertEqual(ran.returncode, 0, ran.stderr)
            self.assertEqual(ran.stdout, "0\n1\n2\n1\n2\n1\n2\n3\n4\n4\n")

    def assert_program_prints(self, source, expected):
        with tempfile.TemporaryDirectory(prefix="monadc-host-semantics-") as td:
            path = Path(td) / "Main.mon"
            binary = Path(td) / "program"
            path.write_text(source)
            built = subprocess.run([str(MONAD), str(path), "-o", str(binary)],
                                   cwd=ROOT, capture_output=True, text=True, timeout=120)
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            ran = subprocess.run([str(binary)], capture_output=True, text=True, timeout=10)
            self.assertEqual(ran.returncode, 0, ran.stderr)
            self.assertEqual(ran.stdout, expected)

    def test_guard_after_a_branch_body_on_its_own_line(self):
        """A sibling guard is not prose because a body separates it."""
        self.assert_program_prints('''module GuardBody
pick : Int → Int → Int
pick a b
  | a < b =
      1
  | otherwise = 2
three : Int → Int → Int
three a b
  | a < b =
      1

  | a == b =
      ; a note inside the branch
      3
  | otherwise = 2
| Prose = still a comment.
show (pick 1 2)
show (pick 2 1)
show (three 1 2)
show (three 2 2)
show (three 2 1)
''', '1\n2\n1\n3\n2\n')

    def test_tuple_pattern_unboxes_constructor_components(self):
        """A constructor read out of a tuple keeps its tag."""
        self.assert_program_prints('''import Builtin.Nat
import Builtin.List
import Data.Tuple
import Compiler.IR.Names
module TuplePayload where
data Op :: Set
  Reg : Nat → Op
  Con : Nat → Op
name : Op → String
name (Reg _) = "Reg"
name (Con _) = "Con"
pair : BlockId → Op → (BlockId, Op)
pair n o = (n, o)
direct : (BlockId, Op) → String
direct (n , o) = name o
headed : List (BlockId, Op) → String
headed [] = "none"
headed ((n , o) ∷ rest) = name o
show (direct (pair 1 (Reg 5)))
show (headed [(pair 1 (Con 5))])
''', 'Reg\nCon\n')

    def test_chained_append_types_a_leading_literal(self):
        """A leading literal takes its element type from the chain."""
        self.assert_program_prints('''import Builtin.Nat
import Builtin.List
import Data.Maybe
module AppendLiteral where
bytes : List Nat → String
bytes [] = "."
bytes (b ∷ rest) = primStringAppend (primShowNat b) (primStringAppend " " (bytes rest))
more : Nat → List Nat
more n = [n, 9]
encode : Nat → Maybe (List Nat)
encode n = Just ([72,57,200] ++ more n ++ more n)
text : Maybe (List Nat) → String
text Nothing = "none"
text (Just v) = bytes v
show (text (encode 5))
''', '72 57 200 5 9 5 9 .\n')

    def test_exact_large_naturals_and_structural_observation(self):
        source = '''import Builtin.Nat
import Builtin.Int
import Builtin.String
import Data.Nat
import Data.Nat.Equality
module LargeNaturals
big : Nat
big = 18446744073709551616
larger : Nat
larger = nat-mul big big
predecessor : Nat → Nat
predecessor Z = Z
predecessor (S value) = value
choose : Bool → Nat
choose condition = if condition then big else 0
show (primShowNat big)
show (primShowNat larger)
show (primShowNat (predecessor (S larger)))
show (nat-equal? (nat-sub (S larger) 1) larger)
show (nat-less? big larger)
show (nat-even? larger)
show (primShowInteger (negsuc big))
show (primShowNat (choose False))
show (primShowNat (nat-add (if True then 1 else 2) 3))
show (eq? big big)
show (eq? big larger)
'''
        with tempfile.TemporaryDirectory(prefix="monadc-large-naturals-") as td:
            path = Path(td) / "Main.mon"
            binary = Path(td) / "program"
            path.write_text(source)
            built = subprocess.run([str(MONAD), str(path), "-o", str(binary)],
                                   cwd=ROOT, capture_output=True, text=True, timeout=120)
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            ran = subprocess.run([str(binary)], capture_output=True, text=True, timeout=10)
            self.assertEqual(ran.returncode, 0, ran.stderr)
            self.assertEqual(ran.stdout.splitlines(), [str(2**64), str(2**128),
                str(2**128), "True", "True", "True", str(-(2**64 + 1)), "0", "4",
                "True", "False"])
            optimized = subprocess.run([str(MONAD), "-O2", str(path), "-o", str(binary)],
                                       cwd=ROOT, capture_output=True, text=True, timeout=120)
            self.assertEqual(optimized.returncode, 0, optimized.stdout + optimized.stderr)
            optimized_run = subprocess.run([str(binary)], capture_output=True,
                                           text=True, timeout=10)
            self.assertEqual(optimized_run.returncode, 0, optimized_run.stderr)
            self.assertEqual(optimized_run.stdout, ran.stdout)


@unittest.skipUnless(sys.platform.startswith("linux") and
                     platform.machine().lower() in {"x86_64", "amd64"},
                     "the source-owned backend targets Linux x86-64")
class NativeX86BackendContracts(unittest.TestCase):
    def compile_source(self, work, source, name="program", env=None, extra=(), cwd=ROOT):
        path = work / (name + ".mon")
        output = work / name
        path.write_text(source)
        built = subprocess.run([str(MONAD), "--backend=x86-64", str(path),
                                "-o", str(output), *extra], cwd=cwd,
                               env=env, capture_output=True, text=True, timeout=600)
        return built, output

    def test_source_to_direct_elf_and_toolchain_free_reuse(self):
        with tempfile.TemporaryDirectory(prefix="monadc-owned-x86-") as td:
            work = Path(td)
            source = ("module Example where\nanswer : Signed64 -> Signed64\n"
                      "answer x = add(mul(x, 2), 2)\n"
                      "main : Signed64\nmain = answer(20)\n")
            built, output = self.compile_source(work, source)
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            image = output.read_bytes()
            self.assertEqual(image[:5], b"\x7fELF\x02")
            self.assertEqual(struct.unpack_from("<HH", image, 16), (2, 62))
            self.assertEqual(subprocess.run([str(output)], timeout=10).returncode, 42)
            self.assertFalse(output.with_suffix(".s").exists())
            env = os.environ.copy()
            env["PATH"] = str(work / "absent-toolchain")
            built, output = self.compile_source(work, source, "no tools ' quoted", env=env)
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            self.assertEqual(subprocess.run([str(output)], timeout=10).returncode, 42)

    def test_conditionals_and_recursion_run_natively(self):
        programs = {
            "fib": (55, """module Fib where
fib : Signed64 -> Signed64
fib n = if less(n, 2) then n else add(fib(sub(n, 1)), fib(sub(n, 2)))
main : Signed64
main = fib(10)
"""),
            # Operands evaluated before a conditional stay live across it.
            "held": (42, """module Held where
clamp : Signed64 -> Signed64 -> Signed64 -> Signed64
clamp low high x = if less(x, low) then low else if less(high, x) then high else x
gcd : Signed64 -> Signed64 -> Signed64
gcd a b = if equal(a, b) then a else if less(a, b) then gcd(a, sub(b, a)) else gcd(sub(a, b), b)
main : Signed64
main = add(mul(clamp(0, 5, 99), 6), add(gcd(48, 36), add(clamp(-3, 5, -9), if equal(1, 2) then 100 else 3)))
"""),
        }
        with tempfile.TemporaryDirectory(prefix="monadc-owned-branches-") as td:
            for name, (status, source) in programs.items():
                with self.subTest(name):
                    built, output = self.compile_source(Path(td), source, name)
                    self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
                    self.assertEqual(
                        subprocess.run([str(output)], timeout=10).returncode, status)

    def test_let_bindings_run_natively(self):
        programs = {
            # Bindings stay live across branches, calls, and other bindings.
            "live": (46, """module Live where
gcd : Signed64 -> Signed64 -> Signed64
gcd a b = if equal(a, b) then a else if less(a, b) then gcd(a, sub(b, a)) else gcd(sub(a, b), b)
pick : Signed64 -> Signed64
pick n = let twice = add(n, n) in let least = if less(twice, 10) then twice else 10 in add(twice, let step = if less(least, n) then 1 else 2 in mul(least, step))
main : Signed64
main = let shared = gcd(48, 36) in add(sub(shared, pick(3)), add(pick(6), let six = 6 in add(six, 14)))
"""),
            # Sibling scopes may reuse a name; each sees its own value.
            "siblings": (31, """module Siblings where
main : Signed64
main = add(let x = 1 in x, if less(2, 1) then let x = 5 in x else let x = add(10, 20) in x)
"""),
        }
        with tempfile.TemporaryDirectory(prefix="monadc-owned-let-") as td:
            for name, (status, source) in programs.items():
                with self.subTest(name):
                    built, output = self.compile_source(Path(td), source, name)
                    self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
                    self.assertEqual(
                        subprocess.run([str(output)], timeout=10).returncode, status)

    def test_let_scope_is_checked(self):
        bodies = {"escape": "add(let x = 1 in x, x)", "itself": "let x = x in x",
                  "shadow": "let x = 1 in let x = 2 in x", "parameter": "let n = 1 in n",
                  "reserved": "let less = 1 in 2", "builtin": "let add = 1 in add",
                  "body": "let x = 1", "literal": "let true = 1 in 2"}
        with tempfile.TemporaryDirectory(prefix="monadc-owned-scope-") as td:
            for name, body in bodies.items():
                with self.subTest(name):
                    built, output = self.compile_source(
                        Path(td), "module Bad where\nf : Signed64 -> Signed64\n"
                        f"f n = {body}\nmain : Signed64\nmain = f(1)\n", name)
                    self.assertNotEqual(built.returncode, 0)
                    self.assertFalse(output.exists())

    def test_booleans_run_natively(self):
        programs = {
            # Parameters, results, bindings, and block values may be Boolean.
            "flow": (111, """module Flow where
isEven : Signed64 -> Boolean64
isEven n = if equal(n, 0) then true else isOdd(sub(n, 1))
isOdd : Signed64 -> Boolean64
isOdd n = if equal(n, 0) then false else isEven(sub(n, 1))
pick : Boolean64 -> Signed64 -> Signed64 -> Signed64
pick flag yes no = if flag then yes else no
between : Signed64 -> Signed64 -> Signed64 -> Boolean64
between low x high = not(or(less(x, low), less(high, x)))
main : Signed64
main = let even = isEven(10) in let inside = between(1, 5, 9) in add(pick(and(even, inside), 100, 1), add(pick(isEven(7), 50, 8), pick(between(1, 0, 9), 20, pick(if even then less(2, 1) else true, 4, 3))))
"""),
            # The right operand diverges, so finishing proves it never ran.
            "lazy": (7, """module Lazy where
spin : Signed64 -> Boolean64
spin n = spin(add(n, 1))
main : Signed64
main = if and(or(true, spin(0)), not(and(false, spin(0)))) then 7 else 9
"""),
        }
        # Every operand pair selects its own bit, so one wrong row changes it.
        rows = [(a, b) for a in (False, True) for b in (False, True)]
        tables = {"and": lambda a, b: a and b, "or": lambda a, b: a or b}
        for operation, meaning in tables.items():
            terms = "0"
            for bit, (a, b) in enumerate(rows):
                call = f"{operation}(same({str(a).lower()}), same({str(b).lower()}))"
                terms = f"add(if {call} then {1 << bit} else 0, {terms})"
            programs[operation + "Table"] = (
                sum(1 << bit for bit, row in enumerate(rows) if meaning(*row)),
                "module Table where\nsame : Boolean64 -> Boolean64\nsame b = b\n"
                f"main : Signed64\nmain = {terms}\n")
        with tempfile.TemporaryDirectory(prefix="monadc-owned-booleans-") as td:
            for name, (status, source) in programs.items():
                with self.subTest(name):
                    built, output = self.compile_source(Path(td), source, name)
                    self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
                    self.assertEqual(
                        subprocess.run([str(output)], timeout=10).returncode, status)

    COLOURS = """module Colour where
data Colour :: Set
  Red : Colour
  Green : Colour
  Blue : Colour
data Shape :: Set
  Round : Shape
  Square : Shape
"""

    def test_enumerations_and_clauses_run_natively(self):
        programs = {
            "colour": (34, self.COLOURS + """next : Colour -> Colour
next Red = Green
next Green = Blue
next Blue = Red
same : Colour -> Colour -> Boolean64
same Red Red = true
same Green Green = true
same Blue Blue = true
same _ _ = false
weight : Colour -> Shape -> Signed64
weight Red Round = 1
weight c Square = if same(c, Blue) then 20 else 7
weight _ Round = 3
fact : Signed64 -> Signed64
fact 0 = 1
fact n = mul(n, fact(sub(n, 1)))
both : Boolean64 -> Boolean64 -> Boolean64
both true b = b
both false _ = false
main : Signed64
main = let c = next(next(next(Blue))) in if both(same(c, Blue), true) then add(fact(3), add(weight(c, Square), add(weight(next(c), Round), weight(Green, if same(c, Red) then Round else Square)))) else 0
"""),
            "literals": (0b1011, """module Literals where
sign : Signed64 -> Signed64
sign -9223372036854775808 = 1
sign -1 = 2
sign 0 = 4
sign _ = 8
main : Signed64
main = add(sign(-9223372036854775808), add(sign(-1), sign(1)))
"""),
        }
        # First-match order, checked for every argument pair at once.
        colours, shapes = ("Red", "Green", "Blue"), ("Round", "Square")
        clauses = [("Green", "_", 1), ("_", "Round", 0), ("Blue", "Square", 1), ("Red", "_", 0)]
        expected, terms = 0, "0"
        for bit, (c, s) in enumerate((c, s) for c in colours for s in shapes):
            value = next(v for p, q, v in clauses if p in ("_", c) and q in ("_", s))
            expected |= value << bit
            terms = f"add(mul(pick({c}, {s}), {1 << bit}), {terms})"
        programs["order"] = (expected, self.COLOURS + "pick : Colour -> Shape -> Signed64\n" + "".join(
            f"pick {p} {q} = {v}\n" for p, q, v in clauses) + f"main : Signed64\nmain = {terms}\n")
        with tempfile.TemporaryDirectory(prefix="monadc-owned-data-") as td:
            for name, (status, source) in programs.items():
                with self.subTest(name):
                    built, output = self.compile_source(Path(td), source, name)
                    self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
                    self.assertEqual(
                        subprocess.run([str(output)], timeout=10).returncode, status)

    def test_unsound_clauses_are_rejected(self):
        shape = "f : Shape -> Signed64\n"
        number = "f : Signed64 -> Signed64\n"
        rejected = {
            "missing": (shape + "f Round = 1\n", "f(Round)", "unmatched"),
            "missingNumber": (number + "f 0 = 1\n", "f(0)", "unmatched"),
            "unreachable": (shape + "f _ = 1\nf Round = 2\n", "f(Round)", "already cover"),
            "repeated": (shape + "f Round = 1\nf Square = 2\nf _ = 3\n", "f(Round)", "already cover"),
            "unknown": (shape + "f Rounded = 1\nf _ = 2\n", "f(Round)", "no constructor"),
            "foreign": (shape + "f Red = 1\nf _ = 2\n", "f(Round)", "different type"),
            "numberForData": (shape + "f 0 = 1\nf _ = 2\n", "f(Round)", "different type"),
            "wrongArgument": (shape + "f _ = 1\n", "f(Red)", "different type"),
            "dataAsNumber": (number + "f n = n\n", "f(Red)", "different type"),
            "numberAsData": (shape + "f _ = 1\n", "f(0)", "different type"),
            "dataArithmetic": (number + "f n = n\n", "add(Red, 1)", "different type"),
            "dataResult": ("", "Red", "different type"),
            "mixedArms": (shape + "f _ = 1\n", "f(if less(1, 2) then Round else Red)", "different type"),
            "arity": (shape + "f Round 1 = 1\n", "f(Round)", "takes 1 argument"),
            "twice": ("f : Shape -> Shape -> Signed64\nf a a = 1\n", "f(Round, Round)", "already bound"),
            "twiceMatched": ("f : Shape -> Shape -> Shape -> Signed64\nf a a Round = 1\nf _ _ _ = 2\n",
                             "f(Round, Round, Round)", "already bound"),
            "bound": ("", "let Red = 1 in 2", "not allowed"),
            "clash": ("data Other :: Set\n  Red : Other\n", "1", "declared twice"),
            "empty": ("data Empty :: Set\n", "1", "Empty"),
            "undeclared": ("f : Shade -> Signed64\nf _ = 1\n", "1", "'f'"),
        }
        with tempfile.TemporaryDirectory(prefix="monadc-owned-clauses-") as td:
            for name, (declarations, body, reason) in rejected.items():
                with self.subTest(name):
                    built, output = self.compile_source(
                        Path(td), f"{self.COLOURS}{declarations}main : Signed64\nmain = {body}\n", name)
                    self.assertNotEqual(built.returncode, 0)
                    self.assertIn(reason, built.stdout + built.stderr)
                    self.assertFalse(output.exists())

    CHAIN = """data Chain :: Set
  End : Chain
  Link : Signed64 → Chain → Chain
upto : Signed64 → Chain
upto 0 = End
upto n = Link n (upto (n - 1))
sum : Chain → Signed64
sum End = 0
sum (Link x rest) = x + sum rest
"""

    def test_constructors_with_fields_run_natively(self):
        accepted = {
            "list": (self.CHAIN, "sum (upto 8) + 6", 42),
            "deep": (self.CHAIN, "sum (upto 5000) - 12502500 + 7", 7),
            "shared": (self.CHAIN, "let c = upto 4 in sum (Link 1 c) + sum (Link 2 c) + sum c", 33),
            "reverse": (self.CHAIN + "onto : Chain → Chain → Chain\nonto End done = done\n"
                        "onto (Link x rest) done = onto rest (Link x done)\n"
                        "digits : Chain → Signed64 → Signed64\ndigits End n = n\n"
                        "digits (Link x rest) n = digits rest (n * 5 + x)\n",
                        "digits (onto (upto 3) End) 0", 1 * 25 + 2 * 5 + 3),
            # The first clause that fits decides, whichever column tells them apart.
            "nested": (self.CHAIN + "f : Chain → Signed64\nf (Link 1 (Link 2 End)) = 1\n"
                       "f (Link x (Link 2 _)) = 10 + x\nf (Link _ End) = 20\nf (Link x (Link y _)) = x * y\nf End = 40\n",
                       "f (Link 1 (Link 2 End)) + f (Link 1 (Link 2 (Link 0 End))) + f (Link 1 End) + "
                       "f (Link 3 (Link 4 End)) + f End", 1 + 11 + 20 + 12 + 40),
            "tree": ("data Tree :: Set\n  Leaf : Tree\n  Node : Tree → Signed64 → Tree → Tree\n"
                     "put : Signed64 → Tree → Tree\nput n Leaf = Node Leaf n Leaf\n"
                     "put n (Node l m r) = if n < m then Node (put n l) m r else Node l m (put n r)\n"
                     "least : Tree → Signed64\nleast Leaf = 99\nleast (Node Leaf n _) = n\nleast (Node l _ _) = least l\n"
                     "size : Tree → Signed64\nsize Leaf = 0\nsize (Node l _ r) = size l + 1 + size r\n",
                     "let t = put 5 (put 9 (put 3 (put 7 Leaf))) in least t * 10 + size t", 34),
            "truths": ("data Flags :: Set\n  Both : Boolean64 → Boolean64 → Flags\n  Neither : Flags\n"
                       "f : Flags → Signed64\nf (Both true b) = if b then 1 else 2\nf (Both b true) = if b then 4 else 8\n"
                       "f (Both _ _) = 16\nf Neither = 32\n",
                       "f (Both true true) + f (Both true false) + f (Both false true) + f (Both false false) + f Neither",
                       1 + 2 + 8 + 16 + 32),
            "colours": ("data Dot :: Set\n  At : Colour → Shape → Dot\n"
                        "f : Dot → Signed64\nf (At Red _) = 1\nf (At c Round) = g c\nf (At _ Square) = 9\n"
                        "g : Colour → Signed64\ng Blue = 3\ng _ = 5\n",
                        "f (At Red Square) + f (At Blue Round) * 10 + f (At Green Round) + f (At Blue Square)", 45),
            "negative": ("data Box :: Set\n  Boxed : Signed64 → Box\nopened : Box → Signed64\nopened (Boxed n) = n\n",
                         "opened (Boxed (0 - 9223372036854775807)) + 9223372036854775807 + opened (Boxed 6)", 6),
        }
        with tempfile.TemporaryDirectory(prefix="monadc-owned-fields-") as td:
            for name, (declarations, body, status) in accepted.items():
                with self.subTest(name):
                    built, output = self.compile_source(
                        Path(td), f"{self.COLOURS}{declarations}main : Signed64\nmain = {body}\n", name)
                    self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
                    self.assertEqual(subprocess.run([str(output)], timeout=10).returncode, status)

    def test_misused_fields_are_rejected(self):
        rejected = {
            "few": (self.CHAIN, "sum (Link 1)", "Link"),
            "many": (self.CHAIN, "sum (End 1)", "End"),
            "fieldType": (self.CHAIN, "sum (Link End End)", "different type"),
            "patternFew": (self.CHAIN + "f : Chain → Signed64\nf (Link x) = x\nf _ = 1\n", "f End", "Link"),
            "twice": (self.CHAIN + "f : Chain → Signed64\nf (Link x (Link x _)) = x\nf _ = 1\n", "f End", "already bound"),
            "missing": (self.CHAIN + "f : Chain → Signed64\nf End = 0\nf (Link 1 _) = 1\n", "f End", "unmatched"),
            "missingDeep": (self.CHAIN + "f : Chain → Signed64\nf End = 0\nf (Link _ End) = 1\n", "f End", "unmatched"),
            "covered": (self.CHAIN + "f : Chain → Signed64\nf End = 0\nf (Link _ _) = 1\nf (Link 1 End) = 2\n",
                        "f End", "already cover"),
            "unknownField": ("data Box :: Set\n  Boxed : Nowhere → Box\n", "1", "'Box' uses a type"),
        }
        with tempfile.TemporaryDirectory(prefix="monadc-owned-misuse-") as td:
            for name, (declarations, body, reason) in rejected.items():
                with self.subTest(name):
                    built, output = self.compile_source(
                        Path(td), f"{self.COLOURS}{declarations}main : Signed64\nmain = {body}\n", name)
                    self.assertNotEqual(built.returncode, 0)
                    self.assertIn(reason, built.stdout + built.stderr)
                    self.assertFalse(output.exists())

    def test_heap_is_present_only_when_used_and_traps_when_full(self):
        # Each call takes one cell of 88 bytes, and the calls stay shallow.
        waste = ("data Wide :: Set\n  Wide10 : " + "Signed64 → " * 10 + "Wide\n"
                 "first : Wide → Signed64\nfirst (Wide10 a _ _ _ _ _ _ _ _ _) = a\n"
                 "waste : Signed64 → Signed64\nwaste 0 = 0\n"
                 "waste n = first (Wide10 n n n n n n n n n n) + waste (n - 1) + waste (n - 1)\n")
        heap = (1, 6, 0, 0x10000000, 0x10000000, 0, 1 << 30, 4096)
        programs = {"none": ("", "3", False, 3), "used": (waste, "waste 3", True, 11),
                    "full": (waste, "waste 25", True, -signal.SIGILL)}
        with tempfile.TemporaryDirectory(prefix="monadc-owned-heap-") as td:
            for name, (declarations, body, present, status) in programs.items():
                with self.subTest(name):
                    built, output = self.compile_source(
                        Path(td), f"module Heap where\n{declarations}main : Signed64\nmain = {body}\n", name)
                    self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
                    image = output.read_bytes()
                    count = struct.unpack_from("<H", image, 56)[0]
                    segments = [struct.unpack_from("<IIQQQQQQ", image, 64 + 56 * at) for at in range(count)]
                    writable = [segment for segment in segments if segment[0] == 1 and segment[1] & 2]
                    self.assertEqual(writable, [heap] if present else [])
                    self.assertFalse([segment for segment in segments if segment[1] & 3 == 3])
                    self.assertEqual(subprocess.run([str(output)], timeout=30).returncode, status)

    LISTS = """data List (A : Set) :: Set
  End : List A
  Link : A → List A → List A
data Maybe a = Nothing | Just a
upto : Signed64 → List Signed64
upto 0 = End
upto n = Link n (upto (n - 1))
same : List A → List A
same End = End
same (Link x r) = Link x (same r)
sum : List Signed64 → Signed64
sum End = 0
sum (Link x r) = x + sum r
size : {A : Set} → List A → Signed64
size End = 0
size (Link _ r) = 1 + size r
append : List a → List a → List a
append End other = other
append (Link x r) other = Link x (append r other)
first : List a → Maybe a
first End = Nothing
first (Link x _) = Just x
or-else : Maybe a → a → a
or-else Nothing x = x
or-else (Just x) _ = x
"""

    def test_types_with_parameters_run_natively(self):
        programs = {
            "sum": (self.LISTS, 'sum (append (upto 3) (same (upto 8)))', 42),
            "nested": (self.LISTS, 'size (append (Link (upto 3) End) (Link End (Link (upto 1) End))) * 10 + sum (or-else (first (Link (upto 4) End)) End)', 40),
            "truth": (self.LISTS, 'if or-else (first (Link true End)) false then size (Link false (Link true End)) else 9', 2),
            "empty": (self.LISTS, 'size End + or-else Nothing 5', 5),
            "let": (self.LISTS, 'let none = End in let one = Link 4 none in sum one + size (append none one)', 5),
            "pair": (self.LISTS + 'data Pair (A B : Set) :: Set\n  Two : A → B → Pair A B\ndata Either e a = Left e | Right (List a)\nswap : Pair a b → Pair b a\nswap (Two x y) = Two y x\nleft : Pair a b → a\nleft (Two x _) = x\nzip : List a → List b → List (Pair a b)\nzip (Link x r) (Link y s) = Link (Two x y) (zip r s)\nzip _ _ = End\neither : Either Signed64 a → Signed64\neither (Left n) = n\neither (Right l) = size l\n', 'let z = zip (upto 9) (Link true (Link false End)) in size z + (if left (swap (left (Two (Two 1 true) 3))) then 10 else 20) + either (Right (Link 1 End))', 13),
            "mutual": (self.LISTS + 'data Tree a = Node a (List (Tree a))\ntotal : Tree Signed64 → Signed64\ntotal (Node n kids) = n + totals kids\ntotals : List (Tree Signed64) → Signed64\ntotals End = 0\ntotals (Link t r) = total t + totals r\n', 'total (Node 1 (Link (Node 2 End) (Link (Node 3 End) End)))', 6),
            "shadow": (self.LISTS + 'other : Signed64 → Signed64\nother size = size + 1\n', 'other (size (upto 4))', 5),
        }
        with tempfile.TemporaryDirectory(prefix="monadc-owned-parameters-") as td:
            for name, (declarations, body, status) in programs.items():
                with self.subTest(name):
                    built, output = self.compile_source(
                        Path(td), f"module Poly where\n{declarations}main : Signed64\nmain = {body}\n", name)
                    self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
                    self.assertEqual(subprocess.run([str(output)], timeout=10).returncode, status)

    def test_misused_parameters_are_rejected(self):
        programs = {
            "mixed": (self.LISTS, 'size (Link 1 (Link true End))', 'different type'),
            "wrongarg": (self.LISTS, 'sum (Link true End)', 'different type'),
            "generic": (self.LISTS + 'bad : a → b\nbad x = x\n', '1', 'different type'),
            "genericNumber": (self.LISTS + 'bad : a → a\nbad x = 1\n', '1', 'different type'),
            "genericUnknown": (self.LISTS + 'bad : a → a\nbad x = missing x\n', '1', "'missing'"),
            "endless": (self.LISTS + 'grow : a → Signed64\ngrow x = grow (Link x End)\n', 'grow 1', 'endless types'),
            "endlessType": (self.LISTS + 'data Bad a = Bad1 (Bad (List a)) | Bad2\nf : Bad Signed64 → Signed64\nf _ = 1\n', 'f Bad2', 'endless types'),
            "count": (self.LISTS + 'f : List → Signed64\nf _ = 1\n', 'f End', 'List'),
            "count2": (self.LISTS + 'f : List Signed64 Signed64 → Signed64\nf _ = 1\n', '1', 'List'),
            "function": (self.LISTS + 'f : (a → b) → a → b\nf g x = g x\n', '1', 'not a function'),
            "undeclared": ('f : Shade → Signed64\nf _ = 1\n', '1', "'f'"),
            "result": ('data Box a :: Set\n  Boxed : a → Box Signed64\n', '1', 'Box a'),
            "twice": (self.LISTS + 'size : Signed64 → Signed64\nsize x = x\n', '1', 'declared twice'),
            "missing": (self.LISTS + 'f : Maybe a → Signed64\nf Nothing = 1\n', 'f (Just 1)', 'unmatched'),
        }
        with tempfile.TemporaryDirectory(prefix="monadc-owned-parameters-") as td:
            for name, (declarations, body, reason) in programs.items():
                with self.subTest(name):
                    built, output = self.compile_source(
                        Path(td), f"module Poly where\n{declarations}main : Signed64\nmain = {body}\n", name)
                    self.assertNotEqual(built.returncode, 0)
                    self.assertIn(reason, built.stdout + built.stderr)
                    self.assertFalse(output.exists())

    LIST_NOTATION = """data List a :: Set
  [] : List a
  _∷_ : a → List a → List a

infixr 5 _∷_ _++_

_++_ : List a → List a → List a
[] ++ ys = ys
(x ∷ xs) ++ ys = x ∷ (xs ++ ys)

data Maybe a = Nothing | Just a

sum : List Signed64 → Signed64
sum [] = 0
sum (x ∷ xs) = x + sum xs

"""

    def test_lists_matches_and_guards_run_natively(self):
        programs = {
            "literal": (self.LIST_NOTATION + '', 'sum [20, 20, 2]', 42),
            "append": (self.LIST_NOTATION + '', 'sum ([1, 2] ++ [3] ++ (4 ∷ 5 ∷ []))', 15),
            "nested": (self.LIST_NOTATION + 'f : List Signed64 → Signed64\nf (a ∷ b ∷ _) = a - b\nf [a] = a\nf [] = 7\n\n', 'f [9, 2] * 100 + f [5] * 10 + f []', 245),
            "match": (self.LIST_NOTATION + 'f : Maybe Signed64 → Signed64 → Signed64\nf m k =\n  m\n    | Nothing = k\n    | Just v = v + k\n\n', 'f (Just 30) 5 + f Nothing 7', 42),
            "matchInMatch": (self.LIST_NOTATION + 'f : List (Maybe Signed64) → Signed64\nf xs =\n  xs\n    | [] = 1\n    | (m ∷ rest) =\n        m\n          | Nothing = 2 + f rest\n          | Just v = v + f rest\n\n', 'f [Just 10, Nothing, Just 29]', 42),
            "guards": (self.LIST_NOTATION + 'f : Signed64 → Signed64\nf x\n  | x < 3 -> 10\n  | x < 6 -> 20\n  | otherwise -> 30\n\n', 'f 1 + f 4 + f 9', 60),
            "fall": (self.LIST_NOTATION + 'f : Maybe Signed64 → Signed64\nf (Just x)\n  | x < 3 -> 10\nf _ = 5\n\n', 'f (Just 1) + f (Just 8) + f Nothing', 20),
            "guardMatch": (self.LIST_NOTATION + 'f : Maybe Signed64 → Signed64\nf m =\n  m\n    | Just x\n        | x < 3 -> 10\n        | otherwise -> x\n    | Nothing = 1\n\n', 'f (Just 2) + f (Just 20) + f Nothing', 31),
            "tuple": (self.LIST_NOTATION + 'swap : (a , b) → (b , a)\nswap (x , y) = (y , x)\n\nfirst : (a , b) → a\nfirst (x , _) = x\n\n', 'first (swap (true , 42))', 42),
            "shadow": (self.LIST_NOTATION + 'f : Signed64 → Maybe Signed64 → Signed64\nf x m =\n  m\n    | Just x = x\n    | Nothing = x\n\n', 'f 40 (Just 1) + f 41 Nothing', 42),
            "letMatch": (self.LIST_NOTATION + 'f : Maybe Signed64 → Signed64\nf m =\n  let k = 40 in\n    m\n      | Just v = v + k\n      | Nothing = k\n\n', 'f (Just 2)', 42),
            "poly": (self.LIST_NOTATION + 'or-else : Maybe a → a → a\nor-else m d =\n  m\n    | Just v = v\n    | Nothing = d\n\n', 'if or-else (Just true) false then or-else Nothing 42 else 0', 42),
            "langList": ('total : List Signed64 → Signed64\ntotal [] = 0\ntotal [x|xs] = x + total xs\n\n', 'total [40, 2]', 42),
            "langType": ('count : [a] → Signed64\ncount [] = 0\ncount (_ ∷ xs) = 1 + count xs\n\n', 'count [1, 2, 3] + count [true]', 4),
        }
        with tempfile.TemporaryDirectory(prefix="monadc-owned-notation-") as td:
            for name, (declarations, body, status) in programs.items():
                with self.subTest(name):
                    built, output = self.compile_source(
                        Path(td), f"module Poly where\n{declarations}main : Signed64\nmain = {body}\n", name)
                    self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
                    self.assertEqual(subprocess.run([str(output)], timeout=10).returncode, status)

    def test_misused_lists_matches_and_guards_are_rejected(self):
        programs = {
            "mixed": (self.LIST_NOTATION + '', 'sum [1, true]', 'different type than its context needs'),
            "unknownOp": (self.LIST_NOTATION + '', '1 ⊕ 2', "no function is named '⊕'"),
            "missingCase": (self.LIST_NOTATION + 'f : Maybe Signed64 → Signed64\nf m =\n  m\n    | Just v = v\n\n', 'f (Just 1)', 'leaves some arguments unmatched'),
            "guardOpen": (self.LIST_NOTATION + 'f : Signed64 → Signed64\nf x\n  | x < 3 -> 10\n\n', 'f 1', "'f' leaves some arguments unmatched"),
            "guardType": (self.LIST_NOTATION + 'f : Signed64 → Signed64\nf x\n  | x -> 10\n  | otherwise -> 1\n\n', 'f 1', 'different type than its context needs'),
            "branchType": (self.LIST_NOTATION + 'f : Maybe Signed64 → Signed64\nf m =\n  m\n    | Just v = v\n    | Nothing = true\n\n', 'f (Just 1)', 'different type than its context needs'),
            "unreached": (self.LIST_NOTATION + 'f : Maybe Signed64 → Signed64\nf m =\n  m\n    | _ = 1\n    | Nothing = 2\n\n', 'f (Just 1)', 'earlier clauses already cover this one'),
            "precedence": ('infixl 5 _∷_\n\n', '1', 'operator precedence'),
        }
        with tempfile.TemporaryDirectory(prefix="monadc-owned-notation-") as td:
            for name, (declarations, body, reason) in programs.items():
                with self.subTest(name):
                    built, output = self.compile_source(
                        Path(td), f"module Poly where\n{declarations}main : Signed64\nmain = {body}\n", name)
                    self.assertNotEqual(built.returncode, 0)
                    self.assertIn(reason, built.stdout + built.stderr)
                    self.assertFalse(output.exists())

    def test_source_notation_is_read_as_monad(self):
        accepted = """;;; Notation.mon --- header

:author Nobody
:version 1.0.0

;;; Commentary:

 Prose with "an open quote, 9 → symbols ∷ and (unbalanced [ brackets.

;;; Code:

module Notation where

| Prose in the first column; answer = 1.
answer : Signed64 → Signed64  ; both arrows are one token
answer 0x1F = 0x2a ; the rest of the line is a comment: answer _ = 1
answer _ = 0 -| a block "comment |- • and the rest of a line
main : Signed64
main = answer(31)
"""
        def program(body, declarations=""):
            return f"module Notation where\n{declarations}main : Signed64\nmain = {body}\n"
        rejected = {
            "openString": (program('"open'), "line 3, column 8: this string does not end"),
            "badEscape": (program(r'"\q"'), "line 3, column 8"),
            "string": (program('"text"'), "expected expression"),
            "openBlock": (program("1 -| open"), "line 3, column 10: this comment never ends"),
            # Notation of other languages is not a comment here.
            "dashes": (program("1 -- note"), "parser:"),
            "braces": (program("1 {- note -}"), "column 10: expected expression"),
            "digitWord": (program("64-bit"), "nothing is named '64-bit'"),
            "digitName": (program("1", "9lives : Signed64\n9lives = 1\n"), "9lives"),
            "badHexadecimal": (program("0xfg"), "nothing is named '0xfg'"),
            "hugeHexadecimal": (program("0x8000000000000000"), "does not fit"),
            "openBracket": (program("(1"), "line 3, column 8: expected a partner"),
            "wrongBracket": (program("(1]"), "line 3, column 10: expected a partner"),
            "strayBracket": (program("1)"), "line 3, column 9: expected a partner"),
            "bracket": (program("[1]"), "different type than its context needs"),
        }
        with tempfile.TemporaryDirectory(prefix="monadc-owned-notation-") as td:
            built, output = self.compile_source(Path(td), accepted, "notation")
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            self.assertEqual(subprocess.run([str(output)], timeout=10).returncode, 42)
            for name, (source, reason) in rejected.items():
                with self.subTest(name):
                    built, output = self.compile_source(Path(td), source, name)
                    self.assertNotEqual(built.returncode, 0)
                    self.assertIn(reason, built.stdout + built.stderr)
                    self.assertFalse(output.exists())

    def test_operators_group_as_in_monad(self):
        cases = {"2 + 3 * 4": 14, "20 - 5 - 3": 12, "(20 - 5) * 2": 30, "2 * 3 + 4 * 5": 26,
                 "twice 4 + 1": 9, "twice (4 + 1)": 10, "twice(4) + 1": 9, "7 - -2": 9,
                 "if 1 + 1 == 2 and 3 < 2 + 2 then 1 else 0": 1,
                 "if 1 == 2 or 2 == 2 and 3 < 2 then 1 else 0": 0,
                 "if not (1 < 2) then 1\n  else twice 3": 6}
        program = ("module Group where\ntwice : Signed64 → Signed64\ntwice x = x + x\n"
                   "main : Signed64\nmain = {}\n")
        with tempfile.TemporaryDirectory(prefix="monadc-owned-operators-") as td:
            for index, (body, value) in enumerate(cases.items()):
                with self.subTest(body):
                    built, output = self.compile_source(Path(td), program.format(body), f"group{index}")
                    self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
                    self.assertEqual(subprocess.run([str(output)], timeout=10).returncode, value)
            built, output = self.compile_source(Path(td), program.format("1 <> 2"), "unknown")
            self.assertNotEqual(built.returncode, 0)
            self.assertIn("no function is named '<>'", built.stdout + built.stderr)
            self.assertFalse(output.exists())

    # Two modules that declare the same names, and one that hides some.
    MODULES = {
        "Shapes": "module Shapes where\ndata Shape :: Set\n  Round : Shape\n  Flat : Shape\n"
                  "sides : Shape → Signed64\nsides Round = 1\nsides Flat = 4\n"
                  "add-one : Signed64 → Signed64\nadd-one x = helper x\n"
                  "helper : Signed64 → Signed64\nhelper x = x + 1\n",
        "Deep.Colours": "import Shapes\nmodule Deep.Colours where\n| Prose.\n"
                        "helper : Signed64 → Signed64\nhelper x = x + 100\n"
                        "both : Shape → Signed64\nboth s = helper (add-one (sides s))\n",
        "Few": "module Few [shown, Kind]\ndata Kind :: Set\n  Good : Kind\n  Bad : Kind\n"
               "shown : Kind → Signed64\nshown k = hidden k\n"
               "hidden : Kind → Signed64\nhidden Good = 7\nhidden Bad = 8\n",
        "Lost": "module Lost where\nlost : Signed64 → Signed64\nlost x = own x\n",
        "Ring": "import Rong\nmodule Ring where\nring : Signed64\nring = 1\n",
        "Rong": "import Ring\nmodule Rong where\nrong : Signed64\nrong = 1\n",
        "Named": "module Different where\nd : Signed64\nd = 1\n",
        "Faulty": "module Faulty where\nf : Signed64\nf = (1\n",
        "Pun": "module Pun where\nadd : Signed64 → Signed64\nadd x = x\n",
    }

    def test_imports_link_a_whole_program(self):
        own = "own : Signed64 → Signed64\nown x = x + 50\n"
        accepted = {
            "used": ("import Shapes", "", "sides Flat + add-one 1", 6),
            "indirect": ("import Shapes\nimport Deep.Colours", "", "both Flat", 105),
            "lastWins": ("import Shapes\nimport Deep.Colours", "", "helper 1", 101),
            "lastWinsToo": ("import Deep.Colours\nimport Shapes", "", "helper 1", 2),
            "qualified": ("import Shapes\nimport Deep.Colours", "", "Shapes.helper 1 + Deep.Colours.helper 1", 103),
            "ownWins": ("import Shapes", "helper : Signed64 → Signed64\nhelper x = x + 9\n",
                        "helper 1 + add-one 1", 12),
            "localWins": ("import Shapes", "f : Signed64 → Signed64\nf helper = helper\n", "f 3", 3),
            # These would share a symbol if `-` were only replaced.
            "distinctSymbols": ("", "a-b : Signed64 → Signed64\na-b x = x + 1\n"
                                "a_b : Signed64 → Signed64\na_b x = x + 2\n"
                                "a-b? : Signed64 → Signed64\na-b? x = x + 4\n", "a-b 0 + a_b 0 * 10 + a-b? 0 * 30", 141),
            "exported": ("import Few", "", "shown Bad", 8),
            "afterHeader": ("", "import Shapes\n", "sides Round", 1),
            "sameConstructor": ("import Shapes", "data Mine :: Set\n  Flat : Mine\n  Tall : Mine\n"
                                "mine : Mine → Signed64\nmine Flat = 20\nmine Tall = 30\n",
                                "mine Flat + sides Shapes.Flat", 24),
        }
        rejected = {
            "notPassedOn": ("import Deep.Colours", "", "sides 1", "no function is named 'sides'"),
            "hidden": ("import Few", "", "hidden Good", "no function is named 'hidden'"),
            "noCapture": ("import Lost", own, "lost 1", "'Lost.own'"),
            "cycle": ("import Ring", "", "1", "imports itself"),
            "misnamed": ("import Named", "", "1", "import Named: surface: its file declares module Different"),
            "faulty": ("import Faulty", "", "1", "import Faulty: parser: line 3, column 5"),
            "missing": ("import Not.There", "", "1", "there is no module Not.There"),
            "pun": ("import Pun", "", "add(1, 2)", "not allowed here: add"),
            "twoTypes": ("import Shapes\nimport Few", "", "sides Good", "different type"),
        }
        with tempfile.TemporaryDirectory(prefix="monadc-owned-imports-") as td:
            for name, text in self.MODULES.items():
                path = Path(td, *name.split(".")).with_suffix(".mon")
                path.parent.mkdir(exist_ok=True)
                path.write_text(text, encoding="utf-8")
            program = "{}\nmodule Program where\n{}main : Signed64\nmain = {}\n"
            for name, (imports, declarations, body, status) in accepted.items():
                with self.subTest(name):
                    built, output = self.compile_source(Path(td), program.format(imports, declarations, body), name, cwd=td)
                    self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
                    self.assertEqual(subprocess.run([str(output)], timeout=10).returncode, status)
            for name, (imports, declarations, body, reason) in rejected.items():
                with self.subTest(name):
                    built, output = self.compile_source(Path(td), program.format(imports, declarations, body), name, cwd=td)
                    self.assertNotEqual(built.returncode, 0)
                    self.assertIn(reason, built.stdout + built.stderr)
                    self.assertFalse(output.exists())

    def test_word_operations_run_natively(self):
        # Exit statuses keep the low byte, enough to tell these patterns apart.
        cases = {"bitAnd(same(-6), 251)": -6 & 251, "bitOr(same(6), 9)": 6 | 9,
                 "bitXor(same(-1), -43)": -1 ^ -43, "bitAnd(same(-256), same(-1))": 0,
                 "bitXor(bitOr(same(80), 5), bitAnd(same(12), 10))": (80 | 5) ^ (12 & 10)}
        with tempfile.TemporaryDirectory(prefix="monadc-owned-words-") as td:
            for index, (body, value) in enumerate(cases.items()):
                with self.subTest(body):
                    built, output = self.compile_source(
                        Path(td), "module Words where\nsame : Signed64 -> Signed64\n"
                        f"same x = x\nmain : Signed64\nmain = {body}\n", f"words{index}")
                    self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
                    self.assertEqual(
                        subprocess.run([str(output)], timeout=10).returncode, value & 255)

    def test_division_runs_and_traps_natively(self):
        least = -(1 << 63)
        cases = {"div(same(85), 2)": 42, "rem(same(85), 43)": 42,
                 # Truncation toward zero; the remainder follows the dividend.
                 "div(same(-7), 2)": -3, "rem(same(-7), 2)": -1,
                 "div(same(7), same(-2))": -3, "rem(same(7), same(-2))": 1,
                 f"bitAnd(div(same({least}), 3), 255)": -(-least // 3),
                 # A guard must keep the division from running early.
                 "if equal(same(0), 0) then 3 else div(5, same(0))": 3}
        # An unused division still traps, as does the one overflowing quotient.
        faults = ["div(1, same(0))", "rem(1, same(0))", f"div(same({least}), same(-1))",
                  "let unused = div(1, same(0)) in 5"]
        program = ("module Divide where\nsame : Signed64 -> Signed64\n"
                   "same x = x\nmain : Signed64\nmain = {}\n")
        with tempfile.TemporaryDirectory(prefix="monadc-owned-division-") as td:
            expected = [(body, value & 255) for body, value in cases.items()]
            expected += [(body, -signal.SIGFPE) for body in faults]
            for index, (body, status) in enumerate(expected):
                with self.subTest(body):
                    built, output = self.compile_source(
                        Path(td), program.format(body), f"divide{index}")
                    self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
                    self.assertEqual(
                        subprocess.run([str(output)], timeout=10).returncode, status)

    def test_booleans_and_integers_do_not_mix(self):
        bodies = {"result": "less(1, 2)", "test": "if add(1, 2) then 1 else 2",
                  "number": "if 1 then 1 else 2", "operand": "add(true, 1)",
                  "comparison": "if equal(true, true) then 1 else 2",
                  "arms": "if true then 1 else false",
                  "argument": "f(true)", "connective": "if and(1, true) then 1 else 2",
                  "binding": "let x = true in add(x, 1)", "arity": "if not(true, true) then 1 else 2",
                  "dangling": "if less(1, 2) then 1"}
        with tempfile.TemporaryDirectory(prefix="monadc-owned-tests-") as td:
            for name, body in bodies.items():
                with self.subTest(name):
                    built, output = self.compile_source(
                        Path(td), "module Bad where\nf : Signed64 -> Signed64\nf x = x\n"
                        f"main : Signed64\nmain = {body}\n", name)
                    self.assertNotEqual(built.returncode, 0)
                    stage = "parser:" if name in {"arity", "dangling"} else "lowering:"
                    self.assertIn(stage, built.stdout + built.stderr)
                    self.assertFalse(output.exists())
            built, output = self.compile_source(
                Path(td), "module Bad where\nmain : Boolean64\nmain = true\n", "entry")
            self.assertNotEqual(built.returncode, 0)
            self.assertIn("resolver:", built.stdout + built.stderr)
            self.assertFalse(output.exists())

    def test_rejection_preserves_existing_output_and_rejects_emit_conflicts(self):
        with tempfile.TemporaryDirectory(prefix="monadc-owned-rejection-") as td:
            work = Path(td)
            output = work / "program"
            output.write_bytes(b"previous executable")
            built, _ = self.compile_source(work,
                "module Bad where\nmain : UnsupportedType\nmain = 42\n")
            self.assertNotEqual(built.returncode, 0)
            self.assertEqual(output.read_bytes(), b"previous executable")
            built, _ = self.compile_source(work,
                "module Good where\nmain : Signed64\nmain = 42\n", extra=("--emit-ir",))
            self.assertNotEqual(built.returncode, 0)
            self.assertEqual(output.read_bytes(), b"previous executable")


if __name__ == "__main__":
    unittest.main()
