module Cycle74.Indexed {{@0 globals : Globals}} {{@0 sig : Signature}} where

  data ℕ : Set where
    zero : ℕ
    suc  : ℕ → ℕ

  data Vec (A : Set) : ℕ → Set where
    []  : Vec A zero
    _∷_ : {n : ℕ} → A → Vec A n → Vec A (suc n)

  head : {A : Set} {n : ℕ} → Vec A (suc n) → A
  head (x ∷ xs) = x

  -- The [] branch is absent only because zero ≢ suc n can be proved
  -- from the admitted ℕ signature, never from an unchecked constructor ID.
