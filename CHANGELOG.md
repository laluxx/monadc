# Changelog

## 0.1.0

The first tagged release. Monad is experimental: the language still changes, and
programs written for this version may need edits for the next one.

**What works**

- The LLVM compiler on Linux x86-64 and Windows (MSYS2 UCRT64), the REPL, the
  language server, and the formatter.
- `--backend=x86-64` on Linux: a second compiler written in Monad, with its own
  encoder, ELF writer, and static linker. It accepts functions over `Signed64`,
  `Boolean64`, and enumerations, with calls, recursion, arithmetic, `if`, `let`,
  and pattern-matching clauses. A function that misses a case is rejected.

**What does not**

- The x86-64 backend is not self-hosting. It has no constructors with fields,
  lists, strings, imports, or output; a program answers through its exit status.
- LLVM builds that backend the first time it is used, which takes about a
  minute.

**Installing the Linux archive** (Ubuntu 26.04, x86-64)

```sh
sudo apt-get install gcc clang lld llvm-dev libclang-dev \
  libreadline-dev libgmp-dev
tar xzf monad-0.1.0-linux-x86_64.tar.gz
./monad-0.1.0-linux-x86_64/bin/monad --version
```
