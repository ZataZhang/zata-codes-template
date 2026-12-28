"""验证开发启动入口的配置合并、取密失败关闭与登录命令。"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SOURCE = Path(__file__).resolve().parents[1] / "scripts/dev/run_backend.py"


@pytest.fixture
def project(tmp_path):
    """建立隔离项目与 CLI 协议替身，执行真实 Python 启动入口。"""
    script = tmp_path / "scripts/dev/run_backend.py"
    script.parent.mkdir(parents=True)
    shutil.copyfile(SOURCE, script)
    shared_module = Path("scripts/shared/secrets/openbao_dev_session.py")
    (tmp_path / shared_module).parent.mkdir(parents=True)
    shutil.copyfile(SOURCE.parents[2] / shared_module, tmp_path / shared_module)
    (tmp_path / "config.toml").write_text(
        '[development_secrets]\nmount="kv"\npath="dev/example/runtime"\n'
        '[development_secrets.fields]\nMODEL_API_KEY="api_key"\nNACOS_PASSWORD="password"\n',
        encoding="utf-8",
    )
    (tmp_path / ".env").write_text('MODEL_API_KEY="base"\n', encoding="utf-8")
    (tmp_path / ".env.local").write_text(
        'MODEL_API_KEY=""\nBAO_ADDR="https://bao.example.com"\n'
        'BAO_TOKEN_PATH="~/.config/example/token"\n',
        encoding="utf-8",
    )
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    bao = bin_dir / "bao"
    bao.write_text(
        f"#!{sys.executable}\n"
        "import json,sys,os\n"
        "from pathlib import Path\n"
        "Path('bao-call.json').write_text(json.dumps(sys.argv[1:]))\n"
        "assert 'UNRELATED_SECRET' not in os.environ\n"
        "with open('calls', 'a', encoding='utf-8') as calls: print(*sys.argv[1:],file=calls)\n"
        "if sys.argv[1:3]==['token','lookup']:\n"
        " auth_path=Path('session-path').read_text(encoding='utf-8')\n"
        " print(json.dumps({'data':{'path':auth_path,'renewable':True}}))\n"
        "elif sys.argv[1:3]==['token','renew']:\n"
        " print('private-output');sys.exit(1)\n"
        "elif sys.argv[1]=='login':\n"
        " assert '-no-print' in sys.argv\n"
        "else:\n"
        " assert sys.argv[1:]==['kv','get','-format=json','-mount=kv','dev/example/runtime']\n"
        " fields={'api_key':'remote','password':'nacos','OTHER':'ignored'}\n"
        " print(json.dumps({'data':{'data':fields}}))\n",
        encoding="utf-8",
    )
    bao.chmod(0o700)
    environment = {
        "PATH": str(bin_dir) + os.pathsep + os.environ["PATH"],
        "HOME": str(tmp_path),
        "UNRELATED_SECRET": "private",
        "BAO_TOKEN": "login-token",
        "VAULT_TOKEN": "vault-token",
    }
    return tmp_path, script, environment


def run_command(project, command):
    """调用实际入口并捕获安全的测试结果。"""
    root, script, environment = project
    return subprocess.run(
        [sys.executable, str(script), command],
        cwd=root,
        env=environment,
        capture_output=True,
        text=True,
        timeout=10,
    )


def test_real_launch_injects_mapped_secrets_and_removes_tokens(project):
    result = run_command(
        project, 'printenv MODEL_API_KEY; printenv NACOS_PASSWORD; test -z "$BAO_TOKEN$VAULT_TOKEN"'
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == ["remote", "nacos"]
    assert "token " not in (project[0] / "calls").read_text(encoding="utf-8")


def test_process_values_override_dotenv_and_remote(project):
    root, _, environment = project
    environment.update(MODEL_API_KEY="process", NACOS_PASSWORD="existing")
    result = run_command(project, "printenv MODEL_API_KEY; printenv NACOS_PASSWORD")
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == ["process", "existing"]
    assert not (root / "bao-call.json").exists()


def test_disabled_openbao_keeps_local_startup(project):
    root, _, environment = project
    environment["BAO_ADDR"] = ""
    environment["MODEL_API_KEY"] = "local"
    result = run_command(project, "printenv MODEL_API_KEY")
    assert result.returncode == 0
    assert result.stdout.strip() == "local"
    assert not (root / "bao-call.json").exists()


def test_failure_blocks_child_without_echoing_cli_output(project):
    root, _, _ = project
    (root / "bin/bao").write_text(
        f"#!{sys.executable}\nimport sys\n"
        "print('fixture-private-token',file=sys.stderr)\nsys.exit(2)\n",
        encoding="utf-8",
    )
    result = run_command(project, "touch child-started")
    assert result.returncode != 0
    assert not (root / "child-started").exists()
    assert "fixture-private-token" not in result.stderr


def test_login_passes_only_cli_environment(project):
    root, script, environment = project
    result = subprocess.run(
        [sys.executable, str(script), "--login", "developer"],
        cwd=root,
        env=environment,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads((root / "bao-call.json").read_text(encoding="utf-8")) == [
        "login",
        "-no-print",
        "-method=userpass",
        "username=developer",
    ]


def test_invalid_mapping_rejected_before_cli(project):
    root, _, _ = project
    config = root / "config.toml"
    config.write_text(
        config.read_text(encoding="utf-8").replace("MODEL_API_KEY=", "PATH="), encoding="utf-8"
    )
    result = run_command(project, "touch child-started")
    assert result.returncode != 0
    assert not (root / "bao-call.json").exists()


@pytest.mark.parametrize("personal", [True, False])
def test_only_personal_cache_renews_and_failure_keeps_valid_reads(project, personal):
    """个人续期失败仍可取密，其他身份只查询不续期。"""
    root, _, environment = project
    environment.pop("BAO_TOKEN")
    environment.pop("VAULT_TOKEN")
    auth_path = "auth/userpass/login/dev" if personal else "auth/approle/login"
    (root / "session-path").write_text(auth_path, encoding="utf-8")
    launch = run_command(project, "printenv MODEL_API_KEY")
    assert launch.returncode == 0
    assert launch.stdout.strip() == "remote"
    assert "private-output" not in launch.stderr
    assert ("renewal failed" in launch.stderr) == personal
    calls = (root / "calls").read_text(encoding="utf-8").splitlines()
    expected = ["token lookup -format=json"]
    if personal:
        expected.append("token renew")
    assert calls == [*expected, "kv get -format=json -mount=kv dev/example/runtime"]
