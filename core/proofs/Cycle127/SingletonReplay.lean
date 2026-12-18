/-!
Cycle 127 cross-check for source reconstruction and dependent transport.

This Lean reference must not be used as evidence for UIP-free judgemental
conversion in Monad. Lean's Eq inhabits proof-irrelevant Prop; the Agda
`--without-K` development above is the stronger warning against K.
The file is authored but not locally typechecked unless Lean is installed.
-/

universe u v w
namespace Cycle127

structure Exact {X : Sort u} (expected : X) where
  supplied : X
  agrees : supplied = expected

-- A raw claim has six separately compared components; the result is
-- reconstructed from the canonical values, never from claimed proofs.
structure Six
    {X₁ : Sort u} {X₂ : Sort v} {X₃ : Sort w}
    (a : X₁) (b : X₂) (c : X₃)
    (d : X₁) (e : X₂) (f : X₃) where
  source : Exact a
  collapse : Exact b
  expansion : Exact c
  law : Exact d
  J : Exact e
  transport : Exact f

def recover {X : Sort u} {expected : X} (_ : Exact expected) : X := expected

theorem recover_agrees {X : Sort u} {expected : X}
    (claim : Exact expected) : claim.supplied = recover claim := claim.agrees

-- The single-variable solution fibre is an actual dependent sigma.
def Fibre {α : Type u} (t : α) := { x : α // x = t }

def centre {α : Type u} (t : α) : Fibre t := ⟨t, rfl⟩

def member {α : Type u} (t x : α) (p : x = t) : Fibre t := ⟨x, p⟩

theorem J_contraction {α : Type u} (t x : α) (p : x = t) :
    centre t = member t x p := by
  cases p
  rfl

def Source (Γ : Type u) (A : Γ → Type v) (t : (g : Γ) → A g) :=
  Sigma fun g : Γ => Fibre (t g)

def collapse {Γ : Type u} {A : Γ → Type v} (t : (g : Γ) → A g) :
    Source Γ A t → Γ := fun s => s.1

def expand {Γ : Type u} {A : Γ → Type v} (t : (g : Γ) → A g) :
    Γ → Source Γ A t := fun g => (g, centre (t g))

theorem source_inverse {Γ : Type u} {A : Γ → Type v}
    (t : (g : Γ) → A g) (s : Source Γ A t) :
    expand t (collapse t s) = s := by
  cases s with
  | mk g point =>
    cases point with
    | mk x p =>
      cases p
      rfl

-- A dependent continuation is reconstructed by Eq.rec, never by
-- replacing an arbitrary equality proof with rfl in the source.
def continuation {Γ : Type u} {A : Γ → Type v}
    (t : (g : Γ) → A g)
    (C : Source Γ A t → Sort w)
    (base : (g : Γ) → C (expand t g))
    (s : Source Γ A t) : C s :=
  Eq.rec (motive := fun q _ => C q) (base (collapse t s)) (source_inverse t s)

structure Certified {Γ : Type u} {A : Γ → Type v}
    (t : (g : Γ) → A g)
    (C : Source Γ A t → Sort w)
    (base : (g : Γ) → C (expand t g))
    (s : Source Γ A t) where
  sourcePath : expand t (collapse t s) = s
  goal : C s

def recheck {Γ : Type u} {A : Γ → Type v}
    (t : (g : Γ) → A g)
    (C : Source Γ A t → Sort w)
    (base : (g : Γ) → C (expand t g))
    (s : Source Γ A t) : Certified t C base s :=
  ⟨source_inverse t s, continuation t C base s⟩

end Cycle127
