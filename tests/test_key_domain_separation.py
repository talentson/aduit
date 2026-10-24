"""密钥域分离（D1-A / 2026-10-24）。

改之前的实测耦合（D1 报告里量到的）：`resolve_secret()` 直接返回 `settings.secret_key`，
同一个值又签 JWT（HS256）、又是 Fernet 的派生种子 —— 摘要都是 `0aba914fe6c3`。
后果是"泄漏一条子能力 = 三种能力到手"：mint 任意身份 token、**重签整条审计链**、
解出所有人存库的 TOTP 种子。

这里钉的是分离本身，用的是**行为**而不是字符串比较：
第二条用例问的是"拿到 JWT 签名密钥的人，还能不能让链自证完整"——改之前答案是能（ok=True），
现在必须不能。
"""
from __future__ import annotations

import base64
import hashlib

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import delete, select

from app.core.container import get_container
from app.core.security import (
    PURPOSE_AUDIT_CHAIN,
    PURPOSE_JWT_HS256,
    PURPOSE_MFA_ENCRYPT,
    decrypt_mfa_secret,
    derive_purpose_key,
    encrypt_mfa_secret,
)
from app.infrastructure.audit_models import AuditEvent, AuditSeqCounter
from app.services.chain_audit import ChainAuditLogger, _row_hash, resolve_secret, verify_chain

MASTER = "master-secret-for-domain-separation-0123"


@pytest.fixture(autouse=True)
async def _isolated_db(isolated_settings):  # noqa: B008 - pytest 依赖注入写法
    async with get_container().database().transaction() as session:
        await session.execute(delete(AuditEvent))
        await session.execute(delete(AuditSeqCounter))
    yield


def test_the_three_purposes_derive_three_different_keys() -> None:
    """同一把母密钥，三个用途必须派生三个不同的值，且都不等于母密钥。"""
    chain = derive_purpose_key(MASTER, PURPOSE_AUDIT_CHAIN)
    jwt_key = derive_purpose_key(MASTER, PURPOSE_JWT_HS256)
    mfa = derive_purpose_key(MASTER, PURPOSE_MFA_ENCRYPT)
    assert len({chain, jwt_key, mfa}) == 3, (chain[:8], jwt_key[:8], mfa[:8])
    assert MASTER not in (chain, jwt_key, mfa)
    assert chain != MASTER


def test_resolve_secret_no_longer_hands_back_the_master() -> None:
    """`resolve_secret(secret=X)` 必须返回 X 的**派生**值，而不是 X 本身。

    这一条是"形"的判据，配合下面那条"势"的判据一起用：只断言不等，可能只是格式变了；
    下面那条才证明拿母密钥的人验不过链。
    """
    derived = resolve_secret(secret=MASTER)
    assert derived != MASTER
    assert derived == derive_purpose_key(MASTER, PURPOSE_AUDIT_CHAIN)


async def test_leaking_the_jwt_signing_key_does_not_forge_the_chain() -> None:
    """核心那条：拿到 **JWT 签名密钥**（或母密钥本身）都不能让链自证完整。

    判别的那一对在下面 `stored under the master?` 两句：存进去的 hash 必须是
    "派生后的链密钥"算出来的、**不是**母密钥算出来的 —— 有人把 `resolve_secret` 改回
    直接返回母密钥时，这两句立刻红（只断言 `verify_chain(secret=母)` 通过是抓不到 revert 的，
    因为这条函数会把参数再派生一次，两边自洽）。
    """
    log = ChainAuditLogger(secret=MASTER)
    async with get_container().database().transaction() as session:
        for i in range(3):
            await log.log(session, action=f"sep_{i}", username="t")

    async with get_container().database().session() as session:
        rows = (await session.scalars(select(AuditEvent).order_by(AuditEvent.seq))).all()
        assert len(rows) == 3, len(rows)
        chain_key = resolve_secret(MASTER)
        assert all(_row_hash(r, chain_key) == r.hash for r in rows), "签名应当由派生后的链密钥算出"
        assert all(_row_hash(r, MASTER) != r.hash for r in rows), "母密钥自己不该是签名密钥"

    # 产品自己的写/验（都走 resolve_secret）仍然完整：分离没把功能拆坏
    async with get_container().database().session() as session:
        ok_rep = await verify_chain(session, secret=MASTER)
    assert ok_rep.ok is True, ok_rep

    jwt_key = derive_purpose_key(MASTER, PURPOSE_JWT_HS256)
    async with get_container().database().session() as session:
        rep = await verify_chain(session, secret=jwt_key)
    assert rep.ok is False, f"JWT 签名密钥居然还能让链自证完整：{rep}"
    assert rep.reason == "suspected_key_change", rep.reason


def test_mfa_secret_round_trips_under_the_derived_key() -> None:
    """Fernet 也走域分离：同一把母密钥能加密也能解密（不丢功能）。"""
    token = encrypt_mfa_secret("JBSWY3DPEHPK3PXP", MASTER)
    assert decrypt_mfa_secret(token, MASTER) == "JBSWY3DPEHPK3PXP"
    assert token != "JBSWY3DPEHPK3PXP"


def test_old_fernet_derivation_is_declared_broken_not_silently_accepted() -> None:
    """旧派生（sha256(母) → urlsafe_b64）必须解不开新密文。

    钉这一条是因为"解不开"这件事**只发生在运行时**，不写出来就会被当成"没人受影响"。
    本机实测 `users` 2 行、`mfa_secret` 非空 0 行 ⇒ 今天没有存量密文；
    已有部署要先重加密（`decrypt_mfa_secret` 那条响亮告警 + 重设 MFA 的降级路径是为此准备的）。
    """
    cipher = encrypt_mfa_secret("JBSWY3DPEHPK3PXP", MASTER)
    old_key = base64.urlsafe_b64encode(hashlib.sha256(MASTER.encode("utf-8")).digest())
    with pytest.raises(Exception):  # InvalidToken 从 Exception 分支出去，不静默返回明文
        Fernet(old_key).decrypt(cipher.encode("ascii"))
