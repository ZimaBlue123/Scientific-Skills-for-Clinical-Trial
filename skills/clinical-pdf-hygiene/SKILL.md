---
name: clinical-pdf-hygiene
description: Clean and organize PDF libraries - strip JavaScript and malicious links, rename papers by extracted title and year, detect duplicate PDFs across folders, and scan for PDF threats. Use when the user asks for "PDF 重命名 / 文献 按标题 命名 / PDF 去重 / 重复 PDF / PDF XSS / PDF 安全 扫描 / 恶意链接 清理".
license: MIT
compatibility: "Requires Python 3.10+ with pymupdf (1.27.0+ recommended) and pypdf (6.0+); pytesseract is optional for OCR fallback."
allowed-tools: Read Write Edit Bash
metadata:
  version: "1.1.0"
  skill-author: "Scientific Skills for Clinical Trial Contributors"
  last-reviewed: "2026-12-22"
---
# PDF 整理与安全

四个独立工具，按需求单独调用，彼此无依赖。

## 一、标题驱动重命名

主脚本：`scripts/pipeline/literature/pdf_title_renamer.py`（注：上游只读库 `scripts/clinical-automation/17_PDF_Title_Renamer/pdf_sanitizer.py` 保持原样不修改）。

从 PDF 首页提取**标识符（PMID 优先，DOI 兜底）**、**正文标题**、**首屏缩写与关键研究信息**及**年份**，默认采用 `compact` 三段式短文件名模式生成 `<PMID或DOI>_<精简研究基础信息>-<年份>.pdf`（无标识符时为 `<精简研究基础信息>-<年份>.pdf`）。

```bash
python scripts/pipeline/literature/pdf_title_renamer.py -i <input_dir> -o <output_dir>
# 如需恢复旧版完整标题命名：
python scripts/pipeline/literature/pdf_title_renamer.py -i <input_dir> -o <output_dir> --name-mode full
```

**AI 协同三步重命名工作流**（`--export-plan` / `--apply-plan`）：
1. **生成草案**：`python scripts/pipeline/literature/pdf_title_renamer.py -i <input_dir> -o <output_dir> --export-plan rename_plan.json`
2. **语义精炼**：读取 `rename_plan.json` 中的 `raw_title`、`abbreviations`、`abstract_snippet`、`identifier`（PMID 优先、DOI 兜底）及 `year`，提炼为 `{identifier}_{精简研究基础信息}-{year}`（保留分期、干预药物及**全部关键适应症/终点**，英文文献提炼英文短标题、中文文献保留中文短标题，末尾固定拼接 `-{year}` 或 `-XXXX`），覆写回 `proposed_name`。
3. **执行重命名**：`python scripts/pipeline/literature/pdf_title_renamer.py --apply-plan rename_plan.json`

常用参数：`--input`、`--output`、`--no-recursive`、`--no-keep-structure`、`--overwrite`、`--name-mode {compact,full}`（默认 `compact`）、`--compact-max-words`（默认 `12`）、`--compact-max-chars`（默认 `96`）、`--max-words`（`full` 模式默认 `40`）、`--max-chars`（默认 `200`）、`--export-plan`、`--apply-plan`

提取链路：标识符提取（PMID / DOI）+ 首屏缩写学习（如 `RZV` / `HZO` / `AMI`）→ 视觉字号层级 → 学术首屏多行合并 → 元数据/首行 → OCR 后备。
噪声过滤已覆盖期刊页眉（PLOS / Elsevier）、`RESEARCH ARTICLE`、`ARTICLE IN PRESS`、
`Please cite this article…`、卷期页眉、出版商角色元数据、纯作者姓行等。

> ⚠️ **执行后 `input/` 中的 PDF 会被剪切到 `output/`，请先备份。**

## 二、跨文件夹重复检测

脚本：`scripts/clinical-automation/22_PDF_Duplicate_Analyzer/pdf_duplicate_analyzer.py`

按**文件名**或**首页文本**检测重复 PDF（无 `input/`，源文件在外部路径）。

```bash
cd scripts/clinical-automation/22_PDF_Duplicate_Analyzer
python pdf_duplicate_analyzer.py --root "D:\References" --folders "FolderA,FolderB" --label "批次1"
python pdf_duplicate_analyzer.py --config jobs.json
```

## 三、XSS / 脚本清理

脚本：`scripts/clinical-automation/15_PDF_XSS/pdf_xss_clean.py`

清理 PDF 中的脚本、恶意协议链接、注释与嵌入文件。

```bash
cd scripts/clinical-automation/15_PDF_XSS
python pdf_xss_clean.py
```

## 四、威胁分析与剥离

脚本：`scripts/clinical-automation/23_PDF_Threat_Analyzer/pdf_threat_analyzer.py`

静态扫描 + 风险评分 + 可选 sanitize，输出 `threat_report_*.json` 与 `*_sanitized.pdf`。
对 ≥ 1MB 文件自动启用 mmap 加速。

```bash
cd scripts/clinical-automation/23_PDF_Threat_Analyzer
python pdf_threat_analyzer.py
```

> 加密 PDF 处理依赖 `pypdf >= 6.0`。

## 输入 / 输出约定
- 除模块 22（用 `--root` 指向外部路径）外，其余均为 `input/` → `output/`
- 模块 22 输出：`duplicate_report_*.txt`

## 依赖
`pymupdf`（>= 1.27.0 推荐）、`pypdf`（>= 6.0）、`pytesseract`（模块 17 的 OCR 后备，可选）

## 注意事项
- 模块 17 是**剪切**而非复制，务必先备份
- 与 `clinical-pdf-ectd` 的区别：本技能面向**日常整理与安全**，那个面向**申报合规**
- 与 `clinical-pdf-extraction` 的区别：本技能不取数据

## Pre-flight Check

Before executing, the agent MUST:
1. Verify input file exists at the expected path
2. Clear any cached results from previous runs
3. Confirm required environment variables are set

## Post-execution Validation

After execution, the agent MUST:
1. Verify output file was created successfully
2. Run applicable validator (if available)
3. Report results in standardized Markdown table format
