import tempfile
import unittest
from pathlib import Path
import fitz
from finetuning.corpus_audit import box_valid, exact_groups, extract, line_input


class CorpusAuditTests(unittest.TestCase):
    def test_interleaved_pdf_lines_keep_original_word_order(self):
        words = [{'id':f'p0w{i}', 'text':str(i), 'block':block, 'line':0,
                  'bbox':[0.1,0.1,0.2,0.2]} for i,block in enumerate([0,1,0])]
        compact = line_input([{'page_num':0,'words':words}])
        lines = compact['pages'][0]['lines']
        self.assertEqual([w[0] for line in lines for w in line['words']],['p0w0','p0w1','p0w2'])
        self.assertEqual(len({line['id'] for line in lines}),3)

    def test_rotated_words_are_preserved_in_displayed_coordinates(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'rotated.pdf'
            doc = fitz.open()
            page = doc.new_page(width=300,height=200)
            page.insert_text((30,40),'Collector Alice')
            page.insert_text((30,90),'Source wording unchanged')
            page.set_rotation(90)
            doc.save(path)
            doc.close()
            record, prepared, pages = extract(path,'corpus','rotated.pdf')
            words = prepared['pages'][0]['words']
            self.assertEqual([w['text'] for w in words],['Collector','Alice','Source','wording','unchanged'])
            self.assertTrue(all(box_valid(w['bbox']) for w in words))
            self.assertEqual(pages[0]['invalid_word_boxes'],0)
            compact = line_input(prepared['pages'])
            selected = [w for line in compact['pages'][0]['lines'] for w in line['words']]
            self.assertEqual(selected,[[w['id'],w['text']] for w in words])
            self.assertEqual(record['pages'],1)

    def test_no_text_page_is_flagged_without_being_dropped(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'blank.pdf'
            doc=fitz.open();doc.new_page();doc.save(path);doc.close()
            record,prepared,pages=extract(path,'corpus','blank.pdf')
            self.assertEqual(record['pages'],1)
            self.assertEqual(len(prepared['pages']),1)
            self.assertIn('no_text_layer',pages[0]['flags'])
            self.assertIn('possibly_blank_visual_review',pages[0]['flags'])

    def test_missing_hashes_do_not_form_duplicate_group(self):
        groups=exact_groups([{'hash':None},{'hash':None},{'hash':'a'},{'hash':'a'}],'hash')
        self.assertEqual(len(groups),1)
        self.assertEqual(len(groups[0]),2)


if __name__=='__main__':
    unittest.main()
