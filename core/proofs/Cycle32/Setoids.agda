-- Cycle 32 — constructive, universe-aware setoid morphisms and isomorphisms
-- Candidate Agda development: requires `agda --safe --without-K` to certify.
-- No postulates, holes, quotients, K, functional extensionality or choice.
{-# OPTIONS --safe --without-K #-}
module Cycle32.Setoids where

open import Agda.Primitive using (Level; _⊔_; lsuc)

record IsEquivalence {a ℓ : Level} {A : Set a}
                     (_≈_ : A → A → Set ℓ) : Set (a ⊔ ℓ) where
  constructor mkIsEquivalence
  field
    reflexive  : ∀ x → x ≈ x
    symmetric  : ∀ {x y} → x ≈ y → y ≈ x
    transitive : ∀ {x y z} → x ≈ y → y ≈ z → x ≈ z

record Setoid (a ℓ : Level) : Set (lsuc (a ⊔ ℓ)) where
  constructor mkSetoid
  field
    Carrier     : Set a
    _≈_         : Carrier → Carrier → Set ℓ
    equivalence : IsEquivalence _≈_

open Setoid public using (Carrier; _≈_; equivalence)

record Morphism {a b ℓ₁ ℓ₂ : Level}
                (A : Setoid a ℓ₁) (B : Setoid b ℓ₂)
                : Set (a ⊔ b ⊔ ℓ₁ ⊔ ℓ₂) where
  constructor mkMorphism
  field
    map     : Carrier A → Carrier B
    respect : ∀ {x y} → _≈_ A x y → _≈_ B (map x) (map y)

open Morphism public using (map; respect)

identity : ∀ {a ℓ} (A : Setoid a ℓ) → Morphism A A
identity A = mkMorphism (λ x → x) (λ p → p)

compose : ∀ {a b c ℓ₁ ℓ₂ ℓ₃}
          {A : Setoid a ℓ₁} {B : Setoid b ℓ₂} {C : Setoid c ℓ₃} →
          Morphism A B → Morphism B C → Morphism A C
compose f g = mkMorphism
  (λ x → map g (map f x))
  (λ p → respect g (respect f p))

-- An embedding must both preserve AND reflect the setoid equality.
record Embedding {a b ℓ₁ ℓ₂ : Level}
                 (A : Setoid a ℓ₁) (B : Setoid b ℓ₂)
                 : Set (a ⊔ b ⊔ ℓ₁ ⊔ ℓ₂) where
  constructor mkEmbedding
  field
    morphism : Morphism A B
    reflects : ∀ {x y} →
      _≈_ B (map morphism x) (map morphism y) → _≈_ A x y

identityEmbedding : ∀ {a ℓ} (A : Setoid a ℓ) → Embedding A A
identityEmbedding A = mkEmbedding (identity A) (λ p → p)

composeEmbedding : ∀ {a b c ℓ₁ ℓ₂ ℓ₃}
                   {A : Setoid a ℓ₁} {B : Setoid b ℓ₂} {C : Setoid c ℓ₃} →
                   Embedding A B → Embedding B C → Embedding A C
composeEmbedding f g = mkEmbedding
  (compose (Embedding.morphism f) (Embedding.morphism g))
  (λ p → Embedding.reflects f (Embedding.reflects g p))

-- An isomorphism supplies two respectful maps and two *pointwise* inverse
-- laws. No function extensionality, proof irrelevance, or axiom of choice.
record Isomorphism {a b ℓ₁ ℓ₂ : Level}
                   (A : Setoid a ℓ₁) (B : Setoid b ℓ₂)
                   : Set (a ⊔ b ⊔ ℓ₁ ⊔ ℓ₂) where
  constructor mkIsomorphism
  field
    forward    : Morphism A B
    backward   : Morphism B A
    section    : ∀ x → _≈_ A (map backward (map forward x)) x
    retraction : ∀ y → _≈_ B (map forward (map backward y)) y

identityIsomorphism : ∀ {a ℓ} (A : Setoid a ℓ) → Isomorphism A A
identityIsomorphism A = mkIsomorphism (identity A) (identity A) refl≈ refl≈
  where
    refl≈ : ∀ x → _≈_ A x x
    refl≈ = IsEquivalence.reflexive (equivalence A)

inverse : ∀ {a b ℓ₁ ℓ₂} {A : Setoid a ℓ₁} {B : Setoid b ℓ₂} →
          Isomorphism A B → Isomorphism B A
inverse f = mkIsomorphism
  (Isomorphism.backward f)
  (Isomorphism.forward f)
  (Isomorphism.retraction f)
  (Isomorphism.section f)

isomorphismEmbedding : ∀ {a b ℓ₁ ℓ₂}
                       {A : Setoid a ℓ₁} {B : Setoid b ℓ₂} →
                       Isomorphism A B → Embedding A B
isomorphismEmbedding {A = A} f = mkEmbedding
  (Isomorphism.forward f)
  (λ {x} {y} p →
    IsEquivalence.transitive (equivalence A)
      (IsEquivalence.symmetric (equivalence A) (Isomorphism.section f x))
      (IsEquivalence.transitive (equivalence A)
        (respect (Isomorphism.backward f) p)
        (Isomorphism.section f y)))

composeIsomorphism : ∀ {a b c ℓ₁ ℓ₂ ℓ₃}
                     {A : Setoid a ℓ₁} {B : Setoid b ℓ₂} {C : Setoid c ℓ₃} →
                     Isomorphism A B → Isomorphism B C → Isomorphism A C
composeIsomorphism {A = A} {B = B} {C = C} f g = mkIsomorphism
  (compose (Isomorphism.forward f) (Isomorphism.forward g))
  (compose (Isomorphism.backward g) (Isomorphism.backward f))
  (λ x →
    IsEquivalence.transitive (equivalence A)
      (respect (Isomorphism.backward f)
        (Isomorphism.section g (map (Isomorphism.forward f) x)))
      (Isomorphism.section f x))
  (λ z →
    IsEquivalence.transitive (equivalence C)
      (respect (Isomorphism.forward g)
        (Isomorphism.retraction f (map (Isomorphism.backward g) z)))
      (Isomorphism.retraction g z))
