{-# OPTIONS --safe --without-K #-}

module Cycle120.SignatureExtension where

open import Agda.Builtin.Nat using (Nat; zero; suc)
open import Agda.Builtin.List using (List; []; _∷_)

-- A simply typed model of nominal signature extension, not refinement of
-- Monad's dependent kernel, quotation algorithm or native implementation.

data Ty : Set where
  nominal : Nat → Ty
  _⇒_ : Ty → Ty → Ty

data Term : Set where
  var : Nat → Term
  global : Nat → Term
  lam : Ty → Term → Term
  app : Term → Term → Term

data Policy : Set where
  transparent hidden : Policy

data Decl : Set where
  object : Nat → Ty → Decl
  define : Nat → Ty → Term → Policy → Decl

Signature = List Decl
Context = List Ty

data Local : Context → Nat → Ty → Set where
  here : ∀ {Γ A} → Local (A ∷ Γ) zero A
  there : ∀ {Γ A B i} → Local Γ i A → Local (B ∷ Γ) (suc i) A

data Member : Signature → Nat → Ty → Set where
  object-here : ∀ {Σ id A} → Member (object id A ∷ Σ) id A
  definition-here : ∀ {Σ id A body p} → Member (define id A body p ∷ Σ) id A
  older : ∀ {Σ id A d} → Member Σ id A → Member (d ∷ Σ) id A

data Typed (Σ : Signature) : Context → Term → Ty → Set where
  local-var : ∀ {Γ i A} → Local Γ i A → Typed Σ Γ (var i) A
  named : ∀ {Γ id A} → Member Σ id A → Typed Σ Γ (global id) A
  lambda : ∀ {Γ A B b} → Typed Σ (A ∷ Γ) b B → Typed Σ Γ (lam A b) (A ⇒ B)
  apply : ∀ {Γ A B f x} → Typed Σ Γ f (A ⇒ B) → Typed Σ Γ x A → Typed Σ Γ (app f x) B

-- Prefix extension preserves old nominal evidence, including its exact type.
weaken-typing : ∀ {Σ Γ t A d} → Typed Σ Γ t A → Typed (d ∷ Σ) Γ t A
weaken-typing (local-var local) = local-var local
weaken-typing (named member) = named (older member)
weaken-typing (lambda body) = lambda (weaken-typing body)
weaken-typing (apply f x) = apply (weaken-typing f) (weaken-typing x)

data Prefix : Signature → Signature → Set where
  same : ∀ {Σ} → Prefix Σ Σ
  step : ∀ {Σ Θ d} → Prefix Σ Θ → Prefix Σ (d ∷ Θ)

member-through-prefix : ∀ {Σ Θ id A} → Prefix Σ Θ → Member Σ id A → Member Θ id A
member-through-prefix same member = member
member-through-prefix (step prefix) member = older (member-through-prefix prefix member)

typing-through-prefix : ∀ {Σ Θ Γ t A} → Prefix Σ Θ → Typed Σ Γ t A → Typed Θ Γ t A
typing-through-prefix same proof = proof
typing-through-prefix (step prefix) proof = weaken-typing (typing-through-prefix prefix proof)

-- Declaration validity binds type/body evidence to the exact predecessor.
data Empty : Set where

data Apart : Nat → Nat → Set where
  zero-suc : ∀ {n} → Apart zero (suc n)
  suc-zero : ∀ {n} → Apart (suc n) zero
  suc-suc : ∀ {n m} → Apart n m → Apart (suc n) (suc m)

identifier : Decl → Nat
identifier (object id _) = id
identifier (define id _ _ _) = id

data Fresh : Nat → Signature → Set where
  empty : ∀ {id} → Fresh id []
  fresh : ∀ {id d Σ} → Apart id (identifier d) → Fresh id Σ → Fresh id (d ∷ Σ)

apart-irreflexive : ∀ {id} → Apart id id → Empty
apart-irreflexive (suc-suc apart) = apart-irreflexive apart

fresh-excludes-member : ∀ {Σ id A} → Fresh id Σ → Member Σ id A → Empty
fresh-excludes-member (fresh apart _) object-here = apart-irreflexive apart
fresh-excludes-member (fresh apart _) definition-here = apart-irreflexive apart
fresh-excludes-member (fresh _ rest) (older member) = fresh-excludes-member rest member

data Checked : Signature → Set where
  root : Checked []
  data-step : ∀ {Σ id A} → Checked Σ → Fresh id Σ → Checked (object id A ∷ Σ)
  definition-step : ∀ {Σ id A body policy} →
    Checked Σ → Fresh id Σ → Typed Σ [] body A →
    Checked (define id A body policy ∷ Σ)

-- Opacity is a syntactic premise for delta, independent of ordinary typing.
data TransparentMember : Signature → Nat → Term → Ty → Set where
  transparent-here : ∀ {Σ id A body} →
    TransparentMember (define id A body transparent ∷ Σ) id body A
  transparent-older : ∀ {Σ d id body A} →
    TransparentMember Σ id body A → TransparentMember (d ∷ Σ) id body A

data TypedDelta (Σ : Signature) (id : Nat) (body : Term) (A : Ty) : Set where
  delta : TransparentMember Σ id body A →
    Typed Σ [] (global id) A → Typed Σ [] body A → TypedDelta Σ id body A

-- Here target typing follows by proved signature weakening, rather than
-- an assumed general subject-reduction theorem for dependent definitions.
new-transparent-delta : ∀ {Σ id A body} →
  Typed Σ [] body A → TypedDelta (define id A body transparent ∷ Σ) id body A
new-transparent-delta body = delta transparent-here (named definition-here) (weaken-typing body)
