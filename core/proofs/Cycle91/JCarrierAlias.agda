{-# OPTIONS --safe --without-K #-}
module Cycle91.JCarrierAlias where

open import Agda.Builtin.Equality using (_≡_; refl)

carrier : Set → Set
carrier A = A

J : {A : Set} (anchor : A) →
    (motive : (target : A) → anchor ≡ target → Set) →
    motive anchor refl →
    (target : A) → (path : anchor ≡ target) → motive target path
J anchor motive base .anchor refl = base

j-reduces-after-carrier-alias :
  {A : Set} (anchor : A)
  (motive : (target : A) → anchor ≡ target → Set)
  (base : motive anchor refl) →
  J {A = carrier A} anchor motive base anchor refl ≡ base
j-reduces-after-carrier-alias anchor motive base = refl
