"""守护本地主机运行端口单一来源的守卫测试（guard test）。

本文件位于 ``tests/guards/``，失败意味着 just 入口或本地 Compose 配置绕过了
``.env.run-state``。正确做法是修复触发失败的运行脚本或配置，而不是放宽本测试。
详见 ``docs/ai-standards/testing.md`` 的 Guard Tests 小节。
"""

from __future__ import annotations

import shutil
import socket
import subprocess
import tomllib
from pathlib import Path

import pytest
import yaml

_PROJECT_ROOT_PATH = Path(__file__).resolve().parents[2]
_JUSTFILE_PATH = _PROJECT_ROOT_PATH / "justfile"
_LOCAL_COMPOSE_PATH = _PROJECT_ROOT_PATH / "docker-compose.yml"
_PYPROJECT_PATH = _PROJECT_ROOT_PATH / "pyproject.toml"


def _project_name() -> str:
    """从 ``pyproject.toml`` 读项目名，作为 docker-compose service 命名前缀。

    模板仓默认 ``zata-codes-template``；``just copy`` 替换时把
    ``OLD_NAME=zata-codes-template`` 同步改写为派生项目名（同时改 service 名
    和 ``pyproject.toml:6`` 的 ``[project] name``）。本守卫测试因此以
    ``pyproject.toml`` 为唯一权威源，避免硬编码 service 名前缀。
    """
    pyproject_doc = tomllib.loads(_PYPROJECT_PATH.read_text(encoding="utf-8"))
    return pyproject_doc["project"]["name"]


@pytest.mark.skipif(shutil.which("just") is None, reason="需要 just 验证真实运行入口")
def test_run_recipe_persists_and_reuses_runtime_ports(tmp_path: Path) -> None:
    """端口参数应写入 run-state，后续启动应自动复用；并记录所属数据库名。"""
    isolated_justfile_path = tmp_path / "justfile"
    isolated_justfile_path.write_text(
        _JUSTFILE_PATH.read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    (tmp_path / "justfile.shared").write_text(
        "_check-completion:\n    @true\n",
        encoding="utf-8",
    )
    # 后端入口现在委托给开发启动器；隔离夹具必须携带真实入口依赖。
    launcher_path = tmp_path / "scripts/dev/run_backend.py"
    launcher_path.parent.mkdir(parents=True)
    shutil.copyfile(_PROJECT_ROOT_PATH / "scripts/dev/run_backend.py", launcher_path)

    # run-state 额外记录 .env.local 指向的数据库名，供 tests/conftest.py 的外部
    # 写者守卫区分「同一库的 dev server」与「别处进程占了同名端口」。
    (tmp_path / ".env.local").write_text(
        "DATABASE_URL=postgresql+psycopg2://user:pw@localhost:5432/guard_test_db\n",
        encoding="utf-8",
    )

    with socket.socket() as available_port_socket:
        available_port_socket.bind(("127.0.0.1", 0))
        selected_backend_port = available_port_socket.getsockname()[1]

    first_run_process = subprocess.run(
        [
            "just",
            "run",
            "backend",
            f"backend_port={selected_backend_port}",
            "backend_cmd=env",
        ],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    second_run_process = subprocess.run(
        ["just", "run", "backend", "backend_cmd=env"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )

    expected_port_line = f"PORT={selected_backend_port}"
    run_state_text = (tmp_path / ".env.run-state").read_text(encoding="utf-8")
    assert expected_port_line in first_run_process.stdout
    assert expected_port_line in second_run_process.stdout
    assert f"BACKEND_PORT={selected_backend_port}" in run_state_text
    assert "DATABASE_NAME=guard_test_db" in run_state_text


def test_local_host_entrypoints_consume_runtime_port_state() -> None:
    """本地主机入口应消费 run-state，copy 不应把随机端口写进源码。"""
    justfile_text = _JUSTFILE_PATH.read_text(encoding="utf-8")
    frontend_recipe_start = justfile_text.index('frontend action="dev":')
    public_recipe_start = justfile_text.index('frontend-public action="dev":')
    # `just copy` 会把 copy 段从派生项目的 justfile 剥掉（仅模板维护者需要），
    # 派生项目允许缺失；缺失时跳过 copy 专属断言，其余契约照常校验。
    copy_recipe_start = justfile_text.find("copy name force='':")
    frontend_recipe_text = justfile_text[frontend_recipe_start:public_recipe_start]
    public_recipe_end = copy_recipe_start if copy_recipe_start != -1 else len(justfile_text)
    public_recipe_text = justfile_text[public_recipe_start:public_recipe_end]

    with open(_LOCAL_COMPOSE_PATH, "r", encoding="utf-8") as compose_handle:
        local_compose_doc = yaml.safe_load(compose_handle)

    local_service_by_name = local_compose_doc["services"]
    project_name = _project_name()
    assert local_service_by_name[f"{project_name}-backend"]["ports"] == [
        "${BACKEND_PORT:-8000}:8000"
    ]
    assert local_service_by_name[f"{project_name}-admin"]["ports"] == [
        "${FRONTEND_ADMIN_PORT:-5173}:80"
    ]
    assert local_service_by_name[f"{project_name}-public"]["ports"] == [
        "${FRONTEND_PUBLIC_PORT:-3000}:3000"
    ]
    assert local_service_by_name[f"{project_name}-public"]["environment"] == [
        f"API_BASE_URL=${{API_BASE_URL:-http://{project_name}-backend:8000}}"
    ]
    assert 'env_file_args+=(--env-file "$run_state_file")' in justfile_text
    assert 'BACKEND_PORT="$backend_port"' in justfile_text
    assert 'FRONTEND_ADMIN_PORT="$frontend_admin_port"' in justfile_text
    assert 'FRONTEND_PUBLIC_PORT="$frontend_public_port"' in justfile_text
    # run-state 记录所属库名，conftest 的外部写者守卫据此区分「同一库的 dev server」
    # 与「别处进程占了同名端口」；两边必须成对存在，否则守卫退回只看端口。
    assert "printf 'DATABASE_NAME=%s\\n'" in justfile_text
    assert "resolve_run_database_name" in justfile_text
    conftest_text = (_PROJECT_ROOT_PATH / "tests" / "conftest.py").read_text(encoding="utf-8")
    assert '"DATABASE_NAME"' in conftest_text
    assert "just run frontend" in frontend_recipe_text
    assert "just run frontend-public" in public_recipe_text
    if copy_recipe_start != -1:
        copy_recipe_text = justfile_text[copy_recipe_start:]
        assert '.replace("${BACKEND_PORT:-8000}"' not in copy_recipe_text
        assert "printf 'BACKEND_PORT=%s\\n'" in copy_recipe_text
    # 模板栈的 frontend-public 是 Next.js；派生项目改用 Vite 时无此文件，跳过。
    next_config_path = _PROJECT_ROOT_PATH / "frontend-public" / "next.config.ts"
    if next_config_path.exists():
        next_config_text = next_config_path.read_text(encoding="utf-8")
        backend_url_path = _PROJECT_ROOT_PATH / "frontend-public" / "lib" / "backend-url.ts"
        if backend_url_path.exists():
            # SSE Route Handler 与 Next rewrites 共用 URL helper，代理目标仍需
            # 消费运行时传入的 API_BASE_URL。
            backend_url_text = backend_url_path.read_text(encoding="utf-8")
            assert "backendBaseUrl" in next_config_text
            assert "process.env.API_BASE_URL" in backend_url_text
        else:
            # 兼容未抽取 helper 的派生 Next.js 前端。
            assert "process.env.API_BASE_URL" in next_config_text
