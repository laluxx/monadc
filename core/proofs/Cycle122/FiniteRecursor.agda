{-# OPTIONS --safe --without-K #-}

module Cycle122.FiniteRecursor where

open import Agda.Builtin.Nat using (Nat; zero; suc)
open import Agda.Builtin.Bool using (Bool; true; false)
open import Agda.Builtin.Equality using (_≡_; refl)

-- Local semantic reference, not a refinement proof of Monad compilation.
-- The dependent induction signature follows the pointwise All construction:
-- https://jmchapman.io/papers/levitation.pdf (Figure 4)

data Tree (A : Set) : Set where
  leaf : Tree A
  node : (A → Tree A) → Tree A

-- Actual checked dependent induction: children and their pointwise IHs
-- are distinct arguments, living over the original domain A.
dependent-induct : ∀ {A} (P : Tree A → Set) → P leaf →
  ((children : A → Tree A) → ((a : A) → P (children a)) → P (node children)) →
  (tree : Tree A) → P tree
dependent-induct P base step leaf = base
dependent-induct P base step (node children) =
  step children (λ a → dependent-induct P base step (children a))

functional : ∀ {A} (P : Tree A → Set) → P leaf →
  ((children : A → Tree A) → ((a : A) → P (children a)) → P (node children)) →
  ((tree : Tree A) → P tree) → (tree : Tree A) → P tree
functional P base step recursive leaf = base
functional P base step recursive (node children) = step children (λ a → recursive (children a))

approximate : ∀ {A} → Nat → (P : Tree A → Set) →
  ((tree : Tree A) → P tree) → P leaf →
  ((children : A → Tree A) → ((a : A) → P (children a)) → P (node children)) →
  (tree : Tree A) → P tree
approximate zero P seed base step tree = seed tree
approximate (suc depth) P seed base step leaf = base
approximate (suc depth) P seed base step (node children) =
  step children (λ a → approximate depth P seed base step (children a))

approximate-functional : ∀ {A} depth (P : Tree A → Set)
  (seed : (tree : Tree A) → P tree) (base : P leaf)
  (step : (children : A → Tree A) → ((a : A) → P (children a)) → P (node children))
  (tree : Tree A) →
  approximate (suc depth) P seed base step tree ≡
  functional P base step (approximate depth P seed base step) tree
approximate-functional depth P seed base step leaf = refl
approximate-functional depth P seed base step (node children) = refl

-- Uniform finite coverage is a PREMISE, not a theorem for every infinitary
-- W-tree. Bounded unfolding is not unrestricted induction or termination.
data Covered {A : Set} : Nat → Tree A → Set where
  covered-leaf : ∀ {depth} → Covered (suc depth) leaf
  covered-node : ∀ {depth children} →
    ((a : A) → Covered depth (children a)) → Covered (suc depth) (node children)

selected-fold : ∀ {A} → A → Tree A → Bool
selected-fold point leaf = true
selected-fold point (node children) = selected-fold point (children point)

selected-step : ∀ {A} → A → (children : A → Tree A) → (A → Bool) → Bool
selected-step point children hypotheses = hypotheses point

covered-agreement : ∀ {A depth} (point : A) (tree : Tree A) → Covered depth tree →
  (seed : Tree A → Bool) →
  approximate depth (λ _ → Bool) seed true (selected-step point) tree ≡ selected-fold point tree
covered-agreement point leaf covered-leaf seed = refl
covered-agreement point (node children) (covered-node coverage) seed =
  covered-agreement point (children point) (coverage point) seed

sym : ∀ {A : Set} {x y : A} → x ≡ y → y ≡ x
sym refl = refl

trans : ∀ {A : Set} {x y z : A} → x ≡ y → y ≡ z → x ≡ z
trans refl q = q

seed-independence : ∀ {A depth} (point : A) (tree : Tree A) → Covered depth tree →
  (seed other : Tree A → Bool) →
  approximate depth (λ _ → Bool) seed true (selected-step point) tree ≡
  approximate depth (λ _ → Bool) other true (selected-step point) tree
seed-independence point tree coverage seed other =
  trans (covered-agreement point tree coverage seed)
    (sym (covered-agreement point tree coverage other))

-- Ambient context extension protects the motive's own newest binder.
data Fin : Nat → Set where
  fz : ∀ {n} → Fin (suc n)
  fs : ∀ {n} → Fin n → Fin (suc n)

protected : ∀ {n} → Fin (suc n) → Fin (suc (suc n))
protected fz = fz
protected (fs i) = fs (fs i)

protected-motive-binder : ∀ {n} → protected (fz {n}) ≡ fz
protected-motive-binder = refl

ambient-variable-shift : ∀ {n} (i : Fin n) → protected (fs i) ≡ fs (fs i)
ambient-variable-shift i = refl

data Empty : Set where

uniform-shift-is-different : ∀ {n} → protected (fz {n}) ≡ fs fz → Empty
uniform-shift-is-different ()
