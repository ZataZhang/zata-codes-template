"""验证合并命令的权限、检查结果和提交绑定。"""

import json
import sys
from unittest.mock import Mock

import pytest


@pytest.fixture
def pr_merge():
    """按需加载仓库内的共享合并脚本。"""
    from scripts.shared.github import pr_merge

    return pr_merge


@pytest.fixture
def snapshot(pr_merge):
    """模拟 GitHub 返回的可合并 PR。"""
    return {
        "state": "OPEN",
        "isDraft": False,
        "baseRefName": "main",
        "mergeable": "MERGEABLE",
        "reviewDecision": "",
        "headRefOid": "abc",
        "statusCheckRollup": [
            dict(workflowName="CI", name=name, status="COMPLETED", conclusion="SUCCESS")
            for name in [*sorted(pr_merge._REQUIRED), "Nightly head_sha precheck", "Alembic heads"]
        ],
    }


@pytest.fixture
def github(monkeypatch, pr_merge):
    """拦截所有 GitHub 调用，避免测试意外合并真实 PR。"""
    command = Mock()
    monkeypatch.setattr(pr_merge, "_gh", command)
    monkeypatch.setattr(sys, "argv", ["pr-merge", "215"])
    return command


ADMIN = '{"nameWithOwner":"org/repo","viewerPermission":"ADMIN"}'


def test_wait_then_merge(pr_merge, github, snapshot, monkeypatch):
    """管理员默认也等待，合并时校验最初的 SHA。"""
    passed = json.dumps(snapshot)
    snapshot["statusCheckRollup"][0].update(status="QUEUED", conclusion="")
    github.side_effect = [ADMIN, json.dumps(snapshot), passed, "0", ""]
    monkeypatch.setattr(pr_merge.time, "sleep", Mock())
    pr_merge.main()
    assert github.call_count == 5
    github.assert_called_with(
        "pr", "merge", "215", "--repo", "org/repo", "--squash", "--match-head-commit", "abc"
    )


@pytest.mark.parametrize("role", ["WRITE", "MAINTAIN", "READ"])
def test_reject_override(pr_merge, github, role):
    """普通写权限和维护权限都不能提前合并。"""
    sys.argv.append("--no-wait")
    github.return_value = ADMIN.replace("ADMIN", role)
    with pytest.raises(SystemExit, match="admin permission"):
        pr_merge.main()
    assert github.call_count == 1


@pytest.mark.parametrize("preview", [True, False])
def test_admin_pending(pr_merge, github, snapshot, preview):
    """管理员可预览或明确提前合并。"""
    sys.argv.append("--no-wait")
    if preview:
        sys.argv.append("--dry-run")
    snapshot["statusCheckRollup"][0].update(status="IN_PROGRESS", conclusion="")
    github.side_effect = [ADMIN, json.dumps(snapshot), "0", ""]
    pr_merge.main()
    assert github.call_count == (3 if preview else 4)
    if not preview:
        assert github.call_args.args[:2] == ("pr", "merge")


@pytest.mark.parametrize("result", ["FAILURE", "SKIPPED", "CANCELLED", "MISSING", "DUPLICATE"])
def test_block_invalid_ci(pr_merge, github, snapshot, result):
    """即使管理员显式提前合并也必须拒绝异常结果。"""
    sys.argv.append("--no-wait")
    checks = snapshot["statusCheckRollup"]
    if result == "MISSING":
        checks[0]["workflowName"] = "Other"
    elif result == "DUPLICATE":
        checks.append(checks[0])
    else:
        checks[0]["conclusion"] = result
    github.side_effect = [ADMIN, json.dumps(snapshot)]
    with pytest.raises(SystemExit, match="CI"):
        pr_merge.main()
    assert github.call_count == 2


def test_changed_head(pr_merge, github, snapshot, monkeypatch):
    """等待期间新推送的提交不能沿用之前的合并决定。"""
    passed = json.dumps(snapshot)
    snapshot["statusCheckRollup"][0].update(status="PENDING", conclusion="")
    snapshot["headRefOid"] = "previous"
    github.side_effect = [ADMIN, json.dumps(snapshot), passed]
    monkeypatch.setattr(pr_merge.time, "sleep", Mock())
    with pytest.raises(SystemExit, match="head changed"):
        pr_merge.main()
    assert github.call_count == 3


def test_reject_outdated_branch(pr_merge, github, snapshot):
    """即使检查全绿也要重新确认目标分支。"""
    github.side_effect = [ADMIN, json.dumps(snapshot), "1"]
    with pytest.raises(SystemExit, match="latest main"):
        pr_merge.main()
    github.assert_called_with("api", "repos/org/repo/compare/main...abc", "--jq", ".behind_by")


def test_no_wait_cannot_skip_migrations(pr_merge, github, snapshot):
    """管理员提前合并也必须等迁移检查通过。"""
    sys.argv.extend(["--no-wait", "--dry-run"])
    snapshot["statusCheckRollup"][-1].update(status="QUEUED", conclusion="")
    github.side_effect = [ADMIN, json.dumps(snapshot)]
    with pytest.raises(SystemExit, match="pending"):
        pr_merge.main()
