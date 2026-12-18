# Source layout

`src/` is the home for implementation code and developer infrastructure.

The repository is moving toward this shape:

- `src/compiler/` — compiler implementation and native frontend/backend code.
- `src/emit/` — verified HIR modules, optimization, and native object emission.
- `src/runtime/` — native runtime implementation.
- `src/embed/` — public embedding implementation and host ABI.
- `src/testing/` — test runner, host contracts, fixtures, and property data.
- `src/tooling/` — reusable developer-facing tooling such as terminal UI code.

`core/` remains Monad source: it is the language's shipped core library rather
than host implementation code. `tests/` is intentionally different as well: it
is the authored Monad verification surface and contains only `.mon` files.

The LLM handoff deliberately does not assume that implementation files live only
under `src/`. `./make tar` snapshots the complete authored working tree and bundles
the build dependency closure by default. Reasoning agents return compact verified
`.mpatch` deltas with `./make patch-create`; `./make patch` applies only the verified
base→returned delta to the checkout that created the handoff.
