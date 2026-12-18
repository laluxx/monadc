-- Cycle 26 — structural induction for scope-indexed λΠΣ𝒰Id raw syntax.
-- This is a submitted Agda proof development, NOT YET CHECKED by Agda.
-- Only builtins are used. The object-language calculus has 16 constructors.
-- The arity-indexed raw syntax is NOT a well-typed dependent calculus.
-- Metatheorems here concern raw renaming and substitution ONLY.
-- No postulates, holes, safe-bypass flags, or general recursion.
{-# OPTIONS --safe --without-K #-}
module Cycle26.Structural where

open import Agda.Builtin.Nat using (Nat; zero; suc)
open import Agda.Builtin.Equality using (_≡_; refl)

-- I. Finite variables and raw syntax with an intrinsic scope index.

data Fin : Nat → Set where
  fzero : ∀ {n} → Fin (suc n)
  fsuc  : ∀ {n} → Fin n → Fin (suc n)

-- Every object-language constructor has its actual binder arity.
-- In particular J binds y and p in its motive, not in its other fields.
data Term : Nat → Set where
  var   : ∀ {n} → Fin n → Term n
  sort  : ∀ {n} → Nat → Term n
  pi    : ∀ {n} → Term n → Term (suc n) → Term n
  lam   : ∀ {n} → Term n → Term (suc n) → Term n
  app   : ∀ {n} → Term n → Term n → Term n
  sigma : ∀ {n} → Term n → Term (suc n) → Term n
  pair  : ∀ {n} → Term n → Term n → Term n → Term n
  fst   : ∀ {n} → Term n → Term n
  snd   : ∀ {n} → Term n → Term n
  unit  : ∀ {n} → Term n
  star  : ∀ {n} → Term n
  id    : ∀ {n} → Term n → Term n → Term n → Term n
  reflᵀ : ∀ {n} → Term n → Term n → Term n
  j     : ∀ {n} → Term n → Term n → Term (suc (suc n)) →
          Term n → Term n → Term n → Term n
  letin : ∀ {n} → Term n → Term n → Term (suc n) → Term n
  ann   : ∀ {n} → Term n → Term n → Term n

Ren : Nat → Nat → Set
Ren n m = Fin n → Fin m

Sub : Nat → Nat → Set
Sub n m = Fin n → Term m

-- II. Renaming and binder lifting.

lift-ren : ∀ {n m} → Ren n m → Ren (suc n) (suc m)
lift-ren ρ fzero    = fzero
lift-ren ρ (fsuc i) = fsuc (ρ i)

rename : ∀ {n m} → Ren n m → Term n → Term m
rename ρ (var i)          = var (ρ i)
rename ρ (sort ℓ)         = sort ℓ
rename ρ (pi A B)         = pi (rename ρ A) (rename (lift-ren ρ) B)
rename ρ (lam A t)        = lam (rename ρ A) (rename (lift-ren ρ) t)
rename ρ (app f x)        = app (rename ρ f) (rename ρ x)
rename ρ (sigma A B)      = sigma (rename ρ A) (rename (lift-ren ρ) B)
rename ρ (pair x y S)     = pair (rename ρ x) (rename ρ y) (rename ρ S)
rename ρ (fst p)          = fst (rename ρ p)
rename ρ (snd p)          = snd (rename ρ p)
rename ρ unit             = unit
rename ρ star             = star
rename ρ (id A x y)       = id (rename ρ A) (rename ρ x) (rename ρ y)
rename ρ (reflᵀ A x)       = reflᵀ (rename ρ A) (rename ρ x)
rename ρ (j A x P b y p)  = j (rename ρ A) (rename ρ x)
                                (rename (lift-ren (lift-ren ρ)) P)
                                (rename ρ b) (rename ρ y) (rename ρ p)
rename ρ (letin A x t)    = letin (rename ρ A) (rename ρ x)
                                  (rename (lift-ren ρ) t)
rename ρ (ann t A)        = ann (rename ρ t) (rename ρ A)

-- III. Simultaneous substitution. Weakening is a renaming, not a cast.

lift-sub : ∀ {n m} → Sub n m → Sub (suc n) (suc m)
lift-sub σ fzero    = var fzero
lift-sub σ (fsuc i) = rename fsuc (σ i)

subst : ∀ {n m} → Sub n m → Term n → Term m
subst σ (var i)         = σ i
subst σ (sort ℓ)        = sort ℓ
subst σ (pi A B)        = pi (subst σ A) (subst (lift-sub σ) B)
subst σ (lam A t)       = lam (subst σ A) (subst (lift-sub σ) t)
subst σ (app f x)       = app (subst σ f) (subst σ x)
subst σ (sigma A B)     = sigma (subst σ A) (subst (lift-sub σ) B)
subst σ (pair x y S)    = pair (subst σ x) (subst σ y) (subst σ S)
subst σ (fst p)         = fst (subst σ p)
subst σ (snd p)         = snd (subst σ p)
subst σ unit            = unit
subst σ star            = star
subst σ (id A x y)      = id (subst σ A) (subst σ x) (subst σ y)
subst σ (reflᵀ A x)      = reflᵀ (subst σ A) (subst σ x)
subst σ (j A x P b y p) = j (subst σ A) (subst σ x)
                              (subst (lift-sub (lift-sub σ)) P)
                              (subst σ b) (subst σ y) (subst σ p)
subst σ (letin A x t)   = letin (subst σ A) (subst σ x)
                                (subst (lift-sub σ) t)
subst σ (ann t A)       = ann (subst σ t) (subst σ A)

-- IV. Equational reasoning requires no functional extensionality.
-- We carry pointwise hypotheses through binders.

cong : ∀ {A B : Set} (f : A → B) {x y : A} → x ≡ y → f x ≡ f y
cong f refl = refl

lift-id : ∀ {n} {ρ : Ren n n} →
          (∀ i → ρ i ≡ i) → ∀ i → lift-ren ρ i ≡ i
lift-id p fzero    = refl
lift-id p (fsuc i) = cong fsuc (p i)

lift-comp : ∀ {n m k} {ρ : Ren n m} {τ : Ren m k} {υ : Ren n k} →
            (∀ i → τ (ρ i) ≡ υ i) →
            ∀ i → lift-ren τ (lift-ren ρ i) ≡ lift-ren υ i
lift-comp p fzero    = refl
lift-comp p (fsuc i) = cong fsuc (p i)

-- lift twice: precisely the proof-relevant J-motive case.
lift²-comp : ∀ {n m k} {ρ : Ren n m} {τ : Ren m k} {υ : Ren n k} →
             (∀ i → τ (ρ i) ≡ υ i) →
             ∀ i → lift-ren (lift-ren τ) (lift-ren (lift-ren ρ) i)
                 ≡ lift-ren (lift-ren υ) i
lift²-comp p = lift-comp (lift-comp p)

-- V. Complete structural induction for rename-id.

rename-id-general : ∀ {n} (ρ : Ren n n) → (∀ i → ρ i ≡ i) →
                    (t : Term n) → rename ρ t ≡ t
rename-id-general ρ p (var i) = cong var (p i)
rename-id-general ρ p (sort ℓ) = refl
rename-id-general ρ p (pi A B)
  rewrite rename-id-general ρ p A
        | rename-id-general (lift-ren ρ) (lift-id p) B = refl
rename-id-general ρ p (lam A t)
  rewrite rename-id-general ρ p A
        | rename-id-general (lift-ren ρ) (lift-id p) t = refl
rename-id-general ρ p (app f x)
  rewrite rename-id-general ρ p f | rename-id-general ρ p x = refl
rename-id-general ρ p (sigma A B)
  rewrite rename-id-general ρ p A
        | rename-id-general (lift-ren ρ) (lift-id p) B = refl
rename-id-general ρ p (pair x y S)
  rewrite rename-id-general ρ p x | rename-id-general ρ p y
        | rename-id-general ρ p S = refl
rename-id-general ρ p (fst x) rewrite rename-id-general ρ p x = refl
rename-id-general ρ p (snd x) rewrite rename-id-general ρ p x = refl
rename-id-general ρ p unit = refl
rename-id-general ρ p star = refl
rename-id-general ρ p (id A x y)
  rewrite rename-id-general ρ p A | rename-id-general ρ p x
        | rename-id-general ρ p y = refl
rename-id-general ρ p (reflᵀ A x)
  rewrite rename-id-general ρ p A | rename-id-general ρ p x = refl
rename-id-general ρ p (j A x P b y q)
  rewrite rename-id-general ρ p A
        | rename-id-general ρ p x
        | rename-id-general (lift-ren (lift-ren ρ)) (lift-id (lift-id p)) P
        | rename-id-general ρ p b
        | rename-id-general ρ p y
        | rename-id-general ρ p q = refl
rename-id-general ρ p (letin A x t)
  rewrite rename-id-general ρ p A | rename-id-general ρ p x
        | rename-id-general (lift-ren ρ) (lift-id p) t = refl
rename-id-general ρ p (ann t A)
  rewrite rename-id-general ρ p t | rename-id-general ρ p A = refl

rename-id : ∀ {n} (t : Term n) → rename (λ i → i) t ≡ t
rename-id t = rename-id-general (λ i → i) (λ i → refl) t

-- VI. Composition: generalize the induction hypothesis to an arbitrary υ.

rename-comp-general : ∀ {n m k} (ρ : Ren n m) (τ : Ren m k)
                      (υ : Ren n k) → (∀ i → τ (ρ i) ≡ υ i) →
                      (t : Term n) → rename τ (rename ρ t) ≡ rename υ t
rename-comp-general ρ τ υ p (var i) = cong var (p i)
rename-comp-general ρ τ υ p (sort ℓ) = refl
rename-comp-general ρ τ υ p (pi A B)
  rewrite rename-comp-general ρ τ υ p A
        | rename-comp-general (lift-ren ρ) (lift-ren τ) (lift-ren υ)
                              (lift-comp p) B = refl
rename-comp-general ρ τ υ p (lam A t)
  rewrite rename-comp-general ρ τ υ p A
        | rename-comp-general (lift-ren ρ) (lift-ren τ) (lift-ren υ)
                              (lift-comp p) t = refl
rename-comp-general ρ τ υ p (app f x)
  rewrite rename-comp-general ρ τ υ p f
        | rename-comp-general ρ τ υ p x = refl
rename-comp-general ρ τ υ p (sigma A B)
  rewrite rename-comp-general ρ τ υ p A
        | rename-comp-general (lift-ren ρ) (lift-ren τ) (lift-ren υ)
                              (lift-comp p) B = refl
rename-comp-general ρ τ υ p (pair x y S)
  rewrite rename-comp-general ρ τ υ p x
        | rename-comp-general ρ τ υ p y
        | rename-comp-general ρ τ υ p S = refl
rename-comp-general ρ τ υ p (fst x)
  rewrite rename-comp-general ρ τ υ p x = refl
rename-comp-general ρ τ υ p (snd x)
  rewrite rename-comp-general ρ τ υ p x = refl
rename-comp-general ρ τ υ p unit = refl
rename-comp-general ρ τ υ p star = refl
rename-comp-general ρ τ υ p (id A x y)
  rewrite rename-comp-general ρ τ υ p A
        | rename-comp-general ρ τ υ p x
        | rename-comp-general ρ τ υ p y = refl
rename-comp-general ρ τ υ p (reflᵀ A x)
  rewrite rename-comp-general ρ τ υ p A
        | rename-comp-general ρ τ υ p x = refl
rename-comp-general ρ τ υ p (j A x P b y q)
  rewrite rename-comp-general ρ τ υ p A
        | rename-comp-general ρ τ υ p x
        | rename-comp-general (lift-ren (lift-ren ρ))
                              (lift-ren (lift-ren τ))
                              (lift-ren (lift-ren υ)) (lift²-comp p) P
        | rename-comp-general ρ τ υ p b
        | rename-comp-general ρ τ υ p y
        | rename-comp-general ρ τ υ p q = refl
rename-comp-general ρ τ υ p (letin A x t)
  rewrite rename-comp-general ρ τ υ p A
        | rename-comp-general ρ τ υ p x
        | rename-comp-general (lift-ren ρ) (lift-ren τ) (lift-ren υ)
                              (lift-comp p) t = refl
rename-comp-general ρ τ υ p (ann t A)
  rewrite rename-comp-general ρ τ υ p t
        | rename-comp-general ρ τ υ p A = refl

rename-comp : ∀ {n m k} (ρ : Ren n m) (τ : Ren m k)
              (t : Term n) →
              rename τ (rename ρ t) ≡ rename (λ i → τ (ρ i)) t
rename-comp ρ τ t = rename-comp-general ρ τ (λ i → τ (ρ i)) (λ i → refl) t

-- VII. Identity substitution, with the binder law proved pointwise.

lift-sub-id : ∀ {n} {σ : Sub n n} →
              (∀ i → σ i ≡ var i) → ∀ i → lift-sub σ i ≡ var i
lift-sub-id p fzero    = refl
lift-sub-id p (fsuc i) rewrite p i = refl

subst-id-general : ∀ {n} (σ : Sub n n) → (∀ i → σ i ≡ var i) →
                   (t : Term n) → subst σ t ≡ t
subst-id-general σ p (var i) = p i
subst-id-general σ p (sort ℓ) = refl
subst-id-general σ p (pi A B)
  rewrite subst-id-general σ p A
        | subst-id-general (lift-sub σ) (lift-sub-id p) B = refl
subst-id-general σ p (lam A t)
  rewrite subst-id-general σ p A
        | subst-id-general (lift-sub σ) (lift-sub-id p) t = refl
subst-id-general σ p (app f x)
  rewrite subst-id-general σ p f | subst-id-general σ p x = refl
subst-id-general σ p (sigma A B)
  rewrite subst-id-general σ p A
        | subst-id-general (lift-sub σ) (lift-sub-id p) B = refl
subst-id-general σ p (pair x y S)
  rewrite subst-id-general σ p x | subst-id-general σ p y
        | subst-id-general σ p S = refl
subst-id-general σ p (fst x) rewrite subst-id-general σ p x = refl
subst-id-general σ p (snd x) rewrite subst-id-general σ p x = refl
subst-id-general σ p unit = refl
subst-id-general σ p star = refl
subst-id-general σ p (id A x y)
  rewrite subst-id-general σ p A | subst-id-general σ p x
        | subst-id-general σ p y = refl
subst-id-general σ p (reflᵀ A x)
  rewrite subst-id-general σ p A | subst-id-general σ p x = refl
subst-id-general σ p (j A x P b y q)
  rewrite subst-id-general σ p A
        | subst-id-general σ p x
        | subst-id-general (lift-sub (lift-sub σ))
                            (lift-sub-id (lift-sub-id p)) P
        | subst-id-general σ p b
        | subst-id-general σ p y
        | subst-id-general σ p q = refl
subst-id-general σ p (letin A x t)
  rewrite subst-id-general σ p A | subst-id-general σ p x
        | subst-id-general (lift-sub σ) (lift-sub-id p) t = refl
subst-id-general σ p (ann t A)
  rewrite subst-id-general σ p t | subst-id-general σ p A = refl

subst-id : ∀ {n} (t : Term n) → subst var t ≡ t
subst-id t = subst-id-general var (λ i → refl) t
