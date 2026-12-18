-- Cycle 29: injection, partial injection, total injection, and image inverse.
-- Constructive, universe-polymorphic, proof-relevant reference development.
-- SUBMITTED for Agda checking; no native Monad proof authority.
-- In Agda, total function definitions are governed by termination checking.
-- This is NOT automatically true of arbitrary Monad runtime functions.
{-# OPTIONS --safe --without-K #-}
module Cycle29.Injections where

open import Agda.Primitive using (Level; _⊔_)
open import Agda.Builtin.Equality using (_≡_; refl)
open import Agda.Builtin.Maybe using (Maybe; just; nothing)
open import Agda.Builtin.Sigma using (Σ; _,_; fst; snd)
open import Agda.Builtin.Nat using (Nat; zero; suc)

-- I. Intensional equality and injectivity, with no equality reflection.

sym : ∀ {ℓ} {A : Set ℓ} {x y : A} → x ≡ y → y ≡ x
sym refl = refl

trans : ∀ {ℓ} {A : Set ℓ} {x y z : A} → x ≡ y → y ≡ z → x ≡ z
trans refl q = q

cong : ∀ {a b} {A : Set a} {B : Set b}
       (f : A → B) {x y : A} → x ≡ y → f x ≡ f y
cong f refl = refl

Injective : ∀ {a b} {A : Set a} {B : Set b} → (A → B) → Set (a ⊔ b)
Injective f = ∀ {x y} → f x ≡ f y → x ≡ y

record Injection {a b} (A : Set a) (B : Set b) : Set (a ⊔ b) where
  constructor mkInjection
  field
    to        : A → B
    injective : Injective to

identity-injection : ∀ {a} {A : Set a} → Injection A A
identity-injection = mkInjection (λ x → x) (λ p → p)

compose-injection : ∀ {a b c} {A : Set a} {B : Set b} {C : Set c} →
  Injection A B → Injection B C → Injection A C
compose-injection f g = mkInjection
  (λ x → Injection.to g (Injection.to f x))
  (λ p → Injection.injective f (Injection.injective g p))

compose-associative-pointwise :
  ∀ {a b c d} {A : Set a} {B : Set b} {C : Set c} {D : Set d}
  (f : Injection A B) (g : Injection B C) (h : Injection C D) (x : A) →
  Injection.to (compose-injection (compose-injection f g) h) x ≡
  Injection.to (compose-injection f (compose-injection g h)) x
compose-associative-pointwise f g h x = refl

-- A left inverse is sufficient for injectivity; a global inverse on B
-- is not required, and generally cannot be manufactured.
left-inverse→injective :
  ∀ {a b} {A : Set a} {B : Set b}
  (f : A → B) (g : B → A) →
  (∀ x → g (f x) ≡ x) → Injective f
left-inverse→injective f g retract {x} {y} p =
  trans (sym (retract x)) (trans (cong g p) (retract y))

-- II. Partial functions are total computations returning Maybe.
-- 'Partial' describes their mathematical domain of definition.

record PartialInjection {a b} (A : Set a) (B : Set b) : Set (a ⊔ b) where
  constructor mkPartialInjection
  field
    run : A → Maybe B
    injective-when-defined :
      ∀ {x y : A} {value : B} →
      run x ≡ just value → run y ≡ just value → x ≡ y

record TotalInjection {a b} (A : Set a) (B : Set b) : Set (a ⊔ b) where
  constructor mkTotalInjection
  field
    partial : PartialInjection A B
    total   : ∀ x → Σ B (λ value →
                      PartialInjection.run partial x ≡ just value)

just-injective : ∀ {a} {A : Set a} {x y : A} →
  just x ≡ just y → x ≡ y
just-injective refl = refl

from-injection : ∀ {a b} {A : Set a} {B : Set b} →
  Injection A B → TotalInjection A B
from-injection e = mkTotalInjection
  (mkPartialInjection
    (λ x → just (Injection.to e x))
    (λ px py → Injection.injective e
      (just-injective (trans px (sym py)))))
  (λ x → Injection.to e x , refl)

-- Constructive totalization: no choice axiom is needed because every
-- input comes with its computational image and its equality witness.
to-injection : ∀ {a b} {A : Set a} {B : Set b} →
  TotalInjection A B → Injection A B
to-injection t = mkInjection
  (λ x → fst (TotalInjection.total t x))
  (λ {x} {y} p →
    PartialInjection.injective-when-defined (TotalInjection.partial t)
      (trans (snd (TotalInjection.total t x)) (cong just p))
      (snd (TotalInjection.total t y)))

roundtrip-apply : ∀ {a b} {A : Set a} {B : Set b}
  (e : Injection A B) (x : A) →
  Injection.to (to-injection (from-injection e)) x ≡ Injection.to e x
roundtrip-apply e x = refl

compose-total : ∀ {a b c} {A : Set a} {B : Set b} {C : Set c} →
  TotalInjection A B → TotalInjection B C → TotalInjection A C
compose-total f g =
  from-injection (compose-injection (to-injection f) (to-injection g))

-- III. The image is a dependent Σ type, not the entire codomain.
-- A unique preimage exists on the image of an injection; this is NOT
-- an unrestricted inverse B → A, and no surjectivity is inferred.

Image : ∀ {a b} {A : Set a} {B : Set b} →
  (f : A → B) → B → Set (a ⊔ b)
Image {A = A} f value = Σ A (λ x → f x ≡ value)

preimage-on-image : ∀ {a b} {A : Set a} {B : Set b}
  {f : A → B} {value : B} → Image f value → A
preimage-on-image witness = fst witness

image-retract : ∀ {a b} {A : Set a} {B : Set b}
  (f : A → B) (x : A) →
  preimage-on-image (x , refl) ≡ x
image-retract f x = refl

image-preimage-unique : ∀ {a b} {A : Set a} {B : Set b}
  (e : Injection A B) {value : B}
  (u v : Image (Injection.to e) value) →
  preimage-on-image u ≡ preimage-on-image v
image-preimage-unique e u v =
  Injection.injective e (trans (snd u) (sym (snd v)))

-- IV. A concrete total injection of finite ordinals.
-- No mixfix identifier is necessary; readable names suffice.

data Fin : Nat → Set where
  fzero : ∀ {n} → Fin (suc n)
  fsuc  : ∀ {n} → Fin n → Fin (suc n)

successor-injective : ∀ {n} → Injective (fsuc {n})
successor-injective refl = refl

successor-injection : ∀ {n} → Injection (Fin n) (Fin (suc n))
successor-injection = mkInjection fsuc successor-injective

successor-total-injection : ∀ {n} → TotalInjection (Fin n) (Fin (suc n))
successor-total-injection = from-injection successor-injection

-- V. Proof boundary: no postulate, proof hole, univalence, axiom K,
-- excluded middle, decidable equality or arbitrary inverse was added.
