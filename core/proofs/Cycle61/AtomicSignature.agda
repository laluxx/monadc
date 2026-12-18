-- Cycle 61: mechanization candidate for the *pure transition algebra*.
-- NOT a proof that native C++ checking establishes dependent typing.
-- Run with: agda --no-libraries -i . AtomicSignature.agda
module AtomicSignature where

open import Agda.Builtin.Nat using (Nat; zero; suc)
open import Agda.Builtin.Equality using (_≡_; refl)

-- A failure preserves precisely the previous signature and revision.
-- A successful validation supplies a replacement that is installed once.

data Verdict (A : Set) : Set where
  rejected : Verdict A
  accepted : A → Verdict A

data Snapshot (Σ : Set) : Set where
  snapshot : Nat → Σ → Snapshot Σ

transition : {Σ : Set} → Snapshot Σ → Verdict Σ → Snapshot Σ
transition old rejected = old
transition (snapshot r _) (accepted next) = snapshot (suc r) next

review : {Σ : Set} → Snapshot Σ → Snapshot Σ
review current = current

reject-preserves : {Σ : Set} (state : Snapshot Σ) →
                   transition state rejected ≡ state
reject-preserves state = refl

review-preserves : {Σ : Set} (state : Snapshot Σ) →
                   review state ≡ state
review-preserves state = refl

commit-one-revision : {Σ : Set} (r : Nat) (previous next : Σ) →
                      transition (snapshot r previous) (accepted next) ≡
                      snapshot (suc r) next
commit-one-revision r previous next = refl

-- Rejected proposals are observationally idempotent at the boundary.
reject-twice : {Σ : Set} (state : Snapshot Σ) →
               transition (transition state rejected) rejected ≡ state
reject-twice state = refl

-- This intentionally says NOTHING about whether the native checker has
-- correctly produced its Verdict, nor whether monadc owns its signature.
