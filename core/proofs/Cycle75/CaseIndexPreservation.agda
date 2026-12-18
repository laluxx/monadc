{-# OPTIONS --safe --without-K #-}
module Cycle75.CaseIndexPreservation where

open import Agda.Builtin.Nat using (Nat; zero; suc)
open import Agda.Builtin.List using (List; []; _∷_)
open import Agda.Builtin.Equality using (_≡_; refl)

-- The prototype theorem is explicitly about the FINITE case inventory.
-- It does not prove dependent subject reduction or constructor injectivity.

data _∈_ {A : Set} (x : A) : List A → Set where
  here  : ∀ {xs} → x ∈ (x ∷ xs)
  there : ∀ {y xs} → x ∈ xs → x ∈ (y ∷ xs)

map : ∀ {A B : Set} → (A → B) → List A → List B
map f []       = []
map f (x ∷ xs) = f x ∷ map f xs

map-membership : ∀ {A B : Set} (f : A → B) {x : A} {xs : List A} →
                 x ∈ xs → f x ∈ map f xs
map-membership f here = here
map-membership f (there p) = there (map-membership f p)

append : ∀ {A : Set} → List A → List A → List A
append [] ys = ys
append (x ∷ xs) ys = x ∷ append xs ys

append-left : ∀ {A : Set} {x : A} {xs ys : List A} →
              x ∈ xs → x ∈ append xs ys
append-left here = here
append-left (there p) = there (append-left p)

append-right : ∀ {A : Set} {x : A} (xs : List A) {ys : List A} →
               x ∈ ys → x ∈ append xs ys
append-right [] p = p
append-right (_ ∷ xs) p = there (append-right xs p)

-- Constructor identifiers are carried through a presentation unchanged.
record ConstructorIdentity : Set where
  constructor named
  field
    identifier : Nat
    arity : Nat
open ConstructorIdentity

preserve : ConstructorIdentity → ConstructorIdentity
preserve (named id arity) = named id arity

preserve-id : (c : ConstructorIdentity) →
              identifier (preserve c) ≡ identifier c
preserve-id (named _ _) = refl

preserve-arity : (c : ConstructorIdentity) →
                 arity (preserve c) ≡ arity c
preserve-arity (named _ _) = refl

-- Missing obligations: full indexed substitution theorem; family-owned
-- disjointness; TyCase formation; dependent iota subject reduction.
