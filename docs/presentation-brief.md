# Making folklore archive annotation more affordable

**Opening, in your own words.** “A folklore submission can put a proverb, its translation, the circumstances of collection, and a collector’s interpretation on the same page. The expensive part is deciding what each passage is doing. We tested whether a local model could learn that decision from a stronger teacher. The clearest savings so far came from changing how we describe the page to the teacher. We also have a competitive local baseline and a larger distillation experiment to test.”

## 1. What are we asking the model to do?

Show one illustrative example, explicitly labeled as invented. In “My grandmother said this at weddings / [proverb] / In English this means …”, the three spans can be collection context, folklore item, and translation. Perfectly transcribing all three still leaves three decisions about meaning.

The project has two outputs. Full archive extraction builds a structured record for a submission. The October pilot produced 20 schema-valid records across five PDFs and four configurations. Qualitative review found rewritten OCR, disputed passage boundaries, and uncertain speaker attribution. Independent field accuracy remains unknown. The quantitative results in the rest of this talk concern **role labeling over words in the original PDF**. [Archive findings](../reviews/archive_v3_findings.md)

## 2. Which documents do we actually have?

The database export has 498 records and 496 distinct PDF paths. Only 11 paths matched the accessible collection exactly. The storage snapshot separately yielded 214 actual PDFs totaling 560 pages. Those counts describe different inventories. Exact-path mismatch leaves open the possibility of renamed or reorganized files.

From the accessible pool, quality, length, duplication and evaluation exclusions left 176 sources for teacher labeling. One was later quarantined for collector overlap. The resulting split contains **140 training PDFs with 2,918 spans** and **35 validation PDFs with 695 spans**. Twelve other PDFs are reserved for independent review. Grouping by source component and extracted collector name reduces leakage, though aliases can escape detection. [Corpus audit](../reviews/corpus_audit_2026_12_04.md) · [Expansion report](../reviews/distillation_expansion_2026_12_08.md)

## 3. How does the architecture work?

1. Extract words in reading order. Give each word a stable page-local ID and retain its original text and coordinates.
2. Give the model compact lines of words and IDs. It returns a role plus the first and last word IDs for each passage.
3. Validate the roles, IDs and span boundaries. Recover the text and boxes from the original words. This design avoids asking a model to copy a passage or estimate its coordinates and keeps every prediction inspectable against its source. OCR omissions and reading-order mistakes still propagate.
4. For distillation, run the paid Gemini 3.8 Flash teacher on source documents and save its validated answers. Train Qwen3-32B to generate those answers from the same kind of input. This is supervised learning from teacher-generated targets. Few-shot prompting only supplies examples at inference time.
5. Freeze the four-bit base weights and train rank-eight LoRA adapters, about 67.1 million parameters. The expanded recipe uses three epochs on one Rask L40S. Computing training loss only on answer positions saves memory on long documents. A separate evaluation process is configured to reload the saved adapter and compare its outputs.

A second architecture, LayoutLM, directly predicts roles and passage starts for each word using text and page position. It avoids long JSON generation and supports overlapping roles. In the 19-document pilot it processed the ten warm benchmark pages in about 0.155 seconds, excluding OCR and loading. It also fragmented passages heavily. [Architecture](architecture.md) · [Pilot](../reviews/teacher_student_distillation_2026_12_04.md)

## 4. What do the scores mean?

Five repeatedly used development PDFs contain ten pages and 104 reference regions. The headline comparison asks whether each source word got the right role. Micro F1 pools word-role decisions and balances precision and recall. Document-macro F1 weights each PDF equally. Invalid whole-document output contributes an empty prediction. Merging informant explanation and collector annotation into “analysis” reflects the priority placed on passage function. It makes speaker-attribution errors invisible to the merged score, so retain the fine-label audit. Box overlap is secondary.

| Model or condition | Merged role micro F1 | Valid PDFs | Estimated inference dollars / 1,000 pages |
|---|---:|---:|---:|
| Compact paid teacher | 97.12% | 5/5 | 19.98 |
| Qwen3-32B, base, four-bit | 80.18% | 5/5 | 11.94 |
| Distilled Qwen3-32B | 95.41% | 5/5 | 13.47 |
| DeepSeek R1 Distill Qwen 32B, constrained | 33.32% | 4/5 | 11.25 |
| DeepSeek R1 Distill Qwen 14B, free reasoning | 28.04% | 5/5 | 5.90 |

These are observed configurations with different decoding behavior and historical timings. DeepSeek's “Distill” refers to the publisher’s model. The distilled and historical base Qwen runs used different answer limits on some documents. Moonlight repeated whitespace under constraints and misassigned roles in a short unconstrained probe. Kimi Linear required offloading and failed a JSON smoke test on that runtime. Neither has a comparable corpus score. GLM and Gemma also lack scored runs. [Model comparison](../reviews/open_models_2026_12_08.md)

## 5. Where does Qwen fail?

The base 32B model scored 90.05 on Vietnam, 87.17 on Anglo, 80.24 on Turkey, 53.63 on Taiwan and 49.84 on Thailand. Its document-macro F1 was **72.19%**, eight points below the pooled result. These are five individual PDFs and cannot establish country-level differences.

Of 606 missed reference word-role pairs, 437 words received a different role and 169 were unselected. The model often found the passage but called analysis or context the folklore item. It captured zero of 40 translation word-role pairs, assigning 34 to the item. Item recall was 97.42% and precision 79.46%. Name/address recall was 69.23% against the available reference fields, which are an incomplete inventory of personal information. Automated public-release masking would require a separate review standard.

Plausible contributors include interleaved commentary, ambiguous speaker attribution, multilingual passages, OCR ordering and reference inconsistencies. The audit counts observed errors. It cannot assign a causal share to any explanation. [Error audit](../reviews/robust_failure_audit_2026_12_08.md)

## 6. Which savings are credible?

The most direct paired experiment changed the teacher's input and output representation. On the same ten pages, estimated spend fell from **$0.4814 to $0.1998 (58.5%)**, while fine-grained word-label F1 moved from 85.79% to 86.18%. Box F1 moved from 67.68% to 66.34%. One run per condition supports a cost finding on these inputs. The 86.18% fine score and 97.12% merged score use different scoring definitions. [Paired experiment](../reviews/teacher_student_distillation_2026_12_04.md)

At an assumed **$1 per GPU-hour**, base Qwen gives up **16.94 F1 points** and saves about **$8.03 per 1,000 pages** against the compact teacher. At about **$1.67 per GPU-hour**, the modeled inference savings disappear. The calculation uses 430 seconds of generation for ten pages and excludes training, startup, idle capacity, OCR, storage and staff review. The local and teacher costs are extrapolations from this particular page mix. Even modest extra correction time could absorb the difference. For internal search, measure whether staff find the right passage faster. For releasing records or masking identities, measure missed sensitive mentions and require independent review.

## 7. What did distillation establish?

The first Qwen3-8B student learned from 19 training PDFs. Its fine-grained benchmark F1 fell from 30.48% to 18.44%. Three generations timed out after repeating or fragmenting spans. Two completed documents improved individually, illustrating why reporting only successful outputs misleads. The LayoutLM student reached 48.15% on that same fine-grained benchmark. Capacity, decoding, training coverage and architecture all changed across experiments. “Small models are bad at folklore” goes beyond the evidence.

The expansion accounts for **$6.18 of the $10 additional teacher allowance**, including a reserve for an uncertain request. All 176 teacher targets passed source/structure checks. The grouped validation set measures agreement with the teacher. It contains only one Ukrainian document and zero folklore-language spans. Training is also skewed, with 95 Taiwan miscellaneous, 35 Syria and 10 Ukraine PDFs. Training completed all 105 steps. The reloaded adapter scored 95.41% on the five development PDFs and 84.04% teacher agreement on 35 validation PDFs. Independent human evaluation remains pending. [Expansion report](../reviews/distillation_expansion_2026_12_08.md)

## 8. What decision should the audience take away?

Use the compact teacher as the current reference system. Treat local Qwen as an option for review-assisted draft annotation. Before switching, compare the reloaded adapter and base on identical documents with matched decoding budgets. Report whole-document validity, per-document F1, translation recall, identifier recall, elapsed time and peak memory. Then independently annotate and adjudicate the twelve reserved PDFs before scoring predictions. Track reviewer correction minutes per page. That last measurement turns a GPU-price comparison into a workflow decision.

**Closing line.** “We already know how to make the strong teacher cheaper. We have identified exactly where the local model loses meaning. The expanded student earns its place if it reduces those errors on unseen, independently reviewed documents at a lower total cost.”

## Questions to expect

- **Why skip exact boxes?** Source-word spans preserve a path back to original coordinates. Archivists can still inspect geometry while the primary metric rewards assigning the right meaning to the right text.
- **Why trust the teacher?** Its agreement with existing references was high on five development PDFs. Independent review is how we detect systematic mistakes that both teacher and student might share.
- **Why run locally?** Local inference offers control over deployment and can use existing GPUs. The present experiment still sends documents to an external teacher for labeling. Privacy and cost depend on the chosen stage.
- **What is the technical contribution?** A reproducible, source-grounded pipeline for comparing teacher generation, local generative adapters and direct word tagging, with document-level failure accounting and a reserved human-review set. The experiments support a workflow contribution; a new general-purpose model or state-of-the-art claim would require broader evidence.
