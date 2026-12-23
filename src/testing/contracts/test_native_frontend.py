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
    def assert_program(self, source, expected):
        with tempfile.TemporaryDirectory(prefix="monadc-frontend-") as td:
            path = Path(td) / "Main.mon"
            path.write_text(source)
            for optimization in ("-O0", "-O2"):
                binary = Path(td) / ("program" + optimization)
                built = subprocess.run([str(MONAD), optimization, str(path), "-o", str(binary)],
                                       cwd=ROOT, capture_output=True, text=True, timeout=120)
                self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
                ran = subprocess.run([str(binary)], capture_output=True, text=True, timeout=10)
                self.assertEqual(ran.returncode, 0, ran.stderr)
                self.assertEqual(ran.stdout, expected)

    def test_qualified_generic_payload_retains_nominal_representation(self):
        with tempfile.TemporaryDirectory(prefix="monadc-qualified-payload-") as td:
            work = Path(td)
            source = work / "Main.mon"
            source.write_text('''import Builtin.List
import Builtin.Nat
import Data.Nat
import Data.Maybe
module QualifiedPayload
data Frame :: Set
  FrameValue : List Int → Frame
values : Frame → List Int
values (FrameValue answers) = answers
optional : Frame → Data.Maybe.Maybe Frame
optional frame = Just frame
choose : Frame → Frame
choose source =
  optional source
    | Nothing = FrameValue []
    | Just frame = frame
show (nat-to-int (length (values (choose (FrameValue [42])))))
''')
            for optimization in ("-O0", "-O2"):
                binary = work / ("program" + optimization)
                built = subprocess.run([str(MONAD), optimization, str(source), "-o", str(binary)],
                                       cwd=ROOT, capture_output=True, text=True, timeout=120)
                self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
                ran = subprocess.run([str(binary)], capture_output=True, text=True, timeout=10)
                self.assertEqual(ran.returncode, 0, ran.stderr)
                self.assertEqual(ran.stdout, "1\n")

    def test_collection_append_dispatches_on_a_generic_payload(self):
        with tempfile.TemporaryDirectory(prefix="monadc-payload-append-") as td:
            work = Path(td)
            source = work / "Main.mon"
            source.write_text('''import Builtin.List
import Builtin.Nat
import Data.Nat
import Builtin.String
import Data.Either
module ErasedAppend
data Item :: Set
  First : Item
  Second : Item
  Third : Item
pick : Bool → Either String (List Item)
pick True = Right [First]
pick False = Left "no"
combined : Bool → Either String (List Item)
combined condition =
  pick condition
    | Left err = Left err
    | Right snapshot = Right (snapshot ++ [Second, Third])
count : Either String (List Item) → Nat
count (Left _) = 0
count (Right values) = length values
show (nat-to-int (count (combined True)))
''')
            for optimization in ("-O0", "-O2"):
                binary = work / ("program" + optimization)
                built = subprocess.run([str(MONAD), optimization, str(source), "-o", str(binary)],
                                       cwd=ROOT, capture_output=True, text=True, timeout=120)
                self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
                ran = subprocess.run([str(binary)], capture_output=True, text=True, timeout=10)
                self.assertEqual(ran.returncode, 0, ran.stderr)
                self.assertEqual(ran.stdout, "3\n")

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

    def test_collection_append_flattens_mixed_representations(self):
        """An Array operand must not turn a List operand into one element."""
        with tempfile.TemporaryDirectory(prefix="monadc-mixed-append-") as td:
            work = Path(td)
            source = work / "Main.mon"
            source.write_text('''import Builtin.List
import Builtin.Nat
import Data.Nat
import Builtin.String
module MixedAppend
data Element :: Set
  First : Element
  Second : Nat → Element
  Third : Element
consed : Nat → List Element
consed Z = []
consed (S n) = Second n ∷ consed n
literal : Nat → List Element
literal n = [(Second n)]
rewrite : Nat → Element → List Element
rewrite n First = First ∷ consed n
rewrite _ Third = [Third]
rewrite n (Second _) = consed n ++ [Third]
stream : Nat → List Element → List Element
stream _ [] = []
stream n (element ∷ rest) = rewrite n element ++ stream n rest
weight : List Element → Nat
weight [] = 0
weight (First ∷ rest) = nat-add 100 (weight rest)
weight (Second n ∷ rest) = nat-add (nat-add 10 n) (weight rest)
weight (Third ∷ rest) = nat-add 1000 (weight rest)
show (nat-to-int (weight (consed 3 ++ [Third])))
show (nat-to-int (weight ([Third] ++ consed 3)))
show (nat-to-int (weight (literal 1 ++ consed 3)))
show (nat-to-int (weight (literal 1 ++ literal 2)))
show (nat-to-int (weight ([Third] ++ consed 2 ++ [First])))
show (nat-to-int (weight (stream 2 [First, Third, (Second 1)])))
''')
            for optimization in ("-O0", "-O2"):
                binary = work / ("program" + optimization)
                built = subprocess.run([str(MONAD), optimization, str(source), "-o", str(binary)],
                                       cwd=ROOT, capture_output=True, text=True, timeout=120)
                self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
                ran = subprocess.run([str(binary)], capture_output=True, text=True, timeout=10)
                self.assertEqual(ran.returncode, 0, ran.stderr)
                self.assertEqual(ran.stdout, "1033\n1033\n44\n23\n1121\n2142\n")

    def test_natural_ordering_observes_structure(self):
        """Orderings must not compare Nat pointers as machine integers."""
        self.assert_program('''import Builtin.Nat
import Builtin.List
import Builtin.Bool
import Data.Nat
module G1
b : Bool → Nat
b True = 1
b False = 0
gt : Nat → Nat → Bool
gt x y = x > y
lt : Nat → Nat → Bool
lt x y = x < y
ge : Nat → Nat → Bool
ge x y = x >= y
le : Nat → Nat → Bool
le x y = x <= y
eq : Nat → Nat → Bool
eq x y = x = y
len : List Nat → Nat → Bool
len xs n = length xs > n
g : List Nat → Nat → Nat
g xs n
  | length xs > n -> 1
g xs n = 0
row : Nat → Nat → Nat
row x y = nat-add (b (gt x y)) (nat-add (nat-mul 10 (b (lt x y))) (nat-add (nat-mul 100 (b (ge x y))) (nat-add (nat-mul 1000 (b (le x y))) (nat-mul 10000 (b (eq x y))))))
show (nat-to-int (row 5 3))
show (nat-to-int (row 3 5))
show (nat-to-int (row 5 5))
show (nat-to-int (row 64 (nat-mul 8 8)))
show (nat-to-int (b (len [1, 2, 3] 2)))
show (nat-to-int (b (len [1, 2, 3] 3)))
show (nat-to-int (g [1, 2, 3] 2))
show (nat-to-int (g [1, 2, 3] 3))
lit : Nat → Bool
lit n = n >= 64 and n < 80
show (nat-to-int (b (lit 70)))
show (nat-to-int (b (lit 80)))
show (nat-to-int (b (lit 64)))
show (nat-to-int (b (lit 3)))
''', '101\n1010\n11100\n11100\n1\n0\n1\n0\n1\n0\n1\n0\n')

    def test_natural_literals_take_their_contextual_representation(self):
        """A machine Int box in a [Nat] would silently read as zero."""
        self.assert_program('''import Builtin.Nat
import Builtin.List
import Builtin.String
import Data.Nat
import Data.Either
import Data.Maybe
import Compiler.Support.Bytes
module Lits
data Box :: Set
  Boxed : ByteVector → Nat → Box
total : List Nat → Nat
total [] = 0
total (x ∷ xs) = nat-add x (total xs)
either-total : Either String ByteVector → Nat
either-total (Left _) = 0
either-total (Right xs) = total xs
box-total : Box → Nat
box-total (Boxed xs n) = nat-add n (total xs)
nested : List (List Nat) → Nat
nested [] = 0
nested (x ∷ xs) = nat-add (total x) (nested xs)
two : ByteVector
two = [1, 2]
joined : ByteVector
joined = [10] ++ two ++ [20, 30]
pre : ByteVector → ByteVector
pre rest = 85 ∷ 72 ∷ 137 ∷ 229 ∷ rest
raw : ByteVector → ByteVector
raw rest = [85, 72] ++ rest
one : ByteVector → ByteVector
one rest = [85] ++ rest
wrapped : ByteVector → Either String ByteVector
wrapped rest = Right (85 ∷ 72 ∷ rest)
wrapped2 : ByteVector → Either String ByteVector
wrapped2 rest = Right ([85, 72] ++ rest)
matched : Either String ByteVector → Either String ByteVector
matched e =
  e
    | Left err = Left err
    | Right bytes = Right (bytes ++ [5, 6])
guarded : Nat → ByteVector
guarded n
  | nat-equal? n 1 -> [100, n]
  | otherwise -> [200]
iffy : Bool → ByteVector
iffy b = if b then [7, 7] else [8]
lett : ByteVector → Nat
lett rest =
  let code = [9, 9] ++ rest in
  total code
maybe : Nat → Maybe (List Nat)
maybe n = Just [n, 3]
mt : Maybe (List Nat) → Nat
mt (Just xs) = total xs
mt Nothing = 0
show (nat-to-int (total [1, 2]))
show (nat-to-int (total joined))
show (nat-to-int (total (pre two)))
show (nat-to-int (total (raw two)))
show (nat-to-int (total (one [1, 2])))
show (nat-to-int (either-total (wrapped two)))
show (nat-to-int (either-total (wrapped2 two)))
show (nat-to-int (either-total (matched (Right [1, 1]))))
show (nat-to-int (total (guarded 1)))
show (nat-to-int (total (guarded 2)))
show (nat-to-int (total (iffy True)))
show (nat-to-int (lett two))
show (nat-to-int (box-total (Boxed [1, 2] 3)))
show (nat-to-int (box-total (Boxed ([1] ++ two) 3)))
show (nat-to-int (nested ((1 ∷ [2]) ∷ ([3] ∷ []))))
show (nat-to-int (mt (maybe 4)))
''', '3\n63\n526\n160\n88\n160\n160\n13\n101\n200\n14\n21\n6\n7\n6\n7\n')

    def test_singleton_append_ignores_an_unqualified_text_append(self):
        """A singleton receiver selects list append with String in scope."""
        self.assert_program('''import Builtin.List
import Builtin.Nat
import Data.Nat
import Builtin.String
module M
data Element :: Set
  First : Element
  Second : Nat → Element
  Third : Element
w : List Element → Nat
w [] = 0
w (_ ∷ rest) = nat-add 1 (w rest)
c : Nat → List Element
c Z = []
c (S n) = Second n ∷ c n
v : Nat → List Element → List Element
v n [] = [First]
v n xs = Third ∷ c n
b : Nat → List Element → List Element
b _ [] = []
b n (e ∷ rest) =
  [Second n] ++ v n rest ++
    b (S n) rest
f : List Element → List Element
f xs = First ∷ b (length xs) xs
show (nat-to-int (w (f [First, Third])))
''', '7\n')

    def test_generic_natural_payload_enters_a_concrete_constructor(self):
        with tempfile.TemporaryDirectory(prefix="monadc-generic-nat-field-") as td:
            work = Path(td)
            (work / "Provider.mon").write_text('''import Builtin.Nat
import Builtin.List
import Data.Nat
import Data.Maybe
module Provider [lookup]
lookup : {A : Set} → Nat → List A → Maybe A
lookup _ [] = Nothing
lookup Z (value ∷ rest) = Just value
lookup (S index) (value ∷ rest) = lookup index rest
''')
            source = work / "Main.mon"
            source.write_text('''import Builtin.Nat
import Builtin.List
import Data.Nat
import Data.Maybe
import Provider
module GenericNatField
data Operand :: Set
  Parameter : Nat → Operand
assemble : Maybe Nat → Operand
assemble Nothing = Parameter Z
assemble (Just index) = Parameter index
extract : Operand → Nat
extract (Parameter index) = index
values : List Nat
values = [42, 23]
show (nat-to-int (extract (assemble (lookup Z values))))
show (nat-to-int (extract (assemble (lookup (S Z) values))))
''')
            env = os.environ.copy()
            env["MONAD_MODULE_PATH"] = str(work)
            for optimization in ("-O0", "-O2"):
                binary = work / ("program" + optimization)
                built = subprocess.run([str(MONAD), optimization, str(source), "-o", str(binary)],
                                       cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
                self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
                ran = subprocess.run([str(binary)], capture_output=True, text=True, timeout=10)
                self.assertEqual(ran.returncode, 0, ran.stderr)
                self.assertEqual(ran.stdout, "42\n23\n")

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

    def test_imported_alias_accepts_only_its_nullary_constructor(self):
        with tempfile.TemporaryDirectory(prefix="monadc-nullary-alias-") as td:
            work = Path(td)
            (work / "AliasProvider.mon").write_text('''import Builtin.Maybe
import Data.Maybe
module AliasProvider [accept]
accept : Maybe Int → Int
accept Nothing = 42
accept (Just value) = value
''')
            source = work / "Main.mon"
            binary = work / "program"
            source.write_text('''import Data.Maybe
import AliasProvider
module NullaryAlias
show (accept Nothing)
''')
            env = os.environ.copy()
            env["MONAD_MODULE_PATH"] = str(work)
            built = subprocess.run([str(MONAD), str(source), "-o", str(binary)],
                                   cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            ran = subprocess.run([str(binary)], capture_output=True, text=True, timeout=10)
            self.assertEqual(ran.returncode, 0, ran.stderr)
            self.assertEqual(ran.stdout, "42\n")
            negative_source = work / "Wrong.mon"
            negative_source.write_text('''import Data.Maybe
import AliasProvider
module WrongNullaryAlias
data ForeignValue :: Set
  Foreign : ForeignValue
show (accept Foreign)
''')
            rejected = subprocess.run([str(MONAD), str(negative_source), "-o", str(work / "bad")],
                                      cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
            self.assertNotEqual(rejected.returncode, 0)
            self.assertIn("ForeignValue", rejected.stderr)
            collision_source = work / "Collision.mon"
            collision_source.write_text('''import Data.Maybe
import AliasProvider
module CollidingNullaryAlias
data Maybe :: Set
  Foreign : Maybe
show (accept Foreign)
''')
            collision = subprocess.run([str(MONAD), str(collision_source), "-o", str(work / "collision")],
                                      cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
            self.assertNotEqual(collision.returncode, 0)
            self.assertIn("Data.Maybe.Maybe", collision.stderr)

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
