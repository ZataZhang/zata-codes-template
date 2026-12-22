"""从 systemd 加密凭据续期周期性部署令牌，日志只含有效期与时间。"""

from __future__ import annotations

import json
import os
import time
from http.client import HTTPSConnection
from pathlib import Path
from urllib.parse import urlsplit


def renew(origin: str, minimum_seconds: int, token: str) -> int:
    """仅向指定 HTTPS 源续期自身，拒绝跳转、短租约和不可续期响应。"""
    parsed = urlsplit(origin)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.path not in ("", "/")
        or parsed.query
        or parsed.fragment
        or not token
        or minimum_seconds <= 0
    ):
        raise ValueError("invalid renewal configuration")
    connection = HTTPSConnection(parsed.hostname, parsed.port, timeout=20)
    try:
        connection.request(
            "POST",
            "/v1/auth/token/renew-self",
            b"{}",
            {"X-Vault-Token": token, "Content-Type": "application/json"},
        )
        response = connection.getresponse()
        if response.status != 200:
            raise RuntimeError("renewal rejected")
        auth = json.loads(response.read(65536))["auth"]
        ttl = auth["lease_duration"]
        if auth["renewable"] is not True or type(ttl) is not int or ttl < minimum_seconds:
            raise RuntimeError("renewal below threshold")
        return ttl
    finally:
        connection.close()


def main() -> None:
    """从服务凭据目录读取令牌，续期失败时给出非零退出码。"""
    try:
        credential = Path(os.environ["CREDENTIALS_DIRECTORY"]) / "token"
        ttl = renew(
            os.environ["BAO_ADDR"],
            int(os.environ["MIN_TTL_SECONDS"]),
            credential.read_text(encoding="utf-8").strip(),
        )
    except Exception:
        raise SystemExit(
            "OpenBao renewal failed, check service identity and connectivity"
        ) from None
    print(f"renewed_at={int(time.time())} ttl_seconds={ttl}")


if __name__ == "__main__":
    main()
