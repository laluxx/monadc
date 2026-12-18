{-# OPTIONS --safe --without-K #-}
module Cycle51.Transactional where

-- A small, total mathematical model for transactional state restoration.
-- It is NOT a mechanization of Monad's whole TC or dependent kernel.
-- https://agda.github.io/agda-stdlib/v2.2/Agda.Builtin.Reflection.html

open import Agda.Builtin.Nat using (Nat; zero; suc)
open import Agda.Builtin.Bool using (Bool; true; false)
open import Agda.Builtin.Equality using (_≡_; refl)

-- Signatures and constraint assignments are jointly snapshotted.
-- The model uses counters; actual declarations and meta types require
-- the much richer compiler state specified in the Cycle 51 paper.

data Snapshot : Set where
  snapshot : Nat → Nat → Snapshot

data Command : Set where
  idle      : Command
  stage     : Command
  constrain : Command
  reject    : Command

data Result : Set where
  accepted : Snapshot → Result
  rejected : Snapshot → Result

result-state : Result → Snapshot
result-state (accepted σ) = σ
result-state (rejected σ) = σ

step : Snapshot → Command → Result
step σ                      idle      = accepted σ
step (snapshot defs metas)   stage     = accepted (snapshot (suc defs) metas)
step (snapshot defs metas)   constrain = accepted (snapshot defs (suc metas))
step σ                      reject    = rejected σ

-- Agda's runSpeculative restores the old state when keep = false.
-- Rejection likewise restores the old snapshot irrespective of keep.
run-speculative : Snapshot → Command → Bool → Result
run-speculative σ command keep with step σ command
... | rejected _ = rejected σ
... | accepted τ with keep
...   | true  = accepted τ
...   | false = accepted σ

-- Universal structural properties of THIS small state machine.
rollback-discard : (σ : Snapshot) (c : Command) →
                   result-state (run-speculative σ c false) ≡ σ
rollback-discard σ c with step σ c
... | rejected _ = refl
... | accepted _ = refl

rollback-on-reject : (σ : Snapshot) (keep : Bool) →
                     result-state (run-speculative σ reject keep) ≡ σ
rollback-on-reject σ keep = refl

keep-stage : (d m : Nat) →
             run-speculative (snapshot d m) stage true ≡
             accepted (snapshot (suc d) m)
keep-stage d m = refl

keep-constraint : (d m : Nat) →
                  run-speculative (snapshot d m) constrain true ≡
                  accepted (snapshot d (suc m))
keep-constraint d m = refl

-- No proof of actual Monad/Agda TC rollback, normalization, termination,
-- meta-solver correctness or kernel soundness follows from these lemmas.
