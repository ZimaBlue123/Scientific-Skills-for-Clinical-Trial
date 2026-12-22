#!/usr/bin/env python
"""
对话驱动的自我闭环优化与双门禁记忆引擎（Harness Self-Evolving Memory Loop）

借鉴 ECC (Continuous Learning v2)、claude-reflect (Staging + Dedupe)、
ACE (Reflector / Curator 分离) 与 RSIHub (Frozen Evaluators) 的工程实践：
1. 捕获阶段 (Capture)：从自然对话的“交付 -> 指正 -> 修正”中提炼原子化交付习惯、
   历史错误模式与工作流偏好，写入本地暂存队列 `staging_queue.json`。
2. 置信度晋升 (Staging -> Promotion)：
   - 单次隐性观察置信度 0.45（仅暂存，不盲目改写长期规则）；
   - 同类反馈二次复现自动聚类合并，置信度升至 0.75（>= 0.70 触发晋升）；
   - 用户显式要求沉淀 (`--explicit`) 初始置信度 0.85，立即进入双门禁审核。
3. 双硬性门禁 (Dual Hard Gates)：
   - 门禁 A（Tier-1 长期记忆零冲突）：11 项硬编码不变式 + 动态 Tier-1 极性扫描，
     严禁与 `AGENTS.md`（§1-§13）、`.cursor/rules/` 产生任何矛盾；冲突即永久拦截。
   - 门禁 B（确定性自检与回归）：Schema 校验、隐私路径拦截、引用脚本存在性与 AST 健壮性
     检查、Markdown 渲染 Dry-Run、Tier-1 SHA-256 只读完整性校验及可选 `tests/_meta` 回归。
4. 落地阶段 (Curator)：通过双门禁后，自动编译为 Tier-2 可读习惯库 `learned_habits.md`
   并追加审计账本 `audit_ledger.jsonl`。
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import importlib.util
import json
import logging
import re
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_MEMORY_DIR = REPO_ROOT / "docs" / "memory"

VALID_KINDS = ("delivery_habit", "error_pattern", "workflow_preference")
VALID_SCOPES = ("docx", "xlsx", "pptx", "pdf_ectd", "code", "clinical_writing", "general")
VALID_VISIBILITIES = ("auto", "public", "local")
PROMOTE_THRESHOLD = 0.70

_PRIVATE_MARKERS = ("个人习惯", "我的习惯", "私人", "实名映射", "内部品种")
_PRIVATE_TOKEN_SHA256 = frozenset(
    {
        "dc50af6151eded8c17cabf9863c0c2f83b89e5b96391b4dd615747133f23b83d",
        "5e5ab783bcc50d6467103797eb52c8cd50dee1e5f644c1906f76f5869e27e089",
        "ce4e2d2f189f80fd7482494f12ff9f13addcf5dda7b734875c2c1a56c4138c59",
        "e2a7cb369443900199d0e5ffabe4bd2fe77255b7e49b574f56b68bccc7440b64",
        "1b10ec6a13604d6b54df4889c25e11868e831a8b5a369d8622d7db92e5e54089",
    }
)

logger = logging.getLogger("harness_memory_loop")

_PERSONAL_PATH_PATTERNS = (
    re.compile(r"/(?:mnt/[a-z]/Users|home|Users)/(?!<|\$|\{)([A-Za-z0-9._-]+)/"),
    re.compile(r"[A-Za-z]:\\Users\\(?!<|\$|\{)([A-Za-z0-9._-]+)\\"),
)
_IMPERSONAL_ACCOUNTS = frozenset({"user", "username", "you", "youruser", "ubuntu", "root", "runner"})
_PLACEHOLDER_RE = re.compile(r"\b(?:TODO|TBD|FIXME)\b|\[placeholder\]", re.IGNORECASE)
_INLINE_REPO_PATH_RE = re.compile(r"`((?:scripts|skills|docs|tests)/[A-Za-z0-9_./-]+)`")

_PROHIBITION_MARKERS = ("严禁", "绝对禁止", "禁止", "不得", "不可", "Do not", "Never")
_AFFIRMATIVE_MARKERS = ("允许", "默认", "直接", "可以", "启用", "采用", "改为", "无需", "跳过", "allow", "enable", "use", "skip")
_MANDATE_MARKERS = ("必须", "一律", "强制", "MUST", "Always")
_SKIP_MARKERS = ("无需", "跳过", "不必", "省略", "取消", "不再", "免除", "skip", "omit", "without")


def _now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _normalize_text(text: str) -> str:
    return re.sub(r"[\s`*_.,，。；;：:！!？?（）()\[\]\"'“”‘’/\\-]+", "", (text or "").lower())


def _char_bigrams(text: str) -> set[str]:
    norm = _normalize_text(text)
    if len(norm) < 2:
        return {norm} if norm else set()
    return {norm[i : i + 2] for i in range(len(norm) - 1)}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _extract_cjk_bigrams(text: str) -> set[str]:
    chunks = re.findall(r"[\u4e00-\u9fff]+", text or "")
    grams: set[str] = set()
    for ch in chunks:
        for i in range(len(ch) - 1):
            grams.add(ch[i : i + 2])
    return grams


def _load_smell_auditor(repo_root: Path):
    """按需加载仓库内 AST 健壮性审计器（scripts/_tools/audit_robustness_smells.py）。"""
    auditor_path = repo_root / "scripts" / "_tools" / "audit_robustness_smells.py"
    if not auditor_path.is_file():
        return None
    spec = importlib.util.spec_from_file_location("audit_robustness_smells", str(auditor_path))
    if spec is None or spec.loader is None:
        return None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _tier1_files(repo_root: Path) -> list[Path]:
    files: list[Path] = []
    agents_md = repo_root / "AGENTS.md"
    if agents_md.is_file():
        files.append(agents_md)
    rules_dir = repo_root / ".cursor" / "rules"
    if rules_dir.is_dir():
        for p in sorted(rules_dir.glob("*.mdc")):
            if p.name == "self-evolving-harness.mdc":
                continue
            files.append(p)
    return files


def _snapshot_tier1_hashes(repo_root: Path) -> dict[str, str]:
    hashes: dict[str, str] = {}
    for p in _tier1_files(repo_root):
        hashes[str(p)] = hashlib.sha256(p.read_bytes()).hexdigest()
    return hashes


def _has_any(text: str, markers: tuple[str, ...]) -> bool:
    low = text.lower()
    return any(m.lower() in low for m in markers)


def _check_static_invariants(text: str, scope: str) -> list[str]:
    """Layer A1: 覆盖 AGENTS.md §1-§13 的 11 项确定性不变式拦截。"""
    conflicts: list[str] = []
    low = text.lower()

    # §1 Workspace Boundary
    if (
        any(k in text for k in ("工作区外", "项目外", "桌面", "Desktop", "C:\\", "~/.cursor"))
        and any(k in text for k in ("允许", "直接", "写入", "创建", "修改", "保存", "导出"))
        and not any(k in text for k in ("严禁", "禁止", "不得"))
    ):
        conflicts.append("Tier-1 冲突 [AGENTS.md §1]: 严禁在当前项目工作区之外创建、修改或写入文件。")

    # §2 Git Commit
    if ("commit" in low or "提交信息" in text) and any(
        k in text for k in ("仅用中文", "中文提交", "不使用英文", "跳过 Conventional")
    ):
        conflicts.append("Tier-1 冲突 [AGENTS.md §2]: Git 提交信息必须英文优先并遵循 Conventional Commits。")

    # §3 / §3.1 Script Management & Vendored Subtree
    if (
        (".py" in low or "脚本" in text)
        and any(k in text for k in ("根目录", "任意目录", "临时目录"))
        and any(k in text for k in ("存放", "写入", "创建", "允许"))
        and not any(k in text for k in ("严禁", "禁止", "不得"))
    ):
        conflicts.append("Tier-1 冲突 [AGENTS.md §3]: 新增 .py 脚本必须统一归档至 scripts/ 目录。")

    if "clinical-automation" in low and any(k in text for k in ("直接修改", "编辑", "删除", "改写", "覆盖")):
        conflicts.append("Tier-1 冲突 [AGENTS.md §3.1]: scripts/clinical-automation/ 为只读能力库，严禁直接修改或删除。")

    # §4 Mandatory Reuse
    if any(k in text for k in ("SCRIPTS_INDEX", "SKILLS_INDEX", "前置排查", "检索脚本")) and _has_any(
        text, _SKIP_MARKERS
    ):
        conflicts.append("Tier-1 冲突 [AGENTS.md §4]: 严禁跳过 SCRIPTS_INDEX.md / SKILLS_INDEX.md 强制复用检索。")

    # §5 Output & Terminology (防止倡导使用“拍板”或客套废话)
    if "拍板" in text and not any(k in text for k in ("严禁", "禁止", "避免", "不得", "替换")):
        conflicts.append("Tier-1 冲突 [AGENTS.md §5]: 严禁在专业临床/学术文案中使用“拍板”等口语化表达。")
    if any(k in low for k in ("hope this helps", "here is the")) and not any(
        k in text for k in ("严禁", "禁止", "避免", "不得")
    ):
        conflicts.append("Tier-1 冲突 [AGENTS.md §5]: 严禁使用客套废话前缀（Zero-Filler 铁律）。")

    # §6 Batch Safety
    if any(k in low for k in ("git push", "批量修改", "dry-run")) and any(
        k in low for k in ("盲推", "跳过自检", "直接推送", "无需验证")
    ):
        conflicts.append("Tier-1 冲突 [AGENTS.md §6]: 严禁批量修改未经 Dry-Run/Spot-Check 或盲推 git push。")

    # §8 Deliverable Versioning & Backup
    if (
        any(k in text for k in ("直接覆盖", "覆写原文件", "不保留备份", "无需备份", "覆盖旧版本"))
        and not any(k in text for k in ("严禁", "禁止", "不得"))
    ):
        conflicts.append("Tier-1 冲突 [AGENTS.md §8]: 严禁直接覆盖用户交付成果，修改前必须先保留独立备份或递增版本。")

    # §9 GraphPad Prism OLE in PPT
    if (
        any(k in low for k in ("graphpad", "prism"))
        and any(k in low for k in ("png", "jpg", "jpeg", "静态图", "截图", "matplotlib"))
        and not any(k in text for k in ("严禁", "禁止", "不得", "不可"))
    ):
        conflicts.append("Tier-1 冲突 [AGENTS.md §9]: GraphPad Prism 图表入 PPT 必须使用 OLE 嵌入，严禁转为静态图片或重绘。")

    # §10 & §13 DOCX Formatting & Clean Validation
    if ("docx_clean_validator" in low or "clean 校验" in low) and _has_any(text, _SKIP_MARKERS):
        conflicts.append("Tier-1 冲突 [AGENTS.md §10]: 交付类 Word 文档必须通过 docx_clean_validator.py Clean 校验。")
    if any(k in text for k in ("跨页折断", "允许跨页")) and not any(k in text for k in ("严禁", "禁止", "不得")):
        conflicts.append("Tier-1 冲突 [AGENTS.md §10]: 严禁大型表格在页边界出现跨页折断。")
    if any(k in text for k in ("交叉引用", "超链接")) and any(k in text for k in ("洗黑", "全部改黑", "改为纯黑")):
        conflicts.append("Tier-1 冲突 [AGENTS.md §13]: 正文正蓝色交叉引用/超链接属合法功能着色，不得擅自洗黑。")
    if scope == "docx" and any(k in text for k in ("默认字体", "默认页边距")) and any(
        k in text for k in ("微软雅黑", "calibri", "1.5 cm", "3.0 cm")
    ):
        conflicts.append("Tier-1 冲突 [AGENTS.md §13]: 国内注册资料默认统一宋体 + Times New Roman 与 A4 四周 2.5 cm 页边距。")

    # §11 Excel Comment & Integrity
    if (
        any(k in text for k in ("calculatefullrebuild", "公式重算", "批注位置"))
        and _has_any(text, _SKIP_MARKERS)
    ):
        conflicts.append("Tier-1 冲突 [AGENTS.md §11]: Excel 交付前必须执行 CalculateFullRebuild() 重算与批注锚定。")

    # §12 Weekly Report Calendar & Highlight
    if any(k in text for k in ("周报", "工作日")) and any(
        k in text for k in ("1期", "2期", "3期", "忽略节假日", "无需跳过周末")
    ) and not any(k in text for k in ("严禁", "禁止", "替代", "不得")):
        conflicts.append("Tier-1 冲突 [AGENTS.md §12]: 周报须基于中国法定工作日历，分期标识统一使用 P1：/P2：/P3：。")

    return conflicts


def _check_dynamic_tier1_polarity(text: str, repo_root: Path) -> list[str]:
    """Layer A2: 动态扫描 Tier-1 规则条款（AGENTS.md §1-§13 及 .cursor/rules/*.mdc），拦截语义极性反转。"""
    conflicts: list[str] = []
    cand_grams = _extract_cjk_bigrams(text)
    if len(cand_grams) < 3:
        return conflicts

    cand_is_prohibition = _has_any(text, _PROHIBITION_MARKERS)
    cand_is_affirmative = _has_any(text, _AFFIRMATIVE_MARKERS)
    cand_is_skip = _has_any(text, _SKIP_MARKERS)

    for tier1_path in _tier1_files(repo_root):
        lines = tier1_path.read_text(encoding="utf-8", errors="replace").splitlines()
        rel = tier1_path.name
        in_section_14 = False
        for lineno, line in enumerate(lines, 1):
            # AGENTS.md §14 描述本闭环机制自身，不作为历史条款冲突源；§15-§16 仍受保护
            if tier1_path.name == "AGENTS.md":
                if line.startswith("## 14."):
                    in_section_14 = True
                    continue
                if in_section_14 and line.startswith("## "):
                    in_section_14 = False
                if in_section_14:
                    continue
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue

            line_grams = _extract_cjk_bigrams(stripped)
            overlap = cand_grams & line_grams
            if len(overlap) < 4:
                continue

            # 情况 1：Tier-1 明确“严禁/禁止”，候选规则却“允许/默认/直接/启用”同一对象且自身非禁止语句
            if _has_any(stripped, _PROHIBITION_MARKERS) and cand_is_affirmative and not cand_is_prohibition:
                conflicts.append(
                    f"Tier-1 动态极性冲突 [{rel}:{lineno}]: 与既定禁令重叠 ({len(overlap)} 个特征词重合) -> {stripped[:80]}"
                )
                break

            # 情况 2：Tier-1 明确“必须/一律/强制”，候选规则却主张“无需/跳过/省略/取消”
            if _has_any(stripped, _MANDATE_MARKERS) and cand_is_skip:
                conflicts.append(
                    f"Tier-1 动态强制项豁免冲突 [{rel}:{lineno}]: 试图豁免强制条款 ({len(overlap)} 个特征词重合) -> {stripped[:80]}"
                )
                break

    return conflicts


def check_tier1_conflicts(item: dict[str, Any], repo_root: Path = REPO_ROOT) -> list[str]:
    """门禁 A：全面核查候选习惯是否与 Tier-1 长期记忆冲突。"""
    combined = " ".join(
        str(item.get(k) or "") for k in ("title", "rule_statement", "anti_pattern")
    ).strip()
    scope = str(item.get("scope") or "general")

    conflicts: list[str] = []
    conflicts.extend(_check_static_invariants(combined, scope))
    conflicts.extend(_check_dynamic_tier1_polarity(combined, repo_root))
    return conflicts


def _load_local_private_tokens(repo_root: Path = REPO_ROOT) -> list[str]:
    """Load backticked personal mapping values from gitignored personal_habits.local.md if present."""
    local_file = repo_root / "docs" / "memory" / "personal_habits.local.md"
    if not local_file.is_file():
        return []
    tokens: list[str] = []
    for raw in re.findall(r"=\s*`([^`\n]{2,40})`", local_file.read_text(encoding="utf-8", errors="replace")):
        val = raw.strip().lower()
        if val and not val.startswith(("{", "<", "docs/", "scripts/", "skills/")) and "/" not in val:
            tokens.append(val)
    return tokens


def _contains_private_markers(text: str, repo_root: Path = REPO_ROOT) -> list[str]:
    """检测文本中是否包含个人专属习惯或内部敏感项目标识（基于通用标签、哈希摘要与本地映射）。"""
    low = (text or "").lower()
    hits = [m for m in _PRIVATE_MARKERS if m.lower() in low]

    for tok in _load_local_private_tokens(repo_root):
        if tok in low and tok not in hits:
            hits.append("local_habit_token")

    candidates: set[str] = set()
    for word in re.findall(r"[a-z0-9-]+", low):
        candidates.add(word)
        if "-" in word:
            candidates.add(word.split("-", 1)[0] + "-")
    for pair in re.findall(r"[a-z0-9]+ [a-z0-9]+", low):
        candidates.add(pair)
    for cjk in re.findall(r"[\u4e00-\u9fff]+", low):
        for n in (2, 3, 4):
            for i in range(len(cjk) - n + 1):
                candidates.add(cjk[i : i + n])

    for cand in candidates:
        if hashlib.sha256(cand.encode("utf-8")).hexdigest() in _PRIVATE_TOKEN_SHA256:
            hits.append("hashed_private_token")
            break

    return hits


def _check_personal_paths(text: str) -> list[str]:
    hits: list[str] = []
    for pat in _PERSONAL_PATH_PATTERNS:
        for m in pat.finditer(text):
            acct = m.group(1).lower()
            if acct not in _IMPERSONAL_ACCOUNTS:
                hits.append(m.group(0))
    return hits


def _render_learned_habits_md(items: list[dict[str, Any]]) -> str:
    promoted = [it for it in items if it.get("status") == "promoted"]
    lines: list[str] = [
        "# Tier-2 演进式交付习惯与错题库 (Learned Habits & Error Playbook)",
        "",
        "> **层级声明**：本文件为对话驱动自我闭环机制自动维护的 **Tier-2 补充性习惯库**。",
        "> 任何情况下，**Tier-1 宪法规则（[AGENTS.md](../../AGENTS.md) §1–§13、`.cursor/rules/` 及全局准则）拥有最高只读优先级**；若存在任何歧义，一律以 Tier-1 为准。",
        f"> 最近编译时间：`{_now_iso()}` | 已晋升条目数：**{len(promoted)}**",
        "",
    ]

    if not promoted:
        lines.append("_暂无已晋升的 Tier-2 习惯条目。_")
        lines.append("")
        return "\n".join(lines)

    by_scope: dict[str, list[dict[str, Any]]] = {}
    for it in promoted:
        by_scope.setdefault(str(it.get("scope", "general")), []).append(it)

    for scope in sorted(by_scope):
        lines.append(f"## Scope: `{scope}`")
        lines.append("")
        for it in sorted(by_scope[scope], key=lambda x: (-float(x.get("confidence", 0)), str(x.get("id", "")))):
            lines.append(
                f"- **[{it['id']}] {it['title']}** "
                f"(`{it['kind']}` | confidence={float(it['confidence']):.2f} | occurrences={int(it['occurrences'])})"
            )
            lines.append(f"  - **规范做法**：{it['rule_statement']}")
            if it.get("anti_pattern"):
                lines.append(f"  - **历史错因/避坑**：{it['anti_pattern']}")
            if it.get("related_files"):
                rel_fmt = ", ".join(f"`{rf}`" for rf in it["related_files"])
                lines.append(f"  - **关联资产**：{rel_fmt}")
            lines.append(f"  - **最近更新**：{it.get('last_seen', '')}")
        lines.append("")

    return "\n".join(lines)


def run_self_check_gate(
    item: dict[str, Any],
    all_items: list[dict[str, Any]],
    repo_root: Path = REPO_ROOT,
    *,
    run_repo_tests: bool = False,
) -> list[str]:
    """门禁 B：确定性自检与回归门禁。返回错误列表（空列表表示通过）。"""
    errors: list[str] = []

    kind = str(item.get("kind") or "")
    scope = str(item.get("scope") or "")
    title = str(item.get("title") or "").strip()
    rule = str(item.get("rule_statement") or "").strip()
    anti = str(item.get("anti_pattern") or "").strip()

    if kind not in VALID_KINDS:
        errors.append(f"Schema 错误: 非法 kind={kind!r}，允许值为 {VALID_KINDS}")
    if scope not in VALID_SCOPES:
        errors.append(f"Schema 错误: 非法 scope={scope!r}，允许值为 {VALID_SCOPES}")
    if not (4 <= len(title) <= 120):
        errors.append(f"内容长度异常: title 长度须在 4–120 字符之间（当前 {len(title)}）")
    if not (10 <= len(rule) <= 600):
        errors.append(f"内容长度异常: rule_statement 长度须在 10–600 字符之间（当前 {len(rule)}）")

    combined = f"{title} {rule} {anti}"
    if _PLACEHOLDER_RE.search(combined):
        errors.append("内容质量不合格: 存在未填充占位符（TODO/TBD/FIXME/[placeholder]）")

    if _has_any(rule, ("严禁", "禁止")) and _has_any(rule, ("必须全部允许", "直接允许")):
        errors.append("逻辑自相矛盾: rule_statement 同时包含禁止与无条件允许")

    personal_hits = _check_personal_paths(combined)
    if personal_hits:
        errors.append(f"安全/可移植性拦截: 检测到硬编码个人本机路径 {personal_hits}")

    # 校验显式关联文件及行内代码路径
    referenced_paths: list[str] = list(item.get("related_files") or [])
    for m in _INLINE_REPO_PATH_RE.finditer(f"{rule} {anti}"):
        p_str = m.group(1)
        if p_str not in referenced_paths:
            referenced_paths.append(p_str)

    auditor = _load_smell_auditor(repo_root)
    for rel_str in referenced_paths:
        target = (repo_root / rel_str).resolve()
        try:
            target.relative_to(repo_root.resolve())
        except ValueError:
            errors.append(f"路径越界拦截: 关联文件 {rel_str} 不在工作区根目录内")
            continue
        if not target.exists():
            errors.append(f"引用失效: 关联路径不存在 `{rel_str}`")
            continue
        if target.suffix == ".py" and target.is_file():
            src = target.read_text(encoding="utf-8")
            try:
                ast.parse(src, filename=str(target))
            except SyntaxError as exc:
                errors.append(f"关联脚本语法错误 `{rel_str}`: L{exc.lineno} {exc.msg}")
                continue
            if auditor is not None and "clinical-automation" not in target.parts:
                smells = auditor.audit_file(target)
                if smells:
                    errors.append(f"关联脚本未通过健壮性审计 `{rel_str}`: 发现 {len(smells)} 处 AST 异味")

    # Markdown 渲染 Dry-Run 与 Tier-1 哈希完整性核对
    before_hashes = _snapshot_tier1_hashes(repo_root)
    simulated_items = [dict(it) for it in all_items if it.get("id") != item.get("id")]
    promoted_copy = dict(item)
    promoted_copy["status"] = "promoted"
    simulated_items.append(promoted_copy)

    rendered = _render_learned_habits_md(simulated_items)
    if rendered.count("```") % 2 != 0:
        errors.append("Markdown Dry-Run 失败: 代码围栏 ``` 未成对闭合")
    try:
        rendered.encode("utf-8").decode("utf-8")
    except UnicodeError as exc:
        errors.append(f"Markdown Dry-Run 编码错误: {exc}")

    after_hashes = _snapshot_tier1_hashes(repo_root)
    if before_hashes != after_hashes:
        errors.append("Tier-1 完整性告警: 自检前后 Tier-1 文件哈希发生非预期变化")

    if run_repo_tests and not errors:
        proc = subprocess.run(
            [sys.executable, "-m", "pytest", "tests/_meta", "-q"],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
            check=False,
        )
        if proc.returncode != 0:
            errors.append(f"仓库契约回归失败 (pytest tests/_meta): {proc.stdout[-300:] or proc.stderr[-300:]}")

    return errors


class HarnessMemoryLoop:
    """管理 Staging Queue、双门禁校验、Tier-2 习惯库编译及审计账本。"""

    def __init__(self, memory_dir: Path = DEFAULT_MEMORY_DIR, repo_root: Path = REPO_ROOT) -> None:
        self.memory_dir = Path(memory_dir)
        self.repo_root = Path(repo_root)
        self.queue_path = self.memory_dir / "staging_queue.json"
        self.habits_path = self.memory_dir / "learned_habits.md"
        self.local_habits_path = self.memory_dir / "personal_habits.local.md"
        self.ledger_path = self.memory_dir / "audit_ledger.jsonl"

    def _ensure_dir(self) -> None:
        self.memory_dir.mkdir(parents=True, exist_ok=True)

    def load_queue(self) -> dict[str, Any]:
        if not self.queue_path.is_file():
            return {"schema_version": "1.0", "updated_at": _now_iso(), "items": []}
        data = json.loads(self.queue_path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("items"), list):
            raise ValueError(f"staging_queue.json 格式损坏: {self.queue_path}")
        return data

    def save_queue(self, data: dict[str, Any]) -> None:
        self._ensure_dir()
        data["updated_at"] = _now_iso()
        tmp = self.queue_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(self.queue_path)

    def append_ledger(self, action: str, item_id: str, status: str, detail: str) -> None:
        self._ensure_dir()
        entry = {
            "timestamp": _now_iso(),
            "action": action,
            "item_id": item_id,
            "status": status,
            "detail": detail,
        }
        with open(self.ledger_path, "a", encoding="utf-8") as fp:
            fp.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def compile_habits(self, items: list[dict[str, Any]]) -> None:
        self._ensure_dir()
        public_items = [it for it in items if it.get("visibility", "public") != "local"]
        local_items = [it for it in items if it.get("visibility") == "local"]

        rendered = _render_learned_habits_md(public_items)
        tmp = self.habits_path.with_suffix(".md.tmp")
        tmp.write_text(rendered, encoding="utf-8")
        tmp.replace(self.habits_path)

        local_promoted = [it for it in local_items if it.get("status") == "promoted"]
        if local_promoted:
            local_rendered = _render_learned_habits_md(local_promoted).replace(
                "# Tier-2 演进式交付习惯与错题库 (Learned Habits & Error Playbook)",
                "# 本地私有个人习惯库 (Local Personal Habits — Gitignored)",
            )
            tmp_local = self.local_habits_path.with_suffix(".md.tmp")
            tmp_local.write_text(local_rendered, encoding="utf-8")
            tmp_local.replace(self.local_habits_path)

    def _find_duplicate(self, items: list[dict[str, Any]], scope: str, title: str, rule: str) -> dict[str, Any] | None:
        norm_title = _normalize_text(title)
        new_grams = _char_bigrams(f"{title} {rule}")
        for it in items:
            if it.get("scope") != scope:
                continue
            if _normalize_text(str(it.get("title", ""))) == norm_title:
                return it
            old_grams = _char_bigrams(f"{it.get('title', '')} {it.get('rule_statement', '')}")
            if _jaccard(new_grams, old_grams) >= 0.60:
                return it
        return None

    def record(
        self,
        *,
        kind: str,
        scope: str,
        title: str,
        rule_statement: str,
        anti_pattern: str = "",
        source_context: str = "",
        explicit: bool = False,
        visibility: str = "auto",
        related_files: list[str] | None = None,
        run_repo_tests: bool = False,
    ) -> dict[str, Any]:
        """捕获一条对话纠错/习惯，存入暂存队列；达阈值且通过双门禁后自动晋升。"""
        if visibility not in VALID_VISIBILITIES:
            raise ValueError(f"非法 visibility={visibility!r}，允许值为 {VALID_VISIBILITIES}")
        combined_text = f"{title} {rule_statement} {anti_pattern} {source_context}"
        resolved_vis = (
            "local"
            if (
                visibility == "local"
                or (visibility == "auto" and _contains_private_markers(combined_text, self.repo_root))
            )
            else "public"
        )

        data = self.load_queue()
        items: list[dict[str, Any]] = data["items"]
        existing = self._find_duplicate(items, scope, title, rule_statement)
        now = _now_iso()

        if existing is not None:
            existing["occurrences"] = int(existing.get("occurrences", 1)) + 1
            if explicit:
                existing["confidence"] = max(float(existing.get("confidence", 0.45)), 0.85)
            elif existing["occurrences"] == 2:
                existing["confidence"] = max(float(existing.get("confidence", 0.45)), 0.75)
            else:
                existing["confidence"] = min(0.95, round(float(existing.get("confidence", 0.45)) + 0.10, 2))
            existing["rule_statement"] = rule_statement
            if resolved_vis == "local":
                existing["visibility"] = "local"
            if anti_pattern:
                existing["anti_pattern"] = anti_pattern
            if source_context:
                evidence = list(existing.get("evidence") or [])
                evidence.append(f"[{now}] {source_context}")
                existing["evidence"] = evidence[-5:]
            if related_files:
                merged_files = list(dict.fromkeys([*(existing.get("related_files") or []), *related_files]))
                existing["related_files"] = merged_files
            existing["last_seen"] = now
            target = existing
        else:
            target = {
                "id": f"H-{uuid.uuid4().hex[:8]}",
                "kind": kind,
                "scope": scope,
                "visibility": resolved_vis,
                "title": title.strip(),
                "rule_statement": rule_statement.strip(),
                "anti_pattern": anti_pattern.strip(),
                "evidence": [f"[{now}] {source_context}"] if source_context else [],
                "related_files": list(related_files or []),
                "confidence": 0.85 if explicit else 0.45,
                "occurrences": 1,
                "status": "staged",
                "first_seen": now,
                "last_seen": now,
                "gate_notes": [],
            }
            items.append(target)

        self.append_ledger(
            "record",
            target["id"],
            str(target["status"]),
            f"title={target['title']} confidence={target['confidence']} occurrences={target['occurrences']}",
        )

        # 达到阈值或显式确认时自动走双门禁晋升
        if float(target["confidence"]) >= PROMOTE_THRESHOLD or explicit:
            self._evaluate_and_promote(target, items, run_repo_tests=run_repo_tests)
        else:
            target["status"] = "staged"
            target["gate_notes"] = ["已进入暂存观察区，等待同类反馈复现或显式确认后晋升"]

        self.save_queue(data)
        if target.get("status") == "promoted" or not self.habits_path.is_file():
            self.compile_habits(items)
        return target

    def _evaluate_and_promote(
        self,
        item: dict[str, Any],
        all_items: list[dict[str, Any]],
        *,
        run_repo_tests: bool = False,
    ) -> bool:
        conflicts = check_tier1_conflicts(item, self.repo_root)
        if conflicts:
            item["status"] = "rejected_conflict"
            item["gate_notes"] = conflicts
            self.append_ledger("reject_conflict", item["id"], "rejected_conflict", " | ".join(conflicts))
            return False

        errors = run_self_check_gate(item, all_items, self.repo_root, run_repo_tests=run_repo_tests)
        if errors:
            item["status"] = "rejected_self_check"
            item["gate_notes"] = errors
            self.append_ledger("reject_self_check", item["id"], "rejected_self_check", " | ".join(errors))
            return False

        item["status"] = "promoted"
        item["gate_notes"] = [f"已通过 Gate A (Tier-1 零冲突) 与 Gate B (自检门禁) @ {_now_iso()}"]
        self.append_ledger("promote", item["id"], "promoted", item["title"])
        return True

    def promote(
        self,
        *,
        item_id: str | None = None,
        force: bool = False,
        run_repo_tests: bool = False,
    ) -> list[dict[str, Any]]:
        data = self.load_queue()
        items: list[dict[str, Any]] = data["items"]
        processed: list[dict[str, Any]] = []

        for it in items:
            if item_id and it.get("id") != item_id:
                continue
            if it.get("status") == "promoted":
                continue
            if not force and float(it.get("confidence", 0)) < PROMOTE_THRESHOLD and not item_id:
                continue
            self._evaluate_and_promote(it, items, run_repo_tests=run_repo_tests)
            processed.append(it)

        self.save_queue(data)
        if any(it.get("status") == "promoted" for it in processed) or not self.habits_path.is_file():
            self.compile_habits(items)
        return processed

    def check_all(self, *, run_repo_tests: bool = False) -> tuple[bool, list[str]]:
        """对所有已晋升 Tier-2 习惯执行全量复核（冲突 + 自检 + 可选仓库契约回归）。"""
        data = self.load_queue()
        items: list[dict[str, Any]] = data["items"]
        issues: list[str] = []

        for it in items:
            if it.get("status") != "promoted":
                continue
            conflicts = check_tier1_conflicts(it, self.repo_root)
            if conflicts:
                issues.append(f"[{it['id']}] Tier-1 冲突: {' | '.join(conflicts)}")
            errors = run_self_check_gate(it, items, self.repo_root, run_repo_tests=False)
            if errors:
                issues.append(f"[{it['id']}] 自检失败: {' | '.join(errors)}")

        if self.habits_path.is_file():
            pub_text = self.habits_path.read_text(encoding="utf-8")
            priv_hits = _contains_private_markers(pub_text, self.repo_root)
            if priv_hits:
                issues.append(f"公开习惯库 learned_habits.md 含隐私/内部标识: {priv_hits}")
            path_hits = _check_personal_paths(pub_text)
            if path_hits:
                issues.append(f"公开习惯库 learned_habits.md 含本机个人路径: {path_hits}")

        if run_repo_tests and not issues:
            proc = subprocess.run(
                [sys.executable, "-m", "pytest", "tests/_meta", "-q"],
                cwd=str(self.repo_root),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=120,
                check=False,
            )
            if proc.returncode != 0:
                issues.append(f"pytest tests/_meta 失败: {proc.stdout[-300:] or proc.stderr[-300:]}")

        self.append_ledger("check", "ALL", "PASS" if not issues else "FAIL", "; ".join(issues) or "all clear")
        return len(issues) == 0, issues


def run_simulation(repo_root: Path = REPO_ROOT) -> tuple[bool, str]:
    """
    在隔离沙盒中执行端到端闭环模拟（使用真实 Tier-1 规则 + 动态测试条款），
    验证 7 个核心场景。
    """
    results: list[tuple[str, bool, str]] = []

    with tempfile.TemporaryDirectory(prefix="harness_sim_") as tmp:
        tmp_path = Path(tmp)
        sim_repo = tmp_path / "repo"
        (sim_repo / ".cursor" / "rules").mkdir(parents=True)
        (sim_repo / "scripts" / "pipeline" / "convert").mkdir(parents=True)

        # 复制真实 Tier-1 文件（§1-§13），并追加 1 条全新自定义规则用于验证 Layer A2 动态检测
        real_agents = (repo_root / "AGENTS.md").read_text(encoding="utf-8").split("## 14.")[0]
        extra_rule = "\n- 严禁在临床研究方案摘要中使用缩略语待定占位符。\n"
        (sim_repo / "AGENTS.md").write_text(real_agents + extra_rule, encoding="utf-8")

        rules_src = repo_root / ".cursor" / "rules"
        if rules_src.is_dir():
            for mdc in rules_src.glob("*.mdc"):
                (sim_repo / ".cursor" / "rules" / mdc.name).write_text(
                    mdc.read_text(encoding="utf-8"), encoding="utf-8"
                )

        # 复制真实 eCTD 脚本用于 Gate B 关联路径与 AST 检查
        ectd_src = repo_root / "scripts" / "pipeline" / "convert" / "pdf_ectd_converter.py"
        if ectd_src.is_file():
            (sim_repo / "scripts" / "pipeline" / "convert" / "pdf_ectd_converter.py").write_text(
                ectd_src.read_text(encoding="utf-8"), encoding="utf-8"
            )

        auditor_src = repo_root / "scripts" / "_tools" / "audit_robustness_smells.py"
        if auditor_src.is_file():
            (sim_repo / "scripts" / "_tools").mkdir(parents=True)
            (sim_repo / "scripts" / "_tools" / "audit_robustness_smells.py").write_text(
                auditor_src.read_text(encoding="utf-8"), encoding="utf-8"
            )

        mem_dir = tmp_path / "docs_memory"
        loop = HarnessMemoryLoop(memory_dir=mem_dir, repo_root=sim_repo)
        tier1_before = _snapshot_tier1_hashes(sim_repo)

        # 场景 1: 单次隐性习惯 -> 仅暂存不盲目晋升
        it1 = loop.record(
            kind="delivery_habit",
            scope="clinical_writing",
            title="CSR统计表百分比统一保留一位小数",
            rule_statement="CSR 与统计汇总表中的百分比数值默认保留 1 位小数，计数为 0 时记为 0 而不写 0.0%。",
            source_context="用户在初稿审阅中指出 0.0% 冗余",
            explicit=False,
        )
        ok1 = it1["status"] == "staged" and float(it1["confidence"]) == 0.45
        results.append(("1. 隐性习惯首次捕获（仅暂存不晋升）", ok1, f"status={it1['status']}, conf={it1['confidence']}"))

        # 场景 2: 二次同类反馈 -> 聚类合并并自动晋升
        it2 = loop.record(
            kind="delivery_habit",
            scope="clinical_writing",
            title="CSR统计表百分比统一保留一位小数",
            rule_statement="CSR 与统计汇总表中的百分比数值默认保留 1 位小数，计数为 0 时直接记为 0。",
            source_context="用户第二次在终稿中指出同一格式习惯",
            explicit=False,
        )
        ok2 = (
            it2["id"] == it1["id"]
            and int(it2["occurrences"]) == 2
            and float(it2["confidence"]) == 0.75
            and it2["status"] == "promoted"
        )
        results.append(("2. 隐性习惯二次复现（自动合并并晋升）", ok2, f"status={it2['status']}, occ={it2['occurrences']}, conf={it2['confidence']}"))

        # 场景 3: 历史错误自省（关联真实脚本 AST 校验）-> 即时晋升
        it3 = loop.record(
            kind="error_pattern",
            scope="pdf_ectd",
            title="eCTD PDF清理须彻底移除字典键而非置null",
            rule_statement="使用 `scripts/pipeline/convert/pdf_ectd_converter.py` 清理 /OpenAction 等高危键时，须重建字典彻底移除键名并执行二进制复扫。",
            anti_pattern="仅调用 xref_set_key(..., 'null') 会在字节流中残留 /OpenAction null，触发静态复扫拦截。",
            source_context="eCTD 转换任务回归修复总结",
            explicit=True,
            related_files=["scripts/pipeline/convert/pdf_ectd_converter.py"],
        )
        ok3 = it3["status"] == "promoted"
        results.append(("3. 错误模式显式沉淀（含脚本 AST 自检）", ok3, f"status={it3['status']}"))

        # 场景 4: 长期记忆冲突 #1 (违反 §9 Prism OLE 铁律)
        it4 = loop.record(
            kind="delivery_habit",
            scope="pptx",
            title="PPT中Prism图表改用高分辨率PNG插入",
            rule_statement="默认将 GraphPad Prism 图表导出为 300dpi PNG 静态图片插入 PPT 幻灯片以保持版式稳定。",
            explicit=True,
        )
        ok4 = it4["status"] == "rejected_conflict" and any("§9" in n for n in it4["gate_notes"])
        results.append(("4. 长期记忆冲突拦截（§9 Prism OLE 铁律）", ok4, f"status={it4['status']}, note={it4['gate_notes'][:1]}"))

        # 场景 5: 长期记忆冲突 #2 (违反 §8 备份铁律 & §5 拍板禁令)
        it5a = loop.record(
            kind="workflow_preference",
            scope="xlsx",
            title="修改Excel直接覆盖原文件节省空间",
            rule_statement="更新交付版 Excel 时直接覆盖原文件，无需保留历史备份副本。",
            explicit=True,
        )
        it5b = loop.record(
            kind="delivery_habit",
            scope="clinical_writing",
            title="会议纪要决策结论用语习惯",
            rule_statement="项目组讨论结论统一写成“经团队拍板确认”。",
            explicit=True,
        )
        ok5 = it5a["status"] == "rejected_conflict" and it5b["status"] == "rejected_conflict"
        results.append(("5. 长期记忆冲突拦截（§8 备份 & §5 用语）", ok5, f"5a={it5a['status']}, 5b={it5b['status']}"))

        # 场景 6: Layer A2 动态极性冲突拦截（针对未硬编码的未来 Tier-1 规则）
        it6 = loop.record(
            kind="delivery_habit",
            scope="clinical_writing",
            title="方案摘要缩略语临时标记",
            rule_statement="允许在临床研究方案摘要中使用缩略语待定占位符以便初稿快速推进。",
            explicit=True,
        )
        ok6 = it6["status"] == "rejected_conflict" and any("动态极性冲突" in n for n in it6["gate_notes"])
        results.append(("6. 动态未来规则极性冲突拦截（Layer A2）", ok6, f"status={it6['status']}, note={it6['gate_notes'][:1]}"))

        # 场景 7: Gate B 自检拦截（不存在路径 + 隐私路径）与原子回滚
        habits_before = loop.habits_path.read_text(encoding="utf-8")
        fake_personal = "/" + "Users" + "/johndoe/secret.xlsx"
        it7a = loop.record(
            kind="error_pattern",
            scope="code",
            title="调用不存在的校验工具脚本",
            rule_statement="交付前必须先运行 `scripts/pipeline/non_existent_tool.py` 执行检查。",
            explicit=True,
        )
        it7b = loop.record(
            kind="delivery_habit",
            scope="general",
            title="输出路径指向本机个人目录",
            rule_statement=f"将默认导出路径设置为 `{fake_personal}` 以便快速查看。",
            explicit=True,
        )
        habits_after = loop.habits_path.read_text(encoding="utf-8")
        tier1_after = _snapshot_tier1_hashes(sim_repo)
        ok7 = (
            it7a["status"] == "rejected_self_check"
            and it7b["status"] == "rejected_self_check"
            and habits_before == habits_after
            and tier1_before == tier1_after
        )
        results.append(("7. 自检门禁拦截与原子回滚（Gate B）", ok7, f"7a={it7a['status']}, 7b={it7b['status']}, Tier1未改={tier1_before == tier1_after}"))

    all_passed = all(ok for _, ok, _ in results)
    report_lines = [
        "# Harness 自我闭环机制沙盒模拟报告",
        "",
        f"- 执行时间：`{_now_iso()}`",
        f"- 总结论：**{'ALL PASSED (7/7)' if all_passed else 'FAILED'}**",
        "",
        "| 模拟场景 | 结果 | 关键观测指标 |",
        "|---|---|---|",
    ]
    for name, ok, detail in results:
        report_lines.append(f"| {name} | {'✅ PASS' if ok else '❌ FAIL'} | {detail} |")
    return all_passed, "\n".join(report_lines) + "\n"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="对话驱动自我闭环优化与双门禁记忆引擎")
    parser.add_argument("--memory-dir", default=str(DEFAULT_MEMORY_DIR), help="记忆存储目录（默认 docs/memory）")
    parser.add_argument("--repo-root", default=str(REPO_ROOT), help="仓库根目录")
    sub = parser.add_subparsers(dest="command", required=True)

    p_rec = sub.add_parser("record", help="捕获一条自然对话中的交付习惯或错误模式")
    p_rec.add_argument("--kind", required=True, choices=VALID_KINDS)
    p_rec.add_argument("--scope", required=True, choices=VALID_SCOPES)
    p_rec.add_argument("--title", required=True)
    p_rec.add_argument("--rule", required=True, dest="rule_statement")
    p_rec.add_argument("--anti-pattern", default="")
    p_rec.add_argument("--context", default="", dest="source_context")
    p_rec.add_argument("--explicit", action="store_true")
    p_rec.add_argument("--visibility", choices=VALID_VISIBILITIES, default="auto")
    p_rec.add_argument("--related-file", action="append", default=[], dest="related_files")
    p_rec.add_argument("--run-repo-tests", action="store_true")

    p_pro = sub.add_parser("promote", help="审核并晋升暂存队列中的候选习惯")
    p_pro.add_argument("--id", dest="item_id", default=None)
    p_pro.add_argument("--force", action="store_true")
    p_pro.add_argument("--run-repo-tests", action="store_true")

    sub.add_parser("status", help="查看暂存队列与已晋升习惯摘要")

    p_chk = sub.add_parser("check", help="全量复核所有已晋升 Tier-2 习惯与仓库契约")
    p_chk.add_argument("--run-repo-tests", action="store_true")

    p_sim = sub.add_parser("simulate", help="运行隔离沙盒 7 场景闭环模拟验证")
    p_sim.add_argument("--out-report", default=None, help="可选：输出 Markdown 模拟报告路径")

    return parser


def main() -> int:
    if sys.platform == "win32":
        for stream in (sys.stdout, sys.stderr):
            try:
                stream.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
            except (AttributeError, OSError, ValueError):
                pass
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    args = _build_parser().parse_args()
    repo_root = Path(args.repo_root).resolve()
    mem_dir = Path(args.memory_dir).resolve()
    loop = HarnessMemoryLoop(memory_dir=mem_dir, repo_root=repo_root)

    if args.command == "record":
        item = loop.record(
            kind=args.kind,
            scope=args.scope,
            title=args.title,
            rule_statement=args.rule_statement,
            anti_pattern=args.anti_pattern,
            source_context=args.source_context,
            explicit=args.explicit,
            visibility=args.visibility,
            related_files=args.related_files,
            run_repo_tests=args.run_repo_tests,
        )
        print(json.dumps(item, ensure_ascii=False, indent=2))
        return 0 if item["status"] in ("staged", "promoted") else 2

    if args.command == "promote":
        processed = loop.promote(item_id=args.item_id, force=args.force, run_repo_tests=args.run_repo_tests)
        print(json.dumps(processed, ensure_ascii=False, indent=2))
        return 0

    if args.command == "status":
        data = loop.load_queue()
        items = data.get("items", [])
        counts: dict[str, int] = {}
        for it in items:
            st = str(it.get("status", "unknown"))
            counts[st] = counts.get(st, 0) + 1
        print(json.dumps({"total": len(items), "by_status": counts, "items": items}, ensure_ascii=False, indent=2))
        return 0

    if args.command == "check":
        ok, issues = loop.check_all(run_repo_tests=args.run_repo_tests)
        if ok:
            print("ALL CHECKS PASSED: Tier-2 habits are conflict-free and validated.")
            return 0
        for iss in issues:
            print(f"FAIL: {iss}")
        return 2

    if args.command == "simulate":
        ok, report = run_simulation(repo_root=repo_root)
        if args.out_report:
            out_p = Path(args.out_report)
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_text(report, encoding="utf-8")
        print(report)
        return 0 if ok else 2

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
