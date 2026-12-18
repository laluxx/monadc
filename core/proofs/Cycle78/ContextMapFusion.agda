module ContextMapFusion where

open import Agda.Builtin.Nat using (Nat; zero; suc)
open import Agda.Builtin.Equality using (_≡_; refl)

-- A computational, first-order fragment of the dependent map laws.
-- It proves that finite environments transport through composition.
-- It DOES NOT prove typed dependent substitution preservation, nor K.

data Fin : Nat → Set where
  fzero : {n : Nat} → Fin (suc n)
  fsuc  : {n : Nat} → Fin n → Fin (suc n)

data Env (A : Set) : Nat → Set where
  nil  : Env A zero
  cons : {n : Nat} → A → Env A n → Env A (suc n)

lookup : {A : Set} {n : Nat} → Env A n → Fin n → A
lookup (cons x _) fzero = x
lookup (cons _ xs) (fsuc i) = lookup xs i

mapEnv : {A B : Set} {n : Nat} → (A → B) → Env A n → Env B n
mapEnv f nil = nil
mapEnv f (cons x xs) = cons (f x) (mapEnv f xs)

map-identity : {A : Set} {n : Nat} (xs : Env A n) →
               mapEnv (λ x → x) xs ≡ xs
map-identity nil = refl
map-identity (cons x xs) rewrite map-identity xs = refl

map-compose : {A B C : Set} {n : Nat}
              (f : B → C) (g : A → B) (xs : Env A n) →
              mapEnv f (mapEnv g xs) ≡ mapEnv (λ x → f (g x)) xs
map-compose f g nil = refl
map-compose f g (cons x xs) rewrite map-compose f g xs = refl

lookup-map : {A B : Set} {n : Nat}
             (f : A → B) (xs : Env A n) (i : Fin n) →
             lookup (mapEnv f xs) i ≡ f (lookup xs i)
lookup-map f (cons x xs) fzero = refl
lookup-map f (cons x xs) (fsuc i) = lookup-map f xs i

-- Pointwise equality of finite substitutions avoids function extensionality.
data Pointwise {A : Set} : {n : Nat} → Env A n → Env A n → Set where
  no-images : Pointwise nil nil
  more-images : {n : Nat} {x y : A}
                {tail-x tail-y : Env A n} →
                x ≡ y → Pointwise tail-x tail-y →
                Pointwise (cons x tail-x) (cons y tail-y)

-- The truly dependent theorem must additionally relate each image's type
-- to the preceding substitution and transport equation-proof contexts.
-- This candidate intentionally has no postulates or proof holes.
