-- Cycle 37 · The partial inverse of skip is total *on the complement*.
-- A proof about finite ordinals, not about unchecked runtime functions.
{-# OPTIONS --safe --without-K #-}
module Cycle37.Puncture where

open import Agda.Builtin.Equality using (_≡_; refl)
open import Agda.Builtin.Nat using (suc)
open import Cycle29.Injections using (Fin; fzero; fsuc; cong; sym)
open import Cycle30.Embeddings using (⊥; skip; skip-injective; skip-omits)

------------------------------------------------------------------------
-- I. Logical negation and elimination from the empty type

_≢_ : ∀ {n} → Fin n → Fin n → Set
x ≢ y = x ≡ y → ⊥

⊥-elim : ∀ {A : Set} → ⊥ → A
⊥-elim ()

------------------------------------------------------------------------
-- II. Puncturing is total only with evidence that the hole is omitted
--
--   h : Fin (suc n)   x : Fin (suc n)   h ≢ x
--   ──────────────────────────────────────────
--                 remove h x : Fin n
--
-- The impossible case is handled by empty elimination, not by a
-- counterfeit Fin n inhabitant, a cast, or an arbitrary default.

remove : ∀ {n} (h x : Fin (suc n)) → h ≢ x → Fin n
remove fzero fzero h≢x = ⊥-elim (h≢x refl)
remove fzero (fsuc i) _ = i
remove (fsuc h) fzero _ = fzero
remove (fsuc h) (fsuc i) h≢x =
  fsuc (remove h i (λ p → h≢x (cong fsuc p)))

------------------------------------------------------------------------
-- III. Two-sided inverse laws on the complement of the deleted point
--
-- No function extensionality, proof irrelevance, axiom K, or choice.

skip-remove : ∀ {n} (h x : Fin (suc n)) (h≢x : h ≢ x) →
  skip h (remove h x h≢x) ≡ x
skip-remove fzero fzero h≢x = ⊥-elim (h≢x refl)
skip-remove fzero (fsuc i) _ = refl
skip-remove (fsuc h) fzero _ = refl
skip-remove (fsuc h) (fsuc i) h≢x =
  cong fsuc (skip-remove h i (λ p → h≢x (cong fsuc p)))

remove-skip : ∀ {n} (h : Fin (suc n)) (i : Fin n)
  (h≢skip : h ≢ skip h i) →
  remove h (skip h i) h≢skip ≡ i
remove-skip fzero i _ = refl
remove-skip (fsuc h) fzero _ = refl
remove-skip (fsuc h) (fsuc i) h≢skip =
  cong fsuc (remove-skip h i (λ p → h≢skip (cong fsuc p)))

------------------------------------------------------------------------
-- IV. The inverse is unique because skip is injective
--
-- A theorem about the actual mathematical inverse, not about
-- identity of arbitrary proof-carrying records.

remove-unique : ∀ {n} (h x : Fin (suc n)) (h≢x : h ≢ x)
  (i : Fin n) → skip h i ≡ x → i ≡ remove h x h≢x
remove-unique h x h≢x i eq =
  skip-injective h (trans-helper eq (sym (skip-remove h x h≢x)))
  where
    trans-helper : ∀ {k} {a b c : Fin k} → a ≡ b → b ≡ c → a ≡ c
    trans-helper refl q = q

-- OPEN: a full dependent normal-form completeness theorem requires
--       typed telescope preservation and total/effect-safe observation.
