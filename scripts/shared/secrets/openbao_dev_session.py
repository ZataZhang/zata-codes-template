"""启动开发后端时续期个人 OpenBao 登录缓存。"""

import json
import subprocess
import sys


def renew_dev_session(program: str, environment: dict[str, str]) -> None:
    """仅续期个人 Userpass 缓存，失败时仍让正常取密判断能否启动。

    Args:
        program: 启动器解析的 bao 可执行文件。
        environment: 与本次 KV 读取相同的 CLI 环境。
    """
    if environment.get("BAO_TOKEN") or not environment.get("BAO_TOKEN_PATH", "").strip():
        return
    try:
        lookup = subprocess.run(
            [program, "token", "lookup", "-format=json"],
            env=environment,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            check=True,
            timeout=5,
        )
        session = json.loads(lookup.stdout)["data"]
        if session["renewable"] is not True or not session["path"].startswith(
            "auth/userpass/login/"
        ):
            return
        # 不请求固定时长，沿用服务端账号期限及最初签发时的硬上限。
        subprocess.run(
            [program, "token", "renew"],
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, KeyError, AttributeError):
        print(
            "OpenBao session renewal failed. Trying the current token. "
            "If it expires, run: just dev-login <username>",
            file=sys.stderr,
        )
