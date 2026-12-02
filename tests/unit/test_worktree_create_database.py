"""验证 scripts/shared/worktree/create.sh 按 DATABASE_URL 决定是否建库与迁移。"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

_CREATE_SCRIPT_PATH = (
    Path(__file__).resolve().parents[2] / "scripts" / "shared" / "worktree" / "create.sh"
)


def _init_repo_with_alembic(repo_path: Path) -> Path:
    """初始化含 alembic.ini 的本地 Git 仓库。"""
    subprocess.run(["git", "init", str(repo_path)], check=True, capture_output=True)
    subprocess.run(
        ["git", "-C", str(repo_path), "branch", "-M", "main"], check=True, capture_output=True
    )
    subprocess.run(
        ["git", "-C", str(repo_path), "config", "user.email", "test@example.com"],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "-C", str(repo_path), "config", "user.name", "Test User"],
        check=True,
        capture_output=True,
    )
    (repo_path / "alembic.ini").write_text("[alembic]\n", encoding="utf-8")
    subprocess.run(
        ["git", "-C", str(repo_path), "add", "alembic.ini"], check=True, capture_output=True
    )
    subprocess.run(
        ["git", "-C", str(repo_path), "commit", "-m", "initial"],
        check=True,
        capture_output=True,
    )
    return repo_path


def _run_create_script(repo_path: Path, branch_name: str) -> subprocess.CompletedProcess[str]:
    """用 stub uv 执行 create.sh，隔离外部依赖。"""
    fake_bin_dir = repo_path.parent / "fake-bin"
    fake_bin_dir.mkdir(exist_ok=True)
    fake_uv_path = fake_bin_dir / "uv"
    fake_uv_path.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
    fake_uv_path.chmod(0o755)
    env = os.environ.copy()
    env["PATH"] = f"{fake_bin_dir}{os.pathsep}{env['PATH']}"
    env["KODA_WORKTREE_BASE_BRANCH"] = "main"
    return subprocess.run(
        [str(_CREATE_SCRIPT_PATH), branch_name],
        cwd=repo_path,
        env=env,
        capture_output=True,
        text=True,
    )


def test_worktree_skips_database_setup_without_postgres_or_mysql_url(tmp_path: Path) -> None:
    """未配置 PostgreSQL/MySQL DATABASE_URL（如 SQLite）时跳过建库与迁移。"""
    local_repo = _init_repo_with_alembic(tmp_path / "local")
    (local_repo / ".env.local").write_text("DATABASE_URL=sqlite:///./app.db\n", encoding="utf-8")

    result = _run_create_script(local_repo, "feature-sqlite")
    assert result.returncode == 0, f"stdout: {result.stdout}\nstderr: {result.stderr}"
    assert "跳过 worktree 专用数据库与迁移" in result.stdout
    assert "正在创建 worktree 专用数据库" not in result.stdout
    assert "正在迁移 worktree 专用数据库" not in result.stdout


def test_worktree_runs_database_setup_when_postgres_url_configured(tmp_path: Path) -> None:
    """配置了 PostgreSQL DATABASE_URL 时仍执行严格建库与迁移。"""
    local_repo = _init_repo_with_alembic(tmp_path / "local")
    (local_repo / ".env.local").write_text(
        "DATABASE_URL=postgresql+psycopg2://app:app@localhost:5432/app\n",
        encoding="utf-8",
    )

    result = _run_create_script(local_repo, "feature-pg")
    assert result.returncode == 0, f"stdout: {result.stdout}\nstderr: {result.stderr}"
    assert "正在创建 worktree 专用数据库" in result.stdout
    assert "正在迁移 worktree 专用数据库" in result.stdout
