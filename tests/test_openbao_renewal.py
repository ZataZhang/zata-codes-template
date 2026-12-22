"""隔离验证服务身份的自续期，不访问线上密钥服务。"""

import json
from pathlib import Path
from runpy import run_path
from unittest.mock import Mock

import pytest

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts/shared/secrets/renew_openbao.py"


@pytest.mark.parametrize(
    "status,ttl,renewable",
    [
        (200, 2592000, True),
        (200, 60, True),
        (200, 2592000, False),
        (307, 2592000, True),
        (403, 0, False),
    ],
)
def test_renewal_checks_actual_lease(status, ttl, renewable, monkeypatch):
    """仅接受当前 HTTPS 端点返回的完整可续租约。"""
    renew = run_path(str(_SCRIPT))["renew"]
    connection = Mock()
    response = connection.getresponse.return_value
    response.status = status
    response.read.return_value = json.dumps(
        {"auth": {"renewable": renewable, "lease_duration": ttl}}
    )
    monkeypatch.setitem(renew.__globals__, "HTTPSConnection", Mock(return_value=connection))
    with pytest.raises(ValueError):
        renew("http://example.invalid", 2505600, "test")
    connection.request.assert_not_called()
    if status == 200 and ttl == 2592000 and renewable:
        assert renew("https://example.invalid", 2505600, "test") == ttl
    else:
        with pytest.raises(RuntimeError):
            renew("https://example.invalid", 2505600, "test")
    assert connection.request.call_args.args[:2] == ("POST", "/v1/auth/token/renew-self")
    connection.close.assert_called_once()
