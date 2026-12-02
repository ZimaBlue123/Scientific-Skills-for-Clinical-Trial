---
name: harness-self-reflect
description: Capture implicit delivery habits and error patterns from natural conversation corrections, run dual hard gates (Tier-1 long-term memory zero-conflict + deterministic self-check), and promote validated rules into docs/memory/learned_habits.md. Use when the user corrects a delivered file, points out a recurring preference, or asks to review/reflect/evolve harness memory.
license: MIT
compatibility: Requires Python 3.10+ (standard library + pytest for optional repo contract regression). Runs fully offline.
allowed-tools: Read Write Edit Bash
metadata:
  version: "1.0.0"
  skill-author: "Scientific Skills for Clinical Trial Contributors"
  last-reviewed: "2026-12-02"
---
# Harness 自我闭环反思与双门禁记忆沉淀 (Harness Self-Reflect)

## 适用场景
- **隐性闭环捕获（无需用户显式提醒）**：在自然对话中，当用户对已交付的文件（Word、Excel、PPT、PDF 或代码）指出问题、提出格式/交付偏好并经 Agent 修正后，在任务收尾阶段自动提炼本次教训或交付习惯。
- **显式记忆沉淀**：用户明确要求“记住这个习惯”“沉淀为长期规则”时。
- **定期复核与沙盒演练**：核验 Tier-2 习惯库是否与既有长期记忆（`AGENTS.md`、`.cursor/rules/`）冲突或失效。

## 核心引擎
`scripts/pipeline/validate/harness_memory_loop.py`

记忆资产目录（`docs/memory/`，公私分流）：
- `docs/memory/learned_habits.md`：Tier-2 公开通用交付习惯与错题库（去个人化、可入 Git）。
- `docs/memory/personal_habits.local.md`：本地私有个人习惯库（受 `.gitignore` 拦截，绝不入 Git）。
- `docs/memory/staging_queue.json` & `docs/memory/audit_ledger.jsonl`：本地暂存观察区与审计账本（受 `.gitignore` 拦截）。

## 标准操作流程 (SOP)

### 1. 交付前必读（Pre-Delivery Recall）
在生成正式交付物前，除遵守 Tier-1 宪法规则（`AGENTS.md` §1–§13）外，应先读取 `docs/memory/learned_habits.md`（及本地存在的 `docs/memory/personal_habits.local.md`）中对应 `scope` 的已晋升习惯。

### 2. 纠错后自动捕获（Post-Correction Capture）
当用户在对话中指出交付缺陷并完成修复后，调用 `record` 写入候选条目（个人习惯追加 `--visibility local`）：
```bash
python scripts/pipeline/validate/harness_memory_loop.py record \
  --kind delivery_habit \
  --scope clinical_writing \
  --title "<简短习惯标题>" \
  --rule "<具体可执行的规范做法>" \
  --anti-pattern "<历史错误做法或被指正的原因>" \
  --context "<本次对话来源摘要>"
```
若用户显式要求长期记住，追加 `--explicit`（初始置信度 `0.85`，立即进入双门禁审核）。

### 3. 双硬性门禁说明（Dual Hard Gates）
- **门禁 A（Tier-1 长期记忆零冲突）**：只读比对 `AGENTS.md` §1–§13 与 `.cursor/rules/*.mdc`（11 项不变式 + 动态条款极性扫描）。任何冲突一律拦截为 `rejected_conflict`，**绝不静默覆盖既定长期记忆**。
- **门禁 B（确定性自检与回归）**：校验 Schema、个人隐私路径、关联脚本存在性与 AST 健壮性、Markdown Dry-Run 及 Tier-1 哈希完整性；高风险变更可加 `--run-repo-tests`。

### 4. 全量复核与沙盒模拟
```bash
python scripts/pipeline/validate/harness_memory_loop.py check --run-repo-tests
python scripts/pipeline/validate/harness_memory_loop.py simulate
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
