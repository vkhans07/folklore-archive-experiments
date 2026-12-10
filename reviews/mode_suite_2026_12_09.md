# Six-document folklore challenge suite

The source-selected pilot uses cached PDFs from the 214-document storage inventory. All six had been excluded from distillation for exceeding the training input budget. The frozen source hashes and source components are disjoint from the training and generated-validation pool, and the independent-review reservation is preserved.

The predicted easier group contains one Syrian folktale and two Syrian jokes. The predicted harder group contains a Taiwanese prank, a Taiwanese tongue twister and a counting rhyme from the Ukrainian collection. Assignment used source content before either model's outputs were available. The hypothesis is that a bounded narrative is easier to distinguish from commentary than a description of a performed practice. Country, language and genre vary together in this small set; scores cannot establish a genre effect in isolation. Collector aliases and undetected duplication remain possible.

The teacher independently annotates each source with the same compact-ID prompt. The frozen Qwen3-32B adapter runs on the full PDFs, with the original validation and inference limits. Compare word-role assignments after merging the analysis roles. Count structurally invalid student outputs as empty. Preserve failures. Report per-document scores alongside pooled mode scores because a single long passage can dominate a three-document group. Teacher agreement measures reproduction of a labeling policy, with human adjudication needed to establish who is right on disputed roles.

The frozen private suite and score output live under finetuning/local/mode-suite-v1/. Its builder and scorer are in finetuning/expanded_distillation/mode_suite.py.

## Frozen student results

| Predicted group | PDF | Merged word-role F1 |
|---|---|---:|
| Easier | Enchanted Dog folktale | 79.83% |
| Easier | Homsi joke | 99.84% |
| Easier | Jihah joke | 99.14% |
| Harder | Prank | 0.00% |
| Harder | Tongue twister | 100.00% |
| Harder | Counting rhyme | 86.21% |

Pooled scores were 92.95% for the predicted-easier group and 72.85% for the predicted-harder group. One backwards informant-region span on the prank PDF (word 253 to 252) invalidated the entire document. The two remaining harder cases together reached 92.93% pooled F1. Keep the zero in the primary score. The sensitivity comparison helps identify how much of the observed difference comes from output validity. The six teacher calls cost an estimated $0.3431 and all six references passed structural validation.
