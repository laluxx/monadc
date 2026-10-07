import importlib.util
import importlib.machinery
import sys
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[3]


def read(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


def load_make_tool():
    loader = importlib.machinery.SourceFileLoader("monadc_make", str(ROOT / "make"))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class WindowsPortabilityTests(unittest.TestCase):
    def test_make_tool_treats_msys2_as_windows_for_executables(self):
        make_tool = load_make_tool()

        with mock.patch.object(make_tool.platform, "system", return_value="MSYS_NT-10.0-22631"):
            self.assertEqual(make_tool.host_os(), "windows")

        with mock.patch.object(make_tool, "host_os", return_value="windows"):
            paths = [str(path) for path in make_tool.possible_binary_paths()]

        self.assertTrue(any(path.endswith("monad.exe") for path in paths))

    def test_python_build_driver_has_windows_specific_target_contract(self):
        make_driver = read("make")

        self.assertIn('if host_os() == "windows"', make_driver)
        self.assertIn('target = bin_dir / ("monad.exe"', make_driver)
        self.assertIn('if host_os() == "windows":', make_driver)
        self.assertIn('path.name != "debugger.c"', make_driver)
        self.assertIn('for directory in ("qtt", "concurrency", "effects", "tooling")', make_driver)
        self.assertIn("ThreadPoolExecutor", make_driver)

    def test_cmake_gives_compiler_a_nontrivial_windows_stack(self):
        cmake = read("CMakeLists.txt")

        self.assertIn("if(WIN32)", cmake)
        self.assertIn('target_link_options(monad PRIVATE "-Wl,--stack,1073741824")', cmake)

    def test_cmake_keeps_runtime_sources_out_of_the_compiler_target(self):
        cmake = read("CMakeLists.txt")

        self.assertIn('file(GLOB MONADC_ROOT_SOURCES CONFIGURE_DEPENDS "${MONADC_SOURCE_DIR}/*.c")', cmake)
        self.assertIn("list(REMOVE_ITEM MONADC_COMPILER_SOURCES ${MONADC_RUNTIME_SOURCES})", cmake)

    def test_prelude_detection_accepts_windows_path_separators(self):
        module_c = read("src/module.c")
        main_c = read("src/main.c")

        self.assertIn("module_path_has_component", module_c)
        self.assertIn("module_path_is_separator", module_c)
        self.assertIn("module_path_has_prefix", module_c)
        self.assertIn('module_path_has_component(ctx->current_file, "prelude")', module_c)
        self.assertIn("module_path_has_prefix(ctx->current_file, env_core)", module_c)
        self.assertIn("bool            compiling", main_c)
        self.assertIn("_existing->compiling", main_c)
        self.assertIn("cm->compiling = false", main_c)
        self.assertIn("registry_path_tail", main_c)
        self.assertIn("registry_path_equal", main_c)
        self.assertNotIn('"%s/%s.mon", src_dir, stem', main_c)

    def test_compiler_link_paths_do_not_hardcode_posix_flags_for_windows(self):
        main_c = read("src/main.c")
        buildsystem_c = read("src/buildsystem.c")
        cli_c = read("src/cli.c")

        self.assertIn("host_exe_suffix", main_c)
        self.assertIn("host_no_pie_flag", main_c)
        self.assertIn("host_exe_suffix", buildsystem_c)
        self.assertIn("host_no_pie_flag", buildsystem_c)
        self.assertIn("host_exe_suffix", cli_c)
        self.assertIn("test_bin_name", cli_c)
        self.assertIn("cmd_run_executable(test_bin_name)", cli_c)

    def test_bulk_file_readers_are_binary_and_use_actual_read_size(self):
        main_c = read("src/main.c")
        cli_c = read("src/cli.c")

        self.assertIn('fopen(path, "rb")', main_c)
        self.assertIn("size_t n = fread(src, 1, sz, f);", main_c)
        self.assertIn("src[n] = '\\0';", main_c)
        self.assertNotIn("fread(src, 1, sz, f); src[sz] = '\\0';", main_c)

        self.assertIn('fopen(path, "rb")', cli_c)
        self.assertIn("size_t n = fread(buf, 1, sz, f);", cli_c)
        self.assertIn("buf[n] = '\\0';", cli_c)
        self.assertNotIn("fread(buf, 1, sz, f); buf[sz] = '\\0';", cli_c)

    def test_wisp_commentary_stripping_accepts_crlf_markers(self):
        wisp_c = read("src/wisp.c")

        self.assertIn("else if (*p == '\\r') break;", wisp_c)
        self.assertIn("bool blank = (trim >= line_end || *trim == '\\r');", wisp_c)
        self.assertIn("p == line_end || *p == '\\r' || *p == ' ' || *p == '\\t'", wisp_c)
        self.assertIn("*p == ' ' || *p == '\\t' || *p == '\\r'", wisp_c)
        self.assertIn("*p != ' ' && *p != '\\t' && *p != '\\r' && *p != ';'", wisp_c)
        self.assertIn("mt[14] == '\\r'", wisp_c)

    def test_core_char_test_labels_are_single_tokens(self):
        char_mon = read("core/prelude/Data/Char.mon")

        self.assertIn(":blanks-line-breaks:", char_mon)
        self.assertNotIn(":Blanks and line breaks:", char_mon)

    def test_test_infrastructure_forces_utf8_on_every_host(self):
        suites = read("src/testing/suites.py")
        runner = read("src/testing/runner.py")

        self.assertIn('env["PYTHONUTF8"] = "1"', suites)
        self.assertIn('encoding="utf-8"', runner)

    def test_posix_only_headers_are_guarded_for_windows_builds(self):
        compat_h = read("src/compat.h")
        cli_c = read("src/cli.c")
        buildsystem_c = read("src/buildsystem.c")
        completion_c = read("src/completion.c")
        config_c = read("src/config.c")
        codegen_c = read("src/codegen.c")
        dep_c = read("src/dep.c")
        infer_c = read("src/infer.c")
        spirv_c = read("src/spirv.c")
        typeclass_c = read("src/typeclass.c")
        runtime_c = read("src/runtime.c")
        lsp_c = read("src/tooling/lsp.c")
        lsp_repl_c = read("src/tooling/lsp_repl.c")
        main_c = read("src/main.c")
        ffi_c = read("src/ffi.c")
        repl_c = read("src/tooling/repl.c")
        format_c = read("src/tooling/format.c")
        lint_c = read("src/tooling/lint.c")
        types_c = read("src/types.c")

        self.assertIn("monad_strndup", compat_h)
        self.assertIn("#define strndup monad_strndup", compat_h)
        self.assertIn("monad_mkdir", compat_h)
        self.assertIn("_mkdir", compat_h)
        self.assertIn("monad_asprintf", compat_h)
        self.assertIn("#define asprintf monad_asprintf", compat_h)
        self.assertIn("#define lstat stat", compat_h)
        self.assertIn('#include "compat.h"', cli_c)
        self.assertIn('#include "compat.h"', format_c)
        self.assertIn("#if !defined(_WIN32)", format_c)
        self.assertIn("#define S_ISLNK(mode) 0", compat_h)
        self.assertIn('#include "compat.h"', lint_c)
        self.assertIn("#if !defined(_WIN32)", cli_c)
        self.assertIn("host_system_success", cli_c)
        self.assertIn("host_mkdir", cli_c)
        self.assertIn("cli_strndup", cli_c)
        self.assertIn("host_self_path", cli_c)
        self.assertIn("GetModuleFileNameA", cli_c)
        self.assertIn("monad debug is not available on this Windows build", cli_c)
        self.assertIn('#include "compat.h"', codegen_c)
        self.assertIn("#if defined(_WIN32)", completion_c)
        self.assertIn("completion_menu_main", completion_c)
        self.assertIn("_mkdir", config_c)
        self.assertIn('#include "compat.h"', dep_c)
        self.assertIn('#include "compat.h"', infer_c)
        self.assertIn('#include "compat.h"', spirv_c)
        self.assertIn('#include "compat.h"', typeclass_c)
        self.assertIn("#undef RT_STRING", runtime_c)
        self.assertIn("#define lstat stat", compat_h)
        self.assertIn("#if defined(_WIN32)", lsp_repl_c)
        self.assertIn("LSP REPL is not available on this Windows build", lsp_repl_c)
        self.assertIn("lsp_gmtime", lsp_c)
        self.assertIn("gmtime_s", lsp_c)
        self.assertIn("gmtime_r", lsp_c)
        self.assertIn("host_realpath", main_c)
        self.assertIn("_fullpath", main_c)
        macro_c = read("src/macro.c")
        reader_syntax_c = read("src/reader_syntax.c")
        self.assertIn("macro_absolute_path", macro_c)
        self.assertIn("reader_syntax_absolute_path", reader_syntax_c)
        self.assertIn("_fullpath", macro_c)
        self.assertIn("_fullpath", reader_syntax_c)
        self.assertIn('#include "compat.h"', reader_syntax_c)
        self.assertIn("ensure_cache_dir", main_c)
        self.assertIn("monad_mkdir", main_c)
        self.assertIn("llvm_config_link_flags", main_c)
        self.assertIn("if (*p == '/' || *p == '\\\\') *p = '_';", main_c)
        self.assertNotIn("`llvm-config --ldflags --libs core`", main_c)
        self.assertNotIn("`llvm-config --ldflags --libs core`", buildsystem_c)
        self.assertNotIn("mkdir -p", main_c)
        self.assertIn("#if !defined(_WIN32)", ffi_c)
        self.assertIn('#include "compat.h"', ffi_c)
        self.assertIn("monad_mkdir", ffi_c)
        self.assertIn("#if !defined(_WIN32)", repl_c)
        self.assertIn('#include "compat.h"', repl_c)
        self.assertIn("#if defined(_WIN32)", repl_c)
        self.assertIn("#define TokenType WindowsTokenType", repl_c)
        self.assertIn("#undef TokenType", repl_c)
        self.assertIn("#define TokenType WindowsTokenType", runtime_c)
        self.assertIn("#undef TokenType", runtime_c)
        self.assertIn("GetTempPathA", repl_c)
        self.assertIn("LoadLibraryA", repl_c)
        self.assertIn("GetProcAddress", repl_c)
        self.assertIn('"%s__mrepl_%ld_%s.dll"', repl_c)
        self.assertIn("repl_llvm_config_command", repl_c)
        self.assertIn('"llvm-config --ldflags --libs core 2>NUL"', repl_c)
        self.assertIn("repl_format_nm_command", repl_c)
        self.assertIn('"nm -D --defined-only \\\"%s\\\" 2>NUL"', repl_c)
        self.assertIn("signal(SIGSEGV, repl_signal_handler)", repl_c)
        self.assertIn("struct sigaction", repl_c)
        self.assertIn('#include "compat.h"', types_c)

    def test_reader_declarations_tokenize_crlf_as_whitespace(self):
        reader_syntax_c = read("src/reader_syntax.c")

        self.assertIn('strtok_r(line, " \\t\\r", &save)', reader_syntax_c)
        self.assertIn('strtok_r(NULL, " \\t\\r", &save)', reader_syntax_c)

    def test_repl_uses_orc_jit_not_mcjit(self):
        repl_c = read("src/tooling/repl.c")
        repl_h = read("src/tooling/repl.h")
        codegen_c = read("src/codegen.c")
        codegen_h = read("src/codegen.h")
        main_c = read("src/main.c")

        self.assertIn("#include <llvm-c/LLJIT.h>", repl_c)
        self.assertIn("#include <llvm-c/Transforms/PassBuilder.h>", repl_c)
        self.assertIn("#include <llvm-c/Transforms/PassBuilder.h>", codegen_c)
        self.assertIn("#include <llvm/Config/llvm-config.h>", repl_c)
        self.assertIn("#include <llvm/Config/llvm-config.h>", codegen_c)
        self.assertIn("LLVMOrcCreateLLJIT", repl_c)
        self.assertIn("LLVMOrcLLJITAddLLVMIRModule", repl_c)
        self.assertIn("LLVMOrcLLJITLookup", repl_c)
        self.assertIn("LLVMOrcCreateLLJIT", codegen_c)
        self.assertIn("#if LLVM_VERSION_MAJOR >= 19", repl_c)
        self.assertIn("#if LLVM_VERSION_MAJOR >= 19", codegen_c)
        self.assertIn("LLVMOrcCreateNewThreadSafeContext()", repl_c)
        self.assertIn("LLVMOrcCreateNewThreadSafeContext()", codegen_c)
        self.assertIn("LLVMOrcLLJITGetDataLayoutStr", repl_c)
        self.assertIn("LLVMSetDataLayout", repl_c)
        self.assertIn("LLVMSetDataLayout", codegen_c)
        self.assertIn("LLVMRunPasses", repl_c)
        self.assertIn("LLVMRunPasses", codegen_c)
        self.assertIn("default<O0>", repl_c)
        self.assertIn("default<O0>", codegen_c)
        self.assertNotIn("LLVMCreateExecutionEngineForModule", repl_c + codegen_c)
        self.assertNotIn("LLVMLinkInMCJIT", repl_c + codegen_c)
        self.assertNotIn("#include <llvm-c/ExecutionEngine.h>", repl_c + repl_h + codegen_c + codegen_h + main_c)

    def test_orc_runtime_symbols_are_registered_without_dlsym(self):
        repl_c = read("src/tooling/repl.c")

        start = repl_c.index("static void rt_sym_table_init")
        end = repl_c.index("#undef ADD", start)
        table_init = repl_c[start:end]

        self.assertIn("(void *)(uintptr_t)&n", table_init)
        self.assertNotIn("dlsym(RTLD_DEFAULT", table_init)
        self.assertIn("ADD(rt_list_empty)", table_init)
        self.assertIn("ADD(rt_list_cons)", table_init)
        self.assertIn("ADD(printf)", table_init)

    def test_all_build_paths_link_orc_jit_components(self):
        make_driver = read("make")
        main_c = read("src/main.c")
        buildsystem_c = read("src/buildsystem.c")

        self.assertIn('[cfg, "--ldflags"]', make_driver)
        self.assertIn('[cfg, "--libs", "core", "orcjit", "native", "passes"]', make_driver)
        self.assertIn('[cfg, "--system-libs"]', make_driver)
        for source in (main_c, buildsystem_c):
            self.assertIn("llvm-config --ldflags", source)
            self.assertIn("llvm-config --libs core orcjit native passes", source)
            self.assertIn("llvm-config --system-libs", source)

    def test_debugger_header_and_cmake_are_windows_safe(self):
        debugger_h = read("src/debugger.h")
        cmake = read("CMakeLists.txt")

        self.assertIn("#ifndef MONAD_DEBUGGER_H", debugger_h)
        self.assertIn("<stdint.h>", debugger_h)
        self.assertNotIn("termios", debugger_h)
        self.assertIn("if(WIN32)", cmake)
        self.assertIn("list(REMOVE_ITEM MONADC_COMPILER_SOURCES", cmake)
        self.assertIn("src/debugger.c", cmake)

    def test_host_test_harnesses_share_windows_binary_resolution(self):
        helper = read("src/testing/monad_binary.py")
        tuple_test = read("src/testing/contracts/test_tuple_commas.py")
        run_core = read("src/testing/core_runner.py")

        self.assertIn("MONAD_BINARY", helper)
        self.assertIn('ROOT / "build" / "bin" / "monad.exe"', helper)
        self.assertIn("resolve_monad_binary", tuple_test)
        self.assertIn("resolve_monad_binary", run_core)


if __name__ == "__main__":
    unittest.main()
