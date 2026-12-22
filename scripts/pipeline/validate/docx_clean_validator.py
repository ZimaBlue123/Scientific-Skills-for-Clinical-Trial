#!/usr/bin/env python3
"""
docx_clean_validator.py
Check Word (.docx) files for "clean version" compliance.

Flags:
  (a) Red font colour
  (b) Blue font colour (hyperlinks and cross-reference fields excluded)
  (c) Yellow highlight background
  (d) Comments / annotations

Usage:
    python scripts/pipeline/validate/docx_clean_validator.py <folder_or_file> [--json]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

from docx import Document
from docx.oxml.ns import qn
from lxml import etree

# ── colour constants ────────────────────────────────────────────────────────
RED_RGBS = {
    "FF0000",
    "ff0000",
    "CC0000",
    "cc0000",
    "C00000",
    "c00000",
    "DD0000",
    "dd0000",
    "EE0000",
    "ee0000",
}

BLUE_RGBS = {
    "0000FF",
    "0000ff",
    "0563C1",
    "0563c1",
    "0070C0",
    "0070c0",
    "4472C4",
    "4472c4",
    "1F4E79",
    "1f4e79",
    "2E75B6",
    "2e75b6",
    "002060",
    "0000CC",
    "0000cc",
    "0000EE",
    "0000ee",
    "4F81BD",
    "4f81bd",
    "1155CC",
    "1155cc",
    "2F5496",
    "2f5496",
    "5B9BD5",
    "5b9bd5",
}

YELLOW_HIGHLIGHTS = {"yellow", "7"}

YELLOW_FILL_RGBS = {
    "FFFF00",
    "ffff00",
    "FFFF99",
    "ffff99",
    "FFF200",
    "fff200",
    "FFD700",
    "ffd700",
    "FFC000",
    "ffc000",
    "FFE599",
    "ffe599",
    "FEFF00",
    "feff00",
}

_M11_ANGLE_PLACEHOLDER_RE = re.compile(r"<([A-Za-z\u4e00-\u9fff#][^<>\n]{0,39})>")
_M11_CURLY_PLACEHOLDER_RE = re.compile(r"\{[^{}\n]{1,60}\}")
_M11_BRACKET_PLACEHOLDER_RE = re.compile(
    r"\[(?:"
    r"原始方案编号|修订范围|国家标识符|地区标识符|试验分期|修订的主要原因|修订的次要原因|"
    r"是/否|人群类型|干预模式|人群诊断或状况|对照类型|年龄单位|干预分配方法|主方案指标|"
    r"分层指标|药物/器械组合产品标识符|适应性试验设计指标|组数|试验盲法|盲法角色|"
    r"目标值/最大值|随机分配至试验干预组/入组|试验干预的总计划持续时间单位|"
    r"参与试验的总计划持续时间单位|非专有名称|INN|(?:输入|选择)[^\]\n]{1,30}"
    r")\]"
)
_M11_SECTION0_RE = re.compile(
    r"^0(?:\.\d+)?\s*(?:前言|模板修订历史|模板预期用途|模板惯例和一般说明|本模板中使用的缩略语)"
)


def _is_grey_shading(hex_val: str | None) -> bool:
    """Return True if ``hex_val`` is an equal-channel greyscale fill typical of template prompts."""
    if not hex_val:
        return False
    cleaned = hex_val.strip().lstrip("#").upper()
    if len(cleaned) != 6:
        return False
    try:
        r, g, b = int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16)
    except ValueError:
        return False
    return r == g == b and 0x80 <= r <= 0xF5


def _is_colour_close(hex_val: str, target_set: set[str]) -> bool:
    if not hex_val:
        return False
    cleaned = hex_val.strip().lstrip("#").upper()
    return cleaned in {v.upper() for v in target_set}


@dataclass
class Issue:
    issue_type: str
    location: str
    snippet: str


@dataclass
class FileResult:
    filepath: str
    filename: str
    is_clean: bool
    issues: list[Issue] = field(default_factory=list)


def _get_run_colour(run) -> str | None:
    rPr = run._element.find(qn("w:rPr"))
    if rPr is None:
        return None
    color_el = rPr.find(qn("w:color"))
    if color_el is None:
        return None
    val = color_el.get(qn("w:val"))
    if val and val.lower() != "auto":
        return val
    return None


def _get_run_highlight(run) -> str | None:
    rPr = run._element.find(qn("w:rPr"))
    if rPr is None:
        return None
    hl_el = rPr.find(qn("w:highlight"))
    if hl_el is None:
        return None
    return hl_el.get(qn("w:val"))


_CROSSREF_FIELD_RE = re.compile(r"\b(REF|PAGEREF|NOTEREF|HYPERLINK)\b", re.IGNORECASE)


def _run_is_in_hyperlink(run) -> bool:
    parent = run._element.getparent()
    while parent is not None:
        if parent.tag == qn("w:hyperlink"):
            return True
        parent = parent.getparent()
    return False


def _run_is_in_crossref_field(run) -> bool:
    """Return True if ``run`` is inside a Word cross-reference or hyperlink field."""
    r_el = run._element
    parent = r_el.getparent()
    while parent is not None:
        if parent.tag == qn("w:fldSimple"):
            instr = parent.get(qn("w:instr")) or ""
            if _CROSSREF_FIELD_RE.search(instr):
                return True
        if parent.tag == qn("w:p"):
            break
        parent = parent.getparent()

    if parent is None or parent.tag != qn("w:p"):
        return False

    # Walk paragraph children in document order to track complex field nesting.
    stack: list[dict[str, object]] = []
    for elem in parent.iter():
        tag = elem.tag
        if tag == qn("w:fldChar"):
            ftype = elem.get(qn("w:fldCharType"))
            if ftype == "begin":
                stack.append({"instr": [], "in_result": False})
            elif ftype == "separate" and stack:
                stack[-1]["in_result"] = True
            elif ftype == "end" and stack:
                stack.pop()
        elif tag == qn("w:instrText") and stack:
            if not stack[-1]["in_result"] and elem.text:
                instr_parts = stack[-1]["instr"]
                assert isinstance(instr_parts, list)
                instr_parts.append(elem.text)
        elif elem is r_el and stack:
            for frame in reversed(stack):
                if frame["in_result"]:
                    instr_parts = frame["instr"]
                    assert isinstance(instr_parts, list)
                    if _CROSSREF_FIELD_RE.search("".join(instr_parts)):
                        return True
    return False


def _get_run_shading_fill(run) -> str | None:
    rPr = run._element.find(qn("w:rPr"))
    if rPr is None:
        return None
    shd_el = rPr.find(qn("w:shd"))
    if shd_el is None:
        return None
    fill = shd_el.get(qn("w:fill"))
    if fill and fill.lower() not in ("auto", "ffffff", "none"):
        return fill
    return None


def _check_m11_paragraph(para_text: str, loc: str, result: FileResult) -> None:
    """Check a single paragraph for unresolved ICH M11 template markers."""
    stripped = para_text.strip()
    if not stripped:
        return
    if _M11_SECTION0_RE.match(stripped):
        result.issues.append(Issue("m11_section0_residual", loc, stripped[:60]))
    for m in _M11_ANGLE_PLACEHOLDER_RE.finditer(stripped):
        result.issues.append(Issue("m11_angle_placeholder", loc, m.group(0)[:60]))
    for m in _M11_CURLY_PLACEHOLDER_RE.finditer(stripped):
        result.issues.append(Issue("m11_curly_placeholder", loc, m.group(0)[:60]))
    for m in _M11_BRACKET_PLACEHOLDER_RE.finditer(stripped):
        result.issues.append(Issue("m11_bracket_placeholder", loc, m.group(0)[:60]))


def _check_runs_in_paragraphs(paragraphs, loc_prefix, result, m11: bool = False):
    """Shared logic for checking runs in a list of paragraphs."""
    for p_idx, para in enumerate(paragraphs, start=1):
        loc = f"{loc_prefix} Paragraph {p_idx}" if loc_prefix else f"Paragraph {p_idx}"
        if m11:
            _check_m11_paragraph(para.text, loc, result)

        for run in para.runs:
            text_snippet = run.text.strip()
            if not text_snippet:
                continue

            snippet = text_snippet[:60]

            colour = _get_run_colour(run)
            if colour and _is_colour_close(colour, RED_RGBS):
                result.issues.append(Issue("red_font", loc, snippet))

            if (
                colour
                and _is_colour_close(colour, BLUE_RGBS)
                and not (_run_is_in_hyperlink(run) or _run_is_in_crossref_field(run))
            ):
                result.issues.append(Issue("blue_font", loc, snippet))

            hl = _get_run_highlight(run)
            if hl and hl.lower() in YELLOW_HIGHLIGHTS:
                result.issues.append(Issue("yellow_highlight", loc, snippet))

            shd_fill = _get_run_shading_fill(run)
            if shd_fill and _is_colour_close(shd_fill, YELLOW_FILL_RGBS):
                result.issues.append(Issue("yellow_highlight_shading", loc, snippet))
            elif m11 and shd_fill and _is_grey_shading(shd_fill):
                result.issues.append(Issue("m11_grey_shading", loc, snippet))


def check_docx(filepath: Path, m11: bool = False) -> FileResult:
    result = FileResult(
        filepath=str(filepath),
        filename=filepath.name,
        is_clean=True,
    )

    try:
        doc = Document(str(filepath))
    except Exception as exc:
        result.issues.append(Issue("error", "N/A", f"Cannot open file: {exc}"))
        result.is_clean = False
        return result

    # 1. Check body paragraphs
    _check_runs_in_paragraphs(doc.paragraphs, "", result, m11=m11)

    # 2. Check tables
    for t_idx, table in enumerate(doc.tables, start=1):
        for r_idx, row in enumerate(table.rows, start=1):
            for c_idx, cell in enumerate(row.cells, start=1):
                loc_prefix = f"Table {t_idx} Row {r_idx} Cell {c_idx}"
                _check_runs_in_paragraphs(cell.paragraphs, loc_prefix, result, m11=m11)

    # 3. Check headers and footers
    for section in doc.sections:
        for hf_name, hf in [
            ("Header", section.header),
            ("Footer", section.footer),
        ]:
            if hf and hf.is_linked_to_previous is False:
                _check_runs_in_paragraphs(hf.paragraphs, hf_name, result, m11=m11)

    # 4. Check comments
    import zipfile

    try:
        with zipfile.ZipFile(str(filepath), "r") as zf:
            if "word/comments.xml" in zf.namelist():
                comments_xml = zf.read("word/comments.xml")
                tree = etree.fromstring(comments_xml)
                ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
                comments = tree.findall(".//w:comment", ns)
                for i, comment in enumerate(comments, start=1):
                    author = comment.get(qn("w:author"), "Unknown")
                    texts = comment.findall(".//w:t", ns)
                    comment_text = "".join(t.text or "" for t in texts).strip()
                    snippet = comment_text[:80] if comment_text else "(empty)"
                    result.issues.append(Issue("comment", f"Comment {i} by {author}", snippet))
    except Exception as exc:
        result.issues.append(Issue("warning", "comments.xml", f"Skipped comment inspection: {exc}"))

    result.is_clean = len(result.issues) == 0
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Check .docx files for clean-version compliance.",
    )
    parser.add_argument("target", help="File or folder to check")
    parser.add_argument("--json", action="store_true", help="Output as JSON")
    parser.add_argument(
        "--m11",
        action="store_true",
        help="Enable ICH M11 protocol finalization checks (placeholders, grey shading, Section 0).",
    )
    args = parser.parse_args(argv)

    target = Path(args.target)
    if not target.exists():
        print(f"ERROR: path not found: {target}", file=sys.stderr)
        return 1

    files: list[Path] = []
    if target.is_file():
        files.append(target)
    else:
        for root, _dirs, fnames in os.walk(target):
            for fn in sorted(fnames):
                if fn.lower().endswith(".docx") and not fn.startswith("~$"):
                    files.append(Path(root) / fn)

    if not files:
        print("No .docx files found.", file=sys.stderr)
        return 1

    results: list[FileResult] = []
    for f in files:
        print(f"Checking: {f.name} ...", file=sys.stderr)
        results.append(check_docx(f, m11=args.m11))

    if args.json:
        print(json.dumps([asdict(r) for r in results], ensure_ascii=False, indent=2))
    else:
        for r in results:
            status = "✅ CLEAN" if r.is_clean else "❌ NOT CLEAN"
            print(f"\n{'=' * 78}")
            print(f"  {status}  {r.filename}")
            print(f"  Path: {r.filepath}")
            if r.issues:
                print(f"  Issues found: {len(r.issues)}")
                for issue in r.issues:
                    print(f"    [{issue.issue_type}] {issue.location}")
                    print(f'      "{issue.snippet}"')
            print(f"{'=' * 78}")

        clean_count = sum(1 for r in results if r.is_clean)
        dirty_count = len(results) - clean_count
        print(
            f"\n--- Summary: {len(results)} files checked, "
            f"{clean_count} clean, {dirty_count} not clean ---"
        )

    return 0


if __name__ == "__main__":
    sys.exit(main())
