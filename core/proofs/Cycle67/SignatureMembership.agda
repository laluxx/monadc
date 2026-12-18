{-# OPTIONS --safe --without-K #-}
module Cycle67.SignatureMembership where

open import Agda.Builtin.Nat using (Nat; zero; suc)
open import Agda.Builtin.Equality using (_≡_; refl)

-- Small, independently checkable lemma layer for Monad's signature proofs.
-- This formalizes nominal index apartness and prefix stability, NOT
-- the soundness of the full Monad dependent type checker.

data ⊥ : Set where

¬_ : Set → Set
¬ P = P → ⊥

infix 4 _#_
data _#_ : Nat → Nat → Set where
  zero-suc : ∀ {n} → zero # suc n
  suc-zero : ∀ {n} → suc n # zero
  suc-suc  : ∀ {m n} → m # n → suc m # suc n

apart-irreflexive : ∀ n → ¬ (n # n)
apart-irreflexive zero ()
apart-irreflexive (suc n) (suc-suc p) = apart-irreflexive n p

apart-symmetric : ∀ {m n} → m # n → n # m
apart-symmetric zero-suc = suc-zero
apart-symmetric suc-zero = zero-suc
apart-symmetric (suc-suc p) = suc-suc (apart-symmetric p)

-- Each new declaration adds exactly one nominal identity.
data Signature : Set where
  empty : Signature
  extend : Signature → Nat → Signature

data Member : Signature → Nat → Set where
  here  : ∀ {Σ x} → Member (extend Σ x) x
  there : ∀ {Σ x y} → Member Σ x → Member (extend Σ y) x

data Fresh : Signature → Nat → Set where
  fresh-empty : ∀ {x} → Fresh empty x
  fresh-extend : ∀ {Σ x y} → x # y → Fresh Σ x → Fresh (extend Σ y) x

member-preserved : ∀ {Σ x y} → Member Σ x → Member (extend Σ y) x
member-preserved = there

fresh-weaken : ∀ {Σ x y} → Fresh (extend Σ y) x → Fresh Σ x
fresh-weaken (fresh-extend _ rest) = rest

fresh-implies-not-member : ∀ {Σ x} → Fresh Σ x → ¬ (Member Σ x)
fresh-implies-not-member fresh-empty ()
fresh-implies-not-member (fresh-extend p _) here = apart-irreflexive _ p
fresh-implies-not-member (fresh-extend _ rest) (there membership) =
  fresh-implies-not-member rest membership

entry-stable-under-two-extensions : ∀ {Σ x y z} → Member Σ x →
  Member (extend (extend Σ y) z) x
entry-stable-under-two-extensions member = there (there member)

no-self-in-previous-prefix : ∀ {Σ x} →
  Fresh Σ x → ¬ (Member Σ x)
no-self-in-previous-prefix = fresh-implies-not-member

-- The stronger result required by Monad: subject reduction and
-- global δ-preservation must refer to the *same* checked signature.
-- This file deliberately does not assert either theorem without proof.
