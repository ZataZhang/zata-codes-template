# rv-1 证据：本地 AST 精准命中直接与间接关联测试、文档/前端免测与提交标记一致

> 验证层级：e2e 真实入口（隔离临时仓库内真实 Git 差异与提交 → 真实 `just test` / `just test-changed` → 真实 `test_tiers.py` AST 选集与真实 pre-commit ruff lint → 真实 pytest 进程及 `-rA` 执行节点报告 → `.last_tested_commit` 与独立新进程 `check_test_flag.sh` 复核）。样例业务模块与测试在隔离临时仓库内构造；`uv run` 通过临时 PATH 转发到当前工作树已安装的 Python/pytest/pre-commit（不另建环境、不改入口代码）。

- 夹具调用链：`src/acme_core/prime_coeff.py`（底层）← `src/acme_core/math_engine.py` ← `src/acme_flow/step_bridge.py`；直接测试 `tests/unit/test_alpha_consumer.py` 导入 `prime_coeff`，两跳间接测试 `tests/unit/test_beta_consumer.py` 导入 `math_engine`，三跳间接测试 `tests/integration/test_gamma_consumer.py` 导入 `step_bridge`。三个测试文件名均不含 `prime`/`coeff` 词根。
- 采集时分支 HEAD：`cfaed7299537aec47de1df976146061e0874327b`；核心交付文件组合 SHA-256：`e30a4ce1d7560719c7ac13ac0f222ee9ea3d3700a5fb82c7c714eff312a3d5f9`
- 选集断言不是只看计划：全部比对 `PYTEST_ADDOPTS=-rA` 输出中 pytest 实际执行的 `PASSED`/`FAILED` 节点文件集合。
- 场景基线内置 `tests/core_set.txt` 指向无关测试 `tests/guards/test_legacy_core_guard.py`（该文件同时打了 `pytest.mark.core`），用于证明旧固定名单与 core 标记均不被陪跑。

## 1. Negative Control（先跑旧入口变红）

- 可复现负控命令：`uv run --no-sync python tasks/evidence/P2-PERF-20261222-233634-incremental-tests-and-ci-rotation/scripts/rv1_local.py --negative-only`
- 方式：在隔离场景仓库放入 `BASE_COMMIT` 的旧 `justfile.shared` 与旧 `test_tiers.py`，修改同一个底层 `src/acme_core/prime_coeff.py`，运行真实旧入口 `just test-changed`，再对 pytest 实际执行节点跑与绿路径相同的新契约断言。
- 负控结果：断言如期失败（负控命令退出码 1），证明该检查能识别旧版核心名单回退陪跑与漏间接调用方测试。

```text
rv-1 local incremental contract violated: legacy just test-changed exit=0 executed files=['tests/guards/test_legacy_core_guard.py'] (expected exactly ['tests/integration/test_gamma_consumer.py', 'tests/unit/test_alpha_consumer.py', 'tests/unit/test_beta_consumer.py'] with zero core-list companion); legacy ran unrelated core-list file=True, missed all 3 direct/indirect consumer tests=True
--- legacy just test-changed output ---
🔍 变更相关测试：1 个路径
.                                                                        [100%]
==================================== PASSES ====================================
=========================== short test summary info ============================
PASSED tests/guards/test_legacy_core_guard.py::test_unrelated_legacy_core
1 passed in 0.00s
  · src/acme_core/prime_coeff.py -> tests/backend, tests/guards, tests/unit, tests/integration, tests/cli, tests/*.py 同名词根
没有映射到相关测试：已回退核心档。
```

## 2. 底层模块改动：真实 `just test` 与 `just test-changed` 绿路径

- `just test` 退出码：`0`；实际执行测试文件集合：`['tests/integration/test_gamma_consumer.py', 'tests/unit/test_alpha_consumer.py', 'tests/unit/test_beta_consumer.py']`
- `just test-changed` 退出码：`0`；实际执行测试文件集合：`['tests/integration/test_gamma_consumer.py', 'tests/unit/test_alpha_consumer.py', 'tests/unit/test_beta_consumer.py']`
- 无关核心测试陪跑文件数：`0`（两个入口均未执行 `tests/guards/test_legacy_core_guard.py`）
- `just test-changed` 未改写提交标记：`True`
- 提交标记内容（含第 4 行策略版本、第 5 行模式）：`['main', 'd81b60300e60cb75725eb7ae81a2f821efac5e88', 'bc9d24254719f5b5a232001aa1d701840bd9b176', 'ast-incremental-v1', 'incremental']`
- 独立新进程 `check_test_flag.sh` 退出码：`0`（输出：`✅ just test 标记有效 (main @ d81b6030)，允许提交。`）
- 同树再次运行 `just test` 命中 warm flag：`✅ just test flag valid: main @ d81b6030 (tree: bc9d2425, policy: ast-incremental-v1); skipping tests.`

`just test` 真实终端输出：
```text
### 增量 Python 测试选择（AST 反向依赖 + 专项规则）

共 3 个测试文件，单次 pytest 批次执行：

| 测试文件 | 命中原因 |
|---|---|
| `tests/integration/test_gamma_consumer.py` | src/acme_core/prime_coeff.py（AST 间接依赖 3 跳） |
| `tests/unit/test_alpha_consumer.py` | src/acme_core/prime_coeff.py（AST 直接依赖） |
| `tests/unit/test_beta_consumer.py` | src/acme_core/prime_coeff.py（AST 间接依赖 2 跳） |
🔍 Running full lint checks...
✅ Lint passed. Proceeding to tests...
🔍 本地 AST 增量测试：单次 pytest 执行 3 个关联测试文件
bringing up nodes...
bringing up nodes...

...                                                                      [100%]
==================================== PASSES ====================================
=========================== short test summary info ============================
PASSED tests/integration/test_gamma_consumer.py::test_gamma_bridge_indirect
PASSED tests/unit/test_beta_consumer.py::test_beta_math_caller
PASSED tests/unit/test_alpha_consumer.py::test_alpha_coeff_direct
3 passed in 0.29s
✅ just test flag updated: main @ d81b60300e60cb75725eb7ae81a2f821efac5e88 (policy: ast-incremental-v1, mode: incremental)
✅ just lint --full flag updated: main @ d81b60300e60cb75725eb7ae81a2f821efac5e88
```

`just test-changed` 真实终端输出：
```text
### 增量 Python 测试选择（AST 反向依赖 + 专项规则）

共 3 个测试文件，单次 pytest 批次执行：

| 测试文件 | 命中原因 |
|---|---|
| `tests/integration/test_gamma_consumer.py` | src/acme_core/prime_coeff.py（AST 间接依赖 3 跳） |
| `tests/unit/test_alpha_consumer.py` | src/acme_core/prime_coeff.py（AST 直接依赖） |
| `tests/unit/test_beta_consumer.py` | src/acme_core/prime_coeff.py（AST 间接依赖 2 跳） |
🔍 变更相关测试：3 个文件（单次 pytest 批次）
bringing up nodes...
bringing up nodes...

...                                                                      [100%]
==================================== PASSES ====================================
=========================== short test summary info ============================
PASSED tests/integration/test_gamma_consumer.py::test_gamma_bridge_indirect
PASSED tests/unit/test_beta_consumer.py::test_beta_math_caller
PASSED tests/unit/test_alpha_consumer.py::test_alpha_coeff_direct
3 passed in 0.31s
```

## 3. 间接引用测试失败断言阻断放行（fresh_state_probe，独立新进程）

- 把底层 `compute_coeff()` 从 2 改成 3 后：`just test` 退出码 `1`（非零阻断），`just test-changed` 退出码 `1`（非零阻断）。
- 两个入口失败报告均包含三跳间接测试失败节点 `tests/integration/test_gamma_consumer.py::test_gamma_bridge_indirect`：`True`。
- 失败运行未改写之前有效提交标记：`True`。

`just test` 失败输出尾部：
```text
_consumer.py` | src/acme_core/prime_coeff.py（AST 间接依赖 2 跳） |
🔍 Running full lint checks...
✅ Lint passed. Proceeding to tests...
🔍 本地 AST 增量测试：单次 pytest 执行 3 个关联测试文件
bringing up nodes...
bringing up nodes...

FFF                                                                      [100%]
=================================== FAILURES ===================================
___________________________ test_alpha_coeff_direct ____________________________
[gw1] darwin -- Python 3.13.13 /Users/zata/code/zata_code_template/.kc-worktrees/kc/zatazhang/zata-codes-template/issue-150/.venv/bin/python

    def test_alpha_coeff_direct() -> None:
>       assert compute_coeff() == 2
E       assert 3 == 2
E        +  where 3 = compute_coeff()

tests/unit/test_alpha_consumer.py:5: AssertionError
____________________________ test_beta_math_caller _____________________________
[gw2] darwin -- Python 3.13.13 /Users/zata/code/zata_code_template/.kc-worktrees/kc/zatazhang/zata-codes-template/issue-150/.venv/bin/python

    def test_beta_math_caller() -> None:
>       assert compute_base(2) == 4
E       assert 6 == 4
E        +  where 6 = compute_base(2)

tests/unit/test_beta_consumer.py:5: AssertionError
__________________________ test_gamma_bridge_indirect __________________________
[gw0] darwin -- Python 3.13.13 /Users/zata/code/zata_code_template/.kc-worktrees/kc/zatazhang/zata-codes-template/issue-150/.venv/bin/python

    def test_gamma_bridge_indirect() -> None:
>       assert bridge_step(2) == 5
E       assert 7 == 5
E        +  where 7 = bridge_step(2)

tests/integration/test_gamma_consumer.py:5: AssertionError
=========================== short test summary info ============================
FAILED tests/unit/test_alpha_consumer.py::test_alpha_coeff_direct - assert 3 ...
FAILED tests/unit/test_beta_consumer.py::test_beta_math_caller - assert 6 == 4
FAILED tests/integration/test_gamma_consumer.py::test_gamma_bridge_indirect
3 failed in 0.31s
error: recipe `test` failed with exit code 1
```

`just test-changed` 失败输出尾部：
```text
_math_caller _____________________________
[gw2] darwin -- Python 3.13.13 /Users/zata/code/zata_code_template/.kc-worktrees/kc/zatazhang/zata-codes-template/issue-150/.venv/bin/python

    def test_beta_math_caller() -> None:
>       assert compute_base(2) == 4
E       assert 6 == 4
E        +  where 6 = compute_base(2)

tests/unit/test_beta_consumer.py:5: AssertionError
__________________________ test_gamma_bridge_indirect __________________________
[gw0] darwin -- Python 3.13.13 /Users/zata/code/zata_code_template/.kc-worktrees/kc/zatazhang/zata-codes-template/issue-150/.venv/bin/python

    def test_gamma_bridge_indirect() -> None:
>       assert bridge_step(2) == 5
E       assert 7 == 5
E        +  where 7 = bridge_step(2)

tests/integration/test_gamma_consumer.py:5: AssertionError
___________________________ test_alpha_coeff_direct ____________________________
[gw1] darwin -- Python 3.13.13 /Users/zata/code/zata_code_template/.kc-worktrees/kc/zatazhang/zata-codes-template/issue-150/.venv/bin/python

    def test_alpha_coeff_direct() -> None:
>       assert compute_coeff() == 2
E       assert 3 == 2
E        +  where 3 = compute_coeff()

tests/unit/test_alpha_consumer.py:5: AssertionError
=========================== short test summary info ============================
FAILED tests/unit/test_beta_consumer.py::test_beta_math_caller - assert 6 == 4
FAILED tests/integration/test_gamma_consumer.py::test_gamma_bridge_indirect
FAILED tests/unit/test_alpha_consumer.py::test_alpha_coeff_direct - assert 3 ...
3 failed in 0.30s
error: recipe `test-changed` failed with exit code 1
```

## 4. 仅改说明文档与仅改纯前端文件：明确跳过 Python 测试

### 只改 `docs/guide.md`

- `just test` 退出码 `0`，`just test-changed` 退出码 `0`；pytest 实际执行节点数 `0`（输出无 PASSED/FAILED 节点行与计数摘要）。
- `just test` 在 lint 通过后写入 mode=`skip` 标记：`True`；`just test-changed` 未写标记：`True`。

`just test` 输出：
```text
### 跳过 Python 测试（本次无需运行 Python 测试）

- docs/guide.md：文档/图片/非代码后缀改动
🔍 Running full lint checks...
✅ Lint passed. Proceeding to tests...
ℹ️  本次改动无需运行 Python 测试；lint 已通过，将写入带原因的提交标记。
✅ just test flag updated: main @ 78d436fcce83e7b2ecdb7fb9b4441edcd65a86ca (policy: ast-incremental-v1, mode: skip)
✅ just lint --full flag updated: main @ 78d436fcce83e7b2ecdb7fb9b4441edcd65a86ca
```

`just test-changed` 输出：
```text
### 跳过 Python 测试（本次无需运行 Python 测试）

- docs/guide.md：文档/图片/非代码后缀改动
ℹ️  本次改动无需运行 Python 测试（just test-changed 不写提交标记）。
```

### 只改 `frontend-admin/src/App.tsx`

- `just test` 退出码 `0`，`just test-changed` 退出码 `0`；pytest 实际执行节点数 `0`（输出无 PASSED/FAILED 节点行与计数摘要）。
- `just test` 在 lint 通过后写入 mode=`skip` 标记：`True`；`just test-changed` 未写标记：`True`。

`just test` 输出：
```text
### 跳过 Python 测试（本次无需运行 Python 测试）

- frontend-admin/src/App.tsx：纯前端改动，由前端构建/测试与浏览器专项覆盖
🔍 Running full lint checks...
✅ Lint passed. Proceeding to tests...
ℹ️  本次改动无需运行 Python 测试；lint 已通过，将写入带原因的提交标记。
✅ just test flag updated: main @ 077f33efd4cbbb3a232a36e7bc73d735bf07c7c2 (policy: ast-incremental-v1, mode: skip)
✅ just lint --full flag updated: main @ 077f33efd4cbbb3a232a36e7bc73d735bf07c7c2
```

`just test-changed` 输出：
```text
### 跳过 Python 测试（本次无需运行 Python 测试）

- frontend-admin/src/App.tsx：纯前端改动，由前端构建/测试与浏览器专项覆盖
ℹ️  本次改动无需运行 Python 测试（just test-changed 不写提交标记）。
```
