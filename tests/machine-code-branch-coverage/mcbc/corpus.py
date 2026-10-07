"""Layer A step 2: run a corpus of authored tests through the instrumented
compiler via the standard test runner, accumulating .gcda counters.

Every process the runner spawns from MONAD_BINARY is instrumented, so
parse/typecheck/codegen/link work all leave arc counts behind. The
runner's own pass/fail verdict is reported but does not gate coverage
collection (coverage measurement and correctness measurement are
separate concerns); pass --strict-corpus to gate on it anyway.
"""
from __future__ import annotations

import sys
from pathlib import Path

from .util import ROOT, log, run

SMOKE_PROFILE = (
    # ~40 curated, verified-existing fixtures spanning arithmetic, control
    # flow, lambdas/closures, strings, collections, inline asm, reader
    # errors, wisp, reader-syntax, core libs, laws, typeclasses and
    # modules -- one deterministic pass over every compiler subsystem
    # without paying for the full regression tier.
    r"^(codegen.arithmetic-add|codegen.arithmetic-mixed|codegen.if-else"
    r"|codegen.if-branch|codegen.lambda-typed|codegen.lambda-call"
    r"|codegen.closure.rest-tail|codegen.string-show"
    r"|codegen.wisp-arithmetic|codegen.wisp-if-true|codegen.wisp-if-false"
    r"|codegen.wisp-define|codegen.wisp-pattern-second-arg"
    r"|codegen.branch.collection-array-count-index-head-tail"
    r"|codegen.branch.collection-string-boundary-and-index"
    r"|codegen.branch.control-begin-do-return-last"
    r"|codegen.branch.control-if-nested-phi-env"
    r"|codegen.branch200.40.collections.lists.collection.branch.17"
    r"|codegen.branch200.40.collections.maps.collection.branch.40"
    r"|codegen.asm.int-add-two-params|codegen.asm.sse-float-add"
    r"|codegen.menu.errors.codegen.arity.setbang.too.few.000"
    r"|unicode-public-api|reader\.syntax\.circumfix"
    r"|reader\.syntax\.dynamic-capacity|reader\.syntax\.values"
    r"|configuration\.literal-reader|configuration\.literal-invalid-entry"
    r"|core\.buffer-ansi|core\.text-parser\.combinators"
    r"|core\.data-list\.algorithms|wisp\.range-pattern|wisp\.multiline-if"
    r"|wisp\.math-where-guard-regressions|laws\.eq-bool|laws\.ring-int"
    r"|typeclass\.nullary-result-specialization"
    r"|type-system\.polymorphic-recursive-filter|modules\.imported-type-abi)$"
)

PROFILES = {
    "smoke": ["--name", SMOKE_PROFILE],
    "regression": [],
    "all": ["--all-tiers"],
}


def run_corpus(
    binary: Path,
    *,
    profile: str = "smoke",
    jobs: int = 8,
    strict: bool = False,
    max_failures: int | None = None,
) -> dict:
    """Run the chosen profile; return the runner's own summary verdict."""
    if profile not in PROFILES:
        raise ValueError(f"unknown corpus profile {profile!r} (want {sorted(PROFILES)})")
    args = ["-B", "-m", "src.testing.runner", *PROFILES[profile], "--no-color", "-j", str(jobs)]
    if max_failures is not None:
        args += ["--max-failures", str(max_failures)]
    env = {"MONAD_BINARY": str(binary)}
    log("corpus", f"profile={profile} runner={'src.testing.runner'} binary={binary.name}")
    proc = run([sys.executable, *args], cwd=ROOT, env=env, capture=False, timeout=7200)
    # The runner prints its own sectioned report; we only carry the verdict.
    summary = {
        "profile": profile,
        "exit_code": proc.returncode,
        "green": proc.returncode == 0,
    }
    if proc.returncode != 0 and strict:
        raise RuntimeError(
            f"corpus run failed (exit {proc.returncode}); rerun with the plain "
            "runner to see the failure report, or drop --strict-corpus"
        )
    if proc.returncode != 0:
        log("corpus", f"NOTE: corpus had failures (exit {proc.returncode}); "
                      "coverage still collected for everything that ran")
    return summary
