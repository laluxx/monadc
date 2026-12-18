-- Cycle 27 — Fusion laws for scoped parallel substitutions (λΠΣ𝒰Id).
-- SUBMITTED for Agda checking; do not claim these as verified without agda.
-- An extension of Cycle26.Structural; raw syntax, NOT dependent preservation.
-- No postulates, holes, functional extensionality, or unchecked casts.
{-# OPTIONS --safe --without-K #-}
module Cycle27.Fusion where

open import Agda.Builtin.Nat using (Nat; suc)
open import Agda.Builtin.Equality using (_≡_; refl)
open import Cycle26.Structural

-- I. Equality calculus, fully constructive (pattern matching on refl).

sym : ∀ {A : Set} {x y : A} → x ≡ y → y ≡ x
sym refl = refl

trans : ∀ {A : Set} {x y z : A} → x ≡ y → y ≡ z → x ≡ z
trans refl q = q

-- II. Two binder-extension laws. Pointwise equations avoid assuming
-- function extensionality and can therefore be lifted twice for J.

pre-sub-lift : ∀ {n m k} {ρ : Ren n m} {σ : Sub m k} {υ : Sub n k} →
               (∀ i → σ (ρ i) ≡ υ i) →
               ∀ i → lift-sub σ (lift-ren ρ i) ≡ lift-sub υ i
pre-sub-lift p fzero    = refl
pre-sub-lift p (fsuc i) = cong (rename fsuc) (p i)

post-ren-lift : ∀ {n m k} {σ : Sub n m} {ρ : Ren m k} {υ : Sub n k} →
                (∀ i → rename ρ (σ i) ≡ υ i) →
                ∀ i → rename (lift-ren ρ) (lift-sub σ i) ≡ lift-sub υ i
post-ren-lift p fzero = refl
post-ren-lift {ρ = ρ} {σ = σ} p (fsuc i) =
  trans (rename-comp-general fsuc (lift-ren ρ)
          (λ j → fsuc (ρ j)) (λ j → refl) (σ i))
        (trans (sym (rename-comp-general ρ fsuc
                      (λ j → fsuc (ρ j)) (λ j → refl) (σ i)))
               (cong (rename fsuc) (p i)))

-- III. Fusion of a renaming followed by a substitution.
-- This is also the shift-substitution interchange used in IV.

pre-sub-general : ∀ {n m k} (ρ : Ren n m) (σ : Sub m k) (υ : Sub n k) →
               (∀ i → σ (ρ i) ≡ υ i) →
               (t : Term n) → subst σ (rename ρ t) ≡ subst υ t
pre-sub-general ρ σ υ p (var i) = p i
pre-sub-general ρ σ υ p (sort ℓ) = refl
pre-sub-general ρ σ υ p (pi A B)
  rewrite pre-sub-general ρ σ υ p A
        | pre-sub-general (lift-ren ρ) (lift-sub σ) (lift-sub υ) (pre-sub-lift p) B = refl
pre-sub-general ρ σ υ p (lam A t)
  rewrite pre-sub-general ρ σ υ p A
        | pre-sub-general (lift-ren ρ) (lift-sub σ) (lift-sub υ) (pre-sub-lift p) t = refl
pre-sub-general ρ σ υ p (app f x)
  rewrite pre-sub-general ρ σ υ p f
        | pre-sub-general ρ σ υ p x = refl
pre-sub-general ρ σ υ p (sigma A B)
  rewrite pre-sub-general ρ σ υ p A
        | pre-sub-general (lift-ren ρ) (lift-sub σ) (lift-sub υ) (pre-sub-lift p) B = refl
pre-sub-general ρ σ υ p (pair x y S)
  rewrite pre-sub-general ρ σ υ p x
        | pre-sub-general ρ σ υ p y
        | pre-sub-general ρ σ υ p S = refl
pre-sub-general ρ σ υ p (fst q)
  rewrite pre-sub-general ρ σ υ p q = refl
pre-sub-general ρ σ υ p (snd q)
  rewrite pre-sub-general ρ σ υ p q = refl
pre-sub-general ρ σ υ p unit = refl
pre-sub-general ρ σ υ p star = refl
pre-sub-general ρ σ υ p (id A x y)
  rewrite pre-sub-general ρ σ υ p A
        | pre-sub-general ρ σ υ p x
        | pre-sub-general ρ σ υ p y = refl
pre-sub-general ρ σ υ p (reflᵀ A x)
  rewrite pre-sub-general ρ σ υ p A
        | pre-sub-general ρ σ υ p x = refl
pre-sub-general ρ σ υ p (j A x P b y q)
  rewrite pre-sub-general ρ σ υ p A
        | pre-sub-general ρ σ υ p x
        | pre-sub-general (lift-ren (lift-ren ρ)) (lift-sub (lift-sub σ)) (lift-sub (lift-sub υ)) (pre-sub-lift (pre-sub-lift p)) P
        | pre-sub-general ρ σ υ p b
        | pre-sub-general ρ σ υ p y
        | pre-sub-general ρ σ υ p q = refl
pre-sub-general ρ σ υ p (letin A x t)
  rewrite pre-sub-general ρ σ υ p A
        | pre-sub-general ρ σ υ p x
        | pre-sub-general (lift-ren ρ) (lift-sub σ) (lift-sub υ) (pre-sub-lift p) t = refl
pre-sub-general ρ σ υ p (ann t A)
  rewrite pre-sub-general ρ σ υ p t
        | pre-sub-general ρ σ υ p A = refl

pre-sub : ∀ {n m k} (ρ : Ren n m) (σ : Sub m k) (t : Term n) →
          subst σ (rename ρ t) ≡ subst (λ i → σ (ρ i)) t
pre-sub ρ σ t = pre-sub-general ρ σ (λ i → σ (ρ i)) (λ i → refl) t

-- IV. Renaming distributes over arbitrary substitution.

post-ren-general : ∀ {n m k} (σ : Sub n m) (ρ : Ren m k) (υ : Sub n k) →
               (∀ i → rename ρ (σ i) ≡ υ i) →
               (t : Term n) → rename ρ (subst σ t) ≡ subst υ t
post-ren-general σ ρ υ p (var i) = p i
post-ren-general σ ρ υ p (sort ℓ) = refl
post-ren-general σ ρ υ p (pi A B)
  rewrite post-ren-general σ ρ υ p A
        | post-ren-general (lift-sub σ) (lift-ren ρ) (lift-sub υ) (post-ren-lift p) B = refl
post-ren-general σ ρ υ p (lam A t)
  rewrite post-ren-general σ ρ υ p A
        | post-ren-general (lift-sub σ) (lift-ren ρ) (lift-sub υ) (post-ren-lift p) t = refl
post-ren-general σ ρ υ p (app f x)
  rewrite post-ren-general σ ρ υ p f
        | post-ren-general σ ρ υ p x = refl
post-ren-general σ ρ υ p (sigma A B)
  rewrite post-ren-general σ ρ υ p A
        | post-ren-general (lift-sub σ) (lift-ren ρ) (lift-sub υ) (post-ren-lift p) B = refl
post-ren-general σ ρ υ p (pair x y S)
  rewrite post-ren-general σ ρ υ p x
        | post-ren-general σ ρ υ p y
        | post-ren-general σ ρ υ p S = refl
post-ren-general σ ρ υ p (fst q)
  rewrite post-ren-general σ ρ υ p q = refl
post-ren-general σ ρ υ p (snd q)
  rewrite post-ren-general σ ρ υ p q = refl
post-ren-general σ ρ υ p unit = refl
post-ren-general σ ρ υ p star = refl
post-ren-general σ ρ υ p (id A x y)
  rewrite post-ren-general σ ρ υ p A
        | post-ren-general σ ρ υ p x
        | post-ren-general σ ρ υ p y = refl
post-ren-general σ ρ υ p (reflᵀ A x)
  rewrite post-ren-general σ ρ υ p A
        | post-ren-general σ ρ υ p x = refl
post-ren-general σ ρ υ p (j A x P b y q)
  rewrite post-ren-general σ ρ υ p A
        | post-ren-general σ ρ υ p x
        | post-ren-general (lift-sub (lift-sub σ)) (lift-ren (lift-ren ρ)) (lift-sub (lift-sub υ)) (post-ren-lift (post-ren-lift p)) P
        | post-ren-general σ ρ υ p b
        | post-ren-general σ ρ υ p y
        | post-ren-general σ ρ υ p q = refl
post-ren-general σ ρ υ p (letin A x t)
  rewrite post-ren-general σ ρ υ p A
        | post-ren-general σ ρ υ p x
        | post-ren-general (lift-sub σ) (lift-ren ρ) (lift-sub υ) (post-ren-lift p) t = refl
post-ren-general σ ρ υ p (ann t A)
  rewrite post-ren-general σ ρ υ p t
        | post-ren-general σ ρ υ p A = refl

post-ren : ∀ {n m k} (σ : Sub n m) (ρ : Ren m k) (t : Term n) →
           rename ρ (subst σ t) ≡ subst (λ i → rename ρ (σ i)) t
post-ren σ ρ t = post-ren-general σ ρ (λ i → rename ρ (σ i))
                                  (λ i → refl) t

-- V. Substitution distributes over its own composition. The difficult
-- successor case follows from III's shift-substitution interchange.

post-sub-lift : ∀ {n m k} {σ : Sub n m} {τ : Sub m k} {υ : Sub n k} →
                (∀ i → subst τ (σ i) ≡ υ i) →
                ∀ i → subst (lift-sub τ) (lift-sub σ i) ≡ lift-sub υ i
post-sub-lift p fzero = refl
post-sub-lift {σ = σ} {τ = τ} p (fsuc i) =
  trans (pre-sub fsuc (lift-sub τ) (σ i))
        (cong (rename fsuc) (p i))

post-sub-general : ∀ {n m k} (σ : Sub n m) (τ : Sub m k) (υ : Sub n k) →
               (∀ i → subst τ (σ i) ≡ υ i) →
               (t : Term n) → subst τ (subst σ t) ≡ subst υ t
post-sub-general σ τ υ p (var i) = p i
post-sub-general σ τ υ p (sort ℓ) = refl
post-sub-general σ τ υ p (pi A B)
  rewrite post-sub-general σ τ υ p A
        | post-sub-general (lift-sub σ) (lift-sub τ) (lift-sub υ) (post-sub-lift p) B = refl
post-sub-general σ τ υ p (lam A t)
  rewrite post-sub-general σ τ υ p A
        | post-sub-general (lift-sub σ) (lift-sub τ) (lift-sub υ) (post-sub-lift p) t = refl
post-sub-general σ τ υ p (app f x)
  rewrite post-sub-general σ τ υ p f
        | post-sub-general σ τ υ p x = refl
post-sub-general σ τ υ p (sigma A B)
  rewrite post-sub-general σ τ υ p A
        | post-sub-general (lift-sub σ) (lift-sub τ) (lift-sub υ) (post-sub-lift p) B = refl
post-sub-general σ τ υ p (pair x y S)
  rewrite post-sub-general σ τ υ p x
        | post-sub-general σ τ υ p y
        | post-sub-general σ τ υ p S = refl
post-sub-general σ τ υ p (fst q)
  rewrite post-sub-general σ τ υ p q = refl
post-sub-general σ τ υ p (snd q)
  rewrite post-sub-general σ τ υ p q = refl
post-sub-general σ τ υ p unit = refl
post-sub-general σ τ υ p star = refl
post-sub-general σ τ υ p (id A x y)
  rewrite post-sub-general σ τ υ p A
        | post-sub-general σ τ υ p x
        | post-sub-general σ τ υ p y = refl
post-sub-general σ τ υ p (reflᵀ A x)
  rewrite post-sub-general σ τ υ p A
        | post-sub-general σ τ υ p x = refl
post-sub-general σ τ υ p (j A x P b y q)
  rewrite post-sub-general σ τ υ p A
        | post-sub-general σ τ υ p x
        | post-sub-general (lift-sub (lift-sub σ)) (lift-sub (lift-sub τ)) (lift-sub (lift-sub υ)) (post-sub-lift (post-sub-lift p)) P
        | post-sub-general σ τ υ p b
        | post-sub-general σ τ υ p y
        | post-sub-general σ τ υ p q = refl
post-sub-general σ τ υ p (letin A x t)
  rewrite post-sub-general σ τ υ p A
        | post-sub-general σ τ υ p x
        | post-sub-general (lift-sub σ) (lift-sub τ) (lift-sub υ) (post-sub-lift p) t = refl
post-sub-general σ τ υ p (ann t A)
  rewrite post-sub-general σ τ υ p t
        | post-sub-general σ τ υ p A = refl

-- VI. The strengthened double-lift equation used for J's motive.
-- We do not need extensional equality of functions; at each Fin index
-- the equality is derived from the single-binder extension lemma.

double-lift-comp : ∀ {n m k} {σ : Sub n m} {τ : Sub m k}
                   {υ : Sub n k} →
                   (∀ i → subst τ (σ i) ≡ υ i) →
                   ∀ i → subst (lift-sub (lift-sub τ))
                               (lift-sub (lift-sub σ) i)
                       ≡ lift-sub (lift-sub υ) i
double-lift-comp p = post-sub-lift (post-sub-lift p)

post-sub : ∀ {n m k} (σ : Sub n m) (τ : Sub m k) (t : Term n) →
           subst τ (subst σ t) ≡ subst (λ i → subst τ (σ i)) t
post-sub σ τ t = post-sub-general σ τ (λ i → subst τ (σ i))
                                  (λ i → refl) t

-- VII. Renaming is exactly substitution by renamed variables.
-- No quotient, extensionality axiom, or native Monad proof constructor.

rename-as-sub : ∀ {n m} (ρ : Ren n m) (t : Term n) →
                rename ρ t ≡ subst (λ i → var (ρ i)) t
rename-as-sub ρ t =
  trans (sym (cong (rename ρ) (subst-id t)))
        (post-ren var ρ t)

-- All equations concern RAW scope-indexed syntax only.
-- Agda typechecking and trusted Monad transfer remain separate obligations.
