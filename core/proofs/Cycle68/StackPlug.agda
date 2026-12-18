{-# OPTIONS --safe --without-K #-}

-- Cycle 68: a small, mechanically checkable algebra of elimination stacks.
-- This intentionally does NOT claim subject reduction for Monad's GADT,
-- nor that the uncompiled Monad machine has been kernel-certified.
module StackPlug where

open import Agda.Builtin.List using (List; []; _∷_)
open import Agda.Builtin.Equality using (_≡_; refl)

data Term : Set where
  atom : Term
  app  : Term → Term → Term
  fst  : Term → Term
  snd  : Term → Term

data Frame : Set where
  apply : Term → Frame
  first : Frame
  second : Frame

plugFrame : Frame → Term → Term
plugFrame (apply arg) term = app term arg
plugFrame first term = fst term
plugFrame second term = snd term

plugStack : List Frame → Term → Term
plugStack [] term = term
plugStack (f ∷ rest) term = plugStack rest (plugFrame f term)

_++_ : ∀ {A : Set} → List A → List A → List A
[] ++ ys = ys
(x ∷ xs) ++ ys = x ∷ (xs ++ ys)

plug-append : (xs ys : List Frame) (term : Term) →
              plugStack (xs ++ ys) term ≡ plugStack ys (plugStack xs term)
plug-append [] ys term = refl
plug-append (f ∷ xs) ys term = plug-append xs ys (plugFrame f term)

plug-cons : (f : Frame) (rest : List Frame) (term : Term) →
            plugStack (f ∷ rest) term ≡ plugStack rest (plugFrame f term)
plug-cons f rest term = refl
