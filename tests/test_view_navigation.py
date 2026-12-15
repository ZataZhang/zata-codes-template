"""查看器目录导航的工作树和普通文件夹边界。"""

import sys
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "shared" / "view"))
import workspace_read  # noqa: E402
import worktrees  # noqa: E402


def test_navigation_stops_at_current_worktree(tmp_path, monkeypatch):
    """工作树标记可为文件，目标路径和重定位前缀均从当前工作树推导。"""
    root = tmp_path.resolve()
    (root / ".git").write_text("gitdir: ../worktrees/feature", encoding="utf-8")
    folder = root / "src" / "模板"
    folder.mkdir(parents=True)
    launch = Mock(return_value=workspace_read.WorkspacePayload(status_code=200, payload={}))
    monkeypatch.setattr(worktrees, "_launch_directory", launch)
    assert worktrees.navigation_directories(folder, True) == [folder, folder.parent, root]
    for invalid in (0, -1, True, 3, "1", "../", None):
        assert worktrees.open_ancestor_payload(folder, True, invalid).status_code == 400
    assert worktrees.open_ancestor_payload(root, True, 1).status_code == 400
    launch.assert_not_called()
    result = worktrees.open_ancestor_payload(folder, True, 2)
    assert result.payload["prefix"] == "src/模板"
    launch.assert_called_once_with(root, "files", no_fetch=True)


def test_navigation_plain_folder_and_missing_root(tmp_path):
    """普通目录只能逐级上移，已失效的路径不可继续放宽范围。"""
    folder = tmp_path.resolve() / "nested"
    folder.mkdir()
    assert worktrees.navigation_directories(folder, False) == [folder, folder.parent]
    assert worktrees.open_ancestor_payload(folder, False, 2).status_code == 400
    folder.rmdir()
    assert worktrees.navigation_directories(folder, False) == [folder]
