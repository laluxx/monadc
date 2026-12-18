module Cycle74.InvalidIndexed where

  data ℕ : Set where
    zero : ℕ
    suc : ℕ → ℕ

  data Vec (A : Set) : ℕ → Set where
    [] : Vec A zero
    -- This return is invalid: a constructor must return its own family.
    wrong : ℕ

  -- Also reject any source that omits a reachable constructor branch merely
  -- because some syntactic index terms differ without certified unification.
