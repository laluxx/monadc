"""Frontend regressions exercised through generated native executables."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from src.testing.monad_binary import resolve_monad_binary

ROOT = Path(__file__).resolve().parents[3]
MONAD = resolve_monad_binary()


class NativeFrontendContracts(unittest.TestCase):
    def test_collection_append_dispatches_on_function_results(self):
        with tempfile.TemporaryDirectory(prefix="monadc-result-append-") as td:
            work = Path(td)
            source = work / "Main.mon"
            source.write_text('''import Builtin.List
import Builtin.Nat
import Data.Nat
import Builtin.String
module ResultAppend
data Element :: Set
  First : Element
  Second : Element
  Third : Element
data Holder :: Set
  Hold : List Element → Holder
items : Holder → List Element
items (Hold values) = values
combined : Holder → List Element
combined holder = items holder ++ items (Hold [Second, Third])
show (nat-to-int (length (combined (Hold [First]))))
''')
            for optimization in ("-O0", "-O2"):
                binary = work / ("program" + optimization)
                built = subprocess.run([str(MONAD), optimization, str(source), "-o", str(binary)],
                                       cwd=ROOT, capture_output=True, text=True, timeout=120)
                self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
                ran = subprocess.run([str(binary)], capture_output=True, text=True, timeout=10)
                self.assertEqual(ran.returncode, 0, ran.stderr)
                self.assertEqual(ran.stdout, "3\n")

    def test_optimized_import_uses_its_defining_scope(self):
        with tempfile.TemporaryDirectory(prefix="monadc-import-inline-") as td:
            work = Path(td)
            (work / "Provider.mon").write_text('''module Provider [public subtract]
private : Int → Int
private value = value + 1
public : Int → Int
public value = private value
subtract : Int → Int → Int
subtract left right = left - right
''')
            for shadow in (False, True):
                source = work / ("Shadow.mon" if shadow else "Main.mon")
                source.write_text("import Provider\nmodule ImportScope\n" +
                                  ("private : Int → Int\nprivate value = value + 1000\n"
                                   if shadow else "") +
                                  "left : Int\nleft = 1\nright : Int\nright = 5\n"
                                  "show (public 41)\nshow (subtract right left)\n")
                env = os.environ.copy()
                env["MONAD_MODULE_PATH"] = str(work)
                for optimization in ("-O0", "-O2"):
                    with self.subTest(shadow=shadow, optimization=optimization):
                        binary = work / (source.stem + optimization)
                        built = subprocess.run([str(MONAD), optimization, str(source), "-o", str(binary)],
                                               cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
                        self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
                        ran = subprocess.run([str(binary)], capture_output=True, text=True, timeout=10)
                        self.assertEqual(ran.returncode, 0, ran.stderr)
                        self.assertEqual(ran.stdout, "42\n4\n")

    def test_collection_alias_empty_pattern_remains_a_collection(self):
        with tempfile.TemporaryDirectory(prefix="monadc-list-alias-pattern-") as td:
            work = Path(td)
            (work / "AliasProvider.mon").write_text('''import Builtin.List
module AliasProvider [Bytes]
type Bytes = (List Int)
''')
            source = work / "Main.mon"
            binary = work / "program"
            source.write_text('''import Builtin.List
import AliasProvider
module ListAliasPatterns
type LocalBytes = (List Int)
head-or-zero : Bytes → Int
head-or-zero [] = 0
head-or-zero (value ∷ rest) = value
local-head : LocalBytes → Int
local-head [] = 0
local-head (value ∷ rest) = value
show (head-or-zero [])
show (head-or-zero [42])
show (local-head [])
show (local-head [23])
''')
            env = os.environ.copy()
            env["MONAD_MODULE_PATH"] = str(work)
            built = subprocess.run([str(MONAD), str(source), "-o", str(binary)],
                                   cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            ran = subprocess.run([str(binary)], capture_output=True, text=True, timeout=10)
            self.assertEqual(ran.returncode, 0, ran.stderr)
            self.assertEqual(ran.stdout, "0\n42\n0\n23\n")

    def test_constructor_fields_inside_nested_list_patterns(self):
        with tempfile.TemporaryDirectory(prefix="monadc-nested-list-") as td:
            work = Path(td)
            source = work / "Main.mon"
            binary = work / "program"
            source.write_text('''import Builtin.List
module NestedListPatterns
data Instruction :: Set
  Enter : Int → Instruction
  Other : Instruction
select : List (List Instruction) → Int
select ((Enter bytes ∷ prologue) ∷ rest) = bytes
select _ = 0
empty-first : List (List Instruction) → Bool
empty-first ([] ∷ rest) = True
empty-first _ = False
deep : List (List (List Instruction)) → Int
deep (((Enter value ∷ inner) ∷ middle) ∷ outer) = value
deep _ = 0
show (select (∷ [(Enter 42)] []))
show (select (∷ [Other] []))
show (select (∷ [] []))
show (select [])
show (select (∷ [(Enter 23), Other] (∷ [(Enter 1)] [])))
show (empty-first (∷ [] []))
show (empty-first (∷ [Other] []))
show (deep (∷ (∷ [(Enter 9)] []) []))
show (deep (∷ (∷ [] []) []))
''')
            built = subprocess.run([str(MONAD), str(source), "-o", str(binary)],
                                   cwd=ROOT, capture_output=True, text=True, timeout=120)
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            ran = subprocess.run([str(binary)], capture_output=True, text=True, timeout=10)
            self.assertEqual(ran.returncode, 0, ran.stderr)
            self.assertEqual(ran.stdout, "42\n0\n0\n0\n23\nTrue\nFalse\n9\n0\n")

    def test_finite_member_followed_by_grouped_pattern_is_nullary(self):
        with tempfile.TemporaryDirectory(prefix="monadc-finite-pattern-") as td:
            work = Path(td)
            source = work / "Main.mon"
            binary = work / "program"
            source.write_text('''module FinitePatterns
data Operation :: Set
  Pop : Operation
  Other : Operation
data Instruction :: Set
  Unary : Operation → Instruction
select : Bool → Instruction → Int
select True (Unary Pop) = 3
select _ _ = 4
show (select True (Unary Pop))
show (select False (Unary Pop))
show (select True (Unary Other))
''')
            built = subprocess.run([str(MONAD), str(source), "-o", str(binary)],
                                   cwd=ROOT, capture_output=True, text=True, timeout=120)
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            ran = subprocess.run([str(binary)], capture_output=True, text=True, timeout=10)
            self.assertEqual(ran.returncode, 0, ran.stderr)
            self.assertEqual(ran.stdout, "3\n4\n4\n")

    def test_indexed_data_prescan_does_not_consume_later_equations(self):
        with tempfile.TemporaryDirectory(prefix="monadc-data-arities-") as td:
            work = Path(td)
            source = work / "Main.mon"
            binary = work / "program"
            source.write_text('''import Data.Either
import Builtin.List
module DataArities
data Marker :: Set
  Mark : Marker
arity-identity : Int → Either String Int
arity-identity value =
  Right value
    | Left message = Left message
    | Right result = Right result
values : List (Either String Int)
values = [Right 1, arity-identity 2, Right 3]
count : List (Either String Int) → Int
count [] = 0
count (_ ∷ rest) = 1 + count rest
show (count values)
''')
            built = subprocess.run([str(MONAD), str(source), "-o", str(binary)],
                                   cwd=ROOT, capture_output=True, text=True, timeout=120)
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            ran = subprocess.run([str(binary)], capture_output=True, text=True, timeout=10)
            self.assertEqual(ran.returncode, 0, ran.stderr)
            self.assertEqual(ran.stdout, "3\n")

    def test_comma_separated_list_elements_group_function_applications(self):
        with tempfile.TemporaryDirectory(prefix="monadc-list-calls-") as td:
            work = Path(td)
            source = work / "Main.mon"
            binary = work / "program"
            source.write_text('''import Builtin.List
module ListCalls
increment : Int → Int
increment n = n + 1
sum : List Int → Int
sum [] = 0
sum (n ∷ rest) = n + sum rest
values : List Int
values = [increment 1, increment 2, (increment 3)]
show (sum values)
''')
            built = subprocess.run([str(MONAD), str(source), "-o", str(binary)],
                                   cwd=ROOT, capture_output=True, text=True, timeout=120)
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            ran = subprocess.run([str(binary)], capture_output=True, text=True, timeout=10)
            self.assertEqual(ran.returncode, 0, ran.stderr)
            self.assertEqual(ran.stdout, "9\n")

    def test_let_body_receives_the_declared_collection_result_type(self):
        with tempfile.TemporaryDirectory(prefix="monadc-let-collection-") as td:
            work = Path(td)
            source = work / "Main.mon"
            binary = work / "program"
            source.write_text('''import Builtin.List
import Builtin.Nat
import Data.Nat
import Data.Either
module LetCollection
type Bytes = (List Nat)
data Failure :: Set
  Failed : Failure
parts : List (Either Failure Bytes)
parts =
  [Right [1], Right [2]]
selected : Bool → List (Either Failure Bytes)
selected flag =
  (if flag then [] else parts) ++
  (if flag then parts else [])
prefix : Bool → Nat → List Nat
prefix force base =
  let value = nat-add base 1 in
  if force or not (nat-equal? value 64) then [value] else []
extra : Bool → List Nat
extra flag =
  (if flag then [] else prefix True 63) ++
  (if flag then prefix True 63 else [])
extension : Bool → Nat → List Nat
extension flag value =
  let bytes = if flag then [] else [value] in
  [value] ++ bytes
show (nat-to-int (length (prefix False 63)))
show (nat-to-int (length (prefix True 63)))
show (nat-to-int (length (prefix False 0)))
show (nat-to-int (length (extra True)))
show (nat-to-int (length (extra False)))
show (nat-to-int (length (selected True)))
show (nat-to-int (length (selected False)))
show (nat-to-int (length (extension True 1)))
show (nat-to-int (length (extension False 1)))
''')
            built = subprocess.run([str(MONAD), str(source), "-o", str(binary)],
                                   cwd=ROOT, capture_output=True, text=True, timeout=120)
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            ran = subprocess.run([str(binary)], capture_output=True, text=True, timeout=10)
            self.assertEqual(ran.returncode, 0, ran.stderr)
            self.assertEqual(ran.stdout, "0\n1\n1\n1\n1\n2\n2\n1\n2\n")


if __name__ == "__main__":
    unittest.main()
