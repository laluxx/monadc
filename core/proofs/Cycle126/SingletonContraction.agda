{-# OPTIONS --safe --without-K #-}
module Cycle126.SingletonContraction where

-- ICFP 2016 solution rule (19), NOT deletion rule (20).
-- A semantic theorem; does not establish that the Monad AST encodes it
-- or that the native Monad checker accepts the corresponding J term.

open import Agda.Primitive using (Level; _⊔_)
open import Agda.Builtin.Sigma using (Σ; _,_; fst; snd)
open import Agda.Builtin.Equality using (_≡_; refl)

private
  variable
    ℓ γ κ : Level

-- The endpoint is the RIGHT endpoint: p : x ≡ t.
-- With a non-trivial loop space there may be many distinct p : t ≡ t.
-- This proof never identifies all of them with refl.
Fibre : {A : Set ℓ} → A → Set ℓ
Fibre {A = A} t = Σ A (λ x → x ≡ t)

centre : {A : Set ℓ} → (t : A) → Fibre t
centre t = t , refl

member : {A : Set ℓ} (t x : A) → x ≡ t → Fibre t
member t x p = x , p

-- Explicit J-right, not a non-dependent pattern-match shortcut.
-- At refl the target becomes the original base fibre by computation.
J-right : {A : Set ℓ} (x : A)
  (P : (y : A) → x ≡ y → Set κ) →
  P x refl → (y : A) (q : x ≡ y) → P y q
J-right x P base .x refl = base

-- J eliminates the variable/equality *pair*, transporting the proof
-- coordinate of the dependent sum, never just the first coordinate.
contract : {A : Set ℓ} (t x : A) (p : x ≡ t) →
  centre t ≡ member t x p
contract t x p =
  J-right x (λ y q → (y , refl) ≡ (x , q)) refl t p

contract-at-refl : {A : Set ℓ} (t : A) →
  contract t t refl ≡ refl
contract-at-refl t = refl

-- Original dependent telescope (Γ,x:A γ,p:Id x (t γ)).
Source : (Γ : Set γ) (A : Γ → Set ℓ) (t : (g : Γ) → A g) → Set (γ ⊔ ℓ)
Source Γ A t = Σ Γ (λ g → Fibre (t g))

collapse : {Γ : Set γ} {A : Γ → Set ℓ} (t : (g : Γ) → A g) →
  Source Γ A t → Γ
collapse t (g , _) = g

expand : {Γ : Set γ} {A : Γ → Set ℓ} (t : (g : Γ) → A g) →
  Γ → Source Γ A t
expand t g = g , centre (t g)

-- Γ-side is judgmental equality; S-side is ONLY propositional.
retained-inverse : {Γ : Set γ} {A : Γ → Set ℓ}
  (t : (g : Γ) → A g) (g : Γ) →
  collapse t (expand t g) ≡ g
retained-inverse t g = refl

-- Standard congruence is derivable by J. No equality reflection.
cong : {A : Set ℓ} {B : Set κ} (f : A → B) {x y : A} →
  x ≡ y → f x ≡ f y
cong f refl = refl

source-inverse : {Γ : Set γ} {A : Γ → Set ℓ}
  (t : (g : Γ) → A g) (s : Source Γ A t) →
  expand t (collapse t s) ≡ s
source-inverse t (g , (x , p)) =
  cong (λ u → g , u) (contract (t g) x p)

-- A continuation can depend on BOTH eliminated fields, including p.
-- Its canonical inhabitant is transported along the honest Σ-path.
transport : {X : Set ℓ} (C : X → Set κ) {u v : X} →
  u ≡ v → C u → C v
transport C refl witness = witness

transport-continuation : {Γ : Set γ} {A : Γ → Set ℓ}
  (t : (g : Γ) → A g) (C : Source Γ A t → Set κ) →
  ((g : Γ) → C (expand t g)) →
  (s : Source Γ A t) → C s
transport-continuation t C base s =
  transport C (source-inverse t s) (base (collapse t s))

-- A concrete later goal mentioning x and p in its actual return type.
path-goal : {Γ : Set γ} {A : Γ → Set ℓ}
  (t : (g : Γ) → A g) → Source Γ A t → Set (γ ⊔ ℓ)
path-goal t s = expand t (collapse t s) ≡ s

path-base : {Γ : Set γ} {A : Γ → Set ℓ}
  (t : (g : Γ) → A g) (g : Γ) → path-goal t (expand t g)
path-base t g = refl

path-continuation : {Γ : Set γ} {A : Γ → Set ℓ}
  (t : (g : Γ) → A g) → (s : Source Γ A t) → path-goal t s
path-continuation t = transport-continuation t (path-goal t) (path-base t)

-- Computational anchor: transporting at the canonical point is refl.
canonical-computes : {Γ : Set γ} {A : Γ → Set ℓ}
  (t : (g : Γ) → A g) (g : Γ) →
  path-continuation t (expand t g) ≡ refl
canonical-computes t g = refl
