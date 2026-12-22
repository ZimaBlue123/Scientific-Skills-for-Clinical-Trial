"""DOCX export utilities."""

from __future__ import annotations

import copy
import logging
import re
import zipfile
from collections.abc import Iterable, Sequence
from pathlib import Path

logger = logging.getLogger(__name__)

_ASCII_FONT = "Times New Roman"
_EAST_ASIA_FONT = "宋体"
_TARGET_STYLES = (
    "Normal",
    "Title",
    "Heading 1",
    "Heading 2",
    "Heading 3",
    "Table Grid",
)


def apply_cn_en_fonts(doc, styles: Iterable[str] | None = None) -> int:
    """Enforce document-wide fonts: Times New Roman for English, 宋体 for Chinese."""
    from docx.oxml.ns import qn

    target_styles = list(styles) if styles is not None else _TARGET_STYLES
    updated = 0

    styles_dict = getattr(doc, "styles", None)
    if styles_dict is None:
        return 0

    for style_name in target_styles:
        if style_name not in styles_dict:
            continue
        try:
            style = styles_dict[style_name]
            font = style.font
            font.name = _ASCII_FONT

            rpr = style.element.get_or_add_rPr()
            rfonts = rpr.get_or_add_rFonts()
            rfonts.set(qn("w:ascii"), _ASCII_FONT)
            rfonts.set(qn("w:hAnsi"), _ASCII_FONT)
            rfonts.set(qn("w:eastAsia"), _EAST_ASIA_FONT)
            rfonts.set(qn("w:cs"), _ASCII_FONT)
            updated += 1
        except (KeyError, ValueError):
            # Styles that expose no rPr/rFonts element cannot be patched; skip quietly
            # but keep a trace so silent font regressions stay diagnosable.
            logger.debug("Skipping font patch for style %r: no rPr/rFonts element", style_name)

    return updated


def create_clinical_docx(output_path: Path | str, content: str) -> None:
    """Create a basic clinical DOCX report with standard fonts."""
    from docx import Document

    doc = Document()
    apply_cn_en_fonts(doc)

    for line in content.split("\n"):
        if line.startswith("# "):
            doc.add_heading(line[2:], level=1)
        elif line.startswith("## "):
            doc.add_heading(line[3:], level=2)
        else:
            doc.add_paragraph(line)

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out))
    logger.info(f"Created DOCX at {out}")


_COMMENT_PARTS = (
    "word/comments.xml",
    "word/commentsExtended.xml",
    "word/commentsIds.xml",
    "word/people.xml",
)
_COMMENT_RUN_RE = re.compile(
    r"<w:r(?:\s[^>]*)?>(?:(?!</w:r>).)*?<w:commentReference[^>]*/>(?:(?!</w:r>).)*?</w:r>",
    re.S,
)


def strip_docx_comments(src_path: Path | str, out_path: Path | str | None = None) -> int:
    """Remove all comment parts and in-body comment range markers at the OOXML string level.

    Operates on raw XML text rather than ElementTree round-tripping so original namespace
    prefixes (e.g. ``w14``, ``w15``, ``wp14`` referenced by ``mc:Ignorable``) remain intact.
    Returns the total number of ``<w:commentReference>`` runs stripped.
    """
    src = Path(src_path)
    dst = Path(out_path) if out_path is not None else src
    with zipfile.ZipFile(src) as zin:
        names = zin.namelist()
        data = {n: zin.read(n) for n in names}

    drop = {n for n in names if n in _COMMENT_PARTS}
    removed_runs = 0

    for part in ("word/document.xml", "word/footnotes.xml", "word/endnotes.xml"):
        if part not in data:
            continue
        xml = data[part].decode("utf-8")
        removed_runs += len(_COMMENT_RUN_RE.findall(xml))
        xml = _COMMENT_RUN_RE.sub("", xml)
        xml = re.sub(r"<w:commentRangeStart[^>]*/>", "", xml)
        xml = re.sub(r"<w:commentRangeEnd[^>]*/>", "", xml)
        data[part] = xml.encode("utf-8")

    rels = "word/_rels/document.xml.rels"
    if rels in data:
        xml = data[rels].decode("utf-8")
        data[rels] = re.sub(
            r"<Relationship\b[^>]*/>",
            lambda m: "" if re.search(r"(comments|people)", m.group(0), re.I) else m.group(0),
            xml,
        ).encode("utf-8")

    ct = "[Content_Types].xml"
    if ct in data:
        xml = data[ct].decode("utf-8")
        data[ct] = re.sub(
            r"<Override\b[^>]*/>",
            lambda m: (
                ""
                if re.search(
                    r"/word/(comments|commentsExtended|commentsIds|people)\.xml",
                    m.group(0),
                    re.I,
                )
                else m.group(0)
            ),
            xml,
        ).encode("utf-8")

    dst.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
        ordered = ["[Content_Types].xml"] + [x for x in data if x != "[Content_Types].xml"]
        for n in ordered:
            if n in drop or n not in data:
                continue
            zout.writestr(n, data[n])

    return removed_runs


def _first_run_rpr(cell):
    """Return a deep copy of the first run ``w:rPr`` element inside ``cell``, if any."""
    for p in cell.paragraphs:
        for r in p.runs:
            if r._element.rPr is not None:
                return copy.deepcopy(r._element.rPr)
    return None


def _apply_run_rpr(run, rpr) -> None:
    if rpr is None:
        return
    old = run._element.rPr
    if old is not None:
        run._element.remove(old)
    run._element.insert(0, copy.deepcopy(rpr))


def set_para_text_preserving_rpr(paragraph, text: str, rpr=None) -> None:
    """Replace paragraph text while preserving ``w:pPr`` and applying ``rpr``."""
    from docx.oxml.ns import qn

    if rpr is None:
        for r in paragraph.runs:
            if r._element.rPr is not None:
                rpr = copy.deepcopy(r._element.rPr)
                break
    p_el = paragraph._element
    for child in list(p_el):
        if child.tag != qn("w:pPr"):
            p_el.remove(child)
    run = paragraph.add_run(text)
    _apply_run_rpr(run, rpr)


def set_cell_single_text(cell, text: str) -> None:
    """Collapse a table cell to one paragraph containing ``text``, preserving first-run rPr."""
    rpr = _first_run_rpr(cell)
    par = cell.paragraphs[0]
    set_para_text_preserving_rpr(par, text, rpr)
    for extra in cell.paragraphs[1:]:
        parent = extra._element.getparent()
        if parent is not None:
            parent.remove(extra._element)


def enable_table_row_cant_split(table) -> int:
    """Prevent table rows from splitting across page breaks; return rows updated."""
    from docx.oxml.ns import qn

    updated = 0
    for tr in table._tbl.findall(qn("w:tr")):
        tr_pr = tr.find(qn("w:trPr"))
        if tr_pr is None:
            tr_pr = tr.makeelement(qn("w:trPr"), {})
            tr.insert(0, tr_pr)
        if tr_pr.find(qn("w:cantSplit")) is None:
            tr_pr.insert(0, tr_pr.makeelement(qn("w:cantSplit"), {}))
            updated += 1
    return updated


def configure_a4_section(section, margin_cm: float = 2.5) -> None:
    """Configure a DOCX section to A4 (21.0 x 29.7 cm) with uniform margins."""
    from docx.shared import Cm

    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    margin = Cm(margin_cm)
    section.top_margin = margin
    section.bottom_margin = margin
    section.left_margin = margin
    section.right_margin = margin


def enable_table_header_repeat(table, header_rows: int = 1) -> int:
    """Add ``w:tblHeader`` to the first ``header_rows`` rows; return rows updated."""
    from docx.oxml.ns import qn

    updated = 0
    for tr in table._tbl.findall(qn("w:tr"))[: max(0, header_rows)]:
        tr_pr = tr.find(qn("w:trPr"))
        if tr_pr is None:
            tr_pr = tr.makeelement(qn("w:trPr"), {})
            tr.insert(0, tr_pr)
        if tr_pr.find(qn("w:tblHeader")) is None:
            tr_pr.insert(0, tr_pr.makeelement(qn("w:tblHeader"), {}))
            updated += 1
    return updated


def configure_table_autofit_window(
    table,
    col_pcts: Sequence[int],
    printable_dxa: int = 9071,
    fixed_layout: bool = False,
) -> None:
    """Configure a table to 100% printable window width (5000 pct) with aligned tblGrid."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    if sum(col_pcts) != 5000:
        raise ValueError(f"col_pcts must sum to 5000 (100% pct), got {sum(col_pcts)}")

    tbl = table._tbl
    tbl_pr = tbl.tblPr
    if tbl_pr is None:
        tbl_pr = OxmlElement("w:tblPr")
        tbl.insert(0, tbl_pr)

    for tag in ("w:tblW", "w:tblInd", "w:tblLayout"):
        for existing in tbl_pr.findall(qn(tag)):
            tbl_pr.remove(existing)

    tbl_w = OxmlElement("w:tblW")
    tbl_w.set(qn("w:w"), "5000")
    tbl_w.set(qn("w:type"), "pct")
    tbl_pr.append(tbl_w)

    tbl_ind = OxmlElement("w:tblInd")
    tbl_ind.set(qn("w:w"), "0")
    tbl_ind.set(qn("w:type"), "dxa")
    tbl_pr.append(tbl_ind)

    tbl_layout = OxmlElement("w:tblLayout")
    tbl_layout.set(qn("w:type"), "fixed" if fixed_layout else "autofit")
    tbl_pr.append(tbl_layout)

    old_grid = tbl.find(qn("w:tblGrid"))
    if old_grid is not None:
        tbl.remove(old_grid)
    new_grid = OxmlElement("w:tblGrid")
    col_dxa = [round(printable_dxa * pct / 5000) for pct in col_pcts]
    if col_dxa:
        col_dxa[-1] += printable_dxa - sum(col_dxa)
    for w_dxa in col_dxa:
        grid_col = OxmlElement("w:gridCol")
        grid_col.set(qn("w:w"), str(w_dxa))
        new_grid.append(grid_col)
    tbl_pr.addnext(new_grid)

    for tr in tbl.findall(qn("w:tr")):
        tcs = tr.findall(qn("w:tc"))
        if len(tcs) != len(col_pcts):
            continue
        for tc, pct in zip(tcs, col_pcts, strict=True):
            tc_pr = tc.find(qn("w:tcPr"))
            if tc_pr is None:
                tc_pr = OxmlElement("w:tcPr")
                tc.insert(0, tc_pr)
            for existing in tc_pr.findall(qn("w:tcW")):
                tc_pr.remove(existing)
            tc_w = OxmlElement("w:tcW")
            tc_w.set(qn("w:w"), str(pct))
            tc_w.set(qn("w:type"), "pct")
            tc_pr.append(tc_w)


def add_hyperlink(
    paragraph,
    url: str,
    text: str,
    color_hex: str = "0000FF",
    underline: bool = True,
):
    """Append an external OOXML ``<w:hyperlink>`` to ``paragraph`` and return it."""
    from docx.opc.constants import RELATIONSHIP_TYPE as RT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    part = paragraph.part
    r_id = part.relate_to(url, RT.HYPERLINK, is_external=True)

    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), r_id)

    new_run = OxmlElement("w:r")
    r_pr = OxmlElement("w:rPr")

    r_fonts = OxmlElement("w:rFonts")
    r_fonts.set(qn("w:ascii"), _ASCII_FONT)
    r_fonts.set(qn("w:hAnsi"), _ASCII_FONT)
    r_fonts.set(qn("w:eastAsia"), _EAST_ASIA_FONT)
    r_fonts.set(qn("w:cs"), _ASCII_FONT)
    r_pr.append(r_fonts)

    clr = OxmlElement("w:color")
    clr.set(qn("w:val"), color_hex.lstrip("#").upper())
    r_pr.append(clr)

    if underline:
        u = OxmlElement("w:u")
        u.set(qn("w:val"), "single")
        r_pr.append(u)

    new_run.append(r_pr)
    t = OxmlElement("w:t")
    t.text = text
    new_run.append(t)
    hyperlink.append(new_run)
    paragraph._p.append(hyperlink)
    return hyperlink


def format_structured_comment_body(points: Sequence[str], bullet: str = "• ") -> str:
    """Format multi-point Word review comments with one bulleted line per point."""
    cleaned: list[str] = []
    for raw in points:
        item = str(raw).strip()
        if not item:
            continue
        if len(points) > 1 and not item.startswith((bullet.strip(), "-", "*", "•")):
            cleaned.append(f"{bullet}{item}")
        else:
            cleaned.append(item)
    return "\n".join(cleaned)


def add_bookmark(
    paragraph,
    bookmark_name: str,
    text: str | None = None,
    bookmark_id: int = 1,
):
    """Insert an OOXML bookmark (``w:bookmarkStart`` / ``w:bookmarkEnd``) into ``paragraph``."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    start = OxmlElement("w:bookmarkStart")
    start.set(qn("w:id"), str(bookmark_id))
    start.set(qn("w:name"), bookmark_name)
    paragraph._p.append(start)

    run = paragraph.add_run(text) if text is not None else None

    end = OxmlElement("w:bookmarkEnd")
    end.set(qn("w:id"), str(bookmark_id))
    paragraph._p.append(end)
    return run


def add_internal_hyperlink(
    paragraph,
    anchor: str,
    text: str,
    color_hex: str = "0000FF",
    underline: bool = False,
    superscript: bool = False,
):
    """Append an internal OOXML ``<w:hyperlink w:anchor=...>`` cross-reference to ``paragraph``."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("w:anchor"), anchor)
    hyperlink.set(qn("w:history"), "1")

    new_run = OxmlElement("w:r")
    r_pr = OxmlElement("w:rPr")

    r_fonts = OxmlElement("w:rFonts")
    r_fonts.set(qn("w:ascii"), _ASCII_FONT)
    r_fonts.set(qn("w:hAnsi"), _ASCII_FONT)
    r_fonts.set(qn("w:eastAsia"), _EAST_ASIA_FONT)
    r_fonts.set(qn("w:cs"), _ASCII_FONT)
    r_pr.append(r_fonts)

    clr = OxmlElement("w:color")
    clr.set(qn("w:val"), color_hex.lstrip("#").upper())
    r_pr.append(clr)

    if underline:
        u = OxmlElement("w:u")
        u.set(qn("w:val"), "single")
        r_pr.append(u)

    if superscript:
        vert = OxmlElement("w:vertAlign")
        vert.set(qn("w:val"), "superscript")
        r_pr.append(vert)

    new_run.append(r_pr)
    t = OxmlElement("w:t")
    t.text = text
    new_run.append(t)
    hyperlink.append(new_run)
    paragraph._p.append(hyperlink)
    return hyperlink


def add_sdt_content_control(
    paragraph,
    tag: str,
    alias: str,
    text: str,
    bold: bool = False,
    font_size_pt: float | None = None,
):
    """Append an inline OOXML ``<w:sdt>`` content control with SimSun/Times New Roman styling."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    sdt = OxmlElement("w:sdt")
    sdt_pr = OxmlElement("w:sdtPr")

    w_alias = OxmlElement("w:alias")
    w_alias.set(qn("w:val"), alias)
    sdt_pr.append(w_alias)

    w_tag = OxmlElement("w:tag")
    w_tag.set(qn("w:val"), tag)
    sdt_pr.append(w_tag)

    sdt_pr.append(OxmlElement("w:text"))
    sdt.append(sdt_pr)

    sdt_content = OxmlElement("w:sdtContent")
    new_run = OxmlElement("w:r")
    r_pr = OxmlElement("w:rPr")

    r_fonts = OxmlElement("w:rFonts")
    r_fonts.set(qn("w:ascii"), _ASCII_FONT)
    r_fonts.set(qn("w:hAnsi"), _ASCII_FONT)
    r_fonts.set(qn("w:eastAsia"), _EAST_ASIA_FONT)
    r_fonts.set(qn("w:cs"), _ASCII_FONT)
    r_pr.append(r_fonts)

    clr = OxmlElement("w:color")
    clr.set(qn("w:val"), "000000")
    r_pr.append(clr)

    if bold:
        r_pr.append(OxmlElement("w:b"))

    if font_size_pt is not None:
        half_pts = str(int(round(font_size_pt * 2)))
        sz = OxmlElement("w:sz")
        sz.set(qn("w:val"), half_pts)
        sz_cs = OxmlElement("w:szCs")
        sz_cs.set(qn("w:val"), half_pts)
        r_pr.append(sz)
        r_pr.append(sz_cs)

    new_run.append(r_pr)
    t = OxmlElement("w:t")
    t.set(qn("xml:space"), "preserve")
    t.text = text
    new_run.append(t)

    sdt_content.append(new_run)
    sdt.append(sdt_content)
    paragraph._p.append(sdt)
    return sdt


def enable_auto_update_fields(doc) -> None:
    """Ensure Word refreshes TOC/PAGE fields on open by setting ``w:updateFields``."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    settings_el = doc.settings.element
    existing = settings_el.find(qn("w:updateFields"))
    if existing is None:
        existing = OxmlElement("w:updateFields")
        settings_el.append(existing)
    existing.set(qn("w:val"), "true")


def add_complex_field(
    paragraph,
    instr: str,
    placeholder: str = "",
    font_size_pt: float | None = None,
    bold: bool = False,
):
    """Append a 3-part OOXML complex field (begin / instrText / separate / placeholder / end)."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    def _make_rpr() -> OxmlElement:
        r_pr = OxmlElement("w:rPr")
        r_fonts = OxmlElement("w:rFonts")
        r_fonts.set(qn("w:ascii"), _ASCII_FONT)
        r_fonts.set(qn("w:hAnsi"), _ASCII_FONT)
        r_fonts.set(qn("w:eastAsia"), _EAST_ASIA_FONT)
        r_fonts.set(qn("w:cs"), _ASCII_FONT)
        r_pr.append(r_fonts)

        clr = OxmlElement("w:color")
        clr.set(qn("w:val"), "000000")
        r_pr.append(clr)

        if bold:
            r_pr.append(OxmlElement("w:b"))

        if font_size_pt is not None:
            half_pts = str(int(round(font_size_pt * 2)))
            sz = OxmlElement("w:sz")
            sz.set(qn("w:val"), half_pts)
            sz_cs = OxmlElement("w:szCs")
            sz_cs.set(qn("w:val"), half_pts)
            r_pr.append(sz)
            r_pr.append(sz_cs)
        return r_pr

    for ftype in ("begin", "separate", "end"):
        if ftype == "separate":
            r_instr = OxmlElement("w:r")
            r_instr.append(_make_rpr())
            instr_el = OxmlElement("w:instrText")
            instr_el.set(qn("xml:space"), "preserve")
            instr_el.text = instr
            r_instr.append(instr_el)
            paragraph._p.append(r_instr)

        if ftype == "end" and placeholder:
            r_val = OxmlElement("w:r")
            r_val.append(_make_rpr())
            t_el = OxmlElement("w:t")
            t_el.set(qn("xml:space"), "preserve")
            t_el.text = placeholder
            r_val.append(t_el)
            paragraph._p.append(r_val)

        r_fc = OxmlElement("w:r")
        r_fc.append(_make_rpr())
        fc = OxmlElement("w:fldChar")
        fc.set(qn("w:fldCharType"), ftype)
        if ftype == "begin":
            fc.set(qn("w:dirty"), "true")
        r_fc.append(fc)
        paragraph._p.append(r_fc)


def add_toc_field(
    doc,
    levels: str = "1-3",
    heading_text: str | None = "目录",
    font_size_pt: float = 12.0,
) -> None:
    """Insert an OOXML Table of Contents field without polluting Heading 1-3 outline."""
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt, RGBColor

    if heading_text:
        hp = doc.add_paragraph()
        hp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        hp.paragraph_format.space_before = Pt(6)
        hp.paragraph_format.space_after = Pt(12)
        hrun = hp.add_run(heading_text)
        hrun.bold = True
        hrun.font.size = Pt(14)
        hrun.font.color.rgb = RGBColor(0, 0, 0)

    toc_p = doc.add_paragraph()
    add_complex_field(
        toc_p,
        instr=f' TOC \\o "{levels}" \\h \\z \\u ',
        placeholder="（请在 Word 中右键“更新域”或使用 --refresh-toc-com 生成页码）",
        font_size_pt=font_size_pt,
    )
    enable_auto_update_fields(doc)


__all__ = [
    "create_clinical_docx",
    "apply_cn_en_fonts",
    "strip_docx_comments",
    "set_para_text_preserving_rpr",
    "set_cell_single_text",
    "enable_table_row_cant_split",
    "configure_a4_section",
    "enable_table_header_repeat",
    "configure_table_autofit_window",
    "add_hyperlink",
    "format_structured_comment_body",
    "add_bookmark",
    "add_internal_hyperlink",
    "add_sdt_content_control",
    "enable_auto_update_fields",
    "add_complex_field",
    "add_toc_field",
]
