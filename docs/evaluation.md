# Evaluation and output contracts

## Tasks and prompt versions

| Target | CLI versions | What can currently be scored |
|---|---|---|
| archive | archive_v2 (default), archive_v3 | Request completion, JSON parsing and schema compliance; no adjudicated full-record field-accuracy set |
| regions | regions_v1 (default), regions_v3, regions_v4 | Agreement with the supplied active region references |
| classification | Separate finetuning/classification scripts | Validation agreement for fine genre, language of origin, coarse folder genre |

Never report archive schema compliance as extraction accuracy. The nested archive
schema and the 20 region roles are related research contracts, not automatic
transforms of one another. config/archive_region_relationship.md records that
relationship. Historical field decisions are in config/prompt_archive_v3_notes.md;
region conventions are in config/prompt_regions_v4_notes.md.

## API workflow

Restore the private inputs and run prepare first ([setup](setup.md)). All phases
below must use the same target/version:

```bash
python -m folklore_eval predict --target regions --prompt-version regions_v4 \
  --phase development --model gemini_flash --dry-run
python -m folklore_eval predict --target regions --prompt-version regions_v4 \
  --phase development --model gemini_flash --concurrency 1
python -m folklore_eval evaluate --target regions --prompt-version regions_v4 \
  --phase development --model gemini_flash
python -m folklore_eval report --target regions --prompt-version regions_v4 \
  --phase development
```

For a new frozen evaluation identity, freeze deliberately, review the changed
lock, then use phase evaluation. Do not overwrite a historical lock merely to
bypass a mismatch:

```bash
python -m folklore_eval freeze-prompt --target regions --prompt-version regions_v4
```

The phase string evaluation is an artifact namespace and lock check. It does
not make repeatedly used development PDFs into an untouched test set.

predict saves exact requests, raw responses, usage, timing, request identities,
finish reasons and validation errors. Completed malformed responses are cached;
--no-resume creates a separate attempt. Transport retries are bounded; settings
are recorded. Omitting selectors can invoke all models/documents. JSON fences,
partial responses, unknown IDs and invalid spans are not silently repaired.

## Region contract and metrics

Traditional output is an annotations array of page_num, label, text and normalized
bbox=[x0,y0,x1,y1]. Repeated labels are allowed. Source-word variants instead
return label, first_word_id and last_word_id; software derives text and union
boxes. A span must be inclusive, ordered and page-local.

- Text exact matching is a page/label/text multiset intersection after NFC and
  whitespace normalization. Case and punctuation remain significant.
- Box matching is one-to-one by page and label with IoU at least 0.5. Assignment
  maximizes qualified match count before total IoU. The historical policy exempts
  unmatched predictions fully contained by a same-label/page reference from box
  false positives. It does not create a true positive or remove a false negative;
  the reverse containment is not exempt. Exact duplicate contained boxes also
  receive this exemption, while duplicate text still counts as a text FP.
- Word-label coverage compares sets of page-local OCR word/role pairs. The
  traditional scorer uses word centers inside boxes. It tolerates different
  segmentation if covered words/roles stay the same.
- The latest content audit uses selected prediction IDs directly. Reference word
  membership still comes from reference boxes. It measures the selected content
  independently of the rectangle that software draws around it.
- Character edit diagnostics apply to matched regions and are not independent
  full-document transcription accuracy.

Counts are micro-aggregated for precision/recall/F1; document-macro scores are
separate. Long narratives can dominate micro averages. Invalid completed region
outputs receive empty predictions in the local model/distillation comparisons,
so missing reference words still count against recall. Transport failure, invalid
JSON, valid structure and semantic correctness are separate outcomes.

## Tim-aligned content-first audit

```bash
python -m finetuning.distillation.score
python -m finetuning.distillation.larger_summary
python -m finetuning.distillation.audit_32b
```

These commands require the frozen private distillation bundle and saved outputs.
They make no model calls. audit_32b merges only informant_explanation and
collector_annotation into analysis for a separate view, retaining the original
fine labels and artifacts. It also measures name/address union coverage and
source-reviewed error examples. Exact rectangles are secondary.

Label-free retrieval is diagnostic, not task accuracy: the five-document
references cover nearly all input words, so returning everything is a strong
trivial baseline. Name/address recall is only a proxy over annotated identifiers,
not a complete redaction safety rate. More useful next targets are correct item,
translation, context, analysis and person roles, plus normalized source-supported
region/type values with provenance.

## Interpretation limits

The five PDFs have informed prompt changes and error analysis. Database and
teacher labels have not been independently verified. Region/type value accuracy
needs its own field-level rubric: country/culture, residence and collection
location cannot be silently equated. See [the 32B audit](../reviews/qwen32_error_audit_2026_12_04.md)
for concrete remaining failures and reference-convention issues.

Price tables are dated estimates, not live quotes or invoices. Cached-input and
thinking-token accounting vary by provider. The teacher budget ledger retains
uncertain timeout reservations rather than assuming no charge. GPU costs are
not included in the paired teacher API estimate.
