{-# OPTIONS --safe --without-K #-}

module Cycle119.ScopedLevelAction where

open import Agda.Builtin.Nat using (Nat; zero; suc)
open import Agda.Builtin.Equality using (_≡_; refl)

-- A finite-scope model of the level action. This is not a proof about
-- Monad execution, named lookup, solver completeness or kernel typing.

variable p m q n : Nat

data Fin : Nat → Set where
  fz : Fin (suc n)
  fs : Fin n → Fin (suc n)

data Level (p m : Nat) : Set where
  ℓzero : Level p m
  rigid : Fin p → Level p m
  hole  : Fin m → Level p m
  ℓsuc  : Level p m → Level p m
  _⊔_   : Level p m → Level p m → Level p m

Val : Nat → Set
Val n = Fin n → Nat

empty : Val zero
empty ()

_⊔ℕ_ : Nat → Nat → Nat
zero ⊔ℕ b = b
suc a ⊔ℕ zero = suc a
suc a ⊔ℕ suc b = suc (a ⊔ℕ b)

⟦_⟧ : Level p m → Val p → Val m → Nat
⟦ ℓzero ⟧ ρ μ = zero
⟦ rigid i ⟧ ρ μ = ρ i
⟦ hole i ⟧ ρ μ = μ i
⟦ ℓsuc a ⟧ ρ μ = suc (⟦ a ⟧ ρ μ)
⟦ a ⊔ b ⟧ ρ μ = ⟦ a ⟧ ρ μ ⊔ℕ ⟦ b ⟧ ρ μ

cong : ∀ {A B : Set} {x y : A} → (f : A → B) → x ≡ y → f x ≡ f y
cong f refl = refl

cong₂ : ∀ {A B C : Set} {x y : A} {u v : B} →
  (f : A → B → C) → x ≡ y → u ≡ v → f x u ≡ f y v
cong₂ f refl refl = refl

trans : ∀ {A : Set} {x y z : A} → x ≡ y → y ≡ z → x ≡ z
trans refl q = q

act : (Fin p → Level q n) → (Fin m → Level q n) → Level p m → Level q n
act σ τ ℓzero = ℓzero
act σ τ (rigid i) = σ i
act σ τ (hole i) = τ i
act σ τ (ℓsuc a) = ℓsuc (act σ τ a)
act σ τ (a ⊔ b) = act σ τ a ⊔ act σ τ b

act-sound : (σ : Fin p → Level q n) (τ : Fin m → Level q n)
  (a : Level p m) (ρ : Val q) (μ : Val n) →
  ⟦ act σ τ a ⟧ ρ μ ≡ ⟦ a ⟧ (λ i → ⟦ σ i ⟧ ρ μ) (λ i → ⟦ τ i ⟧ ρ μ)
act-sound σ τ ℓzero ρ μ = refl
act-sound σ τ (rigid i) ρ μ = refl
act-sound σ τ (hole i) ρ μ = refl
act-sound σ τ (ℓsuc a) ρ μ = cong suc (act-sound σ τ a ρ μ)
act-sound σ τ (a ⊔ b) ρ μ =
  cong₂ _⊔ℕ_ (act-sound σ τ a ρ μ) (act-sound σ τ b ρ μ)

valuation-congruence : (a : Level p m) (ρ ρ′ : Val p) (μ μ′ : Val m) →
  (∀ i → ρ i ≡ ρ′ i) → (∀ i → μ i ≡ μ′ i) → ⟦ a ⟧ ρ μ ≡ ⟦ a ⟧ ρ′ μ′
valuation-congruence ℓzero ρ ρ′ μ μ′ r h = refl
valuation-congruence (rigid i) ρ ρ′ μ μ′ r h = r i
valuation-congruence (hole i) ρ ρ′ μ μ′ r h = h i
valuation-congruence (ℓsuc a) ρ ρ′ μ μ′ r h =
  cong suc (valuation-congruence a ρ ρ′ μ μ′ r h)
valuation-congruence (a ⊔ b) ρ ρ′ μ μ′ r h =
  cong₂ _⊔ℕ_ (valuation-congruence a ρ ρ′ μ μ′ r h)
               (valuation-congruence b ρ ρ′ μ μ′ r h)

numeral : Nat → Level zero zero
numeral zero = ℓzero
numeral (suc n) = ℓsuc (numeral n)

numeral-sound : ∀ n → ⟦ numeral n ⟧ empty empty ≡ n
numeral-sound zero = refl
numeral-sound (suc n) = cong suc (numeral-sound n)

no-holes : Fin zero → Level zero zero
no-holes ()

close-rigid : Val p → Level p zero → Level zero zero
close-rigid ρ = act (λ i → numeral (ρ i)) no-holes

close-rigid-sound : (ρ : Val p) (a : Level p zero) →
  ⟦ close-rigid ρ a ⟧ empty empty ≡ ⟦ a ⟧ ρ empty
close-rigid-sound ρ a =
  trans (act-sound (λ i → numeral (ρ i)) no-holes a empty empty)
    (valuation-congruence a _ ρ _ empty (λ i → numeral-sound (ρ i)) (λ ()))

-- Meta images have zero flexible variables. The type itself excludes a
-- flexible cycle; scope restrictions are represented by finite domains.
close : Val p → (Fin m → Level p zero) → Level p m → Level zero zero
close ρ τ = act (λ i → numeral (ρ i)) (λ i → close-rigid ρ (τ i))

close-sound : (ρ : Val p) (τ : Fin m → Level p zero) (a : Level p m) →
  ⟦ close ρ τ a ⟧ empty empty ≡ ⟦ a ⟧ ρ (λ i → ⟦ τ i ⟧ ρ empty)
close-sound ρ τ a =
  trans (act-sound (λ i → numeral (ρ i)) (λ i → close-rigid ρ (τ i)) a empty empty)
    (valuation-congruence a _ ρ _ (λ i → ⟦ τ i ⟧ ρ empty)
      (λ i → numeral-sound (ρ i)) (λ i → close-rigid-sound ρ (τ i)))
