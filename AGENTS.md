# Repository Guidelines

## Project Overview

MonadC is an experimental functional systems language implemented in C and LLVM. It includes an HM-based compiler, quantitative/dependent-type experiments, a native runtime, C embedding APIs, REPL/LSP tooling, and a large Monad-source verification corpus. Keep host implementation (`src/`), shipped language library (`core/`), authored language tests (`tests/`), and generated files (`build/`) in their separate roles.

## Architecture & Data Flow

The main executable starts in `src/main.c` and dispatches through `src/cli.c`. Source is read and expanded by `src/reader.c` and `src/wisp.c`, then passed through type inference (`src/infer.c`, `src/types.c`) and quantitative/dependent analysis (`src/qtt/`). The LLVM backend (`src/codegen.c`) emits native code against the runtime in `src/runtime.c`; module/dependency and object handling is in `src/module.c`, `src/dep.c`, and related modules. `src/tooling/` contains the REPL, LSP, diagnostics, and source tooling. The embedding API is a separate public boundary under `src/embed/`.

`core/` is Monad source compiled as the shipped library, not host implementation code. `tests/` is the authored `.mon` fixture corpus; Python/C host contracts live under `src/testing/`. Generated binaries, objects, test results, and editor state belong under `build/`.

## Key Directories

- `src/` — compiler, runtime, CLI, module system, and host implementation.
- `src/qtt/`, `src/effects/`, `src/concurrency/` — type/usage, effects, and concurrency analysis/support.
- `src/embed/` — public C embedding implementation and headers.
- `src/tooling/` — REPL/LSP and reusable developer-facing tools.
- `src/testing/` — test runner, contracts, fixtures, and test data.
- `core/` — shipped Monad core and prelude modules.
- `tests/` — Monad-source parser, type, codegen, module, runtime, and core tests.
- `how_to/`, `examples/` — executable examples and demonstrations.
- `context/` — source-grounded design notes, conventions, and project knowledge; consult the relevant topic when changing compiler behavior.

## Development Commands

Use the executable `./make` Python frontend for normal development; it is the project's command dispatcher, not GNU Make, and there is intentionally no root Makefile. Invoke it from the repository root with a command:

```sh
./make help                 # list available commands and global options
./make help test            # show options for one command
./make targets              # print command names for scripting
./make doctor               # inspect host, tools, dependencies, and runtime closure
./make deps                 # inspect required host tools and dependencies
./make all                  # build the default compiler target
./make test                 # run authored .mon tests and host contracts
```

Use `./make help <command>` before less familiar workflows. Global options such as `-j/--jobs` control the frontend; for example, `./make --jobs 4 all`. Command-specific options follow the command, for example `./make test --name '<regex>'` or `./make test codegen collections`. Do not invoke system `make` for root project workflows. The frontend places outputs in `build/bin/`, `build/lib/`, and `build/obj/`; the compiler is `build/bin/monad`.

Common focused workflows include `./make test-core`, `./make test-embedding`, and `./make check`. `./make test --no-contracts` is for iterating on Monad fixtures when host contracts are intentionally out of scope; it is not a replacement for the full test gate. CMake is a supported alternate build path, not the root command frontend.

CMake is also supported (and used in CI):

```sh
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Debug
cmake --build build --parallel
ctest --test-dir build --output-on-failure
```

## Code Conventions & Common Patterns

- Host code is C; CMake requires standard C99 without compiler extensions. Use the surrounding module's conventions and keep public boundaries explicit.
- C functions and file-local helpers use `snake_case`; public/compiler data types conventionally use `PascalCase` (for example, `CodegenContext`). Keep declarations in the corresponding `.h` and implementation in `.c`.
- Respect explicit ownership and lifetime comments. Checkable/structured failure paths and explicit context/state objects are preferred over hidden global state; use neighboring API patterns rather than introducing a new abstraction.
- Monad code supports S-expression and indentation-based Wisp syntax. Follow the local file's dialect. Parenthesized `(if condition then-value else-value)` is an explicit prefix form; keep it parenthesized rather than routing it through Wisp's layout-if sugar. Separate top-level declarations with two blank lines; favor clear names, compact concepts, and ordinary public core combinators over runtime escape hatches.
- Keep edits focused; do not place generated artifacts or test sidecars in source/test directories.

## Important Files

- `README.md` — canonical overview, build entry points, and repository map.
- `make` — canonical Python build/test/development frontend.
- `CMakeLists.txt` — supported CMake configuration and CTest contracts.
- `src/main.c`, `src/cli.c` — executable entry point and command dispatch.
- `src/reader.c`, `src/wisp.c`, `src/infer.c`, `src/qtt/pipeline.c`, `src/codegen.c` — central compiler stages.
- `src/runtime.c`, `src/runtime.h` — native runtime.
- `src/testing/runner.py` — authored Monad fixture discovery and execution.
- `tests/README.org` — fixture metadata, layout, and authoring rules.
- `context/style.org` — Monad-language style guidance.

## Working with `context/`

`context/` is the repository's living, source-grounded knowledge garden—not implementation code or a substitute for checking the current source and tests. Its Org files capture compiler behavior, design decisions, test contracts, known bugs, and subsystem navigation. Records use stable IDs and link claims to source or test evidence; some design material can be exploratory, so check its status and cited evidence before relying on it.

Start at `context/README.org` for the short topic map or `context/context.org` for the full portal. Then open the relevant topic rather than searching the whole garden blindly: `context/navigation.org` routes source files, `context/test-contracts.org` covers test policy, `context/quality.org` covers quality checks, and `context/style.org` covers Monad style. For compiler behavior or tests, read the linked context records and the relevant source/test fixture before editing. When behavior changes, update the relevant context record with the new evidence or a superseding decision; mark uncertain conclusions as inference, and do not leave stale context claiming current behavior. Context maintenance/validation entry points include `./make verify-context` and `./make test-context-lint`; inspect each with `./make help <command>`.

## Runtime/Tooling Preferences

- Build frontend: Python 3 via `./make`; do not substitute GNU Make for root workflows.
- Compiler implementation: C99/CMake toolchain plus LLVM (`llvm-config`), libclang, readline, GMP, and pthreads/Threads. Python is also required for contracts and repository tooling.
- Ninja is used in the documented/CI CMake invocation; CMake itself is 3.24 or newer.
- `./make` generates the compile database used by clangd (`./make compdb`); the canonical file is `build/compile_commands.json`, with a root link for editor discovery.
- To test the installed CLI rather than the checkout build, use `PREFIX="$HOME/.local" ./make install` and check `command -v monad`; an older binary earlier on `PATH` can lack runtime symbols required by current REPL-generated code.

## Testing & QA

Authored language test cases in `tests/` use `.mon` fixtures. The runner recursively discovers fixtures with a leading `:TEST-ID` metadata header; preserve the required test metadata and put unregistered drafts in `tests/inbox/`. A fixture should demonstrate a focused observable behavior. Keep expected compile failures explicit with `TEST-EXPECT: fail:<phase>` and a diagnostic expectation where useful.

Run `./make test` for the main gate; it builds the compiler, executes regression-tier language fixtures, then host-level contracts. Narrow iterations with test menu filters, but run the full gate for broad changes. Use `./make test --no-contracts` only when intentionally excluding host contracts. CMake/CTest contracts run with `ctest --test-dir build --output-on-failure`; CI also exercises the compiler-facing runner. Test artifacts and preserved failures are under `build/test/`, not `tests/`.