-- Cycle49.Fusion: intrinsically typed modal substitution equations.
-- Hu & Pientka, TOPLAS 46(4), DOI 10.1145/3707203.
-- https://doi.org/10.1145/3707203
-- PLFA Substitution: https://plfa.github.io/Substitution/
-- Candidate Agda mechanization; NOT claimed checked until `agda` succeeds.
-- The general extensional eval/substitution theorem is NOT proved here.
module Cycle49.Fusion where

open import Agda.Builtin.Equality using (_≡_; refl)
open import Cycle48.Modal

cong : ∀ {A B : Set} {x y : A} (f : A → B) → x ≡ y → f x ≡ f y
cong f refl = refl

cong₂ : ∀ {A B C : Set} {x x' : A} {y y' : B}
       (f : A → B → C) → x ≡ x' → y ≡ y' → f x y ≡ f x' y'
cong₂ f refl refl = refl

-- I. A simultaneous substitution is a typed environment of object terms.

identity-sub : (Γ : Ctx) → Sub Γ Γ
identity-sub ε       = ∅
identity-sub (Γ ▻ A) = lift-sub (identity-sub Γ)

compose-sub : ∀ {Γ Δ Θ} → Sub Δ Θ → Sub Γ Δ → Sub Γ Θ
compose-sub ∅       τ = ∅
compose-sub (σ , t) τ = compose-sub σ τ , substitute t τ

-- II. The variable case of substitution identity is inductive in the
--     context, not a test of equality of host-language closures.

identity-var : ∀ {Γ A} (i : Var Γ A) → sub-lookup i (identity-sub Γ) ≡ var i
identity-var vz     = refl
identity-var (vs i) = cong (rename vs) (identity-var i)

identity-term : ∀ {Γ A} (t : Term Γ A) → substitute t (identity-sub Γ) ≡ t
identity-term (var i)    = identity-var i
identity-term (nat n)    = refl
identity-term unit       = refl
identity-term (x ⊕ y)    = cong₂ _⊕_ (identity-term x) (identity-term y)
identity-term (lam body) = cong lam (identity-term body)
identity-term (f · x)    = cong₂ _·_ (identity-term f) (identity-term x)

-- III. Two definitional modal computation laws, neither assuming
--      extensionality of object-language functions.

quote-eval-β : ∀ {Γ A} (t : Term Γ A) (ρ : Env Γ) →
               eval (quote t) ρ ≡ eval-term t ρ
quote-eval-β t ρ = refl

splice-quote-β : ∀ {Γ Δ A} (t : Term Δ A) (σ : Sub Γ Δ) →
                 splice (quote t) σ ≡ quote (substitute t σ)
splice-quote-β t σ = refl

-- IV. OPEN: general fusion requires a type-indexed logical relation at
-- arrow types (or a separately justified extensionality principle).
-- No fake `refl`, postulate, hole, or proof-issuing Boolean appears here.
