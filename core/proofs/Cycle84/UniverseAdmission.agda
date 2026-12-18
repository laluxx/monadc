{-# OPTIONS --safe --without-K #-}

module Cycle84.UniverseAdmission where

open import Agda.Primitive using (Level; lzero; lsuc; _⊔_)
open import Agda.Builtin.Equality using (_≡_; refl)
open import Agda.Builtin.List using (List; []; _∷_)

-- Formalized trust boundary: a finite list of universe constraints may
-- be called valid only when EACH constraint carries semantic evidence.
-- This file does not assert that the Monad or C normalizer creates that
-- evidence; connecting the native decision procedure to this model is an
-- independent metatheory obligation.

infix 4 _≼_

_≼_ : Level → Level → Set
ℓ ≼ κ = (ℓ ⊔ κ) ≡ κ

-- Equality and cumulativity are different obligations; in particular,
-- a one-way inequality is not a definitional equality.
data Constraint : Set where
  Same  : Level → Level → Constraint
  Below : Level → Level → Constraint

Interpret : Constraint → Set
Interpret (Same  ℓ κ) = ℓ ≡ κ
Interpret (Below ℓ κ) = ℓ ≼ κ

data All : List Constraint → Set where
  all-nil  : All []
  all-cons : ∀ {goal rest} → Interpret goal → All rest → All (goal ∷ rest)

-- A verified prefix by itself cannot close an unfinished batch. The
-- structural theorem exposes how evidence for the WHOLE input is built.
append : ∀ {A : Set} → List A → List A → List A
append [] ys = ys
append (x ∷ xs) ys = x ∷ append xs ys

append-valid : ∀ {xs ys} → All xs → All ys → All (append xs ys)
append-valid all-nil ys = ys
append-valid (all-cons proof xs) ys = all-cons proof (append-valid xs ys)

-- Total extraction for the first obligation: no claimed endpoint or
-- reordered constraint can be substituted for the supplied goal.
first-valid : ∀ {goal rest} → All (goal ∷ rest) → Interpret goal
first-valid (all-cons proof _) = proof

remaining-valid : ∀ {goal rest} → All (goal ∷ rest) → All rest
remaining-valid (all-cons _ remainder) = remainder

-- These are definitional laws of Agda's builtin universe algebra.
join-idempotent : (ℓ : Level) → ℓ ⊔ ℓ ≡ ℓ
join-idempotent ℓ = refl

join-zero : (ℓ : Level) → ℓ ⊔ lzero ≡ ℓ
join-zero ℓ = refl

join-commutes : (ℓ κ : Level) → ℓ ⊔ κ ≡ κ ⊔ ℓ
join-commutes ℓ κ = refl

join-associates : (ℓ κ ν : Level) → (ℓ ⊔ κ) ⊔ ν ≡ ℓ ⊔ (κ ⊔ ν)
join-associates ℓ κ ν = refl

successor-distributes : (ℓ κ : Level) →
  lsuc (ℓ ⊔ κ) ≡ lsuc ℓ ⊔ lsuc κ
successor-distributes ℓ κ = refl

-- Congruence is admissible by equality elimination, never by looking
-- at a Boolean 'solved' flag in the source checker.
cong : ∀ {A B : Set} (f : A → B) {x y : A} → x ≡ y → f x ≡ f y
cong f refl = refl

successor-preserves-below : ∀ {ℓ κ} → ℓ ≼ κ → lsuc ℓ ≼ lsuc κ
successor-preserves-below proof = cong lsuc proof

-- A concrete, recheckable mixed equality/cumulativity batch.
example-batch : (ℓ κ : Level) →
  All (Same (ℓ ⊔ lzero) ℓ ∷
       Below ℓ (lsuc ℓ) ∷
       Same (lsuc (ℓ ⊔ κ)) (lsuc ℓ ⊔ lsuc κ) ∷ [])
example-batch ℓ κ =
  all-cons refl (all-cons refl (all-cons refl all-nil))

-- Contradictory or unsupported constraints deliberately have NO
-- constructors here. This proof has no postulates, holes, or unsafe casts.
