---
name: clinical-protocol-m11-docx
description: "Author, structure, and validate ICH M11 (CeSHarP, 2025-11 Step 4 Final) interventional clinical trial protocols as Word (.docx) documents fused with China NMPA regulatory formatting standards (SimSun/Times New Roman, A4 2.5cm margins). Use when drafting, migrating, or auditing clinical trial protocols, M11 templates, Estimands alignment (Section 3 <-> Section 10), Schedule of Activities (SoA), or running M11 cleanliness/skeleton checks."
license: MIT
compatibility: "Requires Python 3.10+ with python-docx and lxml."
allowed-tools: Read Write Edit Bash
metadata:
  version: "1.2.0"
  skill-author: "Scientific Skills for Clinical Trial Contributors"
  last-reviewed: "2026-12-16"
---
# ICH M11 电子结构化协调的临床试验方案 Word 生成与审校规范

## 1. 适用范围与定位

本 Skill 专用于依据 **ICH M11（CeSHarP，2025 年 11 月 19 日第 4 阶段终版）** 撰写、迁移与审校各期临床试验方案（涵盖化药、生物制品、疫苗、药械组合及细胞/基因治疗产品等药物干预性临床试验），并融合国内药品注册申报 Word 排版规范输出合规的 `.docx` 交付件。

- **与仓库其他 Word Skill 的边界**：
  - 本 Skill：临床试验方案（Protocol，ICH M11）
  - `csr-stage-docx-workflow`：临床试验总结报告/阶段性小结（CSR，ICH E3）
  - `word-audit-report-format`：审核报告、稽查发现与 DCF 意见表
  - `clinical-docx-editing`：底层 OOXML 样式清理与批量文本替换

---

## 2. ICH M11 核心刚性规则

### 2.1 标题骨架与层级锁定（不可删、不可改、不可乱插）

- **1 级标题（L1，第 1–14 节）**：严格锁定 14 个标准 L1 标题，**严禁删除、修改名称或新增 L1 标题**；若某章节不适用于当前试验，必须保留标题并在正文注明“不适用”。
- **2 级标题（L2）**：**严禁删除或修改标准 L2 标题**；不适用时保留标题并注明“不适用”。仅在确有必要时，方可在所属 L1 章节**末尾**追加新的 L2 标题。
- **3 级 / 4 级标题（L3 / L4）**：M11 模板中黑色标示的 L3/L4 默认保留（不适用时保留并注明“不适用”）；蓝色标示的 L3/L4 为可选章节，可根据试验特征保留、修改或删除，剩余标题须保持连续编号。

完整 14 章骨架及疫苗领域逐节映射详见：[M11 14 章完整骨架与疫苗领域映射表](references/m11_skeleton_and_vaccine_mapping.md)。

### 2.2 四项全篇协调术语（强制统一）

1. **临床试验**：提及干预性临床试验时统一使用“临床试验”（替代“临床研究”）。
2. **试验参与者**：提及同意参与试验的个体时统一使用“试验参与者”（替代“受试者”“观察对象”“健康志愿者”或笼统的“患者”）。
3. **试验干预**：作为通用术语统称预先规定的治疗、预防或诊断制剂（含疫苗、药物、生物制品等）；疫苗具体组成与用法在第 6 节展开。
4. **盲法**：统一使用“盲法”（替代“设盲”）。

### 2.3 标题页与修正案治理

- **标题页顺序固定**：按 M11 标准顺序排列（申办者保密声明 → 完整标题 → 首字母缩写词 → 申办者方案编号 → 原始方案[是/否] → 版本号/日期 → 修正案号/修订范围 → 试验药物编码/名称 → 试验分期 → 通俗语言短标题 → 申办者/共同申办者/当地申办者名称及法定地址 → 器械生产商[如适用] → 多国监管/注册编号[如 NMPA IND、NCT、WHO/UTN] → 申办者批准及签名 → 医学专家联系方式）。
- **当前修正案前置、既往修正案后置**：文首仅保留**当前修正案详情**（含批准时大致入组人数/比例、受控列表主/次修订原因、以及**两项强制“是/否”实质性影响判定**：是否影响试验参与者安全/权益、是否影响临床试验数据可靠性与稳健性）。既往历次修正案全部移至 **12.3 既往方案修正案**。

### 2.4 方案概要（第 1 节）结构化减重

- `1.1.1 主要和次要目的及估计目标`：使用自然、非技术（外行）语言简述，避免直接复制第 3 节技术细节。
- `1.1.2 总体设计`：采用**受控术语键值表**呈现（人群类型、干预模式、MedDRA 首选术语诊断/状况、对照类型、年龄上下限与单位、研究中心分布与地理范围、干预分配方法、主方案/分层/药械组合/适应性设计标识、组数、盲法与盲法角色、目标/最大例数、干预与试验总持续时间、独立/其他委员会）。受控允许值与 NCI C-code 详见：[M11 受控术语与 NCI C-code 核心参考表](references/m11_controlled_terminology.md)。
- 严禁在 `1.1` 中大段复制入排标准、暂停/终止标准或操作细则，统一通过交叉引用指向正文第 4–9 节。
- `1.2 试验示意图` 与 `1.3 活动时间表（SoA）` 独立成节置于文首。

### 2.5 第 3 节（估计目标）↔ 第 10 节（统计分析）1:1 强耦合

- 第 3 节按每个具体目的独立编号（`3.1.1 主要目的 1`、`3.2.1 次要目的 1`、`3.3.1 探索性目的 1`），并在其下附结构化估计目标表（`人群`、`治疗`、`终点`、`群体层面汇总`、`其他伴发事件及策略`；非评估治疗效应的早期探索性试验至少保留`终点`行）。
- 第 10 节统计分析（`10.4.1`、`10.5.1`）必须与第 3 节目的编号 **1:1 一一对应**，并在每个目的下展开固定子结构：`统计分析方法`、`数据处理`、`缺失数据处理`、`{敏感性分析}`、`{补充分析}`。

---

## 3. Word 文档生成与国内注册排版融合规范

M11 模板明确允许字体、字号与页边距根据国家/地区监管要求调整，因此本规范与仓库既有国内注册排版标准（`AGENTS.md` §10 & §13）完全兼容并协同生效：

1. **页面与字体基准**：
   - 纸张：国际标准 A4（297 mm × 210 mm），上、下、左、右页边距统一设为 **2.5 cm**。
   - 字体：中文统一使用 **宋体（SimSun）**，英文及数字统一使用 **Times New Roman**；正文与标题默认纯黑色（`#000000`）。
   - 生成或清洗文档时复用 `scripts/pipeline/export/docx_builder.py` 的 `apply_cn_en_fonts(doc)` 锁定样式字体。
2. **原生大纲样式硬约束（导航窗格/书签可见性）**：
   - **严禁**使用脱离大纲级别的自定义标题样式（如 `1级标题`、`我的标题`、`研究题目标题`）；必须使用 Word 原生 `Heading 1`–`Heading 4`（对应 OOXML `w:outlineLvl` 0–3），确保 L1–L3 在 Word 导航窗格及导出 PDF 书签视图中 100% 可见。
3. **表格与 SoA 排版规范**：
   - 所有表格默认铺满所在节版心（`w:tblW` 设为 `5000 pct`），启用跨页表头重复（`w:tblHeader`）；启用行防跨页断行（`w:cantSplit`）前须评估长行高度，避免产生孤标题页或空表头页。
   - 表注（`注：...`）字号与所属表格内正文字号一致，段前间距 `0.5 行`，行距 `1 倍行距`；图题与表题采用 `1.5 倍行距`。
   - `1.3 活动时间表（SoA）` 访视列较多时，允许使用独立分节符切换为**横向页面**（需同步按横向版心重新分配列宽）。
4. **色彩豁免与定稿清场规则**：
   - 正文中的交叉引用（如“见第 6.7 节”“表 3-1”）及超链接允许采用**正蓝色**（Clean 校验自动豁免）；其余正文严禁残留红/蓝审阅字色或黄底高亮。
   - **定稿清场（Finalization）**：交付前必须彻底删除第 0 节说明、所有红色说明性文本、所有字符级灰色底纹（`w:rPr/w:shd`）、所有未替换的 `<尖括号>`、`[方括号]` 受控提示及 `{大括号}` 条件标记，并将保留的可选蓝色文本重设为常规黑色。

---

## 4. 标准工作流与自动化校验工具

按顺序执行以下复用链路完成方案生成与合规核验：

1. **结构化单源驱动生成（推荐）**：基于 JSON/YAML 清单调用 `scripts/pipeline/export/m11_protocol_builder.py` 一键生成完整方案（支持原生 `TOC` 目录域、页眉/居中页码、多张并列横向 SoA、多行合并表头复杂表格、自适应版心流程图 `image`、多级列表 `list`、任意 L3/L4 块 `heading`、附加附录 `extra_l2`、行内正蓝交叉引用 `[[target|显示文本]]`、受控 `<w:sdt>` 标签及 USDM JSON；示例清单：[疫苗方案 M11 结构化示例清单](references/protocol_m11_vaccine_example.json)）：
   ```bash
   python scripts/pipeline/export/m11_protocol_builder.py <manifest.json> --docx <protocol.docx> --usdm-json <usdm.json> [--refresh-toc-com]
   ```
2. **底层字体与版式精修**：如需二次调整既有 `.docx`，调用 `scripts/pipeline/export/docx_builder.py`（`apply_cn_en_fonts`、`enable_table_row_cant_split`、`add_sdt_content_control`、`strip_docx_comments`）。
3. **M11 定稿洁净度校验（Mandatory）**：
   ```bash
   python scripts/pipeline/validate/docx_clean_validator.py <protocol.docx> --m11
   ```
   检查项：红/蓝审阅字色、黄底高亮、残留批注、第 0 节残留、run 级灰底纹、未替换 `<...>` / `{...}` / M11 `[...]` 占位符。
3. **M11 骨架、大纲层级与交叉引用校验（Mandatory）**：
   ```bash
   python scripts/pipeline/review/audit_protocol_crossrefs.py <protocol.docx> --m11
   ```
   检查项：内部章节/图表交叉引用闭合、14 个 L1 与标准 L2 完整性、标题 `outlineLvl` 导航窗格可见性、第 3 节↔第 10 节目的编号 1:1 映射、协调术语一致性提示。
4. **数值与文字质量辅助核查（按需）**：
   - `scripts/pipeline/review/audit_protocol_numeric_consistency.py`
   - `scripts/pipeline/review/scan_protocol_text_quality.py`
5. **渲染视觉核验（交付前）**：
   ```bash
   python scripts/_tools/preview_docx.py <protocol.docx>
   ```
   确认无跨页断表、孤标题页、空表头页或横向 SoA 越界。

---

## Pre-flight Check

Before authoring, migrating, or auditing an ICH M11 protocol `.docx`, the agent MUST:
1. Verify the target `.docx` or source inputs exist and back up any existing deliverable before modification.
2. Confirm whether the trial uses a legacy sponsor template or follows ICH M11 Step 4 (default for new protocols).
3. Load [M11 14 章完整骨架与疫苗领域映射表](references/m11_skeleton_and_vaccine_mapping.md) and [M11 受控术语与 NCI C-code 核心参考表](references/m11_controlled_terminology.md) before drafting sections or tables.

## Post-execution Validation

After generating or updating an ICH M11 protocol `.docx`, the agent MUST:
1. Run `python scripts/pipeline/validate/docx_clean_validator.py <protocol.docx> --m11` and confirm `✅ CLEAN` (zero unresolved placeholders, grey shading, or review traces).
2. Run `python scripts/pipeline/review/audit_protocol_crossrefs.py <protocol.docx> --m11` and confirm L1/L2 skeleton completeness, valid `outlineLvl` headings, and Section 3 <-> Section 10 objective alignment.
3. Report validation results in a concise Markdown summary table before delivery.
