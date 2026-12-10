"""验证 scripts/shared/worktree/create.sh 的 seed_worktree_testmondata 缓存预热行为。"""

from __future__ import annotations

import os
import sqlite3
import subprocess
from pathlib import Path

_CREATE_SCRIPT_PATH = (
    Path(__file__).resolve().parents[2] / "scripts" / "shared" / "worktree" / "create.sh"
)


def _run_seed_testmondata(
    source_root_path: Path,
    target_root_path: Path,
    extra_env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """在子 shell 中 source create.sh 并调用 seed_worktree_testmondata。"""
    return subprocess.run(
        [
            "/bin/bash",
            "-c",
            'source "$1" && seed_worktree_testmondata "$2" "$3"',
            "test-seed",
            str(_CREATE_SCRIPT_PATH),
            str(source_root_path),
            str(target_root_path),
        ],
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, **(extra_env or {})},
    )


def test_seed_copies_wal_mode_testmondata_consistently(tmp_path: Path) -> None:
    """源库处于 WAL 模式且存在未 checkpoint 事务时，目标库仍能拿到完整快照。"""
    source_root_path = tmp_path / "main-repo"
    target_root_path = tmp_path / "worktree-repo"
    source_root_path.mkdir()
    target_root_path.mkdir()

    source_db_path = source_root_path / ".testmondata"
    conn = sqlite3.connect(source_db_path)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("CREATE TABLE file_fp (filename TEXT)")
    conn.execute("INSERT INTO file_fp (filename) VALUES ('src/app.py')")
    conn.commit()
    # 故意保持连接打开、不主动 checkpoint，验证 WAL 页能一起被 backup 带走。
    try:
        result = _run_seed_testmondata(source_root_path, target_root_path)
    finally:
        conn.close()

    assert result.returncode == 0
    target_db_path = target_root_path / ".testmondata"
    assert target_db_path.is_file()
    with sqlite3.connect(target_db_path) as target_conn:
        rows = target_conn.execute("SELECT filename FROM file_fp").fetchall()
    assert rows == [("src/app.py",)]


def test_seed_does_not_overwrite_existing_target_testmondata(tmp_path: Path) -> None:
    """目标 worktree 已有 .testmondata 时保持原样，不覆盖。"""
    source_root_path = tmp_path / "main-repo"
    target_root_path = tmp_path / "worktree-repo"
    source_root_path.mkdir()
    target_root_path.mkdir()

    with sqlite3.connect(source_root_path / ".testmondata") as src_conn:
        src_conn.execute("CREATE TABLE marker (name TEXT)")
        src_conn.execute("INSERT INTO marker VALUES ('from-main')")

    (target_root_path / ".testmondata").write_bytes(b"existing-cache")

    result = _run_seed_testmondata(source_root_path, target_root_path)
    assert result.returncode == 0
    assert (target_root_path / ".testmondata").read_bytes() == b"existing-cache"


def test_seed_is_noop_when_source_missing_or_skipped(tmp_path: Path) -> None:
    """源库无 .testmondata 或设置跳过环境变量时静默成功。"""
    source_root_path = tmp_path / "main-repo"
    target_root_path = tmp_path / "worktree-repo"
    source_root_path.mkdir()
    target_root_path.mkdir()

    missing_result = _run_seed_testmondata(source_root_path, target_root_path)
    assert missing_result.returncode == 0
    assert not (target_root_path / ".testmondata").exists()

    with sqlite3.connect(source_root_path / ".testmondata") as src_conn:
        src_conn.execute("CREATE TABLE t (x INT)")

    skipped_result = _run_seed_testmondata(
        source_root_path,
        target_root_path,
        extra_env={"WORKTREE_SKIP_TESTMON_SEED": "true"},
    )
    assert skipped_result.returncode == 0
    assert not (target_root_path / ".testmondata").exists()


def test_seed_corrupted_source_warns_without_failing_or_leaving_temp(tmp_path: Path) -> None:
    """源库文件损坏时仅打印警告且不遗留临时文件，不阻断 worktree 创建。"""
    source_root_path = tmp_path / "main-repo"
    target_root_path = tmp_path / "worktree-repo"
    source_root_path.mkdir()
    target_root_path.mkdir()

    (source_root_path / ".testmondata").write_bytes(b"not-a-sqlite-db")

    result = _run_seed_testmondata(source_root_path, target_root_path)
    assert result.returncode == 0
    assert "⚠️" in result.stdout
    assert list(target_root_path.iterdir()) == []
