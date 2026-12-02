"""Unit tests for scripts/pipeline/convert/pdf_ectd_converter.py."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import openpyxl
import pymupdf as fitz

from scripts.pipeline.convert.pdf_ectd_converter import (
    ECTDComplianceCleaner,
    _ectd_risky_font_names,
    _scan_pdf_high_risk_tokens,
)


def _make_xss_loaded_pdf(path: Path) -> None:
    """Create a synthetic PDF containing Catalog/Page/Xref active objects, links, annot, and embfile."""
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Clinical Trial eCTD Test Document", fontname="Times-Roman", fontsize=12)

    # Text annotation (6.18)
    page.add_text_annot((100, 120), "Review comment")

    # Malicious & external links (6.3 / 6.10 / 6.11)
    page.insert_link({"kind": fitz.LINK_URI, "from": fitz.Rect(72, 140, 200, 160), "uri": "javascript:alert(1)"})
    for idx in range(3):
        y = 170 + idx * 20
        page.insert_link(
            {"kind": fitz.LINK_URI, "from": fitz.Rect(72, y, 220, y + 15), "uri": f"https://example.com/{idx}"}
        )

    # Inject Catalog /OpenAction, Catalog /Names/JavaScript, and Page /AA via xref_set_key
    js_action_xref = doc.get_new_xref()
    doc.update_object(js_action_xref, "<< /Type /Action /S /JavaScript /JS (app.alert('xss')) >>")

    names_js_xref = doc.get_new_xref()
    doc.update_object(names_js_xref, f"<< /Names [(init) {js_action_xref} 0 R] >>")

    names_dict_xref = doc.get_new_xref()
    doc.update_object(names_dict_xref, f"<< /JavaScript {names_js_xref} 0 R >>")

    catalog = doc.pdf_catalog()
    doc.xref_set_key(catalog, "OpenAction", f"{js_action_xref} 0 R")
    doc.xref_set_key(catalog, "Names", f"{names_dict_xref} 0 R")
    doc.xref_set_key(page.xref, "AA", f"<< /O {js_action_xref} 0 R >>")

    # Embedded file (6.17) added after Catalog /Names setup so /EmbeddedFiles merges cleanly
    doc.embfile_add("payload.txt", b"hello attachment")

    doc.save(str(path))
    doc.close()


def test_deep_xss_stripping_rescan_and_aggregated_log(tmp_path: Path) -> None:
    in_pdf = tmp_path / "xss_sample.pdf"
    out_pdf = tmp_path / "out" / "xss_sample_ectd.pdf"
    report_xlsx = tmp_path / "ectd_report.xlsx"
    _make_xss_loaded_pdf(in_pdf)

    # Confirm pre-clean binary scan detects high-risk tokens
    pre_hits = _scan_pdf_high_risk_tokens(in_pdf)
    assert "/JavaScript" in pre_hits
    assert "/OpenAction" in pre_hits

    cleaner = ECTDComplianceCleaner(
        input_dir=tmp_path,
        output_dir=tmp_path / "out",
        report_path=report_xlsx,
        overwrite=True,
        auto_bookmarks="outline",
        linearize=False,
    )
    ok = cleaner.process_pdf(in_pdf, out_pdf, validate_only=False)
    assert ok is True
    assert out_pdf.is_file()

    # Post-write binary scan must be completely clean
    assert _scan_pdf_high_risk_tokens(out_pdf) == {}

    row = cleaner.report_rows[0]
    assert row["状态"] == "SUCCESS"
    assert row["输出校验通过"] is True
    assert row["输出XSS复扫通过"] is True
    assert row["删除附件数"] == 1
    assert row["删除注释数"] >= 1
    assert row["删除违规链接数"] == 4
    assert row["XSS深度清理对象数"] >= 3

    # Link cleanup log should be aggregated rather than repeating https:// 3 times
    detail = row["详细信息"]
    assert "链接清理(共 4 条):" in detail
    assert "×3" in detail
    assert detail.count("https://") == 1


def test_bookmarks_and_smart_initial_view(tmp_path: Path) -> None:
    # 1) 7-page PDF with no bookmarks -> auto-bookmarks + UseOutlines
    pdf_7p = tmp_path / "seven_pages.pdf"
    doc = fitz.open()
    for i in range(7):
        p = doc.new_page()
        p.insert_text((72, 72), f"Page {i + 1}", fontname="Times-Roman", fontsize=11)
    doc.save(str(pdf_7p))
    doc.close()

    out_7p = tmp_path / "out" / "seven_pages_ectd.pdf"
    cleaner = ECTDComplianceCleaner(
        input_dir=tmp_path,
        output_dir=tmp_path / "out",
        report_path=tmp_path / "r1.xlsx",
        overwrite=True,
        auto_bookmarks="pages",
        linearize=False,
    )
    assert cleaner.process_pdf(pdf_7p, out_7p, validate_only=False) is True

    with fitz.open(str(out_7p)) as out_doc:
        toc = out_doc.get_toc(simple=False)
        assert len(toc) == 7
        assert all(item[3].get("zoom") == 0.0 for item in toc)
        _typ, pagemode = out_doc.xref_get_key(out_doc.pdf_catalog(), "PageMode")
        assert pagemode == "/UseOutlines"
        assert _ectd_risky_font_names(out_doc) == set()

    # 2) 2-page PDF with no bookmarks -> UseNone
    pdf_2p = tmp_path / "two_pages.pdf"
    doc2 = fitz.open()
    for i in range(2):
        p = doc2.new_page()
        p.insert_text((72, 72), f"Short {i + 1}", fontname="Helvetica", fontsize=11)
    doc2.save(str(pdf_2p))
    doc2.close()

    out_2p = tmp_path / "out" / "two_pages_ectd.pdf"
    cleaner2 = ECTDComplianceCleaner(
        input_dir=tmp_path,
        output_dir=tmp_path / "out",
        report_path=tmp_path / "r2.xlsx",
        overwrite=True,
        auto_bookmarks="outline",
        linearize=False,
    )
    assert cleaner2.process_pdf(pdf_2p, out_2p, validate_only=False) is True

    with fitz.open(str(out_2p)) as out_doc2:
        _typ, pagemode2 = out_doc2.xref_get_key(out_doc2.pdf_catalog(), "PageMode")
        assert pagemode2 == "/UseNone"
        assert _ectd_risky_font_names(out_doc2) == set()


def test_validate_only_and_cli_preserves_input_and_exports_report(tmp_path: Path) -> None:
    in_dir = tmp_path / "input"
    out_dir = tmp_path / "output"
    in_dir.mkdir()
    pdf_path = in_dir / "sample.pdf"
    doc = fitz.open()
    p = doc.new_page()
    p.insert_text((72, 72), "Validation check", fontname="Times-Roman", fontsize=11)
    doc.save(str(pdf_path))
    doc.close()

    report_path = tmp_path / "ectd_report.xlsx"

    # validate-only should not write output PDF
    cleaner = ECTDComplianceCleaner(
        input_dir=in_dir,
        output_dir=out_dir,
        report_path=report_path,
        overwrite=True,
        auto_bookmarks="outline",
        linearize=False,
    )
    assert cleaner.process_pdf(pdf_path, out_dir / "sample_ectd.pdf", validate_only=True) is True
    assert not (out_dir / "sample_ectd.pdf").exists()

    # Run CLI without --delete-input -> input file must remain intact
    script_path = Path("scripts/pipeline/convert/pdf_ectd_converter.py").resolve()
    proc = subprocess.run(
        [
            sys.executable,
            str(script_path),
            "--input",
            str(in_dir),
            "--output",
            str(out_dir),
            "--report",
            str(report_path),
            "--overwrite",
            "--no-linearize",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert pdf_path.exists(), "Default --no-delete-input must preserve source PDF"
    assert (out_dir / "sample_ectd.pdf").is_file()
    assert report_path.is_file()

    wb = openpyxl.load_workbook(report_path, data_only=True)
    ws = wb["全部"]
    headers = [cell.value for cell in ws[1]]
    for required_col in ("XSS深度清理对象数", "输出XSS复扫通过", "未嵌入字体数"):
        assert required_col in headers
