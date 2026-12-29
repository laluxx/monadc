# Native frontend regression contracts

Run `./make all`, then
`python3 -m unittest src.testing.contracts.test_native_frontend -v`.
These contracts compile and execute ordinary Monad programs with the checkout
compiler; they do not establish that the source-owned x86-64 backend works.

Default Core object caches belong to the producing compiler's content identity.
Timestamp order alone cannot distinguish binaries from separate worktrees.
An explicit `MONAD_CORE_CACHE` directory remains a caller-owned namespace.
`test_semantic_module_cache` covers older binaries and cache separation.

The contracts preserve these boundaries:

- Imported bodies inline only when their free bindings are supplied by the
  function parameters or reserved forms. Private provider bindings must not
  resolve in the caller's scope at `-O2`.
- Method dispatch uses a function's declared result type. Structural `Coll a`
  uses the canonical List method when no Coll method exists, so a String
  import cannot select text concatenation for list results.
- Reader-generated `rt_coll_wrap`, `rt_coll_empty`, and `rt_coll_drop`
  receivers resolve from the collection they preserve before provisional AST
  annotations. A stale String annotation must not select String append for a
  `List CFGFragment`.

- Indexed `data ... :: Set` declarations use their indexed constructor scan.
  The ordinary ADT scan must not consume later equations or overwrite imported
  constructor arities from match arms such as `Right value = ...`.
- Finite-set members have no constructor fields. A following grouped pattern
  is the next function argument, including in `True (Unary Pop)`.
- Nested list patterns use the same recursive guard and binding construction
  at every depth, including constructor fields and empty inner lists.
- An empty pattern on a collection alias stays a collection pattern. Only a
  declared nominal family selects the overloaded indexed `[]` constructor.
- A qualified imported ADT application accepts its nullary constructor's bare
  layout only when its alias or declaring module establishes the identity.
  A local type with the same basename does not establish that identity.
- Commas delimit complete arity-known applications inside a list. A singleton
  list containing a function result uses explicit grouping: `[(encode value)]`.
- Checking a `let` body preserves the declared result type in the extended
  context, including collection branches whose element type is unresolved.
- The typed-CFG machine audit appends its synthetic `ScalarLeaveFrame` as a
  `List ScalarMachine` (`ScalarLeaveFrame ∷ []`), not a bracket singleton.
  Keep the machine-stream list representation explicit at this boundary.
  `test_source_to_direct_elf_and_toolchain_free_reuse` exercises this audit
  through the public backend command.
- The `ScalarEnterFrame` byte prefix is prepended as `List Nat` with cons.
  Appending a bracket literal to the encoded reserve can dispatch to a
  different collection representation; the independent word replay compares
  these bytes as `ByteVector` values.
- Appending a List and an Array joins their elements. Neither operand may
  become one element of the other: a nested `RT_LIST` box has the same tag as
  a native constructor and is silently misread as that constructor.
- `_++_` is resolved from its receiver, never from whichever import supplied
  the unqualified name last. The same rule types the result of the call.
- Nat literals take their contextual representation in brackets, cons cells,
  appends, constructor fields, and patterns over generic payloads. A machine
  Int box in one of those positions reads as zero.
- `<`, `>`, `<=`, and `>=` on Nat compare structure through `nat-less?`, not
  pointer bits.
- An explicit `(match ... | pattern ->` arm whose body starts on the next line
  must parenthesize a multi-line application; otherwise only its last line is
  returned.

`test_how_to_examples.HowToExampleTests.test_multiline_append_after_call_argument_is_pure`
covers multiline brackets and typed value continuations followed by `++`.
Protected literals remain grouped, and arguments followed by a continuation
operator must not become postfix mutations. The existing aligned increment
contract continues to require standalone `counter ++` to mutate the counter.

Commit and integrate verified milestones during backend development, and push
at milestones instead of accumulating the entire change until the end. Use
the normal repository gates; overriding a failed push gate requires explicit
authorization. Hooks clear repository-local Git environment variables before
launching tools, so tests can create temporary repositories safely.

## Owned executable checks

Run `python3 -B -m unittest src.testing.contracts.test_native_x86_backend src.testing.contracts.test_backend_compare -v`
after `./make all`. The shared Int program must run on both explicit backends.
A word entry must produce the same owned image with no backend flag and an
empty toolchain PATH after bootstrap. The driver converts its byte list to
one string before publication. Compare the resulting bytes when optimizing it.

The executable comparison follows the Nytrix performance tools' practice of
checking behavior before reporting distributions. Use `./make bench backends
--no-build --json build/bench/backends.json` for raw samples. Keep public
driver latency separate from process runtime and from self-rebuild evidence.

## Local memory budget

On the 16 GB development machine, check MemAvailable before starting builds.
Keep at least 2 GiB available for the desktop and other applications. Serialize
cold native driver bootstraps, use `./make --jobs 2 all` for concurrent work,
and monitor child RSS while the push gate runs. Stop only the compiler task
you started if available memory approaches that reserve. Swap does not add
to the RAM budget.
