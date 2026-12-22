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

- Indexed `data ... :: Set` declarations use their indexed constructor scan.
  The ordinary ADT scan must not consume later equations or overwrite imported
  constructor arities from match arms such as `Right value = ...`.
- Finite-set members have no constructor fields. A following grouped pattern
  is the next function argument, including in `True (Unary Pop)`.
- Nested list patterns use the same recursive guard and binding construction
  at every depth, including constructor fields and empty inner lists.
- An empty pattern on a collection alias stays a collection pattern. Only a
  declared nominal family selects the overloaded indexed `[]` constructor.
- Commas delimit complete arity-known applications inside a list. A singleton
  list containing a function result uses explicit grouping: `[(encode value)]`.
- Checking a `let` body preserves the declared result type in the extended
  context, including collection branches whose element type is unresolved.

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
