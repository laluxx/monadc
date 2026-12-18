{-# OPTIONS --safe --without-K #-}
module Cycle125.DependentInstances where

-- Semantic dependent maps and one selected solution instance.
-- This is not a refinement proof of Monad syntax, checker or compiler.
open import Agda.Primitive using (Level; _⊔_)
open import Agda.Builtin.Sigma using (Σ; _,_; fst; snd)
open import Agda.Builtin.Equality using (_≡_; refl)

-- A semantic map sends a target environment to its original environment.
Sub : ∀ {g d : Level} → Set g → Set d → Set (g ⊔ d)
Sub Γ Δ = Δ → Γ

instantiate : ∀ {g d a : Level} {Γ : Set g} {Δ : Set d} {A : Γ → Set a} →
  (σ : Sub Γ Δ) → ((δ : Δ) → A (σ δ)) → Sub (Σ Γ A) Δ
instantiate σ image δ = σ δ , image δ

retain : ∀ {g d a : Level} {Γ : Set g} {Δ : Set d} {A : Γ → Set a} →
  (σ : Sub Γ Δ) → Sub (Σ Γ A) (Σ Δ (λ δ → A (σ δ)))
retain σ (δ , x) = σ δ , x

-- The image's type is A(σ δ), not the original uninstantiated domain A.
instantiated-domain : ∀ {g d a : Level} {Γ : Set g} {Δ : Set d} {A : Γ → Set a}
  (σ : Sub Γ Δ) (image : (δ : Δ) → A (σ δ)) (δ : Δ) →
  snd (instantiate {A = A} σ image δ) ≡ image δ
instantiated-domain σ image δ = refl

retained-old-images : ∀ {g d a : Level} {Γ : Set g} {Δ : Set d} {A : Γ → Set a}
  (σ : Sub Γ Δ) (δ : Δ) (x : A (σ δ)) →
  fst (retain {A = A} σ (δ , x)) ≡ σ δ
retained-old-images σ δ x = refl

compose : ∀ {g d e : Level} {Γ : Set g} {Δ : Set d} {Θ : Set e} → Sub Γ Δ → Sub Δ Θ → Sub Γ Θ
compose σ τ θ = σ (τ θ)

composition-law : ∀ {g d e a : Level} {Γ : Set g} {Δ : Set d} {Θ : Set e} {A : Γ → Set a}
  (σ : Sub Γ Δ) (τ : Sub Δ Θ) (image : (δ : Δ) → A (σ δ)) (θ : Θ) →
  compose (instantiate {A = A} σ image) τ θ ≡ instantiate {A = A} (compose σ τ) (λ x → image (τ x)) θ
composition-law σ τ image θ = refl

-- Later equations depend on ACTUAL earlier proof images. Choosing all three
-- witnesses is a solution instance; no theorem says all loop proofs are refl.
record DependentInstance {ℓ : Level} {A : Set ℓ} (a : A) : Set ℓ where
  constructor selected
  field
    value : A
    equation : value ≡ a
    loop : equation ≡ equation
    selected-loop : loop ≡ refl
open DependentInstance

canonical : ∀ {ℓ : Level} {A : Set ℓ} (a : A) → DependentInstance a
canonical a = selected a refl refl refl

original-fibre : ∀ {ℓ : Level} {A : Set ℓ} (a : A) → value (canonical a) ≡ a
original-fibre a = refl

actual-proof-image : ∀ {ℓ : Level} {A : Set ℓ} (a : A) → equation (canonical a) ≡ refl
actual-proof-image a = refl

-- No backward map/equivalence or generic UIP/K inhabitant is asserted.
