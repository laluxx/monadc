{-# OPTIONS --safe --without-K #-}

module Cycle40.UniverseMax where

open import Agda.Primitive using (Level; lzero; lsuc; _⊔_)
open import Agda.Builtin.Equality using (_≡_; refl)

-- Raw universe-algebra equations only: no term-typing preservation theorem.
-- Agda normalizes primitive levels before refl is checked. This module must
-- be mechanically checked by Agda before its equations are called proven.

⊔-identityʳ : (ℓ : Level) → ℓ ⊔ lzero ≡ ℓ
⊔-identityʳ ℓ = refl

⊔-idempotent : (ℓ : Level) → ℓ ⊔ ℓ ≡ ℓ
⊔-idempotent ℓ = refl

⊔-commutative : (ℓ κ : Level) → ℓ ⊔ κ ≡ κ ⊔ ℓ
⊔-commutative ℓ κ = refl

⊔-associative : (ℓ κ ν : Level) → (ℓ ⊔ κ) ⊔ ν ≡ ℓ ⊔ (κ ⊔ ν)
⊔-associative ℓ κ ν = refl

lsuc-distributes-⊔ : (ℓ κ : Level) → lsuc (ℓ ⊔ κ) ≡ lsuc ℓ ⊔ lsuc κ
lsuc-distributes-⊔ ℓ κ = refl

⊔-successor-absorption : (ℓ : Level) → ℓ ⊔ lsuc ℓ ≡ lsuc ℓ
⊔-successor-absorption ℓ = refl
