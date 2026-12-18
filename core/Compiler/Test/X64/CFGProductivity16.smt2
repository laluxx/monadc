; Cycle 16: universal Presburger proof obligations for productive CFG costs.
; Each UNSAT result disproves the NEGATION of one universally quantified
; natural-number theorem. Z3's natural-number inputs are constrained >=0.
; These facts do not prove native instruction semantics or Monad typing.
(set-logic QF_LIA)
(declare-const a Int)
(declare-const b Int)
(declare-const n Int)
(declare-const m Int)
(declare-const x Int)
(declare-const y Int)
(declare-const p Int)
(declare-const k Int)
; 01: terminal control transfer contributes positive work.
(push 1)
(assert (not (=> (>= a 0) (> (+ 1 a) 0))))
(check-sat)
(pop 1)
; 02: a new source block cannot produce zero target work.
(push 1)
(assert (not (=> (and (>= a 0) (>= n 0)) (>= (+ n 1 a) (+ n 1)))))
(check-sat)
(pop 1)
; 03: adding two productive prefixes preserves lower bounds.
(push 1)
(assert (not (=> (and (>= n 0) (>= m 0) (>= x n) (>= y m))
                  (>= (+ x y) (+ n m)))))
(check-sat)
(pop 1)
; 04: a positive block retains and extends the source-block bound.
(push 1)
(assert (not (=> (and (>= n 0) (>= x n) (>= a 0))
                  (>= (+ x 1 a) (+ n 1)))))
(check-sat)
(pop 1)
; 05: a nonempty repeatable period is nonstuttering (linear clock).
(push 1)
(assert (not (=> (and (>= k 0) (> p 0)) (>= (* k p) k))))
(check-sat)
(pop 1)
; 06: when at least one native step per block, target clock >= blocks.
(push 1)
(assert (not (=> (and (>= k 0) (> p 0)) (or (= k 0) (> (* k p) 0)))))
(check-sat)
(pop 1)
; 07: repeating a strictly positive cycle cannot have zero work.
(push 1)
(assert (not (=> (and (> k 0) (> p 0)) (> (* k p) 0))))
(check-sat)
(pop 1)
; 08: exact visit-index difference when previously visited index <= now.
(push 1)
(assert (not (=> (and (>= n 0) (>= m 0) (>= n m))
                  (and (>= (- n m) 0) (= (+ m (- n m)) n)))))
(check-sat)
(pop 1)
; 09: monotonic target work on every nonnegative prefix extension.
(push 1)
(assert (not (=> (and (>= x 0) (>= a 0)) (>= (+ x 1 a) x))))
(check-sat)
(pop 1)
; 10: repeated cycles add exact cost (linear recurrence equation).
(push 1)
(assert (not (=> (and (>= n 0) (>= p 0))
                  (= (* (+ n 1) p) (+ (* n p) p)))))
(check-sat)
(pop 1)
; 11: appending a nonempty period increases a bounded trace's cost.
(push 1)
(assert (not (=> (and (>= x 0) (> p 0)) (> (+ x p) x))))
(check-sat)
(pop 1)
; 12: candidate period is positive for distinct recurrence indices.
(push 1)
(assert (not (=> (and (>= m 0) (>= n 0) (> n m)) (> (- n m) 0))))
(check-sat)
(pop 1)
; Negative controls MUST be SAT (counterexample to false theorems).
; 13: zero is not strictly positive.
(push 1)
(assert (not (=> (>= a 0) (> a 0))))
(check-sat)
(pop 1)
; 14: a nonempty source loop may have zero native work if its pass is bad.
(push 1)
(assert (not (=> (> n 0) (> (* n 0) 0))))
(check-sat)
(pop 1)
