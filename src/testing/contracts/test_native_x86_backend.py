"""Execute the source-owned backend and its mathematical representation boundary."""

import os
from pathlib import Path
import platform
import signal
import shutil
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

    def test_linked_image_replay_rejects_mutations(self):
        """Check the entry, stack flags, padding, instruction bytes and file length."""
        source = '''import Builtin.Nat
import Builtin.Bool
import Builtin.List
import Data.Either
import Compiler.IR.ScalarFP
import Compiler.IR.ScalarFPTypes
import Compiler.IR.TypedCFG
import Compiler.Target.X64.SSE2
import Compiler.Support.Bytes
import Compiler.Driver.TypedCFG
import Compiler.Format.ELF64.StaticLink

module Replay where

program : List TypedCFGFunction
program = [CFGDefinition "main" [] [] [CFGBlock [] [] CFGTrap] ScalarI64]

accepts : ByteVector → Bool
accepts bytes =
  verify-cfg-executable LegacySSE2 "main" program bytes
    | Left _ = False
    | Right _ = True

reject-change : ByteVector → Nat → Nat → Bool
reject-change bytes at byte =
  patch-range at [byte] bytes
    | Left _ = False
    | Right changed = not (accepts changed)

check-image : ByteVector → Bool
check-image bytes =
  accepts bytes and
  reject-change bytes 24 1 and
  reject-change bytes 124 7 and
  reject-change bytes 200 1 and
  reject-change bytes 4101 144 and
  not (accepts (bytes ++ [0]))

check-replay : Bool
check-replay =
  compile-cfg-executable LegacySSE2 "main" program
    | Left _ = False
    | Right image = check-image (static-executable-bytes image)

show check-replay
'''
        for params in ("[]", "[ScalarI64]"):
            with self.subTest(params=params):
                program = source.replace('CFGDefinition "main" []',
                                         f'CFGDefinition "main" {params}')
                if params == "[ScalarI64]":
                    program = program.replace("  reject-change bytes 4101 144 and",
                                              "  reject-change bytes 4096 144 and\n"
                                              "  reject-change bytes 4100 144 and\n"
                                              "  reject-change bytes 4101 144 and")
                self.assert_program_prints(program, 'True\n')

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
show (primShowNat (predecessor (S 8191)))
show (primShowNat (predecessor (S 8192)))
show (primShowNat (nat-sub 1 8191))
show (primShowNat (nat-mul 8191 8191))
show (primShowNat (nat-add 8191 1))
show (nat-less? 8191 big)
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
                "True", "False", "8191", "8192", "0", str(8191**2), "8192", "True"])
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
    def compile_source(self, work, source, name="program", env=None, extra=(), cwd=ROOT, timeout=600):
        path = work / (name + ".mon")
        output = work / name
        path.write_text(source)
        built = subprocess.run([str(MONAD), "--backend=x86-64", str(path),
                                "-o", str(output), *extra], cwd=cwd,
                               env=env, capture_output=True, text=True, timeout=timeout)
        return built, output

    @unittest.skipUnless(shutil.which("cc"), "C link and calling convention probe")
    def test_owned_relocatable_object_callable_from_c(self):
        with tempfile.TemporaryDirectory() as td:
            work = Path(td)
            source = ("module Answer where\nanswer : Int -> Int -> Int\n"
                      "answer x y = x * 2 + y\n")
            built, obj = self.compile_source(work, source, "answer.o", extra=("--emit-obj",))
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            image = obj.read_bytes()
            self.assertEqual(image[:6], b"\x7fELF\x02\x01")
            self.assertEqual(struct.unpack_from("<HH", image, 16), (1, 62))
            self.assertFalse(obj.stat().st_mode & 0o111)
            env = dict(os.environ, PATH=str(work / "absent"))
            built, other = self.compile_source(work, source, "again.o", env=env,
                                               extra=("--emit-obj",))
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            self.assertEqual(other.read_bytes(), image)
            caller = work / "caller.c"
            caller.write_text("#include <stdint.h>\nextern int64_t answer(int64_t, int64_t);\n"
                              "int main(void) { return answer(-3, 5) == -1 && "
                              "answer(INT64_C(1)<<35, 7) == (INT64_C(1)<<36)+7 ? 42 : 1; }\n")
            exe = work / "caller"
            subprocess.run(["cc", caller, obj, "-o", exe], check=True, timeout=30)
            self.assertEqual(subprocess.run([exe], timeout=10).returncode, 42)
            built, _ = self.compile_source(work, source + "extra : Int\nextra = 4\n",
                                           "answer.o", extra=("--emit-obj",))
            self.assertNotEqual(built.returncode, 0)
            self.assertEqual(obj.read_bytes(), image)

    def test_driver_bootstrap_isolates_constructor_layouts(self):
        with tempfile.TemporaryDirectory() as td:
            work = Path(td)
            core = work / "core"
            entry = core / "Compiler/Driver/NativeCli.mon"
            entry.parent.mkdir(parents=True)
            entry.write_text("import Tags\nmodule Probe where\nshow (tag-value Second)\n")
            (work / "make").touch()
            shared = work / "shared"
            shared.mkdir()
            env = dict(os.environ, MONAD_CORE=str(core), MONAD_CORE_CACHE=str(shared))
            for order in ("First : Tag\n  Second : Tag", "Second : Tag\n  First : Tag"):
                (core / "Tags.mon").write_text(
                    f"module Tags where\ndata Tag :: Set\n  {order}\n"
                    "tag-value : Tag -> I64\ntag-value First = (I64 1)\ntag-value Second = (I64 0)\n")
                run, _ = self.compile_source(work, "module Input where\n", env=env)
                self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
                self.assertEqual(run.stdout.strip(), "0")
                self.assertEqual(list(shared.iterdir()), [])
                self.assertEqual(list((work / "build/native").glob("bootstrap-*")), [])

    def test_cold_driver_waits_for_cache_lock(self):
        import fcntl

        with tempfile.TemporaryDirectory() as td:
            work = Path(td)
            core = work / "core"
            entry = core / "Compiler/Driver/NativeCli.mon"
            entry.parent.mkdir(parents=True)
            entry.write_text("module Probe where\nmain : Int\nmain = 0\n")
            (work / "make").touch()
            env = dict(os.environ, MONAD_CORE=str(core))
            cache = work / "build/native"
            cache.mkdir(parents=True)
            source = work / "Input.mon"
            source.write_text("module Input where\n")
            command = [str(MONAD), "--backend=x86-64", str(source),
                       "-o", str(work / "output")]
            with (cache / "bootstrap.lock").open("w") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                with subprocess.Popen(command, cwd=work, env=env,
                                      stdout=subprocess.PIPE,
                                      stderr=subprocess.PIPE) as cold:
                    try:
                        with self.assertRaises(subprocess.TimeoutExpired):
                            cold.wait(timeout=2)
                    finally:
                        fcntl.flock(lock, fcntl.LOCK_UN)
                    stdout, stderr = cold.communicate(timeout=90)
                    self.assertEqual(cold.returncode, 0, stdout + stderr)
                fcntl.flock(lock, fcntl.LOCK_EX)
                warm = subprocess.run(command, cwd=work, env=env, capture_output=True,
                                      timeout=2)
                self.assertEqual(warm.returncode, 0, warm.stdout + warm.stderr)

    def test_driver_cache_tracks_module_paths_and_same_size_edits(self):
        # A tiny driver returns zero so cache tests never bootstrap Core.
        with tempfile.TemporaryDirectory() as td:
            work = Path(td)
            core = work / "core"
            entry = core / "Compiler/Driver/NativeCli.mon"
            entry.parent.mkdir(parents=True)
            entry.write_text("module Probe where\nmain : Int\nmain = 0\n")
            (work / "make").touch()
            env = dict(os.environ, MONAD_CORE=str(core))
            module = core / "A.mon"
            module.write_text("; a\n")

            def check(count):
                run, _ = self.compile_source(work, "module Input where\n", env=env)
                self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
                drivers = [p for p in (work / "build/native").glob("monadc-x86-64-*")
                           if not p.suffix]
                self.assertEqual(len(drivers), count)

            check(1)
            check(1)
            stamp = module.stat()
            module.write_text("; b\n")
            os.utime(module, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
            check(2)
            module.rename(core / "B.mon")
            check(3)

    def test_default_route_ignores_documentation_and_trailing_comments(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "Example.mon"
            output = Path(td) / "example"
            path.write_text(";;; Commentary:\nmain : Signed64\n;;; Code:\n"
                            "module Example where\nshow 41\n")
            subprocess.run([MONAD, path, "-o", output], cwd=ROOT, timeout=600, check=True)
            self.assertEqual(subprocess.check_output([output], timeout=10).strip(), b"41")
            path.write_text("module Example where\nmain : Signed64 ; comment\nmain = 41\n")
            subprocess.run([MONAD, path, "-o", output], cwd=ROOT, timeout=600, check=True)
            self.assertEqual(subprocess.run([output], timeout=10).returncode, 41)

    def test_shared_bool_and_constructor_shadowing(self):
        with tempfile.TemporaryDirectory() as td:
            work = Path(td)
            source = """module Logic where
flip : Bool -> Bool
flip True = False
flip False = True
main : Int
main = if flip False then 42 else 1
"""
            built, output = self.compile_source(work, source)
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            self.assertEqual(subprocess.run([output], timeout=10).returncode, 42)
            # A user-defined Bool retains its constructors and their declared order.
            source = """module Shadow where
data Bool = True | False
value : Bool -> Int
value True = 42
value False = 7
main : Int
main = value True
"""
            built, output = self.compile_source(work, source, "shadow")
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            self.assertEqual(subprocess.run([output], timeout=10).returncode, 42)

    def test_compiler_reader_classifiers_execute_with_owned_backend(self):
        with tempfile.TemporaryDirectory() as td:
            work = Path(td)
            source = """import Compiler.Reader.Kind
module ReaderProbe where
main : Signed64
main = if trivia-kind? Header and opening-kind? Opening and closing-kind? Closing and broken-kind? Broken and not (trivia-kind? Name) then 42 else 1
"""
            built, output = self.compile_source(work, source)
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            self.assertEqual(subprocess.run([output], timeout=10).returncode, 42)

    def test_shared_int_source_and_default_word_entry(self):
        with tempfile.TemporaryDirectory() as td:
            work = Path(td)
            source = ("module Example where\nanswer : Int -> Int\n"
                      "answer x = x * 2 + 2\nmain : Int\nmain = answer 20\n")
            path = work / "Example.mon"
            path.write_text(source)
            for backend in ("llvm", "x86-64"):
                output = work / backend
                subprocess.run([MONAD, "--backend=" + backend, path, "-o", output],
                               cwd=ROOT, timeout=600, check=True)
                self.assertEqual(subprocess.run([output], timeout=10).returncode, 42)
            path.write_text(source.replace("Int", "Signed64"))
            output = work / "default"
            subprocess.run([MONAD, path, "-o", output], cwd=ROOT, check=True,
                           env=dict(os.environ, PATH=str(work / "absent")), timeout=30)
            self.assertEqual(output.read_bytes(), (work / "x86-64").read_bytes())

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

    def test_signed_wrapper_erases_to_the_same_machine_code(self):
        with tempfile.TemporaryDirectory() as td:
            work = Path(td)
            wrapped = """module Wrap where
data Distance = Metres Int
value : Distance -> Int
value (Metres n) = n + 2
main : Int
main = value (Metres 40)
"""
            plain = """module Wrap where
value : Int -> Int
value n = n + 2
main : Int
main = value 40
"""
            images = []
            for name, source in (("plain", plain), ("wrapped", wrapped)):
                built, output = self.compile_source(work, source, name)
                self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
                self.assertEqual(subprocess.run([output], timeout=10).returncode, 42)
                images.append(output.read_bytes())
            self.assertEqual(images[0], images[1])

    def test_single_word_wrappers(self):
        with tempfile.TemporaryDirectory() as td:
            work = Path(td)
            (work / "Units.mon").write_text(
                "module Units [Distance]\ndata Distance = Metres Int\n")
            source = """import Units
module Measure where
data Enabled :: Set
  Flag : Bool -> Enabled
read : Distance -> Enabled -> Int
read (Metres n) (Flag b) = if b then n + 2 else 1
make : Int -> Distance
make n = Metres (n + 1)
main : Int
main = read (make 39) (Flag True)
"""
            for name, program, expected in (
                ("both", source, 42),
                ("false", source.replace("Flag True", "Flag False"), 1),
                ("wide", source.replace("make 39", "make 4294967335")
                 .replace("n + 2", "(if n < 4294967296 then 0 else n + 2)"), 42),
                ("ignored", source.replace("Metres n", "Metres _")
                 .replace("n + 2", "42"), 42),
            ):
                with self.subTest(name=name):
                    built, output = self.compile_source(work, program, name, cwd=work)
                    self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
                    self.assertEqual(subprocess.run([output], timeout=10).returncode, expected)

            for old, new in (("Flag True", "Flag 1"), ("Flag True", "Flag"),
                             ("Flag True", "Flag True False"), ("make 39", "39"),
                             ("make 39", "Flag False"),
                             ("Bool -> Enabled", "Bool -> Distance"),
                             ("Metres n", "Flag n"), ("Metres n", "Metres"),
                             ("Metres n", "Unknown n"), ("Flag b", "Flag n"),
                             ("n + 2", "b + 2"), ("Bool -> Enabled", "Missing -> Enabled"),
                             ("Bool -> Enabled", "Bool -> Int -> Enabled")):
                with self.subTest(old=old, new=new):
                    built, output = self.compile_source(work, source.replace(old, new),
                                                        "invalid", cwd=work)
                    self.assertNotEqual(built.returncode, 0)
                    self.assertFalse(output.exists())

    def test_infix_ordering_and_inequality(self):
        source = """module Compare where
twice : Signed64 -> Signed64
twice x = x * 2
main : Signed64
main = if {condition} then 42 else 1
"""
        cases = {
            "-3 <= -3": 42,
            "4 <= -3": 1,
            "4 >= -3": 42,
            "-3 >= 4": 1,
            "twice 2 > twice (-2)": 42,
            "4 > 4": 1,
            "4 != -3": 42,
            "4 != 4": 1,
            "1 + 3 > 2 and 4 >= 4": 42,
            ("-3 <= -3 and -3 <= 4 and 4 >= 4 and 4 >= -3 "
             "and twice 2 > twice (-2) and 4 != -3"): 42,
        }
        with tempfile.TemporaryDirectory() as td:
            work = Path(td)
            for condition, expected in cases.items():
                with self.subTest(condition=condition):
                    built, output = self.compile_source(
                        work, source.format(condition=condition))
                    self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
                    self.assertEqual(subprocess.run([output], timeout=10).returncode,
                                     expected)

            compound = source[:source.index("main =")] + """main =
  if -3 <= -3 and -3 <= 4 and 4 >= 4 and 4 >= -3 and twice 2 > twice (-2) and 4 != -3
  then if 4 <= -3 or -3 >= 4 or 4 > 4 or 4 != 4 then 1 else 42
  else 2
"""
            built, output = self.compile_source(work, compound, "compound")
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            self.assertEqual(subprocess.run([output], timeout=10).returncode, 42)

            unbound = source.format(condition="twice 2 > #compare-left")
            built, output = self.compile_source(work, unbound, "unbound")
            self.assertNotEqual(built.returncode, 0)
            self.assertFalse(output.exists())

    def test_source_entry_forwards_typed_argument_vector(self):
        source = """module ArgSource where
select : Bool -> Pointer64 -> Pointer64 -> Pointer64
select flag first second = if flag then first else second
status : Pointer64 -> Int -> Int
status argv count = count + 39
main : Signed64 -> Pointer64 -> Signed64
main argc argv = status (select (argc > 1) argv argv) argc
"""
        with tempfile.TemporaryDirectory() as td:
            work = Path(td)
            built, output = self.compile_source(work, source)
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            for args, expected in (([], 40), (["with spaces", ""], 42)):
                self.assertEqual(subprocess.run([output, *args], timeout=10).returncode,
                                 expected)

            across_branch = source.replace(
                "main argc argv = status (select (argc > 1) argv argv) argc",
                "main argc argv =\n"
                "  let chosen = select (argc > 1) argv argv in\n"
                "  if argc > 1 then status chosen argc else status chosen 1")
            built, output = self.compile_source(work, across_branch, "branch", timeout=15)
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            self.assertEqual(subprocess.run([output, "one", "two"], timeout=10).returncode,
                             42)

            arithmetic = source.replace("status (select (argc > 1) argv argv) argc", "argv + 1")
            redeclaration = ("module ArgSource where\ndata Pointer64 = Placeholder\n"
                             "main : Signed64\nmain = 0\n")
            for invalid in (arithmetic, redeclaration):
                built, output = self.compile_source(work, invalid, "invalid")
                self.assertNotEqual(built.returncode, 0)
                self.assertFalse(output.exists())

    def test_typed_cfg_entry_receives_linux_argument_vector(self):
        source = '''import Builtin.Nat
import Builtin.Int
import Builtin.List
import Builtin.String
import Data.Either
import Compiler.IR.Operation
import Compiler.IR.PointerMemory
import Compiler.IR.ScalarFP
import Compiler.IR.ScalarFPTypes
import Compiler.IR.TypedCFG
import Compiler.Target.X64.SSE2
import Compiler.Support.Bytes
import Compiler.Driver.TypedCFG
import Compiler.Format.ELF64.StaticLink
module ArgVector where

index-zero : TypedCFGStep
index-zero = CFGValue (ScalarBits ScalarI64 0)

slot : TypedCFGStep
slot = CFGValue (ScalarPointerOffset PointerScale1 (pos 8) (FPParameter 1) (FPLocal 0))

text-pointer : TypedCFGStep
text-pointer = CFGValue (ScalarPointerLoad ScalarPtr (FPLocal 1))

first-byte : TypedCFGStep
first-byte = CFGValue (ScalarPointerLoadSmall PointerByte PointerZeroExtend (FPLocal 2))

exit-code : TypedCFGStep
exit-code = CFGValue (ScalarWordBinary Add (FPParameter 0) (FPLocal 3))

entry : TypedCFGBlock
entry = CFGBlock [] [index-zero, slot, text-pointer, first-byte, exit-code] (CFGReturn (FPLocal 4))

program : List TypedCFGFunction
program = [CFGDefinition "main" [ScalarI64, ScalarPtr] [] [entry] ScalarI64]

render-bytes : ByteVector → String
render-bytes [] = ""
render-bytes (byte ∷ rest) =
  primStringAppend (primShowNat byte) (primStringAppend " " (render-bytes rest))

build-image : String
build-image =
  compile-cfg-executable LegacySSE2 "main" program
    | Left _ = "build rejected"
    | Right image =
        verify-cfg-executable LegacySSE2 "main" program (static-executable-bytes image)
          | Left _ = "replay rejected"
          | Right _ = render-bytes (static-executable-bytes image)

show build-image
'''
        with tempfile.TemporaryDirectory() as td:
            work = Path(td)
            path = work / "ArgVector.mon"
            emitter = work / "emitter"
            path.write_text(source)
            built = subprocess.run([MONAD, "--backend=llvm", path, "-o", emitter],
                                   cwd=ROOT, capture_output=True, text=True, timeout=120)
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            encoded = subprocess.check_output([emitter], text=True, timeout=30)
            self.assertRegex(encoded, r"^127 69 76 70 ")
            output = work / "argv"
            output.write_bytes(bytes(map(int, encoded.split())))
            output.chmod(0o755)
            for args, expected in ((["( with spaces"], 42), (["( x", ""], 43)):
                self.assertEqual(subprocess.run([output, *args], timeout=10).returncode,
                                 expected)

    def test_word_entry_receives_linux_argument_count(self):
        source = """module Arguments where
main : Signed64 -> Signed64
main argc = argc + 39
"""
        with tempfile.TemporaryDirectory() as td:
            work = Path(td)
            built, output = self.compile_source(work, source)
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            for args, expected in (([], 40), (["one argument", ""], 42)):
                self.assertEqual(subprocess.run([output, *args], timeout=10).returncode,
                                 expected)
            invalid = source.replace("Signed64 ->", "Signed64 -> Signed64 ->").replace(
                "main argc =", "main argc other =")
            built, output = self.compile_source(work, invalid, "invalid")
            self.assertNotEqual(built.returncode, 0)
            self.assertFalse(output.exists())

    def test_local_word_match(self):
        source = """module LocalMatch where
data Mode = Cold | Warm
score : Int -> Int
score n =
  n + 1
    | -1 = 7
    | 3 = 9
    | other = other * 2
pick : Mode -> Int
pick mode =
  mode
    | Warm = 9
    | _ = 1
main : Int
main =
  true
    | false = 0
    | _ = score (-2) + score 2 + score 4 + pick Warm + pick Cold + 6
"""
        with tempfile.TemporaryDirectory() as td:
            work = Path(td)
            built, output = self.compile_source(work, source)
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            self.assertEqual(subprocess.run([output], timeout=10).returncode, 42)

            faulting = source.replace("  n + 1", "  div(n, 0)")
            built, output = self.compile_source(work, faulting, "faulting")
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            self.assertEqual(subprocess.run([output], timeout=10).returncode,
                             -signal.SIGFPE)

            for invalid in (
                source.replace("    | _ = 1\n", ""),
                source.replace("    | -1 = 7", "    | false = 7"),
                source.replace("    | -1 = 7", "    | _ = 7"),
            ):
                built, output = self.compile_source(work, invalid, "invalid")
                self.assertNotEqual(built.returncode, 0)
                self.assertFalse(output.exists())

    def test_typed_pure_define_clauses(self):
        source = """module Example where
define answer :: Signed64 -> Signed64 -> Signed64
  0 y -> y
  x y -> x * 2 + y
main : Signed64
main = answer 20 1 + answer 0 1
"""
        with tempfile.TemporaryDirectory() as td:
            work = Path(td)
            built, output = self.compile_source(work, source)
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            self.assertEqual(subprocess.run([output], timeout=10).returncode, 42)
            equations = source.replace("define answer ::", "answer :").replace(
                "  0 y -> y", "answer 0 y = y").replace(
                "  x y -> x * 2 + y", "answer x y = x * 2 + y")
            built, equivalent = self.compile_source(work, equations, "equations")
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            self.assertEqual(output.read_bytes(), equivalent.read_bytes())

    def test_internal_aggregate_returns(self):
        source = """module Produce where
data Reply = Empty | Pair Int Int | Ready Bool
make : Int -> Reply
make n = if n < 0 then Empty else Pair n (n + 2)
again : Int -> Reply
again x = make x
identity : Reply -> Reply
identity item = item
score : Reply -> Int
score Empty = 0
score (Pair a b) = a + b
score (Ready flag) = if flag then 42 else 0
main : Int
main = """
        with tempfile.TemporaryDirectory() as td:
            work = Path(td)
            for i, (body, expected) in enumerate((
                ("score (make 20)", 42),
                ("score (make (-1))", 0),
                ("score (again 20)", 42),
                ("score (identity (Pair 20 22))", 42),
                ("score (identity (Ready True))", 42),
                ("let r = make 10 in score r + score r", 44),
                ("let n = 2 in let r = make 19 in score r + n", 42),
                ("let unused = make (div(1, 0)) in 0", -signal.SIGFPE),
            )):
                with self.subTest(body=body):
                    built, output = self.compile_source(work, source + body + "\n", f"result{i}")
                    self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
                    self.assertEqual(subprocess.run([output], timeout=10).returncode, expected)

            for old, new in (("Pair n (n + 2)", "Pair n True"),
                             ("Pair n (n + 2)", "Pair n"),
                             ("Pair n (n + 2)", "42"),
                             ("again x = make x", "again x = again x"),
                             ("main = 0", "main = make 42"),
                             ("main = 0", "main = score (make True)")):
                with self.subTest(invalid=new):
                    built, output = self.compile_source(work, (source + "0\n").replace(old, new),
                                                        "invalid")
                    self.assertNotEqual(built.returncode, 0)
                    self.assertFalse(output.exists())

    def test_native_product_forwarding(self):
        source = """module Point where
data Point = Position Int Int
total : Point -> Point -> Int
total (Position a b) (Position c d) = a + b + c - d
pass : Point -> Point -> Int
pass first second = total second first
main : Int
main = pass (Position 2 1) (Position 3 38)
"""
        with tempfile.TemporaryDirectory() as td:
            built, output = self.compile_source(Path(td), source)
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            self.assertEqual(subprocess.run([output], timeout=10).returncode, 42)

    def test_native_aggregate_arguments(self):
        with tempfile.TemporaryDirectory() as td:
            work = Path(td)
            source = """module Agg where
data Reply = Empty | Pair Int Int | Ready Bool
score : Reply -> Int
score Empty = 0
score (Pair x y) = x + y
score (Ready b) = if b then 2 else 1
forward : Reply -> Int
forward r = score r
main : Int
main = forward (Pair 20 20) + score (Ready True) + score Empty
"""
            family = """data Reply :: Set
  Empty : Reply
  Pair : Int -> Int -> Reply
  Ready : Bool -> Reply"""
            program = source.replace("data Reply = Empty | Pair Int Int | Ready Bool", family)
            (work / "Replies.mon").write_text("module Replies [Reply]\n" + family + "\n")
            imported = source.replace("module Agg where\ndata Reply = Empty | Pair Int Int | Ready Bool",
                                      "import Replies\nmodule Agg where")
            prefix = source.split("main =")[0] + "main = "
            for name, text, expected in (
                ("let", prefix + "let answer = Pair 1 20 in score answer + forward answer\n", 42),
                ("boolean", prefix + "let a = Ready True in score a\n", 2),
                ("alias", prefix + "let a = Pair 20 22 in let b = a in score b\n", 42),
                ("empty", prefix + "let a = Empty in score a\n", 0),
                ("strict", prefix + "let unused = Pair 1 (div(1, 0)) in 0\n", -signal.SIGFPE),
                ("branch", prefix + "let a = Pair 1 41 in if true then score a else 0\n", 42),
                ("sum", source, 42), ("family", program, 42), ("imported", imported, 42),
                ("conditional", source.replace("Pair 20 20", "Pair 20 (if false then 4 else 20)"), 42),
                ("wide", source.replace("Pair 20 20", "Pair 4294967336 1")
                 .replace("x + y", "if x < 4294967296 then 0 else x + y"), 43),
                ("ignored", source.replace("Pair x y", "Pair x _").replace("x + y", "x"), 22),
                ("false", source.replace("Ready True", "Ready False"), 41),
            ):
                with self.subTest(name=name):
                    built, output = self.compile_source(work, text, name, cwd=work)
                    self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
                    self.assertEqual(subprocess.run([output], timeout=10).returncode, expected)

            for old, new in (("Pair 20 20", "Pair 20"), ("Pair 20 20", "Pair True 20"),
                             ("Ready True", "Ready 1"), ("Pair x y", "Pair x x"),
                             ("Pair x y", "Pair x"), ("Pair x y", "Pair x y z"),
                             ("score Empty = 0\n", ""), ("score Empty = 0", "score _ = 0"),
                             ("score Empty", "score Pair"), ("score r", "score r 0 0 False"),
                             ("Pair Int Int", "Pair Int Missing"),
                             ("score : Reply -> Int", "score : Reply -> Reply"),
                             ("x + y", "let unused = Pair in x + y"),
                             ("x + y", "let unused = Pair True 2 in x + y"),
                             ("x + y", "let unused = Pair 1 in x + y")):
                with self.subTest(old=old, new=new):
                    built, output = self.compile_source(work, source.replace(old, new),
                                                        "invalid", cwd=work)
                    self.assertNotEqual(built.returncode, 0)
                    self.assertFalse(output.exists())

    def test_sum_notation_and_payload_rejection(self):
        with tempfile.TemporaryDirectory() as td:
            work = Path(td)
            source = ("module Sum where\ndata Direction = Up | Down\n"
                      "value : Direction -> Signed64\nvalue Up = 42\nvalue Down = 7\n"
                      "main : Signed64\nmain = value Up\n")
            built, output = self.compile_source(work, source)
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            self.assertEqual(subprocess.run([output], timeout=10).returncode, 42)
            for invalid in ("Up | Down Signed64", "Up | Up", "Up | 7"):
                built, output = self.compile_source(work, source.replace("Up | Down", invalid),
                                                    "invalid")
                self.assertNotEqual(built.returncode, 0)
                self.assertFalse(output.exists())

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
            "badField": ("data Box :: Set\n  Boxed : Signed64 -> Missing -> Box\n", "1", "Missing"),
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
            "append": (program("xs ++ ys"), "surface:"),
            "braces": (program("1 {- note -}"), "column 10: expected expression"),
            "digitWord": (program("64-bit"), "nothing is named '64-bit'"),
            "digitName": (program("1", "9lives : Signed64\n9lives = 1\n"), "9lives"),
            "badHexadecimal": (program("0xfg"), "nothing is named '0xfg'"),
            "hugeHexadecimal": (program("0x8000000000000000"), "does not fit"),
            "openBracket": (program("(1"), "line 3, column 8: expected a partner"),
            "wrongBracket": (program("(1]"), "line 3, column 10: expected a partner"),
            "strayBracket": (program("1)"), "line 3, column 9: expected a partner"),
            "bracket": (program("[1]"), "expected expression"),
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
