"""验证 zview 顶栏远程仓库链接的来源与安全边界。"""

import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "shared" / "view"))
import repository_link  # noqa: E402
import workspace  # noqa: E402


def _git(repository_root: Path, *arguments: str) -> None:
    subprocess.run(["git", *arguments], cwd=repository_root, check=True, capture_output=True)


@pytest.mark.parametrize(
    ("remote_url", "expected_web_url"),
    [
        ("https://github.com/example/project.git", "https://github.com/example/project"),
        ("git@github.com:example/project.git", "https://github.com/example/project"),
        (
            "ssh://git@gitlab.example.com/team/project.git",
            "https://gitlab.example.com/team/project",
        ),
        ("https://user:secret@example.com/team/project.git", ""),
        ("file:///tmp/project.git", ""),
        ("ssh://git@example.com:2222/team/project.git", ""),
        ("https://[broken/team/project.git", ""),
    ],
)
def test_default_remote_link_uses_only_web_addresses(
    tmp_path: Path,
    remote_url: str,
    expected_web_url: str,
) -> None:
    """真实 Git 配置中的远程地址转为可安全打开的网页 URL。"""
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "remote", "add", "origin", remote_url)

    assert repository_link.read_default_remote_web_url(tmp_path) == expected_web_url


def test_single_non_origin_remote_and_ambiguous_remotes(tmp_path: Path) -> None:
    """仅有一个非 origin 远程时可打开；多个候选时不猜测。"""
    _git(tmp_path, "init", "-q")
    assert repository_link.read_default_remote_web_url(tmp_path) == ""
    _git(tmp_path, "remote", "add", "upstream", "https://example.com/team/project.git")
    assert (
        repository_link.read_default_remote_web_url(tmp_path) == "https://example.com/team/project"
    )
    _git(tmp_path, "remote", "add", "backup", "https://example.com/team/backup.git")
    assert repository_link.read_default_remote_web_url(tmp_path) == ""
    assert (
        workspace.build_info_payload(tmp_path, git_available=False).payload["remote_web_url"] == ""
    )
