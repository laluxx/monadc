# Cycle 31 — First-hit arithmetic and certified iteration progress

## Abstract

Cycle 30 establishes an additive recurrence for one header parameter and
certified affine forms of that parameter. This cycle turns that information
into concrete exit-index certificates. A separate finite graph ranking
establishes when such an index is the actual backedge count of a loop
activation. The analysis is deliberately incomplete: it does not infer
termination from arithmetic alone, nor infer signed no-wrap from modular
recurrences. It is an opt-in query of the existing prepared RuntimeHIR;
there is no new IR and no change to native artifact constructors.

## Research and engineering lineage

* LLVM ScalarEvolution, particularly `SolveLinEquationWithOverflow`, the
  exact exit-count interface, and the distinction between backedge-taken
  and trip counts:
  <https://llvm.org/doxygen/ScalarEvolution_8cpp.html>,
  <https://llvm.org/doxygen/ScalarEvolution_8h_source.html>.
* The supplied Agda source, `Agda/Termination/Order.hs`, separates the
  abstract information order from algorithmic use and documents the
  invariants of its constructors. Its `Semiring.hs` and `CallMatrix.hs`
  motivate separating arithmetic laws from control-flow discovery.
* Cycle 30's `Certificate` and `Snapshot` supply the checked affine
  anchor; Cycle 27 supplies the audited loop region. Cycle 22's total
  word policy is reused, not duplicated.

## 1. Residue classes, not arbitrary roots

For a concrete sequence `a+n*d` in Z/(2^w), equality with a target is a
linear congruence `d*n = r (mod m)` where `m=2^w`. The difference of two
certified affine sequences gives another additive recurrence. No integer
monotonicity is assumed.

The producer cancels factors of two while both sides are even. If the
reduced multiplier is even and the right side odd, the corresponding
power of two is an obstruction. For odd `d`, the low bit of the root is
`b = r mod 2`. Substituting `n=2*q+b` gives a problem modulo `m/2`:

    d*q = ((r-d*b) mod m)/2 (mod m/2).

The number of cancellations and odd-root recursion steps together is
at most `w`. This is a bound on recursive bit steps, not on the cost of
natural arithmetic or a measured runtime. The modulus-one case returns
`ResidueClass 0 1`.

The independent audit does not call the solver. It checks either:

* `p | m`, `g=m/p`, `g | d` and `d/g` odd (or `p=1,d=0`), the root
  equation, and `0 <= n < p`; or
* a positive divisor of both `m` and `d` that does not divide `r`.

Since `m` is a power of two, these premises establish the exact period
`p=m/gcd(d,m)` and the least nonnegative representative. A witness such
as `15` for `6*n=10 (mod 16)` is rejected even though it is a root; the
least root is 7 and its period is 8. Periods and iteration counts are Nat,
not words. The full period is 2^64, not zero.

## 2. Signed comparison and finite no-wrap intervals

The signed coordinate of a residue is its unsigned value after adding
2^63 modulo 2^64. This maps signed order onto [0,2^64-1]. The signed
stride is represented by a direction and magnitude, including the
minimum signed word without negating it in the signed domain.

The currently supported ordering predicate is `x < constant`, on either
branch polarity. It need not be the original seed: `x` may be a certified
affine expression. Initial values and the bound must be concrete. A
crossing is proposed by floor or ceiling division in natural arithmetic.
For example, to exit when `x >= bound` on a rising orbit, the candidate
is `ceil((bound-start)/d)` if the initial test misses.

For any claimed index `n`, check that the entire lifted interval remains
in range. Monotonicity reduces this to an endpoint check. The endpoint
calculation first checks `n <= floor(distanceLimit/d)` before multiplying;
for a zero stride the distance is zero. At index zero only a hit is
required. Otherwise, verify a miss at `n-1` and a hit at `n`. Because
this is a single monotone interval, these adjacent observations establish
minimality. They do NOT establish a global no-wrap property. If a wrap
would be necessary, the result is unknown, not a proof of nontermination.
A stationary failing predicate is an exception: it never hits.

The false-equality polarity is simpler: a nonzero initial difference
exits at zero; a zero initial difference and nonzero stride exit at one;
a zero difference and stride never exit.

## 3. From an exit index to an actual count

`header-exit` examines the condition's actual SSA definition in the
header and requires exactly one exiting branch arm. It interprets both
operands through the already certified scalar facts. A symbolic initial
operand, unrecognized comparison, or unknown affine operand is omitted.

An index `n` means that the header's test first matches on visit `n`
(zero-based), conditional on execution reaching that visit and completing
the test. It does not imply that the visit happens. `ConditionalVisits`
retains this weaker fact, including a `Never` fact about the test itself.

For `ExactActivation`, require a `ProgressOrder`: every nonheader vertex
in the audited region occurs once, all its successors are the header or
strictly earlier in the order, all member instructions belong to the
admitted total-word fragment, and the header has exactly one exit arm.
The producer peels vertices through the occurrence index. The independent
checker visits original terminals and checks each branch arm, complete
coverage, uniqueness and the strict rank. This excludes alternate exits,
traps, foreign calls and internal cycles. Every continuing header visit
therefore returns to the header in finitely many steps. With a finite
first hit `n`, there are exactly `n` backedge traversals and `n+1` header
visits for an activation that reaches the header. `ExitNever` with this
ranking implies divergence in that activation, not that the whole
function reaches the loop. No generic count of executions of individual
body blocks is asserted.

The proof argument composes the scalar certificate's recurrence induction,
first-hit minimality, and the finite rank. These are executable checks of
premises, not kernel-checked proofs of the semantics. The shared word
algebra, source predicate extraction and total-instruction policy remain
part of the trusted mathematical specification.

## 4. Architecture and publication

`Congruence` / `CongruenceAudit` separate construction from arithmetic
certification. `Range` supplies ordered lifts and the local first-hit
relation. `Exit` interprets actual source predicates; `TripCount` builds
witnesses and `TripAudit` validates them without the exit solver.
`Progress` / `ProgressAudit` separate graph discovery from rank checking.
`TripSnapshot` checks the scalar anchor using `readback-scalars`, then
checks each sparse trip claim. `readback-trips` accepts a valid supplied
witness without rerunning discovery. `analyse-invariant-trips` shares the
existing reducing, canonicalization, LICM and scalar source-only driver.

The exact source revision is required: unchanged control shape is not
sufficient. Changing a stride or comparison can change the count. Public
constructors and internal relation helpers are not proof of admission;
clients must use the checked capture/readback boundary before querying.

## 5. Scope and cost

The solver is conservative, concrete-initial only, and univariate. It
supports equality of two affine expressions of the same seed, inequality
of their difference, and signed less-than with constant right operand.
It does not solve arbitrary signed wraparound exits, symbolic initial
values, multiple evolving seed relations, post-test exits, general nested
progress or multiple-exit exact counts. No transformations delete loops
or materialize recurrences in this cycle. Unknown counts do not imply
infinite loops. Ranking discovery is list-backed and rescans occurrences;
it is not a linear-time implementation. The existing natural-number word
substrate includes recursive arithmetic that may be expensive for large
values; native performance remains unmeasured.

## 6. Validation and application

Apply this strict delta after Cycle 30, with `Compiler/` as the archive
root. No deletions. Run:

    python3 Compiler/Test/Reference/optimize_cycle31.py
    for c in {22..31}; do
        python3 Compiler/Test/Reference/optimize_cycle$c.py || exit 1
    done

The reference model passed 39,709 cases: 21,845 exhaustive small-ring
congruences; 2,825 full-word congruences; 8,192 exhaustive signed crossings;
1,003 full-word signed cases; 4,096 graph ranking cases; 480 integrated CFG
observations; 256 false-equality orbits; 1,000 derived equality orbits;
and 12 targeted forged witnesses. It compares cancellation against
enumeration and Python gcd/inversion, range checks against direct signed
iteration, and ranking discovery against path-based DFS. The CFG tests
reuse the previous scalar producer, independent audit and reference
interpreter. Cycles 22–30 also passed unchanged. Native-source canaries
are in `Compiler.Test.OptimizeCycle31`, `trip-cycle31-laws` (14 laws).

Native Monad parsing, type checking, kernel verification, machine-code
execution and performance tests are blocked: the supplied archive lacks
the complete Prelude/Core closure and an executable monadc toolchain.
Python tests are reference-model tests, not execution of the Monad
implementation. The next cycle can consume the checked recurrence and
iteration information for strength reduction with a separate profitability
policy, without assuming exact counts for all loops.
