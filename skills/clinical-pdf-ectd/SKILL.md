---
name: clinical-pdf-ectd
description: Validate, clean and rewrite PDFs for eCTD submission compliance (fonts, bookmarks, links, deep XSS/active-object stripping). Use when the user asks for "eCTD 合规 / eCTD 转换 / PDF 装甲 / 申报 PDF 校验 / 字体嵌入 / 书签修复 / 核桃软件" or needs a PDF audit report for regulatory submission.
license: MIT
compatibility: Requires Python 3.10+ with pymupdf, pandas, openpyxl and fonttools (optional qpdf on PATH for Fast Web View linearization). Runs fully offline; no network access is needed.
allowed-tools: Read Write Edit Bash
metadata:
  version: "2.0"
  skill-author: "Scientific Skills for Clinical Trial Contributors"
  last-reviewed: "2026-12-02"
---
# PDF eCTD 合规装甲（Pipeline 生产版）

## 适用场景
- 需要把 PDF 处理成符合 **eCTD** 申报要求的形式（对齐《eCTD 验证标准 V1.1》附件 6 与注册核查软件校验要求）
- 申报前批量校验与清洗：深度剥离 XSS / 活动脚本对象、清理恶意链接与非链接注释、修复书签、规范化字体并检测未嵌入字体
- 需要一份聚合清晰、可直接用于回溯的 Excel 审计报告

## 脚本位置
- **主脚本（推荐）**：`scripts/pipeline/convert/pdf_ectd_converter.py`
- **历史参考实现**：`scripts/clinical-automation/18_PDF_eCTD_Converter/pdf_ectd_converter.py`（只读归档）

## 用法
```bash
python scripts/pipeline/convert/pdf_ectd_converter.py --input "./input" --output "./output" --report "./ectd_report.xlsx" --overwrite
```

常用参数

| 参数 | 说明 |
|---|---|
| `--validate-only` | 只校验不改写，先看问题清单（含未嵌入字体提示） |
| `--overwrite` | 覆盖已存在的输出 |
| `--keep-name` | 保留原文件名（默认输出 `*_ectd.pdf`） |
| `--no-recursive` | 不递归子目录 |
| `--no-keep-structure` | 不保留输入目录层级 |
| `--add-auto-bookmarks` / `--no-add-auto-bookmarks` | 超过 5 页无书签时是否自动补全（默认 `outline`；可选 `minimal` / `pages`） |
| `--subset-fonts` / `--no-subset-fonts` | 是否尝试嵌入字体子集（需 `fonttools`，默认关闭） |
| `--linearize` / `--no-linearize` | 是否尝试线性化（PyMuPDF 不支持时自动探测 `qpdf --linearize`） |
| `--delete-input` / `--no-delete-input` | 成功后是否删除源文件（**默认关闭**，安全保留源文件） |

## 核心增强能力（v2.0）
1. **深度 XSS 与活动对象剥离**：不仅清理页面注释、违规链接与附件，还深度置空 Catalog（`/OpenAction`、`/AA`、`/AcroForm`、`/XFA`、`/RichMedia`、`/JavaScript`、`/JS`、`/Names` 子字典）、Page（`/AA`）及全量 Xref 动作对象，并在写出后执行**二进制高危关键字复扫**，确保持久零残留。
2. **书签与初始视图规范（6.5 / 6.6 / 6.8 / 6.20 / 6.23）**：单次修复并扁平化多级折叠书签，统一 `GoTo + zoom=0`；有书签设 `UseOutlines`，无书签设 `UseNone`，页面布局 `OneColumn`。
3. **字体合规与未嵌入检测（6.26）**：映射 Base-14 内置字体名，检测并记录 `未嵌入字体数`，必要时提示人工在源文档导出阶段勾选「嵌入所有字体」。
4. **聚合审计日志**：`ectd_report.xlsx` 按原因聚合链接清理计数，新增 `XSS深度清理对象数`、`输出XSS复扫通过`、`未嵌入字体数` 列。

## 依赖
`pymupdf`、`pandas`、`openpyxl`、`fonttools`（可选安装系统 `qpdf` 以支持 6.22 线性化）

```bash
pip install -r requirements.txt
```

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
