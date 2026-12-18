-- Cycle 34: evidence-preserving finite injections and the lifting rule.
-- Unchecked candidate until Agda --safe --without-K is executed.
-- The general finite normal-form completeness theorem is NOT claimed here.
{-# OPTIONS --safe --without-K #-}
module Cycle34.StructuralFinite where

open import Agda.Builtin.Equality using (_≡_; refl)
open import Agda.Builtin.Nat using (Nat; zero; suc)
open import Cycle29.Injections using
  (Fin; fzero; fsuc; Injective; Injection; mkInjection;
   identity-injection; compose-injection; cong)
open import Cycle30.Embeddings using (skip-injection; successor-injective)

-- I. A new binder preserves the old map under successor.
-- Constructor separation proves the mixed zero/successor cases impossible.

liftFin : ∀ {n m} → (Fin n → Fin m) → Fin (suc n) → Fin (suc m)
liftFin f fzero    = fzero
liftFin f (fsuc i) = fsuc (f i)

lift-injective : ∀ {n m} (f : Fin n → Fin m) →
  Injective f → Injective (liftFin f)
lift-injective f injective {fzero}  {fzero}  p = refl
lift-injective f injective {fzero}  {fsuc y} ()
lift-injective f injective {fsuc x} {fzero}  ()
lift-injective f injective {fsuc x} {fsuc y} p =
  cong fsuc (injective (successor-injective p))

lift-injection : ∀ {n m} →
  Injection (Fin n) (Fin m) → Injection (Fin (suc n)) (Fin (suc m))
lift-injection e = mkInjection
  (liftFin (Injection.to e))
  (lift-injective (Injection.to e) (Injection.injective e))

-- II. A structural grammar whose interpretation produces actual proof
-- bundles. A general permutation is admitted ONLY with checked evidence.
-- The concrete transposition used in Monad still needs its own Agda proof.

data FinStructural : Nat → Nat → Set where
  Identity    : ∀ {n} → FinStructural n n
  Skip        : ∀ {n} → Fin (suc n) → FinStructural n (suc n)
  Lift        : ∀ {n m} → FinStructural n m → FinStructural (suc n) (suc m)
  Permutation : ∀ {n} → Injection (Fin n) (Fin n) → FinStructural n n
  Compose     : ∀ {n m k} → FinStructural n m → FinStructural m k → FinStructural n k

interpret : ∀ {n m} → FinStructural n m → Injection (Fin n) (Fin m)
interpret Identity        = identity-injection
interpret (Skip hole)     = skip-injection hole
interpret (Lift e)        = lift-injection (interpret e)
interpret (Permutation p) = p
interpret (Compose f g)   = compose-injection (interpret f) (interpret g)

-- III. Pointwise β-laws: computation is entirely given by the interpreter.
-- No proof irrelevance or functional extensionality is necessary.

lift-head : ∀ {n m} (e : Injection (Fin n) (Fin m)) →
  Injection.to (lift-injection e) fzero ≡ fzero
lift-head e = refl

lift-tail : ∀ {n m} (e : Injection (Fin n) (Fin m)) (x : Fin n) →
  Injection.to (lift-injection e) (fsuc x) ≡ fsuc (Injection.to e x)
lift-tail e x = refl

-- OPEN: transposition is involutive for any two Fin n indices.
-- OPEN: a structural term can represent every Fin n ↣ Fin m.
-- OPEN: typed dependent context morphisms need telescope preservation,
--       not merely a raw injective variable map.
