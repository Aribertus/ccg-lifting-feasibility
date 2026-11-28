# Protocol amendments A2 and A3 (2026-11-23/24)

Both amendments were made AFTER the full study run, in response to audits
of its output. They are reported as post-hoc changes; the original metrics
and their values are retained in data/results/ (05-09) for transparency.

## A2 — H2 metric redefinition (availability of saturated predications)

Audit findings on the original M-H2b (data/results/06_h2.json: mean lead
0.47, 100% positive):
1. Sentence end was counted at the final punctuation token, so a
   predication available only with the complete sentence still scored a
   positive lead (10% of cases). Corrected value: 90% positive, lead 0.44.
2. 98% of counted predications were one-place lexical predicates whose
   symbol appears in the word's own lexical entry; "availability" therefore
   measured word position, not composition.

Amended metric: a predication is available at the earliest constituent
end where it occurs SATURATED (no argument lambda-bound); sentence end
excludes trailing punctuation; event-template thematic roles
(Subj(e) = x) count as two-place relations; punctuation symbols are
excluded, proper names kept. Reported separately for properties (arity 1)
and relations (arity >= 2), with the share saturated within a single
word's entry (frac_lexically_saturated) and a composed-only subset.

## A2 (cont.) — Route A prefix measures

- M-H2a (connectedness) is dropped under Route A: depccg always returns a
  spanning category from the permissive root list (connectedness 1.0 by
  construction; 77% of prefixes coerced to S[dcl]). Genuine connectedness
  requires an incremental parser (Route B).
- M-H2c (stability) is reported against the longest prefix of the same
  sentence and excluding the newest word (64% stable), as an upper bound
  on reanalysis given the root-category coercion.

## A3 — Primary template set, and H1

1. Template choice. A1 selected the template set with the lower ill-typed
   rate "at comparable coverage". Measured 1-best lift on the 500-sentence
   subsample: emnlp2015 41.0%, event 97.4%. Coverage is not comparable, so
   the A1 condition does not hold; the event templates become primary.
   Cause of the emnlp2015 failures (15-sentence re-parse with error logs):
   punctuation and compounds lexicalized as constants (_COMMA, _HYPHEN,
   possessive 's) and then applied as predicates, producing ill-formed
   terms; pervasive in LLM prose (comma-coordinated modifiers, hyphenated
   compounds).
2. No re-parsing. Syntax is independent of the semantic templates;
   scripts/resemantize.py re-applies ccg2lambda to the cached parse trees.
   Validity check: re-semantizing with emnlp2015 must reproduce the
   original 1-best lift rate (0.403).
3. H1 deferred to Route B. depccg is a normal-form parser: its n-best list
   contains distinct readings (e.g. PP attachment with identical supertag
   sequences), not the composition/type-raising variants whose semantic
   equivalence H1 asserts. The Route-A H1 numbers (37% / 15%) are not a
   test of H1 and are not reported as such. H1 requires derivation pairs
   that differ only in composition and type-raising, e.g. incremental
   (tree-rotation) vs normal-form derivations of the same sentence.
