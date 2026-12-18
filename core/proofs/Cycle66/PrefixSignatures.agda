{-# OPTIONS --safe --without-K #-}

module Cycle66.PrefixSignatures where

open import Agda.Builtin.Nat      using (Nat; zero; suc)
open import Agda.Builtin.Equality using (_≡_; refl)

-- This proof concerns only the *nominal prefix discipline*, not dependent
-- typing or the production compiler's signature. It uses no assumed axioms.

data ⊥ : Set where

¬_ : Set → Set
¬ A = A → ⊥

data List (A : Set) : Set where
  []  : List A
  _∷_ : A → List A → List A

infixr 5 _∷_

data _∈_ (x : Nat) : List Nat → Set where
  here  : ∀ {xs} → x ∈ (x ∷ xs)
  there : ∀ {y xs} → x ∈ xs → x ∈ (y ∷ xs)

infix 4 _∈_

-- Prefix signatures have unique nominal declarations. Their inhabitants
-- are constructed from evidence that the next name has not occurred before.

data ValidPrefix : List Nat → Set where
  empty  : ValidPrefix []
  extend : ∀ {xs x} → ValidPrefix xs → ¬ (x ∈ xs) →
           ValidPrefix (x ∷ xs)

old-member-still-visible : ∀ {x y xs} → x ∈ xs → x ∈ (y ∷ xs)
old-member-still-visible = there

new-name-fresh : ∀ {x xs} → ValidPrefix (x ∷ xs) → ¬ (x ∈ xs)
new-name-fresh (extend _ fresh) = fresh

prefix-valid : ∀ {x xs} → ValidPrefix (x ∷ xs) → ValidPrefix xs
prefix-valid (extend prior _) = prior

-- Any previously present name is necessarily unequal to the fresh head.
-- With identity-based lookups this prevents shadowing or identity forgery.

old-is-not-new : ∀ {x xs} (p : ValidPrefix (x ∷ xs)) →
                 (q : x ∈ xs) → ⊥
old-is-not-new p q = new-name-fresh p q

-- Prefix growth cannot erase the membership of a previously admitted name.
-- The exact dependent type and global unfolding semantics are separate
-- obligations; this theorem does not assert them.

preserve-on-two-extensions : ∀ {x a b xs} → x ∈ xs → x ∈ (a ∷ b ∷ xs)
preserve-on-two-extensions p = there (there p)

-- No Boolean comparison is converted to proof of inequality or membership.
