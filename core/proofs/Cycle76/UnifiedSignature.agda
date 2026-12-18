{-# OPTIONS --safe --without-K #-}
module Cycle76.UnifiedSignature where

open import Agda.Builtin.Nat using (Nat; zero; suc)
open import Agda.Builtin.Equality using (_≡_; refl)

infixr 5 _∷_ _++_

data List (A : Set) : Set where
  []  : List A
  _∷_ : A → List A → List A

_++_ : {A : Set} → List A → List A → List A
[] ++ ys = ys
(x ∷ xs) ++ ys = x ∷ (xs ++ ys)

append-assoc : {A : Set} (xs ys zs : List A) →
  (xs ++ ys) ++ zs ≡ xs ++ (ys ++ zs)
append-assoc [] ys zs = refl
append-assoc (x ∷ xs) ys zs
  rewrite append-assoc xs ys zs = refl

append-empty-right : {A : Set} (xs : List A) → xs ++ [] ≡ xs
append-empty-right [] = refl
append-empty-right (x ∷ xs) rewrite append-empty-right xs = refl

-- Abstract origin tags: a staged indexed family is NOT a data admission.
data Phase : Set where
  globals : Phase
  dataAdmitted : Phase
  indexedFormed : Phase
  recordFormed : Phase

record Entry : Set where
  constructor entry
  field
    origin : Nat
    phase : Phase

-- A single spine makes old entries remain structurally identifiable.
data Spine : Set where
  root : Spine
  extend : Spine → Entry → Spine

-- Membership is proof-relevant, not an unchecked integer or a Boolean.
data _∈_ : Entry → Spine → Set where
  here  : {s : Spine} {e : Entry} → e ∈ extend s e
  there : {s : Spine} {e f : Entry} → e ∈ s → e ∈ extend s f

weaken-member : {s : Spine} {e f : Entry} → e ∈ s → e ∈ extend s f
weaken-member = there

weaken-two : {s : Spine} {e f g : Entry} →
  e ∈ s → e ∈ extend (extend s f) g
weaken-two proof = there (there proof)

-- The only admission authority in this small model is a tagged entry.
-- No rule converts an indexed-formed tag into data-admitted.
data DataAuthority : Entry → Set where
  certified : {id : Nat} → DataAuthority (entry id dataAdmitted)

data FoundData : Spine → Set where
  found : {s : Spine} (e : Entry) → DataAuthority e → e ∈ s → FoundData s

lift-found-data : {s : Spine} {f : Entry} → FoundData s →
                  FoundData (extend s f)
lift-found-data (found e authority member) =
  found e authority (there member)

-- No axioms, no holes and no reliance on proof irrelevance.
-- This file models spine persistence only; it does NOT prove the Monad
-- kernel's dependent typing, positivity, or iota-preservation theorems.
