module Cycle73.InductiveKeySeparation where

open import Agda.Builtin.Nat using (Nat; zero; suc)

infix 4 _≡_ _≢_

data _≡_ {A : Set} (x : A) : A → Set where
  refl : x ≡ x

data ⊥ : Set where

_≢_ : {A : Set} → A → A → Set
x ≢ y = x ≡ y → ⊥

¬_ : Set → Set
¬ P = P → ⊥

data List (A : Set) : Set where
  []  : List A
  _∷_ : A → List A → List A

infixr 5 _∷_

data Absent (x : Nat) : List Nat → Set where
  atNil  : Absent x []
  atCons : {y : Nat} {ys : List Nat} → x ≢ y → Absent x ys →
           Absent x (y ∷ ys)

data Disjoint : List Nat → List Nat → Set where
  none : {ys : List Nat} → Disjoint [] ys
  more : {x : Nat} {xs ys : List Nat} →
         Absent x ys → Disjoint xs ys → Disjoint (x ∷ xs) ys

absentTail : {x y : Nat} {ys : List Nat} →
             Absent x (y ∷ ys) → Absent x ys
absentTail (atCons _ rest) = rest

disjointTail : {x : Nat} {xs ys : List Nat} →
               Disjoint (x ∷ xs) ys → Disjoint xs ys
disjointTail (more _ rest) = rest

disjointHead : {x : Nat} {xs ys : List Nat} →
               Disjoint (x ∷ xs) ys → Absent x ys
disjointHead (more head _) = head

| A representation of a new entry cannot be derived by simply changing
| its textual name: every key must have an absence witness from old keys.
| This is a small algebraic lemma, NOT the kernel soundness theorem.
