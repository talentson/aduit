"""项目状态同步脚本 - 从 .planning/STATE.md 提取结构化数据并生成 JSON 快照。

可手动运行或通过 CI 调用以保持状态同步。
"""
from __future__ import annotations

import json
import re
import sys
from datetime import UTC, datetime, timezone
from pathlib import Path

# 项目根目录（scripts/ 的父目录）
PROJECT_ROOT = Path(__file__).resolve().parent.parent
STATE_FILE = PROJECT_ROOT / ".planning" / "STATE.md"
SNAPSHOT_FILE = PROJECT_ROOT / "data" / "state_snapshot.json"


def parse_state_md(content: str) -> dict:
    """使用正则从 STATE.md 提取结构化数据。"""
    state: dict = {}

    # Last Updated
    m = re.search(r"\*\*Last Updated:\*\*\s*(.+)", content)
    state["last_updated"] = m.group(1).strip() if m else ""

    # Current Version
    m = re.search(r"\*\*Current Version:\*\*\s*(.+)", content)
    if m:
        raw = m.group(1).strip()
        state["version_raw"] = raw
        # 提取 backend / frontend 版本
        bm = re.search(r"Backend\s+v?([\d.]+)", raw)
        fm = re.search(r"Frontend\s+v?([\d.]+)", raw)
        state["backend_version"] = bm.group(1) if bm else ""
        state["frontend_version"] = fm.group(1) if fm else ""
    else:
        state["version_raw"] = ""
        state["backend_version"] = ""
        state["frontend_version"] = ""

    # Architecture Era
    m = re.search(r"\*\*Architecture Era:\*\*\s*(.+)", content)
    state["architecture_era"] = m.group(1).strip() if m else ""

    # Status
    m = re.search(r"\*\*Status:\*\*\s*(.+)", content)
    state["status"] = m.group(1).strip() if m else ""

    # ── Milestones ──
    milestones: list[dict] = []
    milestone_table = re.search(
        r"##\s*Milestones\s*\n(.*?)(?=\n##|\Z)", content, re.DOTALL
    )
    if milestone_table:
        for row in re.finditer(
            r"\|\s*([^|]+)\s*\|\s*([^|]+)\s*\|\s*([^|]+)\s*\|\s*([^|]+)\s*\|\s*([^|]+)\s*\|",
            milestone_table.group(1),
        ):
            cells = [c.strip() for c in row.groups()]
            # 跳过表头
            if cells[0] in ("Milestone", "---", ""):
                continue
            milestones.append({
                "milestone": cells[0],
                "label": cells[1],
                "backend": cells[2],
                "frontend": cells[3],
                "status": cells[4],
            })
    state["milestones"] = milestones

    # ── Phase Progress ──
    phases: list[dict] = []
    phase_section = re.search(
        r"##\s*Phase Progress.*?\n(.*?)(?=\n##|\Z)", content, re.DOTALL
    )
    if phase_section:
        for row in re.finditer(
            r"\|\s*([^|]+)\s*\|\s*([^|]+)\s*\|\s*([^|]+)\s*\|\s*([^|]+)\s*\|",
            phase_section.group(1),
        ):
            cells = [c.strip() for c in row.groups()]
            if cells[0] in ("Phase", "---", ""):
                continue
            # 提取完成标记
            status_text = cells[3]
            completed = "✅" in status_text
            pending = "⏳" in status_text
            phases.append({
                "phase": cells[0],
                "name": cells[1],
                "old_status": cells[2],
                "new_status": status_text,
                "completed": completed,
                "pending": pending,
            })
    state["phases"] = phases

    # ── Risks ──
    risks: list[dict] = []
    risk_section = re.search(
        r"##\s*关键风险.*?\n(.*?)(?=\n##|\Z)", content, re.DOTALL
    )
    if risk_section:
        for row in re.finditer(
            r"\|\s*([^|]+)\s*\|\s*([^|]+)\s*\|\s*([^|]+)\s*\|",
            risk_section.group(1),
        ):
            cells = [c.strip() for c in row.groups()]
            if cells[0] in ("风险", "---", ""):
                continue
            resolved = "✅" in cells[1]
            risks.append({
                "risk": cells[0],
                "status": cells[1],
                "mitigation": cells[2],
                "resolved": resolved,
            })
    state["risks"] = risks

    # ── Active Branches ──
    branches: list[dict] = []
    branch_section = re.search(
        r"##\s*Active Branches.*?\n(.*?)(?=\n##|\Z)", content, re.DOTALL
    )
    if branch_section:
        for row in re.finditer(
            r"\|\s*`?([^|`]+)`?\s*\|\s*([^|]+)\s*\|\s*([^|]+)\s*\|\s*([^|]+)\s*\|",
            branch_section.group(1),
        ):
            cells = [c.strip() for c in row.groups()]
            if cells[0] in ("分支", "---", ""):
                continue
            branches.append({
                "branch": cells[0],
                "worktree": cells[1],
                "status": cells[2],
                "task": cells[3],
            })
    state["active_branches"] = branches

    # ── Quick Win / 当前焦点 ──
    tasks: list[dict] = []
    focus_section = re.search(
        r"##\s*当前焦点.*?\n(.*?)(?=\n##|\Z)", content, re.DOTALL
    )
    if focus_section:
        for row in re.finditer(
            r"\|\s*([^|]+)\s*\|\s*([^|]+)\s*\|\s*([^|]+)\s*\|",
            focus_section.group(1),
        ):
            cells = [c.strip() for c in row.groups()]
            if cells[0] in ("优先级", "---", ""):
                continue
            done = "✅" in cells[2]
            tasks.append({
                "priority": cells[0],
                "task": cells[1],
                "status": cells[2],
                "done": done,
            })
    state["current_tasks"] = tasks

    # ── 部署状态 ──
    deploy_section = re.search(
        r"##\s*部署状态.*?\n(.*?)(?=\n##|\Z)", content, re.DOTALL
    )
    deploy_items: list[str] = []
    if deploy_section:
        for line in deploy_section.group(1).splitlines():
            line = line.strip()
            if line.startswith("-"):
                deploy_items.append(line.lstrip("- ").strip())
    state["deployment"] = deploy_items

    return state


def sync_state(state_file: Path | None = None, snapshot_file: Path | None = None) -> dict:
    """读取 STATE.md 并生成 JSON 快照。返回快照字典。

    `snapshot_file` 是给调用方的注入点（任务 #30）：以前落点只有模块级
    `SNAPSHOT_FILE = PROJECT_ROOT / "data" / "state_snapshot.json"`，
    于是 `GET /api/v1/state/current`（它每次读都顺手写一次快照）会往仓库里落文件，
    而且这个写点藏在 `importlib` 动态加载的模块里 —— 只换 `app/api/state.py` 的常量治不了。
    默认值不变 ⇒ 生产行为不变。
    """
    sf = state_file or STATE_FILE
    snap = snapshot_file or SNAPSHOT_FILE
    if not sf.exists():
        raise FileNotFoundError(f"状态文件不存在: {sf}")

    content = sf.read_text(encoding="utf-8")
    state = parse_state_md(content)
    state["synced_at"] = datetime.now(UTC).isoformat()
    state["source_file"] = str(sf)

    # 写入快照
    snap.parent.mkdir(parents=True, exist_ok=True)
    snap.write_text(
        json.dumps(state, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return state


# ─── CLI 入口 ───
if __name__ == "__main__":
    try:
        snapshot = sync_state()
        print(json.dumps(snapshot, ensure_ascii=False, indent=2))
    except FileNotFoundError as e:
        print(f"错误: {e}", file=sys.stderr)
        sys.exit(1)
