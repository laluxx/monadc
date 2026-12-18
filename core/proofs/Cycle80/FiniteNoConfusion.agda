{-# OPTIONS --safe --without-K #-}

module Cycle80.FiniteNoConfusion where

-- A small mechanically checkable *candidate*: its exact Agda acceptance
-- must be established by running the Agda toolchain. It does not establish
-- general no-confusion for recursive or indexed inductive families.

data 𝟘 : Set where

data 𝟙 : Set where
  ⋆ : 𝟙

data _≡_ {A : Set} (x : A) : A → Set where
  refl : x ≡ x

transport : {A : Set} (P : A → Set) {x y : A} → x ≡ y → P x → P y
transport P refl value = value

data Flag : Set where
  on  : Flag
  off : Flag

Code : Flag → Flag → Set
Code on  on  = 𝟙
Code on  off = 𝟘
Code off on  = 𝟘
Code off off = 𝟙

separate-on-off : on ≡ off → 𝟘
separate-on-off equality = transport (Code on) equality ⋆

separate-off-on : off ≡ on → 𝟘
separate-off-on equality = transport (Code off) equality ⋆

reflexive-code : (f : Flag) → Code f f
reflexive-code on  = ⋆
reflexive-code off = ⋆

code-of-equality : (x y : Flag) → x ≡ y → Code x y
code-of-equality x .x refl = reflexive-code x

-- The finite datatype is only a model for the general construction in
-- Monad. The kernel must derive the real Code family and its branch
-- typing derivations from its own immutable certified signatures.
