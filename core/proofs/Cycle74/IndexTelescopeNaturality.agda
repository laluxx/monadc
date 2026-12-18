{-# OPTIONS --safe --without-K #-}
module Cycle74.IndexTelescopeNaturality where

open import Agda.Builtin.Nat      using (Nat; zero; suc)
open import Agda.Builtin.Equality using (_≡_; refl)

-- A deliberately small, executable piece of the required metatheory.
-- It proves scope-indexed index-telescope arity preservation under an
-- arbitrary simultaneous substitution, including extension under binders.
-- It does NOT prove typing preservation, constructor injectivity, or UIP.

data Fin : Nat → Set where
  fzero : ∀ {n} → Fin (suc n)
  fsuc  : ∀ {n} → Fin n → Fin (suc n)

data Term (n : Nat) : Set where
  var  : Fin n → Term n
  glob : Nat → Term n
  app  : Term n → Term n → Term n
  pi   : Term n → Term (suc n) → Term n

Sub : Nat → Nat → Set
Sub n m = Fin n → Term m

rename : ∀ {n m} → (Fin n → Fin m) → Term n → Term m
rename ρ (var i) = var (ρ i)
rename ρ (glob id) = glob id
rename ρ (app f a) = app (rename ρ f) (rename ρ a)
rename ρ (pi A B) = pi (rename ρ A) (rename (liftRen ρ) B)
  where
    liftRen : ∀ {n m} → (Fin n → Fin m) → Fin (suc n) → Fin (suc m)
    liftRen ρ fzero = fzero
    liftRen ρ (fsuc i) = fsuc (ρ i)

weaken : ∀ {n} → Term n → Term (suc n)
weaken = rename fsuc

liftSub : ∀ {n m} → Sub n m → Sub (suc n) (suc m)
liftSub σ fzero = var fzero
liftSub σ (fsuc i) = weaken (σ i)

sub : ∀ {n m} → Sub n m → Term n → Term m
sub σ (var i) = σ i
sub σ (glob id) = glob id
sub σ (app f a) = app (sub σ f) (sub σ a)
sub σ (pi A B) = pi (sub σ A) (sub (liftSub σ) B)

data Indices (n : Nat) : Set where
  done : Indices n
  bind : Term n → Indices (suc n) → Indices n

mapIndices : ∀ {n m} → Sub n m → Indices n → Indices m
mapIndices σ done = done
mapIndices σ (bind A Δ) = bind (sub σ A) (mapIndices (liftSub σ) Δ)

arity : ∀ {n} → Indices n → Nat
arity done = zero
arity (bind _ Δ) = suc (arity Δ)

cong : ∀ {A B : Set} (f : A → B) {x y : A} → x ≡ y → f x ≡ f y
cong f refl = refl

arity-map : ∀ {n m} (σ : Sub n m) (Δ : Indices n) →
            arity (mapIndices σ Δ) ≡ arity Δ
arity-map σ done = refl
arity-map σ (bind A Δ) = cong suc (arity-map (liftSub σ) Δ)

-- Constructor origins are nominal, hence untouched by local substitutions.
data Constructor (n : Nat) : Set where
  returns : Nat → Term n → Constructor n
  takes   : Term n → Constructor (suc n) → Constructor n

origin : ∀ {n} → Constructor n → Nat
origin (returns id _) = id
origin (takes _ rest) = origin rest

mapConstructor : ∀ {n m} → Sub n m → Constructor n → Constructor m
mapConstructor σ (returns id t) = returns id (sub σ t)
mapConstructor σ (takes A rest) =
  takes (sub σ A) (mapConstructor (liftSub σ) rest)

origin-map : ∀ {n m} (σ : Sub n m) (c : Constructor n) →
             origin (mapConstructor σ c) ≡ origin c
origin-map σ (returns _ _) = refl
origin-map σ (takes _ rest) = origin-map (liftSub σ) rest
