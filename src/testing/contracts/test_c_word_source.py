"""libclang source import for the checked word benchmark."""
import importlib.util
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import unittest

from src.tooling.backend_compare import C


@unittest.skipUnless(importlib.util.find_spec("clang"), "optional clang bindings")
class CWordSource(unittest.TestCase):
    def test_translate_file(self):
        with tempfile.TemporaryDirectory() as work:
            source = Path(work) / "fib.c"
            source.write_text(C)
            for language, marker in (("monad", "main : Int"), ("c", "int main(void)")):
                run = subprocess.run([sys.executable, "-B", "-m", "src.tooling.c_word_source",
                                      str(source), "--emit", language],
                                     text=True, capture_output=True, timeout=30,
                                     cwd=Path(__file__).resolve().parents[3])
                self.assertEqual(run.returncode, 0, run.stderr)
                self.assertIn(marker, run.stdout)

    @unittest.skipUnless(platform.system() == "Linux" and platform.machine() == "x86_64"
                         and shutil.which("cc"), "requires x86-64 Linux and C")
    def test_generated_sources_execute(self):
        subprocess.run(["./make", "bench", "backends", "--no-build", "--from-c",
                        "--warmup", "0", "--repeat", "1"],
                       cwd=Path(__file__).resolve().parents[3], check=True, timeout=700)

    def test_roundtrip(self):
        from src.tooling.c_word_source import parse, emit
        program = parse(C)
        self.assertEqual(parse(emit(program, "c")), program)
        self.assertIn("fib : Int -> Int", emit(program, "monad"))

    def test_rejects_non_word_semantics(self):
        from src.tooling.c_word_source import parse
        for change in (C.replace("int64_t n", "uint64_t n"),
                       C.replace("return n", "n++; return n"),
                       C.replace("fib(n - 1)", "(int)fib(n - 1)"),
                       C.replace("n < 2", "n / 2"), C.replace("fib(25)", "missing(25)")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                parse(change)

    def test_library_boundary(self):
        from src.tooling.c_word_source import parse, emit
        source = "long twice(long x) { return x * 2; }"
        program = parse(source, library=True)
        generated = emit(program, "c")
        self.assertNotIn("static", generated)
        self.assertEqual(parse(generated, library=True), program)
        with self.assertRaises(ValueError):
            parse(source)
        for invalid in ("", C, "static " + source, source + source.replace("twice", "other")):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                parse(invalid, library=True)

    @unittest.skipUnless(platform.system() == "Linux" and platform.machine() == "x86_64"
                         and shutil.which("cc"), "requires x86-64 Linux and C")
    def test_c_function_through_owned_object(self):
        from src.testing.monad_binary import resolve_monad_binary
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            source = root / "score.c"
            source.write_text("#include <stdint.h>\n"
                              "int64_t score(int64_t x, int64_t y) { return x < y ? y - x : x * 2; }\n")
            translated = subprocess.run(
                [sys.executable, "-B", "-m", "src.tooling.c_word_source", str(source),
                 "--library", "--emit", "monad"], cwd=Path(__file__).resolve().parents[3],
                check=True, capture_output=True, text=True, timeout=30)
            monad = root / "score.mon"
            monad.write_text(translated.stdout)
            obj = root / "score.o"
            subprocess.run([resolve_monad_binary(), "--backend=x86-64", "--emit-obj",
                            monad, "-o", obj], check=True, timeout=600)
            caller = root / "caller.c"
            caller.write_text("#include <stdint.h>\n"
                              "extern int64_t score(int64_t, int64_t), reference(int64_t, int64_t);\n"
                              "int main(void) { int64_t n = INT64_C(1) << 40;\n"
                              "return score(-n, 7) != reference(-n, 7) || "
                              "score(n, 7) != reference(n, 7) || score(-3,-3) != reference(-3,-3); }\n")
            exe = root / "check"
            subprocess.run(["cc", "-Dscore=reference", "-c", source, "-o", root / "ref.o"],
                           check=True, timeout=30)
            subprocess.run(["cc", caller, root / "ref.o", obj, "-o", exe], check=True, timeout=30)
            subprocess.run([exe], check=True, timeout=10)
