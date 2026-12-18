{-# OPTIONS --safe --without-K #-}
module Cycle64.ScopedCore where

-- A mechanically checkable (with Agda installed) candidate.  Nothing here
-- postulates a theorem or imports the implementation of monadc.  The
-- distinction between syntax laws and kernel soundness is intentional.
-- The universe of indices is Nat; Fin makes ill-scoped variables unrepresentable.

open import Agda.Builtin.Nat using (Nat; zero; suc)
open import Agda.Builtin.Bool using (Bool; true; false)
open import Agda.Builtin.Equality using (_≡_; refl)

infixr 9 _∘_

cong : {A B : Set} (f : A → B) {x y : A} → x ≡ y → f x ≡ f y
cong f refl = refl

cong₂ : {A B C : Set} (f : A → B → C) {x x′ : A} {y y′ : B} →
        x ≡ x′ → y ≡ y′ → f x y ≡ f x′ y′
cong₂ f refl refl = refl

cong₃ : {A B C D : Set} (f : A → B → C → D)
        {a a′ : A} {b b′ : B} {c c′ : C} →
        a ≡ a′ → b ≡ b′ → c ≡ c′ → f a b c ≡ f a′ b′ c′
cong₃ f refl refl refl = refl

cong₄ : {A B C D E : Set} (f : A → B → C → D → E)
        {a a′ : A} {b b′ : B} {c c′ : C} {d d′ : D} →
        a ≡ a′ → b ≡ b′ → c ≡ c′ → d ≡ d′ →
        f a b c d ≡ f a′ b′ c′ d′
cong₄ f refl refl refl refl = refl

cong₆ : {A B C D E F G : Set} (f : A → B → C → D → E → F → G)
        {a a′ : A} {b b′ : B} {c c′ : C}
        {d d′ : D} {e e′ : E} {z z′ : F} →
        a ≡ a′ → b ≡ b′ → c ≡ c′ → d ≡ d′ →
        e ≡ e′ → z ≡ z′ → f a b c d e z ≡ f a′ b′ c′ d′ e′ z′
cong₆ f refl refl refl refl refl refl = refl

trans : {A : Set} {x y z : A} → x ≡ y → y ≡ z → x ≡ z
trans refl p = p

sym : {A : Set} {x y : A} → x ≡ y → y ≡ x
sym refl = refl

data Fin : Nat → Set where
  zeroᶠ : {n : Nat} → Fin (suc n)
  sucᶠ  : {n : Nat} → Fin n → Fin (suc n)

-- This grammar mirrors the binding depths of Cycle 60's HIR:
-- Π/Σ/λ/let bind one variable; J's motive binds two.
-- The binary polynomial fold is an explicitly bounded proof model for
-- Cycle 63's generic finite constructor-algebra representation.
data Expr (n : Nat) : Set where
  var   : Fin n → Expr n
  sort  : Nat → Expr n
  unit  : Expr n
  star  : Expr n
  pi    : Expr n → Expr (suc n) → Expr n
  sigma : Expr n → Expr (suc n) → Expr n
  lam   : Expr n → Expr (suc n) → Expr n
  app   : Expr n → Expr n → Expr n
  pair  : Expr n → Expr n → Expr n → Expr n
  fst   : Expr n → Expr n
  snd   : Expr n → Expr n
  ident : Expr n → Expr n → Expr n → Expr n
  reflᵉ : Expr n → Expr n → Expr n
  j     : Expr n → Expr n → Expr (suc (suc n)) →
          Expr n → Expr n → Expr n → Expr n
  letin : Expr n → Expr n → Expr (suc n) → Expr n
  fold₂ : Expr n → Expr n → Expr n → Expr n → Expr n

Ren : Nat → Nat → Set
Ren n m = Fin n → Fin m

idRen : {n : Nat} → Ren n n
idRen i = i

_∘_ : {n m k : Nat} → Ren m k → Ren n m → Ren n k
(τ ∘ σ) i = τ (σ i)

liftRen : {n m : Nat} → Ren n m → Ren (suc n) (suc m)
liftRen ρ zeroᶠ = zeroᶠ
liftRen ρ (sucᶠ i) = sucᶠ (ρ i)

lift²Ren : {n m : Nat} → Ren n m → Ren (suc (suc n)) (suc (suc m))
lift²Ren ρ = liftRen (liftRen ρ)

rename : {n m : Nat} → Ren n m → Expr n → Expr m
rename ρ (var i) = var (ρ i)
rename ρ (sort l) = sort l
rename ρ unit = unit
rename ρ star = star
rename ρ (pi a b) = pi (rename ρ a) (rename (liftRen ρ) b)
rename ρ (sigma a b) = sigma (rename ρ a) (rename (liftRen ρ) b)
rename ρ (lam a t) = lam (rename ρ a) (rename (liftRen ρ) t)
rename ρ (app f x) = app (rename ρ f) (rename ρ x)
rename ρ (pair x y t) = pair (rename ρ x) (rename ρ y) (rename ρ t)
rename ρ (fst x) = fst (rename ρ x)
rename ρ (snd x) = snd (rename ρ x)
rename ρ (ident a x y) = ident (rename ρ a) (rename ρ x) (rename ρ y)
rename ρ (reflᵉ a x) = reflᵉ (rename ρ a) (rename ρ x)
rename ρ (j a x p b y q) = j (rename ρ a) (rename ρ x)
  (rename (lift²Ren ρ) p) (rename ρ b) (rename ρ y) (rename ρ q)
rename ρ (letin a v t) = letin (rename ρ a) (rename ρ v) (rename (liftRen ρ) t)
rename ρ (fold₂ r s z c) = fold₂ (rename ρ r) (rename ρ s) (rename ρ z) (rename ρ c)

liftRen-ext : {n m : Nat} {ρ σ : Ren n m} →
  ((i : Fin n) → ρ i ≡ σ i) →
  (i : Fin (suc n)) → liftRen ρ i ≡ liftRen σ i
liftRen-ext e zeroᶠ = refl
liftRen-ext e (sucᶠ i) = cong sucᶠ (e i)

rename-ext : {n m : Nat} {ρ σ : Ren n m} →
  ((i : Fin n) → ρ i ≡ σ i) →
  (t : Expr n) → rename ρ t ≡ rename σ t
rename-ext e (var i) = cong var (e i)
rename-ext e (sort l) = refl
rename-ext e unit = refl
rename-ext e star = refl
rename-ext e (pi a b) = cong₂ pi (rename-ext e a) (rename-ext (liftRen-ext e) b)
rename-ext e (sigma a b) = cong₂ sigma (rename-ext e a) (rename-ext (liftRen-ext e) b)
rename-ext e (lam a b) = cong₂ lam (rename-ext e a) (rename-ext (liftRen-ext e) b)
rename-ext e (app f x) = cong₂ app (rename-ext e f) (rename-ext e x)
rename-ext e (pair x y t) = cong₃ pair (rename-ext e x) (rename-ext e y) (rename-ext e t)
rename-ext e (fst x) = cong fst (rename-ext e x)
rename-ext e (snd x) = cong snd (rename-ext e x)
rename-ext e (ident a x y) = cong₃ ident (rename-ext e a) (rename-ext e x) (rename-ext e y)
rename-ext e (reflᵉ a x) = cong₂ reflᵉ (rename-ext e a) (rename-ext e x)
rename-ext e (j a x p b y q) = cong₆ j (rename-ext e a) (rename-ext e x)
  (rename-ext (liftRen-ext (liftRen-ext e)) p)
  (rename-ext e b) (rename-ext e y) (rename-ext e q)
rename-ext e (letin a v t) = cong₃ letin (rename-ext e a)
  (rename-ext e v) (rename-ext (liftRen-ext e) t)
rename-ext e (fold₂ r s z c) = cong₄ fold₂ (rename-ext e r)
  (rename-ext e s) (rename-ext e z) (rename-ext e c)

liftRen-id : {n : Nat} (i : Fin (suc n)) → liftRen idRen i ≡ i
liftRen-id zeroᶠ = refl
liftRen-id (sucᶠ i) = refl

lift²Ren-id : {n : Nat} (i : Fin (suc (suc n))) →
  lift²Ren idRen i ≡ i
lift²Ren-id i =
  trans (liftRen-ext liftRen-id i) (liftRen-id i)

liftRen-compose : {n m k : Nat} (σ : Ren n m) (τ : Ren m k)
  (i : Fin (suc n)) →
  liftRen τ (liftRen σ i) ≡ liftRen (τ ∘ σ) i
liftRen-compose σ τ zeroᶠ = refl
liftRen-compose σ τ (sucᶠ i) = refl

rename-id : {n : Nat} (t : Expr n) → rename idRen t ≡ t
rename-id (var i) = refl
rename-id (sort l) = refl
rename-id unit = refl
rename-id star = refl
rename-id (pi a b) = cong₂ pi (rename-id a)
  (trans (rename-ext liftRen-id b) (rename-id b))
rename-id (sigma a b) = cong₂ sigma (rename-id a)
  (trans (rename-ext liftRen-id b) (rename-id b))
rename-id (lam a b) = cong₂ lam (rename-id a)
  (trans (rename-ext liftRen-id b) (rename-id b))
rename-id (app f x) = cong₂ app (rename-id f) (rename-id x)
rename-id (pair x y t) = cong₃ pair (rename-id x) (rename-id y) (rename-id t)
rename-id (fst x) = cong fst (rename-id x)
rename-id (snd x) = cong snd (rename-id x)
rename-id (ident a x y) = cong₃ ident (rename-id a) (rename-id x) (rename-id y)
rename-id (reflᵉ a x) = cong₂ reflᵉ (rename-id a) (rename-id x)
rename-id (j a x p b y q) = cong₆ j (rename-id a) (rename-id x)
  (trans (rename-ext lift²Ren-id p) (rename-id p))
  (rename-id b) (rename-id y) (rename-id q)
rename-id (letin a v t) = cong₃ letin (rename-id a) (rename-id v)
  (trans (rename-ext liftRen-id t) (rename-id t))
rename-id (fold₂ r s z c) = cong₄ fold₂ (rename-id r) (rename-id s)
  (rename-id z) (rename-id c)

lift²Ren-compose : {n m k : Nat} (σ : Ren n m) (τ : Ren m k)
  (i : Fin (suc (suc n))) →
  lift²Ren τ (lift²Ren σ i) ≡ lift²Ren (τ ∘ σ) i
lift²Ren-compose σ τ i =
  trans (liftRen-compose (liftRen σ) (liftRen τ) i)
        (liftRen-ext (liftRen-compose σ τ) i)

rename-fusion : {n m k : Nat} (σ : Ren n m) (τ : Ren m k) (t : Expr n) →
  rename τ (rename σ t) ≡ rename (τ ∘ σ) t
rename-fusion σ τ (var i) = refl
rename-fusion σ τ (sort l) = refl
rename-fusion σ τ unit = refl
rename-fusion σ τ star = refl
rename-fusion σ τ (pi a b) = cong₂ pi (rename-fusion σ τ a)
  (trans (rename-fusion (liftRen σ) (liftRen τ) b)
         (rename-ext (liftRen-compose σ τ) b))
rename-fusion σ τ (sigma a b) = cong₂ sigma (rename-fusion σ τ a)
  (trans (rename-fusion (liftRen σ) (liftRen τ) b)
         (rename-ext (liftRen-compose σ τ) b))
rename-fusion σ τ (lam a b) = cong₂ lam (rename-fusion σ τ a)
  (trans (rename-fusion (liftRen σ) (liftRen τ) b)
         (rename-ext (liftRen-compose σ τ) b))
rename-fusion σ τ (app f x) = cong₂ app (rename-fusion σ τ f) (rename-fusion σ τ x)
rename-fusion σ τ (pair x y t) = cong₃ pair (rename-fusion σ τ x)
  (rename-fusion σ τ y) (rename-fusion σ τ t)
rename-fusion σ τ (fst x) = cong fst (rename-fusion σ τ x)
rename-fusion σ τ (snd x) = cong snd (rename-fusion σ τ x)
rename-fusion σ τ (ident a x y) = cong₃ ident (rename-fusion σ τ a)
  (rename-fusion σ τ x) (rename-fusion σ τ y)
rename-fusion σ τ (reflᵉ a x) = cong₂ reflᵉ (rename-fusion σ τ a) (rename-fusion σ τ x)
rename-fusion σ τ (j a x p b y q) = cong₆ j (rename-fusion σ τ a)
  (rename-fusion σ τ x)
  (trans (rename-fusion (lift²Ren σ) (lift²Ren τ) p)
         (rename-ext (lift²Ren-compose σ τ) p))
  (rename-fusion σ τ b) (rename-fusion σ τ y) (rename-fusion σ τ q)
rename-fusion σ τ (letin a v t) = cong₃ letin (rename-fusion σ τ a)
  (rename-fusion σ τ v)
  (trans (rename-fusion (liftRen σ) (liftRen τ) t)
         (rename-ext (liftRen-compose σ τ) t))
rename-fusion σ τ (fold₂ r s z c) = cong₄ fold₂
  (rename-fusion σ τ r) (rename-fusion σ τ s)
  (rename-fusion σ τ z) (rename-fusion σ τ c)

Sub : Nat → Nat → Set
Sub n m = Fin n → Expr m

idSub : {n : Nat} → Sub n n
idSub i = var i

liftSub : {n m : Nat} → Sub n m → Sub (suc n) (suc m)
liftSub σ zeroᶠ = var zeroᶠ
liftSub σ (sucᶠ i) = rename sucᶠ (σ i)

lift²Sub : {n m : Nat} → Sub n m → Sub (suc (suc n)) (suc (suc m))
lift²Sub σ = liftSub (liftSub σ)

substitute : {n m : Nat} → Sub n m → Expr n → Expr m
substitute σ (var i) = σ i
substitute σ (sort l) = sort l
substitute σ unit = unit
substitute σ star = star
substitute σ (pi a b) = pi (substitute σ a) (substitute (liftSub σ) b)
substitute σ (sigma a b) = sigma (substitute σ a) (substitute (liftSub σ) b)
substitute σ (lam a b) = lam (substitute σ a) (substitute (liftSub σ) b)
substitute σ (app f x) = app (substitute σ f) (substitute σ x)
substitute σ (pair x y t) = pair (substitute σ x) (substitute σ y) (substitute σ t)
substitute σ (fst x) = fst (substitute σ x)
substitute σ (snd x) = snd (substitute σ x)
substitute σ (ident a x y) = ident (substitute σ a) (substitute σ x) (substitute σ y)
substitute σ (reflᵉ a x) = reflᵉ (substitute σ a) (substitute σ x)
substitute σ (j a x p b y q) = j (substitute σ a) (substitute σ x)
  (substitute (lift²Sub σ) p) (substitute σ b) (substitute σ y) (substitute σ q)
substitute σ (letin a v t) = letin (substitute σ a) (substitute σ v)
  (substitute (liftSub σ) t)
substitute σ (fold₂ r s z c) = fold₂ (substitute σ r) (substitute σ s)
  (substitute σ z) (substitute σ c)

liftSub-ext : {n m : Nat} {σ τ : Sub n m} →
  ((i : Fin n) → σ i ≡ τ i) →
  (i : Fin (suc n)) → liftSub σ i ≡ liftSub τ i
liftSub-ext e zeroᶠ = refl
liftSub-ext e (sucᶠ i) = cong (rename sucᶠ) (e i)

substitute-ext : {n m : Nat} {σ τ : Sub n m} →
  ((i : Fin n) → σ i ≡ τ i) →
  (t : Expr n) → substitute σ t ≡ substitute τ t
substitute-ext e (var i) = e i
substitute-ext e (sort l) = refl
substitute-ext e unit = refl
substitute-ext e star = refl
substitute-ext e (pi a b) = cong₂ pi (substitute-ext e a)
  (substitute-ext (liftSub-ext e) b)
substitute-ext e (sigma a b) = cong₂ sigma (substitute-ext e a)
  (substitute-ext (liftSub-ext e) b)
substitute-ext e (lam a b) = cong₂ lam (substitute-ext e a)
  (substitute-ext (liftSub-ext e) b)
substitute-ext e (app f x) = cong₂ app (substitute-ext e f) (substitute-ext e x)
substitute-ext e (pair x y t) = cong₃ pair (substitute-ext e x)
  (substitute-ext e y) (substitute-ext e t)
substitute-ext e (fst x) = cong fst (substitute-ext e x)
substitute-ext e (snd x) = cong snd (substitute-ext e x)
substitute-ext e (ident a x y) = cong₃ ident (substitute-ext e a)
  (substitute-ext e x) (substitute-ext e y)
substitute-ext e (reflᵉ a x) = cong₂ reflᵉ (substitute-ext e a) (substitute-ext e x)
substitute-ext e (j a x p b y q) = cong₆ j (substitute-ext e a)
  (substitute-ext e x)
  (substitute-ext (liftSub-ext (liftSub-ext e)) p)
  (substitute-ext e b) (substitute-ext e y) (substitute-ext e q)
substitute-ext e (letin a v t) = cong₃ letin (substitute-ext e a)
  (substitute-ext e v) (substitute-ext (liftSub-ext e) t)
substitute-ext e (fold₂ r s z c) = cong₄ fold₂ (substitute-ext e r)
  (substitute-ext e s) (substitute-ext e z) (substitute-ext e c)

liftSub-id : {n : Nat} (i : Fin (suc n)) → liftSub idSub i ≡ idSub i
liftSub-id zeroᶠ = refl
liftSub-id (sucᶠ i) = refl

lift²Sub-id : {n : Nat} (i : Fin (suc (suc n))) →
  lift²Sub idSub i ≡ idSub i
lift²Sub-id i =
  trans (liftSub-ext liftSub-id i) (liftSub-id i)

substitute-id : {n : Nat} (t : Expr n) → substitute idSub t ≡ t
substitute-id (var i) = refl
substitute-id (sort l) = refl
substitute-id unit = refl
substitute-id star = refl
substitute-id (pi a b) = cong₂ pi (substitute-id a)
  (trans (substitute-ext liftSub-id b) (substitute-id b))
substitute-id (sigma a b) = cong₂ sigma (substitute-id a)
  (trans (substitute-ext liftSub-id b) (substitute-id b))
substitute-id (lam a b) = cong₂ lam (substitute-id a)
  (trans (substitute-ext liftSub-id b) (substitute-id b))
substitute-id (app f x) = cong₂ app (substitute-id f) (substitute-id x)
substitute-id (pair x y t) = cong₃ pair (substitute-id x) (substitute-id y)
  (substitute-id t)
substitute-id (fst x) = cong fst (substitute-id x)
substitute-id (snd x) = cong snd (substitute-id x)
substitute-id (ident a x y) = cong₃ ident (substitute-id a)
  (substitute-id x) (substitute-id y)
substitute-id (reflᵉ a x) = cong₂ reflᵉ (substitute-id a) (substitute-id x)
substitute-id (j a x p b y q) = cong₆ j (substitute-id a)
  (substitute-id x)
  (trans (substitute-ext lift²Sub-id p) (substitute-id p))
  (substitute-id b) (substitute-id y) (substitute-id q)
substitute-id (letin a v t) = cong₃ letin (substitute-id a)
  (substitute-id v)
  (trans (substitute-ext liftSub-id t) (substitute-id t))
substitute-id (fold₂ r s z c) = cong₄ fold₂ (substitute-id r)
  (substitute-id s) (substitute-id z) (substitute-id c)

-- Executable scope/capture canaries. These exercise the actual functions
-- above on open terms, rather than relying only on the identity theorems.
open-term-under-binder : Expr (suc zero)
open-term-under-binder = lam unit (var (sucᶠ zeroᶠ))

renaming-preserves-binder : Bool
renaming-preserves-binder with rename sucᶠ open-term-under-binder
... | lam unit (var (sucᶠ (sucᶠ zeroᶠ))) = true
... | _ = false

replace-free-variable : Sub (suc zero) zero
replace-free-variable zeroᶠ = star

substitution-avoids-capture : Bool
substitution-avoids-capture with
  substitute replace-free-variable open-term-under-binder
... | lam unit star = true
... | _ = false

_∧_ : Bool → Bool → Bool
true ∧ value = value
false ∧ _ = false

runtime-checks : Bool
runtime-checks =
  renaming-preserves-binder ∧ substitution-avoids-capture

-- Stopping point for Cycle 64: theorem candidates above prove syntax laws
-- if (and only if) the real Agda executable accepts this file.  They do NOT
-- establish type preservation, subject reduction, positivity, termination or
-- the compiler's own HIR/kernel correctness.
