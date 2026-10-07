"""The package build command must use the programmatic module build driver."""

from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[3]


def read(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


class BuildsystemWiringContracts(unittest.TestCase):
    def test_package_build_routes_through_module_driver(self):
        cli = read("src/cli.c")
        buildsystem = read("src/buildsystem.c")
        main = read("src/main.c")

        self.assertIn('#include "buildsystem.h"', cli)
        self.assertIn("monad_build_package(", cli)
        self.assertIn("compile_module_to_object(", buildsystem)
        self.assertIn("build_project_with_compiler(", main)
        self.assertNotIn("TODO: wire to the real compiler backend", buildsystem)
        self.assertIn("build_live_archive_path", buildsystem)
        self.assertIn("-lreadline -lclang -rdynamic", buildsystem)

    def test_build_driver_has_an_explicit_compiler_boundary(self):
        header = read("src/buildsystem.h")
        source = read("src/buildsystem.c")

        self.assertIn("BuildCompileModuleFn", header)
        self.assertIn("build_context_set_compiler", header)
        self.assertIn("build_context_set_compiler", source)
        self.assertIn("in_commentary", source)
        self.assertIn("Header discovery is intentionally lexical", source)


if __name__ == "__main__":
    unittest.main()
