{-# OPTIONS --safe --without-K #-}

module Cycle71.IndexedCoverage where

open import Agda.Builtin.Nat using (Nat; zero; suc)
open import Agda.Builtin.List using (List; []; _∷_)
open import Agda.Builtin.Equality using (_≡_; refl)

-- Proof candidate for a deliberately finite, exact-coverage fragment.
-- The richer Monad source handles scoped terms and indexed contradictions.
-- This file is not a proof of Agda's complete dependent pattern matcher.

infix 4 _∈_
data _∈_ (x : Nat) : List Nat → Set where
  here  : ∀ {xs} → x ∈ (x ∷ xs)
  there : ∀ {y xs} → x ∈ xs → x ∈ (y ∷ xs)

data Coverage (expected : List Nat) (provided : List Nat) : Set where
  empty : ∀ {provided} → Coverage [] provided
  next  : ∀ {x xs provided} → x ∈ provided →
          Coverage xs provided → Coverage (x ∷ xs) provided

coverage-preserves-membership : ∀ {expected provided x} →
  Coverage expected provided → x ∈ expected → x ∈ provided
coverage-preserves-membership (next witness _) here = witness
coverage-preserves-membership (next _ rest) (there member) =
  coverage-preserves-membership rest member

-- An omitted alternative is only justified by a genuine contradiction.
-- We do not add a constructor 'Bool true -> Impossible'.

data ⊥ : Set where

¬_ : Set → Set
¬ A = A → ⊥

zero≠suc : ∀ n → ¬ (zero ≡ suc n)
zero≠suc n ()

suc≠zero : ∀ n → ¬ (suc n ≡ zero)
suc≠zero n ()

data Apart : Nat → Nat → Set where
  zero-suc : ∀ {n} → Apart zero (suc n)
  suc-zero : ∀ {n} → Apart (suc n) zero
  suc-suc  : ∀ {n m} → Apart n m → Apart (suc n) (suc m)

apart-irreflexive : ∀ {a b} → Apart a b → ¬ (a ≡ b)
apart-irreflexive zero-suc ()
apart-irreflexive suc-zero ()
apart-irreflexive (suc-suc proof) refl = apart-irreflexive proof refl

-- A decision tree can be viewed as a function from each covered nominal
-- constructor to its branch. Coverage preserves those identities.
record CheckedBranches (available provided : List Nat) : Set where
  constructor branches
  field
    covered : Coverage available provided

open CheckedBranches public

covered-branch : ∀ {available provided id} →
  CheckedBranches available provided → id ∈ available → id ∈ provided
covered-branch b witness = coverage-preserves-membership (covered b) witness

-- This pure theorem is intentionally a *premise* for the later subject
-- reduction proof, not a replacement for return-index unification.
