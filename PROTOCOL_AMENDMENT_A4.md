# Protocol amendment A4 (2026-11-24) — H1 and incremental H2 via tree rotation

Context. A3 deferred H1 because depccg, a normal-form parser, produces
n-best lists of distinct readings, not the composition/type-raising variants
whose semantic equivalence H1 asserts. The protocol's Route B (the Rotating-
CCG incremental parser of Stanojevic & Steedman 2019) requires a 2018-era
software stack (JDK 8, Scala/DyNet, Python 3.6, PyTorch 0.3.1). A4 replaces
Route B with an in-house rotation of depccg's own 1-best derivations.

Method (scripts/rotate.py). Two rewrites, applied exhaustively bottom-up:
  R1  [X/Y [Y/W W(/Z)]>]  ->  [[X/Y Y/W]>B W(/Z)]>     (forward rotation)
  R2  [NP [(S\NP)/W ...]]< -> [T(NP)=S/(S\NP) [...]]>  (subject raising)
Both preserve lexical categories and predicate-argument dependencies, so each
pair (normal-form, rotated) differs only in derivation shape. Both members are
interpreted by the same ccg2lambda templates (event, primary per A3) and
compared with lambda_norm.compare_pair.
Restriction found during development: raising a noun phrase over its own
post-nominal modifier (NP -> NP/(NP\NP)) is sound category arithmetic but has
no semantic template; R2 is limited to S results.
Scope: R1/R2 do not rotate backward modifiers, coordination or punctuation, so
the rotated derivation is one incremental derivation licensed by CCG, not the
maximally incremental one; connectedness is reported accordingly.

Equivalence checker fix. compare_pair sorted conjuncts before alpha-renaming,
so formulas identical up to bound-variable names could be classed DISTINCT.
Fixed (rename, sort, iterate to fixed point; identical raw output = STRICT).
The Route-A H1 figures in 05_h1.json / 08_h1_event.json were affected
(understated); they are superseded and were already withdrawn under A3.

Results (2,922 sentences, event templates; data/results/17_rotation_summary.json):
- 29,049 rotations and 3,390 type-raisings in 2,880 sentences; 0 category errors.
- Lift: normal-form 97.7%, rotated 97.8%.
- H1: of 2,814 rotated sentences lifted in both derivations, 2,790 STRICT
  (99.15%); the 24 others (21 ill-typed, 3 unreadable) are malformed in BOTH
  derivations (template defects, 83% involving comma coordination). Among pairs
  where both logical forms are well-formed: 2,790 / 2,790 identical.
- Connectedness (prefixes that are constituents): 0.152 -> 0.235.
- H2: relations complete before sentence end 54.9% -> 66.9% (mean lead
  0.287 -> 0.364); rotation makes 24.3% of relations available earlier and
  none later. Properties: 80.8% -> 83.4%.
