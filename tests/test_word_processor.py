# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0

"""Headers, footers, and comments must be scanned and replaced like the body.

Regression tests for PII in those parts being neither extracted by
_build_page_chunks nor replaced by replace_pii_in_word.
"""

import sys
import tempfile
import types
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

try:
    from processors.word_processor import _build_page_chunks, replace_pii_in_word
except ImportError:
    # The LLM/AWS-boundary modules word_processor imports are not under test
    # here; stub them so these tests run with only python-docx installed.
    def _stub(name, **attrs):
        module = types.ModuleType(name)
        for key, value in attrs.items():
            setattr(module, key, value)
        sys.modules[name] = module

    class _TokenTracker:
        def __init__(self, *args, **kwargs):
            pass

        def summary(self):
            return {}

    _stub(
        "helpers.model_config_helper",
        get_inference_config_from_yaml=lambda config: {},
        get_concurrency_config=lambda config: {"max_workers": 1},
    )
    _stub(
        "core.synthetic_pii_generator",
        batch_generate_synthetic_pii=lambda *args, **kwargs: {},
    )
    _stub(
        "helpers.threaded_detector",
        run_threaded_pii_detection=lambda *args, **kwargs: ([], [], []),
    )
    _stub("helpers.token_tracker", TokenTracker=_TokenTracker)
    from processors.word_processor import _build_page_chunks, replace_pii_in_word

from docx import Document
from docx.shared import Inches


def _make_doc(path):
    """Body, header, footer, and comment each carrying distinct PII."""
    doc = Document()
    body = doc.add_paragraph("Patient John Smith, SSN 123-45-6789.")
    section = doc.sections[0]
    section.header.paragraphs[0].text = "Alice Headername"
    section.footer.paragraphs[0].text = "bob.footer@example.com"
    doc.add_comment(
        body.runs[0],
        text="Carol Commentname DOB 1990-01-15",
        author="Frank Authorname",
        initials="FA",
    )
    doc.save(path)
    return path


def _all_xml(path):
    with zipfile.ZipFile(path) as archive:
        return "\n".join(
            archive.read(name).decode("utf-8", errors="ignore")
            for name in archive.namelist()
            if name.endswith(".xml")
        )


class TestSupplementaryExtraction(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = str(Path(self.tmp.name) / "in.docx")

    def test_header_footer_comment_and_author_extracted(self):
        _make_doc(self.path)
        chunks = _build_page_chunks(Document(self.path))
        text = "\n".join(chunks.values())
        self.assertIn("John Smith", text)
        self.assertIn("Alice Headername", text)
        self.assertIn("bob.footer@example.com", text)
        self.assertIn("Carol Commentname", text)
        self.assertIn("Frank Authorname", text)

    def test_first_and_even_page_variants_and_header_table_extracted(self):
        doc = Document()
        doc.add_paragraph("Body")
        section = doc.sections[0]
        section.different_first_page_header_footer = True
        section.header.paragraphs[0].text = "Default Headername"
        section.first_page_header.paragraphs[0].text = "First Headername"
        section.even_page_header.paragraphs[0].text = "Even Headername"
        section.first_page_footer.paragraphs[0].text = "First Footername"
        section.even_page_footer.paragraphs[0].text = "Even Footername"
        table = section.header.add_table(rows=1, cols=1, width=Inches(1))
        table.cell(0, 0).text = "Table Headername"
        doc.save(self.path)

        text = "\n".join(_build_page_chunks(Document(self.path)).values())
        for expected in (
            "Default Headername",
            "First Headername",
            "Even Headername",
            "First Footername",
            "Even Footername",
            "Table Headername",
        ):
            self.assertIn(expected, text)

    def test_linked_section_header_not_duplicated(self):
        doc = Document()
        doc.add_paragraph("Body")
        doc.sections[0].header.paragraphs[0].text = "Alice Headername"
        doc.add_section()  # inherits (links to) the first section's header
        doc.save(self.path)

        text = "\n".join(_build_page_chunks(Document(self.path)).values())
        self.assertEqual(text.count("Alice Headername"), 1)

    def test_supplementary_only_document_still_produces_chunk(self):
        doc = Document()
        anchor = doc.add_paragraph()
        run = anchor.add_run("anchor")
        doc.add_comment(run, text="Carol Commentname", author="Frank Authorname")
        run.text = ""
        doc.sections[0].header.paragraphs[0].text = "Alice Headername"
        doc.save(self.path)

        chunks = _build_page_chunks(Document(self.path))
        text = "\n".join(chunks.values())
        self.assertIn("Alice Headername", text)
        self.assertIn("Carol Commentname", text)


class TestSupplementaryReplacement(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = str(Path(self.tmp.name) / "in.docx")
        self.out = str(Path(self.tmp.name) / "out.docx")

    def test_header_footer_comment_and_author_replaced(self):
        _make_doc(self.path)
        mapping = {
            "John Smith": "Alex Roe",
            "Alice Headername": "Dana Synthetic",
            "bob.footer@example.com": "synthetic@example.com",
            "Carol Commentname": "Erin Synthetic",
            "Frank Authorname": "Grace Synthetic",
        }
        result = replace_pii_in_word(self.path, self.out, mapping)

        self.assertEqual(result["found_originals"], set(mapping))
        xml = _all_xml(self.out)
        for original in mapping:
            self.assertNotIn(original, xml)
        for synthetic in mapping.values():
            self.assertIn(synthetic, xml)

        reopened = Document(self.out)
        self.assertEqual(
            reopened.sections[0].header.paragraphs[0].text, "Dana Synthetic"
        )
        self.assertEqual(
            reopened.sections[0].footer.paragraphs[0].text,
            "synthetic@example.com",
        )
        comments = list(reopened.comments)
        self.assertEqual(len(comments), 1)
        self.assertIn("Erin Synthetic", comments[0].text)
        self.assertEqual(comments[0].author, "Grace Synthetic")

    def test_name_split_across_runs_in_header_and_comment(self):
        doc = Document()
        body = doc.add_paragraph("Body")
        header_para = doc.sections[0].header.paragraphs[0]
        header_para.add_run("Alice Head")
        header_para.add_run("ername")
        comment = doc.add_comment(body.runs[0], text="", author="Reviewer")
        comment.paragraphs[0].add_run("Carol Comm")
        comment.paragraphs[0].add_run("entname")
        doc.save(self.path)

        result = replace_pii_in_word(
            self.path,
            self.out,
            {
                "Alice Headername": "Dana Synthetic",
                "Carol Commentname": "Erin Synthetic",
            },
        )
        self.assertEqual(
            result["found_originals"], {"Alice Headername", "Carol Commentname"}
        )
        xml = _all_xml(self.out)
        self.assertNotIn("Alice Head", xml)
        self.assertNotIn("Carol Comm", xml)
        self.assertIn("Dana Synthetic", xml)
        self.assertIn("Erin Synthetic", xml)

    def test_distinct_section_headers_both_replaced(self):
        doc = Document()
        doc.add_paragraph("Body")
        doc.sections[0].header.paragraphs[0].text = "Alice Headername"
        second = doc.add_section()
        second.header.is_linked_to_previous = False
        second.header.paragraphs[0].text = "Bob Headername"
        doc.save(self.path)

        result = replace_pii_in_word(
            self.path,
            self.out,
            {"Alice Headername": "Dana Synthetic", "Bob Headername": "Erin Synthetic"},
        )
        self.assertEqual(
            result["found_originals"], {"Alice Headername", "Bob Headername"}
        )
        xml = _all_xml(self.out)
        self.assertNotIn("Alice Headername", xml)
        self.assertNotIn("Bob Headername", xml)

    def test_linked_section_header_replaced_once(self):
        doc = Document()
        doc.add_paragraph("Body")
        doc.sections[0].header.paragraphs[0].text = "Alice Headername"
        doc.add_section()
        doc.save(self.path)

        result = replace_pii_in_word(
            self.path, self.out, {"Alice Headername": "Dana Synthetic"}
        )
        self.assertEqual(result["replacements"], 1)
        self.assertNotIn("Alice Headername", _all_xml(self.out))

    def test_no_supplementary_parts_created_when_absent(self):
        doc = Document()
        doc.add_paragraph("Patient John Smith.")
        doc.save(self.path)

        result = replace_pii_in_word(self.path, self.out, {"John Smith": "Alex Roe"})
        self.assertEqual(result["found_originals"], {"John Smith"})
        with zipfile.ZipFile(self.out) as archive:
            names = archive.namelist()
        self.assertFalse(
            [n for n in names if "header" in n or "footer" in n or "comment" in n],
            names,
        )


if __name__ == "__main__":
    unittest.main()
