#!/usr/bin/env python3
"""Convert Markdown articles into WeChat Official Account-ready HTML.

Supports all 5 built-in WeChat editorial themes
(defaulting to "Claude 书卷"), with an interactive theme switcher in the
generated HTML and a separated plain-text title box so the user can paste
the title directly into the WeChat title field and copy the formatted body
into the article editor without extra cutting or reformatting.
"""

from __future__ import annotations

import argparse
import html
import re
from pathlib import Path

THEME_ORDER = ["claude", "minimal", "warm", "tech", "retro"]

THEMES: dict[str, dict[str, object]] = {
    "claude": {
        "name": "Claude 书卷",
        "bg": "#FAF9F6",
        "ink": "#3D2E20",
        "brand": "#C96442",
        "brand_soft": "#F5E3D7",
        "quote_bg": "#FAF3EB",
        "quote_ink": "#6B5D4F",
        "hair": "#EAE3D4",
        "font_family": "'PingFang SC', 'Songti SC', 'Source Han Serif SC', 'Noto Serif CJK SC', serif",
        "mono_family": "'SF Mono', 'JetBrains Mono', Menlo, Consolas, monospace",
        "h2_preset": "leftbar",
        "h3_preset": "underline",
        "h4_preset": "caret",
        "p_line_height": 1.85,
        "p_letter_spacing": 0.3,
        "p_indent": False,
        "ul_marker": "◆",
        "ol_style": "arabic",
        "hr_text": "◆ ◆ ◆",
        "table_style": "softbg",
        "bold_color": "#3D2E20",
        "italic_color": "#6B5D4F",
    },
    "minimal": {
        "name": "极简黑白",
        "bg": "#FFFFFF",
        "ink": "#1A1A1A",
        "brand": "#1A1A1A",
        "brand_soft": "#F0F0F0",
        "quote_bg": "#FAFAFA",
        "quote_ink": "#555555",
        "hair": "#E5E5E5",
        "font_family": "-apple-system, BlinkMacSystemFont, 'PingFang SC', 'Helvetica Neue', sans-serif",
        "mono_family": "'SF Mono', 'JetBrains Mono', Menlo, Consolas, monospace",
        "h2_preset": "underline",
        "h3_preset": "plain",
        "h4_preset": "plain",
        "p_line_height": 1.8,
        "p_letter_spacing": 0.2,
        "p_indent": False,
        "ul_marker": "—",
        "ol_style": "arabic",
        "hr_text": "· · ·",
        "table_style": "borderless",
        "bold_color": "#000000",
        "italic_color": "#555555",
    },
    "warm": {
        "name": "暖调咖啡",
        "bg": "#FBF6EE",
        "ink": "#4A3728",
        "brand": "#B87333",
        "brand_soft": "#F5E0C3",
        "quote_bg": "#F5E9D4",
        "quote_ink": "#6A4A2A",
        "hair": "#EADBC4",
        "font_family": "'PingFang SC', 'Songti SC', 'Source Han Serif SC', 'Noto Serif CJK SC', serif",
        "mono_family": "'SF Mono', 'JetBrains Mono', Menlo, Consolas, monospace",
        "h2_preset": "pillsoft",
        "h3_preset": "labelbg",
        "h4_preset": "dot",
        "p_line_height": 1.9,
        "p_letter_spacing": 0.4,
        "p_indent": False,
        "ul_marker": "❀",
        "ol_style": "circled",
        "hr_text": "❧ ❧ ❧",
        "table_style": "softbg",
        "bold_color": "#B87333",
        "italic_color": "#6A4A2A",
    },
    "tech": {
        "name": "科技蓝",
        "bg": "#FFFFFF",
        "ink": "#1E293B",
        "brand": "#2563EB",
        "brand_soft": "#DBEAFE",
        "quote_bg": "#DBEAFE",
        "quote_ink": "#1E3A8A",
        "hair": "#E2E8F0",
        "font_family": "-apple-system, BlinkMacSystemFont, 'PingFang SC', 'Helvetica Neue', sans-serif",
        "mono_family": "'SF Mono', 'JetBrains Mono', Menlo, Consolas, monospace",
        "h2_preset": "leftbar",
        "h3_preset": "arrow",
        "h4_preset": "square",
        "p_line_height": 1.8,
        "p_letter_spacing": 0.2,
        "p_indent": False,
        "ul_marker": "▸",
        "ol_style": "square",
        "hr_text": "━━━",
        "table_style": "zebra",
        "bold_color": "#1E293B",
        "italic_color": "#475569",
    },
    "retro": {
        "name": "文艺复古",
        "bg": "#F4EFE3",
        "ink": "#3A2E1F",
        "brand": "#7A3B2E",
        "brand_soft": "#E8D9C0",
        "quote_bg": "#EEE5D0",
        "quote_ink": "#3A2E1F",
        "hair": "#DDD0B8",
        "font_family": "'FangSong', 'STFangsong', '仿宋', 'PingFang SC', serif",
        "mono_family": "'SF Mono', 'JetBrains Mono', Menlo, Consolas, monospace",
        "h2_preset": "ink-verse",
        "h3_preset": "ink-couplet",
        "h4_preset": "plain",
        "p_line_height": 1.95,
        "p_letter_spacing": 0.5,
        "p_indent": True,
        "ul_marker": "❦",
        "ol_style": "chinese",
        "hr_text": "❖ ❖ ❖",
        "table_style": "outerframe",
        "bold_color": "#7A3B2E",
        "italic_color": "#6A4A3A",
    },
}

_LATEX_SYMBOL_MAP = {
    r"\kappa": "κ",
    r"\rho": "ρ",
    r"\alpha": "α",
    r"\beta": "β",
    r"\gamma": "γ",
    r"\delta": "δ",
    r"\mu": "μ",
    r"\sigma": "σ",
    r"\le": "≤",
    r"\leq": "≤",
    r"\ge": "≥",
    r"\geq": "≥",
    r"\neq": "≠",
    r"\approx": "≈",
    r"\to": "→",
    r"\rightarrow": "→",
    r"\times": "×",
    r"\cdot": "·",
    r"\pm": "±",
    r"\infty": "∞",
}


def _to_circled(n: int) -> str:
    chars = ["⓪", "①", "②", "③", "④", "⑤", "⑥", "⑦", "⑧", "⑨", "⑩", "⑪", "⑫", "⑬", "⑭", "⑮", "⑯", "⑰", "⑱", "⑲", "⑳"]
    return chars[n] if 0 <= n < len(chars) else f"{n}."


def _to_chinese_num(n: int) -> str:
    digits = ["零", "一", "二", "三", "四", "五", "六", "七", "八", "九", "十"]
    if n <= 10:
        return f"{digits[n]}、"
    if n < 20:
        return f"十{digits[n - 10]}、"
    if n == 20:
        return "二十、"
    return f"{n}、"


def _format_ol_marker(n: int, ol_style: str, brand: str) -> str:
    if ol_style == "circled":
        return f'<span style="color:{brand}; font-weight:600; margin-right:6px;">{_to_circled(n)}</span>'
    if ol_style == "chinese":
        return f'<span style="color:{brand}; font-weight:600; margin-right:4px;">{_to_chinese_num(n)}</span>'
    if ol_style == "square":
        return (
            f'<span style="display:inline-block; min-width:18px; height:18px; line-height:18px; '
            f'text-align:center; background:{brand}; color:#fff; border-radius:4px; '
            f'font-size:12px; font-weight:700; margin-right:8px;">{n}</span>'
        )
    return f'<span style="color:{brand}; font-weight:600; margin-right:6px;">{n}.</span>'


def _latex_expr_to_html(expr: str) -> str:
    """Convert common inline/display LaTeX math into clean Unicode + HTML sup/sub."""
    s = expr.strip()
    s = re.sub(r"\\text\{([^{}]*)\}", r"\1", s)
    s = re.sub(
        r"\\frac\{([^{}]+)\}\{([^{}]+)\}",
        lambda m: f"({m.group(1).strip()}) / ({m.group(2).strip()})",
        s,
    )
    s = re.sub(r"\\sqrt\{([^{}]+)\}", r"√(\1)", s)
    for cmd, sym in sorted(_LATEX_SYMBOL_MAP.items(), key=lambda kv: -len(kv[0])):
        s = s.replace(cmd, sym)
    s = s.replace(r"\ ", " ").replace(r"\,", " ")
    s = html.escape(s, quote=False)
    s = re.sub(r"\^\{([^{}]+)\}", r"<sup>\1</sup>", s)
    s = re.sub(r"\^([A-Za-z0-9*+\-]+)", r"<sup>\1</sup>", s)
    s = re.sub(r"_\{([^{}]+)\}", r"<sub>\1</sub>", s)
    s = re.sub(r"_([A-Za-z0-9]+)", r"<sub>\1</sub>", s)
    return s


def _render_inline(text: str, theme: dict[str, object]) -> str:
    """Render inline Markdown (code, links, bold, italic, del, math) with inline CSS."""
    ff = str(theme["font_family"])
    mono = str(theme["mono_family"])
    brand = str(theme["brand"])
    brand_soft = str(theme["brand_soft"])
    bold_color = str(theme["bold_color"])
    italic_color = str(theme["italic_color"])

    placeholders: dict[str, str] = {}

    def _stash(rendered_html: str) -> str:
        token = f"\x00PH{len(placeholders)}\x00"
        placeholders[token] = rendered_html
        return token

    def _repl_code(m: re.Match[str]) -> str:
        code_txt = html.escape(m.group(1), quote=False)
        style = (
            f"background:{brand_soft}; color:{brand}; padding:2px 6px; "
            f"border-radius:4px; font-family:{mono}; font-size:0.92em;"
        )
        return _stash(f'<code style="{style}">{code_txt}</code>')

    text = re.sub(r"`([^`\n]+)`", _repl_code, text)

    def _repl_math(m: re.Match[str]) -> str:
        inner = _latex_expr_to_html(m.group(1))
        return _stash(f'<span style="font-family:{ff};">{inner}</span>')

    text = re.sub(r"(?<!\$)\$(?!\$)([^\n$]+?)(?<!\$)\$(?!\$)", _repl_math, text)

    def _repl_img(m: re.Match[str]) -> str:
        alt = html.escape(m.group(1), quote=True)
        src = html.escape(m.group(2), quote=True)
        style = "display:block; max-width:100%; margin:16px auto; border-radius:8px;"
        return _stash(f'<img src="{src}" alt="{alt}" style="{style}" />')

    text = re.sub(r"!\[([^\]]*)\]\(([^)\s]+)\)", _repl_img, text)

    def _repl_link(m: re.Match[str]) -> str:
        label = html.escape(m.group(1), quote=False)
        href = html.escape(m.group(2), quote=True)
        style = (
            f"color:{brand}; text-decoration:none; border-bottom:1px dashed {brand}; "
            f"padding-bottom:1px; font-family:{ff};"
        )
        return _stash(f'<a href="{href}" style="{style}">{label}</a>')

    text = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", _repl_link, text)

    text = html.escape(text, quote=False)

    text = re.sub(
        r"\*\*([^\n*]+?)\*\*",
        rf'<strong style="color:{bold_color}; font-weight:700; font-family:{ff};">\1</strong>',
        text,
    )
    text = re.sub(
        r"~~([^\n~]+?)~~",
        rf'<del style="color:{italic_color}; font-family:{ff};">\1</del>',
        text,
    )
    text = re.sub(
        r"(?<![A-Za-z0-9\\])\*([^\n*]+?)\*(?![A-Za-z0-9])",
        rf'<em style="color:{italic_color}; font-style:italic; font-family:{ff};">\1</em>',
        text,
    )

    for token, val in placeholders.items():
        text = text.replace(token, val)
    return text


def _strip_child_colors(inner_html: str) -> str:
    """Remove inline color on child elements inside headings so heading color wins."""
    def _clean(m: re.Match[str]) -> str:
        tag, pre, style_str, post = m.groups()
        cleaned = re.sub(r"(?:^|;)\s*color\s*:\s*[^;]+;?", ";", style_str, flags=re.I)
        cleaned = re.sub(r"^;+|;+$", "", cleaned.strip())
        cleaned = re.sub(r";\s*;+", "; ", cleaned)
        style_attr = f' style="{cleaned}"' if cleaned else ""
        return f"<{tag}{pre}{style_attr}{post}>"

    return re.sub(
        r"<(strong|em|del|code|span|a)\b([^>]*?)\s+style=\"([^\"]*)\"([^>]*)>",
        _clean,
        inner_html,
        flags=re.I,
    )


def _is_table_sep(line: str) -> bool:
    stripped = line.strip()
    if "|" not in stripped:
        return False
    cells = [c.strip() for c in stripped.strip("|").split("|")]
    return bool(cells) and all(re.fullmatch(r":?-{2,}:?", c) for c in cells)


def _parse_table_cells(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith(r"\|"):
        s = s[:-1]
    return [c.strip().replace(r"\|", "|") for c in re.split(r"(?<!\\)\|", s)]


def _parse_alignments(sep_line: str) -> list[str]:
    aligns: list[str] = []
    for cell in _parse_table_cells(sep_line):
        if cell.startswith(":") and cell.endswith(":"):
            aligns.append("center")
        elif cell.endswith(":"):
            aligns.append("right")
        else:
            aligns.append("left")
    return aligns


def split_title_and_body(md_text: str) -> tuple[str, str]:
    """Extract the leading `# Title` (H1) and return `(title, body_without_leading_h1)`."""
    lines = md_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    for idx, line in enumerate(lines):
        s = line.strip()
        if not s:
            continue
        m = re.match(r"^#\s+(.+)$", s)
        if m:
            title = m.group(1).strip()
            remaining = lines[:idx] + lines[idx + 1 :]
            body = "\n".join(remaining).lstrip("\n")
            return title, body
        break
    return "", md_text


def _build_heading_html(level: int, inner: str, theme: dict[str, object]) -> str:
    ff = str(theme["font_family"])
    bg = str(theme["bg"])
    ink = str(theme["ink"])
    brand = str(theme["brand"])
    brand_soft = str(theme["brand_soft"])

    if level == 1:
        style = (
            f"text-align:center; font-size:22px; font-weight:700; color:{brand}; "
            f"margin:28px 0 20px; padding-bottom:12px; border-bottom:2px solid {brand}; "
            f"line-height:1.4; background:{bg}; font-family:{ff};"
        )
        return f'<h1 style="{style}">{inner}</h1>'

    if level == 2:
        preset = str(theme["h2_preset"])
        if preset == "underline":
            style = (
                f"text-align:left; font-size:19px; font-weight:700; color:{ink}; "
                f"margin:28px 0 16px; padding-bottom:8px; border-bottom:2px solid {brand}; "
                f"line-height:1.45; background:{bg}; font-family:{ff};"
            )
        elif preset == "pillsoft":
            style = (
                f"text-align:left; font-size:18px; font-weight:700; color:{brand}; "
                f"margin:26px 0 14px; padding:6px 14px; background:{brand_soft}; "
                f"border-radius:999px; display:inline-block; line-height:1.45; font-family:{ff};"
            )
        elif preset == "ink-verse":
            style = (
                f"text-align:center; font-size:18px; font-weight:700; color:{brand}; "
                f"margin:28px 0 16px; padding:8px 0; border-top:1px solid {brand}; "
                f"border-bottom:1px solid {brand}; line-height:1.5; background:{bg}; font-family:{ff};"
            )
        else:  # leftbar
            style = (
                f"text-align:left; font-size:19px; font-weight:700; color:{ink}; "
                f"margin:28px 0 16px; padding-left:12px; border-left:4px solid {ink}; "
                f"line-height:1.45; background:{bg}; font-family:{ff};"
            )
        return f'<h2 style="{style}">{inner}</h2>'

    if level == 3:
        preset = str(theme["h3_preset"])
        if preset == "plain":
            style = (
                f"text-align:left; font-size:17px; font-weight:700; color:{ink}; "
                f"margin:22px 0 12px; line-height:1.5; background:{bg}; font-family:{ff};"
            )
        elif preset == "labelbg":
            style = (
                f"text-align:left; font-size:17px; font-weight:600; color:{brand}; "
                f"margin:22px 0 12px; padding:4px 10px; background:{brand_soft}; "
                f"border-radius:6px; display:inline-block; line-height:1.5; font-family:{ff};"
            )
        elif preset == "arrow":
            style = (
                f"text-align:left; font-size:17px; font-weight:600; color:{brand}; "
                f"margin:22px 0 12px; line-height:1.5; background:{bg}; font-family:{ff};"
            )
            inner = f"▸ {inner}"
        elif preset == "ink-couplet":
            style = (
                f"text-align:left; font-size:17px; font-weight:600; color:{ink}; "
                f"margin:22px 0 12px; padding-left:10px; border-left:3px solid {brand}; "
                f"line-height:1.5; background:{bg}; font-family:{ff};"
            )
        else:  # underline
            style = (
                f"text-align:left; font-size:17px; font-weight:600; color:{brand}; "
                f"margin:22px 0 12px; padding-bottom:6px; border-bottom:1px solid {brand}; "
                f"line-height:1.5; background:{bg}; font-family:{ff};"
            )
        return f'<h3 style="{style}">{inner}</h3>'

    # level 4
    h4_preset = str(theme["h4_preset"])
    prefix = "‣ " if h4_preset == "caret" else ("▪ " if h4_preset == "square" else ("• " if h4_preset == "dot" else ""))
    style = (
        f"text-align:left; font-size:16px; font-weight:600; color:{ink}; "
        f"margin:18px 0 10px; line-height:1.55; background:{bg}; font-family:{ff};"
    )
    return f'<h4 style="{style}">{prefix}{inner}</h4>'


def render_markdown_to_wechat_body(
    md_text: str,
    theme_name: str = "claude",
    strip_h1: bool = True,
) -> str:
    """Render Markdown text into an inline-styled `<section>` suitable for WeChat."""
    theme = THEMES.get(theme_name, THEMES["claude"])
    ff = str(theme["font_family"])
    mono = str(theme["mono_family"])
    bg = str(theme["bg"])
    ink = str(theme["ink"])
    brand = str(theme["brand"])
    brand_soft = str(theme["brand_soft"])
    quote_bg = str(theme["quote_bg"])
    quote_ink = str(theme["quote_ink"])
    hair = str(theme["hair"])
    p_lh = float(theme["p_line_height"])
    p_ls = float(theme["p_letter_spacing"])
    p_indent = "text-indent:2em; " if theme["p_indent"] else ""
    ul_marker = str(theme["ul_marker"])
    ol_style_key = str(theme["ol_style"])
    hr_text = str(theme["hr_text"])
    table_variant = str(theme["table_style"])

    source = split_title_and_body(md_text)[1] if strip_h1 else md_text
    lines = source.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    blocks: list[str] = []
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        if stripped.startswith("```"):
            i += 1
            code_lines: list[str] = []
            while i < n and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            i += 1
            code_escaped = html.escape("\n".join(code_lines), quote=False)
            pre_style = (
                f"background:#FAF7F0; color:{ink}; border:1px solid {hair}; "
                f"border-radius:8px; padding:14px 16px; margin:16px 0; font-size:13px; "
                f"line-height:1.7; overflow-x:auto; font-family:{mono}; white-space:pre-wrap;"
            )
            blocks.append(f'<pre style="{pre_style}"><code>{code_escaped}</code></pre>')
            continue

        if stripped.startswith("$$"):
            if stripped.endswith("$$") and len(stripped) > 4:
                expr = stripped[2:-2]
                i += 1
            else:
                i += 1
                math_lines: list[str] = []
                while i < n and not lines[i].strip().endswith("$$"):
                    math_lines.append(lines[i])
                    i += 1
                if i < n:
                    tail = lines[i].strip()[:-2]
                    if tail:
                        math_lines.append(tail)
                    i += 1
                expr = " ".join(math_lines)
            rendered_math = _latex_expr_to_html(expr)
            math_style = (
                f"text-align:center; font-size:16px; color:{ink}; background:{quote_bg}; "
                f"padding:12px 16px; margin:16px 0; border-radius:8px; font-family:{ff};"
            )
            blocks.append(f'<p style="{math_style}">{rendered_math}</p>')
            continue

        if re.fullmatch(r"[-*_]{3,}", stripped):
            hr_style = (
                f"border:none; text-align:center; color:{brand}; font-size:13px; "
                f"line-height:1.0; margin:8px 0; letter-spacing:8px; background:{bg}; font-family:{ff};"
            )
            blocks.append(f'<p style="{hr_style}">{hr_text}</p>')
            i += 1
            continue

        h_match = re.match(r"^(#{1,4})\s+(.+)$", stripped)
        if h_match:
            level = len(h_match.group(1))
            inner = _strip_child_colors(_render_inline(h_match.group(2).strip(), theme))
            blocks.append(_build_heading_html(level, inner, theme))
            i += 1
            continue

        img_match = re.fullmatch(r"!\[([^\]]*)\]\(([^)\s]+)\)", stripped)
        if img_match:
            alt_raw, src_raw = img_match.group(1), img_match.group(2)
            alt = html.escape(alt_raw, quote=True)
            src = html.escape(src_raw, quote=True)
            filename = Path(src_raw).name or src_raw
            img_style = "display:block; max-width:100%; margin:16px auto 6px; border-radius:8px;"
            cap_html = ""
            if alt_raw.strip():
                cap_style = (
                    f"text-align:center; color:#9C8E7F; font-size:13px; "
                    f"margin:4px 0 6px; font-style:italic; font-family:{ff};"
                )
                cap_html = f'<p style="{cap_style}">{html.escape(alt_raw, quote=False)}</p>'
            placeholder_style = (
                f"text-align:center; color:#C96442; font-size:13px; font-weight:600; "
                f"background:#FAF3EB; border:1px dashed #C96442; border-radius:6px; "
                f"padding:6px 10px; margin:6px 0 16px; font-family:{ff};"
            )
            placeholder_html = (
                f'<p style="{placeholder_style}">'
                f'【请在此处手动上传配图：{html.escape(filename, quote=False)}（粘贴至公众号后请删去此提示并上传同名图片）】'
                f'</p>'
            )
            blocks.append(
                f'<section style="margin:16px 0; text-align:center;">'
                f'<img src="{src}" alt="{alt}" style="{img_style}" />'
                f'{cap_html}{placeholder_html}</section>'
            )
            i += 1
            continue

        if stripped.startswith(">"):
            q_lines: list[str] = []
            while i < n and lines[i].strip().startswith(">"):
                q_lines.append(re.sub(r"^>\s?", "", lines[i].strip()))
                i += 1
            q_body = "<br/>".join(_render_inline(ql, theme) for ql in q_lines if ql != "")
            q_style = (
                f"border-left:4px solid {brand}; padding:12px 16px; margin:16px 0; "
                f"color:{quote_ink}; font-size:15px; line-height:1.75; background:{quote_bg}; "
                f"border-radius:0 6px 6px 0; text-align:left; font-family:{ff};"
            )
            blocks.append(f'<blockquote style="{q_style}">{q_body}</blockquote>')
            continue

        if "|" in stripped and i + 1 < n and _is_table_sep(lines[i + 1]):
            headers = _parse_table_cells(line)
            aligns = _parse_alignments(lines[i + 1])
            i += 2
            rows: list[list[str]] = []
            while i < n and "|" in lines[i].strip() and lines[i].strip():
                rows.append(_parse_table_cells(lines[i]))
                i += 1
            tbl_border = f"border:1px solid {brand}; " if table_variant == "outerframe" else ""
            tbl_style = (
                f"border-collapse:collapse; width:100%; margin:16px 0; font-size:14px; "
                f"{tbl_border}background:{bg}; font-family:{ff};"
            )
            th_bg = bg if table_variant == "borderless" else (brand if table_variant == "zebra" else quote_bg)
            th_fg = "#FFFFFF" if table_variant == "zebra" else brand
            thead_cells = []
            for idx, h_cell in enumerate(headers):
                al = aligns[idx] if idx < len(aligns) else "left"
                th_style = (
                    f"padding:10px 12px; background:{th_bg}; color:{th_fg}; "
                    f"font-weight:600; text-align:{al}; border-bottom:1.5px solid {brand}; font-family:{ff};"
                )
                thead_cells.append(f'<th style="{th_style}">{_render_inline(h_cell, theme)}</th>')
            tbody_rows = []
            for r_idx, row in enumerate(rows):
                alt_bg = brand_soft if table_variant == "zebra" else quote_bg
                row_bg = alt_bg if r_idx % 2 == 1 else bg
                tds = []
                for idx in range(len(headers)):
                    val = row[idx] if idx < len(row) else ""
                    al = aligns[idx] if idx < len(aligns) else "left"
                    td_style = (
                        f"padding:8px 12px; border-bottom:1px solid {hair}; color:{ink}; "
                        f"text-align:{al}; background:{row_bg}; line-height:1.6; font-family:{ff};"
                    )
                    tds.append(f'<td style="{td_style}">{_render_inline(val, theme)}</td>')
                tbody_rows.append(f"<tr>{''.join(tds)}</tr>")
            blocks.append(
                f'<table style="{tbl_style}"><thead><tr>{"".join(thead_cells)}</tr></thead>'
                f'<tbody>{"".join(tbody_rows)}</tbody></table>'
            )
            continue

        if re.match(r"^\s*[-*•]\s+", line):
            items: list[str] = []
            while i < n and re.match(r"^\s*[-*•]\s+", lines[i]):
                item_txt = re.sub(r"^\s*[-*•]\s+", "", lines[i]).strip()
                i += 1
                while i < n and lines[i].strip() and not re.match(r"^\s*([-*•]|\d+\.)\s+", lines[i]) and not lines[i].strip().startswith(("#", ">", "```", "---")):
                    item_txt += " " + lines[i].strip()
                    i += 1
                p_item_style = (
                    f"font-size:16px; line-height:{p_lh}; color:{ink}; margin:6px 0; "
                    f"padding-left:1.3em; text-indent:-1.3em; letter-spacing:{p_ls}px; "
                    f"text-align:left; background:{bg}; font-family:{ff};"
                )
                bullet = f'<span style="color:{brand}; margin-right:8px; font-weight:700;">{ul_marker}</span>'
                body_span = f'<span style="color:{ink}; font-family:{ff};">{_render_inline(item_txt, theme)}</span>'
                items.append(f'<p style="{p_item_style}">{bullet}{body_span}</p>')
            list_wrap_style = f"margin:12px 0; padding:0; background:{bg};"
            blocks.append(f'<section style="{list_wrap_style}">{"".join(items)}</section>')
            continue

        if re.match(r"^\s*\d+\.\s+", line):
            items = []
            idx_num = 1
            while i < n and re.match(r"^\s*\d+\.\s+", lines[i]):
                item_txt = re.sub(r"^\s*\d+\.\s+", "", lines[i]).strip()
                i += 1
                while i < n and lines[i].strip() and not re.match(r"^\s*([-*•]|\d+\.)\s+", lines[i]) and not lines[i].strip().startswith(("#", ">", "```", "---")):
                    item_txt += " " + lines[i].strip()
                    i += 1
                p_item_style = (
                    f"font-size:16px; line-height:{p_lh}; color:{ink}; margin:6px 0; "
                    f"padding-left:1.6em; text-indent:-1.6em; letter-spacing:{p_ls}px; "
                    f"text-align:left; background:{bg}; font-family:{ff};"
                )
                num_span = _format_ol_marker(idx_num, ol_style_key, brand)
                body_span = f'<span style="color:{ink}; font-family:{ff};">{_render_inline(item_txt, theme)}</span>'
                items.append(f'<p style="{p_item_style}">{num_span}{body_span}</p>')
                idx_num += 1
            list_wrap_style = f"margin:12px 0; padding:0; background:{bg};"
            blocks.append(f'<section style="{list_wrap_style}">{"".join(items)}</section>')
            continue

        p_lines = [stripped]
        i += 1
        while i < n:
            nxt = lines[i].strip()
            if (
                not nxt
                or nxt.startswith(("#", ">", "```", "$$"))
                or re.fullmatch(r"[-*_]{3,}", nxt)
                or re.match(r"^\s*[-*•]\s+", lines[i])
                or re.match(r"^\s*\d+\.\s+", lines[i])
                or ("|" in nxt and i + 1 < n and _is_table_sep(lines[i + 1]))
            ):
                break
            p_lines.append(nxt)
            i += 1
        p_html = "<br/>".join(_render_inline(pl, theme) for pl in p_lines)
        p_style = (
            f"font-size:16px; line-height:{p_lh}; color:{ink}; margin:14px 0; "
            f"letter-spacing:{p_ls}px; {p_indent}text-align:left; background:{bg}; font-family:{ff};"
        )
        blocks.append(f'<p style="{p_style}">{p_html}</p>')

    wrapper_style = (
        f"color:{ink}; background:{bg}; font-family:{ff}; font-size:16px; "
        f"line-height:{p_lh}; max-width:100%; text-align:left; "
        f"word-wrap:break-word; overflow-wrap:break-word; padding:0;"
    )
    return f'<section id="wechat-article" style="{wrapper_style}">\n' + "\n".join(blocks) + "\n</section>"


def build_standalone_html(
    md_text: str,
    title: str,
    theme_name: str = "claude",
    strip_h1: bool = True,
) -> str:
    """Wrap all 5 pre-rendered themes + plain-text title bar into one standalone HTML page."""
    default_key = theme_name if theme_name in THEMES else "claude"
    default_theme = THEMES[default_key]

    plain_chars = len(re.sub(r"[\s#*`~\->\[\]()|$]", "", md_text))
    read_min = max(1, round(plain_chars / 350))
    safe_title = html.escape(title, quote=False)

    # Pre-render all 5 themes into <template> elements for instant switching
    templates_html: list[str] = []
    theme_pills_html: list[str] = []
    theme_meta_js: list[str] = []

    for key in THEME_ORDER:
        t = THEMES[key]
        rendered = render_markdown_to_wechat_body(md_text, theme_name=key, strip_h1=strip_h1)
        templates_html.append(f'  <template id="tpl-{key}">\n{rendered}\n  </template>')
        active_cls = " active" if key == default_key else ""
        t_name = html.escape(str(t["name"]), quote=False)
        t_brand = str(t["brand"])
        t_bg = str(t["bg"])
        theme_pills_html.append(
            f'<button type="button" class="theme-pill{active_cls}" data-theme="{key}" '
            f'onclick="switchTheme(\'{key}\')">'
            f'<span class="theme-dot" style="background:{t_brand};"></span>{t_name}</button>'
        )
        theme_meta_js.append(f'"{key}": {{ name: "{t_name}", bg: "{t_bg}", brand: "{t_brand}" }}')

    initial_body = render_markdown_to_wechat_body(md_text, theme_name=default_key, strip_h1=strip_h1)

    title_box_html = ""
    if safe_title:
        title_box_html = f"""  <div class="title-card">
    <div class="title-label">公众号标题（纯文本 · 可直接复制填入标题栏）</div>
    <div class="title-row">
      <div id="plain-title" class="title-text">{safe_title}</div>
      <button type="button" class="btn btn-title" onclick="copyPlainTitle()">复制标题</button>
    </div>
  </div>
"""

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{safe_title or "公众号推文排版"} — 公众号排版</title>
  <style>
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      padding: 88px 16px 64px;
      background: #F1EFEA;
      font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", sans-serif;
      color: #3D2E20;
    }}
    .toolbar {{
      position: fixed;
      top: 0; left: 0; right: 0;
      z-index: 1000;
      background: rgba(255, 255, 255, 0.95);
      backdrop-filter: blur(10px);
      border-bottom: 1px solid #E5DFD5;
      padding: 10px 22px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      flex-wrap: wrap;
    }}
    .tb-left {{
      display: flex;
      align-items: center;
      gap: 8px;
      flex-wrap: wrap;
    }}
    .theme-pill {{
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 5px 12px;
      border-radius: 999px;
      background: #FFFFFF;
      border: 1px solid #DCD5C9;
      color: #4A3E33;
      font-size: 13px;
      font-weight: 600;
      cursor: pointer;
      transition: all 0.15s ease;
    }}
    .theme-pill:hover {{
      border-color: #A89885;
      background: #FAF8F5;
    }}
    .theme-pill.active {{
      background: #F9EAE2;
      border-color: #C96442;
      color: #2C2218;
      box-shadow: 0 1px 4px rgba(201, 100, 66, 0.18);
    }}
    .theme-dot {{
      width: 9px;
      height: 9px;
      border-radius: 50%;
      display: inline-block;
    }}
    .meta {{
      font-size: 12.5px;
      color: #6B5D4F;
      margin-left: 6px;
    }}
    .tb-actions {{
      display: flex;
      align-items: center;
      gap: 10px;
    }}
    .btn {{
      border: none;
      border-radius: 8px;
      padding: 8px 15px;
      font-size: 13.5px;
      font-weight: 600;
      cursor: pointer;
      transition: opacity 0.15s ease;
    }}
    .btn:hover {{ opacity: 0.9; }}
    .btn-primary {{
      background: {default_theme["brand"]};
      color: #FFFFFF;
    }}
    .btn-secondary {{
      background: #EFEAE2;
      color: #3D2E20;
    }}
    .title-card {{
      max-width: 700px;
      margin: 0 auto 14px;
      background: #FFFFFF;
      padding: 14px 20px;
      border-radius: 12px;
      border: 1px solid #E5DFD5;
      box-shadow: 0 2px 10px rgba(61, 46, 32, 0.04);
    }}
    .title-label {{
      font-size: 12px;
      font-weight: 600;
      color: #8C7B6B;
      margin-bottom: 6px;
    }}
    .title-row {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
    }}
    .title-text {{
      font-size: 17px;
      font-weight: 700;
      color: #1F1A14;
      line-height: 1.45;
      user-select: all;
      word-break: break-word;
    }}
    .btn-title {{
      flex-shrink: 0;
      background: #F5E3D7;
      color: #9A4426;
      padding: 6px 12px;
      font-size: 12.5px;
    }}
    .sheet {{
      max-width: 700px;
      margin: 0 auto;
      background: {default_theme["bg"]};
      padding: 36px 34px 44px;
      border-radius: 14px;
      box-shadow: 0 8px 30px rgba(61, 46, 32, 0.08);
      border: 1px solid #EAE3D4;
      transition: background 0.2s ease;
    }}
    .toast {{
      position: fixed;
      bottom: 24px;
      left: 50%;
      transform: translateX(-50%);
      background: #2C2218;
      color: #FAF9F6;
      padding: 10px 18px;
      border-radius: 8px;
      font-size: 13.5px;
      opacity: 0;
      pointer-events: none;
      transition: opacity 0.2s ease;
      z-index: 2000;
    }}
    .toast.show {{ opacity: 1; }}
  </style>
</head>
<body>
  <div class="toolbar">
    <div class="tb-left">
      {" ".join(theme_pills_html)}
      <span class="meta">约 {plain_chars} 字 · 预计阅读 {read_min} 分钟</span>
    </div>
    <div class="tb-actions">
      <button id="copy-rich-btn" class="btn btn-primary" onclick="copyRichText()">一键复制正文富文本</button>
      <button class="btn btn-secondary" onclick="copySource()">复制 HTML 源码</button>
    </div>
  </div>

{title_box_html}  <main id="preview-sheet" class="sheet">
{initial_body}
  </main>

{chr(10).join(templates_html)}

  <div id="toast" class="toast"></div>

  <script>
    const THEME_META = {{ {", ".join(theme_meta_js)} }};
    let currentTheme = "{default_key}";

    function showToast(msg) {{
      const el = document.getElementById('toast');
      el.textContent = msg;
      el.classList.add('show');
      setTimeout(() => el.classList.remove('show'), 2200);
    }}

    function switchTheme(key) {{
      const tpl = document.getElementById('tpl-' + key);
      if (!tpl) return;
      currentTheme = key;
      const sheet = document.getElementById('preview-sheet');
      sheet.innerHTML = tpl.innerHTML;
      const meta = THEME_META[key];
      if (meta) {{
        sheet.style.background = meta.bg;
        const primaryBtn = document.getElementById('copy-rich-btn');
        if (primaryBtn) primaryBtn.style.background = meta.brand;
      }}
      document.querySelectorAll('.theme-pill').forEach(btn => {{
        const active = btn.dataset.theme === key;
        btn.classList.toggle('active', active);
        if (active && meta) {{
          btn.style.borderColor = meta.brand;
        }} else {{
          btn.style.borderColor = '#DCD5C9';
        }}
      }});
      showToast('已切换至：' + (meta ? meta.name : key));
    }}

    async function copyPlainTitle() {{
      const el = document.getElementById('plain-title');
      if (!el) return;
      const titleText = el.innerText.trim();
      try {{
        await navigator.clipboard.writeText(titleText);
      }} catch (err) {{
        const ta = document.createElement('textarea');
        ta.value = titleText;
        document.body.appendChild(ta);
        ta.select();
        document.execCommand('copy');
        ta.remove();
      }}
      showToast('✓ 已复制纯文本标题');
    }}

    async function copyRichText() {{
      const node = document.getElementById('wechat-article');
      const htmlStr = node.outerHTML;
      const plainStr = node.innerText;
      try {{
        if (navigator.clipboard && window.ClipboardItem) {{
          const item = new ClipboardItem({{
            'text/html': new Blob([htmlStr], {{ type: 'text/html' }}),
            'text/plain': new Blob([plainStr], {{ type: 'text/plain' }}),
          }});
          await navigator.clipboard.write([item]);
        }} else {{
          const sel = window.getSelection();
          const range = document.createRange();
          range.selectNodeContents(node);
          sel.removeAllRanges();
          sel.addRange(range);
          document.execCommand('copy');
          sel.removeAllRanges();
        }}
        showToast('✓ 已复制「' + THEME_META[currentTheme].name + '」正文富文本');
      }} catch (err) {{
        const sel = window.getSelection();
        const range = document.createRange();
        range.selectNodeContents(node);
        sel.removeAllRanges();
        sel.addRange(range);
        document.execCommand('copy');
        sel.removeAllRanges();
        showToast('✓ 已选中并复制正文，可直接粘贴到公众号');
      }}
    }}

    async function copySource() {{
      const htmlStr = document.getElementById('wechat-article').outerHTML;
      try {{
        await navigator.clipboard.writeText(htmlStr);
      }} catch (err) {{
        const ta = document.createElement('textarea');
        ta.value = htmlStr;
        document.body.appendChild(ta);
        ta.select();
        document.execCommand('copy');
        ta.remove();
      }}
      showToast('✓ 已复制 HTML 源码');
    }}
  </script>
</body>
</html>
"""


def extract_local_images(md_text: str, base_dir: Path) -> list[tuple[Path, bool]]:
    """Return `(resolved_path, exists)` for local images referenced in Markdown."""
    results: list[tuple[Path, bool]] = []
    seen: set[Path] = set()
    for m in re.finditer(r"!\[[^\]]*\]\(([^)\s]+)\)", md_text):
        src = m.group(1).strip()
        if re.match(r"^[a-zA-Z]+://", src) or src.startswith("data:"):
            continue
        resolved = (base_dir / src).resolve()
        if resolved not in seen:
            seen.add(resolved)
            results.append((resolved, resolved.is_file()))
    return results


def convert_markdown_file(
    input_path: Path,
    output_path: Path | None = None,
    theme_name: str = "claude",
    strip_h1: bool = True,
) -> Path:
    """Convert a Markdown file to a WeChat-ready standalone HTML file."""
    md_text = input_path.read_text(encoding="utf-8")
    extracted_title, _ = split_title_and_body(md_text)
    title = extracted_title if extracted_title else input_path.stem
    out_file = output_path if output_path is not None else input_path.with_suffix(".html")
    out_file.parent.mkdir(parents=True, exist_ok=True)
    rendered = build_standalone_html(md_text, title=title, theme_name=theme_name, strip_h1=strip_h1)
    out_file.write_text(rendered, encoding="utf-8")
    return out_file


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Convert Markdown article to WeChat Official Account HTML with 5-theme switcher (default: Claude 书卷)."
    )
    parser.add_argument("input", type=Path, help="Input Markdown (.md) file path")
    parser.add_argument("-o", "--output", type=Path, default=None, help="Output HTML path (default: <input>.html)")
    parser.add_argument("--theme", default="claude", choices=THEME_ORDER, help="Default active theme (default: claude)")
    parser.add_argument("--keep-h1", action="store_true", help="Keep formatted H1 inside body instead of separating as plain text")
    args = parser.parse_args()

    if not args.input.is_file():
        raise SystemExit(f"Input file not found: {args.input}")

    out_file = convert_markdown_file(
        args.input,
        args.output,
        theme_name=args.theme,
        strip_h1=not args.keep_h1,
    )
    print(f"Generated WeChat HTML (default={THEMES[args.theme]['name']}): {out_file}")
    images = extract_local_images(args.input.read_text(encoding="utf-8"), args.input.parent)
    for img_path, exists in images:
        status = "OK" if exists else "MISSING"
        print(f"Referenced image [{status}]: {img_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
