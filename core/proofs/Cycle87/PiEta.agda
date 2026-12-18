{-# OPTIONS --safe --without-K #-}
module Cycle87.PiEta where

open import Agda.Builtin.Equality using (_≡_; refl)

Pi : (A : Set) → (B : A → Set) → Set
Pi A B = (x : A) → B x

pi-eta-left :
  {A : Set} {B : A → Set} (f : Pi A B) →
  (λ x → f x) ≡ f
pi-eta-left f = refl

pi-eta-right :
  {A : Set} {B : A → Set} (f : Pi A B) →
  f ≡ (λ x → f x)
pi-eta-right f = refl
