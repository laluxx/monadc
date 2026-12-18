{-# OPTIONS --safe --without-K #-}
module Cycle62.ScopedRenamingShape where

open import Agda.Builtin.Equality using (_≡_; refl)
open import Cycle57.SubstitutionNaturality using
  (Expr; Ren; var; sort; pi; lam; sigma; app; id; j;
   rename; lift; lift²; cong₂; cong₃; cong₆)

-- This candidate proves a structural invariant of Cycle 57's raw syntax
-- model, not a property of the native Monad compiler or its SCExpr type.

data Shape : Set where
  variable-node : Shape
  sort-node : Shape
  pi-node : Shape → Shape → Shape
  lambda-node : Shape → Shape → Shape
  sigma-node : Shape → Shape → Shape
  application-node : Shape → Shape → Shape
  identity-node : Shape → Shape → Shape → Shape
  j-node : Shape → Shape → Shape → Shape → Shape → Shape → Shape

shape : ∀ {n} → Expr n → Shape
shape (var _) = variable-node
shape sort = sort-node
shape (pi domain codomain) = pi-node (shape domain) (shape codomain)
shape (lam domain body) = lambda-node (shape domain) (shape body)
shape (sigma domain codomain) = sigma-node (shape domain) (shape codomain)
shape (app function argument) = application-node (shape function) (shape argument)
shape (id type left right) =
  identity-node (shape type) (shape left) (shape right)
shape (j type anchor motive base target path) =
  j-node (shape type) (shape anchor) (shape motive)
         (shape base) (shape target) (shape path)

rename-preserves-shape : ∀ {n m} (ρ : Ren n m) (term : Expr n) →
                         shape (rename ρ term) ≡ shape term
rename-preserves-shape ρ (var x) = refl
rename-preserves-shape ρ sort = refl
rename-preserves-shape ρ (pi domain codomain) =
  cong₂ pi-node
    (rename-preserves-shape ρ domain)
    (rename-preserves-shape (lift ρ) codomain)
rename-preserves-shape ρ (lam domain body) =
  cong₂ lambda-node
    (rename-preserves-shape ρ domain)
    (rename-preserves-shape (lift ρ) body)
rename-preserves-shape ρ (sigma domain codomain) =
  cong₂ sigma-node
    (rename-preserves-shape ρ domain)
    (rename-preserves-shape (lift ρ) codomain)
rename-preserves-shape ρ (app function argument) =
  cong₂ application-node
    (rename-preserves-shape ρ function)
    (rename-preserves-shape ρ argument)
rename-preserves-shape ρ (id type left right) =
  cong₃ identity-node
    (rename-preserves-shape ρ type)
    (rename-preserves-shape ρ left)
    (rename-preserves-shape ρ right)
rename-preserves-shape ρ (j type anchor motive base target path) =
  cong₆ j-node
    (rename-preserves-shape ρ type)
    (rename-preserves-shape ρ anchor)
    (rename-preserves-shape (lift² ρ) motive)
    (rename-preserves-shape ρ base)
    (rename-preserves-shape ρ target)
    (rename-preserves-shape ρ path)
