# -*- coding: utf-8 -*-
"""阶段门禁与追溯链校验。stdout 只打印 ASCII，中文报告写入 _系统\\日志\\。

退出码：0 通过 / 1 仅 WARN / 2 有 ERROR / 3 业务根目录缺失（RootMissing）。
"""
from __future__ import annotations
import argparse, os, re, sys
from datetime import date, datetime, timedelta
from pathlib import Path

from auditengine import lib as lib
from auditengine import ledger as ld
from auditengine import store

LEVELS = ("ERROR", "WARN")
# 真实公文号会带 〔2026〕、全角（）、间隔号 ·；少了这些字符，
# `景审资专报〔2026〕2号_…docx` 会被截成 `2号_…docx`，同时报“列出不存在”和“目录外还有文件”。
_DOC_TOKEN_RE = re.compile(r"[\w\u4e00-\u9fff()（）〔〕·\-\.]+?\.(?:md|pdf|docx|xlsx|xls|txt|jpg|jpeg|png)",
                           re.IGNORECASE)
_WT_RE = re.compile(r"WT-\d{3}")


def _ascii(text) -> str:
    """stdout 必须纯 ASCII：本机控制台是 GBK 代码页，中文计数行会抛 UnicodeEncodeError。"""
    return str(text).encode("ascii", "backslashreplace").decode("ascii")


class Finding:
    def __init__(self, level: str, code: str, message: str,
                 ref: str = "", fix: str = "", project: str = ""):
        self.level = level
        self.code = code
        self.message = message
        self.ref = ref
        self.fix = fix
        # 报告是给人读的：跨项目跑一次出十几条，两个项目都有 WT-001 时
        # 不写项目编号，读的人只能挨个开台账猜。
        self.project = project

    def __repr__(self):
        return f"Finding({self.level}, {self.code}, {self.ref})"


def exit_code(findings) -> int:
    levels = {f.level for f in findings}
    if "ERROR" in levels:
        return 2
    if "WARN" in levels:
        return 1
    return 0


def _issues(root: Path, code: str):
    return ld.query_issue(root, code)


def _evidence(root: Path, code: str):
    """证据明细台账；旧项目尚无该文件时按空表处理，不报错。"""
    try:
        return ld.query_evidence(root, code)
    except Exception:
        return []


def _as_date(value) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return datetime.strptime(str(value).strip(), "%Y-%m-%d").date()
    except ValueError:
        return None


def _read_md(path: Path) -> tuple[dict, str]:
    """返回 (front-matter 元数据 dict, 正文)。元数据在首尾两行 --- 之间。"""
    text = path.read_text(encoding="utf-8", errors="replace")
    meta: dict[str, str] = {}
    body = text
    lines = text.splitlines()
    if lines and lines[0].strip() == "---":
        for i, ln in enumerate(lines[1:], start=1):
            if ln.strip() == "---":
                for m in lines[1:i]:
                    for sep in (":", "："):
                        if sep in m:
                            k, v = m.split(sep, 1)
                            meta[k.strip()] = v.strip()
                            break
                body = "\n".join(lines[i + 1:])
                break
    return meta, body


def _parse_card(root: Path, code: str) -> dict:
    card = lib.project_dir(root, code) / "00_项目信息.md"
    out: dict[str, str] = {}
    if not card.exists():
        return out
    for ln in card.read_text(encoding="utf-8").splitlines():
        s = ln.strip()
        if s.startswith("- ") and "：" in s:
            k, v = s[2:].split("：", 1)
            out[k.strip()] = v.strip()
    return out


def _gates_source() -> str:
    """门禁读哪一份台账：`db`（默认）或 `disk`。

    `disk` 只给判据的对照臂用（`test_gates_disk_vs_db.py` 要比"同输入下两路结论相等"）。
    不给用户当旋钮：两个真相源同时可用是过渡态的代价，不是产品承诺。
    """
    return (os.environ.get("AUDIT_GATES_SOURCE") or "db").strip().lower()


def _ledger_row(root: Path, code: str) -> dict:
    """项目行：库里有时读库，否则回落盘上 CSV（M7 / N107②）。

    为什么这一条要改：`issue`/`evidence`/`item` 的读早已跟着 `store.is_switched()` 走库
    （`ledger._rows`），只有项目行还在直读 CSV。后果是**门禁按旧阶段判**：库里已是 `实施`、
    渲染未跑完时盘上仍是 `准备`，该阶段的检查一条不跑，而报告写的是"通过"。

    回落判据全部在 `store.read_only_rows` 里（库不存在 / 版本不等于包内 head / 打不开），
    这里不再自己写一份 —— 两处各写一条判断就会走成两个口径。
    """
    rows = None if _gates_source() == "disk" else store.read_only_rows(root, code, "project")
    if rows is None:
        rows = lib.read_csv(root / "_系统" / "项目台账.csv", lib.PROJECT_HEADER)
    for r in rows:
        if r.get("项目编号") == code:
            return r
    return {}


def _card_or_ledger(root: Path, code: str, key: str) -> str:
    return _parse_card(root, code).get(key, "") or _ledger_row(root, code).get(key, "")


def _prep_dir(root: Path, code: str) -> Path:
    return lib.project_dir(root, code) / "02_准备"


def _report_dir(root: Path, code: str) -> Path:
    return lib.project_dir(root, code) / "04_报告"


def _draft_files(root: Path, code: str) -> list[Path]:
    """征求意见稿：按"名里有征求意见稿"认，不按前缀认。

    随包发布的官方类型里征求意见稿就有两种写法（审计报告征求意见稿、
    经济责任审计报告征求意见稿），前缀式 glob 会漏掉后者——漏检不报错，
    发出日期与反馈期检查对经责项目直接失明。
    """
    return sorted(_report_dir(root, code).glob("*征求意见稿*.md"))


def _formal_files(root: Path, code: str) -> list[Path]:
    """正式报告类：名里有"报告"或官方的"离任审计意见"，但排除征求意见稿与反馈环节文书。

    "未在审计报告中反映的问题清单"名里也有"报告"，它却是一份清单——不排掉就会
    凭空造出"正式报告已存在但仍在草拟"这类缺项。
    """
    out = []
    for p in _report_dir(root, code).glob("*.md"):
        name = p.name
        if ("征求" in name or "反馈" in name or "采纳说明" in name
                or "未在审计报告中反映" in name):
            continue
        if "报告" in name or "离任审计意见" in name:
            out.append(p)
    return sorted(out)


NOTICE_SUFFIXES = ("审计通知书", "审计调查通知书")


def _notice_files(root: Path, code: str) -> list[Path]:
    """进点通知书：按官方题名的后缀认，不按整串前缀，也不放宽成"名里带通知书"。

    官方题名有"经济责任审计通知书""自然资源资产离任审计通知书"，还有
    "专项审计调查通知书"——它里面没有连写的"审计通知书"，只用 `*审计通知书*` 仍会漏。
    放宽成"通知书"则会让"审计听证会通知书""协助查询单位账户通知书""提供资料通知书"
    顶掉 NOTICE_MISSING，进点前三日送达这条法定程序检查就此形同虚设。
    """
    return sorted(p for p in _prep_dir(root, code).glob("*.md")
                  if p.stem.endswith(NOTICE_SUFFIXES))


def _decision_files(root: Path, code: str) -> list[Path]:
    return sorted(_report_dir(root, code).glob("*审计决定书*.md"))


def _penalty_files(root: Path, code: str) -> list[Path]:
    """处罚文书按官方题名"审计处罚决定书"认，名里有即算。

    与 `*审计决定书*` 互不包含（"审计处罚决定书"里没有连续的"审计决定书"），
    所以一份决定书不会被当成处罚决定书，反之亦然——两档各有各的件。
    """
    return sorted(_report_dir(root, code).glob("*审计处罚决定书*.md"))


def _remediation_dir(root: Path, code: str) -> Path:
    return lib.project_dir(root, code) / "05_整改"


def _rectify_report_files(root: Path, code: str) -> list[Path]:
    """整改结果报告：名里有即算，前缀式 glob 会漏掉"关于××整改结果报告"这类写法。"""
    return sorted(_remediation_dir(root, code).glob("*整改结果报告*.md"))


# 只有这两类字样属于审计机关的"审计处罚"档；"责令退还""上缴"属于审计处理（决定书档），
# 关键词一起抓会把大量正常的决定书全报成走错轨道。
PENALTY_TERMS = ("罚款", "没收违法所得", "没收非法财物")


def _penalty_wording(text: str) -> list[str]:
    return [t for t in PENALTY_TERMS if t in text]


def _transfer_files(root: Path, code: str) -> list[Path]:
    """移送文书：官方题名是"审计事项移送处理书"，因此必须按"名里有"认。"""
    return sorted(_report_dir(root, code).glob("*移送处理书*.md"))


def _has_review_block(path: Path) -> bool:
    text = path.read_text(encoding="utf-8", errors="replace")
    if "## 复核意见" not in text and "## 审理意见" not in text:
        return False
    return "- 复核人" in text and "- 日期" in text


# ---------------------------------------------------------------- 追溯链
def run_chain_gates(root, code: str) -> list[Finding]:
    """事项→证据→底稿→问题 追溯链与法规全文存在性（规格 §3.2/§5 实施、§6）。"""
    root = Path(root)
    proj = lib.project_dir(root, code)
    findings: list[Finding] = []
    rows = _issues(root, code)

    seen = {"问题编号": {}, "底稿编号": {}, "证据编号": {}}
    for row in rows:
        wid = row.get("问题编号", "")
        for col in seen:
            val = row.get(col, "").strip()
            if val:
                seen[col][val] = seen[col].get(val, 0) + 1
        dg = row.get("底稿编号", "").strip()
        if not dg:
            findings.append(Finding(
                "ERROR", "DG_MISSING", f"问题 {wid} 无底稿编号", wid,
                "补登底稿（audit-fieldwork），一事一稿 DG-###_事项.md"))
        else:
            matches = list((proj / "03_实施" / "底稿").glob(f"{dg}_*.md"))
            if not matches:
                findings.append(Finding(
                    "ERROR", "DG_MISSING",
                    f"问题 {wid} 引用的底稿 {dg} 文件不存在", dg,
                    f"确认 03_实施/底稿/{dg}_*.md 存在或修正台账"))
        zj = row.get("证据编号", "").strip()
        # 证据有两种记法，都算取证成立：问题行的 证据编号 字段，
        # 或证据明细台账里 问题编号 指向本行的行（实测实务用后者，
        # 一张底稿对多件证据，字段里塞不下）。
        linked = [e for e in _evidence(root, code)
                  if e.get("问题编号", "").strip() == wid]
        if not zj and not linked:
            findings.append(Finding(
                "ERROR", "ZJ_MISSING", f"问题 {wid} 既无证据编号也无证据明细", wid,
                "补取证并编 ZJ-### 号，或登记进 证据台账.csv"))
        elif zj and not list((proj / "03_实施" / "证据").glob(f"{zj}_*")):
            findings.append(Finding(
                "ERROR", "ZJ_MISSING",
                f"问题 {wid} 引用的证据 {zj} 文件不存在", zj,
                f"确认 03_实施/证据/{zj}_* 存在或修正台账"))
        for e in linked:
            if e.get("完整性", "").strip() == "缺失":
                findings.append(Finding(
                    "WARN", "EVIDENCE_INCOMPLETE",
                    f"证据 {e.get('证据编号')}（{e.get('证据名称', '')[:20]}）"
                    "三标注不完整，资金类结论需回账核对", wid,
                    "补 三标注（科目/明细账/凭证号）后把 完整性 改为 完整"))
        if not row.get("问题大类", "").strip() or not row.get("问题类型", "").strip():
            findings.append(Finding(
                "ERROR", "CATEGORY_MISSING",
                f"问题 {wid} 未填 问题大类 或 问题类型", wid,
                "按本项目的分类口径补齐，否则问题无法汇总与比对"))
        if not row.get("风险等级", "").strip():
            findings.append(Finding(
                "WARN", "RISK_LEVEL_MISSING", f"问题 {wid} 未标 风险等级", wid,
                "标注风险等级，报告排序与专报选题依赖它"))
        status = row.get("依据全文状态", "")
        reg = row.get("依据法规", "").strip()
        if reg:
            # find_regulation 现返回 (路径, 状态)。绝不可写 `if not found`——
            # 元组 (None, "none") 恒为真，那样 REG_MISSING 会静默失效。
            clause = row.get("依据条款", "").strip()
            found, reg_status = lib.find_regulation(root, reg, clause or None)
            if reg_status == "ambiguous":
                conf = lib.regulation_conflicts(root, reg)
                findings.append(Finding(
                    "ERROR", "REG_AMBIGUOUS",
                    f"问题 {wid} 依据《{reg.strip('《》')}》在法规库中匹配到多个无法区分的文件："
                    + "、".join(conf) + "；本码不验证条款，也不确认全文存在",
                    reg,
                    "把法规库文件名改为可区分的正式简称（或删去多余版本）后重跑校验"))
            elif status == "仅索引":
                if found is None:
                    findings.append(Finding(
                        "WARN", "REG_INDEX_ONLY",
                        f"问题 {wid} 依据《{reg.strip('《》')}》仅索引，本地无全文", reg,
                        "把条文全文放入 _系统/法规库/ 后改状态为 有全文"))
            elif found is None:
                why = ("条款号在该文件正文中不存在" if clause else "本地法规库无对应文件")
                findings.append(Finding(
                    "ERROR", "REG_MISSING",
                    f"问题 {wid} 依据《{reg.strip('《》')}》无法确认真实全文（{why}；台账标记为「{status}」）",
                    reg, "拒绝引用无原文的条文；放入法规库或补条文"))
        if row.get("来源事项", "") == "其他":
            findings.append(Finding(
                "WARN", "SOURCE_OTHER",
                f"问题 {wid} 为计划外发现（来源事项=其他）", wid,
                "在事实描述中说明来源，并在实施方案外补充说明"))

    for col, counts in seen.items():
        for v, n in sorted(counts.items()):
            if n > 1:
                findings.append(Finding(
                    "ERROR", "ID_DUPLICATE", f"{col} {v} 在问题台账中出现 {n} 次", v,
                    "合并重复行或改用不同编号"))
    nums = sorted(int(v.split("-")[1]) for v in seen["问题编号"])
    if nums:
        gaps = [n for n in range(nums[0], nums[-1] + 1) if n not in nums]
        for n in gaps:
            findings.append(Finding(
                "WARN", "ID_GAP", f"问题编号断号 WT-{n:03d}", f"WT-{n:03d}",
                "确认是否漏登或删除后未顺延"))
    return findings


# ---------------------------------------------------------------- 阶段门禁
STAGE_GATED = {"准备", "实施", "报告", "处理", "整改", "归档"}


def run_dict_gates(root, code) -> list[Finding]:
    """审计事项数据字典门禁。字典没条目时一律不评——文本未到手不能变成全项目报错，
    但一旦有条目，引用错号、扩展无说明、分类未声明都必须硬拦（规格 2026-10-28 §6）。"""
    root = Path(root)
    findings: list[Finding] = []
    entries, problems = lib.load_item_dict(root)
    if not entries:
        return findings
    for msg in problems:
        bad = "重复" in msg
        findings.append(Finding(
            "ERROR", "DICT_ID_DUPLICATE" if bad else "DICT_ID_MALFORMED", msg,
            lib.DICT_DIR,
            "条目号须为 DS-0001 形式且跨版本全局唯一；经 dictionary.py 修，勿手改 CSV"))
    index = {k: v for k, v in lib.dict_index(root).items()}
    declared = lib.declared_categories(root)
    if declared:      # 类别登记表为空时不评：那等于要求使用者先有一张表，属误阻断
        for row in entries:
            cat = (row.get("业务分类") or "").strip()
            if cat and cat not in declared:
                findings.append(Finding(
                    "ERROR", "DICT_CATEGORY_UNDECLARED",
                    f"字典条目 {row.get('条目号')} 的业务分类「{cat}」未在类别登记声明",
                    row.get("条目号", ""),
                    "dictionary.py add --新增分类 --分类说明 …（新增分类要写明归属与理由）"))
    for row in _issues(root, code):
        cited = (row.get("字典条目") or "").strip()
        if not cited:
            continue
        entry = index.get(cited)
        if entry is None:
            findings.append(Finding(
                "ERROR", "DICT_ENTRY_UNKNOWN",
                f"问题 {row.get('问题编号')} 引用的字典条目 {cited} 在任何版本里都不存在",
                cited, "核对 dictionary.py lookup 给出的条目号，或清空该引用列"))
            continue
        status = (entry.get("核验状态") or "").strip()
        if status == "本局扩展" and not (entry.get("扩展说明") or "").strip():
            findings.append(Finding(
                "ERROR", "DICT_EXT_UNEXPLAINED",
                f"问题 {row.get('问题编号')} 引用的 {cited} 是本局扩展事项却没写扩展说明",
                cited, "审办计发〔2010〕131号要求扩展事项\u201c加以说明\u201d，补 扩展说明"))
        entered = bool((row.get("报告编号") or "").strip()) or \
            (row.get("流转状态") or "").strip() == "定稿"
        if status == "网络转录待核" and entered:
            findings.append(Finding(
                "WARN", "DICT_UNVERIFIED_CITED",
                f"问题 {row.get('问题编号')} 已进入对外文书，但引用的 {cited} 只来自"
                f"网络副本、未经正式文本核验",
                cited, "换成 署字典转录/本局口径 条目，或先取得正式文本再 import"))
    return findings


def _enum_violations(row: dict, header: list[str]) -> list[tuple]:
    """一行的越域枚举字段：字段集 = ENUMS 与该表表头的交集，动态取，不抄名单。

    为什么必须硬拦：所有档位判据都是等值比较，值域外的写法不落在任何一档上，
    于是该行既不要求决定书也不要求处罚文书、既不触发整改码也不触发归档码——
    静默放行而不是报错。`ledger.py` 写入端本来就按同一交集校验，
    本函数补的是它管不到的那一半：手改 CSV 与外部工具写入。
    """
    out = []
    for col, allowed in sorted(lib.ENUMS.items()):
        if col not in header:
            continue
        value = (row.get(col) or "").strip()
        if value and value not in allowed:
            out.append((col, value, allowed))
    return out


def run_invariant_gates(root, code) -> list[Finding]:
    """阶段无关的台账不变量检查。

    这两条原先分别挂在 实施 与 整改 分支上：项目一旦推进阶段，
    "依据全文状态=缺失"和"定稿问题没有整改要求或到期日"就不再被任何码检查，
    属于随阶段推进而消失的静默放行。改为每次 run_stage_gates 都跑。
    """
    root = Path(root)
    findings: list[Finding] = run_dict_gates(root, code)
    for row in _issues(root, code):
        if row.get("依据全文状态", "") == "缺失":
            findings.append(Finding(
                "ERROR", "REG_STATUS_MISSING",
                f"问题 {row.get('问题编号')} 依据全文状态为缺失",
                row.get("依据法规", ""),
                "把条文全文放入 _系统/法规库/ 并更新状态"))
        if row.get("流转状态") == "定稿" and \
                (not row.get("整改要求", "").strip() or
                 not row.get("整改到期日", "").strip()):
            findings.append(Finding(
                "ERROR", "REMEDY_PLAN_MISSING",
                f"已定稿问题 {row.get('问题编号')} 无整改要求或无到期日",
                row.get("问题编号", ""), "定稿问题必须挂整改要求与到期日"))
        # 档位判据全是等值比较：处理方式拼成"审计出罚"就既不要求审计决定书
        # 也不要求处罚决定书，等于这条问题没有任何文书出口——值域外的值必须
        # 硬拦，而不是静默当成"无需文书"。写入端 ledger.py 挡得住，手改 CSV 挡不住。
        for col, value, allowed in _enum_violations(row, lib.ISSUE_HEADER):
            findings.append(Finding(
                "ERROR", "ENUM_VALUE_INVALID",
                f"问题 {row.get('问题编号')} 的 {col} 取值「{value}」不在值域内"
                f"（合法：{'／'.join(allowed)}）", row.get("问题编号", ""),
                "按值域改回合法档位：用 ledger.py update --kind issue 重写该字段，"
                "别手改 CSV；确实需要新档位的先扩 audit_lib.ENUMS 并补对应门禁"))
    for it in ld.query_item(root, code):
        for col, value, allowed in _enum_violations(it, lib.ITEM_HEADER):
            findings.append(Finding(
                "ERROR", "ENUM_VALUE_INVALID",
                f"事项 {it.get('事项编号')} 的 {col} 取值「{value}」不在值域内"
                f"（合法：{'／'.join(allowed)}）", it.get("事项编号", ""),
                "用 ledger.py update --kind item 重写该字段；"
                "完成状态写错会让事项进度与实施方案对照失真"))
    prow = _ledger_row(root, code)
    if prow:
        for col, value, allowed in _enum_violations(prow, lib.PROJECT_HEADER):
            findings.append(Finding(
                "ERROR", "ENUM_VALUE_INVALID",
                f"项目行 {col} 取值「{value}」不在值域内"
                f"（合法：{'／'.join(allowed)}）", code,
                "用 ledger.py update --kind project 重写；"
                "尤其 阶段 一列写错会让不带 --stage 的全量校验走错分支，"
                "查的不是项目当前该查的那一节"))
    return findings


def _md_code_table(path: Path) -> dict:
    """取 md 表格里「编码 → 资料类别」的对应关系，列序按表头定位，不按位置猜。"""
    out: dict[str, str] = {}
    if not path.is_file():
        return out
    header = None
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        s = line.strip()
        if not s.startswith("|"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if header is None:
            if "编码" in cells and "资料类别" in cells:
                header = cells
            continue
        try:
            code = cells[header.index("编码")]
            name = cells[header.index("资料类别")]
        except (IndexError, ValueError):
            continue
        if re.fullmatch(r"\d{2}", code) and name:
            out[code] = name
    return out


def run_category_code_gates(root, code: str) -> list[Finding]:
    """通知书与台账的资料类别编码、类别名都要与本局编码表逐字一致。

    编码表由 bootstrap 从随包的 `类别编码.md` 播种成 `_系统\\资料类别编码.csv`；
    表不在（老根没重跑 bootstrap）时整段不评，与 DICT_EMPTY 同一套"资产不在就不评"，
    免得把"没播种"报成"文书写错"。
    """
    findings: list[Finding] = []
    authority = {r["编码"]: r["资料类别"] for r in
                 lib.read_csv(Path(root) / "_系统" / lib.DATA_CATEGORY_HEADER_FILE)}
    if not authority:
        return findings
    prep = _prep_dir(root, code)
    for label, name in (("提供资料通知书", "提供资料通知书.md"), ("资料交接台账", "资料交接台账.md")):
        table = _md_code_table(prep / name)
        for c, cat in sorted(table.items()):
            if c not in authority:
                findings.append(Finding(
                    "ERROR", "CATEGORY_CODE_UNKNOWN",
                    f"{label} 用了类别编码 {c}，本局编码表没有这一号"
                    f"（现行为 {'、'.join(sorted(authority))}）", label,
                    "改用编码表里的号；确需新增类别，先改 `references\\data-requests\\类别编码.md` "
                    "并重跑 bootstrap 播种，别只在一份文书里自造"))
            elif authority[c] != cat:
                findings.append(Finding(
                    "ERROR", "CATEGORY_NAME_MISMATCH",
                    f"{label} 编码 {c} 写作「{cat}」，编码表是「{authority[c]}」", label,
                    "两边逐字对齐（含顿号与括注）；类别名不一致时催收与交接对不上，缺哪类看不出来"))
    return findings


def run_stage_gates(root, code: str, stage: str) -> list[Finding]:
    root = Path(root)
    proj = lib.project_dir(root, code)
    findings: list[Finding] = run_invariant_gates(root, code)
    rows = _issues(root, code)

    if stage == "准备":
        plans = sorted(_prep_dir(root, code).glob("审计实施方案*.md"))
        plan_ok = any(p.read_text(encoding="utf-8", errors="replace").strip()
                      for p in plans)
        if not plan_ok:
            findings.append(Finding(
                "ERROR", "PLAN_MISSING", "审计实施方案缺失或为空", "02_准备",
                "由 audit-prepare 起草实施方案并落成事项清单 SX 编号"))
        items = ld.query_item(root, code)
        if not items:
            findings.append(Finding(
                "ERROR", "ITEM_LIST_EMPTY", "事项清单为空", "事项清单.csv",
                "实施方案条目逐条录入 ledger.py add --kind item"))
        else:
            # 只查清单"非空"会被空洞条目绕过：条目存在但没写对应方案、目标、方法，
            # 等于实施方案与实际执行程序之间仍没有链，规格 §5 的回指要求落空。
            for it in items:
                blanks = [k for k in ("对应实施方案条目", "审计目标", "拟用审计方法")
                          if not it.get(k, "").strip()]
                if blanks:
                    findings.append(Finding(
                        "ERROR", "ITEM_FIELD_EMPTY",
                        f"事项 {it.get('事项编号')} 未填写 {blanks}",
                        it.get("事项编号", ""),
                        "ledger.py update --kind item --id <编号> --set 补齐，"
                        "每条事项须能回指实施方案条目"))
            # 字典有条目却一条都没挂：实施方案的重点是凭记忆写的，没有事项依据。
            # 只在 WARN 级——重点可以 legitimately 落在字典尚未覆盖的新事项上。
            if lib.dict_is_present(root) and not any(
                    (it.get("字典条目") or "").strip() for it in items):
                findings.append(Finding(
                    "WARN", "DICT_PLAN_UNCOVERED",
                    f"事项清单 {len(items)} 条均未挂审计事项字典条目",
                    "事项清单.csv",
                    "dictionary.py lookup 查事项名，dictionary.py plan 生成参照表"))
        notices = _notice_files(root, code)
        fieldwork = _as_date(_card_or_ledger(root, code, "进点日"))
        if not notices:
            findings.append(Finding(
                "ERROR", "NOTICE_MISSING", "审计通知书不存在", "02_准备",
                "由 audit-prepare 起草审计通知书"))
        for n in notices:
            meta, _ = _read_md(n)
            sent = _as_date(meta.get("送达日期", ""))
            if sent is None:
                findings.append(Finding(
                    "ERROR", "NOTICE_DATE_MISSING", f"{n.name} 无送达日期", n.name,
                    "在 md 头部元数据补 送达日期: YYYY-MM-DD"))
            elif fieldwork is None:
                # 进点日留空原先让整段三日送达检查静默跳过，等于留空即可规避法定程序检查
                findings.append(Finding(
                    "ERROR", "FIELDWORK_DATE_MISSING",
                    f"{n.name} 已有送达日期，但项目卡/台账的 进点日 为空或不可解析，"
                    "无法判定是否满足提前 3 日送达", code,
                    "在 00_项目信息.md 填 进点日：YYYY-MM-DD"))
            elif sent > fieldwork - timedelta(days=3):
                findings.append(Finding(
                    "ERROR", "NOTICE_TOO_LATE",
                    f"{n.name} 送达日 {sent} 晚于进点日 {fieldwork} 前 3 日", n.name,
                    "通知书须在进点日至少 3 日前送达"))
        if not sorted(_prep_dir(root, code).glob("*承诺书*.md")):
            findings.append(Finding(
                "ERROR", "COMMITMENT_MISSING", "被审计单位承诺书未收", "02_准备",
                "进点时收取承诺书并存档"))
        survey = sorted(_prep_dir(root, code).glob("审前调查*.md"))
        for s in survey:
            if "信息系统" not in s.read_text(encoding="utf-8", errors="replace"):
                findings.append(Finding(
                    "WARN", "SURVEY_INFO_MISSING", f"{s.name} 缺信息系统了解部分", s.name,
                    "补充被审计单位信息系统（财务/业务系统）了解情况"))
        findings += run_category_code_gates(root, code)

    elif stage == "实施":
        # 用 += 而不是 =：`findings = run_chain_gates(...)` 会把函数开头
        # seed 进去的阶段无关不变量整体覆盖掉，REG_STATUS_MISSING 与
        # REMEDY_PLAN_MISSING 就在实施阶段凭空消失。
        findings += run_chain_gates(root, code)

    elif stage == "报告":
        # 没有征求意见稿就没有"征求被审计单位意见"这道程序，必须阻断；
        # 原先只校验已有文书的字段，导致一份报告都没写的项目三阶段全过。
        draft = sorted((lib.project_dir(root, code) / "04_报告").glob("*征求意见稿*.md"))
        if not draft:
            findings.append(Finding(
                "ERROR", "DRAFT_DOC_MISSING", "审计报告征求意见稿不存在", "04_报告",
                "由 audit-report 起草征求意见稿并发出，征求意见是法定程序"))
        drafts = _draft_files(root, code)
        formals = _formal_files(root, code)
        for d in drafts:
            meta, _ = _read_md(d)
            if _as_date(meta.get("发出日期", "")) is None:
                findings.append(Finding(
                    "ERROR", "DRAFT_DATE_MISSING", f"{d.name} 缺发出日期", d.name,
                    "在 md 头部元数据补 发出日期: YYYY-MM-DD"))
        feedback = sorted(_report_dir(root, code).glob("*反馈意见*.md"))
        adoption = sorted(_report_dir(root, code).glob("*采纳说明*.md"))
        if feedback and not adoption:
            findings.append(Finding(
                "ERROR", "ADOPTION_NOTE_MISSING",
                "已收到反馈意见但缺采纳说明", "04_报告",
                "由 audit-report 起草采纳说明，逐条写明采纳/不采纳及理由"))
        # 规格 §5 把"采纳说明未逐条写明不采纳理由"列为报告阶段 WARN，此前无码实现。
        # 只写"不予采纳"四个字是审理环节最常被打回的地方。
        for a in adoption:
            for ln in a.read_text(encoding="utf-8", errors="replace").splitlines():
                if "不采纳" not in ln and "部分采纳" not in ln:
                    continue
                parts = ln.split("理由", 1)
                if len(parts) < 2 or len(parts[1].strip(" ：:｜|;；")) < 4:
                    findings.append(Finding(
                        "WARN", "ADOPTION_REASON_MISSING",
                        f"{a.name} 有表态未写明不采纳理由：{ln.strip()[:40]}", a.name,
                        "每条 不采纳/部分采纳 后写 `理由：…`，说明为何不采纳及其依据"))
        for f in drafts + formals:
            if not _has_review_block(f):
                findings.append(Finding(
                    "ERROR", "REVIEW_BLOCK_MISSING",
                    f"{f.name} 三级复核/审理区块不齐备", f.name,
                    "在文末补 ## 复核意见 / ## 审理意见 区块（复核人、日期、意见、修改情况）"))
            _, body = _read_md(f)
            wt_ids = {r.get("问题编号") for r in rows}
            for token in set(_WT_RE.findall(body)):
                if token not in wt_ids:
                    findings.append(Finding(
                        "ERROR", "REPORT_WT_UNMATCHED",
                        f"{f.name} 引用的 {token} 在问题台账中不存在", token,
                        "报告问题表述必须回指实际 WT 编号"))
        if formals:
            for row in rows:
                if row.get("流转状态", "") == "草拟":
                    findings.append(Finding(
                        "ERROR", "UNREVIEWED_ISSUE",
                        f"正式报告已存在但问题 {row.get('问题编号')} 流转状态仍为草拟",
                        row.get("问题编号", ""),
                        "逐级复核后更新 流转状态"))

    elif stage == "处理":
        decision_files = _decision_files(root, code)
        penalty_files = _penalty_files(root, code)
        transfer_files = _transfer_files(root, code)
        has_decision_issue = any(r.get("处理方式") == "审计决定" for r in rows)
        if has_decision_issue and not decision_files:
            findings.append(Finding(
                "ERROR", "DECISION_DOC_MISSING",
                "台账有审计决定处理方式的问题但决定书不存在", "04_报告",
                "由 audit-report 起草审计决定书"))
        has_penalty_issue = any(r.get("处理方式") == "审计处罚" for r in rows)
        if has_penalty_issue and not penalty_files:
            findings.append(Finding(
                "ERROR", "PENALTY_DOC_MISSING",
                "台账有审计处罚处理方式的问题但处罚决定书不存在", "04_报告",
                "由 audit-report 起草审计处罚决定书（官式题名"
                "「审计处罚决定书」，名里有即可被认）"))
        # 正向（选了处罚档却没出件）上面已拦；这里补反向：文书里冒出处罚字样，
        # 台账却没有处罚档——即"走错了文书轨道"。专项调查插件早就写了这句人工检查
        # （"出现没收／罚款字样，停下来确认是否走错了文书轨道"），但散文提醒没人执行，
        # 所以做成检查器。移送处理书豁免：那里的"罚款／没收"写的是有权机关将要作出的
        # 处罚，不是本机关的处罚档；这条豁免有可证伪的原则，不是图省事。
        if not has_penalty_issue:
            outward = _draft_files(root, code) + _formal_files(root, code) + decision_files
            for f in outward:
                hits = _penalty_wording(f.read_text(encoding="utf-8", errors="replace"))
                if hits:
                    findings.append(Finding(
                        "WARN", "PENALTY_WORDING_UNSORTED",
                        f"{f.name} 出现处罚字样（{'、'.join(hits)}）但台账没有"
                        f" 处理方式=审计处罚 的问题行", f.name,
                        "先确认这句话写的是谁的权限：本机关要处罚的，把对应问题行"
                        "改成审计处罚并出处罚决定书；转述其他机关已作出／将作出的处罚，"
                        "确认后保留即可"))
        # 救济途径告知这一条同时管决定书与处罚决定书：audit-report 的正文一直
        # 写着"处理处罚必须有…救济途径告知，否则报 DECISION_RELIEF_MISSING"，
        # 而实现只读 decision_files——处罚决定书是文档承诺了却没被检查的那一半。
        for d in decision_files + penalty_files:
            text = d.read_text(encoding="utf-8", errors="replace")
            if "行政复议" not in text or "诉讼" not in text:
                findings.append(Finding(
                    "ERROR", "DECISION_RELIEF_MISSING",
                    f"{d.name} 缺救济途径告知（行政复议与行政诉讼期限）", d.name,
                    "补写可依法申请行政复议或提起行政诉讼的期限告知"))
        for row in rows:
            wid = row.get("问题编号", "")
            if row.get("处理方式") == "审计决定":
                if not row.get("依据条款", "").strip():
                    findings.append(Finding(
                        "ERROR", "DECISION_BASIS_MISSING",
                        f"问题 {wid} 拟作审计决定但无依据条款", wid, "补定性依据条款"))
                # 原先此处有 DUAL_DISPOSITION（审计决定 + 报告编号非空 → WARN）。
                # 该判定本身错：按 §3.4 只有 不予处理/管理建议 才允许报告编号留空，
                # 于是每条正常填写的审计决定都必然命中；而同一问题既披露又作决定
                # 在国家审计里本就是正常做法。保留它只会训练用户忽略警告，故删除。
            if row.get("处理方式") == "移送处理":
                recipient_ok = False
                for t in transfer_files:
                    meta, body = _read_md(t)
                    if meta.get("移送对象") or "移送对象：" in body:
                        recipient_ok = True
                        break
                if not recipient_ok:
                    findings.append(Finding(
                        "ERROR", "TRANSFER_RECIPIENT_MISSING",
                        f"问题 {row.get('问题编号')} 移送处理但无移送对象",
                        row.get("问题编号", ""),
                        "移送处理书须写明移送对象（纪检监察/司法机关/主管部门）"))

    elif stage == "整改":
        for row in rows:
            wid = row.get("问题编号", "")
            # 整改要求/到期日的检查已上移为阶段无关的 run_invariant_gates
            if row.get("整改状态") == "已销号":
                p = row.get("佐证材料路径", "").strip()
                found, tried = lib.resolve_evidence(root, code, p)
                if found is None:
                    detail = "路径为空" if not p else "按业务根与项目目录两种基准都找不到：" + str(tried[-1])
                    findings.append(Finding(
                        "ERROR", "REMEDY_EVIDENCE_MISSING",
                        f"问题 {wid} 已销号但佐证材料缺失（{detail}）", wid,
                        "补佐证材料路径，材料必须实际存在（相对业务根或相对项目目录皆可）"))

    elif stage == "归档":
        proj_dir = lib.project_dir(root, code)
        catalog = proj_dir / "06_归档" / "卷内文件目录.md"
        listed: set[str] = set()
        if catalog.exists():
            text = catalog.read_text(encoding="utf-8", errors="replace")
            # 同一文件名常在“文件名称”与“备注路径”各出现一次；按唯一 token 报，
            # 否则一条缺件会重复两遍，真实案卷的 14 条里有一半是这种重复。
            for token in sorted(set(_DOC_TOKEN_RE.findall(text))):
                listed.add(token.lower())
                hits = [p for p in proj_dir.rglob(token) if p.is_file()]
                if not hits:
                    findings.append(Finding(
                        "ERROR", "ARCHIVE_MISMATCH",
                        f"卷内目录列出 {token} 但实际文件不存在", token,
                        "补件或从目录中删除该行"))
        else:
            findings.append(Finding(
                "ERROR", "ARCHIVE_MISMATCH", "卷内文件目录.md 不存在", "06_归档",
                "由 audit-archive 生成卷内目录"))
        archive_dir = proj_dir / "06_归档"
        if archive_dir.is_dir():
            # 用 rglob 与上面的 目录→文件 检查保持对称：原先 iterdir() 只看顶层，
            # 放进子目录的归档件对门禁不可见，等于"目录外文件"漏检。
            for f in sorted(archive_dir.rglob("*")):
                if not f.is_file() or f.name == "卷内文件目录.md" or \
                        f.name.startswith("结项小结"):
                    continue
                rel = str(f.relative_to(proj_dir)).replace("\\", "/").lower()
                if f.name.lower() not in listed and rel not in listed:
                    findings.append(Finding(
                        "ERROR", "ARCHIVE_MISMATCH",
                        f"归档目录中存在卷内目录之外的文件 {f.name}", f.name,
                        f"在卷内目录里补一行，文件名称要照实际文件名连扩展名一起写"
                        f"（{f.name}）；确实不该归档的移出 06_归档——"
                        f"目录只写名称不带扩展名是认不上的"))
        for row in rows:
            if row.get("整改状态") not in ("已销号", "持续跟踪"):
                findings.append(Finding(
                    "ERROR", "ARCHIVE_OPEN_ISSUE",
                    f"问题 {row.get('问题编号')} 整改状态为 {row.get('整改状态')}，未闭环",
                    row.get("问题编号", ""),
                    "归档前所有问题须 已销号 或 持续跟踪（有理由）"))
        # 整改结果报告：有官方骨架却没有一处门禁要求它，归档时最容易缺。
        # 只在真有闭环（已销号/持续跟踪）的问题时才要求——全未整改的项目被这条
        # 逼出报告，等于逼一份空报告，那是假文书。
        closed = [r.get("问题编号", "") for r in rows
                  if r.get("整改状态") in ("已销号", "持续跟踪")]
        if closed and not _rectify_report_files(root, code):
            findings.append(Finding(
                "ERROR", "RECTIFY_REPORT_MISSING",
                f"问题 {'、'.join(closed)} 已 已销号/持续跟踪 但缺整改结果报告",
                "05_整改",
                "由 audit-remediation 出整改结果报告，落 05_整改\\整改结果报告.md"))
        if not sorted(archive_dir.glob("结项小结*.md")):
            findings.append(Finding(
                "WARN", "CLOSEOUT_MISSING", "结项小结缺失", "06_归档",
                "由 audit-archive 撰写结项小结"))
        # 归档不只是“目录对得上”：程序文书缺缺，目录再对也不能定版。
        # 只报 WARN，因为个别项目可能依法不适用某类文书，由质量自查说明。
        missing_proc = _archive_proc_missing(root, code, rows)
        if missing_proc:
            findings.append(Finding(
                "WARN", "ARCHIVE_PROC_MISSING",
                "未检索到程序文书：" + "、".join(missing_proc) +
                "；如本项目不适用，请在质量自查中说明",
                "06_归档", "补齐或逐项说明"))
    elif stage not in STAGE_GATED:
        # 没有门禁分支的阶段若静默返回空表，退出码 0 会被读成"这一阶段可以通过"，
        # 属于假通过。宁可显式报错，让技能去补分支或改用已实现阶段。
        findings.append(Finding(
            "ERROR", "STAGE_NO_GATE",
            f"阶段「{stage}」没有实现任何门禁，无法判定可否推进", stage,
            "该阶段无校验规则；请回到已实现阶段（准备/实施/报告/处理/整改/归档）"))

    return findings


# ---------------------------------------------------------------- 时限
def run_deadline_gates(root, code: str, today=None) -> list[Finding]:
    root = Path(root)
    today_d = _as_date(today) or date.today()
    findings: list[Finding] = []
    feedback_files = sorted(_report_dir(root, code).glob("*反馈意见*.md"))
    for d in _draft_files(root, code):
        meta, _ = _read_md(d)
        sent = _as_date(meta.get("发出日期", ""))
        due = _as_date(meta.get("反馈期限", ""))
        if sent is None:
            continue
        if meta.get("视为无异议", "") == "是" or feedback_files:
            continue
        # 期限口径：md 声明了 反馈期限 就以声明为准（文书上写的是哪一天就是哪一天，
        # 本局取证单材料里 5 个工作日与 10 个工作日两种写法都有）；没声明的按 10 日反馈期
        # 计——该日数出自审计法关于征求意见稿反馈期的规定，本地法规库暂无全文，口径以
        # references/workflow-gates.md 的说明为准，不得在别处另抄一份。
        limit = due if due is not None else sent + timedelta(days=10)
        basis = f"反馈期限 {due}" if due is not None else f"发出日 {sent} 起 10 日"
        if today_d > limit:
            findings.append(Finding(
                "ERROR", "FEEDBACK_OVERDUE",
                f"{d.name} {basis} 已过，既无反馈意见记录也未标注视为无异议",
                d.name, "收到反馈的登记反馈文件并起草采纳说明；确未反馈的，"
                        "在征求意见稿元数据中如实标注 视为无异议: 是 并附送达与到期依据；"
                        "文书上另有期限的，补 反馈期限: YYYY-MM-DD 按实际口径判"))
    for row in _issues(root, code):
        due = _as_date(row.get("整改到期日", ""))
        if due and due < today_d and row.get("整改状态") in ("未整改", "整改中"):
            findings.append(Finding(
                "WARN", "REMEDY_OVERDUE",
                f"问题 {row.get('问题编号')} 整改到期日 {due} 已过，状态仍为{row.get('整改状态')}",
                row.get("问题编号", ""), "更新整改进展或说明持续跟踪理由"))
    return findings


# ---------------------------------------------------------------- 越权联网
def run_offline_gate(root, code: str) -> list[Finding]:
    root = Path(root)
    findings: list[Finding] = []
    authorized = _card_or_ledger(root, code, "联网授权") or "否"
    if authorized == "否":
        for row in _issues(root, code):
            if row.get("依据来源", "") == "联网核对":
                findings.append(Finding(
                    "ERROR", "UNAUTHORIZED_ONLINE_SOURCE",
                    f"问题 {row.get('问题编号')} 依据来源=联网核对，但项目卡联网授权=否",
                    row.get("问题编号", ""),
                    "项目卡未授权联网：把条文放入 _系统/法规库/ 并改 依据来源=本地法规库，"
                    "或先修改项目卡并说明理由"))
    return findings


def run_all(root, code: str, today=None) -> list[Finding]:
    root = Path(root)
    ledger_stage = _ledger_row(root, code).get("阶段", "") or "准备"
    card_stage = _parse_card(root, code).get("当前阶段", "")
    stage = ledger_stage
    findings = run_chain_gates(root, code)
    findings += run_stage_gates(root, code, stage) if stage in lib.STAGES else []
    if card_stage and card_stage != ledger_stage:
        findings.append(Finding(
            "WARN", "PROJECT_CARD_STAGE_STALE",
            f"卡片里「当前阶段：{card_stage}」与项目台账里「阶段：{ledger_stage}」不一致",
            "00_项目信息.md",
            "卡片是人工文书，请由人改写它（引擎不代写）；阶段以项目台账为准",
            project=code))
    findings += run_deadline_gates(root, code, today=today)
    findings += run_offline_gate(root, code)
    return findings


# ---------------------------------------------------------------- 索引
def build_index(root, code: str, today=None) -> str:
    root = Path(root)
    proj = lib.project_dir(root, code)
    stage = _ledger_row(root, code).get("阶段", "")
    findings = run_all(root, code, today=today)
    rows = _issues(root, code)
    items = ld.query_item(root, code)

    def count(col: str) -> dict:
        out: dict[str, int] = {}
        key = {"整改": "整改状态", "流转": "流转状态", "完成": "完成状态"}[col]
        for r in rows if col in ("整改", "流转") else items:
            v = r.get(key, "") or "（空）"
            out[v] = out.get(v, 0) + 1
        return out

    # 先把六个阶段分支各跑一遍再拼表：表里的行数与表头计数必须同口径。
    # 上一版表头直接取 run_all 的计数，于是出现过"表头 ERROR：0"而下面列出
    # 三条未来阶段的 ERROR——读的人会把表头当成"这个项目不缺东西"。
    stage_rows: list[tuple[str, Finding]] = []
    seen = {(f.code, f.ref, f.message) for f in findings}
    for st in ("准备", "实施", "报告", "处理", "整改", "归档"):
        for f in run_stage_gates(root, code, st):
            if (f.code, f.ref, f.message) in seen:
                continue          # 当前阶段那遍已经列过，不重复占行
            seen.add((f.code, f.ref, f.message))
            stage_rows.append((st, f))
    displayed = [("当前", f) for f in findings] + stage_rows
    lines = ["> 本文件由 check_project.py 生成，请勿手改", "",
             f"# 项目索引 {code}", "",
             f"- 生成时间：{datetime.now():%Y-%m-%d %H:%M:%S}",
             f"- 当前阶段：{stage or '（未设置）'}",
             f"- 全部阶段 ERROR：{sum(1 for _, f in displayed if f.level == 'ERROR')}，"
             f"WARN：{sum(1 for _, f in displayed if f.level == 'WARN')}"
             "（含尚未走到的阶段，推进前该看这一行）",
             f"- 当前阶段范围内 ERROR：{sum(1 for f in findings if f.level == 'ERROR')}，"
             f"WARN：{sum(1 for f in findings if f.level == 'WARN')}",
             "", "## 各阶段缺失项", "",
             "> 这一节逐阶段跑一遍六个分支（`run_stage_gates`），所以看得到"
             "还没走到的阶段缺什么；表里\"阶段\"列指缺项属于哪一节的分支，"
             "标\"当前\"的行来自不带 `--stage` 的全量校验（含阶段无关不变量、时限与越权检查）。", ""]
    lines += ["| 阶段 | 级别 | Code | 涉及编号 | 说明 | 修复动作 |",
              "|---|---|---|---|---|---|"]
    for st, f in displayed:
        lines.append(f"| {st} | {f.level} | {f.code} | {f.ref} | {f.message} | {f.fix} |")
    if not displayed:
        lines.append("| — | — | — | 全部通过 | — |")
    lines += ["", "## 台账统计", "",
              f"- 事项：{len(items)}；问题：{len(rows)}",
              "- 整改状态分布：" + ("、".join(f"{k} {v} 项" for k, v in count("整改").items()) or "（无）"),
              "- 流转状态分布：" + ("、".join(f"{k} {v} 项" for k, v in count("流转").items()) or "（无）"),
              "- 事项完成状态分布：" + ("、".join(f"{k} {v} 项" for k, v in count("完成").items()) or "（无）"),
              # 处理阶段最该看的一张数：几条要出决定书、几条要出处罚决定书、几条移送。
              "- 处理方式分布：" + ("、".join(
                  f"{r.get('处理方式') or '（空）'} {sum(1 for x in rows if (x.get('处理方式') or '') == (r.get('处理方式') or ''))} 项"
                  for r in sorted({(x.get('处理方式') or ''): x for x in rows}.values())) or "（无）"),
              "", "## 程序性时限", ""]
    card = _parse_card(root, code)
    lines.append(f"- 进点日：{card.get('进点日') or '（未填）'}")
    lines.append(f"- 报告日：{card.get('报告日') or '（未填）'}")
    lines.append(f"- 整改到期日：{card.get('整改到期日') or '（未填）'}")
    # 规格 §5 说三处程序性时限都要在索引里列出；反馈期限写在征求意见稿的
    # 元数据里、不在项目卡上，以前只到这儿就没列，读索引的人看不到哪天要反馈。
    sent_list, due_list = [], []
    for n in _notice_files(root, code):
        meta, _ = _read_md(n)
        if meta.get("送达日期"):
            sent_list.append(f"{n.stem}→{meta.get('送达日期')}")
    for d in _draft_files(root, code):
        meta, _ = _read_md(d)
        for key, bucket in (("发出日期", sent_list), ("反馈期限", due_list)):
            if meta.get(key):
                bucket.append(f"{d.stem}→{meta.get(key)}")
        if meta.get("视为无异议"):
            lines.append(f"- 征求意见稿视为无异议标注：{d.stem}＝{meta.get('视为无异议')}")
    lines.append(f"- 通知书送达／征求意见稿发出：{'、'.join(sent_list) or '（未填）'}")
    lines.append(f"- 反馈期限（文书上写明的到期日）：{'、'.join(due_list) or '（未声明，按发出日起 10 日判）'}")
    lines.append("- 整改到期日逐条：" + ("、".join(
        f"{r.get('问题编号')}＝{r.get('整改到期日')}"
        for r in rows if r.get("整改到期日")) or "（无）"))
    overdue = [f for f in findings if f.code in ("FEEDBACK_OVERDUE", "REMEDY_OVERDUE")]
    lines.append("")
    lines.append("## 临期与超期事项")
    lines.append("")
    if overdue:
        for f in overdue:
            lines.append(f"- [{f.level}] {f.message}")
    else:
        lines.append("- 无")
    lines.append("")
    lines.append("> 涉密字段：本索引只记录编号、阶段与结果，不抄录问题事实全文。")
    return "\n".join(lines)


# ---------------------------------------------------------------- 报告与 CLI
def format_report(findings, target: str = "", stage: str = None,
                  projects=None) -> str:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    scope = f"- 项目：{target}"
    if projects is not None and len(projects) > 1:
        scope = f"- 项目：{target}（{len(projects)} 个：{'、'.join(projects)}）"
    with_project = any(getattr(f, "project", "") for f in findings)
    head = ["| 级别 | 项目 | Code | 涉及编号 | 说明 | 修复动作 |",
            "|---|---|---|---|---|---|"] if with_project else \
           ["| 级别 | Code | 涉及编号 | 说明 | 修复动作 |",
            "|---|---|---|---|---|"]
    lines = [f"# 门禁校验报告 {target}",
             "",
             f"- 生成时间：{now}",
             scope,
             f"- 阶段：{stage or '全部'}",
             f"- ERROR：{sum(1 for f in findings if f.level == 'ERROR')}"
             f"，WARN：{sum(1 for f in findings if f.level == 'WARN')}",
             "",
             head[0],
             head[1]]
    for f in findings:
        if with_project:
            lines.append(f"| {f.level} | {f.project or '—'} | {f.code} | "
                         f"{f.ref} | {f.message} | {f.fix} |")
        else:
            lines.append(f"| {f.level} | {f.code} | {f.ref} | {f.message} | {f.fix} |")
    if not findings:
        # 空表时 with_project 必为假（any([]) 为假），走无项目列的五列行
        lines.append("| — | — | — | 全部通过 | — |")
    lines.append("")
    lines.append("> 涉密字段：本报告只记录编号、阶段与结果，不抄录问题事实全文。")
    return "\n".join(lines)


def build_archive_catalog(project_dir: Path, today: str | None = None,
                          files_from=None, includes=None) -> str:
    """按 06_归档 与显式清单生成卷内文件目录。

    只做编目，不复制、不补件、不改文件名；缺件仍由 `check --stage 归档` 报。
    `--files-from` 的清单行与 `--include` 的 glob 都相对项目目录；
    清单里不存在的路径仍写入目录并标“缺失”，让门禁把它报出来，而不是静默丢掉。
    """
    project_dir = Path(project_dir)
    root_resolved = project_dir.resolve()
    archive_dir = project_dir / "06_归档"
    archive_dir.mkdir(parents=True, exist_ok=True)
    entries: list[tuple[Path, bool]] = []
    seen: set[Path] = set()

    def add(p: Path) -> None:
        p = Path(p)
        resolved = p.resolve()
        try:
            resolved.relative_to(root_resolved)
        except ValueError as exc:
            raise ValueError(f"卷内目录只能收项目目录内的文件：{p}") from exc
        if resolved in seen:
            return
        if resolved == (archive_dir / "卷内文件目录.md").resolve():
            return
        if p.exists() and not p.is_file():
            raise ValueError(f"不是文件，不能编目：{p}")
        seen.add(resolved)
        entries.append((p, p.is_file()))

    for f in sorted(archive_dir.rglob("*")):
        if f.is_file() and f.name != "卷内文件目录.md":
            add(f)

    if files_from:
        list_path = Path(files_from)
        if not list_path.is_file():
            raise ValueError(f"--files-from 文件不存在：{list_path}")
        for line in list_path.read_text(encoding="utf-8").splitlines():
            item = line.strip()
            if not item or item.startswith("#"):
                continue
            add(project_dir / item if not Path(item).is_absolute() else Path(item))

    for pattern in includes or []:
        for f in sorted(project_dir.glob(pattern)):
            if f.is_file():
                add(f)

    day = today or datetime.now().strftime("%Y-%m-%d")
    lines = [
        "# 卷内文件目录",
        "",
        "> 本文件由 `python -m auditengine check --stage 归档 --write-catalog` 生成，请勿手改。",
        f"> 生成日期：{day}；件数：{len(entries)}。",
        "",
        "| 序号 | 文件名称 | 形成日期 | 份数 | 页数 | 备注 |",
        "|---|---|---|---|---|---|",
    ]
    for i, (f, exists) in enumerate(entries, 1):
        rel = str(f.resolve().relative_to(root_resolved)).replace("\\", "/")
        if exists:
            date = datetime.fromtimestamp(f.stat().st_mtime).strftime("%Y-%m-%d")
            pages = "电子件"
            note = rel
        else:
            date = pages = "—"
            note = f"缺失（编目时未找到）：{rel}"
        lines.append(f"| {i} | {f.name.replace('|', '\\|')} | {date} | 1 | {pages} | {note} |")
    return "\n".join(lines) + "\n"


def _archive_proc_missing(root: Path, code: str, rows: list[dict]) -> list[str]:
    """归档阶段的核心程序文书缺件提示；只提示，不阻断。"""
    proj = lib.project_dir(root, code)
    prep = proj / "02_准备"
    report = proj / "04_报告"

    def has(base: Path, *patterns: str) -> bool:
        # 真实案卷的实施方案未必在 02_准备（本案在 03_参考资料与模板）；
        # 但模板/参考件不能算交付，所以按文件名排掉这三类字样。
        return any(f.is_file() and not any(x in f.name for x in ("模板", "参考", "样例"))
                   for p in patterns for f in base.rglob(p))

    missing: list[str] = []
    if not has(prep, "审计通知书*"):
        missing.append("审计通知书")
    if not has(prep, "被审计单位承诺书*", "*承诺书*"):
        missing.append("被审计单位承诺书")
    if not has(proj, "*实施方案*"):
        missing.append("审计实施方案")
    drafts = list(report.glob("审计报告征求意见稿*"))
    if not drafts:
        missing.append("审计报告征求意见稿")
    else:
        text = "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in drafts)
        if "视为无异议" not in text:
            if not has(report, "反馈意见*", "*反馈*"):
                missing.append("反馈意见")
            if not has(report, "采纳说明*", "*采纳*"):
                missing.append("采纳说明")
    if any((r.get("处理方式") or "").strip() == "审计决定" for r in rows):
        if not has(report, "审计决定书*"):
            missing.append("审计决定书")
    if any((r.get("处理方式") or "").strip() == "移送处理" for r in rows):
        if not has(report, "移送处理书*"):
            missing.append("移送处理书")
    return missing


def _write_report(root: Path, target: str, findings, stage: str = None,
                  projects=None) -> Path:
    log_dir = root / "_系统" / "日志"
    log_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    # 文件名带阶段：同一分钟里先跑 --stage 准备、再跑全量，两份报告只差几十字节
    # 且都不说明范围，基线就再也对不上了（本机真踩过）。
    tag = f"{target}_{stage}" if stage else target
    path = log_dir / f"门禁_{tag}_{ts}.md"
    path.write_text(format_report(findings, target, stage, projects), encoding="utf-8")
    return path


def _iter_project_codes(root: Path) -> list[str]:
    rows = lib.read_csv(root / "_系统" / "项目台账.csv", lib.PROJECT_HEADER)
    return [r["项目编号"] for r in rows if r.get("项目编号")]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="audit gate checker")
    parser.add_argument("--root", default=None)
    parser.add_argument("--project", default=None)
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--stage", default=None, choices=lib.STAGES)
    parser.add_argument("--index", action="store_true",
                        help="(re)generate 索引.md in each project dir")
    parser.add_argument("--write-catalog", action="store_true",
                        help="(re)generate 卷内文件目录.md from 06_归档 (requires --stage 归档)")
    parser.add_argument("--files-from", default=None,
                        help="编目清单：每行一个项目内相对路径；缺失项也入目录并标缺失")
    parser.add_argument("--include", action="append", default=[],
                        help="追加编目的项目内 glob，可重复，例如 07_审计文书/**/*.xlsx")
    args = parser.parse_args(argv)
    if args.write_catalog and args.stage != "归档":
        parser.error("--write-catalog 只能与 --stage 归档 一起使用")
    if (args.files_from or args.include) and not args.write_catalog:
        parser.error("--files-from/--include 只能与 --write-catalog 一起使用")
    try:
        root = lib.resolve_root(args.root)
        if args.project and not args.all:
            codes = [args.project]
        else:
            codes = _iter_project_codes(root)
        all_findings: list[Finding] = []
        for code in codes:
            if args.stage:
                if args.write_catalog:
                    proj = lib.project_dir(root, code)
                    (proj / "06_归档").mkdir(parents=True, exist_ok=True)
                    (proj / "06_归档" / "卷内文件目录.md").write_text(
                        build_archive_catalog(proj, files_from=args.files_from,
                                              includes=args.include), encoding="utf-8")
                found = run_stage_gates(root, code, args.stage)
            else:
                found = run_all(root, code)
            for f in found:
                f.project = code
            all_findings.extend(found)
            if args.index:
                idx = build_index(root, code)
                (lib.project_dir(root, code) / "索引.md").write_text(
                    idx, encoding="utf-8")
        _write_report(root, args.project or "all", all_findings,
                      stage=args.stage, projects=codes)
        lib.log(root, f"check_project 完成 target={args.project or 'ALL'} "
                      f"stage={args.stage or 'ALL'} findings={len(all_findings)}")
        ne = sum(1 for f in all_findings if f.level == "ERROR")
        nw = sum(1 for f in all_findings if f.level == "WARN")
        print(f"gates ERROR={ne} WARN={nw} scope={len(codes)} "
              f"stage={_ascii(args.stage or 'ALL')}")
        return exit_code(all_findings)
    except lib.RootMissing as exc:
        p = lib.report_error(exc, args.root)
        print(f"error: business root missing; detail={p.name}", file=sys.stderr)
        return 3
    except (ValueError, lib.HeaderError) as exc:
        p = lib.report_error(exc, args.root)
        print(f"error: rejected; detail={p.name}", file=sys.stderr)
        # 项目编号打错、表头被外部编辑改坏都是输入错（退出码表里的 4），
        # 不是"跑通了但有 WARN"（1）——回 1 会让自动化以为校验做完了。
        return 4


if __name__ == "__main__":
    sys.exit(main())
