{-# OPTIONS --safe --without-K #-}
module Cycle57.SubstitutionNaturality where

open import Agda.Builtin.Nat using (Nat; zero; suc)
open import Agda.Builtin.Equality using (_≡_; refl)

-- Mechanization candidate for the semantics of OPEN/CAPTURE under a
-- well-scoped module presentation. This file deliberately proves the
-- functoriality of an explicit renaming fragment, not full ΠΣIdJ
-- substitution preservation or production-kernel soundness.

infixr 5 _∷_
data List (A : Set) : Set where
  []  : List A
  _∷_ : A → List A → List A

data Fin : Nat → Set where
  fzero : ∀ {n} → Fin (suc n)
  fsuc  : ∀ {n} → Fin n → Fin (suc n)

Ren : Nat → Nat → Set
Ren n m = Fin n → Fin m

idRen : ∀ {n} → Ren n n
idRen x = x

infixr 7 _∘_
_∘_ : ∀ {n m p} → Ren m p → Ren n m → Ren n p
(f ∘ g) x = f (g x)

lift : ∀ {n m} → Ren n m → Ren (suc n) (suc m)
lift f fzero = fzero
lift f (fsuc x) = fsuc (f x)

lift² : ∀ {n m} → Ren n m → Ren (suc (suc n)) (suc (suc m))
lift² f = lift (lift f)

data Expr (n : Nat) : Set where
  var   : Fin n → Expr n
  sort  : Expr n
  pi    : Expr n → Expr (suc n) → Expr n
  lam   : Expr n → Expr (suc n) → Expr n
  sigma : Expr n → Expr (suc n) → Expr n
  app   : Expr n → Expr n → Expr n
  id    : Expr n → Expr n → Expr n → Expr n
  j     : Expr n → Expr n → Expr (suc (suc n)) →
          Expr n → Expr n → Expr n → Expr n

rename : ∀ {n m} → Ren n m → Expr n → Expr m
rename ρ (var x) = var (ρ x)
rename ρ sort = sort
rename ρ (pi a b) = pi (rename ρ a) (rename (lift ρ) b)
rename ρ (lam a t) = lam (rename ρ a) (rename (lift ρ) t)
rename ρ (sigma a b) = sigma (rename ρ a) (rename (lift ρ) b)
rename ρ (app f x) = app (rename ρ f) (rename ρ x)
rename ρ (id a x y) = id (rename ρ a) (rename ρ x) (rename ρ y)
rename ρ (j a x p b y q) = j (rename ρ a) (rename ρ x)
  (rename (lift² ρ) p) (rename ρ b) (rename ρ y) (rename ρ q)

cong : ∀ {A B : Set} (f : A → B) {x y : A} → x ≡ y → f x ≡ f y
cong f refl = refl

cong₂ : ∀ {A B C : Set} (f : A → B → C) {a a' : A} {b b' : B} →
        a ≡ a' → b ≡ b' → f a b ≡ f a' b'
cong₂ f refl refl = refl

cong₃ : ∀ {A B C D : Set} (f : A → B → C → D)
        {a a' : A} {b b' : B} {c c' : C} →
        a ≡ a' → b ≡ b' → c ≡ c' → f a b c ≡ f a' b' c'
cong₃ f refl refl refl = refl

cong₆ : ∀ {A B C D E F G : Set} (f : A → B → C → D → E → F → G)
        {a a' : A} {b b' : B} {c c' : C} {d d' : D}
        {e e' : E} {z z' : F} →
        a ≡ a' → b ≡ b' → c ≡ c' → d ≡ d' →
        e ≡ e' → z ≡ z' → f a b c d e z ≡ f a' b' c' d' e' z'
cong₆ f refl refl refl refl refl refl = refl

trans : ∀ {A : Set} {x y z : A} → x ≡ y → y ≡ z → x ≡ z
trans refl q = q

lift-cong : ∀ {n m} {f g : Ren n m} →
            (∀ x → f x ≡ g x) → (x : Fin (suc n)) → lift f x ≡ lift g x
lift-cong eq fzero = refl
lift-cong eq (fsuc x) = cong fsuc (eq x)

rename-cong : ∀ {n m} {f g : Ren n m} → (∀ x → f x ≡ g x) →
              (e : Expr n) → rename f e ≡ rename g e
rename-cong eq (var x) = cong var (eq x)
rename-cong eq sort = refl
rename-cong eq (pi a b) = cong₂ pi (rename-cong eq a) (rename-cong (lift-cong eq) b)
rename-cong eq (lam a b) = cong₂ lam (rename-cong eq a) (rename-cong (lift-cong eq) b)
rename-cong eq (sigma a b) = cong₂ sigma (rename-cong eq a) (rename-cong (lift-cong eq) b)
rename-cong eq (app a b) = cong₂ app (rename-cong eq a) (rename-cong eq b)
rename-cong eq (id a x y) = cong₃ id (rename-cong eq a) (rename-cong eq x) (rename-cong eq y)
rename-cong eq (j a x p b y q) = cong₆ j
  (rename-cong eq a) (rename-cong eq x)
  (rename-cong (lift-cong (lift-cong eq)) p)
  (rename-cong eq b) (rename-cong eq y) (rename-cong eq q)

lift-id : ∀ {n} (x : Fin (suc n)) → lift idRen x ≡ idRen x
lift-id fzero = refl
lift-id (fsuc x) = refl

private
  lift²-id : ∀ {n} (x : Fin (suc (suc n))) →
             lift² idRen x ≡ idRen x
  lift²-id fzero = refl
  lift²-id (fsuc fzero) = refl
  lift²-id (fsuc (fsuc x)) = refl

rename-id : ∀ {n} (e : Expr n) → rename idRen e ≡ e
rename-id (var x) = refl
rename-id sort = refl
rename-id (pi a b) = cong₂ pi (rename-id a)
  (trans (rename-cong lift-id b) (rename-id b))
rename-id (lam a b) = cong₂ lam (rename-id a)
  (trans (rename-cong lift-id b) (rename-id b))
rename-id (sigma a b) = cong₂ sigma (rename-id a)
  (trans (rename-cong lift-id b) (rename-id b))
rename-id (app a b) = cong₂ app (rename-id a) (rename-id b)
rename-id (id a x y) = cong₃ id (rename-id a) (rename-id x) (rename-id y)
rename-id (j a x p b y q) = cong₆ j (rename-id a) (rename-id x)
  (trans
    (rename-cong lift²-id p)
    (rename-id p))
  (rename-id b) (rename-id y) (rename-id q)

lift-compose : ∀ {n m p} (f : Ren n m) (g : Ren m p) →
               (x : Fin (suc n)) → lift (g ∘ f) x ≡ (lift g ∘ lift f) x
lift-compose f g fzero = refl
lift-compose f g (fsuc x) = refl

rename-compose : ∀ {n m p} (f : Ren n m) (g : Ren m p) (e : Expr n) →
                 rename (g ∘ f) e ≡ rename g (rename f e)
rename-compose f g (var x) = refl
rename-compose f g sort = refl
rename-compose f g (pi a b) = cong₂ pi (rename-compose f g a)
  (trans (rename-cong (lift-compose f g) b)
         (rename-compose (lift f) (lift g) b))
rename-compose f g (lam a b) = cong₂ lam (rename-compose f g a)
  (trans (rename-cong (lift-compose f g) b)
         (rename-compose (lift f) (lift g) b))
rename-compose f g (sigma a b) = cong₂ sigma (rename-compose f g a)
  (trans (rename-cong (lift-compose f g) b)
         (rename-compose (lift f) (lift g) b))
rename-compose f g (app a b) = cong₂ app (rename-compose f g a) (rename-compose f g b)
rename-compose f g (id a x y) = cong₃ id (rename-compose f g a)
  (rename-compose f g x) (rename-compose f g y)
rename-compose f g (j a x p b y q) = cong₆ j
  (rename-compose f g a) (rename-compose f g x)
  (trans (rename-cong (λ z → trans (lift-cong (lift-compose f g) z)
                                     (lift-compose (lift f) (lift g) z)) p)
         (rename-compose (lift (lift f)) (lift (lift g)) p))
  (rename-compose f g b) (rename-compose f g y) (rename-compose f g q)

record Presentation (n : Nat) (Label Origin : Set) : Set where
  constructor present
  field
    name   : Label
    origin : Origin
    fibre  : Expr n
open Presentation

reindex : ∀ {n m L O} → Ren n m → Presentation n L O → Presentation m L O
reindex f (present name origin term) = present name origin (rename f term)

origin-preserved : ∀ {n m L O} (f : Ren n m) (p : Presentation n L O) →
                   origin (reindex f p) ≡ origin p
origin-preserved f (present l o e) = refl

presentation-id : ∀ {n L O} (p : Presentation n L O) → reindex idRen p ≡ p
presentation-id (present l o e) = cong (present l o) (rename-id e)

presentation-compose : ∀ {n m p L O} (f : Ren n m) (g : Ren m p)
                       (a : Presentation n L O) →
                       reindex (g ∘ f) a ≡ reindex g (reindex f a)
presentation-compose f g (present l o e) =
  cong (present l o) (rename-compose f g e)

map : ∀ {A B : Set} → (A → B) → List A → List B
map f [] = []
map f (x ∷ xs) = f x ∷ map f xs

rename-public : ∀ {n m L O} → Ren n m → List (Presentation n L O) →
                List (Presentation m L O)
rename-public f = map (reindex f)

public-id : ∀ {n L O} (xs : List (Presentation n L O)) → rename-public idRen xs ≡ xs
public-id [] = refl
public-id (x ∷ xs) = cong₂ _∷_ (presentation-id x) (public-id xs)

public-compose : ∀ {n m p L O} (f : Ren n m) (g : Ren m p)
                 (xs : List (Presentation n L O)) →
                 rename-public (g ∘ f) xs ≡ rename-public g (rename-public f xs)
public-compose f g [] = refl
public-compose f g (x ∷ xs) =
  cong₂ _∷_ (presentation-compose f g x) (public-compose f g xs)
