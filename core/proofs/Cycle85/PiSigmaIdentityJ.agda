{-# OPTIONS --safe --without-K #-}
module Cycle85.PiSigmaIdentityJ where

open import Agda.Builtin.Equality using (_≡_; refl)
open import Agda.Builtin.Sigma using (Σ; _,_; fst; snd)

Pi : (A : Set) → (A → Set) → Set
Pi A B = (x : A) → B x

Sigma : (A : Set) → (A → Set) → Set
Sigma A B = Σ A B

Identity : {A : Set} → A → A → Set
Identity = _≡_

pi-introduction : {A : Set} {B : A → Set} →
                  ((x : A) → B x) → Pi A B
pi-introduction f x = f x

pi-application : {A : Set} {B : A → Set} →
                 Pi A B → (x : A) → B x
pi-application f x = f x

sigma-introduction : {A : Set} {B : A → Set} →
                     (x : A) → B x → Sigma A B
sigma-introduction x y = x , y

sigma-first : {A : Set} {B : A → Set} →
              Sigma A B → A
sigma-first = fst

sigma-second : {A : Set} {B : A → Set} →
               (p : Sigma A B) → B (fst p)
sigma-second = snd

identity-reflexivity : {A : Set} (x : A) → Identity x x
identity-reflexivity _ = refl

j-eliminator : {A : Set} (x : A)
               (P : (y : A) → Identity x y → Set) →
               P x refl → {y : A} (p : Identity x y) → P y p
j-eliminator x P base refl = base

j-computation : {A : Set} (x : A)
                (P : (y : A) → Identity x y → Set)
                (base : P x refl) →
                j-eliminator x P base refl ≡ base
j-computation x P base = refl
