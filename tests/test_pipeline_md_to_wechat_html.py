"""Unit tests for scripts/pipeline/convert/md_to_wechat_html.py."""

from __future__ import annotations

from pathlib import Path

from scripts.pipeline.convert.md_to_wechat_html import (
    THEME_ORDER,
    build_standalone_html,
    convert_markdown_file,
    extract_local_images,
    render_markdown_to_wechat_body,
    split_title_and_body,
)


def test_split_title_and_body_extracts_leading_h1() -> None:
    md = "\n# Main Article Title\n\nFirst paragraph.\n\n## Section\nBody text.\n"
    title, body = split_title_and_body(md)
    assert title == "Main Article Title"
    assert not body.startswith("# Main Article Title")
    assert "First paragraph." in body
    assert "## Section" in body


def test_render_markdown_to_wechat_body_elements() -> None:
    md = (
        "# Ignored Title\n\n"
        "Inline math $p < 0.05$ and **bold** text.\n\n"
        "$$\n\\frac{a}{b} \\le 1\n$$\n\n"
        "| Metric | Value |\n"
        "| :--- | ---: |\n"
        "| CI \\| 95% | 96.77% |\n\n"
        "![Diagram](fig1.png)\n\n"
        "---\n\n"
        "- Item one\n"
        "1. First step\n"
    )
    html_out = render_markdown_to_wechat_body(md, theme_name="claude", strip_h1=True)
    assert "Ignored Title" not in html_out
    assert "<h1" not in html_out
    assert "<table" in html_out
    assert "CI | 95%" in html_out
    assert "请在此处手动上传配图：fig1.png" in html_out
    assert "◆ ◆ ◆" in html_out
    assert "(a) / (b)" in html_out


def test_build_standalone_html_includes_all_themes_and_title_box() -> None:
    md = "# Sample Title\n\nHello WeChat."
    page = build_standalone_html(md, title="Sample Title", theme_name="claude", strip_h1=True)
    assert "公众号标题" in page
    assert "Sample Title" in page
    for key in THEME_ORDER:
        assert f'id="tpl-{key}"' in page
    assert "switchTheme(" in page


def test_convert_markdown_file_and_extract_images(tmp_path: Path) -> None:
    img = tmp_path / "chart.png"
    img.write_bytes(b"PNG")
    md_file = tmp_path / "post.md"
    md_file.write_text("# Post Title\n\n![Chart](chart.png)\n![Missing](missing.png)\n", encoding="utf-8")

    imgs = extract_local_images(md_file.read_text(encoding="utf-8"), tmp_path)
    status_by_name = {p.name: ok for p, ok in imgs}
    assert status_by_name == {"chart.png": True, "missing.png": False}

    out_html = convert_markdown_file(md_file, theme_name="tech")
    assert out_html.is_file()
    content = out_html.read_text(encoding="utf-8")
    assert "Post Title" in content
    assert 'id="tpl-tech"' in content
