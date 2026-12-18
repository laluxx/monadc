{-# OPTIONS --safe --without-K #-}
module Cycle123.StructuralDescent where

-- A semantic model of the guard's well-foundedness obligation.
-- This is not a refinement proof of the Monad builder or its compiler.
-- No finite height or finite branching assumption is used.
open import Agda.Builtin.Equality using (_≡_; refl)

data Tree (A : Set) : Set where
  leaf : Tree A
  node : (A → Tree A) → Tree A

-- Applying an ORIGINAL functional field produces a strict child.
data _≺_ {A : Set} : Tree A → Tree A → Set where
  child : (f : A → Tree A) (a : A) → f a ≺ node f

data Acc {A : Set} (t : Tree A) : Set where
  acc : ((s : Tree A) → s ≺ t → Acc s) → Acc t

accessible : ∀ {A} (t : Tree A) → Acc t
accessible leaf = acc (λ s ())
accessible (node f) = acc descend
  where
  descend : (s : Tree _) → s ≺ node f → Acc s
  descend .(f a) (child .f a) = accessible (f a)

-- Eliminating accessibility supplies exactly pointwise induction hypotheses.
guarded-induct : ∀ {A} (P : Tree A → Set) → P leaf →
  ((f : A → Tree A) → ((a : A) → P (f a)) → P (node f)) →
  (t : Tree A) → P t
guarded-induct {A} P base step t = go t (accessible t)
  where
  go : (s : Tree A) → Acc s → P s
  go leaf witness = base
  go (node f) (acc smaller) = step f (λ a → go (f a) (smaller (f a) (child f a)))

-- The relation has no edge at a leaf, and no cyclic self-edge.
-- Direct recursion on the original parent cannot consume this certificate.
data ⊥ : Set where
no-self : ∀ {A} (t : Tree A) → t ≺ t → ⊥
no-self t loop = descend (accessible t) loop
  where
  descend : ∀ {s : Tree _} → Acc s → s ≺ s → ⊥
  descend (acc smaller) edge = descend (smaller _ edge) edge

leaf-law : ∀ {A} (P : Tree A → Set) (base : P leaf)
  (step : (f : A → Tree A) → ((a : A) → P (f a)) → P (node f)) →
  guarded-induct P base step leaf ≡ base
leaf-law P base step = refl
