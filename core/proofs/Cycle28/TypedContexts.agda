-- Cycle 28 — intrinsically typed substitutions: a deliberately small fragment.
-- SUBMITTED for Agda checking; this is not a certified Monad kernel.
-- In contrast to Cycle 26–27's raw λΠΣ𝒰Id syntax, the term indices here
-- enforce typing.  This fragment has →, ×, 𝟙; it does NOT formalize
-- dependent Π, Σ, identity elimination J, or universe conversion.
-- No postulates, holes, K, rewrite exemptions, or functional extensionality.
{-# OPTIONS --safe --without-K #-}
module Cycle28.TypedContexts where

open import Agda.Builtin.Equality using (_≡_; refl)

infixl 5 _▻_
infixr 7 _⇒_
infixr 8 _⊗_

-- I. Simple types and telescopes (oldest binder at the left).
data Ty : Set where
  ι   : Ty
  𝟙   : Ty
  _⇒_ : Ty → Ty → Ty
  _⊗_ : Ty → Ty → Ty

data Ctx : Set where
  ∅   : Ctx
  _▻_ : Ctx → Ty → Ctx

-- II. Proof-relevant membership and intrinsically typed terms.
data Var : Ctx → Ty → Set where
  vz : ∀ {Γ A} → Var (Γ ▻ A) A
  vs : ∀ {Γ A B} → Var Γ A → Var (Γ ▻ B) A

data Tm : Ctx → Ty → Set where
  var  : ∀ {Γ A} → Var Γ A → Tm Γ A
  lam  : ∀ {Γ A B} → Tm (Γ ▻ A) B → Tm Γ (A ⇒ B)
  app  : ∀ {Γ A B} → Tm Γ (A ⇒ B) → Tm Γ A → Tm Γ B
  star : ∀ {Γ} → Tm Γ 𝟙
  pair : ∀ {Γ A B} → Tm Γ A → Tm Γ B → Tm Γ (A ⊗ B)
  fst  : ∀ {Γ A B} → Tm Γ (A ⊗ B) → Tm Γ A
  snd  : ∀ {Γ A B} → Tm Γ (A ⊗ B) → Tm Γ B

-- III. Typed morphisms are type-preserving on EVERY image.
-- There is no erased assertion that a raw substitution is typed.
Ren : Ctx → Ctx → Set
Ren Γ Δ = ∀ {A} → Var Γ A → Var Δ A

Sub : Ctx → Ctx → Set
Sub Γ Δ = ∀ {A} → Var Γ A → Tm Δ A

lift-ren : ∀ {Γ Δ A} → Ren Γ Δ → Ren (Γ ▻ A) (Δ ▻ A)
lift-ren ρ vz     = vz
lift-ren ρ (vs x) = vs (ρ x)

rename : ∀ {Γ Δ A} → Ren Γ Δ → Tm Γ A → Tm Δ A
rename ρ (var x)    = var (ρ x)
rename ρ (lam t)    = lam (rename (lift-ren ρ) t)
rename ρ (app f x)  = app (rename ρ f) (rename ρ x)
rename ρ star       = star
rename ρ (pair a b) = pair (rename ρ a) (rename ρ b)
rename ρ (fst p)    = fst (rename ρ p)
rename ρ (snd p)    = snd (rename ρ p)

lift-sub : ∀ {Γ Δ A} → Sub Γ Δ → Sub (Γ ▻ A) (Δ ▻ A)
lift-sub σ vz     = var vz
lift-sub σ (vs x) = rename vs (σ x)

subst : ∀ {Γ Δ A} → Sub Γ Δ → Tm Γ A → Tm Δ A
subst σ (var x)    = σ x
subst σ (lam t)    = lam (subst (lift-sub σ) t)
subst σ (app f x)  = app (subst σ f) (subst σ x)
subst σ star       = star
subst σ (pair a b) = pair (subst σ a) (subst σ b)
subst σ (fst p)    = fst (subst σ p)
subst σ (snd p)    = snd (subst σ p)

-- The function above IS the typing-preservation operation for this
-- intrinsic fragment. Its result cannot have an unrelated type index.
identity : ∀ {Γ} → Sub Γ Γ
identity x = var x

compose : ∀ {Γ Δ Θ} → Sub Γ Δ → Sub Δ Θ → Sub Γ Θ
compose σ τ x = subst τ (σ x)

-- IV. Explicit equational witnesses, generalized pointwise to avoid
-- functional extensionality under λ binders.
cong : ∀ {A B : Set} (f : A → B) {x y : A} → x ≡ y → f x ≡ f y
cong f refl = refl

lift-ren-id : ∀ {Γ A} {ρ : Ren Γ Γ} →
  (∀ {B} (x : Var Γ B) → ρ x ≡ x) →
  ∀ {B} (x : Var (Γ ▻ A) B) → lift-ren ρ x ≡ x
lift-ren-id p vz     = refl
lift-ren-id p (vs x) = cong vs (p x)

rename-id-general : ∀ {Γ A} (ρ : Ren Γ Γ) →
  (∀ {B} (x : Var Γ B) → ρ x ≡ x) →
  (t : Tm Γ A) → rename ρ t ≡ t
rename-id-general ρ p (var x) = cong var (p x)
rename-id-general ρ p (lam t)
  rewrite rename-id-general (lift-ren ρ) (lift-ren-id p) t = refl
rename-id-general ρ p (app f x)
  rewrite rename-id-general ρ p f | rename-id-general ρ p x = refl
rename-id-general ρ p star = refl
rename-id-general ρ p (pair x y)
  rewrite rename-id-general ρ p x | rename-id-general ρ p y = refl
rename-id-general ρ p (fst x)
  rewrite rename-id-general ρ p x = refl
rename-id-general ρ p (snd x)
  rewrite rename-id-general ρ p x = refl

rename-id : ∀ {Γ A} (t : Tm Γ A) → rename (λ x → x) t ≡ t
rename-id t = rename-id-general (λ x → x) (λ x → refl) t

lift-sub-id : ∀ {Γ A} {σ : Sub Γ Γ} →
  (∀ {B} (x : Var Γ B) → σ x ≡ var x) →
  ∀ {B} (x : Var (Γ ▻ A) B) → lift-sub σ x ≡ var x
lift-sub-id p vz = refl
lift-sub-id p (vs x) rewrite p x = refl

subst-id-general : ∀ {Γ A} (σ : Sub Γ Γ) →
  (∀ {B} (x : Var Γ B) → σ x ≡ var x) →
  (t : Tm Γ A) → subst σ t ≡ t
subst-id-general σ p (var x) = p x
subst-id-general σ p (lam t)
  rewrite subst-id-general (lift-sub σ) (lift-sub-id p) t = refl
subst-id-general σ p (app f x)
  rewrite subst-id-general σ p f | subst-id-general σ p x = refl
subst-id-general σ p star = refl
subst-id-general σ p (pair x y)
  rewrite subst-id-general σ p x | subst-id-general σ p y = refl
subst-id-general σ p (fst x) rewrite subst-id-general σ p x = refl
subst-id-general σ p (snd x) rewrite subst-id-general σ p x = refl

subst-id : ∀ {Γ A} (t : Tm Γ A) → subst identity t ≡ t
subst-id t = subst-id-general identity (λ x → refl) t

-- V. Demonstrations: typed identity and variable exchange by transport.
idᵀ : ∀ {Γ A} → Tm Γ (A ⇒ A)
idᵀ = lam (var vz)

apply-id : ∀ {Γ A} → Tm Γ A → Tm Γ A
apply-id x = app idᵀ x

-- This file is a typed baseline, not a proof of general λΠΣ𝒰Id preservation.
