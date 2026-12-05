> Current end-to-end guides: [data and provenance](../docs/data.md), [GPU/training](../docs/training.md), and [results](../docs/experiments.md). Historical access/planning sections below are retained; use the dated updates for current status.

# Archive fine-tuning preparation

This workflow audits the 498-record export, normalizes labels using the live
archive thesaurus, creates a reproducible candidate split, and runs a local genre
baseline. The existing zero-shot prompts, schema, PDFs and evaluation logic are
unchanged. Narrow classification and region-student pilots have now been trained; full-record SFT remains withheld.

All source text, database records, split membership, predictions and generated
artifacts go under Git-ignored `finetuning/local/`. Do not commit that directory:
the records contain informant and collector information.

## Training update (December 4, 2026)

The corrected Qwen3-8B classification QLoRA pilot has completed one epoch and
validation, with its saved adapter independently reloaded and verified. Fine-genre
accuracy rises from 34% to 62%, language from 26% to 46%, and coarse genre from
48% to 86%; fine-genre macro F1 declines from 41.4% to 35.8%. This uses cleaned
text and predicts only three labels. No test evaluation was performed.
A second class-balanced sampling run has also completed: accuracy is 58% / 48% /
92% for fine genre / language / coarse genre, with macro F1 41.9% / 60.0% / 69.8%.
See [experiment results](../reviews/qlora_classification_2026_12_04.md).

All 214 available item PDFs have now downloaded. Content matching on 212 text
layers found no strong renamed-source matches; two image-only PDFs were also
rendered and inspected. Exact Mongo source coverage remains 11/496 paths.

## Access update (December 1, 2026)

The user-supplied local profile `folklore` works with bucket `folklorearchive`
at `https://s3-ewh.ist.berkeley.edu:443`, signing region `us-west-1`.
Credentials remain in the local AWS credential store; no keys were copied into
source code or to Rask. The default AWS endpoint is not this archive service.

A complete current-key listing contains 3,671 objects (53,013,294 bytes).
Only 11 of the export's 496 distinct source paths exist exactly; all 11 were
downloaded and validated (17 pages, 8 train / 3 validation records). The other
485 paths remain missing. Six matching root `.pdf` objects contain XML scan
batch manifests, not PDF pages, despite their application/pdf content type.
The missing Taiwan folkspeech prefix also returned no version history.

The recovered header-check PDF confirms the omitted-header hypothesis, and
literal support improves across the 11 recovered records. Source text/boxes
have been rebuilt with the original frozen split. Full-record SFT is still
withheld; a separate bounded classification pilot uses cleaned text consistently
and omits header fields entirely. See [classification experiment](classification/README.md).
Private inventory, coverage, hashes and scan manifests are under `local/`.
The findings below describe the earlier November 27 state.

## Current findings (November 27, 2026)

- Browser access to `Archive-testing / Folklore / Archive` works and shows 498
  records. The Atlas integration remains blocked by the organization's MCP
  restriction. No database records or access settings were changed.
- `thesaurus.json` contains all 73 entries recovered by a read-only aggregation
  of `Folklore.Thesaurus`. `label_overrides.json` resolves the superstition merge
  and the conflicting Taiwanese mapping described in the handoff. The resulting
  archive labels have 53 genres and 19 languages; 25 genres have only 1–2 records.
- There are **496 source PDF paths for 498 records**. The Taiwan folkspeech files
  `00001_05_Taiwan_folkspeech_1of2/8.pdf` and `/158.pdf` each have two records.
  Their different item/genre targets require source inspection and a decision
  about whether the extraction unit is a document or an item. These records are
  preserved, not silently deduplicated.
- Three collector components span geographies (18 records). They remain in
  training. Collector names are Unicode/whitespace/punctuation normalized for
  grouping; shared PDF paths and identical normalized cleaned texts also join
  groups. There are 302 connected components in this export.
- The original handoff dataset ZIP and its split membership were not available
  locally. The generated **398 train / 50 validation / 50 test split is a new
  candidate**, not a reconstruction of that split. Validation and test each have
  Taiwan 34, Thailand 6, Ukraine 6, Uganda 3 and Turkey 1. Tanzania remains in
  training. Once created, the split is reused and the export hash is checked.
- The collected year is literally absent from 451 inputs, agreeing with the
  handoff. Literal evidence checks are diagnostics only: they miss paraphrases,
  inferred nationalities, age-to-bucket transformations and date reformats.
- The original `config/archive.schema.json` has no genre/language properties and
  uses the age spelling `45-4`, while 66 database records use `45-54`. The
  **separate generated fine-tuning schema** includes genre/language and the
  database's `45-54` spelling. All 498 candidate targets validate against it.
- PDF access is still blocked: the configured Reclaim backend download route
  returned HTTP 502, the legacy AWS S3 object URL returned HTTP 403, and no local
  AWS/Wasabi credential profile exists. The header hypothesis is **not yet
  confirmed on the source PDF**. No PDFs have been recovered.
- SSH access to `vkhans@rask.ischool.berkeley.edu` was subsequently confirmed.
  The server has two NVIDIA L40S GPUs, each reporting 46,068 MiB total memory
  and 0 MiB used at inspection. The shared `/e1/data/folklore` directory contains
  ETK diary/index/informant and handwriting data; the bounded directory search
  did not find the Berkeley archive folder names or the header-check PDF.
  The login has no AWS credential profiles/config or relevant storage
  environment variables. Its system Python has boto3, but lacks the training
  libraries. An isolated, verified CUDA/QLoRA environment has now been built at
  `~/folklore-training/.venv`; see [setup and verification](rask/README.md).
  System packages and drivers were unchanged.

## Run the audit and baseline

From the repository root, using the existing virtual environment:

```bash
.venv/bin/python -m pip install -r finetuning/requirements.txt
.venv/bin/python -m finetuning.pipeline build \
  --export /Users/vkhans/Downloads/folklore_archive_498.jsonl
.venv/bin/python -m finetuning.pipeline baseline
```

The build writes `finetuning/local/prepared/data_report.md`, machine-readable
counts and support flags, `target.schema.json`, `split_manifest.json`, and
`records/{train,validation,test}.jsonl`. Records retain their Mongo IDs as local
identifiers because a PDF path is not a unique record identifier.

`review_queue.jsonl` contains a 16-record source-review template covering all
12 folders plus the shared-PDF and header-check cases available outside test.
It includes current labels, evidence flags and questions for a reviewer. No
test records enter this queue. Source verification is still pending.

The baseline reads **only train and validation**, fits word TF-IDF (unigrams and
bigrams) and logistic regression, and saves predictions and full per-class
metrics. It does not fit a vectorizer on validation or read the test records.
The initial results on cleaned text are:

| Target | Validation accuracy | Macro F1 over validation labels | Majority accuracy |
|---|---:|---:|---:|
| Normalized fine genre | 30% | 2.43% | 30% |
| Coarse folder genre | 72% | 36.46% | 30% |

There are two fine-genre validation classes absent from training: Christmas
Rhyme and Cultural Naming Tradition (one example each). These scores measure
agreement with unverified database labels on this candidate split. They are not
held-out test scores, source-verified extraction quality, or comparable to the
five-PDF region-label F1. Folder genre is a separate coarse label, not an
approved semantic mapping of every fine genre.

## Retrieve source PDFs when access is available

The legacy backend uses bucket `folklorearchive` and keys from `filename`.
Email confirms migration to Wasabi but does not establish its current bucket,
region or endpoint. Confirm those values before downloading. Use an existing
read-only S3 credential profile; do not put credentials into source files or
command-line arguments. The downloader uses boto3's standard credential chain.

First retrieve the single header-check document:

```bash
.venv/bin/python -m finetuning.download_pdfs \
  --export /Users/vkhans/Downloads/folklore_archive_498.jsonl \
  --bucket CONFIRMED_BUCKET --endpoint-url https://CONFIRMED_ENDPOINT \
  --region CONFIRMED_REGION --profile EXISTING_PROFILE \
  --filename 00003_104_USSR_Ukraine_poetry_rhymes/9.pdf
```

The default limit is one object. `--dry-run` needs no credentials or network and
shows the exact planned keys. After checking the first document, omit
`--filename` and set `--limit 496` to retrieve all distinct PDF paths. The tool
only calls S3 `get_object`, validates PDF parsing, caches downloads and records
SHA-256 hashes. The online download path has not been exercised against an
authenticated archive bucket.

```bash
.venv/bin/python -m finetuning.pipeline build \
  --export /Users/vkhans/Downloads/folklore_archive_498.jsonl \
  --pdf-root finetuning/local/pdfs
```

This retains every page's text layer and word boxes, including headers. Word
boxes use unrotated page points; metadata includes rotation and unrotated page
dimensions. Pages with no text layer fail visibly instead of silently using
cleaned text. It does not perform new OCR.

Candidate SFT is withheld if any PDFs are missing or any PDF paths have multiple
record targets. Even after those issues are resolved, emitted examples remain
**candidates** until label provenance and source fidelity are reviewed. The build
never changes unsupported header fields to null and never emits SFT from cleaned
text alone. Reusing an output directory containing candidate SFT is refused to
avoid silently leaving stale training artifacts.

## Evidence and remaining decisions

- [Backend PDF retrieval](https://github.com/db-frog/py-archive/blob/main/app/routes.py)
  calls `get_object(Bucket="folklorearchive", Key=filename)`.
- [Backend initialization](https://github.com/db-frog/py-archive/blob/main/app/main.py)
  uses the existing boto3 credential chain without an explicit Wasabi endpoint.
- [Frontend production API setting](https://github.com/db-frog/py-frontend/blob/main/.env.production)
  identifies `https://env-7928981.us.reclaim.cloud/api`.
- [September archive email](https://mail.google.com/mail/u/?authuser=vkhans%40berkeley.edu#all/1a06eff1fc77fe17)
  confirms the Wasabi migration and the Mongo metadata/PDF separation.
- [Tim's October 31 reply](https://mail.google.com/mail/u/?authuser=vkhans%40berkeley.edu#all/1a19489f578acd45)
  prioritizes region/type/item, proposes collapsing analysis, and retains
  informant/collector extraction for PII filtering. This is project context,
  not an approved replacement output contract; the candidate contract retains
  the handoff fields until that decision is made.

Before full-JSON fine-tuning: recover PDFs, inspect the header-check sample,
adjudicate the two shared-PDF cases, determine whether database labels were
human-authored or model-generated, and review unsupported interpretation and
geolocation labels. The CUDA/QLoRA environment on Rask is verified; next choose
the base model, train on the frozen training split, select settings on validation, and score
the test split once. Keep the five development benchmark PDFs separate; having
already been used for prompt development, they are an external diagnostic set,
not a new untouched test set.

## Validation

```bash
.venv/bin/python -m unittest discover -s tests -p 'test_finetuning.py' -v
```

Nine tests cover source/collector/text leakage, record IDs for shared PDFs,
benchmark exclusions, path traversal, infeasible group quotas, normalization,
schema separation and full-header preservation with rotated PDF geometry.
All pass. The entire repository suite has six pre-existing failing test cases;
the same cases fail on a clean HEAD checkout (the archive mock failure manifests
as a missing API key there). They concern provider mocks, duplicate region
prediction scoring, report aliases and old settings expectations. They were not
changed as part of this preparation work. `pip check` passes.

## PDF affordability audit

The available PDF snapshot now has a source/layout/token audit and browsable
review queue. See [audit findings](../reviews/corpus_audit_2026_12_04.md).
Run the corpus_audit and benchmark_input_audit modules in the project environment.
Dependencies are in requirements-audit.txt; outputs remain under ignored
local/corpus-audit/. Source files and frozen benchmark inputs are preserved.
