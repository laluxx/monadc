{-# OPTIONS --safe --without-K #-}
module Cycle72.GeneratedSyntax where

-- Executable syntax generation over the same intrinsically scoped Expr
-- grammar used by the Agda core proofs; this does not perform admission.

open import Agda.Builtin.Equality using (_≡_; refl)
open import Agda.Builtin.Nat using (Nat; zero; suc)
open import Agda.Builtin.Bool using (Bool; true; false)
open import Agda.Builtin.List using (List; []; _∷_)
open import Agda.Builtin.String using (String)
open import Cycle64.ScopedCore using (Expr; sort; pi)

cong : {A B : Set} (f : A → B) {x y : A} → x ≡ y → f x ≡ f y
cong f refl = refl

data ConstructorDeclaration : Set where
  ConstructorOf : Nat → String → Expr 0 → ConstructorDeclaration

constructor-id : ConstructorDeclaration → Nat
constructor-id (ConstructorOf id _ _) = id

data FamilyDeclaration : Set where
  FamilyOf : Nat → String → List ConstructorDeclaration → FamilyDeclaration

family-id : FamilyDeclaration → Nat
family-id (FamilyOf id _ _) = id

family-name : FamilyDeclaration → String
family-name (FamilyOf _ name _) = name

family-constructors : FamilyDeclaration → List ConstructorDeclaration
family-constructors (FamilyOf _ _ constructors) = constructors

data SyntaxRule : Set where
  ConstructorRule : Nat → ConstructorDeclaration → SyntaxRule

data FamilySyntax : Set where
  Generated : Nat → String → List SyntaxRule → FamilySyntax

nat-equal? : Nat → Nat → Bool
nat-equal? zero zero = true
nat-equal? zero (suc _) = false
nat-equal? (suc _) zero = false
nat-equal? (suc left) (suc right) = nat-equal? left right

syntax-rules : FamilySyntax → List SyntaxRule
syntax-rules (Generated _ _ rules) = rules

generated-family-id : FamilySyntax → Nat
generated-family-id (Generated id _ _) = id

generated-family-name : FamilySyntax → String
generated-family-name (Generated _ name _) = name

compile-constructors : Nat → List ConstructorDeclaration → List SyntaxRule
compile-constructors _ [] = []
compile-constructors owner (ctor ∷ rest) =
  ConstructorRule owner ctor ∷ compile-constructors owner rest

compile : FamilyDeclaration → FamilySyntax
compile (FamilyOf id name constructors) =
  Generated id name (compile-constructors id constructors)

contains-constructor? : Nat → Nat → List SyntaxRule → Bool
contains-constructor? _ _ [] = false
contains-constructor? owner wanted (ConstructorRule rule-owner
  (ConstructorOf id _ _) ∷ rest)
  with nat-equal? owner rule-owner | nat-equal? wanted id
... | true | true = true
... | _ | _ = contains-constructor? owner wanted rest

generated-constructor? : FamilySyntax → Nat → Bool
generated-constructor? (Generated owner _ rules) wanted =
  contains-constructor? owner wanted rules

compiled-constructor? : FamilyDeclaration → Nat → Bool
compiled-constructor? declaration wanted =
  generated-constructor? (compile declaration) wanted

infixr 5 _++_

_++_ : {A : Set} → List A → List A → List A
[] ++ rest = rest
(head ∷ tail) ++ rest = head ∷ (tail ++ rest)

extend-family : FamilyDeclaration → ConstructorDeclaration → FamilyDeclaration
extend-family (FamilyOf id name constructors) ctor =
  FamilyOf id name (constructors ++ (ctor ∷ []))

extend-syntax : FamilySyntax → ConstructorDeclaration → FamilySyntax
extend-syntax (Generated id name rules) ctor =
  Generated id name (rules ++ (ConstructorRule id ctor ∷ []))

constructor-declarations : List SyntaxRule → List ConstructorDeclaration
constructor-declarations [] = []
constructor-declarations (ConstructorRule _ ctor ∷ rest) =
  ctor ∷ constructor-declarations rest

generated-constructors : FamilySyntax → List ConstructorDeclaration
generated-constructors (Generated _ _ rules) = constructor-declarations rules

constructors-preserved : (owner : Nat) (constructors : List ConstructorDeclaration) →
  constructor-declarations (compile-constructors owner constructors) ≡ constructors
constructors-preserved owner [] = refl
constructors-preserved owner (ctor ∷ rest) =
  cong (λ generated → ctor ∷ generated)
       (constructors-preserved owner rest)

compile-constructors-append : (owner : Nat)
  (constructors : List ConstructorDeclaration) (ctor : ConstructorDeclaration) →
  compile-constructors owner (constructors ++ (ctor ∷ [])) ≡
  compile-constructors owner constructors ++ (ConstructorRule owner ctor ∷ [])
compile-constructors-append owner [] ctor = refl
compile-constructors-append owner (head ∷ tail) ctor =
  cong (λ generated → ConstructorRule owner head ∷ generated)
       (compile-constructors-append owner tail ctor)

extend-preserves-syntax : (declaration : FamilyDeclaration)
  (ctor : ConstructorDeclaration) →
  compile (extend-family declaration ctor) ≡
  extend-syntax (compile declaration) ctor
extend-preserves-syntax (FamilyOf id name constructors) ctor =
  cong (Generated id name)
       (compile-constructors-append id constructors ctor)

preserves-family-id : (declaration : FamilyDeclaration) →
  generated-family-id (compile declaration) ≡ family-id declaration
preserves-family-id (FamilyOf id name constructors) = refl

preserves-family-name : (declaration : FamilyDeclaration) →
  generated-family-name (compile declaration) ≡ family-name declaration
preserves-family-name (FamilyOf id name constructors) = refl

preserves-constructors : (declaration : FamilyDeclaration) →
  generated-constructors (compile declaration) ≡ family-constructors declaration
preserves-constructors (FamilyOf owner name constructors) =
  constructors-preserved owner constructors

-- The rule retains a term from the real binder-indexed core grammar.
example-dependent-constructor : ConstructorDeclaration
example-dependent-constructor =
  ConstructorOf 17 "dependent" (pi (sort 0) (sort 0))

example-family : FamilyDeclaration
example-family = FamilyOf 23 "Example" (example-dependent-constructor ∷ [])

example-generation : generated-constructors (compile example-family) ≡
  family-constructors example-family
example-generation = preserves-constructors example-family

example-constructor-is-generated :
  compiled-constructor? example-family 17 ≡ true
example-constructor-is-generated = refl

example-unknown-constructor-is-rejected :
  compiled-constructor? example-family 18 ≡ false
example-unknown-constructor-is-rejected = refl

example-runtime-checks : Bool
example-runtime-checks with compiled-constructor? example-family 17 |
                          compiled-constructor? example-family 18
... | true | false = true
... | _ | _ = false
