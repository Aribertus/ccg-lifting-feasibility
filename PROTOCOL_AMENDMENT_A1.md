# Protocol amendment A1 (2026-11-16) — H1 metric decomposition

Trigger: smoke-test audit of M-H1a (19 sentences, 672 spurious pairs,
emnlp2015 templates). Observed invariance at the original STRICT/ACCONJ
definition: 43.6%, far below the pre-registered >=95%. Per protocol, all
failures audited; attribution:

1. 227/672 pairs (33.8%) involve at least one ILL-TYPED term: a lambda in
   boolean position, i.e. unreduced semantic composition. These are
   template failures on non-canonical (type-raised/composed) derivations,
   not meaning differences. The smoke XML shows them concentrated in the
   alternative (lower-ranked) derivations.
2. Among well-typed pairs, three enumerable representational variants
   explain most remaining differences: TrueP placeholder conjuncts;
   equality indirection exists v.(v = c & phi) vs phi[v:=c]; proper nouns
   rendered as predicates vs constants. A declared rewrite system R
   (TrueP-elim; equality-elim; entity-collapse restricted to symbols
   attested as constants within the pair) normalizes these. Each rewrite
   is semantically sound under ccg2lambda's naming convention.
3. A residual of genuinely divergent well-typed pairs remains (smoke:
   150/672), including copula argument flips (be(x, jacob) vs
   be(esau, jacob)) from identical supertag sequences: ccg2lambda's
   node-level rules are derivation-shape-sensitive, so the grammar-level
   derivational-equivalence property is NOT fully delivered by this
   instrument.

Amended H1 reporting (applies to the full study, decided before the
study corpus is parsed):
- M-H1a (primary): invariance of WELL-TYPED spurious pairs at
  STRICT-or-REWRITE equivalence. Pre-registered expectation revised: no
  numeric bar; the quantity is measured and attributed, with the residual
  DISTINCT pairs sampled and classified by hand in the validation pass.
- M-H1-illtyped (new): fraction of spurious pairs involving an ill-typed
  term = the template composition-failure rate, reported by register.
- M-H1a-strict retained for transparency.
- The templates sensitivity run (depccg's native event templates,
  semantic_templates_en_event.yaml) is promoted from optional to
  required: whichever template set shows the lower ill-typed rate at
  comparable coverage becomes the primary instrument for the paper, the
  other reported as sensitivity.

Consequence for the paper: H1's answer becomes two-part — the invariance
property holds at the grammar level (argument, unchanged) and is
delivered only partially by the existing template-based instrument
(measured, with failure modes attributed). This is reported as a finding
about the instrument, not padded over.
