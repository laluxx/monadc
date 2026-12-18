-- Cycle 50: semantic reindexing of dependent contextual programs.
--
-- IMPORTANT: this is an *independent mathematical semantic model*, not an
-- intensional syntax AST, not a theorem certificate for Monad, and not
-- a mechanized normalization proof of the complete λΠΣ𝒰IdJ calculus.
-- Agda typechecking is an acceptance obligation (not run in this environment).
--
-- Hu & Pientka, DeLaM, POPL 2025: https://arxiv.org/abs/2404.17065
-- Hu, Jang & Pientka, modal dependent NbE, JFP 2023.

module Cycle50.DependentModal where

open import Agda.Primitive using (Level; _⊔_)
open import Agda.Builtin.Equality using (_≡_; refl)

private
  variable
    γ δ θ α : Level
    Γ : Set γ
    Δ : Set δ
    Θ : Set θ

-- This record is the *semantic interpretation* of a future checked box.
-- It is NOT an implementation of quotation: treating all functions as
-- syntax would destroy intensional inspection and stage separation.
record Interpretation {γ α : Level}
                      (Γ : Set γ) (A : Γ → Set α) : Set (γ ⊔ α) where
  constructor interpret
  field
    run : (ρ : Γ) → A ρ

open Interpretation public

-- Substitution in contexts is contravariant reindexing of families.
reindex : {Γ : Set γ} {Δ : Set δ} {A : Γ → Set α} →
          (σ : Δ → Γ) → Interpretation Γ A →
          Interpretation Δ (λ δ₀ → A (σ δ₀))
reindex σ (interpret f) = interpret (λ ρ → f (σ ρ))

identity-env : Γ → Γ
identity-env ρ = ρ

compose-env : (Δ → Γ) → (Θ → Δ) → Θ → Γ
compose-env σ τ ρ = σ (τ ρ)

-- Pointwise equality avoids function extensionality entirely.
reindex-identity : {Γ : Set γ} {A : Γ → Set α} →
                   (q : Interpretation Γ A) (ρ : Γ) →
                   run (reindex identity-env q) ρ ≡ run q ρ
reindex-identity q ρ = refl

reindex-composition : {Γ : Set γ} {Δ : Set δ} {Θ : Set θ}
                      {A : Γ → Set α} →
                      (q : Interpretation Γ A) (σ : Δ → Γ)
                      (τ : Θ → Δ) (ρ : Θ) →
                      run (reindex τ (reindex σ q)) ρ ≡
                      run (reindex (compose-env σ τ) q) ρ
reindex-composition q σ τ ρ = refl

-- Dependency on proof identity is retained by the eliminator's motive.
-- There are *two* dependent indices: endpoint y and equality proof p.
J : {A : Set α} {x : A} →
    (P : (y : A) → x ≡ y → Set δ) →
    P x refl → (y : A) (p : x ≡ y) → P y p
J P base ._ refl = base

J-β : {A : Set α} {x : A} →
      (P : (y : A) → x ≡ y → Set δ) (base : P x refl) →
      J P base x refl ≡ base
J-β P base = refl

-- A checked syntactic box must *subsequently* interpret to this record.
-- The reverse direction is forbidden: Interpretation does NOT provide
-- quote, Term, DMTyping, unquoteTC, or an oracle for code generation.
