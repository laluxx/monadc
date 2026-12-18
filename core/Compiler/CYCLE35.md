# Cycle 35 — Functional dependency closure and validation infrastructure

## Abstract

The original Compiler distribution and Cycles 22–34 contain substantial native
backend source, but several historical source modules are absent. In particular,
the ordinary nonescaping closure driver imports two missing first-order proof
modules. This cycle reconstructs those interfaces from their actual callers,
adds executable symbolic observations for lexical closures, explicit code
frames and flat RuntimeHIR, integrates strict-usage observation checks, and
provides a reproducible source-distribution-aware validation runner.

The aim is a smaller, coherent compilation dependency closure, not another IR
or a claim that the complete compiler now builds. Native execution remains
blocked by the unavailable Monad host and external Prelude/Core sources.

## 1. Source references and engineering principles

The immediate specification is the existing Monad source:

* `Analysis/FirstOrder/Scope.mon`: environment ownership and typed positional
  capture/call checks;
* `Proof/FirstOrder/Symbolic.mon`: the existing word algebra, symbolic call
  frames and ordered external observations;
* `Proof/BVLToBVI/Simulation.mon`: a separately interpreted named-code table;
* `Proof/BVIToData/Simulation.mon`: explicit continuation and frame observations;
* `Pass/Closure/RepresentAudit.mon` and `Pass/Closure/Audit.mon`: exact
  original-source-directed structural relations.

Agda's supplied `Compiler/ToTreeless.hs` motivates small, named stage
interfaces and diagnostics attached to their actual responsibilities. Its
`Compiler/Treeless/Erase.hs` and `Unused.hs` continue to motivate retaining
strict evaluation obligations even when private formals disappear.

The [LLVM Testing Infrastructure Guide](https://llvm.org/docs/TestingGuide.html)
distinguishes unit/regression tests from whole-program testing. The runner
similarly separates source inventory, reference models, native type checking
and evaluation. [CompCert's compiler correctness architecture](https://compcert.org/doc/html/compcert.driver.Compiler.html)
and [observable behavior model](https://compcert.org/man/manual001.html)
provide a useful distinction between execution observations and a universally
proved semantic preservation theorem. This cycle implements the former for a
restricted nonrecursive fragment; it does not port CompCert's proof.

## 2. Restored interfaces

`Compiler.Proof.FirstOrder.Call` and `Compiler.Proof.FirstOrder.Simulation`
were missing from the distribution. Their implementations are new, not copies
of inaccessible historical modules. The signatures satisfy the existing
callers in the first-order driver, BVI proposal, translation validator and BVI
simulation. Error and witness datatypes carry the actual checked source and
structured call-site information.

`verify-first-order-calls` first admits the entire original program, including
unused declarations, then traverses main steps in prefix order. Each call
frame names the resolved environment, code, capture telescope, argument
telescope and result binder. A frame's position counts all main steps, not
just calls. The representation is logical: no physical stack or ABI claim
is made. The existing scope checker establishes operand typing; the new
frame collector additionally resolves the declaration, ownership and exact
positional arities. No future environment is available in a prefix.

## 3. Symbolic observations

Let a word expression be an input, literal, primitive expression, or
external result indexed by occurrence. The interpreter state is

    (formal environment, local environment, reverse effect trace, next index)

A capture saves evaluated words at construction. The callee receives
exactly the concatenation of saved captures and call arguments, begins with
an empty local environment, and inherits the ordered effect state. Upon
return the caller's environment is restored, the result is bound, and the
callee's effect state is retained. Nominal local identities can coincide
between frames without sharing storage. A call increments the global
occurrence index even if the same external symbol and arguments were
observed earlier.

The three source interpreters are deliberately separated by syntax:

* `ClosureObservation`: lexical `SClosure`/`SInvoke` with captured values;
* `Simulation`: `DeclareEnvironment`/`InvokeFirstOrder` with explicit label
  validation;
* `flat-symbolic-observation`: exactly one empty-telescope RuntimeHIR block
  ending in return, interpreted without reconstructing closure declarations.

They share the existing symbolic primitive and frame model. That shared
model is a common trust obligation. Structural equality of result trees and
ordered effects is a conservative comparison, not an equivalence decision
procedure for all word expressions. Foreign functions are uninterpreted;
external nontermination and general heap semantics are not modeled. The
argument is conditional on the admitted straight-line fragment and its
primitive/FFI semantics. A general branching or trapping CFG is rejected
by the flat observer rather than incorrectly interpreted as a sequence.

Before comparison, `verify-first-order-simulation` rechecks both source
relations and call frames. Matching symbolic output alone cannot authorize
changed interfaces, invalid unused declarations or a forged layout.

`verify-usage-observations` similarly requires the original restriction
audit before comparing lexical source and restricted target. The opt-in
usage driver now invokes it both during compilation and during readback.
Structural rejection retains the old `UsageAuditRejected` tag. Additional
observation errors use `UsageObservationRejected`.

## 4. Integration and trust boundaries

The first-order driver now has named stage operations: code-table admission,
BVI/Data comparison, flat expansion and final object publication. The public
object-producing operation accepts raw source and first-order syntax. The
legacy `compile-audited-first-order-runtime` interface retains its signature
but replays the original compilation instead of retaining arbitrary supplied
BVI/Data phase ledgers. This fixes an evidence-provenance problem: a valid
flat object could previously be accompanied by unrelated intermediate
witnesses. These witness datatypes remain publicly constructible, so their
constructors are not authorization to consume an object.

The existing symbolic telescope binder now reports complete formal and actual
arity on mismatch rather than the unmatched suffix lengths. Its recursive
worker also fails closed if called directly with an invalid telescope.

## 5. Dependency closure and regression architecture

An inventory of the reconstructed Cycle 34 baseline finds 27 distinct absent
`Compiler.*` modules. Cycle 35 implements two of them, leaving 25. No missing
recursive or bootstrap module is replaced with a stub. Path-level dependency
closure for `Compiler.Driver.UsageRuntime` is now complete (121 module paths
in the current source distribution; external imports remain outstanding).
`Compiler.Driver.KernelOptimized` and `Compiler.Driver.StrengthRuntime` were
already internally closed. The aggregate driver still depends on seven
missing recursive/native modules.

Four old tests imported the aggregate driver merely to exercise an individual
route. Their phase-local assertions now use the actual narrow driver directly.
The original aggregate dispatch checks have been retained in
`Compiler.Test.Integration.Umbrella`, so this is a separation of test scope,
not deletion of coverage. As a result, the closure, first-order, BVI, Data,
kernel and Cycle 34 regression roots no longer depend on absent recursive
routes. The original dispatch checks remain blocked until the umbrella's
closure is restored.

The static inventory recognizes both `module M where` and the existing
export-list form `module M [ ... ]`. It traverses module imports in breadth-first
order and records one shortest path to each missing dependency. It is not a
parser or a checker of imported identifiers, universe levels or termination.
Additional module roots may supply Prelude/Core source; unresolved external
imports are reported separately since a host may provide builtins itself.

## 6. Validation commands

From the directory containing `Compiler/`, after applying Cycles 22–35:

```sh
python3 Compiler/Test/Integration/check.py --json /tmp/monad-validation.json
```

Default mode checks the 24 focused roots and runs reference suites 22–35.
The JSON report retains each root's transitive paths, declaration mismatch
inventory, unresolved external imports and the full process output. Native
checks and native laws are `BLOCKED` without host adapters; default mode's
exit code only means the configured static/reference checks succeeded.

To also require complete aggregate dispatch and whole-tree closure:

```sh
python3 Compiler/Test/Integration/check.py --umbrella --strict-tree
```

This intentionally fails on the supplied partial distribution.

The actual monadc CLI is not present, so the runner does not invent one. On
your host, set the following two environment variables to the **actual**
commands or wrappers appropriate for your build:

* `MONAD_CHECK`: shell-tokenized argv template with `{module}` or `{file}`;
  it must return nonzero on parsing/type-checking failure.
* `MONAD_EVAL`: argv template with `{module}` or `{file}` and `{assertion}`;
  it must evaluate the named Boolean declaration and print exactly `True`
  to stdout on success (diagnostics can go to stderr).

`{root}` is also available in either template. Templates are split before
placeholder substitution and executed without a shell, preserving paths with
spaces. Additional `--source-root` options affect static inventory; the
adapter itself must receive the host's appropriate search-path options.
The runner does not assume that a successful native type-check evaluates a
Boolean assertion. It inventories simple top-level nullary `Bool` signatures
in the selected test modules, including `*-law` and `*-laws` declarations.

```sh
python3 Compiler/Test/Integration/check.py \
  --check-command "$MONAD_CHECK" \
  --eval-command "$MONAD_EVAL" \
  --require-native \
  --json /tmp/monad-native-validation.json
```

Use `--module Compiler.Test.IntegrationCycle35 --no-reference` to focus on
this cycle's native canaries. `--timeout` sets a per-command time limit.
`--require-native` refuses an absent adapter and fails if any selected native
check or assertion is blocked. A false Boolean, nonzero process result,
timeout, missing executable or unexpected stdout is a failure. Reference
regressions are executed with Python environment configuration disabled so
`PYTHONOPTIMIZE` cannot remove assertions. Adapter correctness is itself a
host responsibility: the runner cannot prove a wrapper invokes monadc.

## 7. Results and complexity

Reference execution passed all fourteen suites (Cycles 22–35). Cycle 35
contains 625 exhaustive small fixture combinations, 1,500 seeded randomized
multi-code observations, five adversarial call/trace cases, and seventeen
runner contracts using explicitly synthetic adapters. The new model compares
symbolic explicit-call and alpha-renamed flat execution with the older
independent concrete evaluator and checks the usage restriction's observation.
Unsupported quotient instructions are excluded rather than claimed as newly
native-supported operations. The symbolic model's arithmetic includes
64-bit modular wraparound and trace-dependent external results.

The inventory found 24 focused roots with complete internal module paths and
matching module declarations, and 284 nullary native Boolean assertions.
All are still unexecuted natively; no monadc executable or complete external
source closure was provided. Fifteen new Boolean canaries belong to
`IntegrationCycle35`; four aggregate dispatch laws are separately retained.
The strict-tree and aggregate modes correctly report outstanding blockers.

The new interpreters traverse each executed straight-line instruction once,
excluding linear environment lookup, word arithmetic and symbolic expression
construction. Reused code executes once per invocation; this is not a claim
of linear total cost in static program size. Symbolic trees can grow and
comparison can revisit subexpressions. The current representation is not a
hash-consed DAG. There is no measured native compile-time improvement.

## 8. Next research direction

Cycle 36 should isolate the simultaneous substitution algebra already used
by closure conversion, edge transport and scoped Core processing. The
engineering target is a narrow, typed interface with exact arity, namespace
separation and documented identity/composition laws. Native host diagnostics
from the runner should guide corrections before the next substantial compiler
expansion. Remaining recursive/bootstrap dependencies require their actual
semantic contracts, not speculative placeholders.
