# Expanded teacher-to-Qwen32 distillation, December 8, 2026

The user authorized USD 10 additional teacher-model spending. The pre-expansion
ledger accounted for USD 2.046904275, including an earlier uncertain-call reserve.
The shared cumulative cap is USD 12.046904275. The completed expansion accounts
for USD 6.18423045 additional at the recorded model rates, including a retained
reserve for one 503 response. Approximately USD 3.82 of the additional allowance
remains. No further teacher calls are scheduled for this round.

The accessible corpus contains 214 actual PDFs. Source-quality, context, duplicate,
benchmark-component and reserved-review exclusions leave 176 eligible sources.
The 496 database source paths remain incompletely available; this experiment uses
the accessible source pool. Twelve independent-review candidates remain reserved.
The expansion reuses 24 earlier teacher outputs and sends 152 new source requests,
plus one temperature-zero retry after HTTP 503. The original failed request's cost
reservation remains. No reference labels are supplied to the teacher.

All 176 sources obtain source-valid teacher targets. Four EDN-style keyword-map
responses are recovered by converting only known serialization keys to JSON,
then validating every role and source ID. Original responses and invalid-run
records remain preserved. One source is quarantined for an extracted collector
name overlapping the development benchmark. The grouped dataset contains 140
training PDFs / 2,918 spans and 35 generated-validation PDFs / 695 spans in 110
source/collector groups. Grouping uses content components and normalized extracted
collector names. Alias/incomplete-name risks remain. Validation measures agreement
with generated labels. Exact Qwen32 token preflight excludes zero examples and
reports a maximum full training sequence of 10,581 tokens.

The student starts from the pinned Qwen3-32B base at revision
9216db5781bf21249d130ec9da846c4624c16137. The recipe is NF4/BF16 QLoRA, rank 8,
67,108,864 trainable parameters, three epochs, microbatch one, accumulation four,
learning rate 2e-4, warmup two updates, paged AdamW 8-bit and seed 42. Training
runs on one L40S, with a 70% process memory allowance. Fine roles are retained
internally; analysis roles are merged downstream for the primary score.

Memory and numerical preflights were required. The full prompt-logit loss exhausted
memory. An answer-suffix loss computes the same masked causal objective while
avoiding prompt vocabulary logits. Its loss and gradients passed a synthetic
numerical equivalence check on Rask. A two-GPU layer-partitioned path produced
non-finite logits. The single-GPU path passed a one-step finite-loss/gradient check.
The first full attempt then hit allocator fragmentation on its second update.
That attempt is retained separately. The retry uses expandable CUDA segments and
cache release between microbatches, and saves epoch checkpoints for recovery.
Finite-loss and finite-gradient checks stop invalid updates. No preflight adapter
is reused for the full experiment.

Training is in progress at this checkpoint. A dependent fresh process will reload
the adapter on the other GPU, verify probe logits, and generate predictions for
the five existing development PDFs plus the 35 generated-validation documents.
The primary comparison is against historical Qwen32's 80.18% merged-role F1,
72.19% equal-document F1 and 69.23% annotated name/address recall. Those development
sources have been examined repeatedly. Independent evaluation remains necessary.

Private artifacts are under finetuning/local/distillation-expanded-v1/. Code is
under finetuning/expanded_distillation/. The exact source dataset, model revision,
request identities, teacher usage ledger, normalization provenance and runner
snapshots are retained. All 62 existing tests pass, new Python files compile,
and whitespace checks pass. Check this report's eventual result section before
claiming a training or performance outcome.

## Mid-run dataset audit

A fresh audit finds zero exact PDF-hash, content-component or normalized extracted
collector overlap between training and generated validation. Reserved-review PDF
and component overlap is also zero. These checks retain the earlier limitation
that aliases or missed collector names can escape exact-name grouping.

Training contains 95 Taiwan miscellaneous, 35 Syria and 10 Ukraine poetry PDFs.
Validation contains 29 Taiwan, five Syria and one Ukraine PDF. This source-folder
imbalance requires per-folder reporting alongside the aggregate validation score.
The single Ukraine validation document gives especially weak evidence for that
source family. All twenty roles occur in training. Folklore-language has only nine
training regions / twelve word-role assignments and zero validation examples.
Generated validation cannot measure that role's generalization. Translation has
220 training spans, providing substantially more supervision for an important
baseline weakness. This distribution is frozen for the current experiment.

The first epoch checkpoint was verified on Rask with a 257 MiB adapter plus
optimizer, scheduler, RNG and Trainer state. Training continued through update
56/105 with finite loss and gradients. The dataset audit is saved privately as
dataset_audit.json. These are data/recovery findings, with model-quality evaluation
still pending.

## December 9 reload verification

Training finished 105 updates in 2 h 12 min 54 s. On a fresh process, the default forward differed from the saved last-token probe by up to 0.1875 logits. Repeating the forward under BF16 autocast reproduced the entire saved probe vector exactly (maximum absolute difference 0). The original tolerance was retained. Evaluation on the five development PDFs and 35 teacher-labeled validation PDFs resumed. This probe checks reproducibility on one input. It does not establish task accuracy.

## Completed evaluation, December 9

BF16 autocast during generation allowed evaluation to complete under the original memory limit. The reloaded adapter produced valid spans on all five development PDFs. Pooled merged-role F1 reached 95.41% (95.87% precision, 94.95% recall), versus 80.18% for the historical base and 97.12% for the teacher. Document-macro F1 reached 89.27%. Individual scores were Vietnam 98.66%, Taiwan 97.24%, Turkey 91.98%, Thailand 63.61%, and Anglo 94.88%. The historical base used mixed answer limits, so the comparison does not isolate training under identical decoding budgets.

Name/address recall was 54/65 (83.08%) with 65.85% precision. On 35 separate teacher-labeled validation PDFs, 34 outputs were valid and pooled agreement F1 was 84.04%, counting the invalid output as empty. The 12 independent-review PDFs remain unscored. Generation took 484.88 seconds over ten benchmark pages, equivalent to $13.47 per thousand pages assuming $1 per GPU-hour, excluding training, loading, idle capacity and review.
