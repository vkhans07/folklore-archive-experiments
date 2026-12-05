import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from finetuning.download_pdfs import main


class InventorySelectionTests(unittest.TestCase):
    def run_selection(self, inventory, rows, limit):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'inventory.json'
            path.write_text(json.dumps(inventory))
            argv = ['download_pdfs', '--export', '/unused/export.jsonl', '--bucket', 'archive',
                    '--endpoint-url', 'https://example.invalid', '--region', 'test-region',
                    '--inventory', str(path), '--limit', str(limit), '--dry-run']
            output = io.StringIO()
            with patch('sys.argv', argv), patch('finetuning.download_pdfs.load_records', return_value=rows), contextlib.redirect_stdout(output):
                main()
            return json.loads(output.getvalue())['keys']

    def test_filter_before_limit_and_preserve_exact_keys(self):
        keys = self.run_selection([{'key': 'folder/b.pdf'}],
            [{'filename': 'folder/a.pdf'}, {'filename': 'folder/b.pdf'}], 1)
        self.assertEqual(keys, ['folder/b.pdf'])

    def test_no_implicit_case_or_basename_alias(self):
        keys = self.run_selection([{'key': 'Other/File.pdf'}, {'key': 'file.pdf'}],
            [{'filename': 'folder/file.pdf'}], 10)
        self.assertEqual(keys, [])


if __name__ == '__main__':
    unittest.main()
