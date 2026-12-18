{-# OPTIONS --safe --without-K #-}
module Cycle58.AtomicScopeTransactions where

open import Agda.Builtin.Equality using (_≡_; refl)

-- A proof candidate for *pure atomicity*, NOT dependent type preservation.
-- Source transformations cannot acquire theorem authority from this algebra.

infixr 5 _∷_
data List (A : Set) : Set where
  []  : List A
  _∷_ : A → List A → List A

data Attempt (A : Set) : Set where
  rejected : Attempt A
  accepted : A → Attempt A

infixl 1 _>>=_
_>>=_ : ∀ {A B : Set} → Attempt A → (A → Attempt B) → Attempt B
rejected >>= f = rejected
accepted a >>= f = f a

pure : ∀ {A : Set} → A → Attempt A
pure = accepted

-- No staging operation mutates an existing snapshot. The only publication
-- happens at the final boundary, once all preceding steps are accepted.

Stage : Set → Set
Stage S = S → Attempt S

run : ∀ {S : Set} → List (Stage S) → Stage S
run [] s = accepted s
run (step ∷ steps) s = step s >>= run steps

commit : ∀ {S : Set} → S → Attempt S → S
commit original rejected = original
commit original (accepted next) = next

reject-absorbs : ∀ {A B : Set} (f : A → Attempt B) →
                 (rejected >>= f) ≡ rejected
reject-absorbs f = refl

left-identity : ∀ {A B : Set} (x : A) (f : A → Attempt B) →
                (pure x >>= f) ≡ f x
left-identity x f = refl

right-identity : ∀ {A : Set} (x : Attempt A) →
                 (x >>= pure) ≡ x
right-identity rejected = refl
right-identity (accepted x) = refl

associativity : ∀ {A B C : Set}
                (x : Attempt A) (f : A → Attempt B) (g : B → Attempt C) →
                ((x >>= f) >>= g) ≡ (x >>= (λ a → f a >>= g))
associativity rejected f g = refl
associativity (accepted x) f g with f x
... | rejected = refl
... | accepted y = refl

-- Rejected work is not observable as a partially committed scope.
rollback : ∀ {S : Set} (original : S) →
           commit original rejected ≡ original
rollback original = refl

failed-run-rolls-back : ∀ {S : Set} (original : S)
                        (steps : List (Stage S)) →
                        run steps original ≡ rejected →
                        commit original (run steps original) ≡ original
failed-run-rolls-back original steps equality rewrite equality = refl

empty-transaction : ∀ {S : Set} (original : S) →
                    commit original (run [] original) ≡ original
empty-transaction original = refl

-- A production proof still needs: scoped dependent judgments, the
-- substitution lemma, independent typing preservation, normalization,
-- positivity, termination and native admission gating. None follow from
-- this tiny algebra of pure transactions alone.
