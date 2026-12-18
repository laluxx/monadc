{-# OPTIONS --safe --without-K #-}
module Cycle82.ClosedIota where

open import Agda.Primitive using (Level; lzero; lsuc; _⊔_)

infix 4 _≡_

data _≡_ {ℓ : Level} {A : Set ℓ} (x : A) : A → Set ℓ where
  refl : x ≡ x

data 𝔹 : Set where
  yes : 𝔹
  no  : 𝔹

-- The actual Monad grammar uses dependent Case over SCExpr. This separate
-- small Agda candidate models its closed two-constructor beta/iota theorem.
-- Its proof does NOT establish subject reduction of Monad's full kernel.
case-𝔹 : (P : 𝔹 → Set) → P yes → P no → (b : 𝔹) → P b
case-𝔹 P yes-value no-value yes = yes-value
case-𝔹 P yes-value no-value no = no-value

ι-yes : (P : 𝔹 → Set) (x : P yes) (y : P no) →
        case-𝔹 P x y yes ≡ x
ι-yes P x y = refl

ι-no : (P : 𝔹 → Set) (x : P yes) (y : P no) →
       case-𝔹 P x y no ≡ y
ι-no P x y = refl

dependent-preservation : (P : 𝔹 → Set) (x : P yes) (y : P no) →
                         (b : 𝔹) → P b
dependent-preservation P x y b = case-𝔹 P x y b

-- Agda's definitional computation guarantees the two reflexivity proofs;
-- in the Monad kernel the corresponding step additionally requires an
-- original family/branch witness and a checked target HasType derivation.
