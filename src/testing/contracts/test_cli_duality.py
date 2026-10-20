from pathlib import Path
import subprocess
import unittest

from src.testing.monad_binary import resolve_monad_binary


ROOT = Path(__file__).resolve().parents[3]
MONAD = resolve_monad_binary()


def read(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


class CliFlagDualityTests(unittest.TestCase):
    def test_cli_eval_short_flag_and_word_command_share_eval_code_storage(self):
        cli_c = read("src/cli.c")
        cli_h = read("src/cli.h")
        main_c = read("src/main.c")

        self.assertIn("CMD_EVAL", cli_h)
        self.assertIn("char *eval_code;", cli_h)
        self.assertIn('strcmp(argv[1], "-e") == 0', cli_c)
        self.assertIn('strcmp(argv[1], "eval") == 0', cli_c)
        self.assertIn("flags.eval_code = argv[2];", cli_c)
        self.assertIn("cmd_eval(flags.eval_code);", main_c)

    def test_cli_option_words_exist_for_the_advertised_flag_forms(self):
        cli_c = read("src/cli.c")
        config_c = read("src/config.c")

        dual_forms = {
            "--emit-ir": "emit-ir",
            "--emit-bc": "emit-bc",
            "--emit-asm": "emit-asm",
            "--emit-obj": "emit-obj",
            "--emit-json": "emit-json",
            "--emit-typst": "emit-typst",
            "--emit-bytecode": "emit-bytecode",
            "--bytecode-verify": "bytecode-verify",
            "--bytecode-disassemble": "bytecode-disassemble",
            "--bytecode-decompile": "bytecode-decompile",
            "--bytecode-sections": "bytecode-sections",
            "--bytecode-trace": "bytecode-trace",
            "--bytecode-baseline-jit": "bytecode-baseline-jit",
            "-jit": "jit",
            "-S": "asm",
            "-c": "obj",
            "-o": "output",
            "-O": "optimize",
            "-v": "verbose",
            "--quiet": "quiet",
            "--trace=": "trace",
            "--test": "test",
            "--allow-implicit-effects": "allow-implicit-effects",
            "-i": "repl",
            "-e": "eval",
        }

        for flag, word in dual_forms.items():
            self.assertIn(flag, cli_c)
            self.assertIn(word, cli_c)
            if flag not in {"-e", "--trace=", "-o"}:
                self.assertIn(flag, config_c)
                self.assertIn(word, config_c)

    def test_cli_common_options_can_prefix_real_subcommands(self):
        cli_c = read("src/cli.c")
        main_c = read("src/main.c")

        self.assertIn("is_dispatch_word", cli_c)
        self.assertIn("monad verbose test file.mon", cli_c)
        self.assertIn("normalized_argv[0] = argv[0];", cli_c)
        self.assertIn('strcmp(argv[1], "test") == 0', cli_c)
        self.assertIn("Unknown test flag", cli_c)
        self.assertIn("is_test_suite_word", cli_c)
        self.assertIn("flags.test_suite", cli_c)
        self.assertIn("python3 -B -m src.testing.suites %s", cli_c)
        self.assertIn("cmd_test(&flags);", main_c)

    def test_usage_menu_lists_flag_word_duality_and_eval_help(self):
        completion_c = read("src/completion.c")

        self.assertIn("eval", completion_c)
        self.assertIn("-e <code>, eval <code>", completion_c)
        self.assertIn("--emit-ir, emit-ir", completion_c)
        self.assertIn("--emit-bytecode, emit-bytecode", completion_c)
        self.assertIn("--bytecode-disassemble, bytecode-disassemble", completion_c)
        self.assertIn("-jit, jit", completion_c)
        self.assertIn("monad jit file.mon", completion_c)
        self.assertIn("monad -jit file.mon", completion_c)
        self.assertIn("monad test [list|runner|core|laws|windows|how-to|file.mon]", completion_c)
        self.assertIn("-S, asm", completion_c)
        self.assertIn("-c, obj", completion_c)
        self.assertIn("-O, optimize", completion_c)
        self.assertIn("--allow-implicit-effects, allow-implicit-effects", completion_c)

    def test_top_level_help_shows_native_emitter_and_compiler_outputs(self):
        result = subprocess.run(
            [str(MONAD), "help"],
            cwd=ROOT,
            text=True,
            encoding="utf-8",
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
        )

        self.assertEqual(result.returncode, 0, result.stdout)
        for feature in (
            "emit-x86-64",
            "header",
            "compiler output",
            "--emit-ir",
            "--emit-bytecode",
        ):
            self.assertIn(feature, result.stdout)

    def test_test_suite_menu_lists_executable_suites(self):
        result = subprocess.run(
            [str(MONAD), "test", "list"],
            cwd=ROOT,
            text=True,
            encoding="utf-8",
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
        )

        self.assertEqual(result.returncode, 0, result.stdout)
        for suite in ("runner", "core", "laws", "bytecode", "windows"):
            self.assertIn(suite, result.stdout)


if __name__ == "__main__":
    unittest.main()
