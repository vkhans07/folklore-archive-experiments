# Qwen3-32B content and role error audit — 4 December 2026

Qwen3-32B is better at finding the folklore text than the original 20-label
score suggests, but its remaining role and person-information errors matter.
Applying Tim's proposed teller/collector analysis merge raises source-word
role F1 from **65.14% to 80.18%**, without running or changing the model.
Exact box matching is secondary in this audit, as requested.

## Tim's advice and the evaluation contract

[Tim's October 31 email](https://mail.google.com/mail/u/?authuser=vkhans%40berkeley.edu#all/1a19489f578acd45)
recommends reducing the labeling space, capturing region/type/item, merging
teller and collector analysis, and retaining detailed informant/collector
information for PII filtering. The current user instruction additionally
de-emphasizes exact boxing.

I therefore analyze selected source word IDs, independent of how many boxes
or fragments contain them. A separate scoring view maps informant_explanation
and collector_annotation to analysis. Other labels, particularly person fields,
remain distinct. This mapping implements one specific part of Tim's advice;
it is not an invented complete replacement schema or an assertion that
geographic region, cultural origin and informant background are interchangeable.

The audit covers the final usable 32B output: the 8,192-token-budget Vietnam
response and the four completed original responses. All five are structurally
valid; all 201 predictions were regenerated from their saved source IDs and
verified against saved text/boxes. There are 104 existing reference regions
across ten PDF pages. I inspected all ten source-page renders and reviewed
representative disagreements. This is an agent audit, not independent human
adjudication. No reference rows or predictions were edited, and no new model
calls were made.

## Content-first results

| Measure | Qwen3-32B | Teacher, same scoring view |
|---|---:|---:|
| Original fine roles, direct source-word F1 | 65.14% | 85.19% |
| Teller/collector analysis merged, source-word F1 | **80.18%** | **97.12%** |
| Label-free retrieval precision / recall | 98.80% / 94.19% | 98.91% / 99.73% |
| Annotated names/addresses union precision / recall | 63.38% / **69.23%** | 75.00% / 92.31% |

These are source-word metrics, not exact box IoU or exact region-text matching.
The previous 65.52% headline uses word centers inside software-derived prediction
boxes. Direct selected-ID scoring is 65.14%: removing rectangle spillover changes
only 0.38 percentage points. The large improvement to 80.18% comes from the
analysis-label merge, not from changing box tolerances.

Label-free retrieval is **not task accuracy**. References cover 2,633 of 2,679
input words; retaining every word would obtain 100% recall and 99.13% label-free
F1. The model's label-free F1 is 96.44%, below that trivial baseline. The difficult
part is deciding what the text represents and identifying sensitive information.

Micro scores also favor the long Vietnam document, which supplies 57.7% of
reference word-label pairs. Giving each document equal weight yields 52.37%
fine-role F1 and 72.19% merged-analysis F1.

| Document | Fine-role F1 | Analysis merged F1 |
|---|---:|---:|
| Vietnam | 77.90% | 90.05% |
| Taiwan | 53.63% | 53.63% |
| Turkey | 36.69% | 80.24% |
| Thailand | 49.84% | 49.84% |
| Anglo/Vietnamese proverb | 43.81% | 87.17% |

## Primary error modes

### 1. Fine speaker-attribution errors, partly removable under Tim's advice

Of 997 missed fine word-label pairs, **828 (83.0%) are words that were retrieved
under another role**; 169 have no predicted role. The largest confusion is
informant explanation labeled collector analysis: 391 word-label pairs. Merging
those two roles eliminates that disagreement and raises aggregate F1 by 15.04
percentage points.

Some disagreements reflect questionable reference conventions. In Turkey, the
source explicitly says the interpretation represents the collector's thoughts,
although the informant approved it; the reference calls it informant explanation
and Qwen calls it collector analysis. In the Anglo document, the collector's
paragraph begins with agreement with the informant's interpretation, but the
reference again uses informant explanation. Qwen's collector-analysis choice is
reasonable in both cases. These are poor targets for forcing a finer distinction.

**Action:** use a shared analysis label for this task. Keep attribution as optional
provenance when supported, rather than making it a primary success criterion.
The teacher also benefits from this merge; do not treat all of these original
fine-label disagreements as small-model deficiencies.

### 2. Substantive content-role mistakes that survive the merge

The model confuses collection/performance context, analysis and the item itself.
Notable source-verified examples:

- Taiwan page two: commentary about the holiday and whether the narrative is a
  myth or legend is labeled folklore_item. It retrieves 94 reference-covered
  analysis words under the wrong role. Merging analysis speakers does not help.
- Vietnam's TEXTURE section describes the telling and collection circumstances;
  80 reference-covered words are labeled folklore_item.
- Taiwan's account of how the informant learned the story is labeled informant
  explanation rather than collection context (65 reference-covered words).
- Thailand's continuous paragraph shifts from how the expression was learned to
  what it means. Qwen labels the continuation collection_context, losing 53
  explanation word-label pairs.

Collection-context recall is only **44.62%**. These failures are consistent with
an overly broad item label, weak tracking of section/function transitions, and
unclear examples at context/analysis boundaries. Those are hypotheses about
cause, not isolated causal experiments. All pages were supplied in native
context; input truncation does not explain the audited failures.

**Action:** use contrastive examples of item vs analysis and context vs meaning,
especially page continuations and transitions inside one paragraph. These
examples matter more than teaching exact rectangles.

### 3. Original text and English translation are conflated

The model emits **zero folklore_translation annotations** across all five
sources. None of the 40 reference translation word-label pairs is correctly
assigned that role; 34 are selected under folklore_item. English glosses and
idiomatic translations are often recovered, but their function is wrong.

The Turkey example is more consequential: Qwen selects the English translation
as the item while omitting the original Turkish proverb. That loses source
content, not just a fine boundary. Thailand and Anglo likewise label English
translations as item text.

Folklore-item precision/recall/F1 is **79.46% / 97.42% / 87.53%**: very high item
recall comes with inappropriate inclusion of translations and commentary.
Combining original and translated text for a retrieval-only diagnostic gives
96.93% recall, but that should not hide the lost distinction or the missing
original Turkish text.

**Action:** retain original vs translation if source fidelity matters, with
examples distinguishing native script, romanization, literal gloss and idiomatic
English. If the product chooses to index them together, store provenance so they
can still be distinguished later. Tim's advice merges analysis speakers; it does
not explicitly authorize merging translations into originals.

### 4. Person-role confusion and actual identifier omissions

The model repeatedly calls top-of-page informants collectors, bundles unrelated
profile fields together, and mishandles bottom-of-page collector information.
The Vietnam collector name and street-address footer is entirely absent from
predicted spans. In Taiwan, a collector name is selected as collector analysis;
a repeated informant name on page two is omitted. These persist even when
informant/collector distinctions are ignored for identifier filtering.

Pooling both roles' name/address labels covers **45 of 65 annotated identifier
words (69.23%)**, leaving 20 uncovered by those labels. Twelve of those 20 are
not selected under any label; eight are retrieved under another, nonidentifier
role. Swapping a name from informant to collector is less consequential for a
pooled PII mask, but actual omissions and labeling names as analysis are not.

The broader union of all person-information labels reaches 71.05% recall. Both
are proxies over existing annotated fields, **not complete PII detection rates**:
the references do not comprehensively label every personal mention in narrative
text. Thailand's self-report also shows why one person can legitimately fill
both informant and collector roles.

**Action:** keep a separate names/addresses screening pass that accepts either
person role, checks repeated headers and footers, and records uncertain
attributions. Preserve finer person fields for downstream use, as Tim requested;
do not assume high narrative performance establishes reliable PII filtering.

### 5. Type and geographic metadata need their own field-level check

Only two of five reference genre words receive the correct genre role. None of
four reference origin words receives the origin role. These are tiny samples,
not stable population estimates, and word-label scores are not equivalent to
semantic country/type accuracy.

For example, Taiwan and Anglo genre spans contain both a valid type and cultural
origin in a single mixed field. Turkey predicts the country from a body passage
rather than the reference's adjectival origin header. That may be geographically
useful despite failing the source-location comparison. Conversely, Vietnam omits
the explicit genre/origin fields, and Thailand misassigns its typed genre/language
header as a person's name.

**Action:** evaluate source-supported region/type values separately from region
boundaries. Permit a sensible normalized country/culture value with source
provenance; adjudicate country vs cultural tradition vs informant residence.
The existing five-document region-label benchmark alone cannot establish that
field-level accuracy. Do not silently relabel residence as folklore origin.

## Secondary issues: OCR, fragmentation and output budget

The source PDFs visibly contain OCR errors: Thai script is badly represented in
the extracted words, handwritten titles become nonsense tokens, and some
reference text is corrected or noisy relative to OCR. Qwen's returned strings
are all software-derived from source IDs; there is no freely generated
transcription to hallucinate here. It can still select an OCR-noise token and
incorrectly label it as a name. Better OCR or selective vision review may help,
but that effect has not been tested.

There are 13 automated reference/OCR mismatch candidates. Some reference boxes
include neighboring text; some speaker labels are debatable. These are review
flags, not automatically corrected gold. All source references remain unchanged.

The model emits 201 regions versus 104 references. Multiple small pieces can
retrieve the correct content, so this audit does **not** count fragmentation
itself as a primary semantic failure. Its main costs are output length and
readability. The Vietnam run needed 4,328 tokens: the original 4,096-token cap
truncated it just 232 tokens before completion. With the larger budget, all
five outputs are source-valid. That earlier failure was a generation-budget
problem, not evidence that the model missed the whole document.

Rectangle projection adds only 25 word-label memberships in aggregate beyond
the selected IDs. Individual rectangles sometimes include neighboring lines,
but this is a small effect on aggregate word F1. Exact box F1 should remain a
secondary diagnostic rather than drive the next training iteration.

## Recommended next experiment

1. Use the shared analysis label and content/field metrics as the primary
   development rubric. Preserve the original fine results as a historical
   comparison; do not claim that rescoring retrained or improved the model.
2. Build a small corrected set targeting original/translation, item/analysis,
   context/meaning, top informant vs bottom collector blocks, and repeated PII.
   Keep examples source-grouped and reserve unseen documents for evaluation.
3. Evaluate region/type values at document level with provenance and explicit
   normalization rules, rather than exact rectangle alignment.
4. Distill the teacher under this clearer contract, retaining fine person fields
   in a separate extraction/screening step. The same teacher reaches 97.12%
   merged-role source-word F1, leaving an observable quality target for 32B.

## Reproducibility and private review

Run .venv/bin/python -m finetuning.distillation.audit_32b locally. It reads frozen
outputs and local references, validates source conversions, records input and
reference-export hashes, and generates:

- finetuning/local/distillation-v1/audit-32b/audit.json: all metrics,
  decompositions, per-label results and per-reference coverage.
- reviewed_cases.json: eight representative cases reviewed against source pages,
  including probable reference-convention issues; not human adjudication.
- index.html: private two-column source/text viewer with label filters and the
  analysis merge; exact overlays are optional and off by default.
- tim_advice.json: advice source and the applied scoring interpretation.

The private viewer contains names/addresses and stays in the ignored local data
directory. The audit's regression checks verify fragmentation invariance, role
merge limits, omission-vs-confusion accounting, and rectangle spillover. This is
five-document development evidence, not a held-out generalization estimate or
a production privacy evaluation.
