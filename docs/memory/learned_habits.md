# Tier-2 演进式交付习惯与错题库 (Learned Habits & Error Playbook)

> **层级声明**：本文件为对话驱动自我闭环机制自动维护的 **Tier-2 补充性习惯库**。
> 任何情况下，**Tier-1 宪法规则（[AGENTS.md](../../AGENTS.md) §1–§13、`.cursor/rules/` 及全局准则）拥有最高只读优先级**；若存在任何歧义，一律以 Tier-1 为准。
> 最近编译时间：`2026-12-02 16:50:20` | 已晋升条目数：**1**

## Scope: `pdf_ectd`

- **[H-3070d966] eCTD PDF清理须彻底移除字典键而非置null并执行二进制复扫** (`error_pattern` | confidence=0.85 | occurrences=1)
  - **规范做法**：使用 scripts/pipeline/convert/pdf_ectd_converter.py 清理 Catalog/Page/Xref 中的 /OpenAction、/AA、/Names 等高危键时，须通过字典重建彻底移除键名并执行保存后二进制复扫。
  - **历史错因/避坑**：仅调用 xref_set_key(..., 'null') 会在 PDF 字节流中残留 /OpenAction null，可能触发注册核查软件静态扫描拦截。
  - **关联资产**：`scripts/pipeline/convert/pdf_ectd_converter.py`
  - **最近更新**：2026-12-02 16:50:20
