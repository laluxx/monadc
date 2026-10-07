# Glyph IR v0.6 — QTT convergence map

| Existing QTT object | Glyph v0.6 destination | Cycle 03 status |
|---|---|---|
| `QttSemanticFunction` | verified producer + `qtt.function` anchor + native artifact | native bridge implemented |
| `QttSemanticNode` | typed operation instance + semantic correspondence | implemented |
| `QttTypeId` | node port payload identity | implemented, direct ID (not fingerprint) |
| lexical `let` | structured body region + binder import + result exit | implemented |
| `if` | then/else regions + capture imports + result exports | implemented |
| lambda | closure region + explicit captures + lazy formal imports | implemented |
| borrow | loan lexical region + base binding | implemented structurally |
| handler | computation/clause regions + captures/results | implemented structurally |
| `QttSemanticGradeEvidence` | canonical proof object attached to semantic node | implemented |
| `QttSemanticDestructorEvidence` / `QttDropMaskCertificate` | canonical function proof object | implemented as evidence |
| `QttSemanticCapabilityTransition` | canonical function proof object | transported; explicit protocol edge pending |
| `QttSemanticCapabilityEdge` | canonical branch proof object | transported; branch protocol reconstruction pending |
| `QttSemanticCallEvidence` | canonical proof attached to call node | implemented |
| `QttSemanticClosureFieldEvidence` | canonical proof attached to closure node | implemented |
| `QttSemanticEffectJudgment` | canonical root proof object | implemented as evidence |
| `QttResourceBlock` | independent differential oracle | pending real-corpus parity |
| semantic ANF | execution/lowering differential oracle | pending |
| effect runtime | runtime mechanism below Glyph | intentionally remains below |

## Publication rule

```text
QTT verify
  -> native lowering
  -> seal
  -> Glyph verify
  -> publish
```

Any failure destroys the partial artifact.

## Next deletion gate

A legacy QTT authority path should only be removed after its facts are encoded
as independently verified Glyph topology/protocols and differential tests prove
parity on real compiler corpora. Canonical proof transport alone is not enough
to delete the producer-side authority.
