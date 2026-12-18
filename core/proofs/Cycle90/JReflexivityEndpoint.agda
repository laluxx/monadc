{-# OPTIONS --safe --without-K #-}
module Cycle90.JReflexivityEndpoint where

open import Agda.Builtin.Equality using (_≡_; refl)

identity : {A : Set} → A → A
identity value = value

J : {A : Set} (anchor : A) →
    (motive : (target : A) → anchor ≡ target → Set) →
    motive anchor refl →
    (target : A) → (path : anchor ≡ target) → motive target path
J anchor motive base .anchor refl = base

j-reduces-after-witness-beta :
  {A : Set} (anchor : A)
  (motive : (target : A) → anchor ≡ target → Set)
  (base : motive anchor refl) →
  J anchor motive base anchor (refl {x = identity anchor}) ≡ base
j-reduces-after-witness-beta anchor motive base = refl
