# Folklore PDF audit: cheaper inference and teacher-student training

The available corpus supports an affordability experiment using the strong
existing zero-shot systems as teachers/reference baselines. The immediate
opportunities are reducing coordinate-token overhead, segmenting a large bundle,
and selectively handling image/handwriting pages.

No model/API calls, extraction labeling, source-file edits, training or split
changes occurred during this audit.

## Corpus

All 214 item PDFs in the saved S3 inventory are present with matching object
sizes. All open successfully. This audits the local snapshot, not a fresh remote
listing. Eleven files connect to Mongo records by exact source key.

| Source folder | PDF files | Pages |
|---|---:|---:|
| Syria | 56 | 307 |
| Taiwan miscellaneous | 141 | 228 |
| Ukraine poetry/rhymes | 17 | 25 |
| **Total** | **214** | **560** |

Syria 1.pdf is a **182-page bundle** containing multiple forms/items and repeated
scans. The other 213 PDFs have 1-5 pages. Filenames are therefore not equivalent
to independent folklore items. The bundle needs item-boundary segmentation.

## Text and layout

551/560 pages have some text-layer words; nine have none, across seven PDFs.
Two PDFs have no text layer on any page. Two additional pages have fewer than
ten words. Text presence does not establish accurate or complete transcription.

The assistant visually reviewed 21 targeted pages: all 14 pages with automatic
warnings, six bundle pages and one cross-file overlap candidate. These reviews
assess source quality, not extraction-field truth.

| Visually observed content on no-text pages | Pages | Route |
|---|---:|---|
| Arabic handwriting | 2 | Multilingual transcription/vision |
| Chinese lyrics with notation/illustrations | 2 | Multilingual vision; retain music/images |
| Mixed English/Cyrillic or Cyrillic handwriting | 2 | Multilingual transcription; one needs orientation repair |
| Photograph | 1 | Preserve image attachment |
| Music notation | 1 | Preserve attachment; define music scope |
| Blank scan with speckle | 1 | Preserve provenance; omit from text inference after review |

The two sparse pages are another Arabic handwriting page and another photograph.
This supports selective vision/OCR rather than English OCR across the corpus.
Handwritten details may also be missing from otherwise readable text layers.

Three corpus pages have one out-of-bounds word box each, associated with corner
marks. All words and raw geometry are retained and flagged. The audit saves
complete text, normalized displayed-page word boxes and stable content-linked
document/page/word IDs, including pages without OCR.

## Duplication and leakage

No whole PDFs are byte-identical, and no page raster hashes match at the audited
rendering resolution. These checks miss rescaled/re-scanned copies:

- Bundle pages 34 and 60 (one-based) have identical normalized page text.
  Visual review confirms the same form with different scan placement.
- Text similarity flags 33 page pairs: 32 inside the bundle and one cross-file
  pair. The cross-file pair is bundle page 152 and Syria 5.pdf page 1.
  Visual review confirms the same item with different scan quality.
- Grouping that confirmed cross-file pair yields 213 conservative document
  components. This is not a count of independent items or collector groups.
  Other near-duplicate candidates remain review-only.
- No exact file, rendered-page or normalized whole-page-text overlap was found
  with the five benchmark PDFs. This does not rule out shared collectors or
  related material.

No sources were deleted or aliases invented. New splits should group confirmed
rescans/items, retain bundle parentage, and group collectors once identified.
The existing five development PDFs and their references remain unchanged.

## Measured input-token overhead

Counts use the saved Qwen3 tokenizer. They exclude system prompts, schemas,
reasoning and outputs.

| Representation | Corpus content tokens | Median/PDF |
|---|---:|---:|
| Pretty coordinate JSON | 10,419,448 | 29,959 |
| Compact coordinate JSON | 6,938,291 | 19,880.5 |
| Line boxes + word IDs/text | 1,765,656 | About 4,963 |
| Plain text | 175,161 | 503 |

Line/word IDs use **74.6% fewer content tokens than compact coordinate JSON**.
The backend retains every individual word box, while the model sees line boxes
and word IDs/text. Plain text is cheaper but omits spatial IDs.

36 PDFs exceed 32,768 content tokens with compact coordinates; only the 182-page
bundle does with line IDs. That bundle needs segmentation even as plain text.
Context budgets must also reserve space for prompts and generation.

All 214 line-ID inputs preserve every source word/ID in original extracted order.
An initial grouping method could reorder seven interleaved-layout documents;
run-preserving line groups corrected that, and full-corpus fidelity checks pass.

### Existing benchmark, using frozen source inputs

This comparison starts from the saved benchmark inputs rather than re-extracting
the PDFs. It preserves all words, word order and non-page metadata, including
source filenames. Exact word geometry remains in the backend map.

| Document | Original compact input | Line/word IDs |
|---|---:|---:|
| Vietnam legend | 87,021 | 21,171 |
| Taiwan holiday lore | 24,557 | 6,000 |
| Turkey proverbs | 15,299 | 4,406 |
| Thailand folkspeech | 8,467 | 2,731 |
| Anglo folkspeech | 12,169 | 4,312 |
| **Total** | **147,513** | **38,620** |

The reduction is **73.8%**. Earlier content-only measurements omitted administrative
metadata; these are the final comparison values.

This establishes smaller inputs, not preserved extraction accuracy or an equal
reduction in total inference cost. Provider tokenizers differ; output, reasoning,
latency and fallback frequency also matter. Geometry visible to the model
changes, so this is an explicit experimental factor.

The audit retains one out-of-bounds corner-mark word on the Anglo PDF that the
existing benchmark extractor drops. The paired input comparison preserves the
frozen original 222 words, rather than replacing them with the audit's 223.

## Next experiment

1. Run the unchanged five-document evaluation with the saved line-ID inputs and
   constrained word-span outputs. Derive transcription/boxes from the source map.
   Compare quality with the existing strong-model results and measure input,
   reasoning, output and runtime separately.
2. Segment the large bundle and route exceptional handwriting/image pages.
3. Use a successful high-power model to generate evidence-linked labels on
   available documents. Mark teacher labels as generated, check source spans
   and unsupported fields, and spot-check a stratified sample.
4. Train a smaller student and measure the quality/cost tradeoff, including
   selective fallback. Teacher agreement and reviewed-reference accuracy should
   remain separate metrics.

This is a concrete route toward evidence-linked distillation and selective
vision/fallback for historical multilingual forms. The audit does not establish
a research novelty claim.

## Artifacts and checks

Private outputs are under finetuning/local/corpus-audit/:

- manifest.json and pages.json: provenance, page flags, IDs and token counts.
- prepared/: full source text and individual word boxes.
- line_inputs/ and benchmark_line_inputs/: smaller inference-input candidates.
- duplicates.json, near_duplicates.json, visual_reviews.json: evidence and reviews.
- inventory_consistency.json and line_input_fidelity.json: coverage/fidelity checks.
- benchmark_input_costs.json: frozen-benchmark measurements.
- review_queue.json and index.html: 30-document review queue plus 21 focused previews.

The queue selects ten documents per folder, prioritizes warnings and the bundle,
and keeps confirmed duplicate groups together. It is a stratified audit sample,
not a representative accuracy sample, new split or completed gold-label set.

Reproduce with the existing private source snapshot, saved tokenizer and visual
review decisions:

    .venv/bin/python -m finetuning.corpus_audit
    .venv/bin/python -m finetuning.benchmark_input_audit

Dependencies are in finetuning/requirements-audit.txt. All pages were checked
computationally; visual inspection covered the 21 targeted pages, not all 560.
All 25 targeted tests pass, including rotation, blank-page preservation, interleaved
word ordering, inventory selection and existing evaluation safeguards.
Local dependency checks pass.
