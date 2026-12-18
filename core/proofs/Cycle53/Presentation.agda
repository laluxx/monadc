{-# OPTIONS --safe --without-K #-}
module Cycle53.Presentation where

open import Agda.Builtin.Nat      using (Nat)
open import Agda.Builtin.Equality using (_≡_; refl)

-- A small, proof-relevant category of resolved name presentations.
-- The identity and fibre tags model provenance and closed type identity.
-- This is NOT a proof of dependent substitution, normalization or kernel
-- correctness; those require the native dependent term calculus.

infixr 9 _∘_

trans : ∀ {A : Set} {x y z : A} → x ≡ y → y ≡ z → x ≡ z
trans refl q = q

record Presentation (Name : Set) : Set where
  field
    origin : Name → Nat
    fibre  : Name → Nat

open Presentation

record View {A B : Set} (P : Presentation A) (Q : Presentation B) : Set where
  field
    on-name          : A → B
    preserves-origin : ∀ x → origin Q (on-name x) ≡ origin P x
    preserves-fibre  : ∀ x → fibre Q (on-name x) ≡ fibre P x

open View

identity : ∀ {A : Set} (P : Presentation A) → View P P
identity P = record
  { on-name          = λ x → x
  ; preserves-origin = λ x → refl
  ; preserves-fibre  = λ x → refl
  }

_∘_ : ∀ {A B C : Set}
      {P : Presentation A} {Q : Presentation B} {R : Presentation C} →
      View Q R → View P Q → View P R
g ∘ f = record
  { on-name          = λ x → on-name g (on-name f x)
  ; preserves-origin = λ x → trans (preserves-origin g (on-name f x))
                                      (preserves-origin f x)
  ; preserves-fibre  = λ x → trans (preserves-fibre g (on-name f x))
                                      (preserves-fibre f x)
  }

left-unit : ∀ {A B : Set}
            {P : Presentation A} {Q : Presentation B}
            (f : View P Q) (x : A) →
            on-name (identity Q ∘ f) x ≡ on-name f x
left-unit f x = refl

right-unit : ∀ {A B : Set}
             {P : Presentation A} {Q : Presentation B}
             (f : View P Q) (x : A) →
             on-name (f ∘ identity P) x ≡ on-name f x
right-unit f x = refl

associative : ∀ {A B C D : Set}
               {P : Presentation A} {Q : Presentation B}
               {R : Presentation C} {S : Presentation D}
               (h : View R S) (g : View Q R) (f : View P Q) (x : A) →
               on-name ((h ∘ g) ∘ f) x ≡ on-name (h ∘ (g ∘ f)) x
associative h g f x = refl

-- Pointwise laws, deliberately: equality of functions needs extensionality.
-- This module DOES NOT postulate that axiom, or any other axiom.

