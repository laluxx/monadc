{-# OPTIONS --safe --without-K #-}
module Cycle55.GeneratedNamespaces where

open import Agda.Builtin.Equality using (_≡_; refl)
open import Agda.Builtin.Bool using (Bool; true; false)
open import Agda.Builtin.List using (List; []; _∷_)

-- This is an executable mechanization CANDIDATE: pointwise categorical
-- presentation laws. It is NOT a proof of data positivity, module telescope
-- soundness, unification, native elaboration or independent kernel correctness.

record Presentation (Name Origin Type : Set) : Set where
  constructor presentation
  field
    name   : Name
    origin : Origin
    type   : Type
open Presentation

-- Mutaform operations act on presentations; semantic identity and type
-- are definitional invariants. There is no need for proof irrelevance.
relabel : ∀ {N O T : Set} → (N → N) → Presentation N O T → Presentation N O T
relabel f (presentation n o t) = presentation (f n) o t

origin-preserved : ∀ {N O T : Set} (f : N → N) (p : Presentation N O T) →
                   origin (relabel f p) ≡ origin p
origin-preserved f (presentation n o t) = refl

type-preserved : ∀ {N O T : Set} (f : N → N) (p : Presentation N O T) →
                 type (relabel f p) ≡ type p
type-preserved f (presentation n o t) = refl

-- A category of TOTAL presentation transformations. Its laws are stated
-- pointwise: function extensionality is not postulated or assumed.
record Map (N : Set) : Set where
  constructor map
  field
    action : N → N
open Map

id-map : ∀ {N : Set} → Map N
id-map = map (λ x → x)

infixr 9 _∘_
_∘_ : ∀ {N : Set} → Map N → Map N → Map N
(map f) ∘ (map g) = map (λ x → f (g x))

apply-map : ∀ {N O T : Set} → Map N → Presentation N O T → Presentation N O T
apply-map (map f) = relabel f

left-identity : ∀ {N O T : Set} (f : Map N) (p : Presentation N O T) →
                apply-map (id-map ∘ f) p ≡ apply-map f p
left-identity (map f) (presentation n o t) = refl

right-identity : ∀ {N O T : Set} (f : Map N) (p : Presentation N O T) →
                 apply-map (f ∘ id-map) p ≡ apply-map f p
right-identity (map f) (presentation n o t) = refl

associative : ∀ {N O T : Set} (f g h : Map N) (p : Presentation N O T) →
              apply-map ((f ∘ g) ∘ h) p ≡ apply-map (f ∘ (g ∘ h)) p
associative (map f) (map g) (map h) (presentation n o t) = refl

composition-on-presentations : ∀ {N O T : Set} (f g : Map N) (p : Presentation N O T) →
                               apply-map (f ∘ g) p ≡ apply-map f (apply-map g p)
composition-on-presentations (map f) (map g) (presentation n o t) = refl

-- A pair of presentations has ONE printed source name, but two distinct
-- semantic namespace slots. There is no equality assumption for their origins.
record Generated (Name ObjectOrigin ModuleOrigin Type : Set) : Set where
  constructor generated
  field
    label         : Name
    object-origin : ObjectOrigin
    module-origin : ModuleOrigin
    object-type   : Type
open Generated

object-view : ∀ {N O M T : Set} → Generated N O M T → Presentation N O T
object-view (generated n o m t) = presentation n o t

module-view : ∀ {N O M T : Set} → Generated N O M T → (X : Set) → X → Presentation N M X
module-view (generated n o m t) _ mt = presentation n m mt

same-presentation-name : ∀ {N O M T : Set} (g : Generated N O M T)
                         (X : Set) (x : X) →
                         name (object-view g) ≡ name (module-view g X x)
same-presentation-name (generated n o m t) X x = refl

-- Ordinary module copies are explicitly distinguished from direct qualified
-- references. This Boolean result is not a kernel certification.
data ConstructorRoute : Set where
  direct  : ConstructorRoute
  opened  : ConstructorRoute
  copied  : ConstructorRoute
  bare    : ConstructorRoute

can-reference : ConstructorRoute → Bool
can-reference direct = true
can-reference opened = true
can-reference copied = false
can-reference bare = false

copy-cannot-expose : can-reference copied ≡ false
copy-cannot-expose = refl

bare-cannot-expose : can-reference bare ≡ false
bare-cannot-expose = refl

-- No postulates, no unsafe pragmas, no extensionality, and no equality
-- reflection. Cycle 56 must add dependent telescope *reindexing* laws,
-- not mislabel these finite presentation theorems as full kernel soundness.
