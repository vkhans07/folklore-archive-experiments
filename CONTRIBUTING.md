# Working on this research repository

Start with the [setup guide](docs/setup.md), run the synthetic tests, and read the
relevant component README. Keep changes scoped to a clear experiment or behavior.

- Keep source data, credentials, model payloads and checkpoints in ignored private
  paths. Review git diff --cached and git status before every push; ignore rules
  do not untrack previously committed files or erase history.
- Use synthetic examples in tests. Mock network adapters; ordinary tests must
  not trigger paid inference, model downloads, S3 access or GPU allocation.
- Preserve prompts, schemas, labels and locks used by published runs. Record
  new experiment identities rather than silently updating old ones.
- Record task, input source, split/grouping, references, model revision,
  quantization, reasoning, decoding, context/output/runtime budgets, hardware,
  library versions, hashes, failure handling and checkpoint verification.
- Separate completion/schema validity from semantic accuracy, silver agreement
  from gold accuracy, and development diagnostics from held-out evaluation.
- Retain unsuccessful runs and selection rules. Do not pick retries by their
  better reference score or silently repair malformed outputs.
- Publish aggregate summaries and methods. Source-linked review pages and
  person-level examples stay private. Reference corrections require provenance
  and an explicit new comparison identity.

Before a change is ready:

```bash
python -m unittest discover -s tests -v
python -m compileall -q folklore_eval finetuning tests
git diff --check
git diff --cached --stat
```

The repository currently has no project-wide license grant. Source-document and
publisher-model rights are independent of this code. Discuss licensing with
the owner before redistributing or adding a blanket license.
