-- Cycle 59: constructive scoped renaming fusion for a small lambda spine.
-- Mechanization CANDIDATE: not checked here (Agda is unavailable).
-- This theorem is intentionally smaller than dependent typing preservation.
module Cycle59.ScopedRenaming where

open import Agda.Builtin.Nat using (Nat; zero; suc)
open import Agda.Builtin.Equality using (_≡_; refl)

cong : ∀ {a b : Set} {x y : a} → (f : a → b) → x ≡ y → f x ≡ f y
cong f refl = refl

cong₂ : ∀ {a b c : Set} {x x′ : a} {y y′ : b} →
        (f : a → b → c) → x ≡ x′ → y ≡ y′ → f x y ≡ f x′ y′
cong₂ f refl refl = refl

trans : ∀ {a : Set} {x y z : a} → x ≡ y → y ≡ z → x ≡ z
trans refl q = q

sym : ∀ {a : Set} {x y : a} → x ≡ y → y ≡ x
sym refl = refl

data Fin : Nat → Set where
  fzero : ∀ {n} → Fin (suc n)
  fsuc  : ∀ {n} → Fin n → Fin (suc n)

Ren : Nat → Nat → Set
Ren n m = Fin n → Fin m

idR : ∀ {n} → Ren n n
idR x = x

_∘_ : ∀ {n m l} → Ren m l → Ren n m → Ren n l
(ρ ∘ σ) x = ρ (σ x)

lift : ∀ {n m} → Ren n m → Ren (suc n) (suc m)
lift ρ fzero    = fzero
lift ρ (fsuc x) = fsuc (ρ x)

lift-id : ∀ {n} (x : Fin (suc n)) → lift idR x ≡ x
lift-id fzero    = refl
lift-id (fsuc x) = refl

lift-compose : ∀ {n m l} (σ : Ren n m) (τ : Ren m l)
               (x : Fin (suc n)) → lift (τ ∘ σ) x ≡ (lift τ ∘ lift σ) x
lift-compose σ τ fzero    = refl
lift-compose σ τ (fsuc x) = refl

data Term : Nat → Set where
  var : ∀ {n} → Fin n → Term n
  app : ∀ {n} → Term n → Term n → Term n
  lam : ∀ {n} → Term (suc n) → Term n
  pi  : ∀ {n} → Term n → Term (suc n) → Term n
  sigma : ∀ {n} → Term n → Term (suc n) → Term n

rename : ∀ {n m} → Ren n m → Term n → Term m
rename ρ (var x) = var (ρ x)
rename ρ (app f a) = app (rename ρ f) (rename ρ a)
rename ρ (lam t) = lam (rename (lift ρ) t)
rename ρ (pi a b) = pi (rename ρ a) (rename (lift ρ) b)
rename ρ (sigma a b) = sigma (rename ρ a) (rename (lift ρ) b)

lift-cong : ∀ {n m} {ρ σ : Ren n m} →
  ((x : Fin n) → ρ x ≡ σ x) →
  ((x : Fin (suc n)) → lift ρ x ≡ lift σ x)
lift-cong p fzero = refl
lift-cong p (fsuc x) = cong fsuc (p x)

rename-cong : ∀ {n m} {ρ σ : Ren n m} →
  ((x : Fin n) → ρ x ≡ σ x) → (t : Term n) → rename ρ t ≡ rename σ t
rename-cong p (var x) = cong var (p x)
rename-cong p (app f a) = cong₂ app (rename-cong p f) (rename-cong p a)
rename-cong p (lam t) = cong lam (rename-cong (lift-cong p) t)
rename-cong p (pi a b) = cong₂ pi (rename-cong p a) (rename-cong (lift-cong p) b)
rename-cong p (sigma a b) = cong₂ sigma (rename-cong p a) (rename-cong (lift-cong p) b)

rename-id : ∀ {n} (t : Term n) → rename idR t ≡ t
rename-id (var x) = refl
rename-id (app f a) = cong₂ app (rename-id f) (rename-id a)
rename-id (lam t) = cong lam (trans (rename-cong lift-id t) (rename-id t))
rename-id (pi a b) = cong₂ pi (rename-id a) (trans (rename-cong lift-id b) (rename-id b))
rename-id (sigma a b) = cong₂ sigma (rename-id a) (trans (rename-cong lift-id b) (rename-id b))

-- Fusion does not need function extensionality: use pointwise congruence.
rename-compose : ∀ {n m l} (σ : Ren n m) (τ : Ren m l) (t : Term n) →
                 rename τ (rename σ t) ≡ rename (τ ∘ σ) t
rename-compose σ τ (var x) = refl
rename-compose σ τ (app f a) =
  cong₂ app (rename-compose σ τ f) (rename-compose σ τ a)
rename-compose σ τ (lam t) =
  cong lam (trans (rename-compose (lift σ) (lift τ) t)
                    (rename-cong (λ x → sym (lift-compose σ τ x)) t))
rename-compose σ τ (pi a b) =
  cong₂ pi (rename-compose σ τ a)
            (trans (rename-compose (lift σ) (lift τ) b)
                   (rename-cong (λ x → sym (lift-compose σ τ x)) b))
rename-compose σ τ (sigma a b) =
  cong₂ sigma (rename-compose σ τ a)
            (trans (rename-compose (lift σ) (lift τ) b)
                   (rename-cong (λ x → sym (lift-compose σ τ x)) b))
