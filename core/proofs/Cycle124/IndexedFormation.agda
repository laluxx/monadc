{-# OPTIONS --safe --without-K #-}
module Cycle124.IndexedFormation where

-- Local semantic/arithmetic reference, not refinement of Monad admission.
-- Parameters are external to stored fields; indices vary per constructor.
open import Agda.Builtin.Nat using (Nat; zero; suc)
open import Agda.Builtin.Unit using (⊤; tt)
open import Agda.Builtin.Equality using (_≡_; refl)

record Parameters : Set₁ where
  constructor parameters
  field
    Carrier : Set
    chosen : Carrier
open Parameters

-- Carrier : Set is a parameter component, not a stored Set-valued field.
-- Therefore the datatype can inhabit Set, rather than being forced into Set₁.
data Tagged (p : Parameters) : Carrier p → Set where
  tag : (x : Carrier p) → Tagged p x

unit-parameters : Parameters
unit-parameters = parameters ⊤ tt

checked-specialization : Tagged unit-parameters tt
checked-specialization = tag tt

chosen-fibre : (p : Parameters) → Tagged p (chosen p)
chosen-fibre p = tag (chosen p)

-- Here A : Set IS a stored constructor argument: the family lives in Set₁.
-- Its following value/index really depends on that original A binder.
data Dependent : (A : Set) → A → Set₁ where
  pack : (A : Set) (x : A) → Dependent A x
  next : (A : Set) (x : A) → Dependent A x → Dependent A x

recursive-original-fibre : Dependent ⊤ tt
recursive-original-fibre = next ⊤ tt (pack ⊤ tt)

payload : ∀ {A} {x : A} → Dependent A x → A
payload (pack A x) = x
payload (next A x previous) = x

payload-specialization : payload recursive-original-fibre ≡ tt
payload-specialization = refl

-- The closed sort comparison used by the bounded constructor judgment.
data _≤_ : Nat → Nat → Set where
  zero≤ : ∀ {n} → zero ≤ n
  suc≤ : ∀ {m n} → m ≤ n → suc m ≤ suc n

data ⊥ : Set where

successor-not-below : (u : Nat) → suc u ≤ u → ⊥
successor-not-below zero ()
successor-not-below (suc u) (suc≤ smaller) = successor-not-below u smaller

-- A receipt for every stored field; no forced-index exemption constructor.
data FieldLevels : Set where
  done : FieldLevels
  stored : Nat → FieldLevels → FieldLevels

data Bounded : FieldLevels → Nat → Set where
  empty : ∀ {u} → Bounded done u
  take : ∀ {actual rest u} → actual ≤ u → Bounded rest u → Bounded (stored actual rest) u

head-bound : ∀ {actual rest u} → Bounded (stored actual rest) u → actual ≤ u
head-bound (take first rest) = first

forced-large-field-rejects : ∀ u {rest} → Bounded (stored (suc u) rest) u → ⊥
forced-large-field-rejects u bound = successor-not-below u (head-bound bound)
