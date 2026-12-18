# Cycle 30 — Scalar evolution over the machine-word ring

## Abstract

The loop tier now exposes additive recurrence certificates and derived affine
sequences on the actual typed, lexical RuntimeHIR. The analysis is conservative:
all transfers within an iteration must establish their claimed affine relations,
and every backedge must return the same translation of a designated header
parameter. The symbolic start remains a preheader-scoped atom. Neither wrapping
arithmetic nor the existence of an additive recurrence establishes a trip count.

This is an analysis slice, not a new transformation. It is the foundation for
Cycle 31's exit-count analysis and Cycle 32's strength reduction. The existing
native object format and the `InvariantRuntimeAccepted` constructor are unchanged.

## 1. Research and source conventions

The supplied Agda source archive is the primary engineering reference. In
particular, `Agda/Termination/Order.hs`, `Semiring.hs`, `CallMatrix.hs`, and
`Agda/Utils/PartialOrd.hs` separate mathematical vocabularies from analysis
algorithms, document constructor meanings, and place laws next to the relevant
operations. The new Monad modules adopt that discipline with record fields,
small construction and observation APIs, explicit failure meanings, and
restrained introductions. There are two blank lines between top-level functions.

LLVM's `SCEVAddRecExpr` provides the loop-scoped add-recurrence model. Its general
polynomial recurrence and no-wrap infrastructure are substantially broader than
this implementation. We retain the activation and header interpretation, while
restricting the first analysis to one distinguished variable and constant word
coefficients. Bachmann, Wang and Zima's chains-of-recurrences algebra motivates
composing a derived expression with a sequence rather than immediately rewriting
source instructions.

References:

- LLVM, [SCEVAddRecExpr](https://llvm.org/docs/doxygen/classllvm_1_1SCEVAddRecExpr.html).
- LLVM, [ScalarEvolution.cpp](https://llvm.org/doxygen/ScalarEvolution_8cpp_source.html).
- O. Bachmann, P. Wang, E. V. Zima, [Chains of Recurrences — a method to expedite
  the evaluation of closed-form functions](https://bohr.wlu.ca/ezima/papers/ISSAC94_p242-bachmann.pdf), ISSAC 1994.
- Agda, supplied `Agda.tar.gz`, the modules listed above.

## 2. Two meanings of an affine expression

Let R = Z/(2^64)Z. A form `(a,b)` denotes the function `x ↦ ax+b` in R,
where x is the seed at the most recent visit to the header. It is *not* yet
an expression in the iteration number. Equality of canonical coefficients is
both necessary and sufficient for equality of affine functions: evaluate at 0
and 1. The ring has zero divisors, so division and monotonicity are not available
as unrestricted algebraic operations.

Addition, subtraction, negation and composition preserve affine forms. A product
of `(a,b)` and `(c,d)` is represented if the quadratic coefficient `ac` vanishes
modulo 2^64; its new coefficients are `(ad+bc,bd)`. This is a sufficient
polynomial criterion, not a complete decision procedure for affine functions
on a finite ring. In particular, a product of two nonconstant forms need not
be rejected if their leading coefficients multiply to zero. No new primitive
semantics is introduced: the analysis uses the existing canonical Word64 model.

If every recurrence edge returns `x + d`, and the preheader supplies s, then
induction gives the additive recurrence `{s,+,d}` at header visit n:

    x(n) = s + n*d   (mod 2^64).

Composition with `f(x)=ax+b` gives the derived sequence:

    f(x(n)) = (a*s+b) + n*(a*d)   (mod 2^64).

The API retains s as a RuntimeAtom and exposes the latter as an initial affine
form and a constant stride. A future materialization pass must evaluate s in the
preheader environment and preserve the original representation. No assertion is
made that a value defined in a conditional block is executed at every iteration;
its equation holds when that definition executes.

## 3. Discovery and independent audit

The solver uses a finite sparse map. It starts with only the signed seed bound
to `(1,0)`. A nonheader parameter may be added only when *all* its incoming
occurrences are internal and agree on the same form. An instruction result can
be added only if the existing Signed64 primitive signature and the supported
affine transfer allow it. An absent form is unknown, not zero and not poison.

A sweep can add information but cannot remove or change an existing row. With
P local binders, at most P strict sweeps can occur, plus a stability check. The
current implementation uses a shared incidence index and deterministic lexical
scans. The list representation and repeated slot lookup are reference-oriented;
there is no claim of LLVM-like asymptotic efficiency or measured speed. In
particular, the existing canonical natural-number word arithmetic may be
expensive at the 64-bit endpoints. A worklist and indexed local map can replace
the producer without changing the audit contract.

The checker does not import Discover or construct its incidence index. It
requires a typed-admitted, graph-audited revision, then checks:

1. Each fact names a unique signed local belonging to the selected loop, and
   both coefficients are canonical. The seed is a header formal, denotes x,
   and all other header formals are unclaimed.
2. Every claimed instruction result follows from its original operands and
   the shared primitive transfer. A foreign call cannot justify a fact.
3. Every actual-to-formal slot on every original nonheader edge agrees with
   the claimed destination form. Both conditional arms are inspected.
4. The unique external entry supplies the claimed initial atom. Every internal
   transfer to the header establishes the same translation of the seed.

### Soundness argument (not a mechanized theorem)

Fix a loop activation and the seed value at a header visit. At that visit the
seed assumption is true by definition. Lexical admission ensures a claimed
instruction's local operands have already been bound in the current block.
For each internal nonheader transfer, the positional checks preserve the
inductive assertions at the destination entry; evaluating the original
instructions preserves them through the block body. Induction on the finite
prefix of execution since the last header visit therefore establishes every
claimed fact whenever its definition is available. This reasoning also applies
to internal cycles: circular obligations alone do not create a base assumption,
because every actual incoming edge from the established prefix is checked.
The backedge check establishes x' = x+d at the next header. The external entry
check establishes x(0)=s, giving the closed form by a second induction.

The checker may accept a strict subset of discoverable facts. Dropping an
unused fact is harmless; dropping a required operand or backedge witness is
not. The certificate is a Boolean-validated statement over an existing
semantic model, not a kernel proof of the statement. The producer and audit
share the affine operator specification, so its correctness remains a common
assumption. The independent Python checker uses explicit polynomial coefficients
and tests concrete execution prefixes as a separate reference model.

## 4. Ownership and lifetime

- `Expression`: affine ring operations, exact canonical equality, views.
- `Recurrence`: iteration semantics and derived sequences.
- `Normalise`: partial homomorphism from the existing typed primitive algebra.
- `Certificate`: sparse facts and loop/header-scoped witness vocabulary.
- `Discover`: producer, including all-predecessor agreement and bounded sweeps.
- `Audit`: independent local proof obligations, directly over source terminals.
- `Snapshot`: typed admission, graph audit, publication and exact revision gate.

Dominance depends only on control shape. Scalar evolution also depends on
instructions and actual arguments. Changing `x+1` to `x+2` leaves the graph
unchanged but invalidates the previous recurrence. `readback-scalars` therefore
requires exact structural source identity before admitting and validating the
snapshot. A public constructor is not an authority; use `capture-scalars` or
`readback-scalars`, not the lower-level relations as untyped entry points.

The modified `Driver.InvariantRuntime` factors its source-only preparation
into `prepare-invariant-runtime`. Both native emission and the new
`analyse-invariant-scalars` use this stage. This avoids duplicating LICM or
compiling an object just to inspect recurrences. The snapshot refers to the
actual final motion target. No ordinary optimizer route is changed.

## 5. Scope and outstanding obligations

This is a univariate additive recurrence analysis, not complete ScalarEvolution.
It supports Signed64 copy, addition, subtraction, negation and the supported
subset of multiplication. Symbolic initial values are supported, but symbolic
strides, mutually dependent seeds, higher-order recurrences, general cyclic
congruence, pointer evolution, signed comparisons, exit counts and no-wrap
proofs are not. A missing preheader or an unsupported seed produces no claim;
irreducible graphs are explicitly rejected. The solver handles multiple latches
if all agree; a single-latch normal form is not required for this analysis.
Nested cycles may prevent discovery of an otherwise valid fact.

A 64-bit word that increases modulo 2^64 need not increase as a signed integer.
Even a nonzero stride does not guarantee a reachable exit. Cycle 31 must model
modular congruence solvability and ordered ranges separately, including exact
placement of the exit test. The analysis does not add no-wrap metadata or change
program behavior in this cycle.

## 6. Validation and use

Apply on top of Cycle 29, from the directory containing `Compiler/`:

    tar -xzf Compiler-cycle30-delta.tar.gz
    python3 Compiler/Test/Reference/optimize_cycle30.py

The native regression module is `Compiler.Test.OptimizeCycle30`; the aggregate
Boolean list is `scalar-cycle30-laws`. Native validation requires the user's
actual Monad bootstrap compiler and complete dependency closure.

Executed reference validation:

- 65,536 exhaustive affine form pairs in Z/(2^4)Z, each checked at every word;
- 2,000 randomized 64-bit recurrence identities;
- 3,000 CFG observation and unsupported-recurrence cases;
- 15 adversarial and sparse-certificate cases;
- all eight earlier reference suites (Cycles 22 through 29).

The CFG oracle observes header values and every available claimed local along
actual interpreted paths. Bounded prefixes do not establish loop termination.
The test counts above are reference-model cases, not native Monad executions.
Fourteen native-source laws are included but unexecuted. Native type checking,
kernel verification, native machine execution and performance benchmarks are
blocked by the missing toolchain and dependency closure. Static inventory:
27 distinct unresolved internal imports in both the baseline and this delta;
no additional missing modules introduced. No deletions are needed.
