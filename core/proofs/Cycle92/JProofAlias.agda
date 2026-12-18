{-# OPTIONS --safe --without-K #-}
module Cycle92.JProofAlias where

open import Agda.Builtin.Equality using (_≡_; refl)

identity : {A : Set} → A → A
identity value = value

J : {A : Set} (anchor : A) →
    (motive : (target : A) → anchor ≡ target → Set) →
    motive anchor refl →
    (target : A) → (path : anchor ≡ target) → motive target path
J anchor motive base .anchor refl = base

j-reduces-after-proof-alias :
  {A : Set} (anchor : A)
  (motive : (target : A) → anchor ≡ target → Set)
  (base : motive anchor refl) →
  J anchor motive base anchor (identity refl) ≡ base
j-reduces-after-proof-alias anchor motive base = refl
