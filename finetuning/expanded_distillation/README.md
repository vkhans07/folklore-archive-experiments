# Expanded teacher distillation

The frozen expanded bundle includes all eligible sources from the accessible
PDF snapshot, excluding reserved review documents, benchmark overlaps, large
bundle components, duplicate PDFs and source-quality/context failures. It does
not represent all 496 database source paths. Earlier teacher outputs are reused.

The teacher wrapper reuses the existing request identity, source-span validation,
usage accounting and locking implementation. The expanded budget.json and
teacher.lock point to the original cumulative ledger/lock. The authorized additional allowance is USD 10 above the pre-expansion ledger
balance of USD 2.046904275, giving a cumulative cap of USD 12.046904275.
Historical costs and uncertain-call reservations remain accounted. Input tokens
are counted before calls. No retry of uncertain generations is automatic.

Run locally from the source checkout:

    .venv/bin/python -m finetuning.expanded_distillation.prepare
    .venv/bin/python -m finetuning.expanded_distillation.teacher --phase corpus
    .venv/bin/python -m finetuning.expanded_distillation.build_dataset

Generated-label validation uses about 20% of source/collector groups, with a
small allowance for whole groups. It measures teacher agreement. The existing
five development PDFs remain outside training, and independent review candidates
remain unscored. Teacher outputs that fail validation or overlap benchmark
collectors are quarantined. Unlabeled budget-limited candidates are retained in
the manifest with exclusion reasons.

The standalone student32.py stages beside protocol.py on Rask. It supports
Qwen3-32B only, one- or two-GPU NF4/BF16 QLoRA, rank 8, three epochs and the original
learning rate. GPU weights are balanced with a 20 GiB loading budget per GPU,
70% per-process memory limits, checkpointed activations and no CPU weight offload.
Training preserves full inputs and refuses sequences over 16,384 tokens. Use
--train-only, then a fresh --mode evaluate process to reload the adapter and
produce benchmark and generated-validation predictions. The output report records
input hashes and trainable parameter counts. All private data remain ignored.

The selected full-training path uses one GPU after a finite-loss/finite-gradient
preflight. The two-GPU pilot produced non-finite logits and is excluded. Prompt
logits are omitted from loss computation using the supported suffix-logit API;
masked causal loss and gradients were checked for equivalence. A finite-gradient
guard stops a run before an invalid optimizer update. Serialization-only recovery
of EDN-style teacher keyword keys preserves raw responses and validates all labels
and source IDs. A separate temperature-zero retry handles one 503 failure, with
its earlier reservation retained. Both attempts share the authorized ledger.

The completed teacher expansion accounts for USD 6.18423045 additional, including
one retained 503-attempt reservation, below the USD 10 additional allowance.
All 176 eligible sources have source-valid targets after four serialization
recoveries and one temperature-zero retry. Collector-overlap quarantine leaves
140 training and 35 generated-validation documents in 110 source/collector groups.
Exact Qwen32 token preflight excludes no examples; maximum training sequence is
10,581 tokens. The selected run is three epochs / rank 8 / learning rate 2e-4,
initialized independently from the pinned base, with no preflight adapter reuse.
