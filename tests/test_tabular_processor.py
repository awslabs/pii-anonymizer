# SPDX-License-Identifier: Apache-2.0
"""Tests for numeric/date Excel cells and JSON keys/numbers/duplicates.

These cover the extraction and replacement stages only, with synthetic
data and no AWS calls. The modules tabular_processor imports for the
Bedrock-backed stages (synthetic generation, threaded detection, token
tracking) are stubbed at import time so the tests run with only openpyxl
installed; the real text replacer is used.
"""

import datetime
import sys
import tempfile
import types
import unittest
from pathlib import Path

import openpyxl

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))


def _import_tabular_processor():
    stubs = {
        "core.synthetic_pii_generator": {
            "batch_generate_synthetic_pii": lambda *a, **k: {}
        },
        "helpers.threaded_detector": {
            "run_threaded_pii_detection": lambda *a, **k: ([], [], [])
        },
        "helpers.token_tracker": {"TokenTracker": object},
    }
    saved = {}
    for name, attrs in stubs.items():
        saved[name] = sys.modules.get(name)
        module = types.ModuleType(name)
        for attr, value in attrs.items():
            setattr(module, attr, value)
        sys.modules[name] = module
    try:
        from processors import tabular_processor
    finally:
        # Restore the real modules (or their absence) so other test
        # modules in the same process are unaffected by the stubs.
        for name, original in saved.items():
            if original is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = original
    return tabular_processor


tabular = _import_tabular_processor()
extract_text_from_excel = tabular.extract_text_from_excel
extract_text_from_json = tabular.extract_text_from_json
replace_pii_in_excel = tabular.replace_pii_in_excel


def _seed_workbook(path):
    """Workbook with numeric/date PII in row 2 and string controls in row 3.

    The string controls hold different values from row 2, so a mapping
    entry for one row cannot match the other row in a different format.
    """
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Patients"
    ws.append(["Name", "SSN", "Phone", "DOB"])
    ws.append(
        ["John Smith", 123456789, 1234567890, datetime.datetime(1990, 1, 15)]
    )
    ws.append(["Jane Doe", "234-56-7890", "234-567-8901", "1985-05-05"])
    wb.save(path)


class ExcelExtractionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.xlsx = str(Path(self.tmp.name) / "in.xlsx")

    def _values(self, path=None):
        data = extract_text_from_excel(path or self.xlsx)
        return data, [c["value"] for c in data["sheets"][0]["cells"]]

    def test_numeric_and_date_cells_are_extracted(self):
        _seed_workbook(self.xlsx)
        data, values = self._values()
        self.assertIn("123456789", values)  # numeric SSN
        self.assertIn("1234567890", values)  # numeric phone
        self.assertIn("1990-01-15", values)  # date cell, in ISO form
        # String controls still extract, and the return shape is unchanged.
        for expected in ("John Smith", "Jane Doe", "234-56-7890", "1985-05-05"):
            self.assertIn(expected, values)
        self.assertEqual(data["total_sheets"], 1)
        self.assertEqual(data["sheets"][0]["sheet_name"], "Patients")
        self.assertIn("123456789", data["all_text"])
        numeric_cell = [
            c for c in data["sheets"][0]["cells"] if c["value"] == "123456789"
        ][0]
        self.assertEqual(numeric_cell["cell"], "B2")
        self.assertEqual(numeric_cell["sheet"], "Patients")

    def test_float_zero_bool_and_empty_cells(self):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append([123456789.0, 12.5, 0, True, None, "  ", "text"])
        ws.append([datetime.datetime(1990, 1, 15, 13, 45)])
        wb.save(self.xlsx)
        _, values = self._values()
        self.assertIn("123456789", values)  # integral float, no trailing .0
        self.assertIn("12.5", values)
        self.assertIn("0", values)
        self.assertIn("1990-01-15 13:45:00", values)  # datetime with a time
        self.assertNotIn("True", values)  # bool flag, not an identifier
        self.assertNotIn("1", values)
        self.assertEqual(values.count("text"), 1)


class ExcelReplacementTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.xlsx = str(Path(self.tmp.name) / "in.xlsx")
        self.out = str(Path(self.tmp.name) / "out.xlsx")
        _seed_workbook(self.xlsx)

    def _cells(self, path):
        wb = openpyxl.load_workbook(path)
        return {c.coordinate: c.value for row in wb.active.iter_rows() for c in row}

    def test_numeric_and_date_cells_are_redacted(self):
        result = replace_pii_in_excel(
            self.xlsx,
            self.out,
            {
                "John Smith": "Alex Roe",
                "123456789": "999999999",
                "1234567890": "999-999-9999",
                "1990-01-15": "2000-02-02",
                "234-56-7890": "999-99-9999",
                "1985-05-05": "2001-03-03",
            },
        )
        cells = self._cells(self.out)
        self.assertEqual(cells["A2"], "Alex Roe")
        # Numeric synthetic value keeps the cell numeric.
        self.assertEqual(cells["B2"], 999999999)
        self.assertIsInstance(cells["B2"], int)
        # Formatted synthetic value cannot stay numeric, so it is text;
        # either way the original number is gone.
        self.assertEqual(cells["C2"], "999-999-9999")
        # Date cell stays a date.
        self.assertEqual(cells["D2"], datetime.datetime(2000, 2, 2))
        self.assertEqual(cells["B3"], "999-99-9999")  # string control
        self.assertEqual(cells["D3"], "2001-03-03")  # string DOB control
        self.assertTrue(result["success"])
        self.assertTrue(
            {"123456789", "1234567890", "1990-01-15", "John Smith"}
            <= result["found_originals"]
        )

    def test_unmatched_numeric_and_date_cells_are_untouched(self):
        replace_pii_in_excel(self.xlsx, self.out, {"John Smith": "Alex Roe"})
        cells = self._cells(self.out)
        self.assertEqual(cells["B2"], 123456789)
        self.assertIsInstance(cells["B2"], int)
        self.assertEqual(cells["D2"], datetime.datetime(1990, 1, 15))

    def test_extracted_values_round_trip_through_replacement(self):
        # Whatever extraction emits for numeric/date cells must be a
        # mapping key the replace stage can find in the same workbook.
        data = extract_text_from_excel(self.xlsx)
        extracted = [c["value"] for c in data["sheets"][0]["cells"]]
        mapping = {
            value: "[REDACTED]"
            for value in ("123456789", "1234567890", "1990-01-15")
            if value in extracted
        }
        self.assertEqual(len(mapping), 3)
        result = replace_pii_in_excel(self.xlsx, self.out, mapping)
        cells = self._cells(self.out)
        self.assertEqual(cells["B2"], "[REDACTED]")
        self.assertEqual(cells["C2"], "[REDACTED]")
        self.assertEqual(cells["D2"], "[REDACTED]")
        self.assertEqual(result["found_originals"], set(mapping))


class JsonExtractionTest(unittest.TestCase):
    def test_keys_and_numeric_values_are_extracted(self):
        values = extract_text_from_json(
            '{"john@example.com": {"ssn": 123456789, "phone": 1234567890,'
            ' "name": "John Smith"}, "note": "call John"}'
        )
        flat = [v["value"] for v in values]
        self.assertIn("john@example.com", flat)  # PII in a key
        self.assertIn("123456789", flat)  # numeric SSN
        self.assertIn("1234567890", flat)  # numeric phone
        self.assertIn("John Smith", flat)  # string control
        self.assertIn("call John", flat)
        by_path = {v["path"]: v["value"] for v in values}
        self.assertEqual(by_path["john@example.com#key"], "john@example.com")
        self.assertEqual(by_path["john@example.com.ssn"], "123456789")
        self.assertEqual(by_path["john@example.com.ssn#key"], "ssn")
        self.assertEqual(by_path["john@example.com.name"], "John Smith")
        self.assertEqual(by_path["note"], "call John")

    def test_duplicate_keys_are_preserved(self):
        values = extract_text_from_json(
            '{"name": "First Person", "name": "Second Person",'
            ' "ssn": "111-22-3333", "ssn": "444-55-6666"}'
        )
        flat = [v["value"] for v in values]
        self.assertIn("First Person", flat)
        self.assertIn("Second Person", flat)
        self.assertIn("111-22-3333", flat)
        self.assertIn("444-55-6666", flat)
        # Document order is kept, one entry per occurrence.
        self.assertEqual(
            [v["value"] for v in values if v["path"] == "name"],
            ["First Person", "Second Person"],
        )
        self.assertEqual(
            [v["value"] for v in values if v["path"] == "ssn"],
            ["111-22-3333", "444-55-6666"],
        )

    def test_duplicate_keys_nested_and_in_arrays(self):
        values = extract_text_from_json(
            '{"people": [{"name": "First Person", "name": "Second Person"}],'
            ' "ids": [123456789, 987654321]}'
        )
        flat = [v["value"] for v in values]
        self.assertIn("First Person", flat)
        self.assertIn("Second Person", flat)
        self.assertIn("123456789", flat)
        self.assertIn("987654321", flat)
        self.assertIn(
            {"path": "ids[0]", "value": "123456789"}, values
        )

    def test_numeric_forms_and_skipped_values(self):
        values = extract_text_from_json(
            '{"a": 123456789.0, "b": 12.5, "c": 0, "d": true, "e": null,'
            ' "f": "  ", "g": -42}'
        )
        by_path = {v["path"]: v["value"] for v in values if "#key" not in v["path"]}
        self.assertEqual(
            by_path,
            {"a": "123456789", "b": "12.5", "c": "0", "g": "-42"},
        )

    def test_top_level_scalars(self):
        self.assertEqual(
            extract_text_from_json("123456789"),
            [{"path": "", "value": "123456789"}],
        )
        self.assertEqual(
            extract_text_from_json('"John Smith"'),
            [{"path": "", "value": "John Smith"}],
        )


if __name__ == "__main__":
    unittest.main()
