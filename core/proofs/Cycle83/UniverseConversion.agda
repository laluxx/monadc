{-# OPTIONS --safe --without-K #-}
module Cycle83.UniverseConversion where

open import Agda.Builtin.Bool using (Bool; true; false)
open import Agda.Builtin.Equality using (_≡_; refl)
open import Agda.Builtin.Maybe using (Maybe; just; nothing)
open import Agda.Builtin.Nat using (Nat; zero; suc)

-- A small formal model of the DCLevel constructors consumed by the Monad
-- evaluator. Parameters and metas are deliberately opaque.
data Level : Set where
  zeroLevel : Level
  parameter : Nat → Level
  meta : Nat → Level
  successor : Level → Level
  maximum : Level → Level → Level

maxNat : Nat → Nat → Nat
maxNat zero n = n
maxNat n zero = n
maxNat (suc n) (suc m) = suc (maxNat n m)

data LevelValue : Level → Nat → Set where
  zero-value : LevelValue zeroLevel zero
  successor-value : {ℓ : Level} {n : Nat} →
                    LevelValue ℓ n → LevelValue (successor ℓ) (suc n)
  maximum-value : {ℓ k : Level} {n m : Nat} →
                  LevelValue ℓ n → LevelValue k m →
                  LevelValue (maximum ℓ k) (maxNat n m)

data LevelResult (ℓ : Level) : Set where
  known-level : (n : Nat) → LevelValue ℓ n → LevelResult ℓ

level-value : (ℓ : Level) → Maybe (LevelResult ℓ)
level-value zeroLevel = just (known-level zero zero-value)
level-value (successor ℓ) with level-value ℓ
... | nothing = nothing
... | just (known-level n evidence) =
  just (known-level (suc n) (successor-value evidence))
level-value (maximum ℓ k) with level-value ℓ | level-value k
... | just (known-level n left) | just (known-level m right) =
  just (known-level (maxNat n m) (maximum-value left right))
... | _ | _ = nothing
level-value (parameter _) = nothing
level-value (meta _) = nothing

nat-equality : (a b : Nat) → Maybe (a ≡ b)
nat-equality zero zero = just refl
nat-equality (suc a) (suc b) with nat-equality a b
... | just refl = just refl
... | nothing = nothing
nat-equality _ _ = nothing

data LevelEquality : Level → Level → Set where
  same-number : (left right : Level) → (n : Nat) →
    LevelValue left n → LevelValue right n → LevelEquality left right

level-equality : (left right : Level) → Maybe (LevelEquality left right)
level-equality left right with level-value left | level-value right
... | nothing | _ = nothing
... | just _ | nothing = nothing
... | just (known-level n left-value) | just (known-level m right-value)
  with nat-equality n m
...   | just refl = just (same-number left right n left-value right-value)
...   | nothing = nothing

same-level : Level → Level → Bool
same-level left right with level-equality left right
... | nothing = false
... | just _ = true

denote : (Nat → Nat) → (Nat → Nat) → Level → Nat
denote _ _ zeroLevel = zero
denote parameters _ (parameter name) = parameters name
denote _ metas (meta id) = metas id
denote parameters metas (successor ℓ) = suc (denote parameters metas ℓ)
denote parameters metas (maximum ℓ k) =
  maxNat (denote parameters metas ℓ) (denote parameters metas k)

cong : {A B : Set} {x y : A} → (f : A → B) → x ≡ y → f x ≡ f y
cong f refl = refl

cong₂ : {A B C : Set} {x y : A} {u v : B} →
        (f : A → B → C) → x ≡ y → u ≡ v → f x u ≡ f y v
cong₂ f refl refl = refl

sym : {A : Set} {x y : A} → x ≡ y → y ≡ x
sym refl = refl

trans : {A : Set} {x y z : A} → x ≡ y → y ≡ z → x ≡ z
trans refl second = second

level-value-sound : (parameters metas : Nat → Nat) →
  {ℓ : Level} {n : Nat} → LevelValue ℓ n →
  denote parameters metas ℓ ≡ n
level-value-sound _ _ zero-value = refl
level-value-sound parameters metas (successor-value evidence) =
  cong suc (level-value-sound parameters metas evidence)
level-value-sound parameters metas (maximum-value left right) =
  cong₂ maxNat
    (level-value-sound parameters metas left)
    (level-value-sound parameters metas right)

level-equality-sound : (parameters metas : Nat → Nat) →
  (left right : Level) → LevelEquality left right →
  denote parameters metas left ≡ denote parameters metas right
level-equality-sound parameters metas left right
  (same-number .left .right n left-value right-value) =
  trans (level-value-sound parameters metas left-value)
       (sym (level-value-sound parameters metas right-value))

same-level-sound : (parameters metas : Nat → Nat) →
  (left right : Level) → same-level left right ≡ true →
  denote parameters metas left ≡ denote parameters metas right
same-level-sound parameters metas left right proof
  with level-equality left right | proof
... | nothing | ()
... | just evidence | refl =
  level-equality-sound parameters metas left right evidence

closed-max-successor-equivalence :
  same-level (maximum zeroLevel (successor zeroLevel))
             (successor zeroLevel) ≡ true
closed-max-successor-equivalence = refl

closed-max-successor-sound : (parameters metas : Nat → Nat) →
  denote parameters metas (maximum zeroLevel (successor zeroLevel)) ≡
  denote parameters metas (successor zeroLevel)
closed-max-successor-sound parameters metas =
  same-level-sound parameters metas
    (maximum zeroLevel (successor zeroLevel))
    (successor zeroLevel) refl

open-parameter-rejected : (name : Nat) →
  level-equality (parameter name) (parameter name) ≡ nothing
open-parameter-rejected _ = refl

open-meta-rejected : (id : Nat) →
  level-equality (meta id) (meta id) ≡ nothing
open-meta-rejected _ = refl

open-levels-do-not-compare : (name other : Nat) →
  same-level (parameter name) (parameter other) ≡ false
open-levels-do-not-compare _ _ = refl
