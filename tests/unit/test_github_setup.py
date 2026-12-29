"""验证协作标签初始化与独立克隆的推送保护。"""

import json
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest


@pytest.mark.parametrize("apply", [False, True])
def test_missing_labels_only(monkeypatch, apply):
    """跨页识别已有标签，只有明确请求时才补缺。"""
    from scripts.shared.github import labels

    missing = "priority/P2"
    pages = [[{"name": name.upper()}] for name in labels.LABELS if name != missing]
    fetch = Mock(side_effect=["org/repo\n", json.dumps(pages)])
    create = Mock()
    monkeypatch.setattr(subprocess, "check_output", fetch)
    monkeypatch.setattr(subprocess, "run", create)
    monkeypatch.setattr(sys, "argv", ["github-labels"] + (["--apply"] if apply else []))
    labels.main()
    assert create.call_count == int(apply)
    if apply:
        assert f"name={missing}" in create.call_args.args[0]
        assert "repos/org/repo/labels" in create.call_args.args[0]


def test_install_guard(tmp_path, monkeypatch):
    """安装两次，检查混合推送、同名标签和自定义钩子保护。"""
    root = Path(__file__).resolve().parents[2]
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"):
        monkeypatch.delenv(key, raising=False)
    subprocess.run(["git", "init", "-q"], check=True)
    shutil.copy(root / "justfile.shared", "justfile")
    Path("hooks/shared").mkdir(parents=True)
    shutil.copy(root / "hooks/shared/pre-push", "hooks/shared/pre-push")
    install = ["just", "install-push-guard"]
    for _ in range(2):
        subprocess.run(install, check=True)
    hook = Path(".git/hooks/pre-push")
    allowed = b"HEAD abc refs/heads/topic def\nHEAD abc refs/tags/main def\n"
    subprocess.run([hook], input=allowed, check=True)
    for source in (b"HEAD abc", b"(delete) 000"):
        assert (
            subprocess.run([hook], input=allowed + source + b" refs/heads/main def\n").returncode
            == 1
        )
    hook.write_text("custom", encoding="utf-8")
    assert subprocess.run(install).returncode != 0
    assert hook.read_text(encoding="utf-8") == "custom"


@pytest.mark.parametrize(
    "scenario", ["preview", "apply", "unchanged", "denied", "mismatch", "retry"]
)
def test_repository_defaults(monkeypatch, scenario):
    """验证只读预览、最小写入、回读失败及中断后重试。"""
    from scripts.shared.github import repository_setup

    repository = "org/repo"
    endpoint = f"repos/{repository}"
    permissions = f"{endpoint}/actions/permissions"
    configured = scenario in {"unchanged", "retry"}
    settings = {
        **repository_setup.DEFAULTS,
        "full_name": repository,
        "permissions": {"admin": scenario != "denied"},
        "archived": False,
        "has_discussions": configured,
        "has_wiki": not configured,
        "has_projects": configured,
        "allow_auto_merge": True,
    }
    actions = {"enabled": scenario == "unchanged", "allowed_actions": "selected"}
    responses = {endpoint: settings, permissions: actions}
    writes = []

    def read(command, **kwargs):
        if command[1] == "repo":
            return repository
        if command[-1].endswith("labels?per_page=100"):
            return "[[]]"
        return json.dumps(responses[command[-1]])

    def write(command, **kwargs):
        if "POST" in command:
            return
        target = command[5]
        changes = json.loads(kwargs["input"])
        writes.append((command[4], target, changes))
        if scenario != "mismatch":
            responses[target].update(changes)

    monkeypatch.setattr(subprocess, "check_output", read)
    writer = Mock(side_effect=write)
    monkeypatch.setattr(subprocess, "run", writer)
    monkeypatch.setattr(
        sys, "argv", ["github-init"] + ([] if scenario == "preview" else ["--apply"])
    )
    if scenario in {"denied", "mismatch"}:
        with pytest.raises(ValueError, match="administrator|did not confirm"):
            repository_setup.main()
        assert writer.call_count == int(scenario == "mismatch")
        return
    repository_setup.main()
    expected = []
    if scenario == "apply":
        expected.append(
            ("PATCH", endpoint, {"has_discussions": True, "has_projects": True, "has_wiki": False})
        )
    if scenario in {"apply", "retry"}:
        expected.append(("PUT", permissions, {"enabled": True}))
    assert writes == expected
    assert writer.call_count == (0 if scenario == "preview" else len(expected) + 8)
