-- Cycle 30: constructive function hierarchy (Agda reference submission).
-- NOT native Monad proof authority; Agda typechecking is still REQUIRED.
-- Standard-library inspirations: Function.Bundles, Data.Fin.Properties,
-- mathlib Function.Embedding, Equiv, Fin.succAboveEmb, Fintype.card.
-- The section of a surjection is computational (Σ); NO choice axiom.
{-# OPTIONS --safe --without-K #-}
module Cycle30.Embeddings where

open import Agda.Primitive using (Level; _⊔_)
open import Agda.Builtin.Equality using (_≡_; refl)
open import Agda.Builtin.Sigma using (Σ; _,_; fst; snd)
open import Agda.Builtin.Nat using (Nat; zero; suc)
open import Cycle29.Injections using
  (Injective; Injection; mkInjection; sym; trans; cong; Image; Fin; fzero; fsuc)

-- I. Function taxonomy. Surjective here means a Σ-witness for each output.
-- For propositional/truncated existential, an additional truncation type
-- and appropriate elimination restrictions would be required.

Surjective : ∀ {a b} {A : Set a} {B : Set b} → (A → B) → Set (a ⊔ b)
Surjective {A = A} f = ∀ y → Σ A (λ x → f x ≡ y)

Bijective : ∀ {a b} {A : Set a} {B : Set b} → (A → B) → Set (a ⊔ b)
Bijective f = Σ (Injective f) (λ _ → Surjective f)

record Bijection {a b} (A : Set a) (B : Set b) : Set (a ⊔ b) where
  constructor mkBijection
  field
    to         : A → B
    injective  : Injective to
    surjective : Surjective to

record Equivalence {a b} (A : Set a) (B : Set b) : Set (a ⊔ b) where
  constructor mkEquivalence
  field
    to         : A → B
    from       : B → A
    section    : ∀ x → from (to x) ≡ x
    retraction : ∀ y → to (from y) ≡ y

-- II. A genuinely two-sided inverse gives injection and surjection.
-- Section and retraction are named relative to the chosen to/from maps.

equivalence→bijection : ∀ {a b} {A : Set a} {B : Set b} →
  Equivalence A B → Bijection A B
equivalence→bijection e = mkBijection
  (Equivalence.to e)
  (λ {x} {y} p →
    trans (sym (Equivalence.section e x))
      (trans (cong (Equivalence.from e) p) (Equivalence.section e y)))
  (λ y → Equivalence.from e y , Equivalence.retraction e y)

-- A computational preimage is enough to construct an actual inverse,
-- constructively. A merely truncated existence would not be sufficient.

bijection→equivalence : ∀ {a b} {A : Set a} {B : Set b} →
  Bijection A B → Equivalence A B
bijection→equivalence e = mkEquivalence
  (Bijection.to e)
  (λ y → fst (Bijection.surjective e y))
  (λ x → Bijection.injective e
    (snd (Bijection.surjective e (Bijection.to e x))))
  (λ y → snd (Bijection.surjective e y))

-- III. Categorical composition, pointwise laws, and identity.

identity-bijection : ∀ {a} {A : Set a} → Bijection A A
identity-bijection = mkBijection (λ x → x) (λ p → p) (λ x → x , refl)

compose-surjective : ∀ {a b c} {A : Set a} {B : Set b} {C : Set c}
  (f : A → B) (g : B → C) →
  Surjective f → Surjective g → Surjective (λ x → g (f x))
compose-surjective f g sf sg y with sg y
... | (b , gb≡y) with sf b
...   | (x , fx≡b) = x , trans (cong g fx≡b) gb≡y

compose-bijection : ∀ {a b c} {A : Set a} {B : Set b} {C : Set c} →
  Bijection A B → Bijection B C → Bijection A C
compose-bijection f g = mkBijection
  (λ x → Bijection.to g (Bijection.to f x))
  (λ p → Bijection.injective f (Bijection.injective g p))
  (compose-surjective (Bijection.to f) (Bijection.to g)
    (Bijection.surjective f) (Bijection.surjective g))

-- IV. Every injection is a bijection onto its image, NOT necessarily B.
-- Here we avoid claiming equality of whole proof-relevant Σ witnesses
-- (without UIP/proof-irrelevance). The underlying source/image equations
-- are constructive and do not require function extensionality.

image-injection : ∀ {a b} {A : Set a} {B : Set b} →
  (e : Injection A B) →
  Injection A (Σ B (λ y → Image (Injection.to e) y))
image-injection e = mkInjection
  (λ x → Injection.to e x , (x , refl))
  (λ p → Injection.injective e (cong fst p))

image-preimage-source : ∀ {a b} {A : Set a} {B : Set b} →
  (e : Injection A B) (x : A) →
  fst (snd (Injection.to (image-injection e) x)) ≡ x
image-preimage-source e x = refl

-- V. Finite canonical embeddings, including skip-one insertion.
-- Proof of injectivity is structural. The omitted index is *not* hit.

successor-injective : ∀ {n} {x y : Fin n} → fsuc x ≡ fsuc y → x ≡ y
successor-injective refl = refl

skip : ∀ {n} → Fin (suc n) → Fin n → Fin (suc n)
skip fzero i = fsuc i
skip (fsuc p) fzero = fzero
skip (fsuc p) (fsuc i) = fsuc (skip p i)

skip-injective : ∀ {n} (hole : Fin (suc n)) → Injective (skip hole)
skip-injective fzero p = successor-injective p
skip-injective (fsuc hole) {fzero} {fzero} p = refl
skip-injective (fsuc hole) {fzero} {fsuc y} ()
skip-injective (fsuc hole) {fsuc x} {fzero} ()
skip-injective (fsuc hole) {fsuc x} {fsuc y} p =
  cong fsuc (skip-injective hole (successor-injective p))

skip-injection : ∀ {n} (hole : Fin (suc n)) → Injection (Fin n) (Fin (suc n))
skip-injection hole = mkInjection (skip hole) (skip-injective hole)

data ⊥ : Set where

skip-omits : ∀ {n} (hole : Fin (suc n)) (i : Fin n) →
  skip hole i ≡ hole → ⊥
skip-omits fzero i ()
skip-omits (fsuc hole) fzero ()
skip-omits (fsuc hole) (fsuc i) p =
  skip-omits hole i (successor-injective p)

-- VI. Deliberate limits: no postulate, no classical indefinite description,
-- no K/UIP, no proof irrelevance, no surjectivity from mere injectivity.
-- Full Fintype cardinality, setoids, truncated surjections and HoTT
-- embeddings remain separate formalization targets.
