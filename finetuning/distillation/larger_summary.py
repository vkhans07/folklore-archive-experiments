"""Keep the fixed-budget comparison distinct from post-hoc budget sensitivity."""
import json
from .prepare import OUT,save
from .score import aggregate

def main():
 scores=json.loads((OUT/'student_benchmark_scores.json').read_text())
 result={'fixed_budget':{},'expanded_answer_budget_sensitivity':{},'note':'Five development documents, not held-out test. Sensitivity replaces only the previously truncated longest document; four completed control outputs are reused. No partial-output repairs.'}
 for model in ['base','qwen3_14b','qwen3_32b']:
  if model not in scores:continue
  result['fixed_budget'][model]=scores[model]['summary']
  extra=model+'_8k'
  if extra not in scores:continue
  replacement={r['doc_id']:r for r in scores[extra]['per_document']}
  combined=[replacement.get(r['doc_id'],r) for r in scores[model]['per_document']]
  result['expanded_answer_budget_sensitivity'][model]={'summary':aggregate(combined),'replaced_documents':list(replacement),'per_document':combined,'answer_token_cap':8192}
 save(OUT/'larger_qwen_summary.json',result)
 print(json.dumps(result,indent=2))
if __name__=='__main__':main()
