{-# OPTIONS --safe --without-K #-}
module Cycle64.PolynomialFoldFusion where

-- The algebra morphism law is the proof obligation behind transporting the
-- Cycle 63 *polynomial* fold.  It does not cover arbitrary recursion.
open import Agda.Builtin.Equality using (_≡_; refl)
open import Cycle63.PolynomialFoldNaturality using (Tree; leaf; node; fold; cong₂)

trans : {A : Set} {x y z : A} → x ≡ y → y ≡ z → x ≡ z
trans refl q = q

fold-fusion :
  {A B C : Set}
  (f : A → B) (g : B → B → B)
  (f′ : A → C) (g′ : C → C → C) (h : B → C) →
  ((a : A) → h (f a) ≡ f′ a) →
  ((x y : B) → h (g x y) ≡ g′ (h x) (h y)) →
  (t : Tree A) →
  h (fold f g t) ≡ fold f′ g′ t
fold-fusion f g f′ g′ h leaf-law node-law (leaf a) = leaf-law a
fold-fusion f g f′ g′ h leaf-law node-law (node l r) =
  trans (node-law (fold f g l) (fold f g r))
        (cong₂ g′ (fold-fusion f g f′ g′ h leaf-law node-law l)
                  (fold-fusion f g f′ g′ h leaf-law node-law r))
