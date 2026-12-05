import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from finetuning.local_models.prepare_requests import main
from finetuning.local_models.evaluate_outputs import aggregate
from finetuning.local_models.degeneration import repetitive_tail, repeated_annotation_objects, invalid_object_prefix
from folklore_eval.common import OUTPUT, file_sha, sha, manifest, write_json


class LocalModelBenchmarkTests(unittest.TestCase):
    def test_prefix_guard_rejects_only_impossible_object_starts(self):
        for text in ["", " \n\t", "\n{", '{"annotations":']:
            self.assertFalse(invalid_object_prefix(text))
        for text in ["Based on", "```json", "[]", "Here is"]:
            self.assertTrue(invalid_object_prefix(text))
    def test_repetition_guard_requires_a_long_exact_periodic_suffix(self):
        self.assertFalse(repetitive_tail(list(range(512))))
        self.assertFalse(repetitive_tail([1, 2, 3] * 20))
        self.assertTrue(repetitive_tail([8, 9, 10] * 171))

    def test_repeated_annotation_guard_requires_three_identical_objects(self):
        row = {"page_num": 0, "label": "folklore_item", "text": "Example", "bbox": [0, 0, 1, 1]}
        self.assertFalse(repeated_annotation_objects(json.dumps({"annotations": [row, row]})))
        self.assertTrue(repeated_annotation_objects(json.dumps({"annotations": [row, row, row]})))

    def test_inference_bundle_preserves_all_input_values_without_references(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / "requests.json"
            prepared_root=Path(directory)/"prepared"
            for doc in manifest():
                write_json(prepared_root/"inputs"/(Path(doc["doc_id"]).stem+".json"), {"doc_id":doc["doc_id"],"source_pdf":doc["pdf"],"pdf_sha256":"synthetic-pdf-hash","pages":[{"page_num":0,"words":[{"text":"Synthetic tale","bbox":[.1,.1,.3,.2]}]}]})
            with patch("finetuning.local_models.prepare_requests.OUTPUT",prepared_root), patch("finetuning.local_models.prepare_requests.file_sha",side_effect=lambda path: "synthetic-pdf-hash" if Path(path).suffix==".pdf" else file_sha(path)), patch("sys.argv", ["prepare", "--out", str(out)]), contextlib.redirect_stdout(io.StringIO()):
                main()
            bundle = json.loads(out.read_text())
            self.assertFalse(bundle["reference_annotations_included"])
            self.assertEqual(10, len(bundle["tasks"]))
            for task in bundle["tasks"]:
                source = prepared_root / "inputs" / (Path(task["doc_id"]).stem + ".json")
                original = json.loads(source.read_text())
                self.assertEqual(original, json.loads(task["user"]))
                self.assertNotIn("annotations", json.loads(task["user"]))
                self.assertEqual(file_sha(source), task["original_input_sha256"])
                self.assertEqual(sha(task["system"]), task["system_prompt_sha256"])
                self.assertEqual(sha(task["user"]), task["input_sha256"])

    def test_region_summary_micro_aggregates_instead_of_averaging_documents(self):
        common = {"model_alias": "test", "requested_model": "test/model", "target": "regions",
                  "request_completed": True, "schema_compliant": True, "json_parsed": True, "source": "test"}
        rows = [{**common, "word_label_tp": 1, "word_label_fp": 0, "word_label_fn": 0},
                {**common, "word_label_tp": 0, "word_label_fp": 0, "word_label_fn": 9}]
        summary = aggregate(rows)[0]
        self.assertAlmostEqual(2 / 11, summary["word_label_f1"])
        self.assertEqual(2, summary["completed"])


if __name__ == "__main__":
    unittest.main()
