{-# OPTIONS --safe --without-K #-}
module Cycle64.DependentSemanticPreservation where

-- Semantic reindexing: dependent types are pulled back along environment
-- maps; neither their inhabitants nor their fibre indices are erased.
-- This is an independent Set-valued model, not a proof of native HIR soundness.

open import Agda.Primitive using (Level; _⊔_; lsuc)
open import Agda.Builtin.Equality using (_≡_; refl)

private
  variable
    γ δ θ α β : Level
    Γ : Set γ
    Δ : Set δ
    Θ : Set θ

record Σ {α β : Level} (A : Set α) (B : A → Set β) : Set (α ⊔ β) where
  constructor _,_
  field
    fst : A
    snd : B fst
open Σ public

Family : {γ : Level} (Γ : Set γ) (α : Level) → Set (γ ⊔ lsuc α)
Family Γ α = Γ → Set α

Section : {γ α : Level} (Γ : Set γ) → (Γ → Set α) → Set (γ ⊔ α)
Section Γ A = (ρ : Γ) → A ρ

reindex : {Γ : Set γ} {Δ : Set δ} {A : Γ → Set α} →
          (σ : Δ → Γ) → Section Γ A → Section Δ (λ δ₀ → A (σ δ₀))
reindex σ s δ₀ = s (σ δ₀)

identity : {Γ : Set γ} → Γ → Γ
identity ρ = ρ

compose : {Γ : Set γ} {Δ : Set δ} {Θ : Set θ} →
          (Δ → Γ) → (Θ → Δ) → Θ → Γ
compose σ τ ρ = σ (τ ρ)

reindex-id : {Γ : Set γ} {A : Γ → Set α} →
             (s : Section Γ A) (ρ : Γ) →
             reindex identity s ρ ≡ s ρ
reindex-id s ρ = refl

reindex-compose : {Γ : Set γ} {Δ : Set δ} {Θ : Set θ}
                  {A : Γ → Set α} →
                  (σ : Δ → Γ) (τ : Θ → Δ)
                  (s : Section Γ A) (ρ : Θ) →
                  reindex τ (reindex σ s) ρ ≡ reindex (compose σ τ) s ρ
reindex-compose σ τ s ρ = refl

-- Dependent Σ-pairs remain in the correct *instantiated* fibre.
Σ-family : {Γ : Set γ} →
           (A : Γ → Set α) → ((ρ : Γ) → A ρ → Set β) → Γ → Set (α ⊔ β)
Σ-family A B ρ = Σ (A ρ) (B ρ)

Σ-reindex : {Γ : Set γ} {Δ : Set δ}
            {A : Γ → Set α} {B : (ρ : Γ) → A ρ → Set β} →
            (σ : Δ → Γ) → Section Γ (Σ-family A B) →
            Section Δ (Σ-family (λ δ₀ → A (σ δ₀))
                       (λ δ₀ a → B (σ δ₀) a))
Σ-reindex σ s δ₀ = s (σ δ₀)

Σ-reindex-fst : {Γ : Set γ} {Δ : Set δ}
                {A : Γ → Set α} {B : (ρ : Γ) → A ρ → Set β} →
                (σ : Δ → Γ) (s : Section Γ (Σ-family A B)) (ρ : Δ) →
                fst (Σ-reindex σ s ρ) ≡ fst (s (σ ρ))
Σ-reindex-fst σ s ρ = refl

-- The analogous dependent Π/section interpretation does not coerce a
-- fibre over σ ρ into a fibre over ρ.
Π-family : {Γ : Set γ} →
           (A : Γ → Set α) → ((ρ : Γ) → A ρ → Set β) → Γ → Set (α ⊔ β)
Π-family A B ρ = (x : A ρ) → B ρ x

Π-reindex : {Γ : Set γ} {Δ : Set δ}
            {A : Γ → Set α} {B : (ρ : Γ) → A ρ → Set β} →
            (σ : Δ → Γ) → Section Γ (Π-family A B) →
            Section Δ (Π-family (λ ρ → A (σ ρ)) (λ ρ a → B (σ ρ) a))
Π-reindex σ s δ₀ x = s (σ δ₀) x

-- Equality elimination maintains dependence on BOTH endpoint and path.
J : {A : Set α} {x : A} →
    (P : (y : A) → x ≡ y → Set β) →
    P x refl → (y : A) (p : x ≡ y) → P y p
J P base ._ refl = base

J-β : {A : Set α} {x : A} →
      (P : (y : A) → x ≡ y → Set β) (base : P x refl) →
      J P base x refl ≡ base
J-β P base = refl
