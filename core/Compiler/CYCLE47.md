# Cycle 47 — executable mixed typed CFG and Nytrix parallel copies

## Delivered

- 1,829 gross added Monad lines, 2 removed (net +1,827); 12,643 gross
  added across cycles 37–47. Counts include 404 lines of native Monad
  canaries. Python tests and prose are excluded.
- Explicit word, F32/F64, V128 typed basic blocks and terminators:
  return, jump, nonzero i64 branch, trap. Reuse the scalar/packed
  expression and ABI selector instead of forking it again.
- Block parameters represent phi values; incoming edge arguments transfer
  simultaneously. Inspired by the supplied Nytrix
  `backend/lower/machine.c:mach_emit_parallel_copies` and typed edge copies
  in `machine64.c`: eliminate identity moves, schedule destinations that
  cannot destroy a live source, break cycles with dedicated typed
  temporaries. Symbolic readback independently verifies copy origins,
  types and scope; conservative stage-then-commit remains a fallback.
- Bounded private typed cells, initialized once per function invocation;
  explicit load/store and no cross-frame aliasing. Mapped homes conserve
  scalar layout when no V128 is present. Every read/write is type- and
  scope-checked; call-reservation and return types are audited.
- Canonical binary word operations (explicit signedness), comparisons,
  negate/complement, BSWAP32/64, ROR32, full-width SWAR population count.
  The latter needs no POPCNT CPUID assumption; 32-bit operations
  zero-extend to i64. Actual divide faults are retained.
- Real local near-branch encodings, separate synthetic-edge labels,
  checked rel32 patching and readback, overlap checks with external call
  relocations, closed recursive calls, machine-byte/ELF replay.
- Python reference CLI accepts mixed straight-line and CFG functions
  in one module, maintaining the prior straight-line route byte-for-byte.

## Explicit source representation

`Examples/TypedCFG47.json` contains a real loop, vector call/return,
phi transfers, a private i64 cell and reduction. A CFG function has
`name`, `params`, `result`, `cells`, `blocks`. Each block has `params`,
`body`, `term`. References `["p", n]` index function parameters then
the current block parameters; `["v", n]` indexes previous
value-producing steps in this block (stores do not bind values).
Edges have `target` (block index) and `args`; types must match exactly.
Entry has no block parameters. All blocks must be reachable.
Private cells have a fixed represented type. `load` and `store` use a
cell index; there is no general pointer dereference or address escape.
Branch has `cond`, `yes`, `no` edges; jump has `edge`; return has
`arg`; trap produces UD2. Packed admission requires `sse2-packed`.

## Repeatable executable evidence

Run from the Compiler directory:

```sh
python -B Driver/scalar.py Examples/TypedCFG47.json -o /tmp/cfg47 --feature sse2-packed --ui plain --map
/tmp/cfg47; echo "$?"
python -B Test/Reference/optimize_cycle47.py --seed 470559 --rounds 256 --grow --replay --corpus /tmp/cfg47-corpus
python -B Test/Reference/optimize_cycle47.py --rounds 256 --grow --replay --corpus /tmp/cfg47-corpus
python -B Test/Integration/check.py --root .. --umbrella --ui plain
```

Actual standalone AMD64 ELF: 4,494 bytes, entry 0x401010, exit 42.
The prior unoptimized transfer staging emitted 4,622 bytes.
The cycle 45 and 46 ELF examples remain byte-identical.
Scalar-only feature admission rejects the packed example before output.

Two final campaign runs (seeds 470559 and 470815, 256 rounds each):
- 33 fixed word instruction sequences compared byte-for-byte with GNU as
  per run.
- 29,698 numeric word checks, 6,812 mixed loop/phi/cell checks, 32,768
  graph output checks (128 generated CFG layouts), 78 recursion /
  same-target branch checks: 69,356 numerical execution checks total.
- 24 independent C ABI cases, 6 isolated fault/trap tests, 42 malformed
  source/fixup rejections (counts across both campaigns).
- 2,048 symbolic parallel-copy graphs: 30,501 scheduled copy actions
  versus 68,498 unconditional stage/commit actions (55.47% fewer).
- Growth corpus records seeds and test outcomes and advances seeds;
  replay retains regression diagnostics. Next growth seed: 471071.
- 48 new native Monad laws registered. They are source canaries,
  not evaluated runtime evidence because the native host is unavailable.

## Limits and next step

The active typed route uses fixed near branches, not the existing
word-route branch relaxation. Bounded private cells do not establish
general memory/pointer semantics. The legacy word/kernel CFG remains
alongside the new route. This is a real slice, not complete Nytrix parity:
V256/AVX, vector/FPR register allocation, external relocations, full memory,
specialized operations, remaining formats and native host evidence
are outstanding. Cycle 48 targets wider vectors and feature admission.
