<p align="center">
  <img src=".github/assets/hero.svg" width="100%" alt="Monad: a functional systems language with as many parentheses as you like">
</p>

<p align="center">
  <a href="https://github.com/laluxx/monadc/actions/workflows/ci.yml"><img src="https://github.com/laluxx/monadc/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI status"></a>
  <a href="https://github.com/laluxx/monadc/actions/workflows/ci.yml"><img src="https://img.shields.io/github/check-runs/laluxx/monadc/main?nameFilter=Linux%20CMake&label=Linux" alt="Linux build status"></a>
  <a href="https://github.com/laluxx/monadc/actions/workflows/ci.yml"><img src="https://img.shields.io/github/check-runs/laluxx/monadc/main?nameFilter=Windows%20MSYS2%20UCRT64%20CMake&label=Windows" alt="Windows build status"></a>
  <a href="https://github.com/laluxx/monadc/actions/workflows/self-hosted.yml"><img src="https://github.com/laluxx/monadc/actions/workflows/self-hosted.yml/badge.svg?branch=main" alt="Self-hosting status"></a>
  <a href="#how-it-compiles"><img src="https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Flaluxx%2Fmonadc%2Fmain%2Fsrc%2Ftesting%2Fself_hosting.json&amp;query=%24.compiled&amp;suffix=%20of%20138%20modules&amp;label=native%20modules&amp;color=c8402f" alt="Compiler modules that compile natively"></a>
  <a href="https://github.com/laluxx/monadc/releases"><img src="https://img.shields.io/github/v/release/laluxx/monadc?color=28483a" alt="Latest release"></a>
  <a href="https://github.com/laluxx/monadc/commits/main"><img src="https://img.shields.io/github/last-commit/laluxx/monadc?color=28483a" alt="Last commit"></a>
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="#the-language">Language</a> ·
  <a href="#how-it-compiles">Compiler</a> ·
  <a href="#tests">Tests</a> ·
  <a href="documentation/DEVELOPMENT.md">Developer reference</a>
</p>

Monad compiles to native code through LLVM, calls C directly from its headers,
and infers types while letting you state quantities, refinements, and dependent
types where they matter. The compiler is C; the library, and a second x86-64
backend, are written in Monad. It is experimental, and the language still
changes.

## Quick Start

[Releases](https://github.com/laluxx/monadc/releases) carry a Linux x86-64 build
for Ubuntu 26.04. Everywhere else, build from source:

```sh
git clone --recurse-submodules https://github.com/laluxx/monadc
cd monadc
./make deps      # check LLVM, libclang, readline, GMP
./make all       # build build/bin/monad
./make test      # run the language fixtures and host contracts
```

Save this as `shapes.mon`:

```haskell
module Main

data Shape :: Set
  Circle : Int → Shape
  Rect   : Int → Int → Shape

area : Shape → Int
area (Circle r) = 3 * r * r
area (Rect w h) = w * h

total : List Shape → Int
total [] = 0
total (shape ∷ rest) = area shape + total rest

show (total [(Circle 2), (Rect 3 4), (Rect 5 1)])
```

```sh
build/bin/monad shapes.mon -o shapes && ./shapes   # 29
build/bin/monad repl                               # or explore interactively
```

## The Language

- **Two notations, one tree.** S-expressions and indentation-based Wisp parse to
  the same AST. Mix them freely.
- **Types that scale with the problem.** Hindley-Milner inference, algebraic
  data, and type classes first; refinements, quantities, and dependent types
  when you ask for them.
- **C without bindings.** `include <math.h>` and call it. libclang supplies the
  types and calling convention.
- **Close to the machine.** Layouts, fixed-width integers, and inline assembly
  sit beside persistent collections and effects.
- **Tools included.** A REPL with live attach, a language server, a formatter,
  property checking, and test blocks the compiler understands.

[`how_to/`](how_to) has runnable programs: a Scheme, a CHIP-8 emulator, a
lambda calculus, raylib games, a Vulkan triangle.

## How It Compiles

<p align="center">
  <img src=".github/assets/pipeline.svg" width="100%" alt="Two compiler routes: the full language through LLVM, and a word-sized subset through a backend written in Monad">
</p>

The second route is Monad compiling with its own encoder, ELF writer, and static
linker. No assembler or external linker touches the program:

```haskell
module Example where

isEven : Signed64 → Boolean64
isEven n = if n == 0 then true else not (isEven (n - 1))

data Rounding :: Set
  Up : Rounding
  Down : Rounding

double : Signed64 → Rounding → Signed64
double x Down = x * 2
double x Up = let twice = x * 2 in if isEven x then twice + 2 else twice

main : Signed64
main = double 20 Up
```

```sh
build/bin/monad --backend=x86-64 answer.mon -o answer
./answer; echo $?   # 42
```

On Linux x86-64, a top-level line declaring `main : Signed64`
selects the owned driver automatically for ordinary
executable builds and runs. Use `--backend=llvm` to select LLVM explicitly.
A `Boolean64` entry is diagnosed by the owned resolver because the process
entry must return a signed word. Other entry types default to LLVM.
With explicit `--backend=x86-64`, `main : Signed64 -> Signed64` receives
Linux's argument count, including the executable name.
An entry of type `Signed64 -> Pointer64 -> Signed64` also receives the
initial argument vector as a pointer that can be forwarded to other functions.
With `--backend=x86-64`, unshadowed `Int` and `Bool` in function signatures
denote signed machine words and booleans. Declared constructors take
precedence over the built-in `True` and `False` spellings. Pure word functions can
also use typed `define` with indented pattern clauses. Word comparisons
include `<`, `<=`, `>`, `>=`, `==`, and `!=`. Local matches over words, booleans, and
nullary constructors use ordered clauses and require a final catch-all.

A type with one constructor can wrap a single signed word or boolean.
The wrapper keeps its own type and uses one machine word without a tag.
For example, passing a bare integer to `distance` is a type error.

```monad
module Trip where


data Distance = Metres Int


distance : Distance -> Int
distance (Metres n) = n


main : Int
main = distance (Metres 42)
```

The native backend also accepts multi-field arguments and sums with signed
word or boolean fields. Construct them at the call site, bind them with
`let`, or forward an argument unchanged. Each clause can bind fields or ignore them with `_`.

```monad
module Example where


data Reply = Empty | Pair Int Int | Ready Bool


score : Reply -> Int
score Empty = 0
score (Pair x y) = x + y
score (Ready b) = if b then 2 else 1


main : Int
main = score (Pair 20 20) + score (Ready True)
```

The internal calling convention passes a tag followed by one word per
declared field across all alternatives. Unused fields are zero. This uses
the existing argument limit and does not define a C struct ABI. A
non-recursive function can also return one of these aggregates; recursive
aggregate results and nested aggregates remain unsupported.

The first run builds the driver with LLVM and caches it. Cold bootstraps
sharing a cache run one at a time to avoid duplicate builds and memory spikes.
Cache hits compile with an empty `PATH` and can run concurrently.

<p align="center">
  <img src=".github/assets/bootstrap.svg" width="100%" alt="Bootstrap progress: driver, runnable ELF, and toolchain-free recompilation are done; self-hosting is not">
</p>

**It is not self-hosting.** The backend reads all of Monad with a
[reader written in Monad](core/Compiler/Reader), then compiles a small part of it on
Linux x86-64: imports, functions over `Signed64`, `Boolean64`, and enumerations,
recursion, operators, `if`, `let`, and pattern-matching clauses. Its own source
also needs nested data, type parameters, lists, and strings.

Self-hosting is counted, not claimed. CI compiles each of the compiler's own
modules with the native backend and fails if the recorded count is wrong. The
separate **Self-hosted** check stays red until every module compiles and the
rebuilt compiler can build itself again:

<p align="center">
  <img src=".github/assets/self-hosting.svg" width="100%" alt="How many of the compiler's own modules the native backend lexes, parses, resolves, and compiles, and what stops the rest">
</p>

```sh
python3 -m src.testing.self_hosting --detail   # what stops each module
```

### Compare executable backends

Run `./make bench backends --repeat 5 --json build/bench/backends.json`.
Add `--no-build` to measure the current checkout binary. Owned x86-64 and
LLVM compile the same Fibonacci source. C compiles an equivalent program.
The LLVM and C rows use `-O2`. Each sample compiles to a fresh path and
checks the executable's exit status. Process times include startup.
The default warmup excludes the initial driver build. Ratios divide median
compile time by the C median, so lower is faster. This single workload
does not measure whole-language performance. Use
`./make bench backends --compare before.json after.json` to compare saved
medians and image sizes without rebuilding. The command checks the source
texts and configuration and recomputes summaries from the raw samples.

With matching libclang and Python clang bindings, add `--from-c` to parse the
C workload and regenerate both sources before timing. The experimental
importer handles signed 64-bit functions with one return expression,
arithmetic, direct calls and less-than conditionals. It checks the generated
C by parsing it again. It assumes defined signed arithmetic and compares only
the exit byte of `main`. It does not import pointers, structures, mutation
or arbitrary C. To inspect either output for your own file, run
`python3 -m src.tooling.c_word_source input.c --emit monad` or use `--emit c`.

For a single externally linked function such as
`int64_t twice(int64_t x) { return x * 2; }`, include `<stdint.h>` in
`twice.c` and use library mode on Linux x86-64.

```sh
python3 -m src.tooling.c_word_source twice.c --library --emit monad > twice.mon
build/bin/monad --backend=x86-64 --emit-obj twice.mon -o twice.o
cc caller.c twice.o -o caller
```

Declare `extern int64_t twice(int64_t);` in the caller. Library mode requires
one non-static definition with at least one signed 64-bit argument and no
`main`. Use `--library --emit c` to inspect the regenerated C definition.

## Repository Layout

| Path | Contents |
| --- | --- |
| `src/` | The C compiler and runtime |
| `src/qtt/`, `src/effects/`, `src/concurrency/` | Quantities, effects, concurrency |
| `src/embed/` | C embedding API |
| `src/tooling/` | REPL, language server, linter, formatter |
| `src/testing/` | Test runner and host contracts |
| `core/` | The library, in Monad; `core/Compiler/` is the Monad-written backend |
| `tests/` | Language fixtures, `.mon` files only |
| `how_to/` | Runnable examples |
| `documentation/` | Local documentation site and developer reference |
| `build/` | Everything generated |

## Building

`./make` is a Python program, not a Makefile; there is no root Makefile.

```sh
./make help            # every command
./make doctor          # inspect the host and toolchain
./make debug           # also: release, asan, ubsan
./make install local   # install into ./local, no sudo
```

CI uses the equivalent CMake build:

```sh
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Debug
cmake --build build --parallel
ctest --test-dir build --output-on-failure
```

## Editor / clangd Support

`monad lsp` serves diagnostics, hover, definitions, and inferred types for
`.mon` files. For the C sources, each build refreshes
`build/compile_commands.json` for clangd directly from the build plan, without
Bear. Run `./make compdb` to refresh it alone, or set `MAKE_COMPDB=0` to opt
out.

## Tests

```sh
./make test                      # everything
./make test codegen reader       # chosen areas
./make test --name 'pattern'     # by name
./make test --only-failed        # what failed last time
build/bin/monad test list        # what exists
```

Fixtures in `tests/` are `.mon` programs that carry their expected result as
metadata. Behaviour a Monad program cannot observe about itself, such as ABIs,
packaging, and terminals, is checked by contracts in `src/testing/contracts/`.

## Clean-Tree Policy

Generated files live under `build/`. `./make hooks` installs a pre-commit hook
that runs `./make clean --check` and a pre-push hook that runs the full gate.

```sh
./make clean --check   # report generated files, change nothing
./make clean core      # remove generated state under core/ only
```

## Quality Gate

`./make check` runs source hygiene, a build, and the complete test suite, and
fails if any of them does.

## LLM Handoff Archives

`./make tar` packs the working tree and its toolchain into a verified archive;
changes come back as hash-checked three-way patches.

```sh
./make tar                              # full handoff
./make tar --thin                       # without the bundled toolchain
./make core tar                         # clean core/ first
./make patch-create                     # make the returned patch
./make patch-create --allow-delete      # when files were removed on purpose
./make patch path/to/change.mpatch      # apply it
```

## Windows / MSYS2

Use a UCRT64 shell with the toolchain, CMake, Ninja, Python, LLVM, Clang,
readline, and GMP packages, then either build above. Executables take the `.exe`
suffix. The `--backend=x86-64` route is Linux only.

## Learn More

- [Developer reference](documentation/DEVELOPMENT.md): every workflow in full
- `python3 documentation/serve.py --port 8000`: the manual, type search, and
  source browser, served locally
- [Backend architecture](core/Compiler/ARCHITECTURE.md)
