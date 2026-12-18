-- Cycle 35 · A small, intrinsically sound finite-injection search foundation.
-- NOT a proof of search completeness, termination of Monad closures, or
-- dependent telescope preservation. Mechanical Agda checking is required.
{-# OPTIONS --safe --without-K #-}
module Cycle35.FiniteSearch where

open import Agda.Builtin.Equality using (_≡_; refl)
open import Agda.Builtin.Nat using (Nat; zero; suc)
open import Cycle29.Injections using
  (Fin; fzero; fsuc; Injection; Injective; identity-injection;
   compose-injection)
open import Cycle30.Embeddings using (skip-injection)
open import Cycle34.StructuralFinite using
  (FinStructural; interpret)

-- The last finite ordinal exists in every nonempty Fin(suc m).
last-fin : (m : Nat) → Fin (suc m)
last-fin zero    = fzero
last-fin (suc m) = fsuc (last-fin m)

-- Every empty source has a structural, injective map into any Fin m.
-- This is the base branch used by the Monad finite generator.
empty-injection : (m : Nat) → Injection (Fin zero) (Fin m)
empty-injection zero    = identity-injection
empty-injection (suc m) =
  compose-injection (empty-injection m) (skip-injection (last-fin m))

-- Empty-domain maps agree pointwise without extensionality or choice.
empty-pointwise-unique : ∀ {m} (f g : Fin zero → Fin m)
                         (x : Fin zero) → f x ≡ g x
empty-pointwise-unique f g ()

-- Soundness of a structural candidate is inherited from its constructors;
-- finite observations or run-time Boolean predicates are NOT axioms.
structural-injective : ∀ {n m} (term : FinStructural n m) →
  Injective (Injection.to (interpret term))
structural-injective term = Injection.injective (interpret term)

-- OPEN: all finite injection functions are representable by FinStructural.
-- OPEN: candidate search is complete with respect to the evaluator.
-- OPEN: transposition is involutive (as a *checked* term proof).
-- OPEN: typed source/destination telescopes are preserved under lifting.
