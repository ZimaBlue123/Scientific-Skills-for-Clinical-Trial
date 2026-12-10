## 仓库目录规范（长期维护版）

本仓库的核心交付是 `skills/` 下的一组技能目录；其余目录用于脚本、文档与生成物的组织。

## 目录约定

```
Scientific-Skills-for-Clinical_Trial/
├── skills/                    # 每个 skill 一个目录（核心内容）
├── docs/                      # 长文档（面向使用者/维护者）
├── scripts/                   # 仓库级可执行脚本入口（不属于某个 skill）
│   ├── SCRIPTS_INDEX.md       # 全局脚本能力与快速复用索引（自动生成）
│   ├── pipeline/              # 核心业务流：ingest → extract → transform → validate → export/convert/literature/review
│   ├── _tools/                # 内部运维与审计工具（自检、索引生成、清理、编码修复）
│   ├── tasks/                 # 本地项目/单次任务定稿脚本（受 .gitignore 隔离，不入库）
│   └── clinical-automation/   # 外部迁入的 vendored 能力库（只读，见 AGENTS.md 3.1）
├── reports/                   # 生成产物（默认不入库；见 .gitignore）
├── tests/                     # 测试（至少保证 CI 能跑通）
├── SKILLS_INDEX.md            # 全局技能索引（自动生成）
├── requirements.txt           # 运行时依赖（CI 与本地对齐）
├── requirements-dev.txt       # 开发依赖（lint/test）
└── README.md                  # 入口文档（短、稳定、指向 docs）
```

## 贡献约定（摘要）

- **新增 skill**：在 `skills/<skill-name>/` 下建立目录，至少包含 `SKILL.md` 与（如有）`scripts/`。
- **skill 存放位置**：项目相关 skill 仅放在仓库 `skills/` 下，不使用 `~/.cursor/skills/` 等全局目录。
- **脚本入口放置**：
  - 与 skill 强绑定的脚本放在对应 skill 的 `scripts/` 下
  - 与整个仓库相关的脚本放在仓库根的 `scripts/` 下
- **生成物不入库**：报告类产物（如 `reports/*.docx`）默认忽略；如果需要入库，请放到 `docs/` 并说明来源与生成方式。
- **不要提交 skill 压缩包**：`skills/*.zip` 为冗余备份，应删除，仅保留解压后的 skill 目录。
- **vendored 能力库只读**：`scripts/clinical-automation/` 由外部项目整体迁入，保留原有编号目录与文件名以对齐上游；新增仓库脚本不要放进该目录，需要复用能力时在 `skills/` 下建文档型 skill 指向它。
- **全局 skills 同步**：维护脚本 `scripts/_tools/sync_skills_to_global.ps1` 将 `skills/` 复制到 `%USERPROFILE%\.cursor\skills\`。
- **下载/缓存不入库**：`downloads/`、各类缓存与本地环境目录应保持在 `.gitignore` 中。

