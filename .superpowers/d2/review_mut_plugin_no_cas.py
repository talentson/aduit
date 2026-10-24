"""D2 复审 Q6：用**内存替换**重做一遍变异实验，不去改 `app/api/findings.py`。

原作者的 `.superpowers/d2/mut_cas.py` 是把谓词从文件里删掉、跑完再按 md5 还原。
那确实能证红，但它在那几十秒里**真的把产品文件改坏了**（别的会话如果在读/跑这个文件就撞上）。
这一档做同一件事的无副作用版本：在 pytest 加载插件时把 `app.api.findings._approve_cas`
换成「只按 id 无条件写」的实现。因为
  * 测试模块是 `from app.api.findings import _approve_cas`，在收集阶段才解析属性；
  * 路由里 `rowcount = await _approve_cas(...)` 按模块全局名在调用时解析；
所以两处都会拿到被换掉的那一份 —— 与 mut_cas.py 改文件等价，但不落盘。

跑法：
  .venv/Scripts/python.exe -X utf8 -m pytest tests/test_review_concurrency.py -q --no-header -p no:cacheprovider -p review_mut_plugin_no_cas
  （需要 PYTHONPATH 里有 .superpowers/d2）
"""
from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import update

import app.api.findings as _F
from app.infrastructure.audit_models import AuditFinding


async def _approve_no_cas(session, finding_id: str, actor: str) -> int:  # noqa: ANN001
    """变异体：退回复写前的「无条件覆盖」（谓词整段去掉，只留 id）。"""
    res = await session.execute(
        update(AuditFinding)
        .where(AuditFinding.id == finding_id)
        .values(reviewed=True, reviewed_by=actor, reviewed_at=datetime.now(UTC)),
    )
    return int(res.rowcount or 0)


_F._approve_cas = _approve_no_cas  # type: ignore[attr-defined]
print("[变异插件] app.api.findings._approve_cas 已被换成无条件覆盖", flush=True)
