# Feasibility Study Protocol — §sec:feasibility (RQ2, H1–H3)

**Paper:** *From Dependency to Compositionality* — resubmission to Neurosymbolic Artificial Intelligence
**Status:** design for reaction, before any code is written
**Scope guard:** this study answers RQ2 only — does the lifting behave as claimed on LLM-generated text? It is a feasibility study of the *substrate* (parser-side risk), not a benchmark and not an evaluation of the checking layers (RQ3). Every design choice below is pre-registered in spirit: metrics and success criteria are fixed before data is collected, and all three hypotheses are reportable whichever way they come out.

---

## 1. Corpus

**Design: generating model × register, crossed.** H3 needs the crossing (its claim is that coverage tracks register, not model); H1 and H2 run on stratified subsamples of the same corpus.

**Models (M1–M4).** One each from: OpenAI, Anthropic, Google, plus one open-weights model (Llama or Qwen class). Three is the minimum for H3; four is better. *Decision D1: which four, given your API access.* Decoding fixed across models: one temperature (suggest 0.7), default sampling otherwise, all settings logged.

**Registers (R1–R5), ordered a priori by distance from CCGbank's newswire** — this ordering is the pre-registered predictor for H3, fixed before any parsing:

| | Register | Prompt template sketch |
|---|---|---|
| R1 | News/encyclopedic | "Write a short news-style report on [topic]." |
| R2 | Explanatory | "Explain to a general reader how [topic] works." |
| R3 | Argumentative | "Make the case that [claim], in a short opinion piece." |
| R4 | Technical-scientific | "Write the background section of a scientific abstract on [topic]." |
| R5 | Conversational | "Write a casual message to a friend about [topic]." |

A shared bank of ~25 topics crosses all registers and models, so topic is not confounded with either factor.

**Unit and filtering.** The unit is the sentence. Automatic segmentation, then filters: declarative, 5–40 tokens, no lists/code/formulae/URLs; questions and imperatives excluded (logged, since their rate per register is itself worth a sentence in the paper). Target ≈ **120 sentences per cell → ~2,400 sentences** (4×5). *Decision D2: cell size — 120 is comfortable on a workstation; 60 halves everything if time presses.*

**Optional human anchor.** One small human-authored sample per register (public-domain or permissively licensed) as a calibration point for H3. Strengthens the "register, not producer" story but adds sourcing work. *Decision D3: include or drop.* Recommendation: drop for the feasibility study; note as future work.

## 2. Instruments

**Primary pipeline: depccg → ccg2lambda.** depccg (Yoshikawa et al. 2017) gives wide-coverage A\* parses with n-best output in a format ccg2lambda consumes; this is the pipeline the paper already names. Known risk: dependency rot (AllenNLP-era stack). Mitigation: I build a pinned **Dockerfile** first, so the environment costs you one `docker build`, not the lost day we predicted. Fallback if depccg proves unbuildable: EasyCCG (Java, n-best supertags) with the C&C/Boxer-style semantic route — same study design, one paragraph of methods changes.

**H2 instrument, two routes — both honest, differently strong:**

- **Route A (guaranteed):** prefix re-parsing. Every prefix w₁..t of a sentence is parsed independently; the best *spanning* category over the prefix is read from the chart (fragmentary prefixes yield multi-constituent states — recorded as "not connected"). This measures prefix-category behaviour *under full reanalysis freedom*, which is a meaningful upper bound on stability.
- **Route B (ideal, conditional):** the Stanojević–Steedman incremental tree-rotation parser, which maintains the true left-to-right connected state S_t the paper's §3.1 table depicts. This is the natural ask to Steedman — it also formalizes his involvement, and research code from his group is the right instrument for a paper acknowledging him. *Decision D4: do you want to make that ask now? I can draft the email.* The protocol treats Route B as an upgrade, not a dependency: Route A results stand alone; Route B, if the parser lands within ~3 weeks, is reported alongside.

**Latency** (Reviewer 1's point): wall-clock per sentence and per prefix, both routes, one table row. Cheap to log, worth having.

## 3. Operationalization of H1–H3

### H1 — Term invariance across derivations
*"The lambda term assigned to a sentence is invariant across the parser's alternative derivations, up to genuine ambiguity."*

For each sentence in a stratified subsample (**n ≈ 500**, balanced over cells): take the parser's **25-best derivations**; map each through ccg2lambda; **normalize** terms (α-conversion, β- and η-reduction to normal form). Classify each derivation pair:

- **Spurious pair:** identical lexical category assignment to every word, different derivation tree. *Prediction: identical normalized terms.*
- **Genuine pair:** differing supertag sequence or attachment. *Distinct terms are permitted — the sentence is ambiguous.*

**Metrics.** M-H1a: invariance rate over spurious pairs (the derivational-equivalence property, measured in a real pipeline — template artifacts and bugs surface here and are reported, not hidden). M-H1b: number of distinct semantic classes per sentence, with a residue analysis of what drives multiplicity (lexical category choice vs attachment vs scope). Term equality is syntactic identity after normalization; logical equivalence is undecidable and we say so — near-misses (terms differing only in, e.g., conjunct order) are counted separately.

**Success criterion (pre-registered):** M-H1a ≥ 95%, with every failure audited and attributed (pipeline artifact vs genuine counterexample). A genuine counterexample would be a finding about the template mapping, and reportable as such.

### H2 — Prefix availability
*"The category assigned to a prefix stabilizes before the sentence ends, so the prefix-level typed object is available before completion."*

Same subsample as H1. Three metrics, from weakest to most paper-relevant:

- **M-H2a — connectedness:** fraction of prefix positions whose best analysis is a single spanning category (vs a fragment sequence). Descriptive, by register.
- **M-H2b — availability lead (the headline metric):** for each atomic predication in the sentence's final logical form, the earliest prefix position t at which that predication is already present in the prefix term; lead = (n − t)/n. This is the paper's earliest-flagging claim turned into a number: the mean fraction of a sentence by which a predication precedes sentence end. *Prediction: positive and substantial for the declarative registers.*
- **M-H2c — stability/reanalysis:** fraction of prefixes whose assigned category is consistent with the final derivation (Route A), or the tree-rotation/reanalysis count (Route B). High reanalysis in some register would be a genuine, honest finding about the synchronous regime's garden-path hazard (§sec:synchronous).

**Success criterion:** M-H2b > 0 for a clear majority of predications in R1–R4; M-H2a and M-H2c reported descriptively, no threshold (exploratory).

### H3 — Coverage tracks register, not model
*"Parse coverage degrades with distance from the parser's training register, not with the identity of the generating model."*

Full corpus (~2,400). Two nested rates per sentence:

- **M-H3a — parse rate:** the parser returns a derivation at all.
- **M-H3b — lift rate (end-to-end):** the derivation converts to a well-formed lambda term. The gap M-H3a − M-H3b isolates template-coverage failures from parser failures — a distinction the paper should own explicitly.

**Analysis.** Logistic regression: lift ~ register + model + sentence length (topic as a random effect if we go mixed-effects; plain logistic with topic dummies if you prefer lighter machinery — *Decision D5*). **Success criterion:** register effect substantial and monotone in the pre-registered R1→R5 ordering; model effect negligible (CI on odds ratios compatible with no effect). A real model effect would falsify H3 as stated — and would be one of the more interesting findings the study could produce, so the discussion slot in the paper is written to accommodate it.

## 4. Manual validation

A stratified **100-sentence** hand-check: parse plausibility and term adequacy, judged by you (the linguistic calls are yours; I pre-annotate with the pipeline's output and flag suspicious cases). This is the audit trail behind every rate reported, and the answer to "did you just trust the pipeline?"

## 5. Deliverables, release, timeline

**Code and data.** A companion repo under your GitHub (Aribertus): Dockerfile, generation scripts (prompt bank + logging), segmentation/filtering, parsing harness (both routes), normalization and equivalence checker, analysis notebooks, and the corpus + per-sentence results as CSV/JSON with a README. NAI requires data in community formats, openly available — this design satisfies that from day one, and the paper's Data Availability statement changes accordingly.

**Paper output.** §sec:feasibility (~3–4 pages): Setup; H1; H2; H3; latency and limitations — plus the three one-sentence results that fill the bracketed H1/H2/H3 slots in the Discussion, and one sentence for the abstract.

**Division of labour.** I write all code, the analysis, and the section draft; you run the pipeline locally, supply API access for generation, make the linguistic calls on the validation sample and the D-decisions, and (if D4 = yes) make the Steedman ask.

**Timeline, part-time:**
1. Week 1 — environment (Docker image building and smoke-tested on 20 sentences end-to-end); Steedman ask sent if D4 = yes.
2. Week 2 — corpus generated, filtered, frozen (no edits after freeze).
3. Week 3 — H3 full run.
4. Weeks 4–5 — H1 + H2 (Route A; Route B folded in if the parser arrived).
5. Week 6 — validation sample, analysis, section draft.

## 6. Risks, named

- **depccg won't build** → Docker first; EasyCCG fallback ready.
- **ccg2lambda templates choke off-newswire** → that is M-H3a vs M-H3b data, not a study failure; reported as the template-coverage gap.
- **Prefix parsing of non-constituent prefixes** → Route A's "not connected" category absorbs it; the chart-reading step is the one genuinely fiddly piece of engineering, and I'll validate it against the paper's own John-loves-Mary and Zeus tables as unit tests.
- **Route B never arrives** → Route A stands alone; the paper says which route was used.
- **A hypothesis fails** → each failure mode above has a designated reading in the paper; nothing here is run-until-it-confirms.

## 7. Decisions needed from you (D1–D5)

1. **D1** — the four generating models (which APIs you hold).
2. **D2** — cell size: 120 (recommended) or 60.
3. **D3** — human-authored anchor: drop (recommended) or include.
4. **D4** — ask Steedman for the incremental parser now? (I draft the email on a yes.)
5. **D5** — H3 statistics: mixed-effects (stronger) or plain logistic with controls (lighter).

React to anything above — especially the metric definitions in §3, which are the commitments the paper will be held to — and on your go I start with the Dockerfile and the end-to-end smoke test.
