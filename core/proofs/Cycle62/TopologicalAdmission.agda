{-# OPTIONS --safe --without-K #-}
module Cycle62.TopologicalAdmission where

-- A deliberately small mechanization candidate for the prefix discipline:
-- node n may refer only to the earlier n nodes, represented by Fin n.
-- This does not prove type preservation of the production kernel.

open import Agda.Builtin.Nat using (Nat; zero; suc)
open import Agda.Builtin.Equality using (_≡_; refl)
open import Agda.Builtin.List using (List; []; _∷_)

data ⊥ : Set where

data Fin : Nat → Set where
  fzero : {n : Nat} → Fin (suc n)
  fsuc  : {n : Nat} → Fin n → Fin (suc n)

-- A cycle cannot be encoded by adding edges to nodes not yet admitted.
-- Every added declaration is checked against exactly the existing prefix.
data DAG : Nat → Set where
  empty  : DAG zero
  extend : {n : Nat} → DAG n → List (Fin n) → DAG (suc n)

previous : {n : Nat} → (g : DAG n) → (deps : List (Fin n)) → DAG n
previous g deps = g

rollback : {n : Nat} → (g : DAG n) → (deps : List (Fin n)) →
           previous g deps ≡ g
rollback g deps = refl

no-initial-dependency : Fin zero → ⊥
no-initial-dependency ()

-- Repeated failures leave the previous graph unchanged: they never append
-- a partially validated dependency edge or a new declaration.
reject : {n : Nat} → DAG n → DAG n
reject g = g

reject-id : {n : Nat} → (g : DAG n) → reject g ≡ g
reject-id g = refl

reject-reject : {n : Nat} → (g : DAG n) → reject (reject g) ≡ g
reject-reject g = refl
