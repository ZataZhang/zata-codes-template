# PRD: 基于 AST 依赖图的本地与 CI 纯增量测试，配合按需 Nightly 全量兜底

- GitHub Issue: https://github.com/ZataZhang/zata-codes-template/issues/150

> ✅ **交付前置**：无，可立即开工。结构化声明见 §8。

> ⬜ **验收状态**：未开工。以 §9 为准。

## Feature Overview (功能一览)

**现在**　本地小改动会陪跑固定核心名单，且依赖粗粒度词根猜测关联测试；远程主分支每次更新都跑两套数据库的常规 Python 全集。

**改动**　用静态 Python AST 反向依赖图精准计算受影响的测试，本地、PR 和 `main` 常规推送都只跑关联增量测试；用「有提交才跑」的每日 Nightly 双库全量统一兜底间接回归与总耗时棘轮。

**范围**　重构 Python 测试选择与 CI 触发策略。保留手动全量、未知改动回退全量及其他专项检查。

- **AST 反向依赖选测**（FR-1）用纯 Python AST import 反向依赖图取代固定名单与粗糙词根猜测，精准命中直接与间接调用方测试。
- **本地与 CI 纯增量**（FR-2）本地、PR 与 `main` 常规推送均只跑本次改动关联测试；文档/纯前端明确跳过，未知影响本地提示全量、远程当次直接回退全量。
- **按需 Nightly 全量兜底**（FR-3）每日定时仅在 `main` 有新提交时运行双库全量、成本棘轮与失败告警，零提交时不消耗算力。

# Part A · 人审层 (Review Layer)

## 1. Introduction & Goals

### Problem Statement

开发者（及 AI 代理）改一个模块，本地仍要陪跑无关的固定核心名单，且词根映射容易漏掉跨模块间接调用方；随着测试库扩大，`main` 每次合入都跑双库全量的等待时间也会线性增长。目标是在不引入复杂状态机的前提下，把常规开发与合入反馈压到纯 `O(改动)`，同时将漏测窗口稳定控制在 24 小时以内。

### Interpretation (解读回显)

下表逐行对应 §7.6 的验收场景。修改任一格会改变验收标准。

| 验证方式 | 输入 / 操作 | 期望观察到的结果 |
|---|---|---|
| 👀 人审 + 自动验证 | 本地修改一个被其他模块间接引用的底层业务模块，再分别试一次只改说明文档和只改前端文件 | 改底层模块时经 AST 反向依赖图自动命中直接与间接关联测试且无固定核心名单陪跑；改文档或纯前端时明确显示无需运行 Python 测试。 |
| 👀 人审 + 自动验证 | 在远程提交可映射改动的 PR 并合入 `main`，再分别在无新提交与有新提交状态下触发 Nightly | PR 与 `main` 常规推送均只跑关联增量测试（不默认全量）；Nightly 在无新提交时快速跳过，有新提交时运行双库全量并执行成本棘轮。 |
| 🤖 自动验证 | 修改影响范围无法界定的全局配置（如 `tests/conftest.py` 或 `pytest.ini`） | 本地不隐式回退固定核心名单，明确提示改跑 `just test all`；远程当次直接回退常规全量并执行成本棘轮检查。 |

**我默默定了这些**

- 静态依赖图只用 Python 标准库 `ast` 解析 `src/` 与 `tests/` 的 import 关系，完全无状态、不维护外部缓存库，本地与 CI 选集 100% 一致。
- 本地按工作区差异（暂存、未暂存与未跟踪文件）选测；远程 PR 用 `HEAD^1`，`main` 用推送的 `before..after`。
- Nightly 优先比对上次成功 Nightly 的 `head_sha` 与当前 `main` HEAD，无新提交即跳过；手动 `workflow_dispatch` 始终可执行全量。

**我理解为不做**

- 不维护跨 CI 运行的轮换状态机、artifact 历史合并或 7/30 天轮换统计。
- 不削减前端构建、浏览器测试、文档构建、数据库迁移或静态检查。
- 不对「新增业务代码缺少对应测试」做不可豁免的硬阻断，也不做跨 CI 运行的手动全量回溯核验。

本地开发、PR 和 `main` 常规推送共享同一套增量选集规则。静态 import 覆盖不到的极少数动态/间接回归，由每日有提交才触发的 Nightly 双库全量统一兜底。

- [ ] 我确认这段解读与行为样例准确表达了我的需求。

### What The User Gets

开发者本地与 PR 都能秒级只跑真正受影响的测试（含间接调用方），仓库维护者每天只在有新合入时获得一次完整的双库全量回归与总耗时棘轮校验。

### Measurable Objectives

- 可准确映射的本地改动，无关测试文件数为零，且能命中至少一层以上的间接 import 调用方测试。
- 可映射的 PR 与 `main` 常规推送只执行关联测试，不再默认跑双库全量。
- 漏测兜底窗口封顶 24 小时；无新提交时 Nightly 跳过双库全量执行（零冗余测试耗时）。

## 2. Human Review Map (介入与风险地图)

2026-12-23 用户已在对话中确认改用「AST 反向依赖图纯增量 + 按需 Nightly 双库全量」方案（替代原 CI 轮换状态机与 FR-4）。下方复核框由用户保留，无需重复授权。§9 记录实施后的验收。

### 决策一：基于 AST 反向依赖图的改动分类与选测

**请确认：** 实施结果是否符合以下分类与选测规则？

| 改动 | 预期处理 |
|---|---|
| 普通业务代码（含共享/底层模块） | 经 AST 反向依赖图求传递闭包，跑全部直接与间接关联测试（叠加子目录 `conftest.py` 范围） |
| 数据库迁移 / 工具脚本 | 跑迁移测试与关联集成测试 / 对应守卫测试 |
| 仅文档、图片、`mkdocs.yml` 仅改顶层导航、或纯前端改动 | 跳过 Python 测试，保留文档构建、前端构建、浏览器测试等专项检查 |
| 无法判断影响范围的代码（全局配置、依赖锁、根 `tests/conftest.py`、基线缺失或无映射命中） | 远程当次直接回退常规全量；本地不隐式回退固定核心名单，提示运行 `just test all` |

- [ ] 复核 AST 依赖图选测口径、文档/纯前端跳过及未知影响的回退行为。

**验收：** 核对底层模块间接引用命中、文档/纯前端跳过、以及全局配置未知回退的实际执行清单。

### 决策二：按需 Nightly 双库全量兜底

**请确认：** 实施结果是否在 `main` 有新提交时每日运行一次双库常规全量与成本棘轮，并在无新提交时跳过？

- [ ] 复核 Nightly 触发判定（按 `head_sha` 去重）、双库全量执行、成本棘轮与失败自动开 Issue。

**验收：** 核对无新提交跳过、有新提交执行双库全量及手动 `workflow_dispatch` 强制全量三种路径。

### 自动门禁，不需要逐项人工审阅

执行器核对相对导入解析、循环依赖防死循环、删除/重命名旧路径保留、空集防误放行、本地提交标记语义与下游自定义测试参数兼容。

### 本次明确不涉及

保留现有 PostgreSQL/MySQL 数据库矩阵、前端专项检查与发布流程；不引入跨运行轮换状态机或常驻服务。

## 3. Usage And Impact After Implementation

### 开发者

仍从 `just test` / `just test-changed` 启动测试。改动底层共享模块时会自动带出上游受影响的测试文件；只改文档、纯前端或 `mkdocs.yml` 仅改导航时会明确显示跳过原因；改到全局配置时本地会提示跑 `just test all`。

### 仓库维护者

PR 和 `main` 常规推送快速反馈增量结果；每日 Nightly 在有新合入时自动完成双库全量回归和 `test-budget.json` 耗时上限校验，失败时自动在「main CI 失败」Issue 告警。需要即时全量验证时可手动触发 `workflow_dispatch`。

### Impact On Existing Behavior

- 本地 `just test` 不再默认并入 `tests/core_set.txt` 固定核心名单，通过表示本次改动关联测试已通过（或已显式执行 `just test all`）。
- `main` 常规推送不再默认跑双库全量，仅跑当次改动关联测试（未知改动仍当次跑全量）；双库全量与成本棘轮转移到每日按需 Nightly 及手动 `workflow_dispatch`。
- 极少数静态 import 无法捕捉的动态回归最长延迟至当日 Nightly 暴露，换取每次开发和合入的恒定快速反馈。

## 4. Requirement Shape

本地与远程共享同一份基于 Python `ast` 的反向依赖图选集器。常规推送只跑一次 pytest（纯增量），未知影响直接回退全量，Nightly 按 `main` 是否有新提交决定是否跑双库全量与成本棘轮。

# Part B · 执行器层 (Build Layer)

## 5. Repository Context And Architecture Fit

- Existing Path：`justfile.shared` 的 `test-changed` 调用 `changed --fallback-core`。`just test` 通过根 `justfile` 的 `--core-tier` 与 `tests/conftest.py` 在收集前筛选，另有 lint 和 `.last_tested_commit` 标记。`.github/workflows/ci.yml` 通过 `Choose test tier` 选择 `light` / `frontend` / `full`，且已有 `report-main-failure` 失败告警 job 与 `check_test_budget.py` 成本棘轮。
- Reuse Candidates：`scripts/shared/testing/test_tiers.py` 的 `changed_working_paths`、`select_changed_tests`、`working_tree_test_plan`、`ci_test_tier`、`_is_mkdocs_nav_only_change`、`TEST_TIERS_FRONTEND_PATTERNS`；以及 `scripts/shared/testing/check_test_budget.py` 和 `ci.yml` 的 `report-main-failure`。共享差异解析与 AST 依赖图全部收敛在 `scripts/shared/testing/test_tiers.py`，禁止在 workflow 复制路径逻辑。
- Architecture Constraints：保持工具层边界，不修改业务代码。共享 just 配方由模板显式启用新策略，保留下游自定义 `JUST_LOCAL_TEST_FLAGS` 和 `pytest-testmon` 入口。
- No frontend impact：仅调整 pytest 调度与 CI 触发。`frontend-admin` 使用 Vite，`frontend-public` 使用 Next.js，各目录 `pnpm dev`，管理端 `pnpm test`，跨端在 `tests/playwright-e2e` 运行 `pnpm test`，均保持原样。
- Existing PRD Relationship：pending 仅有 `.gitkeep`。承接归档 `P2-PERF-20261004-235405` 的分层机制，升级选测内核为 AST 反向依赖图，移除模板默认固定核心名单并入与 `main` 每次全量约定，保留共享库守卫与全量成本棘轮。无排期依赖。

## 6. Recommendation

### Recommended Approach

用 Python 标准库 `ast` 构建 `src/` 与 `tests/` 的静态 import 反向依赖图，与现有专项路径规则结合形成唯一选测内核；本地、PR、`main` 推送均只启动单次 pytest 执行增量测试；用「仅当天有新提交才执行」的 Nightly 双库全量兜底间接回归与成本棘轮。

### Proposed Solution Summary (实现机制)

1. **AST 反向依赖图**：在 `scripts/shared/testing/test_tiers.py` 中实现静态 import 解析（支持绝对导入、相对导入与包 `__init__.py`），建立 `被导入模块 -> 导入方模块` 反向边，从变更文件求传递闭包得到受影响测试集；子目录 `conftest.py` 变更覆盖该子目录全部测试。
2. **统一分类与单批执行**：本地 `just test` / `just test-changed` 与 CI `Choose test tier` 共用同一分类结果——可映射走纯增量、文档/纯前端/仅导航走明确跳过、未知影响本地提示 `just test all` 且远程当次直接跑全量。
3. **按需 Nightly**：在 `.github/workflows/ci.yml` 新增 `schedule` 与 `workflow_dispatch` 全量入口。`schedule` 先通过 GitHub REST API 比对上次成功 Nightly 的 `head_sha` 与当前 `main` HEAD，相同则跳过测试与构建；有新提交或首次运行则执行双库全量、JUnit 产出与 `check_test_budget.py --enforce-seconds`，失败复用 `report-main-failure`。

### Alternatives Considered

- 维持词根映射 + 每次 CI 附带 15 秒预算轮换与跨 run artifact 状态机：需维护跨 run artifact 读写、并发合并、损坏恢复与独立裁剪策略，复杂度高；且低频派生项目轮换空窗过长，第二批 pytest 冷启动在中小型仓库会抵消收益。
- 引入 `pytest-testmon` 作为 CI 强制选测方案：行级精度高，但跨 runner/分支维护 `.testmondata` SQLite 缓存脆弱，适合作为下游可选本地加速而非模板 CI 主干契约。
- 为未知改动引入跨 run 手动全量豁免与新增业务缺测硬阻断：误杀率高且跨 run API 核验复杂，已移除。

## 7. Implementation Guide

### 7.1 Core Logic

1. **差异来源**。本地对 `HEAD` 汇总工作区变化（暂存、未暂存与未跟踪文件），提交检查覆盖暂存快照且不得复用不同内容的标记。远程 PR 使用合并提交第一父与合并结果（`HEAD^1`），`main` push 使用事件 `before..after`（按需补拉基线，覆盖单次多提交推送）。删除与重命名保留旧路径；基线缺失或解析失败进入未知分支。
2. **AST 反向依赖图构建**。
   - 扫描 `src/` 与 `tests/` 下全部 `.py` 文件（跳过 `.venv`、`node_modules`、`__pycache__`、`playwright-e2e`）。
   - 建立文件路径与规范模块名的双向索引（例如 `src/backend/core/foo.py` ↔ `backend.core.foo`，`src/backend/core/__init__.py` ↔ `backend.core`，`tests/...` 同理）。
   - 用 `ast.parse` 提取每个文件的 `Import` 与 `ImportFrom`（正确解析相对导入 `level > 0`），记录 `target_module -> set[importer_path]` 反向邻接表。语法错误的文件不静默吞掉：若该文件本身在变更集中，按未知影响处理并提示原因；非变更文件记录诊断后跳过。
   - 从变更的 `.py` 文件出发做 BFS 传递闭包（带 `visited` 防循环依赖），收集所有可达的 `tests/**/test_*.py`。
   - 变更子目录 `tests/<subpkg>/conftest.py` 时，直接纳入该子目录下全部 `test_*.py`；根目录 `tests/conftest.py` 保持归入全局未知影响。
   - 删除的模块仍按其历史模块名匹配现有测试与源码中的 import 引用，确保删文件能命中仍引用它的测试。
3. **路径分类与选择**。逐路径归类：
   - **明确免测 Python**：纯文档/图片（`TEST_EXCLUDED_SUFFIX_PATTERN`）、`mkdocs.yml` 仅修改顶层 `nav`（`_is_mkdocs_nav_only_change`）、命中 `TEST_TIERS_FRONTEND_PATTERNS` 的纯前端改动。所有改动均属明确免测时，本地与远程均跳过 Python 测试，保留文档构建、前端构建、浏览器测试等专项检查。
   - **可映射改动**：`tests/**/test_*.py` 直接入选；`src/` 与测试辅助模块经 AST 反向依赖图求受影响测试集；`alembic/versions/` 映射迁移及关联集成测试；`hooks/` 与 `scripts/` 映射对应守卫测试（`tests/guards/` 下经 AST 或目录映射命中的测试）。可映射改动不做预算截断，命中测试全部执行。
   - **未知影响**：全局配置文件（`tests/conftest.py`、`pytest.ini`、`pyproject.toml`、`uv.lock`、`.pre-commit-config.yaml`、`.github/workflows/`）、基线缺失/解析失败，或任何非免测路径既未命中 AST 依赖图也未命中专项规则（含混合改动中任一路径未知）。
   - 仅明确免测允许空测试集；选中测试文件后 pytest 意外收集为零用例必须失败。保留常规 marker 排除口径（`not slow and not real_api and not redis`）。
4. **本地入口**。`just test` 与 `just test-changed` 共用同一选集结果，移除默认 `tests/core_set.txt` 固定名单并入与 `fallback-core`。
   - 可映射改动：单次 pytest 执行选中的关联测试文件。
   - 明确免测：跳过 pytest 并打印跳过原因；`just test` 在 lint 通过后写入带原因的提交标记，`just test-changed` 不写标记。
   - 未知影响：不静默回退核心名单，打印未覆盖路径并提示执行 `just test all`（非零退出；`just test all` 通过后刷新提交标记）。
   - 保留 `just test` 的 lint 前置、同树快路径与提交标记（标记绑定策略版本、基线与被测树），禁止空参数落入 pytest 全目录。
5. **远程常规运行（PR 与 `main` push）**。
   - 明确免测：跳过 Python 测试步骤并在 step summary 写明跳过原因，保留文档构建、前端构建、E2E 与发布冒烟。
   - 可映射改动：双库（PostgreSQL / MySQL）各自单次启动 pytest 仅执行选中的关联测试文件，在 step summary 列出选中的测试文件及命中原因（直接改动 / AST 间接依赖 / 专项规则）。
   - 未知影响：双库当次直接运行常规全量（`not slow and not real_api and not redis`），产出 JUnit 并运行 `check_test_budget.py --enforce-seconds` 成本棘轮。
   - `main` 推送失败继续触发 `report-main-failure` 自动开 Issue。
6. **按需 Nightly 双库全量与手动全量**。
   - `.github/workflows/ci.yml` 增加 `schedule`（每日低峰时段，如 `0 19 * * *` UTC）并在 `workflow_dispatch` 增加显式全量输入（如 `run_full_suite`）。
   - `schedule` 触发时，增加前置判断步骤：通过 GitHub REST API 查询同一 workflow 最近一次成功 `schedule` 运行的 `head_sha`（不依赖 runner 安装 `gh`），若与当前 `github.sha` 一致，则在 summary 标注「自上次成功 Nightly 以来 `main` 无新提交，跳过全量」并跳过双库测试步骤；若 `head_sha` 不同、查无历史或 API 查询失败，则保守执行双库常规全量、JUnit 产出与 `check_test_budget.py --enforce-seconds` 成本棘轮。
   - 手动 `workflow_dispatch` 开启全量时，跳过新提交判断，强制执行双库常规全量与成本棘轮。
   - Nightly 失败同样触发 `report-main-failure` 自动创建/追加「main CI 失败」Issue。

### 7.2 Change Impact Tree

```text
.
├── justfile / justfile.shared [修改] 本地纯增量入口、移除默认核心名单并入、标记语义与未知提示
├── scripts/shared/testing/test_tiers.py [修改] 实现 AST 反向依赖图、统一路径分类、输出命中原因与 CI 计划
├── tests/conftest.py [修改] 保留收集前过滤与显式文件选集，移除模板默认核心名单并入
├── .github/workflows/ci.yml [修改] PR/main 纯增量、未知回退全量、按需 Nightly schedule 与手动全量入口
├── tests/guards/test_local_core_tier_budget.py [修改] 用纯增量与 Nightly 契约替换旧固定核心名单断言
├── tests/guards/shared/test_test_tiers.py [修改] 补充 AST 绝对/相对导入、传递闭包、循环依赖、删文件、子目录 conftest、免测与未知回退测试
├── docs/ai-standards/testing.md、tooling.md、mkdocs.yml [核对并更新] 本地纯增量、AST 依赖图与 Nightly 全量口径
└── frontend-admin、frontend-public [不变] No frontend impact
```

### 7.3 Executor Drift Guard

| Check | Command | Expected Result | If It Fails, Inspect First |
|---|---|---|---|
| 旧回退 | `rg -n 'fallback-core|core-tier' justfile* .github/workflows tests/conftest.py` | 模板默认入口无固定核心名单并入与旧回退 | 自定义 flags 与下游兼容路径 |
| 单一选测源 | `rg -n 'select_changed_tests|ci-tier|ast' scripts/shared/testing .github/workflows` | 依赖图与路径分类仅存在于 `test_tiers.py` | workflow 内联脚本 |
| 隐藏依赖 | `rg -n 'core_set.txt|last_tested_commit|test-core-refresh' hooks scripts docs justfile*` | 标记语义一致，固定名单不参与模板默认选测 | 提交钩子与文档残留 |

风险登记：R3 本地 AST 增量与提交标记（rv-1），R2 远程纯增量与按需 Nightly（rv-2）、未知影响全量回退（rv-3），R1 文档及配置一致性（§9）。守卫随契约同步修改，保留能检出漏跑与空集误放行的负控。

### 7.4 Flow Or Architecture Diagram

```text
本地 / PR / main push:
  Git 差异 → 路径分类 → 明确免测（文档/图片/仅导航/纯前端）→ 跳过 Python 测试（保留专项检查）
                     → 未知影响 → 本地提示 just test all / 远程当次常规全量 + 成本棘轮
                     → 可映射   → AST 反向依赖图（传递闭包）+ 专项规则 → 单次 pytest 仅跑关联测试

每日 Nightly (schedule):
  比对上次成功 Nightly 的 head_sha 与当前 main HEAD
    → 相同 → 快速跳过（零全量测试耗时）
    → 不同 / 首次 → 双库常规全量 + JUnit + 成本棘轮 → 失败触发 report-main-failure
```

### 7.6 Realistic Validation Plan

在隔离 worktree 和获授权的测试仓库验证。AST 依赖图边界（绝对/相对导入、多跳传递闭包、循环依赖、删除模块引用、子目录 `conftest.py`、语法错误降级、迁移/脚本映射、Nightly `head_sha` 比对逻辑）由本地单测与守卫测试完整覆盖；真实入口验证覆盖本地 `just test` / `just test-changed`、全局配置未知回退，以及真实 Actions 的 PR 增量、`main` 增量与 Nightly 跳过/执行路径。实际远程事件无法运行时保留阻塞归档，静态解析不能替代真实 CI。

```yaml
- id: rv-1
  behavior: 本地修改一个被其他模块间接引用的底层业务模块，再分别试一次只改说明文档和只改前端文件
  reviewer: human
  presentation: rv-1-local.md
  real_entry: just test 和 just test-changed
  expected: 改底层模块时经 AST 反向依赖图自动命中直接与间接关联测试且无固定核心名单陪跑；改文档或纯前端时明确显示无需运行 Python 测试。
  mock_boundary: 仅允许隔离测试仓库内的样例模块与测试，使用真实 Git、入口与 pytest
  tier: R3
  test_layer: e2e
  required_for_acceptance: true
  critical_value_source: 工作区真实差异（含底层模块→中间模块→测试的间接引用链）、文档/前端文件及无关历史核心文件
  must_cross: Git 差异 → AST 反向依赖图选集 → just → pytest 或明确跳过 → 提交标记
  forbidden_bypasses: 禁止只调选集函数、硬编码测试列表或以计划替代实际运行报告
  fresh_state_probe: 新进程核对实际执行节点与提交标记，间接引用测试里的失败断言必须阻断放行
  final_tree_evidence: 记录实现树、夹具差异、被测树和完整运行日志，入口或选集脚本变化后重跑
  negative_control: 实现前用相同样例跑旧入口
  expected_fail: 旧版会带出无关核心名单文件，且改底层不同名模块时词根映射漏掉间接调用方测试
- id: rv-2
  behavior: 在远程提交可映射改动的 PR 并合入 main，再分别在无新提交与有新提交状态下触发 Nightly
  reviewer: human
  presentation: rv-2-ci.md
  real_entry: 授权的隔离仓库真实 pull_request、push 到 main 与 schedule/workflow_dispatch
  expected: PR 与 main 常规推送均只跑关联增量测试（不默认全量）；Nightly 在无新提交时快速跳过，有新提交时运行双库全量并执行成本棘轮。
  mock_boundary: 仅允许隔离测试仓库内的样例测试，使用真实 Git、Actions 事件与双库服务
  tier: R2
  test_layer: e2e
  required_for_acceptance: true
  critical_value_source: 事件载荷中的基线、提交 SHA、双库实际执行节点列表、Nightly head_sha 比对结果与 JUnit 成本报告
  must_cross: 事件 → 差异与 AST 选集 → 双库单次 pytest（或 Nightly 去重判断 → 双库全量 + 成本棘轮）
  forbidden_bypasses: 禁止跳过真实 workflow 事件或伪造 Nightly head_sha 跳过结论
  fresh_state_probe: 独立查看 PR、main push 与两次 Nightly 运行摘要，核对跳过与全量分支的实际执行步骤
  final_tree_evidence: 记录实现树、被测树和真实 Actions 运行链接，工作流或脚本变化后重跑
  negative_control: 实现前用相同可映射改动推到 main
  expected_fail: 旧版 main 推送日志执行全量套件而非关联增量测试
- id: rv-3
  behavior: 修改影响范围无法界定的全局配置（如 `tests/conftest.py` 或 `pytest.ini`）
  reviewer: verifier
  presentation: rv-3-unknown-fallback.md
  real_entry: just test、just test-changed 与 CI 档位/计划入口
  expected: 本地不隐式回退固定核心名单，明确提示改跑 `just test all`；远程当次直接回退常规全量并执行成本棘轮检查。
  mock_boundary: 仅允许隔离测试仓库内的样例改动，使用真实 Git、入口与选集/CI 计划脚本
  tier: R2
  test_layer: integration
  required_for_acceptance: true
  critical_value_source: 全局配置真实工作区与基线差异、本地退出码与提示、远程计划输出
  must_cross: Git 差异 → 路径分类 → 本地提示阻断或远程常规全量分支
  forbidden_bypasses: 禁止绕过 Git 差异采集或手工硬编码 tier 输出
  fresh_state_probe: 新进程分别复核本地未写入无效提交标记及远程当次选择全量档
  final_tree_evidence: 记录实现树、差异与命令输出日志，分类规则或入口变化后重跑
```

不得为可测性增加生产故障开关。

## 8. Delivery Dependencies

- Depends on tasks/issues:
  - none
- Gate type: none
- Sequence: via-main
- Notes: pending 无前置任务，实施时按执行锁和独立 worktree 规则操作。

## 9. Acceptance Checklist

### 9.1 人读呈递区（Human Review Surface）

主演示脚本：在真实终端改一个被间接引用的底层模块并展示 AST 命中的关联测试（零无关核心名单），再分别改文档和纯前端展示跳过原因；最后打开真实双库运行摘要，对照 PR / `main` 纯增量以及 Nightly 跳过与全量执行结果。交付时附终端日志与运行链接。

| 结果 | 审阅入口 | 快速核对 |
|---|---|---|
| rv-1 本地 AST 增量 | `just prd review P2-PERF-20261222-233634-incremental-tests-and-ci-rotation.md` | 改底层模块命中直接与间接测试且无固定名单；文档/前端明确跳过 |
| rv-2 远程增量与 Nightly | 同一审阅页的双库运行链接，交付时回填 | PR/`main` 只跑关联增量；Nightly 无提交跳过、有提交跑双库全量与成本棘轮 |

rv-3 的全局配置未知回退、本地提示与远程全量分支由 verifier 复核，异常才呈递。

### 9.2 Acceptance Evidence Package（机器证据 · verifier 入口，人默认跳过）

按 rv-3、rv-1、rv-2 顺序在 `tasks/evidence/P2-PERF-20261222-233634-incremental-tests-and-ci-rotation/` 汇总逐项原始日志、树标识、双库报告、负控和独立复核结论。当前未执行。

### Human-Confirmed (来自 Part A 风险地图)

- [ ] AST 反向依赖图选测、文档/纯前端跳过与未知影响回退符合决策一。
- [ ] 已查看本地范围、远程纯增量及按需 Nightly 双库全量结果，符合决策二。

### Architecture Acceptance

- [ ] 差异采集、AST 反向依赖图与路径分类仅有一份实现，本地与远程共享同一内核，无新增常驻服务或跨 run 轮换状态机。

### Dependency Acceptance

- [ ] 仅使用 Python 标准库 `ast` 与现有工具链，不新增第三方依赖，下游自定义测试参数与 `pytest-testmon` 入口继续可用。

### Behavior Acceptance

- [ ] rv-1 本地经 AST 精准命中直接与间接关联测试、文档/前端免测、失败阻断与提交标记一致。
- [ ] rv-2 远程 PR 与 `main` 常规推送单次 pytest 仅跑增量，Nightly 按 `head_sha` 无提交跳过、有提交跑双库全量与成本棘轮。
- [ ] rv-3 未知影响在本地不隐式回退核心名单并提示 `just test all`，在远程当次直接回退常规全量。

### Documentation Acceptance

- [ ] 更新测试和工具规范（AST 反向依赖图、本地纯增量与 Nightly 全量口径），核对导航，`uv run mkdocs build --strict` 通过。

### Validation Acceptance

- [ ] `uv run pytest tests/guards/shared/test_test_tiers.py tests/guards/test_local_core_tier_budget.py` 通过（覆盖 AST 绝对/相对导入、传递闭包、循环依赖、删文件、子目录 `conftest.py`、免测、未知回退与 Nightly 去重判断）。
- [ ] §7.3 搜索与 §7.6 真实入口均完成，实际执行结果与最终树一致。

### Delivery Readiness

- [ ] 回填 §9.1 入口，交付可复核证据，独立 verifier PASS，无未解决阻塞。

## 10. Functional Requirements

- FR-1: 实现基于 Python 标准库 `ast` 的静态 import 反向依赖图（叠加子目录 `conftest.py` 与迁移/脚本专项规则），本地与远程共享同一增量选测内核。
- FR-2: 本地 `just test` / `just test-changed` 与远程 PR / `main` 常规推送均只跑关联增量测试，文档/图片/仅导航/纯前端明确跳过；未知影响本地提示 `just test all`、远程当次直接回退常规全量。
- FR-3: 新增每日按需 Nightly 双库全量（按上次成功 `head_sha` 判断无新提交即跳过）及手动 `workflow_dispatch` 全量入口，保留 JUnit、`test-budget.json` 成本棘轮与 `report-main-failure` 失败告警。

## 11. Non-Goals

不调整业务代码、前端专项范围或数据库矩阵，不维护跨 CI 运行的轮换状态机或常驻测试服务，不对新增业务缺测做不可豁免的硬阻断。

## 12. Risks And Follow-Ups

- 静态 `ast` import 依赖图无法捕捉极少数纯动态反射/字符串加载路径，由每日按需 Nightly 双库全量兜底（窗口 ≤ 24 小时）。
- 若未来某大型派生项目每日合入极多、Nightly 失败后排查归因成本变高，再评估在该项目上引入 `git bisect` 辅助或叠加轮换策略，不在模板默认引入状态机复杂度。
- 回滚时一并恢复原核心名单选择、本地标记、CI 档位与守卫契约。

## 13. Decision Log

| # | 决策问题 | 选择 | 放弃的方案 | 理由 |
|---|---|---|---|---|
| D-01 | 常规验证范围 | 本地、PR 与 `main` 常规推送纯增量 | 本地固定核心名单 + `main` 每次全量 | 把日常等待压到 `O(改动)` |
| D-02 | 增量选测机制 | Python 标准库 `ast` 静态 import 反向依赖图 + 专项规则 | 纯词根映射 / CI 维护 testmon 缓存 | 毫秒级无状态，精准命中跨模块间接调用方 |
| D-03 | 间接回归兜底 | 有新提交才执行的每日 Nightly 双库全量 | 每次 CI 15 秒预算轮换 + 跨 run artifact 状态机 | 复杂度砍掉大半、适配高低频派生项目、空窗恒定 ≤ 24h 且保留成本棘轮 |
| D-04 | 未知影响处理 | 本地提示 `just test all`、远程当次直接回退常规全量 | 跨 run 手动全量豁免 + 新增缺测硬阻断 | 减少误杀与跨 run 状态核验成本 |
