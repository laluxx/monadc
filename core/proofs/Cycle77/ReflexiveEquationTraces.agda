{-# OPTIONS --safe --without-K #-}
module Cycle77.ReflexiveEquationTraces where

open import Agda.Builtin.Nat using (Nat; zero; suc)
open import Agda.Builtin.Bool using (Bool; true; false)
open import Agda.Builtin.Equality using (_≡_; refl)

-- A small, independent algebraic lemma about proof-relevant deletion.
-- This is NOT a mechanization of the full indexed dependent unifier.

data Trace : Set where
  done     : Trace
  deleted  : Trace → Trace
  retained : Trace → Trace

length : Trace → Nat
length done = zero
length (deleted rest) = suc (length rest)
length (retained rest) = suc (length rest)

remaining : Trace → Nat
remaining done = zero
remaining (deleted rest) = remaining rest
remaining (retained rest) = suc (remaining rest)

data AllDeleted : Trace → Set where
  empty : AllDeleted done
  step  : ∀ {rest} → AllDeleted rest → AllDeleted (deleted rest)

-- Proof-relevant evidence is retained by the successful path.
noRemaining : ∀ {tr} → AllDeleted tr → remaining tr ≡ zero
noRemaining empty = refl
noRemaining (step proof) = noRemaining proof

append : Trace → Trace → Trace
append done more = more
append (deleted tr) more = deleted (append tr more)
append (retained tr) more = retained (append tr more)

add : Nat → Nat → Nat
add zero y = y
add (suc x) y = suc (add x y)

appendLength : (x y : Trace) →
               length (append x y) ≡ add (length x) (length y)
appendLength done y = refl
appendLength (deleted x) y rewrite appendLength x y = refl
appendLength (retained x) y rewrite appendLength x y = refl

appendDeleted : ∀ {left right} → AllDeleted left → AllDeleted right →
                AllDeleted (append left right)
appendDeleted empty y = y
appendDeleted (step x) y = step (appendDeleted x y)

-- No postulates and no holes. Actual Agda acceptance still requires agda.
