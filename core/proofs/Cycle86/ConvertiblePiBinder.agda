{-# OPTIONS --safe --without-K #-}
module Cycle86.ConvertiblePiBinder where

open import Agda.Builtin.Equality using (_≡_; refl)

Pi : (A : Set) → (B : A → Set) → Set
Pi A B = (x : A) → B x

transport : {A B : Set} → A ≡ B → A → B
transport refl value = value

dependent-pi-application :
  {A C : Set} (domain : A ≡ C) (B : C → Set) →
  Pi C B → (x : A) → B (transport domain x)
dependent-pi-application domain B function value =
  function (transport domain value)

transport-refl : {A : Set} (value : A) → transport refl value ≡ value
transport-refl value = refl
