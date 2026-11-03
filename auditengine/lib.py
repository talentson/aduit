# -*- coding: utf-8 -*-
"""国家审计技能的唯一常量与 IO 层。值域只在此处定义。"""
from __future__ import annotations
import csv, hashlib, os, re
from pathlib import Path

DEFAULT_ROOT = r"D:\审计业务"
SUBDIRS = ["_系统", "_系统/法规库", "_系统/模板", "_系统/日志"]
STAGE_DIRS = ["01_计划立项", "02_准备", "03_实施", "03_实施/证据", "03_实施/底稿",
              "03_实施/数据分析", "04_报告", "05_整改", "06_归档"]

STAGES = ["计划", "准备", "实施", "报告", "处理", "整改", "归档", "结项"]
AUDIT_TYPES = ["预算执行审计", "经济责任审计", "政府投资审计", "专项审计调查",
               "政策落实跟踪审计", "国有企业审计", "自然资源资产离任审计", "其他"]
TYPE_SHORT = {"预算执行审计": "预算执行", "经济责任审计": "经责", "政府投资审计": "投资",
              "专项审计调查": "调查", "政策落实跟踪审计": "跟踪",
              "国有企业审计": "国企", "自然资源资产离任审计": "资源", "其他": "其他"}
RESPONSIBILITY_ALLOWED_TYPES = {"经济责任审计"}

ID_PREFIX = {"事项": "SX", "底稿": "DG", "证据": "ZJ", "问题": "WT", "报告": "BG"}

PROJECT_HEADER = ["项目编号", "项目名称", "被审计单位", "审计类型", "审计方式", "年度",
                  "阶段", "联网授权", "密级", "审计组长", "主审", "成员", "立项日期",
                  "进点日", "报告日", "整改到期日", "项目目录", "状态"]
ITEM_HEADER = ["事项编号", "事项名称", "对应实施方案条目", "审计目标", "拟用审计方法",
               "责任人", "完成状态", "字典条目"]
ISSUE_HEADER = ["问题编号", "来源事项", "所属区域", "项目名称", "实施机构", "责任单位",
                "问题标题", "事实描述", "事实描述（初稿）", "涉及金额", "涉及期间",
                "问题大类", "问题类型", "风险等级", "问题类别", "分析维度", "业务阶段",
                "行为时点", "依据法规", "依据条款", "依据全文状态", "依据来源",
                "底稿编号", "证据编号", "穿透分析", "本质发现", "制度建议",
                "责任类型", "报告编号", "处理方式", "整改要求",
                "整改到期日", "整改状态", "销号日期", "佐证材料路径", "流转状态",
                "复核留痕路径", "字典条目"]

# 证据明细台账：一行一件证据。此前问题行只有一个 证据编号 字符串，
# 而实务里证据是独立一张明细表（含三标注、取证方式、来源、完整性），
# 一张底稿对应多件证据，链子必须落在表上而不是落在一个字段里。
EVIDENCE_HEADER = ["证据编号", "问题编号", "底稿编号", "证据序号", "证据名称",
                   "证据分类", "附件类型", "三标注", "关键数据", "证明事项",
                   "取证方式", "证据来源", "文件路径", "完整性", "针对性",
                   "取得时间"]

# --------------------------------------------------------------- 审计事项数据字典
# 表头常量在此唯一持有，文档与技能只给指针不复制列名（与上面三张台账同一纪律）。
DICT_DIR = "_系统/数据字典"
ITEM_DICT_HEADER = ["条目号", "专业审计", "专业审计细分", "业务分类", "审计事项",
                    "事项说明", "核验状态", "来源文号", "来源文件", "源文件SHA256",
                    "接收时间", "扩展说明", "备注"]
CATEGORY_HEADER = ["类别号", "层级", "名称", "上级名称", "核验状态",
                   "来源文件", "源文件SHA256", "说明"]
AUX_HEADER = ["词表", "取值", "层级说明", "核验状态", "来源文件", "源文件SHA256"]
DATA_CATEGORY_HEADER = ["编码", "资料类别"]
DATA_CATEGORY_HEADER_FILE = "资料类别编码.csv"
ITEM_DICT_GLOB = "事项字典_*.csv"

# ------------------------------------------------------------------ 外部参考知识库
# 审技知识库（博客抓取归档）的位置。**只是线索源，不是依据权威**：
# 里面的条文都是 2021 年版转载摘录，find_basis 因此只输出"法规名＋文号＋条号＋出处"，
# 绝不回传条文原文——与"技能不内置法条原文"是同一条纪律的两面。
KB_DIR = "_知识库/审技笔记"
KB_WIZARD_SUBDIR = "40_向导企业审计/按主题"
KB_WIZARD_INDEX = "40_向导企业审计/00_主题索引.csv"
KB_BASIS_CSV = "00_索引/问题-依据对.csv"
KB_CASE_CSV = "00_索引/案例库.csv"

ENUMS = {
    "审计类型": AUDIT_TYPES,
    "审计方式": ["现场", "非现场", "混合"],
    "阶段": STAGES,
    "联网授权": ["是", "否"],
    "密级": ["公开", "内部", "秘密"],
    "状态": ["在办", "暂停", "结项"],
    "问题类别": ["违反财政财务制度", "违反中央八项规定精神", "履职不到位", "管理不规范",
                 "损失浪费", "资产不实", "数据不实", "体制机制制度缺陷", "违纪违法线索", "其他"],
    "依据全文状态": ["有全文", "仅索引", "缺失"],
    "依据来源": ["本地法规库", "联网核对", "待补"],
    "责任类型": ["直接责任", "主管责任", "领导责任", "不适用"],
    "处理方式": ["报告披露", "审计决定", "审计处罚", "移送处理", "管理建议", "不予处理"],
    "整改状态": ["未整改", "整改中", "部分整改", "已销号", "持续跟踪"],
    "流转状态": ["草拟", "组长复核", "部门复核", "审理", "定稿"],
    "完成状态": ["未开展", "进行中", "已完成", "已取消"],
    # 只对实测封闭的字段设枚举。问题大类、问题类型、业务阶段、分析维度、
    # 证据分类、取证方式、证据来源等在实务中是各项目的开放词表
    # （实测同一项目内 取证方式 就有 14 种写法、证据来源 35 种且混有文件路径），
    # 强行做成全局枚举只会造出一个没人用的假标准；这些字段由门禁要求"非空"。
    "完整性": ["完整", "部分", "缺失"],
    # 字典条目的溯源状态：决定它能不能用于对外文书（规格 2026-10-28 §3）。
    "核验状态": ["署字典转录", "网络转录待核", "本局口径", "本局扩展"],
    "类别层级": ["专业审计", "专业审计细分", "业务分类"],
}

_ID_RE = re.compile(r"^(?P<prefix>[A-Z]{2})-(?P<num>\d{3})$")
_CODE_RE = re.compile(r"^\d{4}-\d{3}$")


class RootMissing(Exception):
    """业务盘未挂载。禁止退回到其他位置建树。"""


class HeaderError(Exception):
    """台账表头缺失、多列或顺序被改动。"""


def default_root() -> Path:
    """没给 `--root` 时业务根取哪：`AUDIT_ROOT` > `DEFAULT_ROOT`。只在此处定义。

    重构 M2-① 的收敛点。技能侧原本两套口径并存——standards 这边用
    `--root` + `DEFAULT_ROOT` 常量，`audit-drawing-review` 那三个脚本读
    `os.environ.get("AUDIT_ROOT")`（`clause_index.py:9` / `std_ocr.py:15` /
    `table_recover.py:9`），于是"同一台机器上两个脚本以为根在哪"可以给出不同答案，
    而写错边的产物会静静落在另一个盘里。优先级固定成一条，环境变量退场留到 M6
    把 drawing 侧接进包时一并做。
    """
    return Path(os.environ.get("AUDIT_ROOT") or DEFAULT_ROOT)


def resolve_root(override: str | None = None) -> Path:
    """命令行 > 环境变量 > 常量；根不存在一律 RootMissing（rc=3），不静默改往别处写。"""
    root = Path(override) if override else default_root()
    if not root.is_dir():
        raise RootMissing(f"业务根目录不存在：{root}；请挂载业务盘")
    return root


def ensure_system(root: Path) -> Path:
    root = Path(root)
    for rel in SUBDIRS:
        (root / rel).mkdir(parents=True, exist_ok=True)
    return root


def project_dir(root: Path, code: str) -> Path:
    root = Path(root)
    for p in sorted(root.glob(f"{code}_*")):
        if p.is_dir():
            return p
    return root / f"{code}_未建项目"


def read_csv(path: Path, expected_header: list[str] | None = None) -> list[dict]:
    path = Path(path)
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.reader(fh)
        all_rows = list(reader)
    if not all_rows:
        raise HeaderError(f"{path.name} 是空文件，缺少表头；用 bootstrap.py 或 write_csv 重建表头")
    header = all_rows[0]
    if expected_header is not None and header != list(expected_header):
        raise HeaderError(f"{path.name} 表头与定义不一致\n  期望: {expected_header}\n  实际: {header}")
    from itertools import zip_longest
    return [{k: (v or "") for k, v in zip_longest(header, row, fillvalue="")}
            for row in all_rows[1:]]


def write_csv(path: Path, rows: list[dict], header: list[str]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(header))
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in header})


def next_id(existing: list[str], prefix: str) -> str:
    nums = [int(m.group("num")) for c in existing if (m := _ID_RE.match(c.strip()))
            and m.group("prefix") == prefix]
    return f"{prefix}-{max(nums, default=0) + 1:03d}"


def next_project_code(existing: list[str], year: str) -> str:
    nums = [int(c.split("-")[1]) for c in existing if c.startswith(f"{year}-")]
    return f"{year}-{max(nums, default=0) + 1:03d}"


def validate_enum(field: str, value: str) -> None:
    allowed = ENUMS[field]
    if value not in allowed:
        raise ValueError(f"{field} 取值非法：{value!r}；合法值：{'/'.join(allowed)}")


_PAREN_SEG_RE = re.compile(r"（[^（）]*）|\([^()]*\)")


def _norm_reg(s: str) -> str:
    """去掉修订括号段：'审计法（2021修正）' 与 '审计法' 归一为同一基础名。"""
    return _PAREN_SEG_RE.sub("", str(s).strip().strip("《》")).strip()


def report_error(exc, cli_root: str | None = None) -> Path:
    """把完整中文诊断写进日志文件并返回其路径。

    存在理由：脚本的 stdout 必须是 ASCII（本机控制台代码页 GBK），但把中文
    转义成 \\uXXXX 打到终端等于让用户读不到原因。诊断细节一律落文件，
    终端只留 ASCII 状态行与文件名。
    """
    from datetime import datetime
    candidates = []
    if cli_root:
        candidates.append(Path(cli_root) / "_系统" / "日志")
    else:
        # 只有调用方没指根（默认就是业务根）时才落到 DEFAULT_ROOT。
        # 以前 cli_root 存在但不可用时也会回退进 DEFAULT_ROOT，于是测试用临时根
        # 或不存在的盘跑一次，诊断就写进了使用者的涉密业务盘——既污染真机记录，
        # 也让人分不清哪条故障是项目上真发生的。
        candidates.append(default_root() / "_系统" / "日志")
    base = next((c for c in candidates if c.is_dir()), None)
    if base is None:
        import tempfile
        base = Path(tempfile.gettempdir()) / "审计技能日志"
        base.mkdir(parents=True, exist_ok=True)
    # 文件名保持 ASCII：它会被 echo 到 stdout，中文文件名在 GBK 控制台
    # 会渲染成乱码，等于违反"终端只留 ASCII"这条约束本身。
    path = base / f"error_{datetime.now():%Y%m%dT%H%M%S.%f}.txt"
    try:
        path.write_text(f"{type(exc).__name__}: {exc}\n", encoding="utf-8")
    except OSError:
        return base
    return path


def resolve_evidence(root: Path, project_code: str, rel: str):
    """把台账里的 佐证材料路径 解析成实际文件。

    接受两种写法并固定优先序：相对业务根目录、相对项目目录。
    只认一种会让写入与门禁各按各的基准，出现"存得进去、检查说没有"的矛盾。

    拒绝绝对路径与越出业务根的写法：涉密材料必须留在根目录内，
    `Path(root)/"C:/x"` 在 Windows 上会直接跳出根，等于把盘外文件当作佐证。
    返回 (Path|None, 尝试过的路径列表)。
    """
    rel = (rel or "").strip().replace("\\", "/").lstrip("/")
    if not rel:
        return None, []
    if re.match(r"^[A-Za-z]:", rel) or rel.startswith("/") or ".." in rel.split("/"):
        raise ValueError(
            f"佐证材料路径必须相对业务根目录，不得是绝对路径或含 ..：{rel!r}"
            f"（涉密材料不得引用业务根目录 {root} 之外的文件）")
    tried = []
    root_form = Path(root) / rel
    tried.append(root_form)
    if root_form.exists():
        return root_form, tried
    proj = project_dir(Path(root), project_code)
    proj_form = proj / rel
    if proj_form != root_form:
        tried.append(proj_form)
        if proj_form.exists():
            return proj_form, tried
    return None, tried


def _reg_match(root: Path, name: str):
    """法规库匹配的唯一规则。返回 (首选文件|None, 状态, 同名冲突候选文件名)。

    单向 `key in stem` 会让台账全称《中华人民共和国审计法》永远匹配不上简称文件
    "审计法"；但单纯改成双向包含更危险——简称 "审计法" 同时出现在
    "中华人民共和国审计法实施条例" 里，会把另一部法规当成有全文，从而给错误的
    定性背书。因此：同名优先 → 包含关系按最具体（基础名最长）排序 → 等长歧义返回
    ambiguous → 同一部法的多个修订版本（去括号段后基础名相同）并存时一律 ambiguous，
    绝不静默任选其一。
    """
    lib_dir = Path(root) / "_系统" / "法规库"
    if not lib_dir.is_dir():
        return None, "none", []
    key = _norm_reg(name)
    if not key:
        return None, "none", []
    files = [f for f in sorted(lib_dir.iterdir()) if f.is_file()]
    bases = {f: _norm_reg(f.stem) for f in files}
    exact = [f for f in files if bases[f] == key]
    if exact:
        if len(exact) > 1:
            return None, "ambiguous", [f.name for f in exact]
        return exact[0], "exact", [exact[0].name]
    contain = [f for f in files if bases[f] and (bases[f] in key or key in bases[f])]
    contain.sort(key=lambda f: len(bases[f]), reverse=True)
    if not contain:
        return None, "none", []
    if len(contain) > 1 and len(bases[contain[0]]) == len(bases[contain[1]]):
        tie = bases[contain[0]]
        return None, "ambiguous", [f.name for f in contain if len(bases[f]) == len(tie)]
    return contain[0], "contained", [contain[0].name]


def regulation_conflicts(root: Path, name: str) -> list[str]:
    """歧义时列出互相冲突的文件名，供门禁报告点名，避免只说"请唯一化"而无从下手。"""
    _, status, cands = _reg_match(root, name)
    return cands if status == "ambiguous" else []


def find_regulation(root: Path, name: str, clause: str | None = None):
    """返回 (文件, 状态)，状态 ∈ {"exact","contained","ambiguous","none"}。

    给了条款号则用正文验证，正文没有该条款即视为无全文：文件在但里面没有那一条，
    等于给定性挂了空依据。
    """
    cand, status, _ = _reg_match(root, name)
    if status in ("none", "ambiguous"):
        return None, status
    if clause:
        try:
            body = cand.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            return None, "none"
        if clause.strip() not in body:
            return None, "none"
    return cand, status


def log(root: Path, line: str) -> None:
    target = Path(root) / "_系统" / "日志" / "变更日志.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    from datetime import datetime
    with target.open("a", encoding="utf-8") as fh:
        fh.write(f"- {datetime.now():%Y-%m-%d %H:%M} {line}\n")


# ------------------------------------------------------------------ 数据字典读写
_DICT_ID_RE = re.compile(r"^DS-(\d{4})$")


def sha256_of(path) -> str:
    """源文件指纹：字典条目要能追回"抄自哪一份文件的哪一版"，没有指纹就无法复核。"""
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def ensure_dict_skeleton(root) -> list[str]:
    """建 _系统/数据字典/ 与三张表头。幂等，绝不覆盖已有文件。"""
    root = Path(root)
    d = root / DICT_DIR
    d.mkdir(parents=True, exist_ok=True)
    created: list[str] = []
    for name, header in ((f"{d / '事项字典_本局口径.csv'}", ITEM_DICT_HEADER),
                         (f"{d / '类别登记.csv'}", CATEGORY_HEADER),
                         (f"{d / '辅助词表.csv'}", AUX_HEADER)):
        p = Path(name)
        if not p.exists():
            write_csv(p, [], header)
            created.append(p.name)
    index = d / "索引.md"
    if not index.exists():
        index.write_text(
            "# 审计事项数据字典索引\n\n"
            "> 本文件由 dictionary.py 与 bootstrap.py 维护，记录每份字典文本的来源、版本、\n"
            "> 接收时间与源文件 SHA256。**当前出文依据版本**由使用者填写，脚本不猜。\n\n"
            "- 当前出文依据版本：〔待使用者确认：署2010 试行／署2012 修订稿／仅本局口径〕\n"
            "- 接收记录：（尚无）\n", encoding="utf-8")
        created.append("索引.md")
    return created


def item_dict_files(root) -> list[Path]:
    d = Path(root) / DICT_DIR
    return sorted(d.glob(ITEM_DICT_GLOB)) if d.is_dir() else []


def load_item_dict(root):
    """读全部版本的事项字典。返回 (条目列表, 数据自身的问题列表)。

    问题列表是跨文件层面的：重复条目号与坏号。这里不抛异常——门禁要能拿到
    "字典坏了"这个事实并报错，而不是一路崩掉整个校验。
    """
    rows: list[dict] = []
    problems: list[str] = []
    for path in item_dict_files(root):
        try:
            part = read_csv(path)
        except Exception as exc:  # noqa  字典坏了要报出来，不能让门禁崩
            problems.append(f"{path.name} 读取失败：{exc}")
            continue
        for row in part:
            row = dict(row)
            row["_文件"] = path.name
            rows.append(row)
    seen: dict[str, str] = {}
    for row in rows:
        code = (row.get("条目号") or "").strip()
        if not _DICT_ID_RE.match(code):
            problems.append(f"{row.get('_文件')}：条目号格式非法 {code!r}，应为 DS-0001")
            continue
        if code in seen:
            problems.append(f"条目号 {code} 重复：{seen[code]} 与 {row.get('_文件')}")
            continue
        seen[code] = row.get("_文件")
    return rows, problems


def dict_is_present(root) -> bool:
    """字典里是否真有条目。没条目时所有 DICT_* 门禁一律不评（规格 §6）。"""
    rows, _ = load_item_dict(root)
    return bool(rows)


def dict_index(root) -> dict[str, dict]:
    rows, _ = load_item_dict(root)
    out: dict[str, dict] = {}
    for row in rows:
        code = (row.get("条目号") or "").strip()
        if _DICT_ID_RE.match(code) and code not in out:
            out[code] = row
    return out


def declared_categories(root) -> set[str]:
    d = Path(root) / DICT_DIR / "类别登记.csv"
    if not d.is_file():
        return set()
    try:
        return {(r.get("名称") or "").strip()
                for r in read_csv(d, CATEGORY_HEADER)
                if (r.get("名称") or "").strip()}
    except Exception:  # noqa
        return set()


def next_dict_id(existing_codes) -> str:
    nums = [int(m.group(1)) for m in (_DICT_ID_RE.match(c or "") for c in existing_codes)
            if m]
    return f"DS-{(max(nums) + 1) if nums else 1:04d}"


def append_dict_index(root, line: str) -> None:
    """接收记录只追加，不覆盖：两次接收都在，才能证明文本换代时的差异可追溯。"""
    index = Path(root) / DICT_DIR / "索引.md"
    index.parent.mkdir(parents=True, exist_ok=True)
    from datetime import datetime
    entry = f"- {datetime.now():%Y-%m-%d %H:%M} {line}\n"
    if not index.exists():
        ensure_dict_skeleton(root)
    text = index.read_text(encoding="utf-8")
    marker = "- 接收记录："
    if marker in text:
        head, _, tail = text.partition(marker)
        first_line, _, rest = tail.partition("\n")
        text = f"{head}{marker}（见下）\n{entry}{first_line.strip()}\n{rest.lstrip(chr(10))}"
    else:
        text = text.rstrip("\n") + "\n" + entry
    index.write_text(text, encoding="utf-8")
