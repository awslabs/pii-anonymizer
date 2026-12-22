# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""Fail-closed tests: parse failures and incomplete redaction must raise.

An explicit empty detection list is the only valid zero-detection result.
"""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from core.pii_detector import parse_llm_response  # noqa: E402
from handlers.redact_handler import incomplete_redaction_error  # noqa: E402
from helpers import threaded_detector  # noqa: E402
from processors.audio_processor import parse_audio_detections  # noqa: E402
from validation.model_schemas import ImageBasedOutput, TextBasedOutput  # noqa: E402


def _response(text):
    return {"output": {"message": {"content": [{"text": text}]}}}


class TestParseLlmResponse(unittest.TestCase):
    def test_unparseable_raises_not_empty(self):
        with self.assertRaises(RuntimeError):
            parse_llm_response(_response("I found some PII but no JSON"))

    def test_empty_text_raises(self):
        with self.assertRaises(RuntimeError):
            parse_llm_response(_response(""))

    def test_explicit_zero_is_empty(self):
        self.assertEqual(
            parse_llm_response(_response('{"pii_detections": []}')), []
        )

    def test_valid_detections_returned(self):
        out = parse_llm_response(
            _response(
                '{"pii_detections": [{"type": "ssn", '
                '"content": "449-87-4100", "confidence": 0.99}]}'
            )
        )
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["content"], "449-87-4100")

    def test_missing_field_raises(self):
        with self.assertRaises(RuntimeError):
            parse_llm_response(_response('{"detections": []}'))

    def test_malformed_item_raises(self):
        with self.assertRaises(RuntimeError):
            parse_llm_response(
                _response('{"pii_detections": [{"type": "ssn"}]}')
            )


class TestSchemaValidation(unittest.TestCase):
    def test_text_output_explicit_zero(self):
        self.assertEqual(
            TextBasedOutput.from_dict({"pii_detections": []}).pii_detections,
            [],
        )

    def test_text_output_missing_field_raises(self):
        with self.assertRaises(ValueError):
            TextBasedOutput.from_dict({})

    def test_text_output_malformed_item_raises(self):
        with self.assertRaises(ValueError):
            TextBasedOutput.from_dict(
                {"pii_detections": [{"content": "x"}]}
            )

    def test_image_output_non_dict_raises(self):
        with self.assertRaises(ValueError):
            ImageBasedOutput.from_dict([])


class TestThreadedDetector(unittest.TestCase):
    def _detect(self, text):
        with patch.object(
            threaded_detector,
            "invoke_model_for_text",
            return_value=_response(text),
        ):
            return threaded_detector.detect_pii_in_text(
                "chunk", "model", "amazon", None, {}
            )

    def test_unparseable_chunk_raises(self):
        with self.assertRaises(RuntimeError):
            self._detect("no json here")

    def test_explicit_zero_chunk(self):
        self.assertEqual(self._detect('{"pii_detections": []}'), [])


class TestAudioParser(unittest.TestCase):
    def test_explicit_zero(self):
        self.assertEqual(parse_audio_detections("[]"), [])

    def test_no_array_raises(self):
        with self.assertRaises(RuntimeError):
            parse_audio_detections("found a name")

    def test_invalid_json_raises(self):
        with self.assertRaises(RuntimeError):
            parse_audio_detections("[{text: John}]")

    def test_malformed_item_raises(self):
        with self.assertRaises(RuntimeError):
            parse_audio_detections('[{"text": "John"}]')

    def test_valid_item(self):
        out = parse_audio_detections('[{"text": "John", "type": "NAME"}]')
        self.assertEqual(out[0]["content"], "John")
        self.assertEqual(out[0]["type"], "name")


class TestIncompleteRedaction(unittest.TestCase):
    def test_clean_is_none(self):
        self.assertIsNone(incomplete_redaction_error(0, 0))

    def test_not_redacted_is_error(self):
        self.assertIn("1", incomplete_redaction_error(1, 0))

    def test_no_synthetic_is_error(self):
        self.assertIn("2", incomplete_redaction_error(0, 2))


if __name__ == "__main__":
    unittest.main()
