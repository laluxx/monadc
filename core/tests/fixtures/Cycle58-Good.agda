-- A structurally parsed, checked source fragment over a frozen registry.
-- This is an Agda-compatible reference fixture, not native monadc input yet.
module Algebra.Identity (A : Set) (x : A) where
  same : A
  same = x

  module Nested (y : A) (equal : Id A x y) where
    witness : Id A x y
    witness = equal
