# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""Tests for the local evaluation harness (eval/)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))

from harness import leak_rate, regex_detect, run_eval, score_detections  # noqa: E402
from seed_cases import SEED_CASES  # noqa: E402


class TestScoring(unittest.TestCase):
    def test_perfect_predictions(self):
        preds = {c["id"]: c["expected"] for c in SEED_CASES}
        result = score_detections(SEED_CASES, preds)
        self.assertEqual(result["overall"]["precision"], 1.0)
        self.assertEqual(result["overall"]["recall"], 1.0)
        self.assertEqual(result["overall"]["fn"], 0)

    def test_empty_predictions_recall_zero(self):
        result = score_detections(SEED_CASES, {})
        self.assertEqual(result["overall"]["recall"], 0.0)
        self.assertGreater(result["overall"]["fn"], 0)

    def test_false_positive_counted(self):
        cases = [{"id": "a", "format": "txt", "text": "x", "expected": [],
                  "mapping": {}}]
        result = score_detections(
            cases, {"a": [{"content": "x", "type": "name"}]}
        )
        self.assertEqual(result["per_type"]["name"]["fp"], 1)
        self.assertEqual(result["overall"]["precision"], 0.0)

    def test_wrong_type_is_fp_and_fn(self):
        cases = [{
            "id": "a", "format": "txt", "text": "449-87-4100",
            "expected": [{"content": "449-87-4100", "type": "ssn"}],
            "mapping": {},
        }]
        result = score_detections(
            cases, {"a": [{"content": "449-87-4100", "type": "phone"}]}
        )
        self.assertEqual(result["per_type"]["ssn"]["fn"], 1)
        self.assertEqual(result["per_type"]["phone"]["fp"], 1)


class TestLeakRate(unittest.TestCase):
    def test_seed_cases_no_leaks(self):
        result = leak_rate(SEED_CASES)
        self.assertEqual(result["leaked"], 0)
        self.assertEqual(result["leak_rate"], 0.0)
        self.assertGreater(result["total_expected"], 0)

    def test_unmapped_value_leaks(self):
        cases = [{
            "id": "a", "format": "txt", "text": "SSN 449-87-4100",
            "expected": [{"content": "449-87-4100", "type": "ssn"}],
            "mapping": {},
        }]
        result = leak_rate(cases)
        self.assertEqual(result["leak_rate"], 1.0)


class TestBaselines(unittest.TestCase):
    def test_regex_detects_structured_types(self):
        found = {(d["content"], d["type"]) for d in regex_detect(
            "a@b.com 449-87-4100 206-555-0142 1990-07-22"
        )}
        self.assertIn(("a@b.com", "email"), found)
        self.assertIn(("449-87-4100", "ssn"), found)

    def test_run_eval_shape(self):
        result = run_eval()
        self.assertEqual(result["cases"], len(SEED_CASES))
        self.assertIn("overall", result["detection"])
        self.assertIn("leak_rate", result["end_to_end"])


if __name__ == "__main__":
    unittest.main()
