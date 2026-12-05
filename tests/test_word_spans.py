import unittest
from finetuning.local_models.prepare_ablations import convert_spans


class WordSpanTests(unittest.TestCase):
    def setUp(self):
        self.prepared = {'pages': [
            {'page_num': 0, 'words': [
                {'text': 'OCR,', 'bbox': [0.1, 0.2, 0.3, 0.4]},
                {'text': 'unchanged', 'bbox': [0.3, 0.15, 0.6, 0.35]}]},
            {'page_num': 1, 'words': [{'text': 'next', 'bbox': [0.1, 0.1, 0.2, 0.2]}]}]}

    def convert(self, first, last):
        return convert_spans({'annotations': [{'label': 'folklore_item', 'first_word_id': first, 'last_word_id': last}]}, self.prepared)

    def test_source_text_and_union_box(self):
        self.assertEqual(self.convert('p0w0', 'p0w1'), {'annotations': [
            {'label': 'folklore_item', 'page_num': 0, 'text': 'OCR, unchanged', 'bbox': [0.1, 0.15, 0.6, 0.4]}]})

    def test_reject_cross_page_and_reversed_ranges(self):
        for first, last in [('p0w0', 'p1w0'), ('p0w1', 'p0w0')]:
            with self.assertRaises(ValueError):
                self.convert(first, last)

    def test_unknown_word_is_error(self):
        with self.assertRaises(KeyError):
            self.convert('p0w0', 'p0w99')


if __name__ == '__main__':
    unittest.main()
