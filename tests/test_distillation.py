import json
import unittest
from finetuning.distillation.protocol import validate_spans
from finetuning.distillation.build_dataset import names


class DistillationTests(unittest.TestCase):
    def setUp(self):
        self.prepared={'pages':[{'page_num':0,'words':[{'text':'A','bbox':[.1,.1,.2,.2]},{'text':'B','bbox':[.2,.1,.3,.2]}]},{'page_num':1,'words':[{'text':'C','bbox':[.1,.1,.2,.2]}]}]}
    def test_transcription_and_boxes_are_source_derived(self):
        raw=json.dumps({'annotations':[{'label':'item','first_word_id':'p0w0','last_word_id':'p0w1'}]})
        _,converted=validate_spans(raw,self.prepared,['item'])
        self.assertEqual(converted['annotations'][0],{'label':'item','page_num':0,'text':'A B','bbox':[.1,.1,.3,.2]})
    def test_cross_page_and_duplicate_spans_rejected(self):
        for spans in [[{'label':'item','first_word_id':'p0w0','last_word_id':'p1w0'}],[{'label':'item','first_word_id':'p0w0','last_word_id':'p0w1'}]*2]:
            with self.assertRaises(ValueError):
                validate_spans(json.dumps({'annotations':spans}),self.prepared,['item'])
    def test_unknown_id_and_label_rejected(self):
        from jsonschema import ValidationError
        for row in [{'label':'other','first_word_id':'p0w0','last_word_id':'p0w1'},{'label':'item','first_word_id':'p0w0','last_word_id':'p0w9'}]:
            with self.assertRaises(ValidationError):
                validate_spans(json.dumps({'annotations':[row]}),self.prepared,['item'])
    def test_more_than_twenty_distinct_regions_are_allowed(self):
        # The real decoder once silently imposed its default 20-item array cap.
        from finetuning.distillation.protocol import span_schema
        prepared={'pages':[{'page_num':0,'words':[{'text':str(i),'bbox':[.1,.1,.2,.2]} for i in range(21)]}]}
        rows=[{'label':'item','first_word_id':f'p0w{i}','last_word_id':f'p0w{i}'} for i in range(21)]
        _,converted=validate_spans(json.dumps({'annotations':rows}),prepared,['item'])
        self.assertEqual(len(converted['annotations']),21)
        self.assertEqual(span_schema(prepared,['item'])['properties']['annotations']['maxItems'],256)
    def test_generic_collector_does_not_join_unrelated_self_reports(self):
        self.assertEqual(names({'annotations':[{'label':'collector_name','text':'Myself'},{'label':'collector_name','text':'Alice, Smith'}]}),{'alice smith'})


if __name__=='__main__':
    unittest.main()
