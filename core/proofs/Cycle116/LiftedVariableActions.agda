{-# OPTIONS --safe --without-K #-}

module Cycle116.LiftedVariableActions where

open import Agda.Builtin.Nat using (Nat; zero; suc)
open import Agda.Builtin.Equality using (_≡_; refl)

-- A model of the finite-variable action used by ContextMorphisms.mon.
-- This proves the local lifting laws, not that Monad source typechecks,
-- full term substitution preserves typing, or the compiler is sound.

data Fin : Nat → Set where
  fzero : ∀ {n} → Fin (suc n)
  fsuc : ∀ {n} → Fin n → Fin (suc n)

lift : ∀ {n m} → (Fin n → Fin m) → Fin (suc n) → Fin (suc m)
lift ρ fzero = fzero
lift ρ (fsuc i) = fsuc (ρ i)

lift² : ∀ {n m} → (Fin n → Fin m) → Fin (suc (suc n)) → Fin (suc (suc m))
lift² ρ = lift (lift ρ)

cong : ∀ {A B : Set} (f : A → B) {x y} → x ≡ y → f x ≡ f y
cong f refl = refl

lift-fixes-local : ∀ {n m} (ρ : Fin n → Fin m) → lift ρ fzero ≡ fzero
lift-fixes-local ρ = refl

lift²-fixes-path : ∀ {n m} (ρ : Fin n → Fin m) → lift² ρ fzero ≡ fzero
lift²-fixes-path ρ = refl

lift²-fixes-endpoint : ∀ {n m} (ρ : Fin n → Fin m) →
  lift² ρ (fsuc fzero) ≡ fsuc fzero
lift²-fixes-endpoint ρ = refl

lift²-transports-outer : ∀ {n m} (ρ : Fin n → Fin m) (i : Fin n) →
  lift² ρ (fsuc (fsuc i)) ≡ fsuc (fsuc (ρ i))
lift²-transports-outer ρ i = refl

lift-compose : ∀ {n m k} (ρ : Fin n → Fin m) (τ : Fin m → Fin k)
  (i : Fin (suc n)) → lift (λ j → τ (ρ j)) i ≡ lift τ (lift ρ i)
lift-compose ρ τ fzero = refl
lift-compose ρ τ (fsuc i) = refl

lift²-compose : ∀ {n m k} (ρ : Fin n → Fin m) (τ : Fin m → Fin k)
  (i : Fin (suc (suc n))) → lift² (λ j → τ (ρ j)) i ≡ lift² τ (lift² ρ i)
lift²-compose ρ τ fzero = refl
lift²-compose ρ τ (fsuc fzero) = refl
lift²-compose ρ τ (fsuc (fsuc i)) = refl

lift-pointwise : ∀ {n m} (ρ τ : Fin n → Fin m) →
  (∀ i → ρ i ≡ τ i) → ∀ i → lift ρ i ≡ lift τ i
lift-pointwise ρ τ equal fzero = refl
lift-pointwise ρ τ equal (fsuc i) = cong fsuc (equal i)

-- Pointwise evidence is sufficient; function extensionality is unnecessary.
lift²-pointwise : ∀ {n m} (ρ τ : Fin n → Fin m) →
  (∀ i → ρ i ≡ τ i) → ∀ i → lift² ρ i ≡ lift² τ i
lift²-pointwise ρ τ equal = lift-pointwise (lift ρ) (lift τ)
  (lift-pointwise ρ τ equal)
