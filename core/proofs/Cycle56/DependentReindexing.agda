{-# OPTIONS --safe --without-K #-}
module Cycle56.DependentReindexing where

open import Agda.Builtin.Nat using (Nat; zero; suc)
open import Agda.Builtin.Equality using (_≡_; refl)

-- Mechanization CANDIDATE: the complete scoped RENAMING fragment.
-- This is structurally inductive, uses no postulates, no K, and does not
-- claim the term-substitution theorem for Π/Σ/Id/J or native monadc.
-- It establishes actual constructor-sensitive binder reindexing laws.

data Fin : Nat → Set where
  fzero : ∀ {n} → Fin (suc n)
  fsuc  : ∀ {n} → Fin n → Fin (suc n)

Renaming : Nat → Nat → Set
Renaming n m = Fin n → Fin m

id-ren : ∀ {n} → Renaming n n
id-ren x = x

infixr 9 _∘_
_∘_ : ∀ {n m k} → Renaming m k → Renaming n m → Renaming n k
(τ ∘ σ) x = τ (σ x)

lift : ∀ {n m} → Renaming n m → Renaming (suc n) (suc m)
lift σ fzero = fzero
lift σ (fsuc x) = fsuc (σ x)

data Term (n : Nat) : Set where
  var : Fin n → Term n
  app : Term n → Term n → Term n
  lam : Term (suc n) → Term n
  unit : Term n

rename : ∀ {n m} → Renaming n m → Term n → Term m
rename σ (var x) = var (σ x)
rename σ (app f a) = app (rename σ f) (rename σ a)
rename σ (lam body) = lam (rename (lift σ) body)
rename σ unit = unit

cong : ∀ {A B : Set} (f : A → B) {x y : A} → x ≡ y → f x ≡ f y
cong f refl = refl

cong₂ : ∀ {A B C : Set} (f : A → B → C) {x y : A} {u v : B} →
        x ≡ y → u ≡ v → f x u ≡ f y v
cong₂ f refl refl = refl

trans : ∀ {A : Set} {x y z : A} → x ≡ y → y ≡ z → x ≡ z
trans refl refl = refl

lift-id : ∀ {n} (i : Fin (suc n)) → lift id-ren i ≡ i
lift-id fzero = refl
lift-id (fsuc x) = refl

lift-composes : ∀ {n m k} (σ : Renaming n m) (τ : Renaming m k)
                (i : Fin (suc n)) →
                lift τ (lift σ i) ≡ lift (τ ∘ σ) i
lift-composes σ τ fzero = refl
lift-composes σ τ (fsuc x) = refl

rename-ext : ∀ {n m} {σ τ : Renaming n m} →
             ((i : Fin n) → σ i ≡ τ i) → (t : Term n) →
             rename σ t ≡ rename τ t
rename-ext eq (var i) = cong var (eq i)
rename-ext eq (app f a) = cong₂ app (rename-ext eq f) (rename-ext eq a)
rename-ext eq (lam body) = cong lam (rename-ext (lift-eq eq) body)
  where
    lift-eq : ∀ {n m} {σ τ : Renaming n m} →
              ((i : Fin n) → σ i ≡ τ i) →
              (j : Fin (suc n)) → lift σ j ≡ lift τ j
    lift-eq p fzero = refl
    lift-eq p (fsuc j) = cong fsuc (p j)
rename-ext eq unit = refl

rename-identity : ∀ {n} (t : Term n) → rename id-ren t ≡ t
rename-identity (var x) = refl
rename-identity (app f a) = cong₂ app (rename-identity f) (rename-identity a)
rename-identity (lam body) =
  trans (cong lam (rename-ext lift-id body)) (cong lam (rename-identity body))
rename-identity unit = refl

rename-fusion : ∀ {n m k} (σ : Renaming n m) (τ : Renaming m k)
                (t : Term n) →
                rename τ (rename σ t) ≡ rename (τ ∘ σ) t
rename-fusion σ τ (var i) = refl
rename-fusion σ τ (app f a) =
  cong₂ app (rename-fusion σ τ f) (rename-fusion σ τ a)
rename-fusion σ τ (lam body) =
  trans (cong lam (rename-fusion (lift σ) (lift τ) body))
        (cong lam (rename-ext (lift-composes σ τ) body))
rename-fusion σ τ unit = refl

-- The context category's identity and associativity hold POINTWISE without
-- assuming function extensionality.  These are equations of morphism action.
category-left : ∀ {n m} (σ : Renaming n m) (i : Fin n) →
                (id-ren ∘ σ) i ≡ σ i
category-left σ i = refl

category-right : ∀ {n m} (σ : Renaming n m) (i : Fin n) →
                 (σ ∘ id-ren) i ≡ σ i
category-right σ i = refl

category-associativity : ∀ {n m k l} (σ : Renaming n m)
                         (τ : Renaming m k) (υ : Renaming k l) (i : Fin n) →
                         ((υ ∘ τ) ∘ σ) i ≡ (υ ∘ (τ ∘ σ)) i
category-associativity σ τ υ i = refl

-- Deferred: genuine dependent substitution (not just renaming) under
-- Π, Σ, equality eliminator J, universes, and η/erasure restrictions.
