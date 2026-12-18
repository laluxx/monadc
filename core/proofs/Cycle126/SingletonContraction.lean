/-!
Lean 4 cross-check sketch, NOT a Monad proof and NOT checked here.
Unlike Agda --without-K, Lean's `Eq` lives in proof-irrelevant `Prop`;
thus this Lean witness is useful for dependent transport structure but
NOT evidence that Monad may silently delete arbitrary identity loops.
-/

universe u v w
namespace Cycle126

def Fibre {α : Sort u} (t : α) := { x : α // x = t }

def centre {α : Sort u} (t : α) : Fibre t := ⟨t, rfl⟩

def member {α : Sort u} (t x : α) (p : x = t) : Fibre t := ⟨x, p⟩

theorem contraction {α : Sort u} (t x : α) (p : x = t) :
    centre t = member t x p := by
  cases p
  rfl

def Source (Γ : Type u) (A : Γ → Type v) (t : (g : Γ) → A g) :=
  Σ g : Γ, Fibre (t g)

def collapse {Γ : Type u} {A : Γ → Type v} (t : (g : Γ) → A g) :
    Source Γ A t → Γ := fun s => s.1

def expand {Γ : Type u} {A : Γ → Type v} (t : (g : Γ) → A g) :
    Γ → Source Γ A t := fun g => ⟨g, centre (t g)⟩

theorem retained {Γ : Type u} {A : Γ → Type v} (t : (g : Γ) → A g)
    (g : Γ) : collapse t (expand t g) = g := rfl

theorem sourcePath {Γ : Type u} {A : Γ → Type v} (t : (g : Γ) → A g)
    (s : Source Γ A t) : expand t (collapse t s) = s := by
  cases s with
  | mk g pair =>
    cases pair with
    | mk x p =>
      cases p
      rfl

def continuation {Γ : Type u} {A : Γ → Type v} (t : (g : Γ) → A g)
    (C : Source Γ A t → Sort w) (base : (g : Γ) → C (expand t g))
    (s : Source Γ A t) : C s :=
  Eq.rec (motive := C) (base (collapse t s)) (sourcePath t s)

end Cycle126
