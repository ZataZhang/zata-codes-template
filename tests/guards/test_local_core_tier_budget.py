"""守护纯增量测试与全量成本棘轮配置的守卫测试（guard test）。

本文件位于 ``tests/guards/``，守护项目自有入口配置：根 ``justfile``、``justfile.shared``、
``tests/conftest.py`` 与 ``.github/workflows/ci.yml`` 的分工接线，以及 ``test-budget.json``
的全量墙钟上限自洽性（成本棘轮本身判据由 ``tests/guards/shared/test_check_test_budget.py`` 守护）。

失败意味着有人把固定核心名单重新接回本地/PR/main 默认入口、删掉了按需 Nightly 的 head_sha
去重、把全量成本棘轮的条件或 ``--enforce-seconds`` 弄丢、或让预算上限变成自相矛盾的值——
正确做法是修配置，而不是修改本文件让守卫通过；仅当分层约定本身变更时才同步修改本文件与
``docs/ai-standards/testing.md`` 并更新 ``tests/guards/README.md``。
"""

from __future__ import annotations

import json
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
JUSTFILE_PATH = REPO_ROOT / "justfile"
JUSTFILE_SHARED_PATH = REPO_ROOT / "justfile.shared"
CI_WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "ci.yml"
BUDGET_PATH = REPO_ROOT / "test-budget.json"
CONFTEST_PATH = REPO_ROOT / "tests" / "conftest.py"
SELECTOR_PATH = REPO_ROOT / "scripts" / "shared" / "testing" / "test_tiers.py"


def _ci_workflow() -> dict:
    """解析 CI workflow YAML 结构。"""
    return yaml.safe_load(CI_WORKFLOW_PATH.read_text(encoding="utf-8"))


def _step_with_name(steps: list[dict], name_prefix: str) -> dict:
    """按名称前缀找唯一步骤定义。"""
    matched = [step for step in steps if str(step.get("name", "")).startswith(name_prefix)]
    assert len(matched) == 1, f"步骤 {name_prefix} 应恰好出现一次，实际 {len(matched)} 次"
    return matched[0]


def test_default_entries_do_not_wire_core_list_or_fallback() -> None:
    """默认 justfile 与 CI 接线不带 --core-tier / fallback-core，共享脚本无词根回退。"""
    justfile_text = JUSTFILE_PATH.read_text(encoding="utf-8")
    shared_text = JUSTFILE_SHARED_PATH.read_text(encoding="utf-8")
    ci_text = CI_WORKFLOW_PATH.read_text(encoding="utf-8")

    flags_line = next(
        line
        for line in justfile_text.splitlines()
        if line.startswith("export JUST_LOCAL_TEST_FLAGS")
    )
    assert "--core-tier" not in flags_line
    assert "fallback-core" not in shared_text
    assert "fallback-core" not in ci_text
    assert "--core-tier" not in ci_text

    selector_text = SELECTOR_PATH.read_text(encoding="utf-8")
    assert "core_set.txt" not in selector_text.split('"""', 2)[2]


def test_local_recipes_use_shared_ast_plan_and_explicit_files() -> None:
    """just test 与 test-changed 共用 local-plan，禁止空列表落入 pytest 全目录。"""
    shared_text = JUSTFILE_SHARED_PATH.read_text(encoding="utf-8")
    test_changed_block = shared_text.split("test-changed:", 1)[1].split("\n# ", 1)[0]
    assert "local-plan" in test_changed_block
    assert "--files-file" in test_changed_block
    assert '"${selected_tests[@]}"' in test_changed_block
    assert "exit 2" in test_changed_block

    test_block = shared_text.split('test type="local"', 1)[1]
    assert "local-plan" in test_block
    assert '"$plan_tmp_dir/files.txt"' in test_block
    assert '"${selected_tests[@]}"' in test_block
    assert "JUST_LOCAL_TEST_TARGET" not in test_block
    assert "test-core-refresh" not in shared_text
    assert "test-tier-report" not in shared_text
    assert 'plan_mode="full"' in test_block
    assert 'plan_mode="real"' in test_block


def test_conftest_compat_flag_does_not_merge_core_set_file() -> None:
    """conftest 保留收集前过滤兼容开关，但不再加载 core_set.txt 名单。"""
    conftest_text = CONFTEST_PATH.read_text(encoding="utf-8")
    assert "pytest_ignore_collect" in conftest_text
    assert "_ast_incremental_plan()" in conftest_text
    assert "build_local_plan" in conftest_text
    assert "_load_core_tier_paths" not in conftest_text
    assert "_CORE_TIER_LIST_PATH" not in conftest_text


def test_ci_incremental_and_full_steps_and_single_budget_ratchet() -> None:
    """PR/main 增量单次 pytest 指定文件；全量步骤产 junit 且只有一个强制成本棘轮步骤。"""
    workflow = _ci_workflow()
    steps = workflow["jobs"]["validate-template"]["steps"]
    run_commands = [str(step["run"]) for step in steps if "run" in step]

    incremental_step = _step_with_name(steps, "Run incremental test suite")
    assert incremental_step["if"] == "steps.test_tier.outputs.mode == 'incremental'"
    incremental_run = incremental_step["run"]
    assert incremental_run.count("uv run pytest") == 1
    assert '"${selected_tests[@]}"' in incremental_run
    assert "pytest tests/ " not in incremental_run
    assert "--core-tier" not in incremental_run

    full_step = _step_with_name(steps, "Run full test suite")
    assert full_step["if"] == "steps.test_tier.outputs.mode == 'full'"
    full_run = full_step["run"]
    assert 'pytest tests/ -v -m "not slow and not real_api and not redis"' in full_run
    assert "--junit-xml=.test-budget-junit.xml" in full_run
    assert full_run.count("pytest ") == 1

    choose_step = _step_with_name(steps, "Choose test tier")
    assert "test_tiers.py ci-plan" in choose_step["run"]
    assert choose_step["env"]["CI_EVENT_NAME"] == "${{ github.event_name }}"

    assert '--junit-xml="$RUNNER_TEMP/ci-incremental.xml"' in incremental_run
    restore = _step_with_name(steps, "Restore main test count")
    assert "incremental" in restore["if"] and "full" in restore["if"]
    assert "matrix.database" in restore["with"]["restore-keys"]
    report = _step_with_name(steps, "Report incremental test results")
    assert "steps.test_tier.outputs.mode == 'incremental'" in report["if"]
    assert "!cancelled()" in report["if"]
    assert report["continue-on-error"] is True
    assert report["env"]["TEST_COUNT_CACHE"] == restore["with"]["path"]
    assert "ci-incremental.xml" in report["run"]
    assert "--incremental-plan" in report["run"] and "--enforce-seconds" not in report["run"]
    assert steps.index(restore) < steps.index(incremental_step) < steps.index(report)
    assert "mode == 'full'" in _step_with_name(steps, "Save main test count")["if"]

    budget_steps = [
        step
        for step in steps
        if "scripts/shared/testing/check_test_budget.py" in str(step.get("run", ""))
        and step != report
    ]
    assert len(budget_steps) == 1, f"全量成本棘轮步骤必须恰好一个，实际 {len(budget_steps)} 个"
    assert "--enforce-seconds" in budget_steps[0]["run"]
    assert budget_steps[0]["if"] == "steps.test_tier.outputs.mode == 'full'"
    assert any("pytest tests/ -v" in command for command in run_commands)


def test_ci_database_matrix_starts_only_the_selected_service() -> None:
    """两个矩阵任务各自启动一个服务，迁移和两档测试使用同一个连接。"""
    job = _ci_workflow()["jobs"]["validate-template"]
    entries = job["strategy"]["matrix"]["include"]
    assert len(entries) == 2
    urls = {entry["database"]: entry["database_url"] for entry in entries}
    assert set(urls) == {"PostgreSQL", "MySQL"}
    assert set(job["services"]) == {"postgres", "mysql"}
    for database, service, dialect in (
        ("PostgreSQL", "postgres", "postgresql+psycopg2"),
        ("MySQL", "mysql", "mysql+pymysql"),
    ):
        assert urls[database].startswith(f"{dialect}://")
        image = job["services"][service]["image"]
        assert image.startswith("${{ matrix.database == '" + database + "' && '" + service + ":")
        assert image.endswith("' || '' }}")
    for step_name in (
        "Apply database migrations",
        "Run incremental test suite",
        "Run full test suite",
    ):
        assert (
            _step_with_name(job["steps"], step_name)["env"]["DATABASE_URL"]
            == "${{ matrix.database_url }}"
        )


def test_nightly_schedule_dispatch_precheck_and_failure_report_contract() -> None:
    """Nightly cron/手动全量入口、head_sha 去重门禁与失败告警完整接线。"""
    workflow = _ci_workflow()
    triggers = workflow.get("on", workflow.get(True))
    assert "pull_request" in triggers
    assert "main" in triggers["push"]["branches"]
    cron_entries = [entry["cron"] for entry in triggers["schedule"]]
    assert cron_entries == ["0 19 * * *"]
    assert triggers["workflow_dispatch"]["inputs"]["run_full_suite"]["type"] == "boolean"
    concurrency_group = str(workflow["concurrency"]["group"])
    assert "github.event_name" in concurrency_group

    jobs = workflow["jobs"]
    precheck = jobs["nightly-precheck"]
    precheck_commands = [step["run"] for step in precheck["steps"] if "run" in step]
    assert any("test_tiers.py nightly-check" in command for command in precheck_commands)
    assert "--workflow-file ci.yml" in precheck_commands[-1]
    assert precheck["permissions"]["actions"] == "read"
    assert precheck["outputs"]["should_run"] == "${{ steps.nightly.outputs.should_run }}"

    for job_name in ("frontend-build", "validate-template", "e2e"):
        job_definition = jobs[job_name]
        assert "nightly-precheck" in job_definition["needs"]
        assert "needs.nightly-precheck.outputs.should_run" in job_definition["if"]

    report_job = jobs["report-main-failure"]
    assert "nightly-precheck" in report_job["needs"]
    assert report_job["permissions"]["issues"] == "write"
    report_condition = report_job["if"]
    assert "always()" in report_condition
    assert "failure()" in report_condition
    for event_name in ("push", "schedule", "workflow_dispatch"):
        assert event_name in report_condition
    assert "pull_request" not in report_condition


def test_full_tier_budget_ceilings_are_coherent() -> None:
    """test-budget.json 的墙钟上限必须可用且不低于基线。"""
    assert BUDGET_PATH.is_file(), "test-budget.json 缺失：全量档成本上限没了依据。"
    budget_payload = json.loads(BUDGET_PATH.read_text(encoding="utf-8"))
    ceilings = budget_payload.get("ceilings", {})
    baseline = budget_payload.get("baseline", {})
    assert set(ceilings) == {"seconds"}
    ceiling_seconds = float(ceilings["seconds"])
    assert ceiling_seconds >= 60, "耗时上限过低，会把 CI 永久锁红。"
    assert ceiling_seconds >= float(baseline["seconds"]), "耗时上限不得低于基线。"
