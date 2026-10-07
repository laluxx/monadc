import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[3]


def load_core_runner():
    from src.testing import core_runner
    return core_runner


class CoreRunnerDiscoveryTests(unittest.TestCase):
    def test_result_rows_are_numbered_aligned_and_precisely_timed(self):
        runner_mod = load_core_runner()
        result = runner_mod.ModuleResult(
            path=ROOT / "core" / "Data" / "Bool.mon",
            passed=True,
            elapsed_ns=593_060_000,
            output="",
            assertions=25,
        )
        out = io.StringIO()
        with mock.patch.object(runner_mod.UI, "color", False), \
             mock.patch.object(runner_mod.UI, "timestamp_mode", "off"), \
             redirect_stdout(out):
            runner_mod.print_result(result, 1, 60, len("core/Data/Bool.mon"))
        rendered = out.getvalue()
        self.assertIn("✓ 01/60", rendered)
        self.assertIn("593.06ms", rendered)
        self.assertIn("25 assertions", rendered)

    def test_core_run_keeps_link_state_out_of_checkout_root(self):
        runner_mod = load_core_runner()
        if not runner_mod.MONAD.is_file():
            self.skipTest("compiler binary is unavailable")
        with tempfile.TemporaryDirectory() as td:
            work = Path(td)
            core = work / "core"
            core.mkdir()
            module = core / "Probe.mon"
            module.write_text(
                "module Probe []\ntests\n  assert-eq 1 1 \"probe\"\n",
                encoding="utf-8",
            )
            with mock.patch.object(runner_mod, "ROOT", work), \
                 mock.patch.object(runner_mod, "CORE_ROOT", core):
                result = runner_mod.run_module(module)
            self.assertTrue(result.passed, result.output)
            self.assertFalse((work / "Probe_test.mldstate").exists())

    def test_cleanup_preserves_every_preexisting_artifact_candidate(self):
        runner_mod = load_core_runner()
        with tempfile.TemporaryDirectory() as td:
            core = Path(td) / "core"
            module = core / "Math.mon"
            source_directory = core / "Math"
            source_directory.mkdir(parents=True)
            module.write_text("module Math\n", encoding="utf-8")
            sentinel = source_directory / "Angle.mon"
            sentinel.write_text("module Math.Angle\n", encoding="utf-8")

            before = runner_mod.artifact_snapshot(module)
            runner_mod.cleanup_artifacts(module, before)

            self.assertTrue(sentinel.exists())

    def test_discovery_ignores_editor_lock_symlinks(self):
        runner_mod = load_core_runner()
        with tempfile.TemporaryDirectory() as td:
            core = Path(td) / "core"
            core.mkdir()
            real_module = core / "List.mon"
            real_module.write_text("(module List [])\n\ntests\n  assert-eq 1 1 \"sentinel\"\n", encoding="utf-8")
            (core / ".#List.mon").symlink_to("missing-lock-target")

            original_core_root = runner_mod.CORE_ROOT
            runner_mod.CORE_ROOT = core
            try:
                modules = runner_mod.discover_modules()
            finally:
                runner_mod.CORE_ROOT = original_core_root

        self.assertEqual(modules, [real_module])

    def test_materialize_requires_balanced_test_drawers(self):
        runner_mod = load_core_runner()
        with tempfile.TemporaryDirectory() as td:
            module = Path(td) / "Balanced.mon"
            module.write_text(
                "(module Balanced [])\n\n"
                "tests\n"
                "  :registration:\n"
                "  assert-eq 1 1 \"ok\"\n"
                "  :registration:\n",
                encoding="utf-8",
            )

            materialized = runner_mod.materialize_test_source(module)

        self.assertIn('(assert-eq 1 1 "ok")', materialized)

    def test_materialize_accepts_progress_cookie_on_tests_heading(self):
        runner_mod = load_core_runner()
        with tempfile.TemporaryDirectory() as td:
            module = Path(td) / "Cookie.mon"
            module.write_text(
                "(module Cookie [])\n\n"
                "tests [0/0]\n"
                "  assert-eq 1 1 \"one\"\n"
                "  assert-eq 2 2 \"two\"\n",
                encoding="utf-8",
            )

            materialized = runner_mod.materialize_test_source(module)

        self.assertIn('(assert-eq 1 1 "one")', materialized)
        self.assertIn('(assert-eq 2 2 "two")', materialized)

    def test_materialized_tree_runs_only_the_selected_modules_tests(self):
        runner_mod = load_core_runner()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            core = root / "core"
            output = root / "materialized"
            core.mkdir()
            active = core / "Active.mon"
            dependency = core / "Dependency.mon"
            active.write_text(
                "module Active\n\ntests\n  assert-eq 1 1 \"active\"\n",
                encoding="utf-8",
            )
            dependency.write_text(
                "module Dependency\n\ntests\n  assert-eq 2 2 \"dependency\"\n",
                encoding="utf-8",
            )

            original_core_root = runner_mod.CORE_ROOT
            runner_mod.CORE_ROOT = core
            try:
                runner_mod.materialize_core_tree(output, Path("Active.mon"))
            finally:
                runner_mod.CORE_ROOT = original_core_root

            active_text = (output / "Active.mon").read_text(encoding="utf-8")
            dependency_text = (output / "Dependency.mon").read_text(encoding="utf-8")

        self.assertIn('assert-eq 1 1 "active"', active_text)
        self.assertNotIn("tests", dependency_text)
        self.assertNotIn("dependency", dependency_text)

    def test_update_test_cookies_rewrites_existing_heading_counts(self):
        runner_mod = load_core_runner()
        with tempfile.TemporaryDirectory() as td:
            module = Path(td) / "Cookie.mon"
            module.write_text(
                "(module Cookie [])\n\n"
                "tests [0/0]\n"
                "  assert-eq 1 1 \"one\"\n"
                "  assert-eq 2 2 \"two\"\n",
                encoding="utf-8",
            )

            changed = runner_mod.update_test_cookies(module)
            text = module.read_text(encoding="utf-8")

        self.assertTrue(changed)
        self.assertIn("tests [2/2]", text)

    def test_update_test_cookies_leaves_plain_tests_heading_alone(self):
        runner_mod = load_core_runner()
        with tempfile.TemporaryDirectory() as td:
            module = Path(td) / "Plain.mon"
            original = (
                "(module Plain [])\n\n"
                "tests\n"
                "  assert-eq 1 1 \"one\"\n"
            )
            module.write_text(original, encoding="utf-8")

            changed = runner_mod.update_test_cookies(module)
            text = module.read_text(encoding="utf-8")

        self.assertFalse(changed)
        self.assertEqual(text, original)

    def test_materialize_rejects_unclosed_test_drawers(self):
        runner_mod = load_core_runner()
        with tempfile.TemporaryDirectory() as td:
            module = Path(td) / "Unbalanced.mon"
            module.write_text(
                "(module Unbalanced [])\n\n"
                "tests\n"
                "  :registration:\n"
                "  assert-eq 1 1 \"not closed\"\n",
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "unclosed test drawer"):
                runner_mod.materialize_test_source(module)

    def test_active_core_modules_have_balanced_test_drawers(self):
        runner_mod = load_core_runner()
        for module in runner_mod.discover_modules():
            with self.subTest(module=str(module.relative_to(ROOT))):
                runner_mod.materialize_test_source(module)

    def test_active_core_modules_have_assertions(self):
        runner_mod = load_core_runner()
        for module in runner_mod.discover_modules():
            with self.subTest(module=str(module.relative_to(ROOT))):
                self.assertGreater(runner_mod.count_assertions(module), 0)


if __name__ == "__main__":
    unittest.main()
