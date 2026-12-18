{-# OPTIONS --safe --without-K #-}
module Cycle89.JAnchorComputation where

open import Agda.Builtin.Equality using (_≡_; refl)

identity : {A : Set} → A → A
identity value = value

J : {A : Set} (anchor : A) →
    (motive : (target : A) → anchor ≡ target → Set) →
    motive anchor refl →
    (target : A) → (path : anchor ≡ target) → motive target path
J anchor motive base .anchor refl = base

j-reduces-after-anchor-beta :
  {A : Set} (anchor : A)
  (motive : (target : A) → identity anchor ≡ target → Set)
  (base : motive (identity anchor) refl) →
  J (identity anchor) motive base anchor refl ≡ base
j-reduces-after-anchor-beta anchor motive base = refl
