"""bcrypt 密码哈希实现测试。"""

from __future__ import annotations

from backend.infrastructure.auth.bcrypt_password_hasher import BcryptPasswordHasher


def test_salted_hashes_accept_only_the_original_password() -> None:
    """同一密码经过两次加盐哈希得到不同结果，校验时只接受原密码。"""
    hasher = BcryptPasswordHasher()
    first_hash = hasher.hash("secret123")
    second_hash = hasher.hash("secret123")
    assert first_hash != "secret123"
    assert first_hash != second_hash
    assert hasher.verify("secret123", first_hash) is True
    assert hasher.verify("wrong-password", first_hash) is False


def test_verify_handles_malformed_hash() -> None:
    """非法哈希串不抛异常，返回 False。"""
    hasher = BcryptPasswordHasher()
    assert hasher.verify("secret123", "not-a-bcrypt-hash") is False
