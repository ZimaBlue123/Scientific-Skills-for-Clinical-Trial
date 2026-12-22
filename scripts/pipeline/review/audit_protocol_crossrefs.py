#!/usr/bin/env python3
"""Verify internal cross-references (chapter/section numbers) of a protocol .docx.

Extracts all Heading paragraphs and every in-text cross-reference of the form
"N.N[.N] 章节" / "详见 N.N" / "表 N-N", then reports references that do not match
any heading number found in the document.

Usage
-----
    python scripts/audit_protocol_crossrefs.py <protocol.docx>
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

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

M11_L2_NUMS: tuple[str, ...] = (
    "1.1", "1.2", "1.3",
    "2.1", "2.2",
    "3.1", "3.2", "3.3",
    "4.1", "4.2", "4.3", "4.4", "4.5",
    "5.1", "5.2", "5.3", "5.4", "5.5", "5.6",
    "6.1", "6.2", "6.3", "6.4", "6.5", "6.6", "6.7", "6.8", "6.9", "6.10",
    "7.1", "7.2", "7.3",
    "8.1", "8.2", "8.3", "8.4", "8.5", "8.6", "8.7", "8.8",
    "9.1", "9.2", "9.3", "9.4",
    "10.1", "10.2", "10.3", "10.4", "10.5", "10.6", "10.7", "10.8", "10.9", "10.10", "10.11",
    "11.1", "11.2", "11.3", "11.4", "11.5", "11.6", "11.7", "11.8", "11.9", "11.10", "11.11", "11.12",
    "12.1", "12.2", "12.3",
)

_LEGACY_TERMS: tuple[str, ...] = ("受试者", "临床研究", "观察对象", "设盲")


def _has_outline_level(para) -> bool:
    """Return True if ``para`` has an OOXML outlineLvl (directly, via style chain, or built-in Heading)."""
    from docx.oxml.ns import qn

    style_name = (para.style.name or "") if para.style is not None else ""
    if re.match(r"^Heading\s+[1-9]$", style_name, re.IGNORECASE):
        return True

    pPr = para._element.find(qn("w:pPr"))
    if pPr is not None and pPr.find(qn("w:outlineLvl")) is not None:
        return True

    visited: set[str] = set()
    cur_style = para.style
    while cur_style is not None and cur_style.name not in visited:
        visited.add(cur_style.name or "")
        spPr = cur_style.element.find(qn("w:pPr"))
        if spPr is not None and spPr.find(qn("w:outlineLvl")) is not None:
            return True
        cur_style = getattr(cur_style, "base_style", None)
    return False


def _run_m11_checks(headings: list[tuple[str, str, bool]], body: str) -> dict[str, object]:
    """Evaluate ICH M11 skeleton, outline visibility, Sec 3<->10 mapping, and legacy terms."""
    num_to_titles: dict[str, list[str]] = {}
    missing_outline: list[str] = []
    for style, text, has_outline in headings:
        m = re.match(r"^\s*(\d+(?:\.\d+)*)\s*(.*)$", text)
        if m:
            num, title_body = m.group(1), m.group(2).strip()
            num_to_titles.setdefault(num, []).append(title_body)
            depth = len(num.split("."))
            if depth <= 3 and not has_outline:
                missing_outline.append(f"[{style}] {text}")

    missing_l1: list[str] = []
    mismatched_l1: list[dict[str, str]] = []
    for num, expected in M11_L1_SPEC.items():
        if num not in num_to_titles:
            missing_l1.append(f"{num} {expected}")
        else:
            actual = num_to_titles[num][0]
            core = expected.split("：")[-1][:4]
            if core not in actual and expected[:4] not in actual:
                mismatched_l1.append({"num": num, "expected": expected, "actual": actual})

    missing_l2 = [n for n in M11_L2_NUMS if n not in num_to_titles]

    def _sub_indices(prefix: str) -> set[str]:
        pat = re.compile(rf"^{re.escape(prefix)}\.(\d+)$")
        return {m.group(1) for k in num_to_titles if (m := pat.match(k))}

    p3_1 = _sub_indices("3.1")
    p10_4 = _sub_indices("10.4")
    p3_2 = _sub_indices("3.2")
    p10_5 = _sub_indices("10.5")

    legacy_counts = {term: body.count(term) for term in _LEGACY_TERMS if body.count(term) > 0}

    is_valid = (
        not missing_l1
        and not mismatched_l1
        and not missing_l2
        and not missing_outline
        and p3_1 == p10_4
        and p3_2 == p10_5
    )
    return {
        "m11_valid": is_valid,
        "missing_l1": missing_l1,
        "mismatched_l1": mismatched_l1,
        "missing_l2": missing_l2,
        "missing_outline_l1_l3": missing_outline,
        "sec3_vs_10_primary": {
            "sec3_1": sorted(p3_1, key=int),
            "sec10_4": sorted(p10_4, key=int),
            "in_3_only": sorted(p3_1 - p10_4, key=int),
            "in_10_only": sorted(p10_4 - p3_1, key=int),
        },
        "sec3_vs_10_secondary": {
            "sec3_2": sorted(p3_2, key=int),
            "sec10_5": sorted(p10_5, key=int),
            "in_3_only": sorted(p3_2 - p10_5, key=int),
            "in_10_only": sorted(p10_5 - p3_2, key=int),
        },
        "legacy_term_counts": legacy_counts,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verify internal cross-references (and optional ICH M11 structure) of a protocol .docx.",
    )
    parser.add_argument("protocol", help="Path to protocol .docx file")
    parser.add_argument(
        "--m11",
        action="store_true",
        help="Enable ICH M11 L1/L2 skeleton, outlineLvl, Sec 3<->10 mapping, and terminology checks.",
    )
    parser.add_argument("--json", action="store_true", help="Output results as JSON")
    args = parser.parse_args(argv)

    from docx import Document

    path = Path(args.protocol)
    if not path.is_file():
        print(f"ERROR: file not found: {path}", file=sys.stderr)
        return 2
    doc = Document(str(path))

    headings_with_outline: list[tuple[str, str, bool]] = []
    for p in doc.paragraphs:
        style = (p.style.name or "") if p.style is not None else ""
        text = p.text.strip()
        if not text:
            continue
        if style.lower().startswith("toc"):
            continue
        is_heading_style = style.lower().startswith("heading") or style.lower().startswith("标题")
        # fall back: many Chinese protocols use custom styles, detect by numbering prefix
        is_numbered = bool(re.match(r"^\d+(?:\.\d+){0,3}\s+\S", text)) and len(text) < 60
        if is_heading_style or is_numbered:
            headings_with_outline.append((style, text, _has_outline_level(p)))

    headings = [(s, t) for s, t, _ in headings_with_outline]

    # collect heading numbers
    nums = set()
    for _, text in headings:
        m = re.match(r"^\s*(\d+(?:\.\d+)*)", text)
        if m:
            nums.add(m.group(1))

    body = "\n".join(p.text for p in doc.paragraphs)
    for t in doc.tables:
        for row in t.rows:
            body += "\n" + " ".join(c.text for c in row.cells)

    defined_tables: set[str] = set()
    for p in doc.paragraphs:
        tm = re.match(r"^\s*表\s*(\d+-\d+)\b", p.text.strip())
        if tm:
            defined_tables.add(tm.group(1))

    refs = set()
    for m in re.finditer(r"(?:详见|参见|见|按照)\s*(\d+(?:\.\d+)*)\s*(?:章节|节)?", body):
        refs.add(m.group(1))
    for m in re.finditer(r"(\d+(?:\.\d+)*)\s*章节", body):
        refs.add(m.group(1))
    for m in re.finditer(r"表\s*(\d+-\d+)", body):
        refs.add(m.group(1))

    sorted_nums = sorted(nums, key=lambda s: [int(x) for x in s.split(".")])
    unresolved = sorted(r for r in refs if r not in (nums | defined_tables))
    m11_report = _run_m11_checks(headings_with_outline, body) if args.m11 else None

    if args.json:
        payload: dict[str, object] = {
            "file": path.name,
            "headings_count": len(headings),
            "heading_numbers": sorted_nums,
            "unresolved_references": unresolved,
        }
        if m11_report is not None:
            payload["m11"] = m11_report
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        if m11_report is not None and not m11_report["m11_valid"]:
            return 1
        return 0

    print("=" * 78)
    print(f"FILE: {path.name}")
    print(f"HEADINGS: {len(headings)}")
    print("=" * 78)
    for style, text in headings:
        print(f"  [{style}] {text}")

    print("\n[Cross-reference check]")
    print(f"  heading numbers found ({len(nums)}): {', '.join(sorted_nums)}")
    if unresolved:
        print(f"  UNRESOLVED references ({len(unresolved)}): {', '.join(unresolved)}")
    else:
        print("  all numeric cross-references resolve to a heading number")

    if m11_report is not None:
        print("\n[ICH M11 Structure & Alignment Check]")
        print(f"  M11 Status: {'✅ PASS' if m11_report['m11_valid'] else '❌ FAIL'}")
        print(f"  Missing L1 ({len(m11_report['missing_l1'])}): {m11_report['missing_l1']}")
        print(f"  Mismatched L1 ({len(m11_report['mismatched_l1'])}): {m11_report['mismatched_l1']}")
        print(f"  Missing L2 ({len(m11_report['missing_l2'])}): {m11_report['missing_l2']}")
        print(f"  Headings missing outlineLvl (L1-L3, {len(m11_report['missing_outline_l1_l3'])}): "
              f"{m11_report['missing_outline_l1_l3'][:10]}")
        print(f"  Sec 3.1 <-> 10.4 mapping: {m11_report['sec3_vs_10_primary']}")
        print(f"  Sec 3.2 <-> 10.5 mapping: {m11_report['sec3_vs_10_secondary']}")
        print(f"  Legacy term counts (advisory): {m11_report['legacy_term_counts']}")
        if not m11_report["m11_valid"]:
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
