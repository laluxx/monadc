{-# OPTIONS --safe --without-K #-}

module Cycle121.PositiveDescriptions where

open import Agda.Builtin.Nat using (Nat; zero; suc)
open import Agda.Builtin.Equality using (_≡_; refl)

-- A semantic model of strictly positive dependent function descriptions.
-- It does not prove refinement of Monad's syntactic classifier, whole
-- inductive soundness, termination of recursors or native compilation.
-- https://agda.readthedocs.io/en/latest/language/data-types.html#strict-positivity

data Desc : Set₁ where
  constant : Set → Desc
  recursive : Desc
  dependentΠ : (A : Set) → (A → Desc) → Desc

⟦_⟧ : Desc → Set → Set
⟦ constant A ⟧ X = A
⟦ recursive ⟧ X = X
⟦ dependentΠ A B ⟧ X = (a : A) → ⟦ B a ⟧ X

map : ∀ d {X Y} → (X → Y) → ⟦ d ⟧ X → ⟦ d ⟧ Y
map (constant A) f x = x
map recursive f x = f x
map (dependentΠ A B) f x = λ a → map (B a) f (x a)

-- Pointwise logical relations avoid an axiom of function extensionality.
Rel : (d : Desc) → {X Y : Set} → (X → Y → Set) → ⟦ d ⟧ X → ⟦ d ⟧ Y → Set
Rel (constant A) R x y = x ≡ y
Rel recursive R x y = R x y
Rel (dependentΠ A B) R x y = ∀ a → Rel (B a) R (x a) (y a)

map-identity : ∀ d {X} (x : ⟦ d ⟧ X) → Rel d _≡_ (map d (λ a → a) x) x
map-identity (constant A) x = refl
map-identity recursive x = refl
map-identity (dependentΠ A B) x = λ a → map-identity (B a) (x a)

map-composition : ∀ d {X Y Z} (f : X → Y) (g : Y → Z) (x : ⟦ d ⟧ X) →
  Rel d _≡_ (map d g (map d f x)) (map d (λ a → g (f a)) x)
map-composition (constant A) f g x = refl
map-composition recursive f g x = refl
map-composition (dependentΠ A B) f g x = λ a → map-composition (B a) f g (x a)

map-respects-pointwise-equality : ∀ d {X Y} (f g : X → Y) →
  (∀ x → f x ≡ g x) → (x : ⟦ d ⟧ X) → Rel d _≡_ (map d f x) (map d g x)
map-respects-pointwise-equality (constant A) f g equal x = refl
map-respects-pointwise-equality recursive f g equal x = equal x
map-respects-pointwise-equality (dependentΠ A B) f g equal x =
  λ a → map-respects-pointwise-equality (B a) f g equal (x a)

-- The arithmetic obligation underlying a function field's maximum sort.
data _≤_ : Nat → Nat → Set where
  z≤n : ∀ {n} → zero ≤ n
  s≤s : ∀ {a b} → a ≤ b → suc a ≤ suc b

maximum : Nat → Nat → Nat
maximum zero b = b
maximum (suc a) zero = suc a
maximum (suc a) (suc b) = suc (maximum a b)

maximum-bounded : ∀ {a b u} → a ≤ u → b ≤ u → maximum a b ≤ u
maximum-bounded z≤n q = q
maximum-bounded (s≤s p) z≤n = s≤s p
maximum-bounded (s≤s p) (s≤s q) = s≤s (maximum-bounded p q)

-- These are actually accepted Agda declarations, not source-text canaries.
data SmallTree : Set where
  leaf : SmallTree
  branch : (Nat → SmallTree) → SmallTree

data WTree : Set₁ where
  empty : WTree
  sup : (A : Set) → (A → WTree) → WTree
