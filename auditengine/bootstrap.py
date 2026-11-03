# -*- coding: utf-8 -*-
"""幂等初始化 _系统 骨架与项目目录骨架。绝不覆盖已有文件，绝不离开 --root。"""
from __future__ import annotations
import argparse, re, shutil, sys
from pathlib import Path

from auditengine import lib as lib

FALLBACK_FORMAT_NAME = "内置兜底版式.md"

# 版式参数只写入文件（供 render_docx 读取），脚本层不硬编码同名常量。
_FALLBACK_FORMAT_TEXT = r"""
# 内置兜底版式（无机关模板时使用）

> 本文件为 `_系统\模板\<文书类型>.docx` 缺失时的兜底版式参数。
> 一旦机关模板补齐，模板永远优先，本文件参数不得覆盖机关格式。
>
> 参数核实日期 2026-10-27，来源分两类，不得再混为一谈：
> ① 官方格式——实测审计署《主要审计文书参考格式》《主要审计文本参考格式》原件的
>    节属性（页边距 1984/1587/1928/1587 缇）与字符属性（正文仿宋_GB2312 三号、
>    段落标题黑体三号、说明文字楷体五号、文书名称行小标宋二号、首行缩进 32 磅＝2 字符）；
> ② 本局约定——密级页脚【工作秘密　注意保密】出自本局《审计取证单编制规范》v6
>    （20260907）；官方参考格式本身没有密级页脚，只有"是否需要定密"的说明条款。
>
> 本市 03_参考资料与模板\审计文书官方模板规范.md 把上述两类混写，且"上2.54下2.54
> 右2.6""说明文字仿宋四号灰字""页码第X页/共X页"三项与官方原件实测不符；该规范所依据的
> 审计取证单模板.docx、审计工作底稿模板.docx 系工具生成、页面带水印的非官方件，
> 已隔离至 _archive\旧版成果_归档\机关模板_非官方来源_20261027\。

- 正文：仿宋_GB2312，三号
- 标题：方正小标宋简体，二号，居中
- 段落标题：黑体，三号
- 说明文字：楷体_GB2312，五号
- 保密标识：【工作秘密　注意保密】，仿宋_GB2312，小四，#C00000，居中
- 首行缩进：2 字符
- 页边距：上 3.5cm、下 3.4cm、左 2.8cm、右 2.8cm
- 行距：固定值 28 磅
- 页码：页面底端居中，格式—X—
- 落款：机关署名加成文日期，右对齐
- 纸张：A4（210mm × 297mm）

## 适用范围说明

- 标题（方正小标宋简体二号）用于文书名称行；段落标题（黑体三号）用于"一、""（一）"两级序号行。
  两者混用会导致文书被退回，本文件分两键就是为防这件事。
- 行距官方正文实测 28.95 磅、本局实施方案实测 28 磅，两者同为"固定值"，本文件取 28 磅。
- 表格式文书（审计取证单、审计工作底稿、审计任务清单、外部调查台账、未在审计报告中
  反映的问题清单）一律走机关模板骨架，本文件不覆盖其表格；缺模板时渲染直接拒绝出文，
  不做无骨架的"兜底"——没有骨架的取证单对外等于废件。
- 审计任务清单、外部调查台账、未在审计报告中反映的问题清单三份官方为横向 A4
  （页边距上下 2.8cm、左 3.4cm、右 3.5cm），横向由模板承载，本文件的页边距只作用于纵排文书。

缺机关模板渲染出的文书须在头部标注：版式：内置兜底，待替换为机关模板。
"""


def project_card_text(meta: dict) -> str:
    code = meta.get("项目编号", "")
    unit = meta.get("被审计单位", "")
    atype = meta.get("审计类型", "")
    stage = meta.get("当前阶段", "准备")
    online = meta.get("联网授权", "否")
    secret = meta.get("密级", "内部")
    return f"""# 项目卡 {code}

- 项目名称：{meta.get("项目名称", "")}
- 被审计单位：{unit}
- 审计类型：{atype}
- 联网授权：{online}
- 密级：{secret}
- 审计组长：{meta.get("审计组长", "")}
- 主审：{meta.get("主审", "")}
- 成员：{meta.get("成员", "")}
- 立项日期：{meta.get("立项日期", "")}
- 进点日：{meta.get("进点日", "")}
- 报告日：{meta.get("报告日", "")}
- 整改到期日：{meta.get("整改到期日", "")}
- 当前阶段：{stage}

> 联网授权为"否"时，任何技能不得发起检索；需要核对法规现行有效性时，
> 先把条文放入 `_系统\\法规库\\`，或把本项目卡改为"是"并说明理由。
"""


def _write_if_absent(path: Path, text: str) -> None:
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


# （M1 搬迁的第三类改动；理由与退场条件见 .superpowers/refactor/M1_report.md W1 节）
# 技能侧原式 `Path(__file__).resolve().parent.parent / "templates"` 指的是技能包根下的
# templates/ 与 references/。这两个资源目录本次不入包（设计文档把"模板入包"排在 M6），
# 原式留在包内会解析到仓库根（那里没有 templates/），播种将静默返回空表——静默空表正是
# 本仓 STAGE_NO_GATE 那条先例要治的形状。写死技能根与 doc_contract.py:15 的 SKILLS_DIR
# 同形、同批退场：M6 资源入包后这三行改回 `Path(__file__).parent / ...` 并删掉本段。
SKILL_STANDARDS_DIR = Path(r"C:\Users\admin\.qoder-cn\skills\audit-standards")
OFFICIAL_TEMPLATE_DIR = SKILL_STANDARDS_DIR / "templates"
CATEGORY_CODE_DOC = SKILL_STANDARDS_DIR / "references" / "data-requests" / "类别编码.md"


def seed_official_templates(root) -> list[str]:
    """把技能包自带的官方表单模板播种进 `_系统\\模板\\`；已存在的一律不覆盖。

    不覆盖是硬要求：机关把自己修订过的模板放进来之后，那份才是出文依据，
    技能包里的官方件只起"保底有骨架"的作用。

    源目录缺失或空 ⇒ **抛错**，不再返回空表（重构 M1 复核，`docs/KNOWN_GAPS.md` N99）。
    原形状是 `if not ...is_dir(): return []`，那是本仓已命名过的一类假通过：rc 0、
    无报错、官方骨架一份都没进去，随后 `render` 静默退回 `_系统\\内置兜底版式.md`，
    出文照样"成功"而版式其实已经不是官方件。判据口径见
    `audit-standards/references/workflow-gates.md` 对 `STAGE_NO_GATE` 的说明：
    "此前静默返回空表，退出码 0 会被读成'可以通过'，属假通过；现改为显式报错"。
    """
    root = Path(root)
    dst_dir = root / "_系统" / "模板"
    dst_dir.mkdir(parents=True, exist_ok=True)
    seeded: list[str] = []
    if not OFFICIAL_TEMPLATE_DIR.is_dir():
        raise RuntimeError(
            f"官方表单模板源目录不存在：{OFFICIAL_TEMPLATE_DIR} —— 播种必须响亮失败；"
            "返回空表会让出文静默退回内置兜底版式（KNOWN_GAPS N99）")
    sources = sorted(OFFICIAL_TEMPLATE_DIR.glob("*.docx"))
    if not sources:
        raise RuntimeError(
            f"官方表单模板源目录里没有任何 .docx：{OFFICIAL_TEMPLATE_DIR} —— "
            "空目录不等于没有官方模板，同样必须响亮失败（KNOWN_GAPS N99）")
    for src in sources:
        dst = dst_dir / src.name
        if dst.exists():
            continue
        shutil.copyfile(str(src), str(dst))
        seeded.append(src.name)
    return seeded


def category_code_rows() -> list[tuple[str, str]]:
    """从随包的 `类别编码.md` 里取"编码｜资料类别"两列——名单只在那一份文件里写一次。

    播种成 CSV 而不是让门禁去读技能目录：运行期一律读业务根，技能目录只是出厂来源，
    与官方模板播种同一套道理（机关改得动播种出来的那份，改不动技能包）。
    """
    if not CATEGORY_CODE_DOC.is_file():
        return []
    rows = []
    for line in CATEGORY_CODE_DOC.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\|\s*(\d{2})\s*\|\s*([^|]+?)\s*\|", line)
        if m:
            rows.append((m.group(1), m.group(2)))
    return rows


def seed_category_codes(root) -> bool:
    """播种资料类别编码表；已存在不覆盖（机关自己那份才是出文依据）。"""
    dst = Path(root) / "_系统" / lib.DATA_CATEGORY_HEADER_FILE
    if dst.exists():
        return False
    rows = [{"编码": c, "资料类别": n} for c, n in category_code_rows()]
    if not rows:
        return False
    lib.write_csv(dst, rows, lib.DATA_CATEGORY_HEADER)
    return True


def bootstrap_root(root) -> Path:
    """建 _系统 骨架 + 项目台账表头 + 内置兜底版式.md + 播种官方表单模板。幂等，不覆盖。"""
    root = lib.resolve_root(str(root))
    lib.ensure_system(root)
    ledger = root / "_系统" / "项目台账.csv"
    if not ledger.exists():
        lib.write_csv(ledger, [], lib.PROJECT_HEADER)
    _write_if_absent(root / "_系统" / FALLBACK_FORMAT_NAME, _FALLBACK_FORMAT_TEXT)
    lib.ensure_dict_skeleton(root)
    seed_official_templates(root)
    seed_category_codes(root)
    return root


def ensure_project(root, code: str, unit_short: str, audit_type: str) -> Path:
    """建项目目录骨架与两张项目级台账/项目卡；已存在只补缺，不覆盖。"""
    root = Path(root)
    if not re.match(lib._CODE_RE.pattern, code):
        raise ValueError(f"项目编号格式非法：{code!r}，应为 4位年度-3位流水，例 2026-001")
    lib.validate_enum("审计类型", audit_type)
    proj = root / f"{code}_{unit_short}_{lib.TYPE_SHORT[audit_type]}"
    proj.mkdir(parents=True, exist_ok=True)
    for rel in lib.STAGE_DIRS:
        (proj / rel).mkdir(parents=True, exist_ok=True)
    _write_if_absent(proj / "00_项目信息.md",
                     project_card_text({"项目编号": code, "被审计单位": unit_short,
                                        "审计类型": audit_type}))
    issue_ledger = proj / "问题台账.csv"
    if not issue_ledger.exists():
        lib.write_csv(issue_ledger, [], lib.ISSUE_HEADER)
    item_ledger = proj / "事项清单.csv"
    if not item_ledger.exists():
        lib.write_csv(item_ledger, [], lib.ITEM_HEADER)
    evidence_ledger = proj / "证据台账.csv"
    if not evidence_ledger.exists():
        lib.write_csv(evidence_ledger, [], lib.EVIDENCE_HEADER)
    # 列定义会随实务口径增补（实测后新增 所属区域/穿透分析/字典条目 等）。旧项目文件
    # 必须补列而不是报错，否则历史项目一读就挂——三张台账一律走同一迁移入口。
    migrate_ledger_headers(root, code)
    _register_in_project_ledger(root, code, proj, unit_short, audit_type)
    return proj


def _migrate_header(path, header) -> bool:
    """表头缺列时补齐（保留已有数据），多余列保留在行字典里但不写回。
    只在缺列时改写；表头一致或更旧但数据非空时都不丢内容。"""
    rows = lib.read_csv(path)
    current = list(rows[0].keys()) if rows else None
    if current is None:
        lib.write_csv(path, [], header)
        return True
    if current == list(header):
        return False
    if not set(header) - set(current):
        return False  # 只多了自定义列，不动
    lib.write_csv(path, rows, header)
    return True


def migrate_ledger_headers(root, code: str) -> bool:
    """把项目内台账表头补到当前定义（只补缺列，不丢行）。

    原先只在 ensure_project 里迁移：加列之后老项目照常存在、门禁一读就抛
    HeaderError（真实盘 2026-101 实测到），而"重跑 bootstrap"并不会修。
    所以查询入口也要调它——幂等、命中即返回 False，成本是一次表头比较。
    """
    root = Path(root)
    if not re.match(lib._CODE_RE.pattern, code):
        raise ValueError(f"项目编号格式非法：{code!r}")
    proj = lib.project_dir(root, code)
    if not proj.is_dir():
        raise FileNotFoundError(f"项目目录不存在：{proj}")
    changed = False
    pairs = [(proj / "事项清单.csv", lib.ITEM_HEADER),
             (proj / "问题台账.csv", lib.ISSUE_HEADER),
             (proj / "证据台账.csv", lib.EVIDENCE_HEADER)]
    for path, header in pairs:
        if path.is_file() and _migrate_header(path, header):
            changed = True
            lib.log(root, f"bootstrap 迁移表头：{path}")
    return changed


def _register_in_project_ledger(root: Path, code: str, proj: Path,
                                unit_short: str, audit_type: str) -> None:
    ledger_path = root / "_系统" / "项目台账.csv"
    rows = lib.read_csv(ledger_path, lib.PROJECT_HEADER)
    if any(r.get("项目编号", "") == code for r in rows):
        return
    rows.append({
        "项目编号": code, "项目名称": f"{unit_short}{audit_type}",
        "被审计单位": unit_short, "审计类型": audit_type, "审计方式": "现场",
        "年度": code.split("-")[0], "阶段": "准备", "联网授权": "否", "密级": "内部",
        "审计组长": "", "主审": "", "成员": "", "立项日期": "", "进点日": "",
        "报告日": "", "整改到期日": "", "项目目录": proj.name, "状态": "在办",
    })
    lib.write_csv(ledger_path, rows, lib.PROJECT_HEADER)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="audit workflow bootstrap")
    parser.add_argument("--root", default=None, help="business root, default D:\\...")
    parser.add_argument("--project", default=None, help="project code YYYY-NNN")
    parser.add_argument("--unit", default="", help="audited unit short name")
    parser.add_argument("--type", dest="atype", default="", help="audit type enum value")
    args = parser.parse_args(argv)
    try:
        root = bootstrap_root(args.root if args.root else lib.DEFAULT_ROOT)
        if args.project:
            if not args.unit or not args.atype:
                print("error: --project requires --unit and --type", file=sys.stderr)
                # 缺参数是输入错（4），不是业务根没挂载（3）：回 3 会让人去插盘，
                # 而真正该做的只是把 --unit/--type 补上。
                return 4
            proj = ensure_project(root, args.project, args.unit, args.atype)
            lib.log(root, f"bootstrap 建项目骨架 {proj.name}")
        lib.log(root, "bootstrap 初始化 _系统 骨架")
        print("bootstrap ok")
        return 0
    except lib.RootMissing as exc:
        p = lib.report_error(exc, args.root)
        print(f"error: business root missing; detail={p.name}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
