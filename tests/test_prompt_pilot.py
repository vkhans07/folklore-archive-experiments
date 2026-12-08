import copy
import unittest
from finetuning.prompt_pilot.prepare import project,choose_pair

class PromptPilotTests(unittest.TestCase):
    def test_merge_preserves_other_roles_and_deduplicates_identical_analysis(self):
        target={'annotations':[{'label':l,'first_word_id':'p0w0','last_word_id':'p0w1'} for l in ['informant_explanation','collector_annotation','folklore_translation']]}
        original=copy.deepcopy(target);out=project(target)
        self.assertEqual([x['label'] for x in out['annotations']],['analysis','folklore_translation'])
        self.assertEqual(target,original)
    def test_hybrid_replaces_only_the_selected_specialist_roles(self):
        from finetuning.prompt_pilot.hybrid import combine
        def row(label,word):return {'label':label,'first_word_id':word,'last_word_id':word}
        primary=[row('folklore_item','p0w0'),row('collector_name','p0w1')]
        specialist=[row('folklore_item','p0w2'),row('informant_name','p0w3')]
        original=copy.deepcopy(primary)
        result=combine(primary,specialist,{'collector_name','informant_name'})
        self.assertEqual(result['annotations'],[primary[0],specialist[1]])
        self.assertEqual(primary,original)
    def test_selection_respects_token_budget_and_source_diversity(self):
        items=[]
        for did,folder,label,cost in [('a','one','folklore_translation',4),('b','one','analysis',2),('c','two','collector_name',3),('d','three','informant_region',100)]:
            items.append({'document':{'doc_id':did,'folder':folder},'target':{'annotations':[{'label':label,'first_word_id':'p0w0','last_word_id':'p0w0'}]},'cost':cost})
        selected=choose_pair(items,lambda x:x['cost'],cap=7)
        self.assertEqual(len({x['document']['folder'] for x in selected}),2)
        self.assertLessEqual(sum(x['cost'] for x in selected),7)
        self.assertNotIn('d',[x['document']['doc_id'] for x in selected])
if __name__=='__main__':unittest.main()
