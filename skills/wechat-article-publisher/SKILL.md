---
name: wechat-article-publisher
description: End-to-end WeChat Official Account article authoring and formatting workflow. Turns fragmented user ideas into a 3-5 minute structured article, exports both a Notion-compatible Markdown file and an interactive multi-theme WeChat HTML file (defaulting to "Claude 书卷", switchable across 5 styles, with plain-text title separated for direct pasting).
metadata:
  version: "1.3.0"
---

# WeChat Article Publisher (公众号推文生成与多风格排版导出)

Use this skill whenever the user wants to write, structure, refine, or publish a WeChat Official Account (微信公众号) article from fragmented thoughts or reference materials, and deliver both `.md` and `.html` files ready for direct copy-paste into the WeChat Official Account editor.

## Workflow Steps

1. **Idea Capture & Outline Alignment**
   - Collect the user's fragmented points and confirm the target audience (e.g., clinical researchers, pharma professionals, or general readers) and target reading time (**3–5 minutes**, ~1,500–2,300 Chinese characters).
   - Propose a concise 3–4 section outline before drafting if the user is still gathering ideas.

2. **Fact & Compliance Verification**
   - When the article involves clinical statistics, regulatory guidelines, or medical/vaccine schedules, verify every threshold, citation, and rule against authoritative guidelines or literature before writing.
   - Never fabricate statistics, citations, or package-insert claims.

3. **Drafting & Notion-Compatible Markdown Export (`.md`)**
   - Write the article in clear, high-signal Chinese with 2–3 alternative titles.
   - Save the clean Markdown file under the user's designated folder (default `output/wechat_articles/` when working in this workspace).
   - **Notion Compatibility Rule**: Never put HTML `<br>` tags inside Markdown table cells; use native multi-row Markdown tables or punctuation (`；`) so tables paste cleanly into Notion.

4. **Interactive Multi-Theme WeChat HTML Conversion (`.html`)**
   - Always generate a paired `.html` file using the repo converter script:
     ```bash
     python scripts/pipeline/convert/md_to_wechat_html.py "<article.md>" --theme claude
     ```
   - **5-Theme Switcher (Default: `Claude 书卷`)**: The generated `.html` pre-renders all 5 built-in themes (`Claude 书卷`、`极简黑白`、`暖调咖啡`、`科技蓝`、`文艺复古`) with `Claude 书卷` active by default. Opening the `.html` in any browser lets the user switch styles live before copying.
   - **Plain-Text Title Separation (Default)**: The leading `# Title` (H1) is automatically extracted into a dedicated unstyled **「公众号标题（纯文本）」** box at the top with a one-click **「复制标题」** button, and is excluded from the formatted article body so the user can paste the plain title directly into the WeChat title bar and paste the formatted body directly into the editor body without manual cutting. (Pass `--keep-h1` only if H1 is explicitly needed inside the body.)
   - Common LaTeX math expressions (`$...$` / `$$...$$`) are automatically converted to clean Unicode/HTML so raw `$` delimiters never leak into WeChat.
   - **WeChat Editor Compatibility Built-Ins**:
     - Horizontal dividers (`---` → `◆ ◆ ◆`) use compact single-line spacing (`line-height:1.0; margin:8px 0`) so they don't create excessive vertical whitespace.
     - Lists render as WeChat UEditor-safe `<section><p>` blocks with inline `<span>` markers to prevent `<li>` line-splitting after bold prefixes.
     - GFM pipe tables split only on unescaped `|` (`\|` inside math/text stays intact).
     - **Image Co-Delivery & Upload Placeholder**: Local images cannot be pasted directly into the WeChat Official Account editor; therefore, every standalone `![alt](src)` renders both a browser preview `<img>` and a visible terracotta placeholder (`【请在此处手动上传配图：<filename>（粘贴至公众号后请删去此提示并上传同名图片）】`) so the insertion spot stays marked after pasting.

5. **Image Co-Delivery & Versioning (`AGENTS.md` §8)**
   - **Mandatory 3-Piece Delivery Bundle**: Always co-deliver **`.md` + `.html` + every referenced image file** in the same delivery folder (e.g., `output/wechat_articles/`). Verify every referenced local image exists (`Referenced image [OK]`).
   - Never overwrite an existing delivered `.md` or `.html` version; save revisions with incrementing suffixes (`_v2`, `_v3`, ...).

## Pre-flight Check

Before executing, the agent MUST:
1. Verify the source notes, reference material, or Markdown file exists and confirm target audience
2. Clear any cached or stale intermediate HTML output from previous runs
3. Confirm `scripts/pipeline/convert/md_to_wechat_html.py` and referenced local image paths are accessible

## Post-execution Validation

After generating the deliverables:
1. Verify `<article>.md`, `<article>.html`, and **all referenced image files** exist in the delivery folder, are non-empty, and contain zero `<br>` tags inside Markdown tables.
2. Open or render `<article>.html` if layout verification is needed, confirming the 5-theme switcher (`Claude 书卷` active first), plain-text title box, tables, headings, image placeholders, and copy buttons render cleanly.
3. Provide clickable `file:///` links to **all three** (`.md`, `.html`, and every `.png`/image file) and remind the user to click **「复制标题」** + **「一键复制正文富文本」** and manually upload the delivered image(s) at the marked placeholder(s) in the WeChat editor.
