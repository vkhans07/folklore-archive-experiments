import unittest
from finetuning.distillation.audit_32b import direct_memberships,mapped,metrics,decomposition
from folklore_eval.evaluate import _word_label_memberships

class ContentAuditTests(unittest.TestCase):
    def test_fragmentation_does_not_change_content_score(self):
        whole=[{'label':'folklore_item','first_word_id':'p0w0','last_word_id':'p0w3'}]
        fragments=[{'label':'folklore_item','first_word_id':f'p0w{i}','last_word_id':f'p0w{i}'} for i in range(4)]
        self.assertEqual(metrics(direct_memberships(whole),direct_memberships(fragments))['f1'],1)
    def test_analysis_merge_does_not_credit_item_confusion(self):
        ref={(0,0,'informant_explanation'),(0,1,'collector_annotation')}
        pred={(0,0,'collector_annotation'),(0,1,'folklore_item')}
        self.assertEqual(metrics(mapped(ref,True),mapped(pred,True))['tp'],1)
    def test_error_partition_keeps_omission_and_role_confusion_distinct(self):
        ref={(0,0,'a'),(0,1,'a')};pred={(0,0,'b'),(0,2,'a')}
        d=decomposition(ref,pred)
        self.assertEqual(list(d.values()),[1,1,1,1])
        self.assertEqual(sum(list(d.values())[:2]),metrics(ref,pred)['fn'])
        self.assertEqual(sum(list(d.values())[2:]),metrics(ref,pred)['fp'])
    def test_union_box_can_include_a_word_not_selected_by_span(self):
        pages=[{'page_num':0,'words':[{'bbox':[.1,.1,.2,.2]},{'bbox':[.8,.4,.9,.5]},{'bbox':[.4,.2,.5,.3]}]}]
        span=[{'label':'item','first_word_id':'p0w0','last_word_id':'p0w1'}]
        projected=_word_label_memberships([{'page_num':0,'label':'item','bbox':[.1,.1,.9,.5]}],pages)
        self.assertEqual(len(direct_memberships(span)),2)
        self.assertEqual(len(projected-direct_memberships(span)),1)

if __name__=='__main__':unittest.main()
