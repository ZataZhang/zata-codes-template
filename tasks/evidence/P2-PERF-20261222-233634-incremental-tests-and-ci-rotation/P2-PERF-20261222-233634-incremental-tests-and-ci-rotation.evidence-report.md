## 人审导航 / Human Review Navigation

本页汇总 Issue #150 PRD 的人读入口与证据位置（全部为仓库相对路径，可在仓库根目录直接执行 `open` 命令或点击本地文件；远程 PR 链接在 runner 发布 Draft PR 后由 PR 正文与证据评论自动给出）。

| 审阅项 | 入口 / 文件（仓库相对路径） | 快速核对什么 | 打开命令（在仓库根执行） |
|---|---|---|---|
| 主演示录屏（先看这段） | `tasks/evidence/P2-PERF-20261222-233634-incremental-tests-and-ci-rotation/demo-incremental-tests.mp4` | 5 屏顺序展示：底层改动 AST 命中直接+2跳+3跳间接测试；文档/前端明确跳过；失败断言与未知配置阻断；Nightly head_sha 去重（字幕标 mock，未验证）；[历史 PR #151 两库全量与成本结果](https://github.com/ZataZhang/zata-codes-template/actions/runs/51115862159)（修复前提交） | `open "tasks/evidence/P2-PERF-20261222-233634-incremental-tests-and-ci-rotation/demo-incremental-tests.mp4"` |
| rv-1 本地纯增量证据 | `tasks/evidence/P2-PERF-20261222-233634-incremental-tests-and-ci-rotation/rv-1-local.md`（`just prd review P2-PERF-20261222-233634-incremental-tests-and-ci-rotation.md` 同源） | 绿路径 `just test` 与 `just test-changed` 各只执行 3 个消费者测试文件（无 `test_legacy_core_guard.py` 陪跑）；失败探针退出 1；文档/前端跳过输出与标记行 | `open "tasks/evidence/P2-PERF-20261222-233634-incremental-tests-and-ci-rotation/rv-1-local.md"` |
| rv-2 本地计划与 Nightly 判定证据（远程部分验证阻塞） | `tasks/evidence/P2-PERF-20261222-233634-incremental-tests-and-ci-rotation/rv-2-ci.md` | 第 1 节负控（旧 `Choose test tier` push 得 `tier=full`）；第 2 节本地 `ci-plan` 与 `nightly-check` HTTP 实测；第 3 节合并后真实 Actions 补验命令 | `open "tasks/evidence/P2-PERF-20261222-233634-incremental-tests-and-ci-rotation/rv-2-ci.md"` |
| rv-3 全局未知回退证据（verifier 向，异常才呈递） | `tasks/evidence/P2-PERF-20261222-233634-incremental-tests-and-ci-rotation/rv-3-unknown-fallback.md` | 本地两入口退出码均为 2、提示 `just test all`、标记不被改写；远程 `ci-plan` 输出 `mode=full` 且预算步骤带 `--enforce-seconds` | `open "tasks/evidence/P2-PERF-20261222-233634-incremental-tests-and-ci-rotation/rv-3-unknown-fallback.md"` |

录屏本地内嵌预览（`<video>` 标签与上方 `open` 命令并用；录屏为本地证据产物，不上传公开图床）：

<video src="demo-incremental-tests.mp4" controls width="960"></video>

已交叉核对执行器自检：

- 三条 `evidence.json` 命令均按与交付门禁相同的判据复跑核对（见 `kc evidence check` 输出摘要），且每条负控 `--negative-only` 均独立运行确认退出码 1 与预期 `AssertionError`。
- PRD 的 `Human-Confirmed` 项保持未勾选；`⏸️ 验证阻塞` 仅对应 rv-2 可映射 PR、main 增量和真实 Nightly 事件尚未验证，未勾选的执行侧条目与 Final Reconciliation 的 blocker/follow-up 保持一致。

## 1. 实现与交付范围核对

- 唯一选集内核：`scripts/shared/testing/test_tiers.py`（`build_ast_dependency_graph` / `classify_change_paths` / `build_local_plan` / `build_ci_plan` / `nightly-check`），AST 解析仅用 Python 标准库 `ast`（仅 MkDocs nav 比较惰性使用既有 `yaml`；`nightly-check` 纯标准库可脱离虚拟环境运行）。
- 本地入口：`justfile.shared` 的 `test` 与 `test-changed` 均走 `local-plan`，默认不读 `tests/core_set.txt`；根 `justfile` 的 `JUST_LOCAL_TEST_FLAGS` 不含 `--core-tier`；`tests/conftest.py` 的旧开关仅作 AST 兼容过滤，不合并名单。
- 远程入口：`.github/workflows/ci.yml` 的 `Choose test tier` 只调用 `ci-plan`；增量步骤单次调用 `pytest` 传入清单数组；全量步骤与唯一 `--enforce-seconds` 预算步骤限定 `mode == 'full'`；`nightly-precheck` job 在 job 级控制 `frontend-build`、`validate-template`、`e2e` 跳过；`report-main-failure` 覆盖 `push`、`schedule`、`workflow_dispatch`。

## 2. 证据文件与复现命令

| item_number | 证据文件 | 复现命令（退出 0 为绿） | 负控命令（预期退出 1） |
|---|---|---|---|
| 1 | `rv-1-local.md` | `uv run --no-sync python tasks/evidence/P2-PERF-20261222-233634-incremental-tests-and-ci-rotation/scripts/rv1_local.py` | `uv run --no-sync python tasks/evidence/P2-PERF-20261222-233634-incremental-tests-and-ci-rotation/scripts/rv1_local.py --negative-only` |
| 2 | `rv-2-ci.md` | `uv run --no-sync python tasks/evidence/P2-PERF-20261222-233634-incremental-tests-and-ci-rotation/scripts/rv2_ci_local.py`（输出含 `REMOTE_NIGHTLY_SCHEDULE_AND_MAIN_INCREMENTAL_NOT_VERIFIED`） | `uv run --no-sync python tasks/evidence/P2-PERF-20261222-233634-incremental-tests-and-ci-rotation/scripts/rv2_ci_local.py --negative-only` |
| 3 | `rv-3-unknown-fallback.md` | `uv run --no-sync python tasks/evidence/P2-PERF-20261222-233634-incremental-tests-and-ci-rotation/scripts/rv3_unknown.py` | `uv run --no-sync python tasks/evidence/P2-PERF-20261222-233634-incremental-tests-and-ci-rotation/scripts/rv3_unknown.py --negative-only` |

各文件只包含对应 item 的运行输出；脚本与中间帧均位于 `scripts/` 子目录或 `.gitignore` 排除范围内，原始中间 `.png` 不提交进代码历史。代码树指纹：详见各 `rv-*.md` 顶部记录的核心交付文件 SHA-256（最终提交后可由 `git rev-parse HEAD^{tree}` 复核）。

## 独立验证 RED 后的修复复测

带 src 前缀的失败用例已在真实入口执行并退出 1，标准库 types 使用方未被选入业务模块测试。删除模块的新增守卫先失败再通过。36 项守卫通过，证据命令 3/3 通过。独立复验由 runner 执行。
