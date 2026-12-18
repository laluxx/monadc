{-# OPTIONS --safe --without-K #-}
module Cycle79.CanonicalHeadSeparation where

open import Agda.Builtin.Nat using (Nat; zero; suc)
open import Agda.Builtin.Equality using (_≡_; refl)

-- Tiny, mechanically *unchecked* candidate: distinct constructor tags
-- of a freely generated index type cannot have an equal constructor form.
-- This does NOT establish a no-confusion theorem for Monad's indexed GADTs.

data ⊥ : Set where

¬_ : Set → Set
¬ A = A → ⊥

data Tag : Set where
  left : Tag
  right : Tag

left≠right : ¬ (left ≡ right)
left≠right ()

right≠left : ¬ (right ≡ left)
right≠left ()

refl-tag : (t : Tag) → t ≡ t
refl-tag left = refl
refl-tag right = refl

data One : Set where
  unit : One

data List (A : Set) : Set where
  [] : List A
  _∷_ : A → List A → List A

length : {A : Set} → List A → Nat
length [] = zero
length (_ ∷ xs) = suc (length xs)

append : {A : Set} → List A → List A → List A
append [] ys = ys
append (x ∷ xs) ys = x ∷ append xs ys

append-identity : {A : Set} → (xs : List A) → append xs [] ≡ xs
append-identity [] = refl
append-identity (x ∷ xs) rewrite append-identity xs = refl

-- The intended next theorem must be about well-typed constructor terms
-- and their elimination principle, not simply equality of numeric tags.
