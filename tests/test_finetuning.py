import json
import random
import tempfile
import unittest
from pathlib import Path

import fitz

from finetuning.pipeline import (
    extraction_schema, label_maps, load_records, make_groups,
    pdf_input, subset, support, validate_split,
)


def record(identifier, collector, filename=None, text=None, geography="Taiwan"):
    return {"_id": {"$oid": identifier}, "filename": filename or identifier + ".pdf",
            "collector": {"name": collector}, "cleaned_full_text": text or "unique content " + identifier,
            "archive_index": {"geography": geography}}


class FineTuningBoundaryTests(unittest.TestCase):
    def test_shared_pdf_and_collector_form_transitive_component(self):
        rows = [record("1", "A", "same.pdf"), record("2", "B", "same.pdf"), record("3", "B")]
        self.assertEqual([3], [len(g) for g in make_groups(rows)])
        with self.assertRaisesRegex(ValueError, "leaks"):
            validate_split(rows, {"1": "train", "2": "train", "3": "test"})

    def test_matching_text_cannot_cross_split_even_with_different_collectors(self):
        rows = [record("1", "A", text="Hello, world!"), record("2", "B", text="hello WORLD")]
        with self.assertRaisesRegex(ValueError, "leaks"):
            validate_split(rows, {"1": "train", "2": "validation"})

    def test_shared_source_keeps_distinct_record_ids(self):
        rows = [record("1", "A", "same.pdf"), record("2", "A", "same.pdf")]
        validate_split(rows, {"1": "train", "2": "train"})
        with tempfile.TemporaryDirectory() as directory:
            export = Path(directory) / "rows.jsonl"
            export.write_text("\n".join(json.dumps(r) for r in rows))
            self.assertEqual(2, len(load_records(export)))

    def test_benchmark_folder_and_path_traversal_rejected(self):
        for filename in ["../escape.pdf", "/outside.pdf", "00001_09_Taiwan_holiday_lore/93.pdf"]:
            with self.subTest(filename=filename), tempfile.TemporaryDirectory() as directory:
                export = Path(directory) / "rows.jsonl"
                export.write_text(json.dumps(record("1", "A", filename)))
                with self.assertRaises(ValueError):
                    load_records(export)

    def test_subset_never_fractures_group_to_meet_quota(self):
        groups = [[record("1", "A"), record("2", "A")]]
        with self.assertRaisesRegex(ValueError, "quota"):
            subset(groups, 1, random.Random(0))

    def test_thesaurus_conflict_has_explicit_override(self):
        maps, conflicts = label_maps()
        self.assertEqual("Taiwanese", maps["language_of_origin"]["Taiwanese"])
        self.assertEqual("Superstition", maps["genre"]["superstition"])
        self.assertEqual("Superstition", maps["genre"]["Superstition/Custom"])
        self.assertTrue(any(c["source"] == "Taiwanese" for c in conflicts))

    def test_candidate_schema_preserves_zero_shot_contract(self):
        original = Path(__file__).resolve().parents[1] / "config/archive.schema.json"
        before = original.read_bytes()
        schema = extraction_schema()
        self.assertEqual(before, original.read_bytes())
        self.assertIn("genre", schema["properties"]["folklore"]["properties"])
        self.assertIn("45-54", schema["properties"]["contributor"]["properties"]["age_bucket"]["enum"])
        self.assertNotIn("medium", schema["properties"]["folklore"]["properties"])

    def test_pdf_keeps_header_and_rotated_word_geometry(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "source.pdf"
            with fitz.open() as pdf:
                page = pdf.new_page(width=400, height=600)
                page.insert_text((30, 30), "Collector: Example Name")
                page.insert_text((30, 200), "Item of folklore")
                page.set_rotation(90)
                pdf.save(path)
            text, pages = pdf_input(path)
            self.assertIn("Collector: Example Name", text)
            self.assertIn("Item of folklore", text)
            self.assertAlmostEqual(400, pages[0]["width_pt"])
            self.assertAlmostEqual(600, pages[0]["height_pt"])
            self.assertEqual(90, pages[0]["rotation_deg"])
            self.assertTrue(all(0 <= w["bbox_pt"][0] < w["bbox_pt"][2] <= 400 for w in pages[0]["words"]))

    def test_literal_support_does_not_treat_substring_as_exact(self):
        self.assertEqual("missing", support("Ann", "Joanne told the story"))
        self.assertEqual("exact", support("Ann", "Collector: Ann."))


if __name__ == "__main__":
    unittest.main()
