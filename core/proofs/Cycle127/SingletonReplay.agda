{-# OPTIONS --safe --without-K #-}
module Cycle127.SingletonReplay where

-- Cycle 127: exact *raw syntax* agreement is different from the
-- propositional inverse to the pair of variable/equality binders.
-- This Agda model states an admissible proof-construction discipline.
-- It does NOT execute Monad's native source parser or certify its AST.

open import Agda.Primitive using (Level; _⊔_)
open import Agda.Builtin.Sigma using (Σ; _,_; fst; snd)
open import Agda.Builtin.Equality using (_≡_; refl)
open import Cycle126.SingletonContraction as Previous
  using (Fibre; centre; member; Source; collapse; expand;
         source-inverse; retained-inverse; transport; transport-continuation)

private
  variable
    γ ℓ κ δ : Level

-- The only equality eliminator needed by this development.
-- Matching a variable endpoint against its canonical value is J,
-- not K. In particular we do not eliminate arbitrary p : t ≡ t.
J-right : {A : Set ℓ} (x : A)
          (P : (y : A) → x ≡ y → Set κ) →
          P x refl → (y : A) → (q : x ≡ y) → P y q
J-right x P base .x refl = base

-- The literal raw claims are values in a *meta-level source grammar* X.
-- A successful exact comparison must supply this original identity.
-- Equality of raw AST values is NOT a conversion judgment about the
-- object language, nor equality of arbitrary identity witnesses.
record Exact {X : Set δ} (expected : X) : Set δ where
  constructor exact
  field
    submitted : X
    agreement : submitted ≡ expected
open Exact public

-- A source checker that has produced Exact evidence may forget its raw
-- candidate and reconstruct the exact canonical syntax. This is not an
-- equality-reflection rule: the output was already given independently.
recover : {X : Set δ} {expected : X} → Exact expected → X
recover {expected = expected} claim = expected

recovered-agrees : {X : Set δ} {expected : X} →
                   (claim : Exact expected) →
                   submitted claim ≡ recover claim
recovered-agrees claim = agreement claim

canonical-exact : {X : Set δ} (x : X) → Exact x
canonical-exact x = exact x refl

canonical-recovery : {X : Set δ} (x : X) →
                     recover (canonical-exact x) ≡ x
canonical-recovery x = refl

-- Six raw fields, not six trusted proof constructors. This models the
-- source/collapse/expand/law/J/transport comparison boundary in Monad.
-- Monad's StructuralEquality must construct the agreement fields;
-- an untrusted serialized certificate must never supply them directly.
record RawSix {X₁ : Set γ} {X₂ : Set ℓ} {X₃ : Set κ}
              {X₄ : Set δ} {X₅ : Set γ} {X₆ : Set ℓ}
              (a : X₁) (b : X₂) (c : X₃)
              (d : X₄) (e : X₅) (f : X₆) :
              Set (γ ⊔ ℓ ⊔ κ ⊔ δ) where
  constructor raw-six
  field
    raw-source    : Exact a
    raw-collapse  : Exact b
    raw-expand    : Exact c
    raw-law       : Exact d
    raw-J         : Exact e
    raw-transport : Exact f
open RawSix public

-- Replaying a raw value is always authorized by *its own* structural
-- comparison, never by another component's comparison witness.
replay-first : {X₁ : Set γ} {X₂ : Set ℓ} {X₃ : Set κ}
               {X₄ : Set δ} {X₅ : Set γ} {X₆ : Set ℓ}
               {a : X₁} {b : X₂} {c : X₃} {d : X₄} {e : X₅} {f : X₆} →
               RawSix a b c d e f → X₁
replay-first {a = a} _ = a

replay-last : {X₁ : Set γ} {X₂ : Set ℓ} {X₃ : Set κ}
              {X₄ : Set δ} {X₅ : Set γ} {X₆ : Set ℓ}
              {a : X₁} {b : X₂} {c : X₃} {d : X₄} {e : X₅} {f : X₆} →
              RawSix a b c d e f → X₆
replay-last {f = f} _ = f

-- Independently reconstructed original-kernel obligations. The trusted
-- constructor is NOT the raw tuple or a Boolean flag; these fields
-- represent exact dependent judgements after original rechecking.
record Certified
    {Γ : Set γ} {A : Γ → Set ℓ}
    (t : (g : Γ) → A g)
    (C : Source Γ A t → Set κ)
    (base : (g : Γ) → C (expand t g))
    (s : Source Γ A t) : Set (γ ⊔ ℓ ⊔ κ) where
  constructor certified
  field
    retained-law : collapse t (expand t (collapse t s)) ≡ collapse t s
    source-law   : expand t (collapse t s) ≡ s
    actual-goal  : C s
open Certified public

-- This constructor derives the entire result from the original Γ, A, t,
-- C, and base. No raw proof claim is consumed as a derivation.
recheck-original : {Γ : Set γ} {A : Γ → Set ℓ}
  (t : (g : Γ) → A g)
  (C : Source Γ A t → Set κ)
  (base : (g : Γ) → C (expand t g))
  (s : Source Γ A t) → Certified t C base s
recheck-original t C base s =
  certified (retained-inverse t (collapse t s))
            (source-inverse t s)
            (transport-continuation t C base s)

-- Replay stability: the original dependent continuation is checked
-- after its raw syntax agreements, not converted out of a proof flag.
recheck-source-law : {Γ : Set γ} {A : Γ → Set ℓ}
  (t : (g : Γ) → A g)
  (C : Source Γ A t → Set κ)
  (base : (g : Γ) → C (expand t g))
  (s : Source Γ A t) →
  source-law (recheck-original t C base s) ≡ source-inverse t s
recheck-source-law t C base s = refl

-- A continuation depending on BOTH x and p may be transported.
-- The following one explicitly returns the original singleton point.
point-goal : {Γ : Set γ} {A : Γ → Set ℓ}
  (t : (g : Γ) → A g) → Source Γ A t → Set (γ ⊔ ℓ)
point-goal t s = Σ (Source _ _ t) (λ r → r ≡ s)

-- Prefer the original source inverse, including its proof coordinate,
-- rather than projecting value equalities and manufacturing refl proofs.
point-goal-at : {Γ : Set γ} {A : Γ → Set ℓ}
  (t : (g : Γ) → A g) (s : Source Γ A t) →
  expand t (collapse t s) ≡ s
point-goal-at t s = source-inverse t s

-- An actual fixed loop is not erasable from this development. The
-- arbitrary witness p is still explicitly present in the type and term.
retain-fixed-loop : {A : Set ℓ} (t : A) → t ≡ t → t ≡ t
retain-fixed-loop t p = p

-- No postulates, no K, no UIP, no equality reflection, no unsafe proofs.
