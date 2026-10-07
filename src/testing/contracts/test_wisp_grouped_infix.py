import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from src.testing.monad_binary import resolve_monad_binary


ROOT = Path(__file__).resolve().parents[3]
MONAD = resolve_monad_binary()


class WispGroupedInfixTests(unittest.TestCase):
    def compile_source(self, source_text: str):
        tmp = tempfile.TemporaryDirectory(prefix="monadc-wisp-infix-")
        tmpdir = Path(tmp.name)
        source = tmpdir / "Main.mon"
        source.write_text(source_text, encoding="utf-8")
        env = os.environ.copy()
        env["HOME"] = str(tmpdir / "home")
        env["MONAD_CORE"] = str(ROOT / "core")
        result = subprocess.run(
            [str(MONAD), "--trace=ast", str(source)],
            cwd=ROOT,
            env=env,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        tmp.cleanup()
        return result

    def compile_and_run_source(self, source_text: str):
        with tempfile.TemporaryDirectory(prefix="monadc-wisp-run-") as td:
            tmpdir = Path(td)
            source = tmpdir / "Main.mon"
            output = tmpdir / "Main"
            source.write_text(source_text, encoding="utf-8")
            env = os.environ.copy()
            env["HOME"] = str(tmpdir / "home")
            env["MONAD_CORE"] = str(ROOT / "core")
            built = subprocess.run(
                [str(MONAD), str(source), "-o", str(output)], cwd=ROOT,
                env=env, text=True, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, check=False,
            )
            if built.returncode != 0:
                return built, None
            ran = subprocess.run(
                [str(output)], cwd=ROOT, env=env, text=True,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
            )
            return built, ran

    def test_data_declaration_equals_is_not_promoted_to_an_expression(self):
        source_text = """\
module Main

data Maybe a
  = Nothing
  | Just a
"""
        with tempfile.TemporaryDirectory(prefix="monadc-wisp-data-") as tmp:
            tmpdir = Path(tmp)
            source = tmpdir / "Main.mon"
            source.write_text(source_text, encoding="utf-8")
            env = os.environ.copy()
            env["HOME"] = str(tmpdir / "home")
            env["MONAD_CORE"] = str(ROOT / "core")

            result = subprocess.run(
                [str(MONAD), "--trace=ast", str(source)],
                cwd=ROOT,
                env=env,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                check=False,
            )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("(data Maybe Nothing | Just a)", result.stdout)
        self.assertNotIn("(= (data Maybe", result.stdout)

    def test_unguarded_concat_chain_lowers_every_operator(self):
        result = self.compile_source("""\
module Main
define render :: String -> String
  value -> "(" ++ value ++ ")"
""")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('(append "(" (append value ")"))', result.stdout)

    def test_postfix_increment_and_decrement_mutate_through_ord_methods(self):
        source = """\
module Main

i = 4
if True
  i++
if (i = 5) i++
i--
i--
show i
"""
        traced = self.compile_source(source)
        self.assertEqual(traced.returncode, 0, traced.stderr)
        self.assertIn("(set! i (inc i))", traced.stdout)
        self.assertIn("(set! i (dec i))", traced.stdout)

        built, ran = self.compile_and_run_source(source)
        self.assertEqual(built.returncode, 0, built.stderr)
        self.assertIsNotNone(ran)
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertEqual(ran.stdout.strip(), "4")

    def test_double_ampersand_is_the_core_and_alias(self):
        source = """\
module Main

value = True && True
show value
show (and True True)
"""
        built, ran = self.compile_and_run_source(source)
        self.assertEqual(built.returncode, 0, built.stderr)
        self.assertIsNotNone(ran)
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertEqual(ran.stdout.strip().splitlines(), ["True", "True"])

    def test_indented_value_define_accepts_an_indexed_type_application(self):
        result = self.compile_source("""\
import Data.Vec

define xs :: Vec 3 Int
  1 . 2 . 3 . []
""")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_separate_indexed_signature_attaches_to_assignment(self):
        result = self.compile_source("""\
import Data.Vec

xs :: Vec 3 Int
xs = 1 . 2 . 3 . []
""")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_vec_head_unboxes_its_integer_element(self):
        built, ran = self.compile_and_run_source("""\
import Data.Vec

define xs :: Vec 3 Int
  1 . 2 . 3 . []

show xs.head
""")
        self.assertEqual(built.returncode, 0, built.stderr)
        self.assertIsNotNone(ran)
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertEqual(ran.stdout.strip(), "1")

    def test_missing_vec_import_suggests_the_provider_module(self):
        result = self.compile_source("""\
define xs :: Vec 3 Int
  1 . 2 . 3 . []

show xs.head
""")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("import Data.Vec", result.stderr)

    def test_space_string_pattern_body_stays_a_string_literal(self):
        result = self.compile_source('''\
module Main
define cell-char :: Int -> String
  0 -> " "
  _ -> "#"

show (cell-char 0) ++ (cell-char 1)
''')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('(if (= __p_0 0) " " "#")', result.stdout)
        self.assertNotIn('(" ")', result.stdout)

    def test_subject_only_guarded_method_keeps_its_parameters(self):
        result = self.compile_source("""\
module Main
method choose :: Int -> Int -> Int -> Int
  start step end
    | step > 0 -> start
    | step < 0 -> end
  start _ _ -> 0
""")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("(define Main.choose", result.stdout)

    def test_subject_only_guarded_class_default_builds_one_method_body(self):
        result = self.compile_source("""\
module Main
class Choose a where
  choose :: a -> a -> a
  choose left right
    | left > right -> left
    | otherwise -> right

instance Choose Int
""")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("(class Choose a where", result.stdout)

    def test_clause_body_expands_word_boolean_infix(self):
        built, ran = self.compile_and_run_source("""\
module Main
define positive? :: Int -> Bool
  value -> value > 0
define outside? :: Bool -> Bool
  True -> (positive? 0) or (positive? 1)
  False -> False
show (outside? True)
""")
        self.assertEqual(built.returncode, 0, built.stderr)
        self.assertIsNotNone(ran)
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertEqual(ran.stdout.strip(), "True")


if __name__ == "__main__":
    unittest.main()
