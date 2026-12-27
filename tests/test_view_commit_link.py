"""验证 zview 的提交直达入口和 Git 对象边界。"""

import subprocess
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "shared" / "view"))
import history  # noqa: E402
import launch  # noqa: E402


def test_commit_link_expands_hash(monkeypatch, capsys):
    """命令打印的完整哈希和短链接指向同一个提交。"""
    full_hash = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    prefix = full_hash[:10].upper()
    monkeypatch.setattr(launch.instance, "read_instance_record", lambda root: None)

    def capture_url(repository_root, launch_request, *, remembered_port):
        assert repository_root == ROOT
        print(launch._build_viewer_url(port=8791, launch_request=launch_request))
        return 0

    monkeypatch.setattr(launch, "_start_new_instance", capture_url)
    assert launch.main(["--no-fetch", "--commit", prefix]) == 0
    assert parse_qs(urlsplit(capsys.readouterr().out.strip()).query) == {
        "view": ["diff"],
        "commit": [full_hash],
    }
    assert history.build_git_commit_payload(ROOT, prefix).payload["hash"] == full_hash


@pytest.mark.parametrize("invalid_hash", ["", "abc", "HEAD", "--all", "deadbeef~1", "0" * 40])
def test_invalid_commit_link(invalid_hash):
    """错误输入不得回退为工作区或被 Git 解释为选项。"""
    assert launch.main(["--no-fetch", f"--commit={invalid_hash}"]) == 1
    assert history.build_git_commit_payload(ROOT, invalid_hash).status_code == 404
