# rv-3 证据：全局配置未知影响本地提示 `just test all`、远程计划回退全量

> 验证层级：integration 真实入口（真实 Git 差异 + 真实 `just test` / `just test-changed` shell 入口 + 真实进程与 pytest 隔离执行 + `ci-plan` CLI 子进程 + YAML 契约解析）。场景内仅样例业务模块/测试为夹具，`uv run` 由临时 PATH 转发到当前工作树真实 Python/pytest/pre-commit。

- 采集时分支 HEAD：`cfaed7299537aec47de1df976146061e0874327b`
- `test_tiers.py` SHA-256：`99c63fedb2fdcb48cb168826872765838fbd7cb928db01cb0d1cb424a197ef13`
- 本地入口验证结论：**通过**（tests/conftest.py、pytest.ini、混合全局改动均退出码 2，打印 `just test all`，未执行任何 pytest 用例，不回退核心名单，已有标记字节不变、无标记时不新建标记，新进程 `check_test_flag.sh` 拒绝旧标记）。

## 1. Negative Control（先变红）

- 可复现负控命令：`uv run --no-sync python tasks/evidence/P2-PERF-20261222-233634-incremental-tests-and-ci-rotation/scripts/rv3_unknown.py --negative-only`
- 负控执行方式：在临时场景仓库放入 `BASE_COMMIT` 上的旧 `justfile.shared` 与旧 `test_tiers.py`（真实旧 `just test-changed` 入口），改 `tests/conftest.py` 后执行，并把与绿路径相同的未知影响契约断言作用于它。
- 结果：断言如期抛出 `AssertionError`（负控检查进程非零退出，判红成立）。

```text
legacy unknown-impact behavior mismatch: just test exit_code=0 (expected 2); just test-changed exit_code=0 (expected 2); pytest ran and reported passed cases during unknown local check
--- just test output ---
🔍 变更相关测试：1 个路径
.                                                                        [100%]
1 passed in 0.00s
  · 变更命中全局影响面（conftest / pytest.ini / shared / 依赖锁），本地档需配全量复核
影响面无法收窄：已给出核心档 + 可映射到的测试（1 个），收尾请跑 `just test all`。

--- just test-changed output ---
🔍 变更相关测试：1 个路径
.                                                                        [100%]
1 passed in 0.00s
  · 变更命中全局影响面（conftest / pytest.ini / shared / 依赖锁），本地档需配全量复核
影响面无法收窄：已给出核心档 + 可映射到的测试（1 个），收尾请跑 `just test all`。
```

## 2. 当前实现真实入口绿路径

### 场景：tests/conftest.py with pre-existing flag

- `just test` 退出码：`2`；`just test-changed` 退出码：`2`
- `.last_tested_commit` 是否存在：`True`
- 已有标记字节未变：`True`；新进程 `check_test_flag.sh` 退出码：`1`

`just test` 输出：
```text
### 回退常规全量 / 未知影响提示

影响范围无法收窄，远程当次执行常规全量与成本棘轮（本地提示 `just test all`）：

- tests/conftest.py：全局配置/工作流变更，影响范围无法收窄
ERROR: 影响范围无法收窄，本地不隐式回退固定核心名单。
       请执行 just test all 运行全量；通过后本入口才会写入有效提交标记。
error: recipe `test` failed with exit code 2
```

`just test-changed` 输出：
```text
### 回退常规全量 / 未知影响提示

影响范围无法收窄，远程当次执行常规全量与成本棘轮（本地提示 `just test all`）：

- tests/conftest.py：全局配置/工作流变更，影响范围无法收窄
ERROR: 影响范围无法收窄，本地不回退固定核心名单；请执行 just test all。
error: recipe `test-changed` failed with exit code 2
```

### 场景：pytest.ini from no-flag state

- `just test` 退出码：`2`；`just test-changed` 退出码：`2`
- `.last_tested_commit` 是否存在：`False`
- 独立进程后再次读取标记文件存在：`False`

`just test` 输出：
```text
### 回退常规全量 / 未知影响提示

影响范围无法收窄，远程当次执行常规全量与成本棘轮（本地提示 `just test all`）：

- pytest.ini：全局配置/工作流变更，影响范围无法收窄
ERROR: 影响范围无法收窄，本地不隐式回退固定核心名单。
       请执行 just test all 运行全量；通过后本入口才会写入有效提交标记。
error: recipe `test` failed with exit code 2
```

`just test-changed` 输出：
```text
### 回退常规全量 / 未知影响提示

影响范围无法收窄，远程当次执行常规全量与成本棘轮（本地提示 `just test all`）：

- pytest.ini：全局配置/工作流变更，影响范围无法收窄
ERROR: 影响范围无法收窄，本地不回退固定核心名单；请执行 just test all。
error: recipe `test-changed` failed with exit code 2
```

### 场景：mixed source + global conftest change

- `just test` 退出码：`2`；`just test-changed` 退出码：`2`
- `.last_tested_commit` 是否存在：`False`

`just test` 输出：
```text
### 回退常规全量 / 未知影响提示

影响范围无法收窄，远程当次执行常规全量与成本棘轮（本地提示 `just test all`）：

- tests/conftest.py：全局配置/工作流变更，影响范围无法收窄
ERROR: 影响范围无法收窄，本地不隐式回退固定核心名单。
       请执行 just test all 运行全量；通过后本入口才会写入有效提交标记。
error: recipe `test` failed with exit code 2
```

`just test-changed` 输出：
```text
### 回退常规全量 / 未知影响提示

影响范围无法收窄，远程当次执行常规全量与成本棘轮（本地提示 `just test all`）：

- tests/conftest.py：全局配置/工作流变更，影响范围无法收窄
ERROR: 影响范围无法收窄，本地不回退固定核心名单；请执行 just test all。
error: recipe `test-changed` failed with exit code 2
```

## 3. 远程 CI 计划与成本棘轮契约入口

- PR `ci-plan` CLI 退出码：`0`；`GITHUB_OUTPUT` 记录：`mode=full`
- push（`uv.lock` 全局变更）`ci-plan` CLI 退出码：`0`；输出：`mode=full`

PR `ci-plan` step summary：
```text
### 回退常规全量 / 未知影响提示

影响范围无法收窄，远程当次执行常规全量与成本棘轮（本地提示 `just test all`）：

- tests/conftest.py：全局配置/工作流变更，影响范围无法收窄
```

- 全量回退步骤命令：`uv run pytest tests/ -v -m "not slow and not real_api and not redis" --junit-xml=.test-budget-junit.xml --durations=10`
- 成本棘轮步骤条件：`steps.test_tier.outputs.mode == 'full'`
- 成本棘轮步骤命令：`uv run python scripts/shared/testing/check_test_budget.py --junit-xml=.test-budget-junit.xml --enforce-seconds`

> 注：远程 GitHub Actions 真实触发属于 rv-2 的远程事件范围；本项 `ci-plan` 与 workflow 步骤契约已本地实测通过，对应 PRD §9 Behavior Acceptance 的 rv-3 项可据本证据核验。
