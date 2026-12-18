{-# OPTIONS --safe --without-K #-}
module Cycle63.PolynomialFoldNaturality where

-- Mechanical candidate for the strictly-positive polynomial fragment.
-- Without an installed Agda toolchain, this is not a checked proof.
open import Agda.Builtin.Equality using (_≡_; refl)

data Tree (A : Set) : Set where
  leaf : A → Tree A
  node : Tree A → Tree A → Tree A

fold : {A B : Set} → (A → B) → (B → B → B) → Tree A → B
fold f g (leaf a)   = f a
fold f g (node l r) = g (fold f g l) (fold f g r)

map-tree : {A B : Set} → (A → B) → Tree A → Tree B
map-tree h (leaf a)   = leaf (h a)
map-tree h (node l r) = node (map-tree h l) (map-tree h r)

cong₂ : {A B C : Set} (f : A → B → C) {a a′ : A} {b b′ : B} →
        a ≡ a′ → b ≡ b′ → f a b ≡ f a′ b′
cong₂ f refl refl = refl

fold-map-naturality :
  {A B C : Set} (f : B → C) (g : C → C → C) (h : A → B) (t : Tree A) →
  fold f g (map-tree h t) ≡ fold (λ x → f (h x)) g t
fold-map-naturality f g h (leaf a) = refl
fold-map-naturality f g h (node l r) =
  cong₂ g (fold-map-naturality f g h l) (fold-map-naturality f g h r)

fold-leaf-β : {A B : Set} (f : A → B) (g : B → B → B) (a : A) →
              fold f g (leaf a) ≡ f a
fold-leaf-β f g a = refl

fold-node-β : {A B : Set} (f : A → B) (g : B → B → B)
              (l r : Tree A) →
              fold f g (node l r) ≡ g (fold f g l) (fold f g r)
fold-node-β f g l r = refl
