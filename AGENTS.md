# Workspace & Agent Guidelines

## 1. 操作范围限制 (Workspace Boundary - Strict)

- **项目根目录**：当前仓库根目录 (`<REPO_ROOT>`)。
- **强制规则**：后续所有任务的操作（包括读取、创建、修改、删除文件以及命令执行）必须**严格限制在当前项目根目录及其子目录内**。
- **绝对禁止**：严禁创建、修改、删除或影响项目文件夹之外的任何文件或系统路径。

## 2. Git 提交信息规范 (Git Commit Convention - Strict)

- **语言规范**：所有 Git 提交信息（Commit Messages）**必须优先/尽量采用英文表述（English-first）**。
- **格式标准**：遵循 Conventional Commits 规范（例如 `feat:`, `fix:`, `refactor:`, `chore:`, `audit:` 等），语义清晰、简明扼要。

## 3. 脚本文件管理机制 (Script Management - Strict)

- **创建即落位与写入拦截 (Direct Placement & Write Pre-Check)**：严禁在仓库根目录或其他非归档目录中散落临时脚本，且**严禁直接在 `scripts/` 根目录新建或留存任何 `.py` / `.ps1` / `.sh` / `.cmd` / `.bat` 脚本**（即禁止写入 `scripts/<file>.py`）。**【强制动作】：在调用任何写入或创建脚本文件的工具之前，Agent 必须执行路径校验（Pre-Check）——新脚本必须一步到位落位至下列合法子目录之一，否则严禁写入并须立即修正目标路径：**
  - **通用可复用模块**（含参数化、无项目硬编码路径的通用解析/转换/导出/校验逻辑）→ `scripts/pipeline/<ingest|extract|transform|convert|export|literature|review|validate>/`
  - **仓库维护、自检、索引与预览工具** → `scripts/_tools/`
  - **特定项目或单次具体任务专用定稿脚本**（含特定项目/数据文件路径、或仅服务于单次交付物生成）→ `scripts/tasks/`（受 `.gitignore` 本地隔离，不提交至公开远程仓库；该目录下定位仓库根目录须使用 `REPO_ROOT = Path(__file__).resolve().parents[2]`）
  - **外部只读子项目** → `scripts/clinical-automation/`（严禁向其中写入新脚本）
- **交付前硬门禁与索引同步 (Pre-Delivery Gate — Mandatory)**：每次新建或修改脚本并完成任务后，必须立即删除中间过渡版本（如 `_v1.py` 至 `_v9.py`），并执行 `python scripts/_tools/generate_scripts_index.py --check` 核验 `scripts/` 根目录零散落脚本且索引未过期；若新增或修改了 `scripts/pipeline/` 或 `scripts/_tools/` 中的模块，须先运行 `python scripts/_tools/generate_scripts_index.py` 刷新 `scripts/SCRIPTS_INDEX.md`。本规范作为项目级长期记忆自动生效，后续所有任务默认按此执行。
- **迭代清理机制**：在执行多轮迭代任务时（例如 V1 到 V10 版本的生成），一旦确认生成了最终版（Final/Latest），Agent **必须主动清理** 之前的过渡废弃脚本（如 `_v1.py` 至 `_v9.py` 等中间产物），只保留最终的执行脚本并进行重命名定档（如 `scripts/tasks/generate_[topic]_final.py`）。
- **文件命名规范**：脚本文件应具有自描述性（Self-descriptive），拒绝含糊不清的名称（如单纯的 `test.py` 或 `gen_docx.py`），应当准确指代其生成的报告内容。

### 3.1 豁免：vendored 子项目 `scripts/clinical-automation/`

该目录是从 `ZimaBlue123/Clinical-Data-Automation` **整体迁入的外部子项目**
（保留完整提交历史），以下规则在**该目录内部不适用**：

| 规则 | 在子目录内的处理 |
|---|---|
| 脚本必须自描述命名 | 不适用：保留原有 `01_` … `34_` 编号目录与原有文件名 |
| 迭代清理过渡脚本 | 不适用：不得删除子目录内的任何脚本来"清理" |
| 依赖统一在根 `requirements.txt` | 不适用：子目录使用自己的 `requirements.txt`，**禁止**合并进根目录 |
| 根 `README.md` / `AGENTS.md` 覆盖 | 子目录有自己的同名文件，二者互相独立 |

- **约束**：新增脚本**不得**放进该子目录；它只作为只读能力库使用。
- **规则冲突时**：一律以本文件（仓库根 `AGENTS.md`）为准，子目录内的 `AGENTS.md` 仅作参考。
- **能力入口**：`skills/clinical-*`、`skills/document-format-convert` 等 SKILL.md
  是调用这些脚本的推荐入口，**不要绕过它们直接改子目录里的脚本**。

## 4. 强制代码与技能复用 (Mandatory Code & Skill Reuse)

- **核心原则**：严禁在未排查现有资产的情况下“重复造轮子”（Reinventing the wheel）。
- **执行 SOP (Pre-Flight Check)**：在着手编写任何新脚本或提供复杂解决方案之前，Agent **必须强制执行**以下前置排查：
  1. **快速检索脚本能力索引**：优先读取 [`scripts/SCRIPTS_INDEX.md`](scripts/SCRIPTS_INDEX.md)（含功能摘要、CLI 参数与公开 API）或执行 `python scripts/_tools/generate_scripts_index.py --search <keyword>`。该检索同时覆盖 `scripts/pipeline/`（`ingest/`、`extract/`、`transform/`、`convert/`、`export/`、`literature/`、`review/`、`validate/`）、`scripts/_tools/`、`scripts/clinical-automation/` 以及 `skills/*/scripts/` 中的全部模块。
  2. **查阅内置技能**：浏览 [`SKILLS_INDEX.md`](SKILLS_INDEX.md) 或提示词中的 `<skills>` 列表，确认是否有官方或项目定制的 Skill 可直接处理该任务。
  3. **在回复/计划中显式记录检索结论**：注明“已复用 `<模块>`”或“检索 `<keyword>` 无命中，新建 `<路径>`”，不得跳过本步骤。
- **扩展与优化**：只有在确认现有工具库无法直接满足需求时，才允许基于现有通用模块（如 `scripts/pipeline/ingest/docx_reader.py`、`scripts/pipeline/ingest/rtf_reader.py`、`scripts/pipeline/extract/table_extractor.py`、`scripts/pipeline/transform/rate_ci_methods.py`、`scripts/pipeline/transform/immunogenicity_stats.py`、`scripts/pipeline/export/docx_builder.py`）进行扩展开发；新增通用能力后应运行 `python scripts/_tools/generate_scripts_index.py` 刷新索引（`--check` 可校验索引是否过期）。
- **任务脚本归宿**：特定项目/批次专用、含硬编码路径的脚本**不得**散留在 `scripts/` 根目录；任务完成后应将其中的通用算法沉淀进 `scripts/pipeline/`，特定项目或单次具体任务的最终定稿脚本归档至 `scripts/tasks/`（受 `.gitignore` 本地隔离，不进入公开提交），其余过渡/临时草稿脚本直接删除（仓库不再保留 `scripts/_archive/`），确保 `scripts/` 根目录零散落脚本。

## 5. 严格输出与认知护栏 (Strict Output & Cognitive Guardrail)
- **无废话原则 (Zero-Filler)**：在处理临床数据提取、报告审查或与自动化管道交互时，Agent 必须直接输出结果。严禁使用诸如 Here is the..., Hope this helps! 等过渡性或客套话。若需要输出 JSON/代码，必须且只能输出代码块，防止破坏下游的 Parser。
- **强制指令**：全面应用 skills/clinical-strict-extractor 规范，所有多步任务必须量化并编号。确保内容高信噪比。
- **专业书面表达规范 (Formal & Professional Terminology - Strict)**：在所有回复、方案审阅意见、分析报告及项目组沟通文案中，统一使用正式、规范、专业的书面临床/学术用语（如“确定”“最终确定”“决策”“审议”等），严禁或尽量避免使用“拍板”等过于口语化、非专业的表达。本规范作为项目级默认准则长期自动生效。

## 6. 批量操作安全协议 (Batch Operation Safety Protocol - Strict)

> **背景**：2026-10-03 事故复盘——一次批处理正则替换脚本对 150+ 个 `SKILL.md` 文件执行了未经验证的写入，导致三轮连续 CI 失败（YAML 畸形值、字段错位、换行吞噬）。以下规则旨在永久杜绝此类问题。

### 6.1 批量写入前置验证 (Pre-Write Validation — Mandatory)

当 Agent 需要对 **≥3 个文件** 执行批量修改（包括正则替换、模板注入、frontmatter 重写等）时，**必须**按以下 SOP 执行：

1. **Dry-Run 先行**：先在 ≤3 个样本文件上执行修改并打印 diff，肉眼确认输出符合预期后，再扩展到全量文件。
2. **结构化后验证 (Post-Write Spot Check)**：全量修改完成后、`git add` 之前，**必须**至少抽查 3 个代表性文件（首个、中间、末尾）的关键修改区域，确认无畸形输出。
3. **YAML 专项校验**：若修改涉及 YAML frontmatter，必须对修改后的文件执行以下检查：
   - `---` 开闭标记各自独占一行
   - 所有 `key: value` 的冒号后有空格
   - 含特殊字符的值已加双引号（如 `skill-author: "K-Dense Inc."`）
   - 字段层级正确（如 `version` 在 `metadata:` 缩进下）

### 6.2 正则替换防御性编码 (Defensive Regex Rules)

- **禁止贪婪通配**：涉及文件结构边界（如 `---`）的正则，必须使用非贪婪匹配 (`*?`) 并显式锚定行首/行尾。
- **保留换行**：任何 `re.sub` 替换的 `ReplacementContent` 必须显式保留原始内容中的换行符 `\n`，严禁隐式吞掉行边界。
- **避免多层引号嵌套**：替换结果中不得产生连续双引号 (`""`) 或引号缺失，替换后应断言引号配对正确。

### 6.3 推送前 CI 预演 (Pre-Push Gate)

- 若项目配有 CI 测试（如 `.github/workflows/skill-tests.yml`），在 `git push` 前应优先在本地执行等效验证（如运行 `python -m pytest tests/_meta -q` 与 `python scripts/_tools/generate_scripts_index.py --check`），或至少确认修改文件的 YAML 可被 `python -c "import yaml; yaml.safe_load(open(...))"` 正常解析。
- **严禁盲推 (No Blind Push)**：禁止在批量修改后未经任何验证直接执行 `git push`。

## 7. 临床科研与理论分析安全前置准则 (Clinical Research & Theoretical Analysis Guardrail)

- **核心定性 (Pure Theoretical & Regulatory Context)**：本工作区内所有任务（包括但不限于 CSR/SDR 报告审阅、免疫学与生物统计数据核查、文档图表对齐、分析代码编写），**严格限定在已开展/已获批的临床试验回顾性数据审核、统计学参数交叉校验、ICH/GCP 法规文件审阅、生物信息学理论计算与学术报告撰写范畴**。严禁将任何学术讨论或理论数据分析泛化、臆测为实际有害生物制剂合成或双重用途（Dual-use）风险行为。
- **输出表达规范化 (Safe Phrasing & Neutral Scientific Framing)**：在生成分析报告、代码注释与交互回复时，主动采用中立规范的学术、统计与法规术语（例如“回顾性临床试验报告”、“CSR/SDR数据核对”、“FAS/PPS统计分析集”、“终点判定阈值”），规避可能被关键词安全过滤器误判的敏感隐喻或模糊表达。
- **前置安全语境锚定 (Pre-framing Mechanism)**：在处理涉及病毒、病原体、疫苗或免疫原性等高敏感度学术词汇时，自动在前置逻辑中明确“理论分析与合规审阅”语境，消除安全过滤器的误判阻断。

## 8. 成果文件版本控制与备份规范 (Deliverable Versioning & Backup - Strict)

- **核心原则**：严禁直接覆盖用户的交付成果（Excel 报表、Word 文档、分析清单等）的历史版本。
- **备份机制**：每次在对已生成的交付文件进行修改或生成新版本之前，**必须先将原文件另存为备份文件（如 `_backup.xlsx`、`_v1.xlsx` 等）**，新版本使用递增版本号（如 `_v2.xlsx`）或在确保旧版本已有独立备份的前提下保存，保证历史版本完整可回溯、永不丢失。

## 9. GraphPad（Prism）图表入 PPT 的 OLE 嵌入规范 (GraphPad Prism OLE Embedding in PPT - Strict)

- **核心原则**：凡是将 GraphPad（Prism）绘制的图表放入 PPT（`.pptx`），**一律直接「复制 → 粘贴」为 OLE 嵌入对象**（如通过 PowerPoint COM / 剪贴板粘贴或保留原 PPT 中的 OLE 嵌入对象及 `ppt/embeddings/` 构件），完整保留源文件内嵌的原始数据，确保在 PowerPoint 中**双击即可在 GraphPad Prism 中打开并编辑数据**。
- **严格禁止**：**严禁**将 GraphPad（Prism）图表转换为 PNG/JPG 等静态图片、截图，或另用 `matplotlib` / 其他绘图库重绘替代。
- **交付核验**：生成或修改含 GraphPad（Prism）图表的 PPT 后，应确认 `ppt/embeddings/` 中的嵌入对象完好未丢失（可复用 `scripts/pipeline/review/compare_pptx_package.py` 做包完整性校验）。
- **长期效力**：本规范作为默认操作准则长期自动生效，后续所有同类任务均默认按此执行，无需用户逐次提醒。

## 10. Word 交付文档 Clean 校验与零跨页表格排版规范 (DOCX Clean Validation & Zero-Split Table Layout - Strict)

- **Clean 校验（Mandatory Clean Validation）**：凡是新建或修改交付类 Word 文档（`.docx`），交付前**必须**运行 `scripts/pipeline/validate/docx_clean_validator.py` 进行校验，确保输出结果通过（`✅ CLEAN`：正文及标题无红/蓝字体、无黄色高亮填充、无残留审阅批注；注：正文中的交叉引用链接如参考文献序号、图表交叉引用与超链接允许采用正蓝色，见第 13 节豁免规则）。
- **零跨页表格排版（Zero-Split Table Layout）**：
  - 保持文档版面精简、紧凑、专业，**严禁**大型表格在页边界出现尴尬跨页折断；应将超长清单/方案摘要拆分为逻辑清晰、**单页可完整容纳的模块化表格**，合理设置页面边距、字体字号与单元格内边距，并通过战略性分页符保证各表格独立成页或完整呈现于单页之内。
  - 所有表格均应启用行防跨页断行（`w:cantSplit`，复用 `scripts/pipeline/export/docx_builder.py` 的 `enable_table_row_cant_split`）与跨页表头重复（`w:tblHeader`）作为兜底保障，同时注意中英文表头无生硬断词。
- **表格窗口自适应排版（AutoFit Window — Default）**：新建或优化 Word 文档表格时，默认按 Word「根据窗口自动调整表格」规范设置——`w:tblW` 设为 `w:w="5000" w:type="pct"`（100% 铺满所在节版心），清除多余 `w:tblInd`，各列 `w:tcW` 按比例以 `pct` 分配（合计 `5000`）且 `tblGrid` 匹配所在节实际版心宽度（纵向/横向分别适配），确保表格左右边缘与版心严格齐平；仅当表格包含超长不可折行字符串（如完整 URL/DOI）时，在总宽铺满版心的前提下采用 `w:tblLayout="fixed"` 锁定合理列宽，避免单列被撑爆。
- **长文本表格防孤标题 / 空表头 / 截断规范（Long-Cell Row-Height & Anti-Orphan Rule）**：
  - 为表格启用行防跨页断行（`w:cantSplit`）前，**必须评估长文本数据行的实际行高是否超过所在节单页可用高度**；若单行高度超出一页，强设 `w:cantSplit` 会迫使 Word 将表格推向下一页，导致**「孤标题页（仅有表题无表格）」「空表头页（仅有表头无数据行）」或「超长行文本被截断」**。
  - **标准处理顺序**：① 优先优化列宽比例（长摘要/正文列分配 ≥50% 宽）并收紧表内排版（如表头 9.5 pt、正文 9 pt、1.15 倍行距、段前段后 0 pt、单元格上下边距 40 dxa），使各数据行高度控制在单页可完整容纳范围内；② 为表题设置 `w:keepNext` 与表头绑定；③ 若个别超长行经排版优化后仍必然超过单页高度，**仅为该超长行移除 `w:cantSplit`**（保留 `w:tblHeader` 跨页表头重复），避免空页或文字截断。
- **渲染视觉核验（Visual QA）**：交付前应调用 `scripts/_tools/preview_docx.py` 经 Word COM 导出渲染页图并逐页检查，确认无任何跨页表格折断、孤标题页、空表头页、尾部零星溢出、文字截断或版式错位后再清理临时预览目录。
- **Word 审阅批注条目化排版规范（Structured Multi-Point Comment Formatting）**：在 Word（`.docx`）文档中插入批注时，若单条批注包含多项意见或要点，**严禁将所有内容堆写在同一段落中**；每讲完一点必须**另起一行**，并使用统一的 bullet 符号（如 `• ` 或 `- `）逐条分隔呈现，确保批注层次分明、便于审阅人逐项阅读与核对。批注采用极简无标题风格，**严禁**添加中括号标题（如 `【...】`）或 `P0`、`P1`、`P2` 等内部优先级标签，直接以 `• ` 分条陈述意见。
- **Word 审阅批注精准定位、防误报与极简表述准则（Word Review Comment Precision & Anti-False-Positive SOP）**：
  1. **自动编号 XML 复核（防伪缺失误报）**：严禁仅凭纯文本判定“序号/脚注缺失”，须核查 `<w:numPr>`（利用 `scripts/pipeline/extract/extract_docx_tracked_text.py` 的 `[AUTO-NUM]` 标记或 Word COM 渲染抽查）确认真实缺失后再提报。
  2. **新版本零继承独立重扫**：凡用户上传新版本或手工修订副本（如 `-修订版.docx`），所有拟提报问题必须在该最新文件 `final` 文本上独立重跑命中校验，严禁沿用上一版结论。
  3. **批注落位三不原则（不落目录 / 不跨节合并 / 简单错误极简化）**：强制从 `TablesOfContents(1).Range.End` 之后搜索正文（**零目录批注**）；问题在哪一小节就标在哪一行（**不跨节合并**）；序号、跳号、漏字、词典版本等简单错误**极简一句话直给**。
  4. **统计方法跨项目对照先判分期与样本量**：参照既往项目（如 I 期 vs II 期）时，先核对分期与单组样本量量级（如 $N \le 30$ 小样本精确法 vs $N \ge 40$ 大样本 M-N 法）的适用前提，不机械照搬。
  5. **草案期噪音过滤**：审阅草案版 SAP/TFL 时，默认过滤模板占位符（如 `清单XXX`、`XX.XX` 占位小数位）及历史批注已确认共识，聚焦影响统计推断、方案一致性或编程索引的实质缺陷。
- **Word 修订留痕去格式噪音规范（Track Changes — Content Only, No Formatting Revisions）**：以修订模式（Track Changes）修改 Word（`.docx`）文档时，**仅保留文本插入（`w:ins`）、文本删除（`w:del`）及审阅批注（Comments）痕迹**，不保留格式变动修订痕迹；交付前须清除全部格式修订节点（`w:rPrChange`、`w:pPrChange`、`w:tblPrChange`、`w:tcPrChange`、`w:trPrChange`、`w:sectPrChange`、`w:tblGridChange`、`w:numberingChange`），保持审阅面板简洁聚焦。
- **长期效力**：本规范作为项目级默认操作准则长期自动生效，后续所有 Word 文档生成与修改任务均默认按此执行，无需用户逐次提醒。

## 11. Excel 交付文档批注排版与完整性校验规范 (Excel Comment Layout & Integrity Validation - Strict)

- **批注字体动态适配（Comment Font Adaptation）**：准确区分单元格标签与 Excel 批注（Comment）。批注字体与字号不得硬编码写死，应与当前工作表所用字体保持一致，并随表格正文字号动态适配调节（例如正文为 9.5–10 pt 时，批注采用 11 pt 并开启 `AutoSize = True`），确保视觉协调且文字完整无裁切。
- **批注位置固定贴近表头（Comment Proximity & Anchoring）**：凡在表头或数据单元格添加 Excel 批注，交付前应通过 Excel COM 统一调整批注框位置，将其固定锚定在所属单元格附近（如 `Left = cell.Left + 8`、`Top = cell.Top + cell.Height + 6`），杜绝批注框远离目标单元格漂移或遮挡正文。
- **常规完整性校验（Mandatory Excel Integrity Check）**：凡新建或修改交付类 `.xlsx` 文件，交付前必须执行常规完整性审核：通过 Microsoft Excel COM 执行全表公式重算（`CalculateFullRebuild()`）并保存，并可复用 `scripts/pipeline/validate/xlsx_integrity_validator.py`（支持 `--recalc-com`）核验全表零公式错误（无 `#REF!`、`#NAME?`、`#VALUE!`、`#N/A`、`#DIV/0!`、`#NUM!`）、所有数据验证（下拉菜单）引用有效且现有数据无非法值，以及关键计算与汇总结果 100% 一致。
- **长期效力**：本规范作为项目级默认操作准则长期自动生效，后续所有 Excel 生成与修改任务均默认按此执行，无需用户逐次提醒。

## 12. 周报整理与更新规范及中国工作日日期准则 (Weekly Summary Excel SOP & CN Workday Calendar - Strict)

- **中国国内工作日日期规范（CN Workday Calendar）**：凡涉及周报周次起止日期、工作计划排期及项目时间推算，**一律基于中国国内实际工作日**，自动跳过法定周六、周日双休日及中国常规法定节假日（元旦、春节、清明节、劳动节、端午节、中秋节、国庆节等）；遇长假或调休时按实际工作日范围标注或合并跨周（标题格式：`{YYYY}年第{WW}周（YYYYMMDD-YYYYMMDD）`）。
- **文件命名与版本留存**：遵循 `{User}-{YYYY}年第{WW}周工作总结与计划-{YYYYMMDD}.xlsx`，严格保留历史周原件不覆盖；按年度分工作表（如 `{User}-2026`），每周在右侧横向新增 2 列（奇数列 `周工作计划`、偶数列 `周工作总结`）；`{User}` 实名映射保存在本地私有忽略文件 `docs/memory/personal_habits.local.md`。
- **结构归类与文字习惯**：
  - 纵向固定三大模块 16 行项（IND项目进展 / 临床在研工作 / 其他工作），无进展或无计划统一填写 `/`（水平垂直居中）。
  - **计划列与总结列统一分期标识**：`周工作计划`与`周工作总结`两列均统一按项目与临床分期（`P1：`、`P2：`、`P3：`、`EOP2：`、`特殊人群：`等，统一替代既往 `1期`/`2期`/`3期` 写法）分类；多条内容使用 `1、`、`2、` 顿号编号并以单元格内换行（`\n`）分隔，单条简短记录可直接同行书写省略 `1、`；重复审阅/更新轮次合并并标注 `（2 Rounds）` 等。
  - 采用高密度短语式表达（「核心文件/事项 + 动作 + 协同角色/状态」），省略主语与句末句号，专业术语、英文缩写/英文词与中文相邻时（无论前面有中文修饰还是后面衔接中文，如「终末 CSR 待定稿」「终末 DRR 待定稿」「审阅并回复 ST」）均统一以 1 个半角空格隔开并保持全文前后一致（中文标点紧贴文字不额外加空格；不追溯修改历史已归档周），补充说明使用中文全角括号 `（）`；仅属临时协助或已告一段落的事项默认不写入下周计划。
- **排版样式与红蓝滚动高亮机制**：
  - 第 1 行合并两列（天蓝 `#51C7E9` 底色 + 宋体 10pt 加粗白字），第 2 行子表头（浅蓝 `#C1E9F2` 底色 + 微软雅黑 10pt 加粗黑字），正文区统一宋体 10pt 常规、自动换行、垂直居中、四周细实线边框，有内容左对齐、`/` 居中；近期活跃周列宽统一设为 `41.75`，按内容换行数动态调整行高避免文字裁切，保持冻结前 2 行 2 列并将可视起点右移至最新周。
  - **局部富文本红蓝滚动高亮**：最新一周“周工作总结”中主要完成的核心文件/交付物关键词使用局部**红色（`#FF0000`）**高亮；每次更新新一周时，将上一周总结中的红字统一转为历史周**蓝色（`#0070C0`）**；“周工作计划”列沿用蓝色（`#0070C0`）局部高亮。
  - **项目名称列动态淡蓝底色标识（`B3:B15`）**：每次更新周报时，依据最新一周“周工作总结”列是否有实际工作动态更新 `B3:B15` 项目名称单元格底色——当周有涉及工作的项目填充淡蓝色（Office 主题色 Accent 5 +60% 淡色，`theme=8, tint=0.60`，约 `#BDD7EE`）；当周无工作（填写 `/`）的项目清除底色设为无色；非项目类工作（`B16:B18`，其他工作 1/2/3）不标注底色，始终保持无色。
- **技术实现与完整性核验**：优先基于复制的新文件通过 Microsoft Excel COM（`win32com.client`，`GetCharacters` 处理局部着色）更新，完整保留历史工作表嵌入图片与格式，交付前执行 `CalculateFullRebuild()` 重算并核验零公式错误。
- **长期效力**：本规范作为项目级长期记忆自动生效，后续周报更新及日期计算均默认按此执行，无需用户逐次提醒。

## 13. 国内注册资料 Word 格式规范与长期默认排版准则 (CN Regulatory DOCX Formatting Standards - Strict)

- **适用范围**：作为项目级长期默认规范，适用于后续所有新建及排版调整的 Word 文档（`.docx`），不追溯修改已交付历史文件；若任务明确要求沿用既有特定模板（如某份已有母版）则以该任务指定模板为准。
- **固定默认项（Default Fixed Rules）**：
  - **纸张与页边距**：国际标准 A4（297 mm × 210 mm），**上、下、左、右页边距默认统一设为 `2.5 cm`**。
  - **字体**：**中文字体默认统一使用宋体（SimSun）**，**英文及数字默认统一使用 Times New Roman**；常规正文与标题颜色默认纯黑色（`#000000`）。
  - **图表标题与表注排版规范（Caption & Table Note Spacing/Size — Default）**：图题与表题默认采用 **1.5 倍行距**；紧随表格下方的表注（`注：...`）**字号与所属表格内正文字号保持一致**，**段前间距默认设为 0.5 行**，**表注内容行距默认采用 1 倍行距（单倍行距）**（不再使用 1.5 倍行距）。
  - **参考文献引文序号上标与交叉引用规范（Superscript Citation Cross-References — Default）**：正文与表格中的参考文献引文序号（如 `[1]`、`[2–4]`）默认统一设为**正蓝色（`#0000FF`）上标（`superscript`）**（除非用户明确指定其他颜色）；采用 Word 交叉引用域（`REF`）时，域代码必须附加 `\* CHARFORMAT`（如 `REF _Ref_N \h \* CHARFORMAT`），防止 Word 更新域（F9 / COM `Fields.Update()`）时将引文序号重置为非上标普通基线文本或默认字体颜色。
  - **大纲级别与导航窗格层级规范（Outline Levels & Navigation Pane Hierarchy — Default）**：所有新建或重构的 Word 交付文档（`.docx`）各级章节标题**必须**使用 Word 原生标题样式（`Heading 1` / `Heading 2` / `Heading 3`）并确保对应 `<w:outlineLvl>`（`0` / `1` / `2`）正确设置，以在 Word 导航窗格（Navigation Pane）中清晰呈现多级结构并支持自动目录；严禁仅用加粗普通正文段落冒充章节标题。
- **弹性可调项（Flexible Baseline — 字号、行距、页眉、页脚、页码等）**：
  - **无特殊排版要求时**：默认参照国内《药品注册申报资料格式体例与整理规范》执行——中文正文不小于小四号（12 pt）、表格与脚注不小于五号（10.5 pt）、申报资料封面加粗四号（14 pt）、项目目录小四号（12 pt）、英文叙述性文本推荐 12 pt、行距不小于单倍行距；每页包含唯一性主题页眉或页脚及居中页码。
  - **有额外排版要求时**：当任务明确要求**页面精简压缩、表格尽量不跨页/单页完整容纳、收紧行距与段距以节省版面空间**等场景时，可灵活调整字号、行距、段距以及页眉/页脚配置，优先保障单页完整性与版面整洁。
- **字体颜色特殊对待项（交叉引用/链接正蓝色豁免）**：
  - 常规正文严禁残留红/蓝审阅修订字色与黄底高亮，但**正文中的交叉引用链接（如参考文献序号、图表交叉引用、超链接等）允许并可设为正蓝色**，作为合法功能性着色特殊对待；在 Clean 校验或文档清洗时，**不得将此类正蓝色交叉引用误判为审阅残留痕迹或擅自洗黑**。
- **临床试验方案 ICH M11 结构默认规范**：
  - 新建药物/生物制品/疫苗干预性临床试验方案 Word 文档（`.docx`）时，默认遵循 ICH M11（2025-11 第 4 阶段终版）14 章刚性骨架及 `skills/clinical-protocol-m11-docx/SKILL.md` 规范（含原生 `Heading 1`–`Heading 4` 大纲绑定、受控术语键值表、第 3 节↔第 10 节估计目标 1:1 映射及 `--m11` 洁净度/骨架双检），除非任务明确要求沿用既有旧版母版。
- **长期效力**：本规范作为项目级长期记忆自动生效，后续所有 Word 文档生成与审校任务均默认按此执行，无需用户逐次提醒。

## 14. 自然对话驱动的自我闭环优化与双门禁记忆沉淀规范 (Self-Evolving Harness & Dual-Gate Memory Protocol - Strict)

- **记忆分层与绝对只读边界**：
  - **Tier-1（宪法级长期记忆，只读不可变）**：全局用户规则、本文件（`AGENTS.md` 第 1–13 节及第 15–17 节）及 `.cursor/rules/*.mdc`。任何自动化自我优化机制对其仅拥有只读权限，**严禁**在未获用户明确指令的情况下修改或覆写 Tier-1。
  - **Tier-2（可演进交付习惯与错题库 — 公私物理分流）**：
    - **公开通用经验**：存放于 `docs/memory/learned_habits.md`（仅含去个人化、无业务敏感信息的客观工程与合规准则，可随仓库提交）。
    - **本地私有习惯与队列**：个人专属习惯（`docs/memory/personal_habits.local.md`）、暂存观察队列（`docs/memory/staging_queue.json`）与全量审计账本（`docs/memory/audit_ledger.jsonl`）均受 `.gitignore` 严格隔离，**绝不上传至远程仓库**。若 Tier-2 与 Tier-1 存在任何歧义，一律以 Tier-1 为准。
- **自然对话隐性捕获机制**：当用户在对话中对已交付成果指出缺陷、格式问题或提出交付偏好并经修正后——无论用户是否显式要求“沉淀为长期记忆”——Agent 应调用 `scripts/pipeline/validate/harness_memory_loop.py record`（个人习惯使用 `--visibility local`，通用客观规则使用 `auto`/`public`）记录本次原子化习惯或错误模式：
  - 单次隐性观察先入暂存观察区（`confidence = 0.45`，不盲目晋升）；
  - 同类反馈二次复现（`confidence = 0.75`）或用户显式确认（`--explicit`，`confidence = 0.85`）后自动触发晋升审核。
- **双硬性门禁（Dual Hard Gates — Mandatory）**：任何候选条目晋升前，必须通过 `harness_memory_loop.py` 的两道硬性门禁：
  1. **门禁 A（Tier-1 长期记忆零冲突核查）**：11 项不变式 + 动态条款极性扫描，冲突即拦截为 `rejected_conflict`。
  2. **门禁 B（自动化自检与回归校验）**：Schema/长度校验、个人隐私路径拦截、引用脚本存在性与 AST 健壮性审计、Markdown Dry-Run、Tier-1 哈希完整性核对及公开库隐私标记复核，失败即拦截为 `rejected_self_check` 并原子回滚。
- **长期效力**：本规范作为项目级自我演进底座长期自动生效，交付前应主动参考 `docs/memory/learned_habits.md`（及本地存在的 `docs/memory/personal_habits.local.md`）中已验证的习惯条目。

## 15. 任务完成前置资产复用与新增摘要规范 (Task Completion Asset Summary Card - Strict)

- **适用范围**：作为 `2-Scientific-Skills-for-Clinical_Trial` 项目级长期记忆，适用于本仓库内所有实质性任务（数据处理、文档生成、脚本编写、Skill 构建、代码重构等）；纯问答或简短方案确认交互可跳过，避免冗余。
- **交付前归档核验（Pre-Delivery Archive Verification）**：在输出资产摘要卡片前，若本次任务新建或修改了脚本，**必须先确认**所有新脚本均已落位于 `scripts/` 下合法子目录（`scripts/pipeline/<stage>/`、`scripts/_tools/` 或 `scripts/tasks/`），确保 `scripts/` 根目录零散落脚本（可通过 `python scripts/_tools/generate_scripts_index.py --check` 核验），并在摘要卡片的 **新增** 字段中注明精确归档路径。
- **置顶精简呈现（Mandatory Top Placement）**：每次完成实质性任务并向用户交付结果时，**必须在最终回复的最前面**，用最精简的一小段话或 GitHub 信息卡片（`> [!NOTE]`）清晰说明以下两项内容：
  1. **复用**：本次任务复用了哪些现有脚本与 Skill（无则简记 `无`）。
  2. **新增**：本次任务新生成了哪些脚本与 Skill（无则简记 `无`；新增 Skill 或核心脚本可用精简信息卡片配合可点击链接高亮展示）。
- **标准卡片格式示例**：
  > [!NOTE]
  > **本次资产摘要**｜**复用**：`<模块/脚本>`、`<Skill>` ｜ **新增**：`<新脚本/新 Skill>`
- **长期效力**：本规范作为项目级默认准则长期自动生效，后续所有同类任务均默认按此执行，无需用户逐次提醒。

## 16. 首次任务复述与前置确认规范 (Initial Task Restatement & Confirmation Gate - Strict)

- **适用范围**：作为 `2-Scientific-Skills-for-Clinical_Trial` 项目级通用长期记忆，适用于本仓库内所有后续对话与任务。
- **触发时机**：每当用户首次布置一项新任务、且尚未经用户明确确认时（即任务尚未开始实质执行、且此前未完成复述确认的状态下）。
- **强制动作**：Agent **必须主动向用户复述**其完整的任务要求、范围边界、关键前提/假设及预期交付物，并请求用户确认后再启动实质执行；不得等待用户提醒才进行复述确认。
- **长期效力**：本规范作为项目级默认准则长期自动生效，后续所有任务均默认按此执行，无需用户逐次提醒。

## 17. 文献检索与数据引用零幻觉溯源规范 (Claim-to-Source Verification Gate - Strict)

- **适用范围**：适用于所有临床开发计划（CDP）、方案、立题依据、流行病学汇总、竞品调研及学术报告编写任务。
- **四层防错硬门禁**：
  1. **一手结构化 API 优先**：检索医学与流调文献时，优先调用 `pubmed-database`（NCBI E-utilities）或 `literature-search-europepmc` 等工具按 `PMID / DOI` 获取官方结构化题录与原始摘要原文；**严禁**仅凭泛化网页搜索 AI 总结跨文献拼凑数值或混挂出处。
  2. **本地 PDF 首页一致性核验**：引用本地文献库 PDF 前，必须抽取其第 1–2 页真实题名与 DOI 并与文件名/`PMID` 比对；发现下载错配文件立即标红剔除，严禁仅凭文件名引用。
  3. **证据台账先行与零占位原则**：先建立「数据点 → 原文依据 → 精确 PMID/DOI」映射再行文；未获一手原文或官方摘要验证的数据一律不入稿，**严禁**写入无精确刊名/年份/PMID 的占位题录。
  4. **交付前反向引文审计**：交付前须从正文及表格中的每一个数值与引文序号 `[N]` 反向核对原文口径、统计方向（如 OR/HR/RR 比较基准）及置信区间，确保「表内数值 = 正文数值 = 文献 `[N]` 原文」三处一致且交叉引用零断链。
- **长期效力**：本规范作为项目级默认准则长期自动生效，后续所有文献调研与数据引用任务均默认按此执行，无需用户逐次提醒。

## 18. PDF 批注零重复与同页合并规范 (PDF Annotation Zero-Duplicate Rule - Strict)

- **适用范围**：适用于所有使用程序（如 PyMuPDF / `fitz`）向 PDF 文档添加审阅批注的任务。
- **单锚点单对象（禁止双标叠加）**：每处审阅意见**仅添加 1 个原生高亮批注**（`page.add_highlight_annot(...)` 并写入 `title` 与 `content`），**严禁**在同一位置同时叠加 `add_text_annot`（文本便签）导致 PDF 批注面板每条意见重复出现两次。
- **同页多锚点合并**：同一条审阅意见若在同一页对应多个目标字段，必须将其矩形坐标合并传入单次 `page.add_highlight_annot(rects_list)`，确保每页每条意见在批注面板中严格仅显示 1 条。
- **交付前去重断言**：生成批注版 PDF 后，必须用脚本读回全本每页批注并断言同页无重复 `content`，确认零重复后再交付。
- **长期效力**：本规范作为项目级默认准则长期自动生效，后续所有 PDF 批注生成任务均默认按此执行，无需用户逐次提醒。
