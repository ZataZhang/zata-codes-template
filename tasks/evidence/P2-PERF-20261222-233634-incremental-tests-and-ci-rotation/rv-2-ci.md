# rv-2 证据：远程 PR/main 增量与按需 Nightly（本地计划与判定已实测；真实远程 Actions 事件验证阻塞）

> **当前状态：⏸️ 验证阻塞（仅远程 GitHub Actions 事件部分未完成）**
> 本执行环境任务规则明确禁止执行 agent 运行 `git push`、创建 PR 或直接提交代码（均由 runner 统一发布），且 `schedule` 只在默认分支 `main` 合并后触发；PRD §7.6 明确写明「实际远程事件无法运行时保留阻塞归档，静态解析不能替代真实 CI」。因此下面**只**呈递本地真实 `ci-plan` CLI 与 `nightly-check` HTTP 子进程的执行结果，绝不声称远程 PR / `main` / Nightly 已在 GitHub Actions 上跑过。

> 验证层级：integration（本地真实 Git 多提交历史 + 真实 `ci-plan` / `nightly-check` CLI 子进程 + 本地真实 HTTP 服务返回 GitHub REST JSON + 当前交付 `ci.yml` YAML 结构契约核对）；外部 GitHub REST 服务端由本地 HTTP 桩替代（mock 边界，已在字幕/文本披露）。

- 采集时分支 HEAD：`cfaed7299537aec47de1df976146061e0874327b`（当前 main 夹具 HEAD 示例：`6e9f981729bfdf0e5bcbde5fe02909bc79de6c8f`）
- 夹具期望关联测试文件集合：`['tests/integration/test_gamma_consumer.py', 'tests/unit/test_alpha_consumer.py', 'tests/unit/test_beta_consumer.py']`

## 1. Negative Control（先变红）

- 可复现负控命令：`uv run --no-sync python tasks/evidence/P2-PERF-20261222-233634-incremental-tests-and-ci-rotation/scripts/rv2_ci_local.py --negative-only`
- 负控 A：用 `git show` 取 `BASE_COMMIT` 旧 `ci.yml` 中的 `Choose test tier` 真实 bash 脚本，将事件名替换为 `push` 后在 mappable 差异场景真实执行；再对其产出的 `tier` 套用与绿路径相同的增量契约断言（预期失败）。
- 负控 B：在测试边界替换 `fetch_last_successful_nightly_sha` 返回错误 `head_sha`（模拟去重逻辑坏掉但不改生产代码），断言「同当前 SHA 必须跳过」失败（预期失败）。

```text
remote incremental contract violated: mode=full test_paths=['tests/'] (expected mode=incremental and ['tests/integration/test_gamma_consumer.py', 'tests/unit/test_alpha_consumer.py', 'tests/unit/test_beta_consumer.py'])
旧 `Choose test tier` 在 push 下真实 bash 输出：tier=full；旧全量步骤 `Run local test suite` 条件 `steps.test_tier.outputs.tier != 'light' && steps.test_tier.outputs.tier != 'frontend'` 将命中并执行 `pytest tests/` 全量套件。
---
nightly skip oracle failed on unchanged main HEAD: should_run=True (上次成功 Nightly head_sha=different-stale-sha 与当前 f38ba2d99cbb2a60a91ec75cea5aff3fe314f329 不同，执行全量)
```

## 2. 本地真实 `ci-plan` 与 `nightly-check` 绿结果（非远程 Actions 运行）

### PR 场景（`CI_EVENT_NAME=pull_request`，基线 `HEAD^1`）
- `ci-plan` 输出 mode：`incremental`；选中文件：`['tests/integration/test_gamma_consumer.py', 'tests/unit/test_alpha_consumer.py', 'tests/unit/test_beta_consumer.py']`（单批次增量，非 `pytest tests/` 全量）。
- summary 含命中原因列表：包含 `命中原因` 与 `AST`。

### `main` 多提交 push 场景（`before..HEAD` 跨 2 个新提交）
- `ci-plan` 输出 mode：`incremental`；选中文件：`['tests/integration/test_gamma_consumer.py', 'tests/unit/test_alpha_consumer.py', 'tests/unit/test_beta_consumer.py']`。
- 基线缺失（不存在的 before SHA）对照：mode=`full`（保守回退全量）。

### 手动 `workflow_dispatch` 与 Nightly `ci-plan`
- `run_full_suite=true`：`full`；`run_full_suite=false`：`incremental`；`schedule` 全量计划：`full`。

### Nightly `head_sha` 去重（`nightly-check` CLI + 真实本地 HTTP 请求）
- 无新提交（服务端返回当前 HEAD SHA）：`should_run=false`，summary 原文：`### Nightly 全量判定

- 自上次成功 Nightly（head_sha=6e9f981729bfdf0e5bcbde5fe02909bc79de6c8f）以来 main 无新提交，跳过全量测试与构建`
- 有新提交（服务端返回旧 SHA）：`should_run=true`
- 无历史（空 `workflow_runs`）保守：`should_run=true`；API 500 保守：`should_run=true`
- 非 `schedule` 事件（本地预检防跳过陷阱分支）：`should_run=true`（请求计数验证未发 HTTP）

### 当前交付 `ci.yml` 契约核对（YAML 解析）
- 数据库 matrix 保持：`['PostgreSQL', 'MySQL']`；重 job 全部被 `nightly-precheck` job 级门禁控制：`{'frontend-build': {'needs_has_precheck': True, 'if_uses_should_run': True}, 'validate-template': {'needs_has_precheck': True, 'if_uses_should_run': True}, 'e2e': {'needs_has_precheck': True, 'if_uses_should_run': True}}`
- 增量步骤（单次 pytest 调用）：`selected_tests=()
while IFS= read -r test_path; do
  [ -n "$test_path" ] && selected_tests+=("$test_path")
done < "$RUNNER_TEMP/ci-test-files.txt"
if [ "${#selected_tests[@]}" -eq 0 ]; then
  echo "ERROR: 增量模式测试文件列表为空，拒绝空参数运行 pytest 全目录。"
  exit 1
fi
echo "本次增量关联测试（${#selected_tests[@]} 个文件，单次 pytest 批次）："
printf '  %s\n' "${selected_tests[@]}"
uv run pytest "${selected_tests[@]}" -v -m "not slow and not real_api and not redis"`
- 全量步骤（JUnit）：`uv run pytest tests/ -v -m "not slow and not real_api and not redis" --junit-xml=.test-budget-junit.xml --durations=10`
- 成本棘轮步骤：`uv run python scripts/shared/testing/check_test_budget.py --junit-xml=.test-budget-junit.xml --enforce-seconds`
- 失败告警 job 条件：`${{ failure() && (github.event_name == 'push' || github.event_name == 'schedule' || github.event_name == 'workflow_dispatch') }}`

## 3. 合并后补验真实远程 Actions 的入口（未在本阶段执行）

1. PR 增量：runner 发布 Draft PR 后，在 PR checks 打开 `Validate Template (PostgreSQL)` 与 `(MySQL)`，核对 `Run incremental test suite` 被执行、`Run full test suite` 被跳过，且 step summary 列出与改动关联的测试文件。
2. `main` 增量：PR 合入 `main` 后查看该 push 触发的 `CI` run，核对同一增量步骤与选中文件（本 PR 自身改动了 `ci.yml` 属未知影响，预期当次回退 `full`；下一次仅业务/测试改动的 `main` push 才应展示纯增量，补验时可用一个仅改业务模块的后续 PR 或隔离测试分支验证）。
3. Nightly 无新提交跳过：对 `main` 手动触发一次 `workflow_dispatch`（`run_full_suite=true`）产生基线全量记录；若该 run 是 `schedule` 历史则由下一次 `schedule` 比对（可用 `gh workflow run ci.yml --ref main` 触发手动全量，之后等 `schedule` 或用 API 检查 `event=schedule` 运行摘要）；或直接触发两次 `schedule` 需 GitHub 定时/手动 API 支持，推荐在合并后 24h 内检查 `gh run list --workflow ci.yml --event schedule --limit 5 --json databaseId,headSha,conclusion,url` 及无新提交重复触发行为。
4. Nightly 有新提交与棘轮：确认 `schedule` 在 `main` 有新提交且 `nightly-precheck` 输出 `should_run=true` 后，`Run full test suite` 与 `Check full-tier test budget`（带 `--enforce-seconds`）均执行并产出 JUnit 与 summary 报告。

相关跟踪入口：Issue `https://github.com/ZataZhang/zata-codes-template/issues/150`（由 PR 的 `Closes #150` 关联；补验记录应追加到 Issue 或后续补验 PR）。
