-- Cycle 36 · A proof-carrying cons constructor for finite injections.
-- Candidate for mechanical Agda checking: do NOT treat as native Monad proof authority.
-- Intensional equality, no postulates, no excluded middle, no function extensionality.
{-# OPTIONS --safe --without-K #-}
module Cycle36.CanonicalInjection where

open import Agda.Builtin.Equality using (_≡_; refl)
open import Agda.Builtin.Nat using (Nat; zero; suc)
open import Cycle29.Injections using
  (Fin; fzero; fsuc; Injection; mkInjection; cong; sym)
open import Cycle30.Embeddings using
  (⊥; skip; skip-injective; skip-omits)

-- I. Empty elimination is justified by an empty datatype, not an axiom.
⊥-elim : ∀ {A : Set} → ⊥ → A
⊥-elim ()

-- II. The canonical Cons operation. Both clauses are total and indexed.
-- No arbitrary function or decidable observation is promoted to Injection.
cons-map : ∀ {n m} (head : Fin (suc m)) →
           Injection (Fin n) (Fin m) → Fin (suc n) → Fin (suc m)
cons-map head tail fzero = head
cons-map head tail (fsuc i) = skip head (Injection.to tail i)

cons-injective : ∀ {n m} (head : Fin (suc m))
                 (tail : Injection (Fin n) (Fin m)) →
                 ∀ {x y} → cons-map head tail x ≡ cons-map head tail y → x ≡ y
cons-injective head tail {fzero} {fzero} p = refl
cons-injective head tail {fzero} {fsuc j} p =
  ⊥-elim (skip-omits head (Injection.to tail j) (sym p))
cons-injective head tail {fsuc i} {fzero} p =
  ⊥-elim (skip-omits head (Injection.to tail i) p)
cons-injective head tail {fsuc i} {fsuc j} p =
  cong fsuc (Injection.injective tail (skip-injective head p))

cons : ∀ {n m} → Fin (suc m) → Injection (Fin n) (Fin m) →
       Injection (Fin (suc n)) (Fin (suc m))
cons head tail = mkInjection (cons-map head tail) (cons-injective head tail)

-- III. Computation laws of the new constructor are judgmental.
cons-head : ∀ {n m} (head : Fin (suc m))
            (tail : Injection (Fin n) (Fin m)) →
            Injection.to (cons head tail) fzero ≡ head
cons-head head tail = refl

cons-tail : ∀ {n m} (head : Fin (suc m))
            (tail : Injection (Fin n) (Fin m)) (i : Fin n) →
            Injection.to (cons head tail) (fsuc i) ≡
            skip head (Injection.to tail i)
cons-tail head tail i = refl

-- The tail image never collides with the head.
cons-omits-head : ∀ {n m} (head : Fin (suc m))
                  (tail : Injection (Fin n) (Fin m)) (i : Fin n) →
                  Injection.to (cons head tail) (fsuc i) ≡ head → ⊥
cons-omits-head head tail i p = skip-omits head (Injection.to tail i) p

-- IV. Naturality under pointwise equality: no function extensionality.
cons-cong : ∀ {n m} (head : Fin (suc m))
            (f g : Injection (Fin n) (Fin m)) →
            (∀ i → Injection.to f i ≡ Injection.to g i) →
            ∀ i → Injection.to (cons head f) i ≡
                  Injection.to (cons head g) i
cons-cong head f g pointwise fzero = refl
cons-cong head f g pointwise (fsuc i) = cong (skip head) (pointwise i)

-- V. Remaining research obligations (not fake axioms or theorem values):
-- OPEN: existence of head-deletion for a general injective finite function;
-- OPEN: completeness of Cons normal forms, including the empty domain;
-- OPEN: native Monad compiler acceptance and dependent context preservation.
