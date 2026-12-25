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
