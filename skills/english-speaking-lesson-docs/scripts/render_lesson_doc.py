"""CLI renderer, PDF extractor, and audio transcriber for English speaking lesson docs.

Subcommands:
  render       Render a standardized Handout or Class Transcript (.docx + optional .pdf).
  extract-pdf  Extract page-by-page text from a non-standard PDF into a text file.
  transcribe   Transcribe a class audio recording locally using Whisper + ffmpeg.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor

REPO_ROOT = Path(__file__).resolve().parents[3]
DOCX_BUILDER_DIR = REPO_ROOT / "scripts" / "pipeline" / "export"
if DOCX_BUILDER_DIR.is_dir():
    sys.path.insert(0, str(DOCX_BUILDER_DIR))

try:
    from docx_builder import enable_table_row_cant_split  # type: ignore
except Exception:  # pragma: no cover - fallback when run outside repo root
    def enable_table_row_cant_split(table) -> None:
        for row in table.rows:
            trPr = row._tr.get_or_add_trPr()
            if trPr.find(qn("w:cantSplit")) is None:
                trPr.append(OxmlElement("w:cantSplit"))


# ── Color Palette ─────────────────────────────────────────────────────────────
NAVY = "1B365D"
SLATE_BLUE = "3A5A78"
LIGHT_NAVY = "EEF4FA"
BORDER_GRAY = "CBD5E1"
BG_SOFT = "F8FAFC"

TIER_STYLES: Dict[str, Dict[str, Any]] = {
    "green": {
        "label": "绿色·基础进阶",
        "rgb": RGBColor(0x15, 0x80, 0x3D),
        "hex": "15803D",
        "fill": "ECFDF5",
        "desc": "对应学段高频核心词汇与日常实用表达（重点掌握、开口模仿）",
    },
    "blue": {
        "label": "蓝色·句型搭配",
        "rgb": RGBColor(0x1D, 0x4E, 0xD8),
        "hex": "1D4ED8",
        "fill": "EFF6FF",
        "desc": "高频实用词组、固定搭配与口语句型（整块记忆、灵活套用）",
    },
    "red": {
        "label": "红色·挑战拓展",
        "rgb": RGBColor(0xB9, 0x1C, 0x1C),
        "hex": "B91C1C",
        "fill": "FEF2F2",
        "desc": "高阶词汇、地道习语、文化表达或双关幽默（理解语境、拓展积累）",
    },
}


# ── XML & Formatting Helpers ──────────────────────────────────────────────────
def set_run_fonts(run, en_font: str = "Times New Roman", cn_font: str = "宋体") -> None:
    run.font.name = en_font
    rPr = run._r.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    rFonts.set(qn("w:ascii"), en_font)
    rFonts.set(qn("w:hAnsi"), en_font)
    rFonts.set(qn("w:cs"), en_font)
    rFonts.set(qn("w:eastAsia"), cn_font)


def set_run_shading(run, fill_hex: str) -> None:
    rPr = run._r.get_or_add_rPr()
    shd = rPr.find(qn("w:shd"))
    if shd is not None:
        rPr.remove(shd)
    rPr.append(parse_xml(f'<w:shd {nsdecls("w")} w:val="clear" w:color="auto" w:fill="{fill_hex}"/>'))


def set_cell_shading(cell, fill_hex: str) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    shd = tcPr.find(qn("w:shd"))
    if shd is not None:
        tcPr.remove(shd)
    tcPr.append(parse_xml(f'<w:shd {nsdecls("w")} w:val="clear" w:color="auto" w:fill="{fill_hex}"/>'))


def set_cell_margins(cell, top: int = 80, bottom: int = 80, left: int = 120, right: int = 120) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = tcPr.find(qn("w:tcMar"))
    if tcMar is not None:
        tcPr.remove(tcMar)
    tcMar = parse_xml(
        f'<w:tcMar {nsdecls("w")}>'
        f'<w:top w:w="{top}" w:type="dxa"/>'
        f'<w:bottom w:w="{bottom}" w:type="dxa"/>'
        f'<w:left w:w="{left}" w:type="dxa"/>'
        f'<w:right w:w="{right}" w:type="dxa"/>'
        f"</w:tcMar>"
    )
    tcPr.append(tcMar)


def set_table_borders(table, color: str = BORDER_GRAY, sz: str = "4", inside_v: bool = True) -> None:
    tblPr = table._tbl.tblPr
    existing = tblPr.find(qn("w:tblBorders"))
    if existing is not None:
        tblPr.remove(existing)
    iv = f'<w:insideV w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>' if inside_v else '<w:insideV w:val="none"/>'
    tblPr.append(
        parse_xml(
            f'<w:tblBorders {nsdecls("w")}>'
            f'<w:top w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
            f'<w:bottom w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
            f'<w:left w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
            f'<w:right w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
            f'<w:insideH w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
            f"{iv}"
            f"</w:tblBorders>"
        )
    )


def set_table_callout_borders(table, accent_color: str = NAVY, fill_border: str = BORDER_GRAY) -> None:
    tblPr = table._tbl.tblPr
    existing = tblPr.find(qn("w:tblBorders"))
    if existing is not None:
        tblPr.remove(existing)
    tblPr.append(
        parse_xml(
            f'<w:tblBorders {nsdecls("w")}>'
            f'<w:top w:val="single" w:sz="4" w:space="0" w:color="{fill_border}"/>'
            f'<w:bottom w:val="single" w:sz="4" w:space="0" w:color="{fill_border}"/>'
            f'<w:left w:val="single" w:sz="24" w:space="0" w:color="{accent_color}"/>'
            f'<w:right w:val="single" w:sz="4" w:space="0" w:color="{fill_border}"/>'
            f'<w:insideH w:val="none"/>'
            f'<w:insideV w:val="none"/>'
            f"</w:tblBorders>"
        )
    )


def set_table_autofit_window(table, col_pcts: Sequence[int]) -> None:
    tblPr = table._tbl.tblPr
    tblW = tblPr.find(qn("w:tblW"))
    if tblW is not None:
        tblPr.remove(tblW)
    tblPr.append(parse_xml(f'<w:tblW {nsdecls("w")} w:w="5000" w:type="pct"/>'))

    tblInd = tblPr.find(qn("w:tblInd"))
    if tblInd is not None:
        tblPr.remove(tblInd)

    total_dxa = 9412
    tblGrid = table._tbl.tblGrid
    if tblGrid is not None:
        for child in list(tblGrid):
            tblGrid.remove(child)
        for pct in col_pcts:
            gc = OxmlElement("w:gridCol")
            gc.set(qn("w:w"), str(int(total_dxa * pct / 5000)))
            tblGrid.append(gc)

    for row in table.rows:
        for idx, pct in enumerate(col_pcts):
            if idx < len(row.cells):
                tcPr = row.cells[idx]._tc.get_or_add_tcPr()
                tcW = tcPr.find(qn("w:tcW"))
                if tcW is not None:
                    tcPr.remove(tcW)
                tcPr.append(parse_xml(f'<w:tcW {nsdecls("w")} w:w="{pct}" w:type="pct"/>'))


def set_row_header(row) -> None:
    trPr = row._tr.get_or_add_trPr()
    if trPr.find(qn("w:tblHeader")) is None:
        trPr.append(OxmlElement("w:tblHeader"))


def add_page_number_fields(para) -> None:
    def _add_field(field_name: str) -> None:
        r_begin = para.add_run()
        r_begin.font.size = Pt(8.5)
        r_begin.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)
        set_run_fonts(r_begin)
        fld1 = OxmlElement("w:fldChar")
        fld1.set(qn("w:fldCharType"), "begin")
        r_begin._r.append(fld1)

        r_instr = para.add_run()
        r_instr.font.size = Pt(8.5)
        set_run_fonts(r_instr)
        instr = OxmlElement("w:instrText")
        instr.set(qn("xml:space"), "preserve")
        instr.text = f" {field_name} "
        r_instr._r.append(instr)

        r_sep = para.add_run()
        fld2 = OxmlElement("w:fldChar")
        fld2.set(qn("w:fldCharType"), "separate")
        r_sep._r.append(fld2)

        r_val = para.add_run("1")
        r_val.font.size = Pt(8.5)
        r_val.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)
        set_run_fonts(r_val)

        r_end = para.add_run()
        fld3 = OxmlElement("w:fldChar")
        fld3.set(qn("w:fldCharType"), "end")
        r_end._r.append(fld3)

    for val, is_fld in [("第 ", False), ("PAGE", True), (" 页 / 共 ", False), ("NUMPAGES", True), (" 页", False)]:
        if is_fld:
            _add_field(val)
        else:
            r = para.add_run(val)
            r.font.size = Pt(8.5)
            r.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)
            set_run_fonts(r)


# ── 3-Tier Vocabulary Highlighter ─────────────────────────────────────────────
class VocabHighlighter:
    """Longest-match-first, case-insensitive, word-boundary 3-tier highlighter."""

    def __init__(self, vocab_map: Dict[str, str]):
        self.vocab_map = {k.strip(): v for k, v in vocab_map.items() if k.strip() and v in TIER_STYLES}
        sorted_terms = sorted(self.vocab_map.keys(), key=lambda s: (-len(s), s.lower()))
        if sorted_terms:
            escaped = [re.escape(t) for t in sorted_terms]
            pattern = r"(?<![A-Za-z])(?:" + "|".join(escaped) + r")(?![A-Za-z])"
            self.regex = re.compile(pattern, re.IGNORECASE)
            self.lookup = {t.lower(): self.vocab_map[t] for t in sorted_terms}
        else:
            self.regex = None
            self.lookup = {}

    def add_highlighted_runs(
        self,
        para,
        text: str,
        font_size: float = 10.0,
        base_color: RGBColor = RGBColor(0x1E, 0x29, 0x3B),
        base_bold: bool = False,
        base_italic: bool = False,
    ) -> None:
        if not text:
            return
        if not self.regex:
            r = para.add_run(text)
            r.font.size = Pt(font_size)
            r.font.color.rgb = base_color
            r.bold = base_bold
            r.italic = base_italic
            set_run_fonts(r)
            return

        pos = 0
        for m in self.regex.finditer(text):
            if m.start() > pos:
                r = para.add_run(text[pos : m.start()])
                r.font.size = Pt(font_size)
                r.font.color.rgb = base_color
                r.bold = base_bold
                r.italic = base_italic
                set_run_fonts(r)

            matched = m.group(0)
            tier = self.lookup.get(matched.lower(), "green")
            st = TIER_STYLES[tier]
            r_hl = para.add_run(matched)
            r_hl.font.size = Pt(font_size)
            r_hl.font.color.rgb = st["rgb"]
            r_hl.bold = True
            r_hl.italic = base_italic
            set_run_fonts(r_hl)
            set_run_shading(r_hl, st["fill"])
            pos = m.end()

        if pos < len(text):
            r = para.add_run(text[pos:])
            r.font.size = Pt(font_size)
            r.font.color.rgb = base_color
            r.bold = base_bold
            r.italic = base_italic
            set_run_fonts(r)


# ── Shared Document Components ────────────────────────────────────────────────
def create_base_doc(header_title: str) -> Document:
    doc = Document()
    sec = doc.sections[0]
    sec.page_width = Cm(21.0)
    sec.page_height = Cm(29.7)
    sec.top_margin = Cm(2.0)
    sec.bottom_margin = Cm(2.0)
    sec.left_margin = Cm(2.2)
    sec.right_margin = Cm(2.2)
    sec.header_distance = Cm(1.0)
    sec.footer_distance = Cm(1.0)

    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(10.0)
    normal.font.color.rgb = RGBColor(0x1E, 0x29, 0x3B)
    rPr = normal._element.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    rFonts.set(qn("w:ascii"), "Times New Roman")
    rFonts.set(qn("w:hAnsi"), "Times New Roman")
    rFonts.set(qn("w:cs"), "Times New Roman")
    rFonts.set(qn("w:eastAsia"), "宋体")

    hp = sec.header.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    hp.paragraph_format.space_after = Pt(2)
    hr = hp.add_run(header_title)
    hr.font.size = Pt(8.5)
    hr.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)
    set_run_fonts(hr)
    hp._p.get_or_add_pPr().append(
        parse_xml(f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="4" w:space="4" w:color="E2E8F0"/></w:pBdr>')
    )

    fp = sec.footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_page_number_fields(fp)
    return doc


def add_spacer(doc: Document, pts: float = 4.0) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(pts)
    p.paragraph_format.line_spacing = 1.0


def add_banner(doc: Document, title: str, subtitle: str) -> None:
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_autofit_window(tbl, [5000])
    set_table_borders(tbl, color=NAVY, sz="4", inside_v=False)
    cell = tbl.cell(0, 0)
    set_cell_shading(cell, NAVY)
    set_cell_margins(cell, top=160, bottom=160, left=200, right=200)
    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER

    p1 = cell.paragraphs[0]
    p1.paragraph_format.space_before = Pt(0)
    p1.paragraph_format.space_after = Pt(4)
    r1 = p1.add_run(title)
    r1.font.size = Pt(15.5)
    r1.bold = True
    r1.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
    set_run_fonts(r1)

    p2 = cell.add_paragraph()
    p2.paragraph_format.space_before = Pt(0)
    p2.paragraph_format.space_after = Pt(0)
    r2 = p2.add_run(subtitle)
    r2.font.size = Pt(9.5)
    r2.font.color.rgb = RGBColor(0xD9, 0xE6, 0xF2)
    set_run_fonts(r2)
    enable_table_row_cant_split(tbl)


def add_3tier_legend(doc: Document) -> None:
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_autofit_window(tbl, [5000])
    set_table_borders(tbl, color=BORDER_GRAY, sz="4", inside_v=False)
    cell = tbl.cell(0, 0)
    set_cell_shading(cell, BG_SOFT)
    set_cell_margins(cell, top=80, bottom=80, left=140, right=140)

    p_hdr = cell.paragraphs[0]
    p_hdr.paragraph_format.space_before = Pt(0)
    p_hdr.paragraph_format.space_after = Pt(3)
    rh = p_hdr.add_run("词汇与句型三级标注图例（3-Tier Vocabulary & Collocation Legend）：")
    rh.font.size = Pt(9.5)
    rh.bold = True
    rh.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)
    set_run_fonts(rh)

    for tier_key in ("green", "blue", "red"):
        st = TIER_STYLES[tier_key]
        p = cell.add_paragraph()
        p.paragraph_format.space_before = Pt(1)
        p.paragraph_format.space_after = Pt(1)
        p.paragraph_format.line_spacing = 1.15
        r_badge = p.add_run(f" {st['label']} ")
        r_badge.font.size = Pt(9.0)
        r_badge.bold = True
        r_badge.font.color.rgb = st["rgb"]
        set_run_fonts(r_badge)
        set_run_shading(r_badge, st["fill"])

        r_desc = p.add_run(f"：{st['desc']}")
        r_desc.font.size = Pt(9.0)
        r_desc.font.color.rgb = RGBColor(0x33, 0x41, 0x55)
        set_run_fonts(r_desc)

    enable_table_row_cant_split(tbl)


def add_callout_box(doc: Document, heading: str, body_lines: List[str], accent: str = NAVY) -> None:
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_autofit_window(tbl, [5000])
    set_table_callout_borders(tbl, accent_color=accent)
    cell = tbl.cell(0, 0)
    set_cell_shading(cell, LIGHT_NAVY if accent == NAVY else BG_SOFT)
    set_cell_margins(cell, top=90, bottom=90, left=150, right=140)

    p0 = cell.paragraphs[0]
    p0.paragraph_format.space_before = Pt(0)
    p0.paragraph_format.space_after = Pt(3)
    r0 = p0.add_run(heading)
    r0.font.size = Pt(10.0)
    r0.bold = True
    r0.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)
    set_run_fonts(r0)

    for idx, line in enumerate(body_lines):
        p = cell.add_paragraph()
        p.paragraph_format.space_before = Pt(1)
        p.paragraph_format.space_after = Pt(1 if idx < len(body_lines) - 1 else 0)
        p.paragraph_format.line_spacing = 1.2
        r = p.add_run(line)
        r.font.size = Pt(9.5)
        r.font.color.rgb = RGBColor(0x33, 0x41, 0x55)
        set_run_fonts(r)

    enable_table_row_cant_split(tbl)


def add_summary_section(doc: Document, summary_text: str, roadmap_rows: List[List[str]], hl: VocabHighlighter) -> None:
    p_title = doc.add_paragraph()
    p_title.paragraph_format.space_before = Pt(4)
    p_title.paragraph_format.space_after = Pt(4)
    p_title.paragraph_format.keep_with_next = True
    rt = p_title.add_run("Lesson Summary | 课程总览与教学路线图")
    rt.font.size = Pt(11.5)
    rt.bold = True
    rt.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)
    set_run_fonts(rt)
    p_title._p.get_or_add_pPr().append(
        parse_xml(f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="8" w:space="3" w:color="{NAVY}"/></w:pBdr>')
    )

    tbl_s = doc.add_table(rows=1, cols=1)
    tbl_s.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_autofit_window(tbl_s, [5000])
    set_table_callout_borders(tbl_s, accent_color=SLATE_BLUE)
    c = tbl_s.cell(0, 0)
    set_cell_shading(c, LIGHT_NAVY)
    set_cell_margins(c, top=80, bottom=80, left=140, right=140)
    p = c.paragraphs[0]
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.25
    hl.add_highlighted_runs(p, summary_text, font_size=9.5, base_color=RGBColor(0x1E, 0x29, 0x3B))
    enable_table_row_cant_split(tbl_s)

    add_spacer(doc, 3)

    tbl = doc.add_table(rows=1 + len(roadmap_rows), cols=3)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(tbl, color=BORDER_GRAY, sz="4")
    col_pcts = [900, 750, 3350]
    headers = ["教学环节", "建议时长", "核心内容与能力目标"]

    hdr_row = tbl.rows[0]
    set_row_header(hdr_row)
    for ci, htxt in enumerate(headers):
        cell = hdr_row.cells[ci]
        set_cell_shading(cell, SLATE_BLUE)
        set_cell_margins(cell, top=60, bottom=60, left=100, right=100)
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER if ci < 2 else WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(htxt)
        r.font.size = Pt(9.5)
        r.bold = True
        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        set_run_fonts(r)

    for ri, row_vals in enumerate(roadmap_rows, start=1):
        part_name, mins, goal = row_vals[0], row_vals[1], row_vals[2]
        row = tbl.rows[ri]
        bg = "FFFFFF" if ri % 2 == 1 else BG_SOFT
        for ci, val in enumerate((part_name, mins, goal)):
            cell = row.cells[ci]
            set_cell_shading(cell, bg)
            set_cell_margins(cell, top=55, bottom=55, left=100, right=100)
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if ci < 2 else WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.15
            if ci == 0:
                r = p.add_run(val)
                r.font.size = Pt(9.0)
                r.bold = True
                r.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)
                set_run_fonts(r)
            elif ci == 1:
                r = p.add_run(val)
                r.font.size = Pt(9.0)
                r.font.color.rgb = RGBColor(0x47, 0x55, 0x69)
                set_run_fonts(r)
            else:
                hl.add_highlighted_runs(p, val, font_size=9.0)

    set_table_autofit_window(tbl, col_pcts)
    enable_table_row_cant_split(tbl)




def add_part_banner(doc: Document, part_tag: str, title: str, objective: str) -> None:
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_autofit_window(tbl, [5000])
    set_table_borders(tbl, color=SLATE_BLUE, sz="4", inside_v=False)
    cell = tbl.cell(0, 0)
    set_cell_shading(cell, SLATE_BLUE)
    set_cell_margins(cell, top=80, bottom=80, left=140, right=140)

    p1 = cell.paragraphs[0]
    p1.paragraph_format.space_before = Pt(0)
    p1.paragraph_format.space_after = Pt(2)
    p1.paragraph_format.keep_with_next = True
    r_tag = p1.add_run(f"{part_tag}  |  ")
    r_tag.font.size = Pt(10.0)
    r_tag.bold = True
    r_tag.font.color.rgb = RGBColor(0xF5, 0xD0, 0x61)
    set_run_fonts(r_tag)

    r_ttl = p1.add_run(title)
    r_ttl.font.size = Pt(10.5)
    r_ttl.bold = True
    r_ttl.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
    set_run_fonts(r_ttl)

    if objective:
        p2 = cell.add_paragraph()
        p2.paragraph_format.space_before = Pt(0)
        p2.paragraph_format.space_after = Pt(0)
        p2.paragraph_format.keep_with_next = True
        r_obj_lbl = p2.add_run("Objective: ")
        r_obj_lbl.font.size = Pt(9.0)
        r_obj_lbl.bold = True
        r_obj_lbl.font.color.rgb = RGBColor(0xD9, 0xE6, 0xF2)
        set_run_fonts(r_obj_lbl)
        r_obj = p2.add_run(objective)
        r_obj.font.size = Pt(9.0)
        r_obj.font.color.rgb = RGBColor(0xEE, 0xF4, 0xFA)
        set_run_fonts(r_obj)

    enable_table_row_cant_split(tbl)


def add_card_block(doc: Document, card_title: str, items: List[Dict[str, str]], hl: VocabHighlighter) -> None:
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_autofit_window(tbl, [5000])
    set_table_borders(tbl, color=BORDER_GRAY, sz="4", inside_v=False)
    cell = tbl.cell(0, 0)
    set_cell_shading(cell, "FFFFFF")
    set_cell_margins(cell, top=80, bottom=80, left=140, right=140)

    p_hdr = cell.paragraphs[0]
    p_hdr.paragraph_format.space_before = Pt(0)
    p_hdr.paragraph_format.space_after = Pt(4)
    rh = p_hdr.add_run(card_title)
    rh.font.size = Pt(10.0)
    rh.bold = True
    rh.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)
    set_run_fonts(rh)

    for idx, item in enumerate(items):
        label = item.get("label", "")
        content = item.get("text", "")
        p = cell.add_paragraph()
        p.paragraph_format.space_before = Pt(1.5)
        p.paragraph_format.space_after = Pt(1.5 if idx < len(items) - 1 else 0)
        p.paragraph_format.line_spacing = 1.2
        prefix = f"• {label}: " if label else "• "
        rl = p.add_run(prefix)
        rl.font.size = Pt(9.5)
        rl.bold = True
        rl.font.color.rgb = RGBColor(0x33, 0x41, 0x55)
        set_run_fonts(rl)
        hl.add_highlighted_runs(p, content, font_size=9.5)

    enable_table_row_cant_split(tbl)


def add_image_card(
    doc: Document,
    card_title: str,
    image_path: str,
    items: List[Dict[str, str]],
    hl: VocabHighlighter,
    width_cm: float = 5.8,
) -> None:
    """Add a 1-row, 2-column bordered card with an embedded image on the left and highlighted prompts on the right."""
    tbl = doc.add_table(rows=1, cols=2)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(tbl, color=BORDER_GRAY, sz="4", inside_v=True)
    col_pcts = [1950, 3050]

    c_img = tbl.cell(0, 0)
    set_cell_shading(c_img, BG_SOFT)
    set_cell_margins(c_img, top=70, bottom=70, left=70, right=70)
    c_img.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    p_img = c_img.paragraphs[0]
    p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_img.paragraph_format.space_before = Pt(0)
    p_img.paragraph_format.space_after = Pt(0)
    img_p = Path(image_path)
    if img_p.is_file():
        r_img = p_img.add_run()
        r_img.add_picture(str(img_p), width=Cm(width_cm))
    else:
        r_miss = p_img.add_run(f"[Image missing: {img_p.name}]")
        r_miss.font.size = Pt(8.5)
        r_miss.font.color.rgb = RGBColor(0xB9, 0x1C, 0x1C)
        set_run_fonts(r_miss)

    c_txt = tbl.cell(0, 1)
    set_cell_shading(c_txt, "FFFFFF")
    set_cell_margins(c_txt, top=80, bottom=80, left=120, right=120)
    c_txt.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    p_hdr = c_txt.paragraphs[0]
    p_hdr.paragraph_format.space_before = Pt(0)
    p_hdr.paragraph_format.space_after = Pt(4)
    rh = p_hdr.add_run(card_title)
    rh.font.size = Pt(10.0)
    rh.bold = True
    rh.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)
    set_run_fonts(rh)

    for idx, item in enumerate(items):
        label = item.get("label", "")
        content = item.get("text", "")
        p = c_txt.add_paragraph()
        p.paragraph_format.space_before = Pt(1.5)
        p.paragraph_format.space_after = Pt(1.5 if idx < len(items) - 1 else 0)
        p.paragraph_format.line_spacing = 1.18
        prefix = f"• {label}: " if label else "• "
        rl = p.add_run(prefix)
        rl.font.size = Pt(9.2)
        rl.bold = True
        rl.font.color.rgb = RGBColor(0x33, 0x41, 0x55)
        set_run_fonts(rl)
        hl.add_highlighted_runs(p, content, font_size=9.2)

    set_table_autofit_window(tbl, col_pcts)
    enable_table_row_cant_split(tbl)


def add_bilingual_table(doc: Document, title: str, col_headers: Sequence[str], rows: List[List[str]], hl: VocabHighlighter) -> None:
    p_sub = doc.add_paragraph()
    p_sub.paragraph_format.space_before = Pt(4)
    p_sub.paragraph_format.space_after = Pt(3)
    p_sub.paragraph_format.keep_with_next = True
    rs = p_sub.add_run(title)
    rs.font.size = Pt(10.0)
    rs.bold = True
    rs.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)
    set_run_fonts(rs)

    tbl = doc.add_table(rows=1 + len(rows), cols=2)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(tbl, color=BORDER_GRAY, sz="4")
    col_pcts = [2650, 2350]

    hdr = tbl.rows[0]
    set_row_header(hdr)
    for ci, htxt in enumerate(col_headers[:2]):
        cell = hdr.cells[ci]
        set_cell_shading(cell, LIGHT_NAVY)
        set_cell_margins(cell, top=55, bottom=55, left=100, right=100)
        p = cell.paragraphs[0]
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(htxt)
        r.font.size = Pt(9.0)
        r.bold = True
        r.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)
        set_run_fonts(r)

    for ri, row_vals in enumerate(rows, start=1):
        en, cn = row_vals[0], row_vals[1]
        row = tbl.rows[ri]
        bg = "FFFFFF" if ri % 2 == 1 else BG_SOFT
        c0, c1 = row.cells[0], row.cells[1]
        for c in (c0, c1):
            set_cell_shading(c, bg)
            set_cell_margins(c, top=50, bottom=50, left=100, right=100)
            c.vertical_alignment = WD_ALIGN_VERTICAL.CENTER

        p0 = c0.paragraphs[0]
        p0.paragraph_format.space_before = Pt(0)
        p0.paragraph_format.space_after = Pt(0)
        p0.paragraph_format.line_spacing = 1.15
        hl.add_highlighted_runs(p0, en, font_size=9.5)

        p1 = c1.paragraphs[0]
        p1.paragraph_format.space_before = Pt(0)
        p1.paragraph_format.space_after = Pt(0)
        p1.paragraph_format.line_spacing = 1.15
        r1 = p1.add_run(cn)
        r1.font.size = Pt(9.0)
        r1.font.color.rgb = RGBColor(0x47, 0x55, 0x69)
        set_run_fonts(r1)

    set_table_autofit_window(tbl, col_pcts)
    enable_table_row_cant_split(tbl)




def add_chapter_heading(doc: Document, title: str) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(title)
    r.font.size = Pt(11.5)
    r.bold = True
    r.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)
    set_run_fonts(r)
    p._p.get_or_add_pPr().append(
        parse_xml(f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="6" w:space="2" w:color="{BORDER_GRAY}"/></w:pBdr>')
    )


def add_subheading(doc: Document, title: str) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(5)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(title)
    r.font.size = Pt(10.0)
    r.bold = True
    r.font.color.rgb = RGBColor(0x3A, 0x5A, 0x78)
    set_run_fonts(r)


def add_scenario_note(doc: Document, text: str, keep_next: bool = True) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.line_spacing = 1.2
    p.paragraph_format.keep_with_next = keep_next
    r = p.add_run(text)
    r.font.size = Pt(9.5)
    r.italic = True
    r.font.color.rgb = RGBColor(0x47, 0x55, 0x69)
    set_run_fonts(r)


def add_dialogue_turn(doc: Document, speaker: str, text: str, hl: VocabHighlighter) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(1.5)
    p.paragraph_format.space_after = Pt(3.0)
    p.paragraph_format.line_spacing = 1.22

    is_teacher = speaker.lower().startswith("teacher")
    sp_color = RGBColor(0x1B, 0x36, 0x5D) if is_teacher else RGBColor(0x0F, 0x76, 0x6E)
    rs = p.add_run(f"{speaker}: ")
    rs.font.size = Pt(10.0)
    rs.bold = True
    rs.font.color.rgb = sp_color
    set_run_fonts(rs)
    hl.add_highlighted_runs(p, text, font_size=10.0)


def add_vocab_appendix(doc: Document, title: str, entries: List[Dict[str, str]], hl: VocabHighlighter) -> None:
    p_hdr = doc.add_paragraph()
    p_hdr.paragraph_format.space_before = Pt(10)
    p_hdr.paragraph_format.space_after = Pt(4)
    p_hdr.paragraph_format.keep_with_next = True
    rh = p_hdr.add_run(title)
    rh.font.size = Pt(11.5)
    rh.bold = True
    rh.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)
    set_run_fonts(rh)
    p_hdr._p.get_or_add_pPr().append(
        parse_xml(f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="8" w:space="3" w:color="{NAVY}"/></w:pBdr>')
    )

    order_rank = {"green": 0, "blue": 1, "red": 2}
    sorted_entries = sorted(entries, key=lambda x: order_rank.get(x.get("tier", "green"), 9))

    tbl = doc.add_table(rows=1 + len(sorted_entries), cols=4)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(tbl, color=BORDER_GRAY, sz="4")
    col_pcts = [750, 1200, 1050, 2000]
    headers = ["难度分级", "重点词汇 / 词组 / 固定搭配", "中文释义", "课堂/拓展例句与用法提示"]

    hdr_row = tbl.rows[0]
    set_row_header(hdr_row)
    for ci, htxt in enumerate(headers):
        cell = hdr_row.cells[ci]
        set_cell_shading(cell, NAVY)
        set_cell_margins(cell, top=65, bottom=65, left=90, right=90)
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER if ci == 0 else WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(htxt)
        r.font.size = Pt(9.0)
        r.bold = True
        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        set_run_fonts(r)

    for ri, item in enumerate(sorted_entries, start=1):
        tier = item.get("tier", "green")
        if tier not in TIER_STYLES:
            tier = "green"
        st = TIER_STYLES[tier]
        row = tbl.rows[ri]
        bg = "FFFFFF" if ri % 2 == 1 else BG_SOFT

        c0 = row.cells[0]
        set_cell_shading(c0, st["fill"])
        set_cell_margins(c0, top=55, bottom=55, left=70, right=70)
        c0.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        p0 = c0.paragraphs[0]
        p0.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p0.paragraph_format.space_before = Pt(0)
        p0.paragraph_format.space_after = Pt(0)
        r0 = p0.add_run(st["label"])
        r0.font.size = Pt(8.5)
        r0.bold = True
        r0.font.color.rgb = st["rgb"]
        set_run_fonts(r0)

        c1 = row.cells[1]
        set_cell_shading(c1, bg)
        set_cell_margins(c1, top=55, bottom=55, left=90, right=90)
        c1.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        p1 = c1.paragraphs[0]
        p1.paragraph_format.space_before = Pt(0)
        p1.paragraph_format.space_after = Pt(0)
        p1.paragraph_format.line_spacing = 1.15
        r1 = p1.add_run(item.get("term", ""))
        r1.font.size = Pt(9.0)
        r1.bold = True
        r1.font.color.rgb = st["rgb"]
        set_run_fonts(r1)

        c2 = row.cells[2]
        set_cell_shading(c2, bg)
        set_cell_margins(c2, top=55, bottom=55, left=90, right=90)
        c2.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        p2 = c2.paragraphs[0]
        p2.paragraph_format.space_before = Pt(0)
        p2.paragraph_format.space_after = Pt(0)
        p2.paragraph_format.line_spacing = 1.15
        r2 = p2.add_run(item.get("meaning", ""))
        r2.font.size = Pt(9.0)
        r2.font.color.rgb = RGBColor(0x33, 0x41, 0x55)
        set_run_fonts(r2)

        c3 = row.cells[3]
        set_cell_shading(c3, bg)
        set_cell_margins(c3, top=55, bottom=55, left=90, right=90)
        c3.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        p3 = c3.paragraphs[0]
        p3.paragraph_format.space_before = Pt(0)
        p3.paragraph_format.space_after = Pt(0)
        p3.paragraph_format.line_spacing = 1.15
        hl.add_highlighted_runs(p3, item.get("example", ""), font_size=9.0)

    set_table_autofit_window(tbl, col_pcts)
    enable_table_row_cant_split(tbl)




# ── Spec-Driven Builders ──────────────────────────────────────────────────────
def build_handout_from_spec(spec: Dict[str, Any]) -> Document:
    hl = VocabHighlighter(spec.get("vocab_map", {}))
    doc = create_base_doc(spec.get("header_title", spec.get("title", "English Speaking Lesson Handout")))
    add_banner(doc, spec["title"], spec["subtitle"])
    add_spacer(doc, 4)
    add_3tier_legend(doc)
    add_spacer(doc, 4)

    add_summary_section(doc, spec["summary"], spec.get("roadmap", []), hl)

    for part in spec.get("parts", []):
        if part.get("page_break_before"):
            doc.add_page_break()
        else:
            add_spacer(doc, 5)
        add_part_banner(doc, part["tag"], part["title"], part.get("objective", ""))
        for blk in part.get("blocks", []):
            add_spacer(doc, 3)
            btype = blk.get("type", "card")
            if btype == "card":
                add_card_block(doc, blk["title"], blk.get("items", []), hl)
            elif btype == "image_card":
                add_image_card(
                    doc,
                    blk["title"],
                    blk.get("image_path", ""),
                    blk.get("items", []),
                    hl,
                    width_cm=float(blk.get("width_cm", 5.8)),
                )
            elif btype == "bilingual_table":
                add_bilingual_table(
                    doc,
                    blk["title"],
                    blk.get("headers", ["English", "中文释义"]),
                    blk.get("rows", []),
                    hl,
                )

    add_vocab_appendix(
        doc,
        spec.get("appendix_title", "附件：本课重点词汇、词组与固定搭配分级汇总表"),
        spec.get("appendix", []),
        hl,
    )
    return doc


def build_transcript_from_spec(spec: Dict[str, Any]) -> Document:
    hl = VocabHighlighter(spec.get("vocab_map", {}))
    doc = create_base_doc(spec.get("header_title", spec.get("title", "英语口语课课堂实录")))
    add_banner(doc, spec["title"], spec["subtitle"])
    add_spacer(doc, 4)

    notes = spec.get("revision_notes", [])
    if notes:
        add_callout_box(doc, "整理说明（Revision Notes）：", notes)
        add_spacer(doc, 3)

    add_3tier_legend(doc)

    for ch in spec.get("chapters", []):
        add_chapter_heading(doc, ch["heading"])
        for entry in ch.get("entries", []):
            etype = entry.get("type", "turn")
            if etype == "subheading":
                add_subheading(doc, entry["text"])
            elif etype == "note":
                add_scenario_note(doc, entry["text"], keep_next=entry.get("keep_with_next", True))
            else:
                add_dialogue_turn(doc, entry.get("speaker", "Teacher"), entry.get("text", ""), hl)

    add_vocab_appendix(
        doc,
        spec.get("appendix_title", "附录：本课重点词汇、词组与固定搭配分级复习表"),
        spec.get("appendix", []),
        hl,
    )
    return doc


def export_pdf_via_word_com(docx_path: Path, pdf_path: Path) -> None:
    import win32com.client

    word = win32com.client.DispatchEx("Word.Application")
    word.Visible = False
    word.DisplayAlerts = 0
    try:
        doc = word.Documents.Open(str(docx_path.resolve()), ReadOnly=True)
        try:
            doc.Fields.Update()
            for sec in doc.Sections:
                for hf in (sec.Headers, sec.Footers):
                    for i in range(1, hf.Count + 1):
                        hf(i).Range.Fields.Update()
            doc.ExportAsFixedFormat(
                OutputFileName=str(pdf_path.resolve()),
                ExportFormat=17,
                OpenAfterExport=False,
                OptimizeFor=0,
                CreateBookmarks=1,
            )
        finally:
            doc.Close(SaveChanges=False)
    finally:
        word.Quit()


# ── Subcommands ───────────────────────────────────────────────────────────────
def cmd_render(args: argparse.Namespace) -> int:
    spec_path = Path(args.spec)
    if not spec_path.is_file():
        print(f"Error: spec file not found: {spec_path}", file=sys.stderr)
        return 1

    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    doc_type = spec.get("type", "handout").lower()
    if doc_type == "handout":
        doc = build_handout_from_spec(spec)
    elif doc_type == "transcript":
        doc = build_transcript_from_spec(spec)
    else:
        print(f"Error: unsupported spec type '{doc_type}' (expected 'handout' or 'transcript')", file=sys.stderr)
        return 1

    out_docx = Path(args.out_docx)
    out_docx.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_docx))
    print(f"Saved DOCX: {out_docx}")

    if args.export_pdf and not args.no_pdf:
        out_pdf = out_docx.with_suffix(".pdf")
        export_pdf_via_word_com(out_docx, out_pdf)
        print(f"Exported PDF: {out_pdf}")
    return 0


def cmd_extract_pdf(args: argparse.Namespace) -> int:
    import fitz

    src = Path(args.input)
    if not src.is_file():
        print(f"Error: PDF not found: {src}", file=sys.stderr)
        return 1

    pdf = fitz.open(str(src))
    pages = [f"--- PAGE {i + 1} ---\n{pg.get_text('text')}" for i, pg in enumerate(pdf)]
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(pages), encoding="utf-8")
    print(f"Extracted {len(pdf)} pages to: {out}")
    return 0


def cmd_extract_doc(args: argparse.Namespace) -> int:
    src = Path(args.input)
    if not src.is_file():
        print(f"Error: file not found: {src}", file=sys.stderr)
        return 1

    ext = src.suffix.lower()
    if ext == ".pdf":
        return cmd_extract_pdf(args)
    if ext == ".docx":
        doc = Document(str(src))
        lines: List[str] = ["=== PARAGRAPHS ==="]
        for i, p in enumerate(doc.paragraphs):
            txt = p.text.strip()
            if txt:
                lines.append(f"[P{i}] {txt}")
        lines.append("\n=== TABLES ===")
        for ti, tbl in enumerate(doc.tables):
            lines.append(f"[T{ti}] ({len(tbl.rows)}x{len(tbl.columns)})")
            for ri, row in enumerate(tbl.rows):
                row_txt = " | ".join(c.text.strip().replace("\n", " // ") for c in row.cells)
                lines.append(f"  R{ri}: {row_txt}")
        out = Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("\n".join(lines), encoding="utf-8")
        print(f"Extracted DOCX ({len(doc.paragraphs)} paras, {len(doc.tables)} tables) to: {out}")
        return 0

    print(f"Error: unsupported file extension '{ext}' (expected .pdf or .docx)", file=sys.stderr)
    return 1


def cmd_transcribe(args: argparse.Namespace) -> int:
    import whisper

    src = Path(args.input)
    if not src.is_file():
        print(f"Error: audio file not found: {src}", file=sys.stderr)
        return 1

    model = whisper.load_model(args.model)
    result = model.transcribe(str(src), language=args.language)
    lines = []
    for seg in result.get("segments", []):
        start = seg.get("start", 0.0)
        end = seg.get("end", 0.0)
        txt = seg.get("text", "").strip()
        lines.append(f"[{start:06.1f}s - {end:06.1f}s] {txt}")

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"Transcribed {len(lines)} segments to: {out}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="English speaking lesson docs CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_render = sub.add_parser("render", help="Render handout or transcript DOCX (+ optional PDF) from JSON spec")
    p_render.add_argument("--spec", required=True, help="Path to JSON specification file")
    p_render.add_argument("--out-docx", required=True, help="Output .docx path")
    p_render.add_argument("--export-pdf", action="store_true", help="Also export .pdf via Word COM")
    p_render.add_argument("--no-pdf", action="store_true", help="Skip PDF export")
    p_render.set_defaults(func=cmd_render)

    p_ext = sub.add_parser("extract-pdf", help="Extract text from a non-standard PDF to a text file")
    p_ext.add_argument("--input", required=True, help="Input PDF path")
    p_ext.add_argument("--output", required=True, help="Output text file path")
    p_ext.set_defaults(func=cmd_extract_pdf)

    p_ed = sub.add_parser("extract-doc", help="Extract text from a non-standard Word (.docx) or PDF (.pdf) file")
    p_ed.add_argument("--input", required=True, help="Input .docx or .pdf path")
    p_ed.add_argument("--output", required=True, help="Output text file path")
    p_ed.set_defaults(func=cmd_extract_doc)

    p_tr = sub.add_parser("transcribe", help="Transcribe a class audio recording using Whisper")
    p_tr.add_argument("--input", required=True, help="Input audio file path")
    p_tr.add_argument("--output", required=True, help="Output transcript text file path")
    p_tr.add_argument("--model", default="base", help="Whisper model size (tiny/base/small/medium)")
    p_tr.add_argument("--language", default="en", help="Primary spoken language code (default: en)")
    p_tr.set_defaults(func=cmd_transcribe)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
