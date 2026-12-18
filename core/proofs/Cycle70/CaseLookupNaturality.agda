{-# OPTIONS --safe --without-K #-}

module Cycle70.CaseLookupNaturality where

open import Agda.Builtin.Nat using (Nat; zero; suc)
open import Agda.Builtin.Bool using (Bool; true; false)
open import Agda.Builtin.List using (List; []; _∷_)
open import Agda.Builtin.Equality using (_≡_; refl)

-- The elementary algebra behind the nominal case-tree lookup in Cycle 70.
-- This proof candidate is NOT the missing preservation/coverage theorem for
-- indexed datatypes: no claim of independent Agda checking is made.

data Maybe (A : Set) : Set where
  nothing : Maybe A
  just    : A → Maybe A

data Arm (A : Set) : Set where
  arm : Nat → A → Arm A

same : Nat → Nat → Bool
same zero zero = true
same zero (suc _) = false
same (suc _) zero = false
same (suc x) (suc y) = same x y

same-refl : (n : Nat) → same n n ≡ true
same-refl zero = refl
same-refl (suc n) rewrite same-refl n = refl

lookup : ∀ {A : Set} → Nat → List (Arm A) → Maybe A
lookup name [] = nothing
lookup name (arm other body ∷ rest) with same name other
... | true  = just body
... | false = lookup name rest

map-maybe : ∀ {A B : Set} → (A → B) → Maybe A → Maybe B
map-maybe f nothing = nothing
map-maybe f (just x) = just (f x)

map-arms : ∀ {A B : Set} → (A → B) → List (Arm A) → List (Arm B)
map-arms f [] = []
map-arms f (arm id body ∷ xs) = arm id (f body) ∷ map-arms f xs

lookup-map : ∀ {A B : Set} (f : A → B) (key : Nat) (xs : List (Arm A)) →
             lookup key (map-arms f xs) ≡ map-maybe f (lookup key xs)
lookup-map f key [] = refl
lookup-map f key (arm id body ∷ xs) with same key id
... | true  = refl
... | false = lookup-map f key xs

lookup-at-head : ∀ {A : Set} (key : Nat) (body : A) (rest : List (Arm A)) →
                 lookup key (arm key body ∷ rest) ≡ just body
lookup-at-head key body rest rewrite same-refl key = refl

-- A renaming of the branches' TERMS cannot change which nominal constructor
-- label selects a branch. This is a small, pure naturality statement, not
-- an equality reflection or a theorem about arbitrary user-supplied syntax.
