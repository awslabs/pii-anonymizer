# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""Tests for variant-aware PII replacement in core.text_replacer."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from core.text_replacer import replace_pii_in_text  # noqa: E402


class TestExactMatchControls(unittest.TestCase):
    def test_exact_match_and_return_shape(self):
        text, found, count, match_types, occurrence_counts = replace_pii_in_text(
            "Patient John Smith seen.", {"John Smith": "Alex Roe"}
        )
        self.assertEqual(text, "Patient Alex Roe seen.")
        self.assertEqual(found, {"John Smith"})
        self.assertEqual(count, 1)
        self.assertEqual(match_types, {"John Smith": "exact"})
        self.assertEqual(occurrence_counts, {"John Smith": 1})

    def test_repeated_exact_all_replaced_count_is_per_entry(self):
        # count remains the number of mapping entries matched;
        # occurrence_counts carries the per-entry occurrence total.
        text, found, count, match_types, occurrence_counts = replace_pii_in_text(
            "John Smith John Smith John Smith", {"John Smith": "Alex Roe"}
        )
        self.assertEqual(text, "Alex Roe Alex Roe Alex Roe")
        self.assertEqual(found, {"John Smith"})
        self.assertEqual(count, 1)
        self.assertEqual(occurrence_counts, {"John Smith": 3})

    def test_not_found_leaves_text_unchanged(self):
        text, found, count, match_types, occurrence_counts = replace_pii_in_text(
            "Patient Jane Doe seen.", {"John Smith": "Alex Roe"}
        )
        self.assertEqual(text, "Patient Jane Doe seen.")
        self.assertEqual(found, set())
        self.assertEqual(count, 0)
        self.assertEqual(match_types, {})
        self.assertEqual(occurrence_counts, {})

    def test_empty_original_is_ignored(self):
        text, found, count, _, _ = replace_pii_in_text(
            "John met John.", {"": "X", "John": "Alex"}
        )
        self.assertEqual(text, "Alex met Alex.")
        self.assertEqual(found, {"John"})
        self.assertEqual(count, 1)

    def test_longest_first_and_synthetic_not_replaced(self):
        # "John Smith" wins over "Smith", and the synthetic value "Smith"
        # inserted for it must not be re-replaced by the "Smith" entry.
        text, found, count, _, occurrence_counts = replace_pii_in_text(
            "John Smith met Smith.",
            {"John Smith": "Smith", "Smith": "Jones"},
        )
        self.assertEqual(text, "Smith met Jones.")
        self.assertEqual(found, {"John Smith", "Smith"})
        self.assertEqual(count, 2)
        self.assertEqual(occurrence_counts, {"John Smith": 1, "Smith": 1})


class TestCaseVariants(unittest.TestCase):
    def test_upper_and_lower_case_variants_replaced(self):
        text, found, count, match_types, occurrence_counts = replace_pii_in_text(
            "JOHN SMITH and john smith and John Smith",
            {"John Smith": "Alex Roe"},
        )
        self.assertEqual(text, "Alex Roe and Alex Roe and Alex Roe")
        self.assertEqual(found, {"John Smith"})
        self.assertEqual(count, 1)
        self.assertEqual(match_types, {"John Smith": "exact"})
        self.assertEqual(occurrence_counts, {"John Smith": 3})

    def test_variant_only_match_is_normalized(self):
        text, found, _, match_types, occurrence_counts = replace_pii_in_text(
            "JOHN SMITH and john smith", {"John Smith": "Alex Roe"}
        )
        self.assertEqual(text, "Alex Roe and Alex Roe")
        self.assertEqual(found, {"John Smith"})
        self.assertEqual(match_types, {"John Smith": "normalized"})
        self.assertEqual(occurrence_counts, {"John Smith": 2})

    def test_email_case_variant_replaced(self):
        text, found, _, _, occurrence_counts = replace_pii_in_text(
            "Mail JOHN@EXAMPLE.COM today.",
            {"john@example.com": "alex@example.org"},
        )
        self.assertEqual(text, "Mail alex@example.org today.")
        self.assertEqual(found, {"john@example.com"})
        self.assertEqual(occurrence_counts, {"john@example.com": 1})


class TestSmartQuoteVariants(unittest.TestCase):
    def test_smart_apostrophe_in_text_matches_ascii_detected(self):
        text, found, count, match_types, occurrence_counts = replace_pii_in_text(
            "Patient O’Brien seen.", {"O'Brien": "O'Neil"}
        )
        self.assertEqual(text, "Patient O'Neil seen.")
        self.assertEqual(found, {"O'Brien"})
        self.assertEqual(count, 1)
        self.assertEqual(match_types, {"O'Brien": "normalized"})
        self.assertEqual(occurrence_counts, {"O'Brien": 1})

    def test_ascii_apostrophe_in_text_matches_smart_detected(self):
        text, found, _, match_types, _ = replace_pii_in_text(
            "Patient O'Brien seen.", {"O’Brien": "O'Neil"}
        )
        self.assertEqual(text, "Patient O'Neil seen.")
        self.assertEqual(found, {"O’Brien"})
        self.assertEqual(match_types, {"O’Brien": "normalized"})

    def test_smart_double_quotes_and_dash_variants(self):
        text, found, _, _, occurrence_counts = replace_pii_in_text(
            "“Mary–Jane” arrived.", {'"Mary-Jane"': '"Alex Roe"'}
        )
        self.assertEqual(text, '"Alex Roe" arrived.')
        self.assertEqual(found, {'"Mary-Jane"'})
        self.assertEqual(occurrence_counts, {'"Mary-Jane"': 1})


class TestSsnFormatVariants(unittest.TestCase):
    def test_all_separator_formats_replaced(self):
        text, found, count, match_types, occurrence_counts = replace_pii_in_text(
            "SSN 123-45-6789 alt 123456789 spaced 123 45 6789",
            {"123-45-6789": "999-99-9999"},
        )
        self.assertEqual(
            text, "SSN 999-99-9999 alt 999-99-9999 spaced 999-99-9999"
        )
        self.assertEqual(found, {"123-45-6789"})
        self.assertEqual(count, 1)
        self.assertEqual(match_types, {"123-45-6789": "exact"})
        self.assertEqual(occurrence_counts, {"123-45-6789": 3})

    def test_contiguous_detected_matches_separated_text(self):
        text, found, _, match_types, occurrence_counts = replace_pii_in_text(
            "SSN 123-45-6789 spaced 123 45 6789",
            {"123456789": "999999999"},
        )
        self.assertEqual(text, "SSN 999999999 spaced 999999999")
        self.assertEqual(found, {"123456789"})
        self.assertEqual(match_types, {"123456789": "normalized"})
        self.assertEqual(occurrence_counts, {"123456789": 2})

    def test_ssn_not_matched_inside_longer_digit_string(self):
        text, found, count, _, occurrence_counts = replace_pii_in_text(
            "ids 1234567890 0123456789 123-45-67890",
            {"123-45-6789": "999-99-9999"},
        )
        self.assertEqual(text, "ids 1234567890 0123456789 123-45-67890")
        self.assertEqual(found, set())
        self.assertEqual(count, 0)
        self.assertEqual(occurrence_counts, {})


class TestWordBoundaries(unittest.TestCase):
    def test_longer_word_containing_name_not_corrupted(self):
        text, found, _, _, occurrence_counts = replace_pii_in_text(
            "Smithson met Smith.", {"Smith": "Jones"}
        )
        self.assertEqual(text, "Smithson met Jones.")
        self.assertEqual(found, {"Smith"})
        self.assertEqual(occurrence_counts, {"Smith": 1})

    def test_prefixed_and_suffixed_forms_not_replaced(self):
        text, found, _, _, occurrence_counts = replace_pii_in_text(
            "McSmith Smith2 2Smith met Smith, Smith's aide.",
            {"Smith": "Jones"},
        )
        self.assertEqual(
            text, "McSmith Smith2 2Smith met Jones, Jones's aide."
        )
        self.assertEqual(found, {"Smith"})
        self.assertEqual(occurrence_counts, {"Smith": 2})

    def test_short_value_still_word_bounded(self):
        text, found, _, _, occurrence_counts = replace_pii_in_text(
            "Alan met Al.", {"Al": "Bo"}
        )
        self.assertEqual(text, "Alan met Bo.")
        self.assertEqual(found, {"Al"})
        self.assertEqual(occurrence_counts, {"Al": 1})

    def test_full_name_not_matched_inside_longer_surname(self):
        text, found, count, _, _ = replace_pii_in_text(
            "John Smithson arrived.", {"John Smith": "Alex Roe"}
        )
        self.assertEqual(text, "John Smithson arrived.")
        self.assertEqual(found, set())
        self.assertEqual(count, 0)


class TestWhitespaceNormalization(unittest.TestCase):
    def test_whitespace_and_colon_spacing_variants(self):
        text, found, _, match_types, occurrence_counts = replace_pii_in_text(
            "Name:John   Smith\nName : John\tSmith",
            {"Name: John Smith": "Name: Alex Roe"},
        )
        self.assertEqual(text, "Name: Alex Roe\nName: Alex Roe")
        self.assertEqual(found, {"Name: John Smith"})
        self.assertEqual(match_types, {"Name: John Smith": "normalized"})
        self.assertEqual(occurrence_counts, {"Name: John Smith": 2})


if __name__ == "__main__":
    unittest.main()
