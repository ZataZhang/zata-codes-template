# P2-PERF-20261222-233634-incremental-tests-and-ci-rotation · 验证计划

对应 PRD：`tasks/pending/P2-PERF-20261222-233634-incremental-tests-and-ci-rotation.md`（由 runner 在交付门禁通过后归档到 `tasks/archive/`）。

## 风险与预言映射

| 预言 | 风险层级 | 验证入口 | 证据文件 | 负控（先红后绿） |
|---|---|---|---|---|
| rv-1 | R3 | 隔离 Git 仓库中的真实 `just test` / `just test-changed` → pytest `-rA` 实际执行节点 → `.last_tested_commit` 与独立 `check_test_flag.sh` | `rv-1-local.md` | 对 `BASE_COMMIT` 旧 `justfile.shared` + `test_tiers.py` 跑同一真实入口与同一选集断言：预期 AssertionError 非零退出，实测旧入口只跑 `test_legacy_core_guard.py` 核心名单并漏掉全部消费者测试 |
| rv-3 | R2 | 真实 `just test` / `just test-changed` 与 `test_tiers.py ci-plan` CLI 子进程 + `ci.yml` YAML 契约解析 | `rv-3-unknown-fallback.md` | 旧 `just test-changed` 在 `tests/conftest.py` 变更下回退核心名单并 `1 passed` 退出 0，跑同一未知本地契约断言抛 AssertionError 退出 1 |
| rv-2 | R2（部分阻塞） | 本地 `ci-plan` CLI（PR / 多提交 push / dispatch）、`nightly-check` 子进程对本地 HTTP REST 桩、`ci.yml` 门禁解析；真实 GitHub Actions 事件在合并后补验 | `rv-2-ci.md` | 负控 A 真实执行旧 `ci.yml` `Choose test tier` bash 块（push 输出 `tier=full` 走全量 `pytest tests/`）套用增量断言失败；负控 B 测试边界模拟去重失效后跳过断言失败 |

## 真实边界与夹具说明

- 所有 RV 脚本放在本目录 `scripts/` 下（被 `.gitignore` 排除，不进入代码提交，随证据分支上传），`evidence.json` 不进入代码提交；三份规定报告与本包指定 `.md` 呈递报告按仓库 `.gitignore` 白名单提交。
- rv-1 / rv-3 使用隔离临时目录中的真实 Git 仓库与真实 `just` 二进制；样例业务模块与测试按 PRD `mock_boundary` 允许为夹具。为避免在临时目录重复同步依赖，`bin/uv` 仅把 `uv run` 解释器转发到当前工作树 `.venv` 的 Python/pytest/pre-commit，选集脚本、justfile、quality_flag 钩子与 pytest 全部走真实实现，未给生产代码添加任何故障开关。
- rv-2 的真实 GitHub Actions 事件需要 `git push` 与 PR 权限，而当前任务执行规则明确禁止执行 agent push / 创建 PR（runner 独占发布），且 `schedule` 只在默认分支合并后生效。按 PRD §7.6 约定采用 `⏸️ 验证阻塞` 路径，绝不伪造远程运行链接或把本地 HTTP 桩冒充远程成功。
