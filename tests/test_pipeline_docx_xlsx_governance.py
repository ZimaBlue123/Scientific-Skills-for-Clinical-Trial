"""Tests for distilled DOCX builder helpers, DOCX clean validator, and XLSX integrity validator."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, RGBColor
from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.worksheet.datavalidation import DataValidation

from scripts.pipeline.export.docx_builder import (
    add_bookmark,
    add_hyperlink,
    add_internal_hyperlink,
    configure_a4_section,
    configure_table_autofit_window,
    enable_table_header_repeat,
    format_structured_comment_body,
)
from scripts.pipeline.validate.docx_clean_validator import check_docx
from scripts.pipeline.validate.xlsx_integrity_validator import check_xlsx_integrity


class DocxBuilderHelpersTests(unittest.TestCase):
    def test_configure_a4_section_and_table_helpers(self) -> None:
        doc = Document()
        sec = doc.sections[0]
        configure_a4_section(sec, margin_cm=2.5)
        self.assertAlmostEqual(sec.page_width.cm, Cm(21.0).cm, places=2)
        self.assertAlmostEqual(sec.page_height.cm, Cm(29.7).cm, places=2)
        self.assertAlmostEqual(sec.left_margin.cm, Cm(2.5).cm, places=2)
        self.assertAlmostEqual(sec.top_margin.cm, Cm(2.5).cm, places=2)

        table = doc.add_table(rows=2, cols=3)
        updated = enable_table_header_repeat(table, header_rows=1)
        self.assertEqual(updated, 1)
        self.assertEqual(enable_table_header_repeat(table, header_rows=1), 0)

        configure_table_autofit_window(table, [1000, 2000, 2000], printable_dxa=9000, fixed_layout=True)
        tbl_pr = table._tbl.tblPr
        self.assertEqual(tbl_pr.find(qn("w:tblW")).get(qn("w:w")), "5000")
        self.assertEqual(tbl_pr.find(qn("w:tblLayout")).get(qn("w:type")), "fixed")
        grid_widths = [int(c.get(qn("w:w"))) for c in table._tbl.find(qn("w:tblGrid")).findall(qn("w:gridCol"))]
        self.assertEqual(sum(grid_widths), 9000)

        with self.assertRaises(ValueError):
            configure_table_autofit_window(table, [1000, 1000])

    def test_add_hyperlink_and_clean_validator_exemptions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)

            # 1. Hyperlink blue + REF complex field blue should pass as clean
            clean_path = tmp_dir / "clean_with_links.docx"
            doc = Document()
            p1 = doc.add_paragraph("See ")
            add_hyperlink(p1, "https://example.org", "Reference", color_hex="0000FF")

            p2 = doc.add_paragraph("See Figure ")
            r_begin = p2.add_run()
            fld_begin = OxmlElement("w:fldChar")
            fld_begin.set(qn("w:fldCharType"), "begin")
            r_begin._element.append(fld_begin)

            r_instr = p2.add_run()
            instr = OxmlElement("w:instrText")
            instr.text = " REF _Ref12345 \\h "
            r_instr._element.append(instr)

            r_sep = p2.add_run()
            fld_sep = OxmlElement("w:fldChar")
            fld_sep.set(qn("w:fldCharType"), "separate")
            r_sep._element.append(fld_sep)

            r_val = p2.add_run("1")
            r_val.font.color.rgb = RGBColor(0x00, 0x00, 0xFF)

            r_end = p2.add_run()
            fld_end = OxmlElement("w:fldChar")
            fld_end.set(qn("w:fldCharType"), "end")
            r_end._element.append(fld_end)

            doc.save(str(clean_path))
            res_clean = check_docx(clean_path)
            self.assertTrue(res_clean.is_clean, res_clean.issues)

            # 2. Ordinary blue body run must still be flagged
            dirty_path = tmp_dir / "dirty_blue.docx"
            doc2 = Document()
            r_bad = doc2.add_paragraph().add_run("Review comment text")
            r_bad.font.color.rgb = RGBColor(0x00, 0x00, 0xFF)
            doc2.save(str(dirty_path))
            res_dirty = check_docx(dirty_path)
            self.assertFalse(res_dirty.is_clean)
            self.assertEqual(res_dirty.issues[0].issue_type, "blue_font")

    def test_bookmark_internal_hyperlink_and_structured_comment_helpers(self) -> None:
        formatted = format_structured_comment_body(["First issue", "Second issue"])
        self.assertEqual(formatted, "• First issue\n• Second issue")
        self.assertEqual(format_structured_comment_body(["Single point"]), "Single point")

        with tempfile.TemporaryDirectory() as tmp:
            doc_path = Path(tmp) / "internal_links.docx"
            doc = Document()
            p_ref = doc.add_paragraph("Claim supported by literature")
            add_internal_hyperlink(p_ref, "Ref_1", "[1]", color_hex="0000FF", superscript=True)

            p_target = doc.add_paragraph()
            run = add_bookmark(p_target, "Ref_1", "[1] Reference Source", bookmark_id=1)
            self.assertIsNotNone(run)
            doc.save(str(doc_path))

            res = check_docx(doc_path)
            self.assertTrue(res.is_clean, res.issues)


class XlsxIntegrityValidatorTests(unittest.TestCase):
    def test_clean_and_broken_workbooks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)

            clean_xlsx = tmp_dir / "clean.xlsx"
            wb = Workbook()
            ws = wb.active
            ws["A1"] = 10
            ws["A2"] = "=A1*2"
            ws["A1"].comment = Comment("Verified", "QA")
            wb.save(str(clean_xlsx))

            res_ok = check_xlsx_integrity(clean_xlsx)
            self.assertTrue(res_ok.is_valid, res_ok.issues)
            self.assertEqual(res_ok.formula_count, 1)
            self.assertEqual(res_ok.comment_count, 1)

            bad_xlsx = tmp_dir / "broken.xlsx"
            wb2 = Workbook()
            ws2 = wb2.active
            ws2["B2"] = "#REF!"
            dv = DataValidation(type="list", formula1="=#REF!")
            ws2.add_data_validation(dv)
            dv.add("C1:C5")
            wb2.save(str(bad_xlsx))

            res_bad = check_xlsx_integrity(bad_xlsx)
            self.assertFalse(res_bad.is_valid)
            issue_types = {i.issue_type for i in res_bad.issues}
            self.assertIn("formula_error", issue_types)
            self.assertIn("broken_data_validation", issue_types)


if __name__ == "__main__":
    unittest.main()
