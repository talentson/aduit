"""跨年科目余额穿透分析引擎（"九把穿透刀"核心刀 · 跨年轨迹穿透）。

方法论对齐（审计专业记忆）
------------------------
- 数据来源：连续多年总账 / 科目余额表。
- 聚合口径：按 **4 位科目编码前缀** 聚合（避免父/子科目重复计数），
  逐年排"科目-方向-年末余额"；余额取净额：**+借 / -贷**。
- 三条报警规则（证据三角 + 全生命周期视角下的异常扫描）：
  1. 【同比异动】YoY > 40% 且 |Δ| > 绝对阈值 → 重点核查。
  2. 【由 0 骤增】上期≈0、本期突增大额 → 疑似新增挂账 / 隐性债务载体。
  3. 【同额反向】两科目同期反向同额变动 → 疑似科目调剂 / 资金腾挪。

设计
----
- 纯计算、无 IO、无第三方依赖（除标准库），可在无数据库环境单测/演示。
- 输入为已归一化记录列表（可由 finance_data_importer 的输出或前端上传解析后灌入）。
- 输出结构化疑点（dict list）+ 汇总，便于直接转审计底稿/取证单。

> 本引擎只做"异常发现"，不直接定性；是否构成问题须结合证据三角与现场核查。
"""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any


# ─── 配置 ───
@dataclass
class PenetrationConfig:
    """穿透分析阈值（单位：元）。可按项目风险偏好调整。"""

    prefix_len: int = 4                 # 科目编码聚合前缀长度
    yoy_pct_threshold: float = 0.40     # 规则1: 同比变动百分比阈值
    yoy_abs_threshold: float = 10_000.0  # 规则1: 同比变动绝对额阈值（低于则忽略噪声）
    major_abs_threshold: float = 1_000_000.0  # 规则1: 重大异动绝对额（判 HIGH）
    jump_abs_threshold: float = 50_000.0   # 规则2: 由0骤增的绝对额阈值
    zero_eps: float = 1.0                 # 规则2: 视为"≈0"的容差
    reverse_abs_threshold: float = 50_000.0  # 规则3: 同额反向变动绝对额阈值
    reverse_tolerance: float = 0.02       # 规则3: 同额匹配的容差比例


# ─── 数据结构 ───
@dataclass
class SubjectBalance:
    """单条科目年末余额记录（已归一化）。"""

    year: int
    code: str
    name: str
    direction: str          # '借' / '贷'（余额方向）
    end_balance: float      # 年末余额绝对值（正数）
    level: int = 0          # 科目级次（可选）


@dataclass
class PenetrationResult:
    findings: list[dict[str, Any]] = field(default_factory=list)
    summary: dict[str, Any] = field(default_factory=dict)


# ─── 工具 ───
def _net(b: SubjectBalance) -> float:
    """取净额：借为正、贷为负。"""
    sign = 1.0 if b.direction == "借" else -1.0
    return sign * abs(b.end_balance)


def _prefix(code: str, length: int) -> str:
    digits = "".join(ch for ch in code if ch.isdigit())
    if not digits:
        return code  # 非数字编码原样保留
    return digits[:length] if len(digits) >= length else digits


def _safe_pct(delta: float, base: float) -> float:
    if base == 0:
        return math.inf if delta != 0 else 0.0
    return delta / abs(base)


def _severity_by_abs(abs_delta: float, cfg: PenetrationConfig) -> str:
    if abs_delta >= cfg.major_abs_threshold:
        return "HIGH"
    return "MEDIUM"


# ─── 主引擎 ───
def run_penetration(
    records: list[SubjectBalance],
    config: PenetrationConfig | None = None,
) -> PenetrationResult:
    """对多年科目余额执行跨年穿透分析。

    Args:
        records: 归一化后的科目年末余额记录（可跨多年）。
        config: 阈值配置；缺省用 PenetrationConfig()。

    Returns:
        PenetrationResult: {findings, summary}
        - findings: 每条疑点 dict（含 rule / severity / code_prefix / name /
          years / prev / cur / delta / pct / message / suggestion）。
        - summary: 年度覆盖、前缀数、各规则命中数。
    """
    cfg = config or PenetrationConfig()
    findings: list[dict[str, Any]] = []

    # 1) 按 前缀 × 年 聚合净额
    agg: dict[str, dict[int, float]] = defaultdict(lambda: defaultdict(float))
    name_map: dict[str, str] = {}
    years_seen: set[int] = set()
    for r in records:
        p = _prefix(r.code, cfg.prefix_len)
        agg[p][r.year] += _net(r)
        name_map.setdefault(p, r.name)
        years_seen.add(r.year)

    years = sorted(years_seen)

    # 2) 规则1 + 规则2：逐前缀相邻年对比
    for p, by_year in agg.items():
        name = name_map.get(p, p)
        for i in range(len(years) - 1):
            y0, y1 = years[i], years[i + 1]
            if y0 not in by_year or y1 not in by_year:
                continue
            prev, cur = by_year[y0], by_year[y1]
            delta = cur - prev
            abs_delta = abs(delta)
            if abs_delta < cfg.yoy_abs_threshold:
                continue

            # 规则1：同比异动
            pct = _safe_pct(delta, prev)
            if isinstance(pct, float) and pct > cfg.yoy_pct_threshold:
                sev = _severity_by_abs(abs_delta, cfg)
                findings.append({
                    "rule": "R1_YOY_SPIKE",
                    "severity": sev,
                    "code_prefix": p,
                    "name": name,
                    "years": [y0, y1],
                    "prev": prev,
                    "cur": cur,
                    "delta": delta,
                    "pct": round(pct, 4),
                    "message": (
                        f"科目前缀 {p}({name}) 在 {y0}→{y1} 同比变动 "
                        f"{pct*100:.1f}%（{delta:,.2f} 元），超 {cfg.yoy_pct_threshold*100:.0f}% 阈值"
                    ),
                    "suggestion": "结合凭证/合同核查变动真实性，警惕虚增资产或隐匿负债。",
                })

            # 规则2：由 0 骤增（仅当上期≈0 且本期大额）
            if abs(prev) <= cfg.zero_eps and abs(cur) >= cfg.jump_abs_threshold:
                findings.append({
                    "rule": "R2_ZERO_JUMP",
                    "severity": "HIGH",
                    "code_prefix": p,
                    "name": name,
                    "years": [y0, y1],
                    "prev": prev,
                    "cur": cur,
                    "delta": delta,
                    "pct": None,
                    "message": (
                        f"科目前缀 {p}({name}) 在 {y0} 余额≈0，{y1} 突增至 "
                        f"{cur:,.2f} 元"
                    ),
                    "suggestion": "核查新增挂账性质，警惕新增隐性债务载体或账外资金回流。",
                })

    # 3) 规则3：两前缀同额反向变动（疑似科目调剂/资金腾挪）
    prefixes = [p for p in agg if all(y in agg[p] for y in years[:2])]
    # 仅对相邻两年（years[0]->years[1]）做配对，避免组合爆炸
    if len(years) >= 2:
        y0, y1 = years[0], years[1]
        deltas: dict[str, float] = {
            p: agg[p][y1] - agg[p][y0] for p in prefixes
        }
        plist = sorted(deltas)
        for ai in range(len(plist)):
            a = plist[ai]
            da = deltas[a]
            if abs(da) < cfg.reverse_abs_threshold:
                continue
            for bi in range(ai + 1, len(plist)):
                b = plist[bi]
                db = deltas[b]
                # 方向相反且金额接近
                if da * db >= 0:
                    continue
                if abs(abs(da) - abs(db)) <= cfg.reverse_tolerance * max(abs(da), abs(db), 1.0):
                    findings.append({
                        "rule": "R3_REVERSE_PAIR",
                        "severity": "HIGH",
                        "code_prefix": f"{a}|{b}",
                        "name": f"{name_map.get(a, a)} ⇄ {name_map.get(b, b)}",
                        "years": [y0, y1],
                        "prev": None,
                        "cur": None,
                        "delta": da,
                        "pct": None,
                        "message": (
                            f"科目前缀 {a}({name_map.get(a, a)}) 与 {b}({name_map.get(b, b)}) "
                            f"在 {y0}→{y1} 反向同额变动（{da:,.2f} / {db:,.2f} 元）"
                        ),
                        "suggestion": "核查是否通过科目间对转调节余额，警惕虚构交易或资金腾挪。",
                    })

    rule_counts: dict[str, int] = defaultdict(int)
    sev_counts: dict[str, int] = defaultdict(int)
    for f in findings:
        rule_counts[f["rule"]] += 1
        sev_counts[f["severity"]] += 1

    summary = {
        "years_covered": years,
        "prefix_count": len(agg),
        "record_count": len(records),
        "finding_count": len(findings),
        "by_rule": dict(rule_counts),
        "by_severity": dict(sev_counts),
    }
    return PenetrationResult(findings=findings, summary=summary)


def render_report(result: PenetrationResult) -> str:
    """把分析结果渲染为可读文本报告（便于底稿/取证单）。"""
    lines: list[str] = []
    s = result.summary
    lines.append("=" * 64)
    lines.append("跨年科目余额穿透分析报告")
    lines.append("=" * 64)
    lines.append(
        f"覆盖年度: {s['years_covered']} | 科目前缀数: {s['prefix_count']} | "
        f"记录数: {s['record_count']}"
    )
    lines.append(
        f"疑点总数: {s['finding_count']} | "
        f"严重分布: {s.get('by_severity', {})}"
    )
    if s.get("by_rule"):
        lines.append(f"按规则: {s['by_rule']}")
    lines.append("-" * 64)
    if not result.findings:
        lines.append("未发现达到阈值的异常变动。")
    else:
        for idx, f in enumerate(result.findings, 1):
            lines.append(
                f"[{idx}] {f['severity']} · {f['rule']}\n"
                f"    科目: {f['code_prefix']} ({f['name']})\n"
                f"    期间: {f['years']}\n"
                f"    {f['message']}\n"
                f"    建议: {f['suggestion']}"
            )
    lines.append("=" * 64)
    return "\n".join(lines)


__all__ = [
    "PenetrationConfig",
    "SubjectBalance",
    "PenetrationResult",
    "run_penetration",
    "render_report",
]
