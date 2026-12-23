# Issue 150 独立验证 RED

范围为 827d11bfb3ab733101d392797e29c19d24154577 至 28cd102183e1d0714be98afd568686697a2147b7 的双端 diff。以下探针仅使用隔离副本和真实入口。

## BLOCKER · rv-1 / rv-2 静态导入漏测

在副本中以 src/v150/leaf.py 定义 VALUE = 1。基线包含 tests/test_v150_positive.py（from v150.leaf import VALUE，断言 VALUE > 0）和 tests/test_v150_exact.py（from src.v150.leaf import VALUE，断言 VALUE == 1）。仅改 VALUE 为 2。just test-changed 退出 0。直接 uv run pytest tests/test_v150_*py -q 退出 1。把该单文件改动作为 HEAD，CI_EVENT_NAME=pull_request 的 ci-plan 也只选择 positive。test_tiers.py 第 170–171 行去掉 src 前缀，导入边没有等价转换。

```text
### 增量 Python 测试选择（AST 反向依赖 + 专项规则）

共 1 个测试文件，单次 pytest 批次执行：

| 测试文件 | 命中原因 |
|---|---|
| `tests/test_v150_positive.py` | src/v150/leaf.py（AST 直接依赖） |
🔍 变更相关测试：1 个文件（单次 pytest 批次）
bringing up nodes...
bringing up nodes...

.                                                                        [100%]
1 passed in 1.37s
### 增量 Python 测试选择（AST 反向依赖 + 专项规则）

共 1 个测试文件，单次 pytest 批次执行：

| 测试文件 | 命中原因 |
|---|---|
| `tests/test_v150_positive.py` | src/v150/leaf.py（AST 直接依赖） |

>   def test_exact(): assert VALUE == 1
                      ^^^^^^^^^^^^^^^^^
E   assert 2 == 1

tests/test_v150_exact.py:2: AssertionError
=========================== short test summary info ============================
FAILED tests/test_v150_exact.py::test_exact - assert 2 == 1
1 failed, 1 passed in 2.66s
```

## BLOCKER · TEST-002 误选

对原提交仅在 src/backend/infrastructure/persistence/types.py 末尾加注释。local-plan 与以原提交为 PUSH_BEFORE_SHA 的 push ci-plan 输出完全相同的 44 个文件。以下守卫导入的是标准库 types.ModuleType，已核查解释器 types.__file__。第 282–293 行对唯一文件名做别名映射，错误建立直接依赖。

| `tests/guards/shared/test_check_max_file_lines.py` | src/backend/infrastructure/persistence/types.py（AST 直接依赖） |

## 入口与负控

逐个运行 uv run --no-sync python 加证据目录 scripts 下三个 rv 脚本，均退出 0。加 --negative-only 各退出 1。关键输出如下。

```text
GREEN incremental executed by just test: ['tests/integration/test_gamma_consumer.py', 'tests/unit/test_alpha_consumer.py', 'tests/unit/test_beta_consumer.py']
GREEN incremental executed by just test-changed: ['tests/integration/test_gamma_consumer.py', 'tests/unit/test_alpha_consumer.py', 'tests/unit/test_beta_consumer.py']
GREEN failure probe exits: test=1, changed=1
GREEN exempt doc/frontend skip verified: ['docs', 'frontend']
AssertionError: rv-1 local incremental contract violated: legacy just test-changed exit=0 executed files=['tests/guards/test_legacy_core_guard.py'] (expected exactly ['tests/integration/test_gamma_consumer.py', 'tests/unit/test_alpha_consumer.py', 'tests/unit/test_beta_consumer.py'] with zero core-list companion); legacy ran unrelated core-list file=True, missed all 3 direct/indirect consumer tests=True
LOCAL PR ci-plan mode=incremental files=['tests/integration/test_gamma_consumer.py', 'tests/unit/test_alpha_consumer.py', 'tests/unit/test_beta_consumer.py']
LOCAL main push multi-commit ci-plan mode=incremental files=['tests/integration/test_gamma_consumer.py', 'tests/unit/test_alpha_consumer.py', 'tests/unit/test_beta_consumer.py']
LOCAL Nightly head_sha HTTP check: same_sha should_run=false, new_sha should_run=true
LOCAL Nightly conservative fallbacks: no_history=true, api_500=true
AssertionError: remote incremental contract violated: mode=full test_paths=['tests/'] (expected mode=incremental and ['tests/integration/test_gamma_consumer.py', 'tests/unit/test_alpha_consumer.py', 'tests/unit/test_beta_consumer.py'])
nightly skip oracle failed on unchanged main HEAD: should_run=True (上次成功 Nightly head_sha=different-stale-sha 与当前 local-unchanged-head-sha 不同，执行全量)
GREEN tests/conftest.py with pre-existing flag: just test exit=2, test-changed exit=2, flag_exists=True
GREEN pytest.ini from no-flag state: just test exit=2, test-changed exit=2, flag_exists=False
GREEN mixed source + global conftest change: just test exit=2, test-changed exit=2, flag_exists=False
NEGATIVE_CONTROL_RED_CONFIRMED: legacy unknown-impact behavior mismatch: just test exit_code=0 (expected 2); just test-changed exit_code=0 (expected 2); pytest ran and reported passed cases during unknown local check
AssertionError: legacy unknown-impact behavior mismatch: just test exit_code=0 (expected 2); just test-changed exit_code=0 (expected 2); pytest ran and reported passed cases during unknown local check
```

## 未验证范围与演示

[PR 151 运行](https://github.com/ZataZhang/zata-codes-template/actions/runs/51115862159) 的两库均跳过增量、全量和成本棘轮均成功。该 PR 包含全局配置。缺少可映射 PR 合入 main、真实 Nightly 两种 SHA 和相应预算结果。已核对 rv-1-local.md、rv-2-ci.md、rv-3-unknown-fallback.md。ffprobe 与 ffmpeg 场景提取查看 29.8 秒 MP4 的五页，前三页有三测试通过、文档/前端跳过、退出 1/2 的摘录，未展示完整第二入口和标记比对。后两页注明 mock，未展示 §9.1 真实双库摘要。
