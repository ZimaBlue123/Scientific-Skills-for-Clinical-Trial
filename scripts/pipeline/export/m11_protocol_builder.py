#!/usr/bin/env python3
"""Build ICH M11 (2025-11 Step 4) clinical trial protocols (.docx) and USDM-aligned JSON."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from scripts.pipeline.export.docx_builder import (
    add_bookmark,
    add_complex_field,
    add_internal_hyperlink,
    add_sdt_content_control,
    add_toc_field,
    apply_cn_en_fonts,
    configure_a4_section,
    configure_table_autofit_window,
    enable_table_header_repeat,
)

M11_L1_SPEC: dict[str, str] = {
    "1": "方案概要",
    "2": "引言",
    "3": "试验目的和相关估计目标",
    "4": "试验设计",
    "5": "试验人群",
    "6": "试验干预和合并治疗",
    "7": "试验参与者试验干预中止以及中止或退出试验",
    "8": "试验评估和程序",
    "9": "不良事件、严重不良事件、产品投诉、妊娠和产后信息以及特殊安全性情况",
    "10": "统计考虑因素",
    "11": "试验监督和其他一般考虑因素",
    "12": "附录：支持性细节",
    "13": "附录：术语和缩略语表",
    "14": "附录：参考文献",
}

M11_L2_SPEC: dict[str, list[tuple[str, str]]] = {
    "1": [("1.1", "方案摘要"), ("1.2", "试验示意图"), ("1.3", "活动时间表")],
    "2": [("2.1", "试验目的"), ("2.2", "获益和风险评估")],
    "3": [("3.1", "主要目的和相关估计目标"), ("3.2", "次要目的和相关估计目标"), ("3.3", "探索性目的")],
    "4": [
        ("4.1", "试验设计描述"),
        ("4.2", "试验设计依据"),
        ("4.3", "试验停止规则"),
        ("4.4", "试验开始和结束"),
        ("4.5", "试验结束后获得试验干预"),
    ],
    "5": [
        ("5.1", "试验人群描述和依据"),
        ("5.2", "入选标准"),
        ("5.3", "排除标准"),
        ("5.4", "避孕"),
        ("5.5", "生活方式限制"),
        ("5.6", "筛选失败和重新筛选"),
    ],
    "6": [
        ("6.1", "临床试验干预描述"),
        ("6.2", "临床试验干预剂量和方案的依据"),
        ("6.3", "临床试验干预管理"),
        ("6.4", "临床试验干预剂量调整"),
        ("6.5", "临床试验干预药物过量的管理"),
        ("6.6", "临床试验干预的制备、储存、处理和管理"),
        ("6.7", "临床试验干预分配、随机化和盲法"),
        ("6.8", "临床试验干预依从性"),
        ("6.9", "非临床试验干预描述"),
        ("6.10", "合并治疗"),
    ],
    "7": [("7.1", "个体试验参与者试验干预中止"), ("7.2", "试验参与者中止或退出试验"), ("7.3", "失访管理")],
    "8": [
        ("8.1", "试验评估和程序考虑因素"),
        ("8.2", "筛选/基线评估和程序"),
        ("8.3", "有效性评估和程序"),
        ("8.4", "安全性评估和程序"),
        ("8.5", "药代动力学"),
        ("8.6", "生物标志物"),
        ("8.7", "免疫原性评估"),
        ("8.8", "医疗资源利用与卫生经济学"),
    ],
    "9": [("9.1", "定义"), ("9.2", "收集和报告的时间和程序"), ("9.3", "妊娠和产后信息"), ("9.4", "特殊安全性情况")],
    "10": [
        ("10.1", "一般考虑因素"),
        ("10.2", "分析集"),
        ("10.3", "人口统计学和其他基线变量分析"),
        ("10.4", "与主要目的相关的分析"),
        ("10.5", "与次要目的相关的分析"),
        ("10.6", "与探索性目的相关的分析"),
        ("10.7", "安全性分析"),
        ("10.8", "其他分析"),
        ("10.9", "期中分析"),
        ("10.10", "多重性调整"),
        ("10.11", "样本量确定"),
    ],
    "11": [
        ("11.1", "监管和伦理考量"),
        ("11.2", "试验监督"),
        ("11.3", "知情同意程序"),
        ("11.4", "委员会"),
        ("11.5", "保险和赔偿"),
        ("11.6", "基于风险的质量管理"),
        ("11.7", "数据管理"),
        ("11.8", "数据保护"),
        ("11.9", "源记录"),
        ("11.10", "方案偏离"),
        ("11.11", "研究中心提前关闭"),
        ("11.12", "数据发布"),
    ],
    "12": [("12.1", "临床实验室检查"), ("12.2", "国家/地区特定差异"), ("12.3", "既往方案修正案")],
    "13": [],
    "14": [],
}

_TITLE_PAGE_FIELDS: list[tuple[str, str, str | None]] = [
    ("confidentiality_statement", "申办者保密声明", None),
    ("full_title", "完整标题", None),
    ("trial_acronym", "试验首字母缩写词", None),
    ("protocol_number", "申办者方案编号", None),
    ("original_protocol", "原始方案", "M11:C218672"),
    ("version_number", "版本号", None),
    ("version_date", "版本日期", None),
    ("amendment_number", "修正案号", None),
    ("amendment_scope", "修订范围", "M11:C218673"),
    ("investigational_product_code", "申办者的试验药物编码", None),
    ("investigational_product_name", "试验药物名称", "M11:C97054"),
    ("trial_phase", "试验分期", "M11:C48281"),
    ("short_title", "短标题", None),
    ("sponsor_name_address", "申办者名称和地址", None),
    ("regulatory_identifiers", "监管或临床试验编号", "M11:C218688"),
    ("sponsor_approval", "申办者批准", "M11:C132352"),
    ("medical_expert_contact", "医学专家联系方式", None),
]

_OVERALL_DESIGN_FIELDS: list[tuple[str, str, str | None]] = [
    ("intervention_summary", "干预", None),
    ("population_type", "人群类型", "M11:C218703"),
    ("intervention_model", "干预模式", "M11:C98746"),
    ("population_condition", "人群诊断或状况", "M11:C112038"),
    ("control_type", "对照类型", "M11:C49647"),
    ("age_range", "人群年龄", "M11:C50400"),
    ("control_description", "对照说明", None),
    ("site_distribution", "研究中心分布及地理范围", "M11:C218704"),
    ("allocation_method", "干预分配方法", "M11:C218475"),
    ("master_protocol", "主方案", "M11:C218707"),
    ("stratification", "分层", "M11:C223136"),
    ("combination_product", "药物/器械组合产品标识符", "M11:C218708"),
    ("adaptive_design", "适应性试验设计", "M11:C218706"),
    ("number_of_arms", "组数", None),
    ("blinding", "试验盲法", "M11:C49658"),
    ("blinded_roles", "盲法角色", "M11:C218709"),
    ("participant_count", "试验参与者数量", "M11:C218710"),
    ("duration_summary", "持续时间", "M11:C218715"),
    ("independent_committees", "独立委员会", "M11:C218718"),
]

_M11_CODED_ATTRIBUTES: dict[str, dict[str, str]] = {
    "original_protocol": {"c_code": "C218672", "oid": "2.16.840.1.113883.3.989.2.3.1.11"},
    "amendment_scope": {"c_code": "C218673", "oid": "2.16.840.1.113883.3.989.2.3.1.3"},
    "trial_phase": {"c_code": "C48281", "oid": "2.16.840.1.113883.3.989.2.3.1.18"},
    "population_type": {"c_code": "C218703", "oid": "2.16.840.1.113883.3.989.2.3.1.12"},
    "intervention_model": {"c_code": "C98746", "oid": "2.16.840.1.113883.3.989.2.3.1.6"},
    "control_type": {"c_code": "C49647", "oid": "2.16.840.1.113883.3.989.2.3.1.4"},
    "allocation_method": {"c_code": "C218475", "oid": "2.16.840.1.113883.3.989.2.3.1.18"},
    "site_distribution": {"c_code": "C218704", "oid": "2.16.840.1.113883.3.989.2.3.1.20"},
    "blinding": {"c_code": "C49658", "oid": "2.16.840.1.113883.3.989.2.3.1.17"},
    "blinded_roles": {"c_code": "C218709", "oid": "2.16.840.1.113883.3.989.2.3.1.16"},
    "independent_committees": {"c_code": "C218718", "oid": "2.16.840.1.113883.3.989.2.3.1.5"},
}

_INLINE_XREF_RE = re.compile(r"\[\[([^|\]]+)\|([^\]]+)\]\]")


def load_m11_manifest(path: Path | str) -> dict[str, Any]:
    """Load an M11 protocol manifest from a JSON or YAML file."""
    src = Path(path)
    raw = src.read_text(encoding="utf-8")
    if src.suffix.lower() in (".yaml", ".yml"):
        import yaml

        data = yaml.safe_load(raw)
    else:
        data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError(f"M11 manifest must be a JSON/YAML object, got {type(data).__name__}")
    return data


def _enforce_black_heading_styles(doc) -> None:
    """Ensure Normal, Title, and Heading 1-4 use pure black (#000000) font color."""
    from docx.shared import Pt, RGBColor

    apply_cn_en_fonts(doc, ("Normal", "Title", "Heading 1", "Heading 2", "Heading 3", "Heading 4", "Table Grid"))
    for name in ("Normal", "Title", "Heading 1", "Heading 2", "Heading 3", "Heading 4"):
        if name in doc.styles:
            doc.styles[name].font.color.rgb = RGBColor(0, 0, 0)
    if "Normal" in doc.styles:
        doc.styles["Normal"].font.size = Pt(12)


def _resolve_crossref_anchor(target: str) -> str:
    """Map a shorthand cross-reference target (e.g. '6.7', 'tbl:4-1') to an OOXML bookmark."""
    t = target.strip()
    if t.startswith("tbl:"):
        return f"m11_tbl_{re.sub(r'[^0-9A-Za-z_]+', '_', t[4:].strip())}"
    if t.startswith("fig:"):
        return f"m11_fig_{re.sub(r'[^0-9A-Za-z_]+', '_', t[4:].strip())}"
    if re.match(r"^\d+(?:\.\d+)*$", t):
        return f"m11_sec_{t.replace('.', '_')}"
    return f"m11_{re.sub(r'[^0-9A-Za-z_]+', '_', t)}"


def _append_inline_text(
    paragraph,
    text: str,
    *,
    bold: bool = False,
    font_size_pt: float | None = 12.0,
) -> None:
    """Append plain text and ``[[target|label]]`` internal blue cross-references to ``paragraph``."""
    from docx.shared import Pt, RGBColor

    pos = 0
    for m in _INLINE_XREF_RE.finditer(text):
        if m.start() > pos:
            run = paragraph.add_run(text[pos : m.start()])
            run.bold = bold
            if font_size_pt is not None:
                run.font.size = Pt(font_size_pt)
            run.font.color.rgb = RGBColor(0, 0, 0)
        add_internal_hyperlink(
            paragraph,
            anchor=_resolve_crossref_anchor(m.group(1)),
            text=m.group(2),
            color_hex="0000FF",
            underline=False,
        )
        pos = m.end()

    if pos < len(text) or not text:
        run = paragraph.add_run(text[pos:])
        run.bold = bold
        if font_size_pt is not None:
            run.font.size = Pt(font_size_pt)
        run.font.color.rgb = RGBColor(0, 0, 0)


def _write_cell_value(
    cell,
    text: str,
    *,
    tag: str | None = None,
    alias: str = "",
    embed_sdt: bool = True,
    bold: bool = False,
    font_size_pt: float = 10.5,
) -> None:
    """Write ``text`` into ``cell`` with optional inline ``<w:sdt>`` or ``[[target|label]]`` links."""
    para = cell.paragraphs[0]
    para.text = ""
    if embed_sdt and tag:
        add_sdt_content_control(para, tag=tag, alias=alias, text=text, bold=bold, font_size_pt=font_size_pt)
    else:
        _append_inline_text(para, text, bold=bold, font_size_pt=font_size_pt)


def _add_kv_table(
    doc,
    rows: list[tuple[str, str, str | None]],
    values: dict[str, Any],
    *,
    embed_sdt: bool = True,
    printable_dxa: int = 9071,
) -> None:
    """Create a 2-column key-value metadata table formatted to window width."""
    from docx.oxml.ns import qn

    table = doc.add_table(rows=len(rows), cols=2)
    table.style = "Table Grid"
    for r_idx, (key, label, tag) in enumerate(rows):
        raw_val = values.get(key, "不适用")
        val_str = json.dumps(raw_val, ensure_ascii=False) if isinstance(raw_val, (dict, list)) else str(raw_val)
        _write_cell_value(table.cell(r_idx, 0), label, embed_sdt=False, bold=True)
        _write_cell_value(table.cell(r_idx, 1), val_str, tag=tag, alias=label, embed_sdt=embed_sdt)
    configure_table_autofit_window(table, (1750, 3250), printable_dxa=printable_dxa, fixed_layout=False)
    for tr in table._tbl.findall(qn("w:tr")):
        tr_pr = tr.find(qn("w:trPr"))
        if tr_pr is None:
            tr_pr = tr.makeelement(qn("w:trPr"), {})
            tr.insert(0, tr_pr)
        if tr_pr.find(qn("w:cantSplit")) is None:
            tr_pr.insert(0, tr_pr.makeelement(qn("w:cantSplit"), {}))


def _add_headed_section_heading(doc, text: str, level: int, bookmark_name: str, bm_id: int) -> None:
    """Add a native Heading paragraph with an OOXML bookmark for internal cross-references."""
    para = doc.add_heading("", level=level)
    add_bookmark(para, bookmark_name=bookmark_name, text=text, bookmark_id=bm_id)


def _add_table_note(doc, note_text: str, font_size_pt: float = 10.5) -> None:
    """Add a table footnote aligned with AGENTS.md §13 (same size as table, 0.5-line before, single spacing)."""
    from docx.shared import Pt, RGBColor

    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(font_size_pt * 0.5)
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.0
    run = p.add_run(note_text)
    run.font.size = Pt(font_size_pt)
    run.font.color.rgb = RGBColor(0, 0, 0)


def _apply_smart_cant_split(table) -> None:
    """Enable w:cantSplit on rows unless a single cell is too tall for one page (AGENTS.md §10)."""
    from docx.oxml.ns import qn

    for row, tr in zip(table.rows, table._tbl.findall(qn("w:tr"))):
        max_chars = max((len(c.text.strip()) for c in row.cells), default=0)
        max_lines = max((c.text.count("\n") + 1 for c in row.cells), default=1)
        if max_chars >= 500 or max_lines >= 16:
            continue
        tr_pr = tr.find(qn("w:trPr"))
        if tr_pr is None:
            tr_pr = tr.makeelement(qn("w:trPr"), {})
            tr.insert(0, tr_pr)
        if tr_pr.find(qn("w:cantSplit")) is None:
            tr_pr.insert(0, tr_pr.makeelement(qn("w:cantSplit"), {}))


def _render_table_block(
    doc,
    spec: dict[str, Any],
    *,
    printable_dxa: int = 9071,
    bm_counter_ref: list[int],
) -> None:
    """Render a complex table with multi-row headers, merges, bookmarks, smart cantSplit, and notes."""
    from docx.shared import Pt, RGBColor

    caption = spec.get("caption")
    tbl_id = spec.get("id")
    if not tbl_id and caption:
        m = re.match(r"^\s*表\s*(\d+-\d+)\b", str(caption))
        if m:
            tbl_id = m.group(1)

    if caption:
        cap_p = doc.add_paragraph()
        cap_p.paragraph_format.keep_with_next = True
        cap_p.paragraph_format.line_spacing = 1.5
        cap_p.paragraph_format.space_before = Pt(6)
        cap_p.paragraph_format.space_after = Pt(3)
        if tbl_id:
            bm_name = _resolve_crossref_anchor(f"tbl:{tbl_id}")
            run = add_bookmark(cap_p, bm_name, text=str(caption), bookmark_id=bm_counter_ref[0])
            bm_counter_ref[0] += 1
        else:
            run = cap_p.add_run(str(caption))
        if run is not None:
            run.bold = True
            run.font.size = Pt(10.5)
            run.font.color.rgb = RGBColor(0, 0, 0)

    raw_headers = spec.get("headers", [])
    if raw_headers and isinstance(raw_headers[0], list):
        header_rows: list[list[Any]] = raw_headers
    elif raw_headers:
        header_rows = [raw_headers]
    else:
        header_rows = []
    body_rows: list[list[Any]] = spec.get("rows", [])

    ncols = max([len(r) for r in header_rows] + [len(r) for r in body_rows] + [1])
    total_rows = len(header_rows) + len(body_rows)
    if total_rows == 0:
        return

    font_size_pt = float(spec.get("font_size_pt", 10.0))
    table = doc.add_table(rows=total_rows, cols=ncols)
    table.style = "Table Grid"

    for r_idx, h_row in enumerate(header_rows):
        for c_idx in range(ncols):
            val = str(h_row[c_idx]) if c_idx < len(h_row) else ""
            _write_cell_value(table.cell(r_idx, c_idx), val, embed_sdt=False, bold=True, font_size_pt=font_size_pt)

    for b_idx, row in enumerate(body_rows):
        r_idx = len(header_rows) + b_idx
        for c_idx in range(ncols):
            val = str(row[c_idx]) if c_idx < len(row) else ""
            _write_cell_value(table.cell(r_idx, c_idx), val, embed_sdt=False, bold=False, font_size_pt=font_size_pt)

    for m_spec in spec.get("merges", []):
        if len(m_spec) != 4:
            continue
        r1, c1, r2, c2 = (int(x) for x in m_spec)
        if 0 <= r1 <= r2 < total_rows and 0 <= c1 <= c2 < ncols:
            cell_a = table.cell(r1, c1)
            cell_b = table.cell(r2, c2)
            cell_a.merge(cell_b)
            # Collapse empty paragraphs left over by horizontal/vertical cell merge
            non_empty_els = {p._p for p in cell_a.paragraphs if p.text.strip()}
            if non_empty_els:
                for p in list(cell_a.paragraphs):
                    if p._p not in non_empty_els:
                        p._element.getparent().remove(p._element)

    raw_pcts = spec.get("col_pcts")
    if isinstance(raw_pcts, list) and len(raw_pcts) == ncols and sum(raw_pcts) == 5000:
        col_pcts = [int(x) for x in raw_pcts]
    elif ncols == 1:
        col_pcts = [5000]
    else:
        first_pct = 1400 if ncols > 2 else 2000
        rem = 5000 - first_pct
        others = [rem // (ncols - 1)] * (ncols - 1)
        others[-1] += rem - sum(others)
        col_pcts = [first_pct, *others]

    configure_table_autofit_window(
        table,
        col_pcts,
        printable_dxa=printable_dxa,
        fixed_layout=bool(spec.get("fixed_layout", False)),
    )
    if header_rows:
        enable_table_header_repeat(table, header_rows=len(header_rows))
    _apply_smart_cant_split(table)

    if spec.get("note"):
        _add_table_note(doc, f"注：{spec['note']}", font_size_pt=font_size_pt)


def _render_list_block(doc, spec: dict[str, Any]) -> None:
    """Render an ordered or unordered list (up to 2 levels) with inline cross-references."""
    from docx.shared import Cm, Pt

    ordered = bool(spec.get("ordered", True))
    items = spec.get("items", [])
    for idx, item in enumerate(items, start=1):
        text = str(item.get("text", "")) if isinstance(item, dict) else str(item)
        prefix = f"{idx}. " if ordered else "• "
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Cm(0.75)
        p.paragraph_format.first_line_indent = Cm(-0.5)
        p.paragraph_format.space_after = Pt(3)
        _append_inline_text(p, f"{prefix}{text}", font_size_pt=12.0)

        if isinstance(item, dict):
            for s_idx, sub in enumerate(item.get("subitems", []), start=1):
                sub_prefix = f"({s_idx}) " if ordered else "- "
                sp = doc.add_paragraph()
                sp.paragraph_format.left_indent = Cm(1.5)
                sp.paragraph_format.first_line_indent = Cm(-0.5)
                sp.paragraph_format.space_after = Pt(2)
                _append_inline_text(sp, f"{sub_prefix}{sub}", font_size_pt=12.0)


def _render_image_block(
    doc,
    spec: dict[str, Any],
    *,
    base_dir: Path | None,
    max_width_cm: float,
    bm_counter_ref: list[int],
) -> None:
    """Insert a centered image constrained to printable width with an optional 1.5x-spaced caption."""
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Cm, Pt, RGBColor

    raw_path = Path(str(spec["path"]))
    img_path = (base_dir / raw_path).resolve() if (base_dir and not raw_path.is_absolute()) else raw_path.resolve()
    if not img_path.is_file():
        raise FileNotFoundError(f"Image file not found: {img_path}")

    caption = spec.get("caption")
    fig_id = spec.get("id")
    if not fig_id and caption:
        m = re.match(r"^\s*图\s*(\d+-\d+)\b", str(caption))
        if m:
            fig_id = m.group(1)

    width_cm = min(float(spec.get("width_cm", max_width_cm)), max_width_cm)
    pic_p = doc.add_paragraph()
    pic_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pic_p.paragraph_format.keep_with_next = bool(caption)
    pic_p.add_run().add_picture(str(img_path), width=Cm(width_cm))

    if caption:
        cap_p = doc.add_paragraph()
        cap_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        cap_p.paragraph_format.line_spacing = 1.5
        cap_p.paragraph_format.space_before = Pt(3)
        cap_p.paragraph_format.space_after = Pt(6)
        if fig_id:
            bm_name = _resolve_crossref_anchor(f"fig:{fig_id}")
            run = add_bookmark(cap_p, bm_name, text=str(caption), bookmark_id=bm_counter_ref[0])
            bm_counter_ref[0] += 1
        else:
            run = cap_p.add_run(str(caption))
        if run is not None:
            run.bold = True
            run.font.size = Pt(10.5)
            run.font.color.rgb = RGBColor(0, 0, 0)


def _render_content_blocks(
    doc,
    content: Any,
    *,
    base_dir: Path | None,
    printable_dxa: int = 9071,
    max_width_cm: float = 16.0,
    bm_counter_ref: list[int],
) -> None:
    """Render a section value (plain string or rich block list of paragraphs, headings, lists, tables, images)."""
    if content is None:
        doc.add_paragraph("不适用")
        return
    if isinstance(content, str):
        for line in content.split("\n"):
            p = doc.add_paragraph()
            _append_inline_text(p, line, font_size_pt=12.0)
        return
    if not isinstance(content, list):
        doc.add_paragraph(str(content))
        return

    for block in content:
        if isinstance(block, str):
            p = doc.add_paragraph()
            _append_inline_text(p, block, font_size_pt=12.0)
            continue
        if not isinstance(block, dict):
            continue

        btype = block.get("type", "paragraph")
        if btype == "paragraph":
            for line in str(block.get("text", "")).split("\n"):
                p = doc.add_paragraph()
                _append_inline_text(p, line, bold=bool(block.get("bold", False)), font_size_pt=12.0)
        elif btype == "heading":
            lvl = int(block.get("level", 3))
            num = str(block.get("number", "")).strip()
            title = str(block.get("title", "")).strip()
            full_h = f"{num} {title}".strip()
            bm_name = f"m11_sec_{num.replace('.', '_')}" if num else f"m11_h_{bm_counter_ref[0]}"
            _add_headed_section_heading(doc, full_h, lvl, bm_name, bm_counter_ref[0])
            bm_counter_ref[0] += 1
            if "blocks" in block:
                _render_content_blocks(
                    doc,
                    block["blocks"],
                    base_dir=base_dir,
                    printable_dxa=printable_dxa,
                    max_width_cm=max_width_cm,
                    bm_counter_ref=bm_counter_ref,
                )
        elif btype == "list":
            _render_list_block(doc, block)
        elif btype == "table":
            _render_table_block(doc, block, printable_dxa=printable_dxa, bm_counter_ref=bm_counter_ref)
        elif btype == "image":
            _render_image_block(doc, block, base_dir=base_dir, max_width_cm=max_width_cm, bm_counter_ref=bm_counter_ref)


def _render_estimand_table(doc, obj: dict[str, Any], embed_sdt: bool) -> None:
    """Render an ICH E9(R1) Estimand attribute table for an objective."""
    from docx.oxml.ns import qn

    est = obj.get("estimand", {})
    rows = [
        ("人群", str(est.get("population", "不适用")), None),
        ("治疗", str(est.get("treatment", "不适用")), None),
        ("终点", str(est.get("endpoint", obj.get("endpoint", "不适用"))), None),
        ("群体层面汇总", str(est.get("population_summary", "不适用")), None),
        ("其他伴发事件及策略", str(est.get("intercurrent_events", "不适用")), None),
    ]
    table = doc.add_table(rows=len(rows) + 1, cols=2)
    table.style = "Table Grid"
    _write_cell_value(table.cell(0, 0), "估计目标特征", embed_sdt=False, bold=True)
    _write_cell_value(table.cell(0, 1), "说明", embed_sdt=False, bold=True)
    for idx, (k, v, tag) in enumerate(rows, start=1):
        _write_cell_value(table.cell(idx, 0), k, embed_sdt=False, bold=True)
        _write_cell_value(table.cell(idx, 1), v, tag=tag, alias=k, embed_sdt=embed_sdt)
    enable_table_header_repeat(table, header_rows=1)
    configure_table_autofit_window(table, (1500, 3500), printable_dxa=9071)
    for tr in table._tbl.findall(qn("w:tr")):
        tr_pr = tr.find(qn("w:trPr"))
        if tr_pr is None:
            tr_pr = tr.makeelement(qn("w:trPr"), {})
            tr.insert(0, tr_pr)
        if tr_pr.find(qn("w:cantSplit")) is None:
            tr_pr.insert(0, tr_pr.makeelement(qn("w:cantSplit"), {}))


def _normalize_soa_tables(soa_spec: Any) -> tuple[str | None, list[dict[str, Any]]]:
    """Normalize manifest['soa'] into (optional_intro, list_of_table_specs)."""
    if isinstance(soa_spec, list):
        return None, [t for t in soa_spec if isinstance(t, dict) and t.get("headers")]
    if isinstance(soa_spec, dict):
        if "tables" in soa_spec:
            tables = [t for t in soa_spec.get("tables", []) if isinstance(t, dict) and t.get("headers")]
            return soa_spec.get("intro"), tables
        if soa_spec.get("headers"):
            return None, [soa_spec]
    return None, []


def _render_soa_tables(doc, soa_tables: list[dict[str, Any]], *, bm_counter_ref: list[int]) -> None:
    """Render one or more Schedule of Activities (SoA) tables with shared landscape sections."""
    from docx.enum.section import WD_ORIENT, WD_SECTION
    from docx.shared import Cm

    in_landscape = False
    printable_dxa = 9071

    for idx, t_spec in enumerate(soa_tables):
        want_landscape = bool(t_spec.get("landscape", True))
        if want_landscape and not in_landscape:
            l_sec = doc.add_section(WD_SECTION.NEW_PAGE)
            l_sec.orientation = WD_ORIENT.LANDSCAPE
            l_sec.page_width = Cm(29.7)
            l_sec.page_height = Cm(21.0)
            l_sec.top_margin = Cm(2.5)
            l_sec.bottom_margin = Cm(2.5)
            l_sec.left_margin = Cm(2.5)
            l_sec.right_margin = Cm(2.5)
            in_landscape = True
            printable_dxa = 14004
        elif not want_landscape and in_landscape:
            p_sec = doc.add_section(WD_SECTION.NEW_PAGE)
            p_sec.orientation = WD_ORIENT.PORTRAIT
            configure_a4_section(p_sec, margin_cm=2.5)
            in_landscape = False
            printable_dxa = 9071
        elif idx > 0:
            doc.add_page_break()

        table_spec = {"font_size_pt": 9.5, **t_spec}
        _render_table_block(doc, table_spec, printable_dxa=printable_dxa, bm_counter_ref=bm_counter_ref)

    if in_landscape:
        p_sec = doc.add_section(WD_SECTION.NEW_PAGE)
        p_sec.orientation = WD_ORIENT.PORTRAIT
        configure_a4_section(p_sec, margin_cm=2.5)


def _configure_protocol_headers_footers(doc, manifest: dict[str, Any]) -> None:
    """Apply running header (with bottom rule) and centered '第 PAGE 页 / 共 NUMPAGES 页' footer."""
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt, RGBColor

    title_meta = manifest.get("title_page", {})
    default_hdr = (
        f"{title_meta.get('protocol_number', '方案编号')}｜临床试验方案"
        f"（{title_meta.get('version_number', '')}，{title_meta.get('version_date', '')}）"
    )
    header_text = str(manifest.get("header_text") or default_hdr)

    doc.sections[0].different_first_page_header_footer = True
    for sec in doc.sections:
        sec.header.is_linked_to_previous = False
        sec.footer.is_linked_to_previous = False

        hp = sec.header.paragraphs[0]
        hp.text = ""
        p_pr = hp._p.get_or_add_pPr()
        p_bdr = OxmlElement("w:pBdr")
        bottom = OxmlElement("w:bottom")
        bottom.set(qn("w:val"), "single")
        bottom.set(qn("w:sz"), "4")
        bottom.set(qn("w:space"), "4")
        bottom.set(qn("w:color"), "000000")
        p_bdr.append(bottom)
        p_pr.insert(0, p_bdr)
        hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        hrun = hp.add_run(header_text)
        hrun.font.size = Pt(9.5)
        hrun.font.color.rgb = RGBColor(0, 0, 0)

        fp = sec.footer.paragraphs[0]
        fp.text = ""
        fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for seg in ("第 ",):
            r = fp.add_run(seg)
            r.font.size = Pt(9.5)
            r.font.color.rgb = RGBColor(0, 0, 0)
        add_complex_field(fp, " PAGE ", placeholder="1", font_size_pt=9.5)
        r_mid = fp.add_run(" 页 / 共 ")
        r_mid.font.size = Pt(9.5)
        r_mid.font.color.rgb = RGBColor(0, 0, 0)
        add_complex_field(fp, " NUMPAGES ", placeholder="1", font_size_pt=9.5)
        r_end = fp.add_run(" 页")
        r_end.font.size = Pt(9.5)
        r_end.font.color.rgb = RGBColor(0, 0, 0)


def build_m11_protocol_docx(
    manifest: dict[str, Any],
    output_path: Path | str,
    embed_sdt: bool = True,
    base_dir: Path | str | None = None,
    refresh_toc_com: bool = False,
) -> Path:
    """Assemble an ICH M11 compliant clinical trial protocol .docx from a structured manifest."""
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt, RGBColor

    doc = Document()
    configure_a4_section(doc.sections[0], margin_cm=2.5)
    _enforce_black_heading_styles(doc)

    resolved_base = Path(base_dir).resolve() if base_dir is not None else None
    title_meta = manifest.get("title_page", {})
    bm_counter_ref = [1]

    # ── Cover / Title Page (plain centered paragraph so TOC 1-3 starts cleanly at Section 1) ──
    cover_p = doc.add_paragraph()
    cover_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cover_p.paragraph_format.space_before = Pt(12)
    cover_p.paragraph_format.space_after = Pt(14)
    cover_run = cover_p.add_run(str(title_meta.get("full_title", "临床试验方案")))
    cover_run.bold = True
    cover_run.font.size = Pt(16)
    cover_run.font.color.rgb = RGBColor(0, 0, 0)

    _add_kv_table(doc, _TITLE_PAGE_FIELDS, title_meta, embed_sdt=embed_sdt)

    # ── Amendment Details ──────────────────────────────────────────────────
    doc.add_paragraph("")
    amend = manifest.get("amendment_details", {})
    is_orig = str(title_meta.get("original_protocol", "是")).strip() == "是"
    if is_orig and not amend.get("amendment_summary"):
        doc.add_paragraph("修正案详情：此方案未经修订。")
    else:
        amend_rows = [
            ("enrollment_at_approval", "申办者批准时大约入组", "M11:C218695"),
            ("primary_reason", "修订主要原因", "M11:C218696"),
            ("secondary_reason", "修订次要原因", "M11:C218697"),
            ("amendment_summary", "修正案概要", None),
            ("impact_safety_rights", "是否可能对试验参与者的安全或权益产生实质性影响", "M11:C218698"),
            ("impact_data_reliability", "是否可能对数据可靠性和稳健性产生实质性影响", "M11:C218700"),
        ]
        _add_kv_table(doc, amend_rows, amend, embed_sdt=embed_sdt)

    # ── Native Word TOC Page ───────────────────────────────────────────────
    if manifest.get("toc", True):
        doc.add_page_break()
        add_toc_field(doc, levels="1-3", heading_text="目  录", font_size_pt=12.0)

    doc.add_page_break()

    sections_data: dict[str, Any] = manifest.get("sections", {})
    extra_l2: dict[str, list[dict[str, Any]]] = manifest.get("extra_l2", {})
    overall_design: dict[str, Any] = manifest.get("overall_design", {})
    soa_intro, soa_tables = _normalize_soa_tables(manifest.get("soa", {}))
    objectives = manifest.get("objectives", {})
    primary_objs: list[dict[str, Any]] = objectives.get("primary", [])
    secondary_objs: list[dict[str, Any]] = objectives.get("secondary", [])
    exploratory_objs: list[dict[str, Any]] = objectives.get("exploratory", [])

    # ── 14 Fixed M11 Chapters ──────────────────────────────────────────────
    for l1_num, l1_title in M11_L1_SPEC.items():
        _add_headed_section_heading(doc, f"{l1_num} {l1_title}", 1, f"m11_sec_{l1_num}", bm_counter_ref[0])
        bm_counter_ref[0] += 1

        if l1_num in ("13", "14"):
            _render_content_blocks(
                doc,
                sections_data.get(l1_num, "不适用"),
                base_dir=resolved_base,
                bm_counter_ref=bm_counter_ref,
            )
            continue

        for l2_num, l2_title in M11_L2_SPEC[l1_num]:
            _add_headed_section_heading(
                doc, f"{l2_num} {l2_title}", 2, f"m11_sec_{l2_num.replace('.', '_')}", bm_counter_ref[0]
            )
            bm_counter_ref[0] += 1

            if l2_num == "1.1":
                _add_headed_section_heading(doc, "1.1.1 主要和次要目的及估计目标", 3, "m11_sec_1_1_1", bm_counter_ref[0])
                bm_counter_ref[0] += 1
                _render_content_blocks(
                    doc,
                    sections_data.get("1.1.1", "参见第 3 节试验目的和相关估计目标。"),
                    base_dir=resolved_base,
                    bm_counter_ref=bm_counter_ref,
                )

                _add_headed_section_heading(doc, "1.1.2 总体设计", 3, "m11_sec_1_1_2", bm_counter_ref[0])
                bm_counter_ref[0] += 1
                _add_kv_table(doc, _OVERALL_DESIGN_FIELDS, overall_design, embed_sdt=embed_sdt)
            elif l2_num == "1.3" and soa_tables:
                intro_val = sections_data.get("1.3") or soa_intro
                if intro_val is not None:
                    _render_content_blocks(doc, intro_val, base_dir=resolved_base, bm_counter_ref=bm_counter_ref)
                _render_soa_tables(doc, soa_tables, bm_counter_ref=bm_counter_ref)
            elif l2_num == "3.1":
                if not primary_objs:
                    doc.add_paragraph("不适用")
                for idx, obj in enumerate(primary_objs, start=1):
                    _add_headed_section_heading(doc, f"3.1.{idx} 主要目的 {idx}", 3, f"m11_sec_3_1_{idx}", bm_counter_ref[0])
                    bm_counter_ref[0] += 1
                    _render_content_blocks(doc, obj.get("statement", ""), base_dir=resolved_base, bm_counter_ref=bm_counter_ref)
                    _render_estimand_table(doc, obj, embed_sdt=embed_sdt)
            elif l2_num == "3.2":
                if not secondary_objs:
                    doc.add_paragraph("不适用")
                for idx, obj in enumerate(secondary_objs, start=1):
                    _add_headed_section_heading(doc, f"3.2.{idx} 次要目的 {idx}", 3, f"m11_sec_3_2_{idx}", bm_counter_ref[0])
                    bm_counter_ref[0] += 1
                    _render_content_blocks(doc, obj.get("statement", ""), base_dir=resolved_base, bm_counter_ref=bm_counter_ref)
                    _render_estimand_table(doc, obj, embed_sdt=embed_sdt)
            elif l2_num == "3.3":
                if not exploratory_objs:
                    doc.add_paragraph("不适用")
                for idx, obj in enumerate(exploratory_objs, start=1):
                    _add_headed_section_heading(doc, f"3.3.{idx} 探索性目的 {idx}", 3, f"m11_sec_3_3_{idx}", bm_counter_ref[0])
                    bm_counter_ref[0] += 1
                    _render_content_blocks(doc, obj.get("statement", ""), base_dir=resolved_base, bm_counter_ref=bm_counter_ref)
                    _render_estimand_table(doc, obj, embed_sdt=embed_sdt)
            elif l2_num == "10.4":
                if not primary_objs:
                    doc.add_paragraph("不适用")
                for idx, obj in enumerate(primary_objs, start=1):
                    _add_headed_section_heading(doc, f"10.4.{idx} 主要目的 {idx}", 3, f"m11_sec_10_4_{idx}", bm_counter_ref[0])
                    bm_counter_ref[0] += 1
                    stats = obj.get("statistical_analysis", {})
                    for s_i, (s_key, s_label) in enumerate(
                        [
                            ("method", "统计分析方法"),
                            ("data_handling", "与主要估计目标相关的数据处理"),
                            ("missing_data", "与主要估计目标相关的缺失数据处理"),
                            ("sensitivity", "敏感性分析"),
                            ("supplementary", "补充分析"),
                        ],
                        start=1,
                    ):
                        _add_headed_section_heading(
                            doc, f"10.4.{idx}.{s_i} {s_label}", 4, f"m11_sec_10_4_{idx}_{s_i}", bm_counter_ref[0]
                        )
                        bm_counter_ref[0] += 1
                        default_txt = "不适用" if s_i >= 4 else "详见统计分析计划（SAP）。"
                        _render_content_blocks(
                            doc, stats.get(s_key, default_txt), base_dir=resolved_base, bm_counter_ref=bm_counter_ref
                        )
            elif l2_num == "10.5":
                if not secondary_objs:
                    doc.add_paragraph("不适用")
                for idx, obj in enumerate(secondary_objs, start=1):
                    _add_headed_section_heading(doc, f"10.5.{idx} 次要目的 {idx}", 3, f"m11_sec_10_5_{idx}", bm_counter_ref[0])
                    bm_counter_ref[0] += 1
                    stats = obj.get("statistical_analysis", {})
                    for s_i, (s_key, s_label) in enumerate(
                        [
                            ("method", "统计分析方法"),
                            ("data_handling", "与次要估计目标相关的数据处理"),
                            ("missing_data", "与次要估计目标相关的缺失数据处理"),
                            ("sensitivity", "敏感性分析"),
                            ("supplementary", "补充分析"),
                        ],
                        start=1,
                    ):
                        _add_headed_section_heading(
                            doc, f"10.5.{idx}.{s_i} {s_label}", 4, f"m11_sec_10_5_{idx}_{s_i}", bm_counter_ref[0]
                        )
                        bm_counter_ref[0] += 1
                        default_txt = "不适用" if s_i >= 4 else "详见统计分析计划（SAP）。"
                        _render_content_blocks(
                            doc, stats.get(s_key, default_txt), base_dir=resolved_base, bm_counter_ref=bm_counter_ref
                        )
            else:
                _render_content_blocks(
                    doc,
                    sections_data.get(l2_num, "不适用"),
                    base_dir=resolved_base,
                    bm_counter_ref=bm_counter_ref,
                )

        # Optional appended L2 sections at the end of a parent L1 (e.g. 12.4, 12.5)
        for extra in extra_l2.get(l1_num, []):
            ex_num = str(extra.get("number", "")).strip()
            ex_title = str(extra.get("title", "")).strip()
            ex_full = f"{ex_num} {ex_title}".strip()
            ex_bm = f"m11_sec_{ex_num.replace('.', '_')}" if ex_num else f"m11_ex_{bm_counter_ref[0]}"
            _add_headed_section_heading(doc, ex_full, 2, ex_bm, bm_counter_ref[0])
            bm_counter_ref[0] += 1
            _render_content_blocks(
                doc,
                extra.get("blocks", extra.get("content", "不适用")),
                base_dir=resolved_base,
                bm_counter_ref=bm_counter_ref,
            )

    _configure_protocol_headers_footers(doc, manifest)

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out))

    if refresh_toc_com:
        from scripts.pipeline.export.update_docx_toc_fields import update_docx_toc_fields

        update_docx_toc_fields(out)

    return out


def export_m11_usdm_json(manifest: dict[str, Any], output_path: Path | str) -> Path:
    """Export a CDISC USDM 3.x-aligned electronic exchange JSON from an M11 manifest."""
    title_meta = manifest.get("title_page", {})
    overall_design = manifest.get("overall_design", {})
    objectives = manifest.get("objectives", {})
    _, soa_tables = _normalize_soa_tables(manifest.get("soa", {}))

    coded_values: dict[str, Any] = {}
    merged = {**title_meta, **overall_design}
    for key, codes in _M11_CODED_ATTRIBUTES.items():
        if key in merged:
            coded_values[key] = {
                "value": merged[key],
                "nciConceptCode": codes["c_code"],
                "ichOid": codes["oid"],
            }

    usdm_payload = {
        "usdmVersion": "3.0.0",
        "m11Version": "2025-11-19 Step 4",
        "study": {
            "name": title_meta.get("short_title", ""),
            "officialTitle": title_meta.get("full_title", ""),
            "version": title_meta.get("version_number", ""),
            "versionDate": title_meta.get("version_date", ""),
        },
        "studyIdentifiers": {
            "sponsorProtocolNumber": title_meta.get("protocol_number", ""),
            "regulatoryIdentifiers": title_meta.get("regulatory_identifiers", ""),
        },
        "studyDesign": overall_design,
        "objectives": objectives,
        "estimands": [
            {"objectiveType": otype, "index": idx, **obj.get("estimand", {})}
            for otype in ("primary", "secondary", "exploratory")
            for idx, obj in enumerate(objectives.get(otype, []), start=1)
        ],
        "scheduleOfActivities": soa_tables,
        "codedAttributes": coded_values,
    }

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(usdm_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build an ICH M11 protocol .docx and optional USDM-aligned JSON from a manifest.",
    )
    parser.add_argument("manifest", help="Path to M11 protocol manifest (.json or .yaml)")
    parser.add_argument("--docx", required=True, help="Output .docx file path")
    parser.add_argument("--usdm-json", help="Optional output CDISC USDM-aligned .json path")
    parser.add_argument("--no-sdt", action="store_true", help="Disable inline w:sdt content controls")
    parser.add_argument(
        "--refresh-toc-com",
        action="store_true",
        help="Refresh Word TOC and PAGE/NUMPAGES fields via Microsoft Word COM after export.",
    )
    args = parser.parse_args(argv)

    manifest_path = Path(args.manifest).resolve()
    manifest = load_m11_manifest(manifest_path)
    docx_out = build_m11_protocol_docx(
        manifest,
        args.docx,
        embed_sdt=not args.no_sdt,
        base_dir=manifest_path.parent,
        refresh_toc_com=args.refresh_toc_com,
    )
    print(f"Generated M11 DOCX: {docx_out}")

    if args.usdm_json:
        json_out = export_m11_usdm_json(manifest, args.usdm_json)
        print(f"Generated M11 USDM JSON: {json_out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
