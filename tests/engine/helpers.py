# -*- coding: utf-8 -*-
"""测试公共夹具。所有测试文件从这里导入，不得在各自文件里复制一份。

计划 Task 5 Step 1 规定的四个函数：_write、_set_card、make_root、_sample_md。
另加 chain_setup（Task 4 ChainGateTest 的 setUp 内容），供 ChainGateTest /
StageGateTest / DeadlineTest / OfflineGateTest 共用一份而不是复制四份。

docx / render_docx / read_docx 是 Task 6-7 的产物；本阶段尚未创建，
用 try/except 延迟导入，Task 6/7 落地后 helpers 无需改动。
"""
import sys, tempfile
from pathlib import Path

# M1 搬迁（W2）：这里原来是 `sys.path.insert(0, <技能 scripts>)` + `import audit_lib as lib, ...`。
# 指向技能 scripts 的注入必须删掉，否则 helpers 与它下面的每个测试都在测技能侧旧副本，
# "仓内 374 绿"就是假绿。四个模块一律换成包内 import，别名一字不动。
from auditengine import lib as lib
from auditengine import bootstrap as bs
from auditengine import ledger as ld
from auditengine import gates as cp

try:
    import docx as dd
except ImportError:  # pragma: no cover
    dd = None
try:
    from auditengine import render as rd
except ImportError:  # Task 6 之前不存在
    rd = None
try:
    from auditengine import extract as rr
except ImportError:  # Task 7 之前不存在
    rr = None


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _set_card(proj_dir, kv):
    """改 00_项目信息.md 里的 `- 键：值` 行。"""
    card = proj_dir / "00_项目信息.md"
    lines = card.read_text(encoding="utf-8").splitlines()
    for k, v in kv.items():
        lines = [f"- {k}：{v}" if ln.startswith(f"- {k}：") else ln for ln in lines]
    card.write_text("\n".join(lines) + "\n", encoding="utf-8")


def make_root(test):
    """返回临时根目录与项目目录；测试在 setUp 里调用并登记 cleanup。"""
    tmp = tempfile.TemporaryDirectory()
    test.addCleanup(tmp.cleanup)
    root = Path(tmp.name)
    bs.bootstrap_root(root)
    proj = bs.ensure_project(root, "2026-001", "某某局", "预算执行审计")
    return root, proj


def chain_setup(test):
    """ChainGateTest 同款完整追溯链夹具；挂到 test 的
    root/proj/item/issue/dg/zj 属性上。"""
    root, proj = make_root(test)
    item = ld.add_item(root, "2026-001", {"事项名称": "三公经费"})
    issue = ld.add_issue(root, "2026-001", {
        "来源事项": item, "问题标题": "超标准接待",
        "问题大类": "二·采购招标", "问题类型": "2.4 招标程序不合规", "风险等级": "高风险", "问题类别": "违反中央八项规定精神", "依据法规": "《审计法》",
        "依据条款": "第四十九条",
        "依据全文状态": "有全文", "依据来源": "本地法规库",
        "底稿编号": "DG-001", "证据编号": "ZJ-001",
        "处理方式": "不予处理", "整改要求": "r", "整改状态": "未整改",
        "流转状态": "草拟", "责任类型": "不适用"})
    dg = proj / "03_实施" / "底稿" / "DG-001_超标准接待.md"
    dg.write_text("# DG-001\n内容", encoding="utf-8")
    zj = proj / "03_实施" / "证据" / "ZJ-001_接待清单.pdf"
    zj.write_bytes(b"%PDF-1.4")
    (root / "_系统" / "法规库" / "审计法.txt").write_text("第四十九条 …",
                                                          encoding="utf-8")
    test.root, test.proj = root, proj
    test.item, test.issue = item, issue
    test.dg, test.zj = dg, zj


def _sample_md(proj, with_table=False, extra=""):
    """写一份最小可用的审计报告 md 并返回其路径；Task 6 与 Task 16 共用。"""
    md = proj / "04_报告" / "审计报告.md"
    head = "---\n文书类型: 审计报告\n成文日期: 2026-10-20\n落款单位: 某某审计局\n---\n"
    body = ("# 审计报告\n\n## 一、审计发现问题\n\nWT-001 超标准接待 2.3 万元。\n"
            + extra + "\n")
    if with_table:
        body += "\n| 问题编号 | 金额 |\n|---|---|\n| WT-001 | 23000 |\n"
    _write(md, head + body)
    return md


# ------------------------------------------------------------------ 合成知识库夹具
# find_basis 的行为测试与"接线"测试共用一份。内容一律合成（带"测试专用"）：
# 知识库正文是网络转载，拿它做断言会把转载错误固化成标准答案。
KB_WIZARD_TOPIC = '''---
title: "◆9.9 测试专用主题"
source_doc: "测试专用向导"
issued_by: "测试专用机关"
provenance: "合成夹具"
part: "第九部分 测试专用部分"
topic_no: "9.9"
---
# ◆9.9 测试专用主题

## 常见表现形式（2 条）

- **9.9.1** 测试专用表现形式甲：虚构往来调节利润
- **9.9.2** 测试专用表现形式乙：违规对外担保

## 定性依据（1 条引注）

**测试专用机关《测试专用办法》（测发〔2020〕1号）**
第一条 测试专用条文原文，不得出现在查询结果里。
'''

KB_BASIS_CSV = (
    "﻿法规/制度,条款,问题/案例,出处文章,相对文件,认定摘录\n"
    '测试专用法规甲,第二条,测试专用问题乙,测试专用文章,10_审技/共性问题清单/测试专用文章.md,认定摘录原文甲\n'
    '测试专用法规乙,,测试专用问题丙,测试专用文章二,10_审技/共性问题清单/测试专用文章二.md,认定摘录原文乙\n')

KB_CASES_CSV = (
    "﻿案例,出处文章,案情简介,问题认定,处理意见,引用法规条款,相对文件\n"
    '测试专用案例一,测试专用文章,案情略,认定略,处理略,测试专用法规甲第二条,10_审技/共性问题清单/测试专用文章.md\n')


def make_kb(root, with_log=True):
    """在临时 root 下造一棵与真实审技知识库同形的假树，返回知识库路径。"""
    root = Path(root)
    kb = root / lib.KB_DIR
    t = kb / "40_向导企业审计" / "按主题" / "九·测试专用部分"
    t.mkdir(parents=True, exist_ok=True)
    (t / "9.9-测试专用主题.md").write_text(KB_WIZARD_TOPIC, encoding="utf-8")
    (kb / "00_索引").mkdir(parents=True, exist_ok=True)
    (kb / "00_索引" / "问题-依据对.csv").write_text(KB_BASIS_CSV, encoding="utf-8")
    (kb / "00_索引" / "案例库.csv").write_text(KB_CASES_CSV, encoding="utf-8")
    art = kb / "10_审技" / "共性问题清单"
    art.mkdir(parents=True, exist_ok=True)
    (art / "测试专用文章.md").write_text("# 测试专用文章\n", encoding="utf-8")
    (art / "测试专用文章二.md").write_text("# 测试专用文章二\n", encoding="utf-8")
    if with_log:
        (root / "_系统" / "日志").mkdir(parents=True, exist_ok=True)
    return kb
