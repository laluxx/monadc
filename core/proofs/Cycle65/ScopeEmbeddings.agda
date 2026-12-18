{-# OPTIONS --safe --without-K #-}
module Cycle65.ScopeEmbeddings where

open import Agda.Builtin.Nat using (Nat; zero; suc)
open import Agda.Builtin.Equality using (_≡_; refl)

-- A mechanical candidate for the pointwise category of Fin-indexed maps.
-- This is self-contained; it does not claim to prove the Monad C++ kernel.
data Fin : Nat → Set where
  fzero : {n : Nat} → Fin (suc n)
  fsuc  : {n : Nat} → Fin n → Fin (suc n)

Ren : Nat → Nat → Set
Ren m n = Fin m → Fin n

id : {n : Nat} → Ren n n
id i = i

_∘_ : {l m n : Nat} → Ren m n → Ren l m → Ren l n
(ρ ∘ σ) i = ρ (σ i)

left-identity : {m n : Nat} → (ρ : Ren m n) → (i : Fin m) → (id ∘ ρ) i ≡ ρ i
left-identity ρ i = refl

right-identity : {m n : Nat} → (ρ : Ren m n) → (i : Fin m) → (ρ ∘ id) i ≡ ρ i
right-identity ρ i = refl

associative : {k l m n : Nat} → (ρ : Ren m n) → (σ : Ren l m) →
  (τ : Ren k l) → (i : Fin k) →
  ((ρ ∘ σ) ∘ τ) i ≡ (ρ ∘ (σ ∘ τ)) i
associative ρ σ τ i = refl

lift : {m n : Nat} → Ren m n → Ren (suc m) (suc n)
lift ρ fzero = fzero
lift ρ (fsuc i) = fsuc (ρ i)

lift-id : {n : Nat} → (i : Fin (suc n)) → lift id i ≡ i
lift-id fzero = refl
lift-id (fsuc _) = refl

lift-compose : {k m n : Nat} → (ρ : Ren m n) → (σ : Ren k m) →
  (i : Fin (suc k)) →
  lift (ρ ∘ σ) i ≡ (lift ρ ∘ lift σ) i
lift-compose ρ σ fzero = refl
lift-compose ρ σ (fsuc i) = refl
