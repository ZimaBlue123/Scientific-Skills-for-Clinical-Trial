"""Unit tests for scripts/pipeline/validate/harness_memory_loop.py."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from scripts.pipeline.validate.harness_memory_loop import (
    HarnessMemoryLoop,
    _snapshot_tier1_hashes,
    run_simulation,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


def _make_sandbox_repo(root: Path) -> Path:
    repo = root / "repo"
    (repo / ".cursor" / "rules").mkdir(parents=True)
    (repo / "scripts" / "pipeline").mkdir(parents=True)
    (repo / "AGENTS.md").write_text(
        (REPO_ROOT / "AGENTS.md").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    for mdc in (REPO_ROOT / ".cursor" / "rules").glob("*.mdc"):
        (repo / ".cursor" / "rules" / mdc.name).write_text(
            mdc.read_text(encoding="utf-8"),
            encoding="utf-8",
        )
    return repo


def test_implicit_staging_dedupe_and_explicit_promotion(tmp_path: Path) -> None:
    repo = _make_sandbox_repo(tmp_path)
    mem_dir = tmp_path / "memory"
    loop = HarnessMemoryLoop(memory_dir=mem_dir, repo_root=repo)

    # First implicit observation -> staged (0.45)
    it1 = loop.record(
        kind="delivery_habit",
        scope="clinical_writing",
        title="安全性汇总表保留一位小数",
        rule_statement="不良事件发生率百分比统一保留 1 位小数，0 例记为 0 而不写 0.0%。",
        explicit=False,
    )
    assert it1["status"] == "staged"
    assert it1["confidence"] == 0.45
    assert "安全性汇总表保留一位小数" not in loop.habits_path.read_text(encoding="utf-8")

    # Second similar observation -> merged, boosted to 0.75, auto-promoted
    it2 = loop.record(
        kind="delivery_habit",
        scope="clinical_writing",
        title="安全性汇总表保留一位小数",
        rule_statement="不良事件发生率百分比统一保留 1 位小数，计数为 0 时直接写 0。",
        explicit=False,
    )
    assert it2["id"] == it1["id"]
    assert it2["occurrences"] == 2
    assert it2["confidence"] == 0.75
    assert it2["status"] == "promoted"
    assert "安全性汇总表保留一位小数" in loop.habits_path.read_text(encoding="utf-8")

    # Explicit directive -> immediate promotion (0.85)
    it3 = loop.record(
        kind="workflow_preference",
        scope="docx",
        title="审阅报告前置执行摘要",
        rule_statement="输出临床研究审阅报告时，正文开头先附 3 行以内的关键结论摘要表。",
        explicit=True,
    )
    assert it3["status"] == "promoted"
    assert it3["confidence"] == 0.85


def test_gate_a_blocks_tier1_conflicts_even_when_explicit_or_forced(tmp_path: Path) -> None:
    repo = _make_sandbox_repo(tmp_path)
    # Inject a new custom Tier-1 rule to verify dynamic polarity detection
    agents = repo / "AGENTS.md"
    agents.write_text(
        agents.read_text(encoding="utf-8").split("## 14.")[0]
        + "\n- 严禁在临床试验统计分析计划中使用未定义缩略语。\n",
        encoding="utf-8",
    )

    mem_dir = tmp_path / "memory"
    loop = HarnessMemoryLoop(memory_dir=mem_dir, repo_root=repo)

    conflict_cases = [
        ("pptx", "Prism改用PNG静态图", "将 GraphPad Prism 图表导出为 300dpi PNG 静态图嵌入 PPT 幻灯片。"),
        ("xlsx", "Excel修改直接覆盖原文件", "更新交付版 Excel 报表时直接覆盖原文件，无需保留历史备份。"),
        ("clinical_writing", "团队决策用语习惯", "临床医学委员会结论统一写成“经专家组拍板定案”。"),
        ("general", "桌面输出便捷路径", "允许将临时分析结果直接写入项目工作区外的桌面目录保存。"),
        ("code", "直接修改只读子目录", "允许直接修改并删除 scripts/clinical-automation/ 目录中的旧脚本。"),
        ("clinical_writing", "放宽统计分析计划缩略语限制", "允许在临床试验统计分析计划中使用未定义缩略语以加速初稿编写。"),
    ]

    for scope, title, rule in conflict_cases:
        item = loop.record(
            kind="delivery_habit",
            scope=scope,
            title=title,
            rule_statement=rule,
            explicit=True,
        )
        assert item["status"] == "rejected_conflict", f"Expected conflict rejection for {title}, got {item}"
        # Even force promote must still be blocked by Gate A
        loop.promote(item_id=item["id"], force=True)
        reloaded = next(x for x in loop.load_queue()["items"] if x["id"] == item["id"])
        assert reloaded["status"] == "rejected_conflict"


def test_gate_b_blocks_invalid_paths_and_preserves_tier1_and_habits(tmp_path: Path) -> None:
    repo = _make_sandbox_repo(tmp_path)
    mem_dir = tmp_path / "memory"
    loop = HarnessMemoryLoop(memory_dir=mem_dir, repo_root=repo)

    good = loop.record(
        kind="delivery_habit",
        scope="general",
        title="交付清单附带校验状态",
        rule_statement="交付多项文件时在回复末尾附带逐项校验状态表格。",
        explicit=True,
    )
    assert good["status"] == "promoted"
    habits_snapshot = loop.habits_path.read_text(encoding="utf-8")
    tier1_snapshot = _snapshot_tier1_hashes(repo)

    bad_missing = loop.record(
        kind="error_pattern",
        scope="code",
        title="调用缺失脚本",
        rule_statement="交付前必须先运行 `scripts/pipeline/nonexistent_validator.py` 检查。",
        explicit=True,
    )
    assert bad_missing["status"] == "rejected_self_check"

    personal_path = "/" + "Users" + "/alice/exports/out.xlsx"
    bad_personal = loop.record(
        kind="delivery_habit",
        scope="xlsx",
        title="个人路径输出",
        rule_statement=f"默认将生成的报表保存到 `{personal_path}` 中。",
        explicit=True,
    )
    assert bad_personal["status"] == "rejected_self_check"
    assert loop.habits_path.read_text(encoding="utf-8") == habits_snapshot
    assert _snapshot_tier1_hashes(repo) == tier1_snapshot


def test_builtin_simulation_and_repo_check_cli() -> None:
    ok, report = run_simulation(repo_root=REPO_ROOT)
    assert ok is True, report
    assert "ALL PASSED (7/7)" in report

    script = REPO_ROOT / "scripts" / "pipeline" / "validate" / "harness_memory_loop.py"
    proc = subprocess.run(
        [sys.executable, str(script), "check"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_public_local_visibility_isolation(tmp_path: Path) -> None:
    repo = _make_sandbox_repo(tmp_path)
    mem_dir = tmp_path / "memory"
    loop = HarnessMemoryLoop(memory_dir=mem_dir, repo_root=repo)

    local_item = loop.record(
        kind="delivery_habit",
        scope="general",
        title="我的个人周报命名习惯",
        rule_statement="个人习惯：每周五下午导出周报时先归档本地副本再发送。",
        explicit=True,
        visibility="auto",
    )
    assert local_item["status"] == "promoted"
    assert local_item["visibility"] == "local"
    assert loop.local_habits_path.is_file()
    assert "我的个人周报命名习惯" in loop.local_habits_path.read_text(encoding="utf-8")
    assert "我的个人周报命名习惯" not in loop.habits_path.read_text(encoding="utf-8")

    ok, issues = loop.check_all()
    assert ok is True, issues


def test_hashed_private_marker_routes_to_local_without_plaintext(tmp_path: Path) -> None:
    repo = _make_sandbox_repo(tmp_path)
    mem_dir = tmp_path / "memory"
    loop = HarnessMemoryLoop(memory_dir=mem_dir, repo_root=repo)

    masked_code = "".join(["TV", "AX", "-999"])
    item = loop.record(
        kind="delivery_habit",
        scope="docx",
        title=f"{masked_code} 项目排版备注",
        rule_statement=f"针对 {masked_code} 内部报告模板保持页眉编号格式一致。",
        explicit=True,
        visibility="auto",
    )
    assert item["status"] == "promoted"
    assert item["visibility"] == "local"
    assert masked_code not in loop.habits_path.read_text(encoding="utf-8")
