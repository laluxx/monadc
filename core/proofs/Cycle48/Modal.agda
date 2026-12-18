-- Cycle 48 independent Agda counterpart: type-preserving contextual evaluation.
-- Research roots: Hu & Pientka, ESOP 2024, DOI:10.1007/978-3-031-57262-3_3
-- This source is NOT considered mechanized until Agda actually typechecks it.
module Cycle48.Modal where

open import Agda.Builtin.Nat using (Nat; zero; suc; _+_)
open import Agda.Builtin.Unit using (⊤; tt)
open import Agda.Builtin.Sigma using (Σ; _,_; fst; snd)

data Ty : Set where
  ℕ   : Ty
  𝟙   : Ty
  _⇒_ : Ty → Ty → Ty

infixr 20 _⇒_

⟦_⟧ : Ty → Set
⟦ ℕ ⟧     = Nat
⟦ 𝟙 ⟧     = ⊤
⟦ A ⇒ B ⟧ = ⟦ A ⟧ → ⟦ B ⟧

data Ctx : Set where
  ε   : Ctx
  _▻_ : Ctx → Ty → Ctx

infixl 25 _▻_

Env : Ctx → Set
Env ε       = ⊤
Env (Γ ▻ A) = Σ (Env Γ) (λ _ → ⟦ A ⟧)

data Var : Ctx → Ty → Set where
  vz : ∀ {Γ A} → Var (Γ ▻ A) A
  vs : ∀ {Γ A B} → Var Γ A → Var (Γ ▻ B) A

lookup : ∀ {Γ A} → Var Γ A → Env Γ → ⟦ A ⟧
lookup vz     (_ , a) = a
lookup (vs i) (ρ , _) = lookup i ρ

infixl 32 _⊕_
infixl 35 _·_

data Term : Ctx → Ty → Set where
  var  : ∀ {Γ A} → Var Γ A → Term Γ A
  nat  : ∀ {Γ} → Nat → Term Γ ℕ
  unit : ∀ {Γ} → Term Γ 𝟙
  _⊕_  : ∀ {Γ} → Term Γ ℕ → Term Γ ℕ → Term Γ ℕ
  lam  : ∀ {Γ A B} → Term (Γ ▻ A) B → Term Γ (A ⇒ B)
  _·_  : ∀ {Γ A B} → Term Γ (A ⇒ B) → Term Γ A → Term Γ B

eval-term : ∀ {Γ A} → Term Γ A → Env Γ → ⟦ A ⟧
eval-term (var i)   ρ = lookup i ρ
eval-term (nat n)   ρ = n
eval-term unit      ρ = tt
eval-term (x ⊕ y)   ρ = eval-term x ρ + eval-term y ρ
eval-term (lam body) ρ = λ x → eval-term body (ρ , x)
eval-term (f · x)   ρ = (eval-term f ρ) (eval-term x ρ)

-- Contextual necessity: code open in Γ with verified object type A.
data Box : Ctx → Ty → Set where
  box : ∀ {Γ A} → Term Γ A → Box Γ A

quote : ∀ {Γ A} → Term Γ A → Box Γ A
quote = box

-- Main typed evaluation principle: no erased context and no raw Term cast.
eval : ∀ {Γ A} → Box Γ A → Env Γ → ⟦ A ⟧
eval (box t) ρ = eval-term t ρ

eval-closed : ∀ {A} → Box ε A → ⟦ A ⟧
eval-closed q = eval q tt

-- Structural simultaneous substitutions represent open splicing.
data Sub (Γ : Ctx) : Ctx → Set where
  ∅   : Sub Γ ε
  _,_ : ∀ {Δ A} → Sub Γ Δ → Term Γ A → Sub Γ (Δ ▻ A)

sub-lookup : ∀ {Γ Δ A} → Var Δ A → Sub Γ Δ → Term Γ A
sub-lookup vz     (_ , t) = t
sub-lookup (vs i) (σ , _) = sub-lookup i σ

lift-renaming : ∀ {Γ Δ B} → (∀ {A} → Var Δ A → Var Γ A) →
                (∀ {A} → Var (Δ ▻ B) A → Var (Γ ▻ B) A)
lift-renaming ρ vz = vz
lift-renaming ρ (vs i) = vs (ρ i)

rename : ∀ {Γ Δ A} → (∀ {B} → Var Δ B → Var Γ B) → Term Δ A → Term Γ A
rename ρ (var i)    = var (ρ i)
rename ρ (nat n)    = nat n
rename ρ unit       = unit
rename ρ (x ⊕ y)    = rename ρ x ⊕ rename ρ y
rename ρ (lam body) = lam (rename (lift-renaming ρ) body)
rename ρ (f · x)    = rename ρ f · rename ρ x

weaken : ∀ {Γ A B} → Term Γ A → Term (Γ ▻ B) A
weaken t = rename vs t

weaken-sub : ∀ {Γ Δ B} → Sub Γ Δ → Sub (Γ ▻ B) Δ
weaken-sub ∅       = ∅
weaken-sub (σ , t) = weaken-sub σ , weaken t

lift-sub : ∀ {Γ Δ A} → Sub Γ Δ → Sub (Γ ▻ A) (Δ ▻ A)
lift-sub σ = weaken-sub σ , var vz

substitute : ∀ {Γ Δ A} → Term Δ A → Sub Γ Δ → Term Γ A
substitute (var i)    σ = sub-lookup i σ
substitute (nat n)    σ = nat n
substitute unit       σ = unit
substitute (x ⊕ y)    σ = substitute x σ ⊕ substitute y σ
substitute (lam body) σ = lam (substitute body (lift-sub σ))
substitute (f · x)    σ = substitute f σ · substitute x σ

splice : ∀ {Γ Δ A} → Box Δ A → Sub Γ Δ → Box Γ A
splice (box t) σ = box (substitute t σ)
