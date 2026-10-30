"""路由面契约快照（重构批 1 的裁判）。

为什么需要它：批 2 要把 SQL 从 19 个路由文件里下沉，用户裁决是「保契约的分层重构」——
那"契约"不能是我的自觉，必须是一台能红的机器。

它**看得见**什么（现量 2026-10-30）：
    342 个 APIRoute / 301 条去重路径；方法分布 GET 162、POST 154、PUT 9、DELETE 17。
    逐条记录：`METHOD path`、该方法下的响应状态码集合、参数面（名称 + 位置 + 是否必填），
    以及**当端点声明了 response_model 时**递归展开的响应键集合（$ref 展开、带环保护）。

它**看不见**什么（这条必须写在这里，否则工具的名字会比它的能力大）：
    只有 **61/342** 个端点声明了 `response_model`，声明额外 `responses` 的是 **0** 个。
    ⇒ 剩下 281 个端点的**响应体结构**在这个快照里是空的：本仓统一信封（`code/message/data/...`）
    是运行时拼的，不在 OpenAPI 里。那 281 条的体形状由**既有逐键比对的用例**守着
    （先例：`tests/test_report_approval_gate.py:387`/`:413` 对 409 body 逐键比），
    以及由台账里那条 ratchet 行逼着收敛：`未声明 response_model 的路由数 281 → 只许降不许升`。

退出码：0 相符 / 1 契约变了（打印新增、删除、改动三类）/ 2 BLOCKED（建不出 schema，等于没测）。
`--write` 重新生成基线：那是**改契约**这个动作本身，必须在提交信息里逐条解释动了什么。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
BASELINE = REPO / "scripts" / "route_contract_baseline.json"
sys.path.insert(0, str(REPO))

EXIT_OK = 0
EXIT_CHANGED = 1
EXIT_BLOCKED = 2


def _tokenize_schema(node: Any, *, depth: int, seen: set[str]) -> list[str]:
    """把响应 schema 递归展开成 `a.b.c:type` 的稳定 token 集合。"""
    if depth > 6:  # 深度上限是刻意的：真出现 7 层嵌套说明结构该重看，而不是让快照无限膨胀
        return [f"<depth>{depth}"]
    if not isinstance(node, dict):
        return [f"<scalar>{node!r}"]
    if not node:
        # 空 schema = 这个端点**没有**声明体契约 ⇒ 必须产出零个 token。
        # 早先这里返回 ["leaf:unknown"]，于是 342 条全被判成"有契约"，
        # 工具自报的覆盖面比真实的 61 条大了 5.6 倍 —— 判据虚报比没有判据更坏。
        return []
    if "$ref" in node:
        ref = node["$ref"]
        if ref in seen:
            return [f"<cycle>{ref.rsplit('/', 1)[-1]}"]
        seen = seen | {ref}
        return _tokenize_schema(_resolve_ref(ref), depth=depth + 1, seen=seen)
    tokens: list[str] = []
    if "anyOf" in node or "oneOf" in node:
        for sub in node.get("anyOf") or node.get("oneOf") or []:
            tokens += _tokenize_schema(sub, depth=depth + 1, seen=seen)
        return tokens
    props = node.get("properties")
    if isinstance(props, dict):
        for key in sorted(props):
            tokens.append(f"{key}#{node.get('type', 'object')}")
            for t in _tokenize_schema(props[key], depth=depth + 1, seen=seen):
                tokens.append(f"{key}.{t}")
        return tokens
    if "items" in node:
        return [f"items:{node.get('type', 'array')}"] + [
            f"item.{t}" for t in _tokenize_schema(node["items"], depth=depth + 1, seen=seen)
        ]
    return [f"leaf:{node.get('type', 'unknown')}"]


_ROOT: dict[str, Any] = {}


def _resolve_ref(ref: str) -> Any:
    """按 JSON pointer 从**整份 schema 根**走下来。

    这里错过一次：早先 `_SCHEMAS` 存的已经是 `components.schemas` 子树，
    我又从 `parts[1:]`（= `schemas/<Name>`）走，于是每个顶层 `$ref` 都解析成 `{}` ——
    结果是 `POST /api/v1/ledger-penetration/analyze` 明明声明了 `LedgerPenetrationResponse`，
    它的键在契约里**全不可见**（工具自报 60 而不是 61 就是这么来的）。
    现在根存整份文档，指针从头走：`#/components/schemas/X` → parts 全部用上。
    """
    parts = ref.lstrip("#/").split("/")
    node: Any = _ROOT
    for part in parts:
        if not isinstance(node, dict):
            return {}
        node = node.get(part, {})
    return node


def _response_schema(op: dict) -> Any:
    """取 200 响应的**真** schema。

    FastAPI 对**没**声明 `response_model` 的端点也会生成 `content` 外壳，里面 schema 是 `{}`；
    所以判"有没有体契约"要看 schema 非空，不能看 content 存在 —— 后者会把 342 条全算成有契约。
    """
    resp = op.get("responses", {}).get("200") or {}
    content = resp.get("content") or {}
    for media in content.values():
        return (media or {}).get("schema") or {}
    return {}


def build_contract() -> dict[str, Any]:
    """从**裸 FastAPI** 取 schema：不走 create_app()，因而没有启动检查、没有 DB、没有端口。

    这一步必须是裸的 —— `create_app()` 会 `run_startup_checks()` 并连库（app/main.py:355 起），
    那会让"量一次契约"变成"跑一次应用"，慢且不可复现。
    前缀必须与 main 一致（`app.include_router(v1_router, prefix="/api/v1")`，app/main.py:383），
    否则基线路径与真实路径整体差一层，契约就白建。
    """
    from fastapi import FastAPI

    from app.api.v1.router import router as v1_router

    bare = FastAPI()
    bare.include_router(v1_router, prefix="/api/v1")
    global _ROOT
    schema = bare.openapi()
    _ROOT = schema

    entries: dict[str, Any] = {}
    for path, ops in sorted(schema.get("paths", {}).items()):
        for method, op in sorted(ops.items()):
            if method in {"parameters", "servers"} or not isinstance(op, dict):
                continue
            codes = sorted(op.get("responses", {}).keys())
            params = sorted(
                f"{p.get('name')}@{p.get('in')}{'!' if p.get('required') else ''}"
                for p in op.get("parameters", []) or []
            )
            body_schema = (
                op.get("requestBody", {})
                .get("content", {})
                .get("application/json", {})
                .get("schema", {})
            )
            body_tokens = sorted(set(_tokenize_schema(body_schema or {}, depth=0, seen=set()))) if body_schema else []
            resp_tokens = sorted(set(_tokenize_schema(_response_schema(op), depth=0, seen=set())))
            key = f"{method.upper()} {path}"
            entries[key] = {
                "codes": codes,
                "params": params,
                "body": hashlib.sha256("\n".join(body_tokens).encode()).hexdigest()[:12] if body_tokens else "",
                "resp": hashlib.sha256("\n".join(resp_tokens).encode()).hexdigest()[:12] if resp_tokens else "",
                # 声明了 response_model 的端点才有非空 resp schema：**61/342**（两个独立口径实测相符 ——
                # `APIRoute.response_model is not None` 与 `responses.200.content…schema` 非空，都是 61）。
                # 注意 FastAPI 给**所有** 342 条都写了 `content` 外壳，所以"有没有 content"不是判据，
                # "schema 非不非空"才是 —— 用错这一位就会把工具自报的覆盖面从 61 虚报成 342（本轮实测踩过）。
                "declared_model": bool(resp_tokens),
            }
    return {"routes": len(entries), "entries": entries}


def compare(baseline: dict[str, Any], current: dict[str, Any]) -> tuple[list[str], list[str], list[str]]:
    b, c = baseline["entries"], current["entries"]
    added = sorted(set(c) - set(b))
    removed = sorted(set(b) - set(c))
    changed = []
    for key in sorted(set(b) & set(c)):
        diffs = [f"{f}: {b[key][f]!r} → {c[key][f]!r}" for f in ("codes", "params", "body", "resp") if b[key][f] != c[key][f]]
        if diffs:
            changed.append(f"{key} :: " + "; ".join(diffs))
    return added, removed, changed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="路由面契约快照与基线比对")
    parser.add_argument("--write", action="store_true", help="把当前契约写成基线（=改契约，需在提交信息里逐条解释）")
    parser.add_argument("--json", action="store_true", help="输出完整当前契约（供其他工具消费）")
    args = parser.parse_args(argv)

    try:
        current = build_contract()
    except Exception as exc:  # noqa: BLE001 - 建不出 schema = 没测过，绝不许当通过
        print(f"BLOCKED：契约快照没能生成 —— {type(exc).__name__}: {exc}", file=sys.stderr)
        return EXIT_BLOCKED

    if args.write:
        BASELINE.write_text(json.dumps(current, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
        print(f"契约基线已写入 {BASELINE}（{current['routes']} 条路由）")
        return EXIT_OK

    if args.json:
        print(json.dumps(current, ensure_ascii=False, sort_keys=True))
        return EXIT_OK if BASELINE.exists() else EXIT_BLOCKED

    if not BASELINE.exists():
        print(f"BLOCKED：没有基线文件 {BASELINE.name} —— 先 --write 再比对，没有基线就没有'相符'", file=sys.stderr)
        return EXIT_BLOCKED
    baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
    added, removed, changed = compare(baseline, current)
    print(f"路由面契约：基线 {baseline['routes']} 条 / 当前 {current['routes']} 条")
    print(f"声明了 response_model 的当前条数：{sum(1 for v in current['entries'].values() if v['declared_model'])}"
          f"（基线 {sum(1 for v in baseline['entries'].values() if v['declared_model'])}）")
    for label, items in (("新增", added), ("删除", removed), ("改动", changed)):
        for line in items:
            print(f"  {label}: {line}")
    if added or removed or changed:
        print("结论：契约变了 —— 保契约的分层重构不允许这个（要么改回来，要么这就是该被看见的破坏）")
        return EXIT_CHANGED
    print("结论：相符")
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
