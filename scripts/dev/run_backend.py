"""缓存个人 OpenBao 登录态，并为本地后端命令注入开发密钥。"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
BAO_CLIENT_KEYS = {
    "HOME",
    "USERPROFILE",
    "PATH",
    "SYSTEMROOT",
    "TMPDIR",
    "TEMP",
    "TMP",
    "XDG_CONFIG_HOME",
    "SSL_CERT_FILE",
    "SSL_CERT_DIR",
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "NO_PROXY",
    "http_proxy",
    "https_proxy",
    "no_proxy",
    "BAO_ADDR",
    "BAO_CACERT",
    "BAO_TOKEN_PATH",
    "BAO_TOKEN",
}


def load_environment() -> dict[str, str]:
    """加载项目 dotenv，并保留进程环境的最高优先级。"""
    local_values = {}
    for path in (ROOT / ".env", ROOT / ".env.local"):
        local_values.update(
            {
                key: value
                for key, value in dotenv_values(path, encoding="utf-8").items()
                if value is not None
            }
        )
    return local_values | dict(os.environ)


def bao_environment(environment: dict[str, str]) -> dict[str, str]:
    """只将 CLI 需要的环境传给 bao，展开本机文件路径。"""
    selected = {key: value for key, value in environment.items() if key in BAO_CLIENT_KEYS}
    for key in ("BAO_CACERT", "BAO_TOKEN_PATH"):
        if selected.get(key):
            selected[key] = os.path.expanduser(selected[key])
    return selected


def read_secrets(environment: dict[str, str]) -> dict[str, str]:
    """按 TOML 显式映射取密，仅填充本地缺少或为空的值。"""
    if not environment.get("BAO_ADDR", "").strip():
        return {}
    configuration = tomllib.loads((ROOT / "config.toml").read_text(encoding="utf-8"))
    settings = configuration.get("development_secrets", {})
    mount = settings.get("mount", "kv")
    path = settings.get("path", "")
    fields = settings.get("fields", {})
    if (
        not isinstance(fields, dict)
        or not fields
        or not all(
            isinstance(name, str)
            and re.fullmatch(r"[A-Z][A-Z0-9_]*", name)
            and name not in BAO_CLIENT_KEYS
            and not name.startswith(("BAO_", "VAULT_"))
            and isinstance(field, str)
            and field.strip()
            for name, field in fields.items()
        )
    ):
        raise ValueError("Configure development_secrets.fields in config.toml.")
    if not all(
        isinstance(part, str) and re.fullmatch(r"[\w-]+(?:/[\w-]+)*", part)
        for part in (mount, path)
    ):
        raise ValueError("Configure a valid development_secrets mount and path.")
    missing = {
        name: field for name, field in fields.items() if not environment.get(name, "").strip()
    }
    if not missing:
        return {}
    client_environment = bao_environment(environment)
    program = shutil.which("bao", path=client_environment.get("PATH"))
    if not program:
        raise ValueError("Install the OpenBao CLI (bao) before starting the backend.")
    if client_environment.get("BAO_TOKEN_PATH"):
        sys.path.insert(0, str(ROOT))
        from scripts.shared.secrets.openbao_dev_session import renew_dev_session

        renew_dev_session(program, client_environment)
    try:
        result = subprocess.run(
            [program, "kv", "get", "-format=json", f"-mount={mount}", path],
            env=client_environment,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=20,
        )
    except (OSError, subprocess.TimeoutExpired):
        raise ValueError(
            "OpenBao read failed. Check connectivity and run: just dev-login <username>"
        ) from None
    if result.returncode:
        raise ValueError("OpenBao read failed. Check access and run: just dev-login <username>")
    try:
        payload = json.loads(result.stdout)["data"]["data"]
        secrets = {name: payload[field] for name, field in missing.items()}
        if not all(
            isinstance(value, str) and value.strip() and "\0" not in value
            for value in secrets.values()
        ):
            raise ValueError
    except (ValueError, KeyError, TypeError):
        raise ValueError("OpenBao development fields are missing or invalid.") from None
    return secrets


def main() -> None:
    """处理个人登录或替换为原有后端启动进程。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--login", metavar="USERNAME")
    parser.add_argument("command", nargs="?")
    options = parser.parse_args()
    environment = load_environment()
    if options.login:
        if options.command:
            parser.error("Choose login or a backend command.")
        client_environment = bao_environment(environment)
        if not all(
            client_environment.get(key, "").strip() for key in ("BAO_ADDR", "BAO_TOKEN_PATH")
        ):
            parser.error("Set BAO_ADDR and BAO_TOKEN_PATH in .env.local.")
        Path(client_environment["BAO_TOKEN_PATH"]).parent.mkdir(
            parents=True, exist_ok=True, mode=0o700
        )
        os.umask(0o077)
        program = shutil.which("bao", path=client_environment.get("PATH"))
        if not program:
            parser.error("Install the OpenBao CLI (bao).")
        command = [program, "login", "-no-print", "-method=userpass", f"username={options.login}"]
        environment = client_environment
    else:
        if not options.command:
            parser.error("Pass a backend command or --login <username>.")
        environment.update(read_secrets(environment))
        environment.pop("BAO_TOKEN", None)
        environment.pop("VAULT_TOKEN", None)
        program = shutil.which("bash", path=environment.get("PATH"))
        if not program:
            parser.error("Install bash and put it on PATH.")
        command = [program, "-lc", options.command]
    if os.name == "nt":
        raise SystemExit(subprocess.call(command, env=environment))
    os.execve(program, command, environment)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError):
        raise SystemExit(
            "OpenBao startup failed. Check local configuration, CLI, access and login."
        ) from None
