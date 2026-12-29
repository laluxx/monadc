"""Public backend comparison must gate timings on executable behavior."""
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import unittest

from src.tooling.backend_compare import measure, summary


class BackendReport(unittest.TestCase):
    def test_saved_reports_require_matching_inputs_and_checked_samples(self):
        from src.tooling.backend_compare import compare_saved
        import copy
        baseline = dict(platform="linux", mode="existing", cc="cc", monad_source="M",
                        c_source="C", expected_exit=17, repeat=2, warmup=1,
                        rows={key: dict(compile_ms=summary([10, 10]),
                                        process_ms=summary([2, 2]), bytes=100)
                              for key in ("x86-64", "LLVM -O2", "C -O2")})
        current = copy.deepcopy(baseline)
        current["rows"]["x86-64"]["compile_ms"] = summary([8, 8])
        self.assertIn("-20.00%", compare_saved(baseline, current))
        current["monad_source"] = "different"
        with self.assertRaises(ValueError):
            compare_saved(baseline, current)
        current["monad_source"] = "M"
        current["rows"]["x86-64"]["compile_ms"]["median"] = 1
        with self.assertRaises(ValueError):
            compare_saved(baseline, current)

    def test_bad_exit_never_counts_as_a_sample(self):
        with self.assertRaises(RuntimeError):
            measure([sys.executable, "-c", "raise SystemExit(1)"], 17, 10)

    def test_percentiles_keep_raw_samples(self):
        self.assertEqual(summary([4, 1, 3, 2]),
                         {"median": 2.5, "p95": 4, "samples": [4, 1, 3, 2]})

    @unittest.skipUnless(sys.platform == "linux" and platform.machine() == "x86_64"
                         and shutil.which("cc"), "requires Linux x86-64 and C")
    def test_public_report(self):
        root = Path(__file__).resolve().parents[3]
        with tempfile.TemporaryDirectory() as work:
            report = Path(work) / "report.json"
            subprocess.run(["./make", "bench", "backends", "--no-build",
                            "--repeat", "1", "--warmup", "0", "--json", report],
                           cwd=root, check=True, timeout=700)
            rows = json.loads(report.read_text())["rows"]
            self.assertEqual(set(rows), {"x86-64", "LLVM -O2", "C -O2"})
            for row in rows.values():
                self.assertGreater(row["bytes"], 0)
                for key in ("compile_ms", "process_ms"):
                    self.assertEqual(len(row[key]["samples"]), 1)
                    self.assertGreater(row[key]["median"], 0)
