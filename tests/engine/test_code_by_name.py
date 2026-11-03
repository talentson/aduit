# -*- coding: utf-8 -*-
"""门禁码逐个点名。

这些码此前只被"退出码不为 0"间接覆盖过。间接覆盖的故障方式很具体：
DRAFT_DOC_MISSING 哪天不再触发，而另一个码恰好让 rc=2，验收照旧绿——
门禁分支等于写了没人验。这里每个码配一个最小夹具，断言的就是码本身，
并且尽量同时给一条"修好就不该再报"的对照，防止判据反向也松。

清单来源：2026-10-28 的覆盖审计（grep 全部 audit-*/tests，零命中的 11 个码）。
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from auditengine import lib as lib  # noqa: E402
from auditengine import ledger as ld  # noqa: E402
from auditengine import gates as cp  # noqa: E402
from helpers import _write, _set_card, chain_setup  # noqa: E402


class CodeByNameTest(unittest.TestCase):
    def setUp(self):
        chain_setup(self)

    def codes(self, stage):
        return [f.code for f in cp.run_stage_gates(self.root, "2026-001", stage)]

    def test_draft_doc_missing_is_named(self):
        """报告阶段一条草稿都没有，必须点出 DRAFT_DOC_MISSING 而不是只给个 rc=2。"""
        self.assertIn("DRAFT_DOC_MISSING", self.codes("报告"))
        _write(self.proj / "04_报告" / "审计报告征求意见稿.md",
               "---\n发出日期: 2026-10-08\n---\n正文\n\n"
               "## 复核意见\n- 复核人：张三\n- 日期：2026-10-09\n\n"
               "## 审理意见\n- 复核人：李四\n- 日期：2026-10-10\n")
        self.assertNotIn("DRAFT_DOC_MISSING", self.codes("报告"))

    def test_adoption_note_missing_is_named(self):
        _write(self.proj / "04_报告" / "被审计单位反馈意见.md",
               "---\n文书类型: 反馈意见\n反馈日期: 2026-10-12\n---\n"
               "一、关于超标准接待：我单位认为标准适用有误。\n")
        self.assertIn("ADOPTION_NOTE_MISSING", self.codes("报告"))
        _write(self.proj / "04_报告" / "反馈意见采纳说明.md",
               "---\n文书类型: 采纳说明\n---\n"
               "| 反馈事项 | 采纳情况 | 理由 |\n|---|---|---|\n"
               "| 标准适用 | 不采纳 | 理由：接待费以公务接待标准为准，反馈理由不成立 |\n")
        self.assertNotIn("ADOPTION_NOTE_MISSING", self.codes("报告"))

    def test_fieldwork_date_missing_is_named(self):
        """送达日期有了、进点日留空——原先整段三日送达检查静默跳过，留空即规避。"""
        _write(self.proj / "02_准备" / "审计通知书.md",
               "---\n送达日期: 2026-09-20\n---\n正文")
        codes = self.codes("准备")
        self.assertIn("FIELDWORK_DATE_MISSING", codes, str(codes))
        _set_card(self.proj, {"进点日": "2026-09-25"})
        self.assertNotIn("FIELDWORK_DATE_MISSING", self.codes("准备"))

    def test_item_field_empty_is_named(self):
        """夹具里的事项只填了名称：条目在，链却不存在，非空检查会放它过去。"""
        self.assertIn("ITEM_FIELD_EMPTY", self.codes("准备"))
        ld.update_item(self.root, "2026-001", self.item, {
            "对应实施方案条目": "第二节一", "审计目标": "核实接待费合规性",
            "拟用审计方法": "账表核查与凭证抽查"})
        self.assertNotIn("ITEM_FIELD_EMPTY", self.codes("准备"))

    def test_report_wt_unmatched_is_named(self):
        _write(self.proj / "04_报告" / "审计报告征求意见稿.md",
               "---\n发出日期: 2026-10-08\n---\n正文：WT-007 未经批准对外投资。\n\n"
               "## 复核意见\n- 复核人：张三\n- 日期：2026-10-09\n")
        codes = self.codes("报告")
        self.assertIn("REPORT_WT_UNMATCHED", codes, str(codes))
        _write(self.proj / "04_报告" / "审计报告征求意见稿.md",
               "---\n发出日期: 2026-10-08\n---\n正文：WT-001 超标准接待。\n\n"
               "## 复核意见\n- 复核人：张三\n- 日期：2026-10-09\n")
        self.assertNotIn("REPORT_WT_UNMATCHED", self.codes("报告"))

    def test_remedy_evidence_missing_is_named(self):
        """销号必须有实际存在的佐证——这条是使用者定下的硬口径，不能只靠写入端拦。"""
        try:
            ld.update_issue(self.root, "2026-001", self.issue, {"整改状态": "已销号"})
        except Exception as exc:  # 写入端先拦住了，门禁仍须对手改 CSV 生效
            self.assertIn("佐证", str(exc), ascii(str(exc)))
            rows = lib.read_csv(self.proj / "问题台账.csv", lib.ISSUE_HEADER)
            for r in rows:
                if r.get("问题编号") == self.issue:
                    r["整改状态"] = "已销号"
            lib.write_csv(self.proj / "问题台账.csv", rows, lib.ISSUE_HEADER)
        codes = self.codes("整改")
        self.assertIn("REMEDY_EVIDENCE_MISSING", codes, str(codes))
        ld.update_issue(self.root, "2026-001", self.issue,
                        {"佐证材料路径": "03_实施/证据/ZJ-001_接待清单.pdf"})
        self.assertNotIn("REMEDY_EVIDENCE_MISSING", self.codes("整改"))

    def test_survey_info_missing_is_named(self):
        _write(self.proj / "02_准备" / "审前调查了解记录.md", "# 审前调查\n只谈了业务。")
        self.assertIn("SURVEY_INFO_MISSING", self.codes("准备"))
        _write(self.proj / "02_准备" / "审前调查了解记录.md",
               "# 审前调查\n已了解其财务信息系统与业务系统部署情况。")
        self.assertNotIn("SURVEY_INFO_MISSING", self.codes("准备"))

    def test_risk_level_missing_is_named(self):
        ld.update_issue(self.root, "2026-001", self.issue, {"风险等级": ""})
        self.assertIn("RISK_LEVEL_MISSING",
                      [f.code for f in cp.run_chain_gates(self.root, "2026-001")])
        ld.update_issue(self.root, "2026-001", self.issue, {"风险等级": "中风险"})
        self.assertNotIn("RISK_LEVEL_MISSING",
                         [f.code for f in cp.run_chain_gates(self.root, "2026-001")])

    def test_id_gap_is_named(self):
        chain_codes = [f.code for f in cp.run_chain_gates(self.root, "2026-001")]
        self.assertNotIn("ID_GAP", chain_codes,
                         "前置条件：单条 WT-001 不该有断号，否则下面的断言是空转")
        for title in ("第二个问题", "第三个问题"):
            ld.add_issue(self.root, "2026-001", {
                "来源事项": self.item, "问题标题": title,
                "问题大类": "二·采购招标", "问题类型": "2.4 招标程序不合规",
                "风险等级": "中风险", "问题类别": "其他",
                "依据法规": "《审计法》", "依据条款": "第四十九条",
                "依据全文状态": "有全文", "依据来源": "本地法规库",
                "底稿编号": "DG-001", "证据编号": "ZJ-001",
                "处理方式": "不予处理", "整改要求": "r", "整改状态": "未整改",
                "流转状态": "草拟", "责任类型": "不适用"})
        three = [f.code for f in cp.run_chain_gates(self.root, "2026-001")]
        self.assertNotIn("ID_GAP", three, "连号 WT-001..003 不该报断号")
        path = self.proj / "问题台账.csv"
        rows = [r for r in lib.read_csv(path, lib.ISSUE_HEADER)
                if r.get("问题编号") != "WT-002"]
        lib.write_csv(path, rows, lib.ISSUE_HEADER)
        codes = [f.code for f in cp.run_chain_gates(self.root, "2026-001")]
        self.assertIn("ID_GAP", codes, "台账断号（撤行留下的空洞）必须报出来：" + str(codes))

    def test_decision_basis_missing_is_named(self):
        ld.update_issue(self.root, "2026-001", self.issue,
                        {"处理方式": "审计决定", "依据条款": ""})
        self.assertIn("DECISION_BASIS_MISSING", self.codes("处理"))
        ld.update_issue(self.root, "2026-001", self.issue, {"依据条款": "第四十九条"})
        self.assertNotIn("DECISION_BASIS_MISSING", self.codes("处理"))

    def test_stage_no_gate_is_named(self):
        """没有分支的阶段静默返回空表＝"这一阶段可以通过"的假通过，必须显式报错。"""
        codes = [f.code for f in cp.run_stage_gates(self.root, "2026-001", "计划")]
        self.assertIn("STAGE_NO_GATE", codes, str(codes))
        self.assertNotIn("STAGE_NO_GATE", self.codes("归档"))


    def test_notice_date_missing_is_named(self):
        """文件在、日期不在——NOTICE_MISSING 与 NOTICE_DATE_MISSING 是两条不同的判据。"""
        _write(self.proj / "02_准备" / "审计通知书.md", "---\n文号: 某审通〔2026〕1号\n---\n正文")
        codes = self.codes("准备")
        self.assertIn("NOTICE_DATE_MISSING", codes, str(codes))
        self.assertNotIn("NOTICE_MISSING", codes, "通知书文件已存在，不该再报缺文件")
        _write(self.proj / "02_准备" / "审计通知书.md",
               "---\n送达日期: 2026-09-20\n---\n正文")
        self.assertNotIn("NOTICE_DATE_MISSING", self.codes("准备"))

    def test_id_duplicate_is_named(self):
        path = self.proj / "问题台账.csv"
        rows = lib.read_csv(path, lib.ISSUE_HEADER)
        self.assertNotIn("ID_DUPLICATE",
                         [f.code for f in cp.run_chain_gates(self.root, "2026-001")])
        rows.append(dict(rows[0]))
        lib.write_csv(path, rows, lib.ISSUE_HEADER)
        codes = [f.code for f in cp.run_chain_gates(self.root, "2026-001")]
        self.assertIn("ID_DUPLICATE", codes, "同号两行必须报重复，否则统计口径直接翻倍：" + str(codes))


    def test_penalty_doc_missing_is_named(self):
        """使用者定的口径：审计处罚单列一档，且有官方《审计处罚决定书》骨架。

        决定书不能顶替处罚决定书——`*审计决定书*` 与 `*审计处罚决定书*` 两个
        glob 互不包含（"审计处罚决定书"里没有连续的"审计决定书"五个字），
        所以这一条同时是命名契约的回归用例。
        """
        ld.update_issue(self.root, "2026-001", self.issue, {"处理方式": "审计处罚"})
        codes = self.codes("处理")
        self.assertIn("PENALTY_DOC_MISSING", codes, str(codes))
        _write(self.proj / "04_报告" / "审计决定书.md",
               "---\n文书类型: 审计决定书\n---\n正文：责令改正。\n"
               "如不服可依法申请行政复议或提起行政诉讼。\n")
        codes = self.codes("处理")
        self.assertIn("PENALTY_DOC_MISSING", codes,
                      "只有审计决定书，处罚决定书仍缺：" + str(codes))
        self.assertNotIn("DECISION_DOC_MISSING", codes,
                         "处理方式=审计处罚 不该再要求审计决定书：" + str(codes))
        _write(self.proj / "04_报告" / "审计处罚决定书.md",
               "---\n文书类型: 审计处罚决定书\n---\n正文：处罚款 2 万元。\n")
        codes = self.codes("处理")
        self.assertNotIn("PENALTY_DOC_MISSING", codes, str(codes))
        # 处罚决定书同样要告知救济途径——audit-report 正文一直这么承诺，
        # 实现原先只读 decision_files，这一半是空头支票。
        self.assertIn("DECISION_RELIEF_MISSING", codes,
                      "处罚决定书没写复议/诉讼告知却放行：" + str(codes))
        _write(self.proj / "04_报告" / "审计处罚决定书.md",
               "---\n文书类型: 审计处罚决定书\n---\n正文：处罚款 2 万元。\n"
               "如不服本处罚决定，可依法申请行政复议，或向人民法院提起行政诉讼。\n")
        self.assertNotIn("DECISION_RELIEF_MISSING", self.codes("处理"))

    def test_rectify_report_missing_is_named(self):
        """归档阶段要有整改结果报告，但只在问题真的闭环（已销号/持续跟踪）之后要求。

        全未整改的项目被这条逼出"整改结果报告"，等于逼一份空报告——那是假文书。
        """
        self.assertNotIn("RECTIFY_REPORT_MISSING", self.codes("归档"),
                         "前置条件：问题还是 未整改，不该要求整改结果报告")
        ld.update_issue(self.root, "2026-001", self.issue, {"整改状态": "持续跟踪"})
        codes = self.codes("归档")
        self.assertIn("RECTIFY_REPORT_MISSING", codes, str(codes))
        _write(self.proj / "05_整改" / "整改结果报告.md",
               "---\n文书类型: 整改结果报告\n成文日期: 2026-10-30\n---\n"
               "一、整改情况：已清退并完善制度；二、持续跟踪安排。\n")
        self.assertNotIn("RECTIFY_REPORT_MISSING", self.codes("归档"))


    def test_enum_value_invalid_is_named(self):
        """手改台账写出档位外的值，必须报错而不是静默通过。

        这不是假设：`处理方式` 拼成"审计出罚"时，PENALTY_DOC_MISSING 与
        DECISION_DOC_MISSING 都不认这一行，等于该问题没有任何文书要求——
        档位判据全是等值比较，值域外的一切静默失败。写入端 `ledger.py` 挡得住，
        但它挡不住手改 CSV，而规范文档一直写着"读取时校验值域"（其实没有）。
        """
        path = self.proj / "问题台账.csv"
        rows = lib.read_csv(path, lib.ISSUE_HEADER)
        for r in rows:
            r["处理方式"] = "审计出罚"
        lib.write_csv(path, rows, lib.ISSUE_HEADER)
        codes = [f.code for f in cp.run_invariant_gates(self.root, "2026-001")]
        self.assertIn("ENUM_VALUE_INVALID", codes, str(codes))
        self.assertNotIn("PENALTY_DOC_MISSING", self.codes("处理"),
                         "错值不该被当成处罚档")
        self.assertNotIn("DECISION_DOC_MISSING", self.codes("处理"),
                         "错值不该被当成决定档")
        for r in rows:
            r["处理方式"] = "审计处罚"
        lib.write_csv(path, rows, lib.ISSUE_HEADER)
        self.assertNotIn("ENUM_VALUE_INVALID",
                         [f.code for f in cp.run_invariant_gates(self.root, "2026-001")])


    def _invariant_codes(self):
        return [(f.code, f.message) for f in cp.run_invariant_gates(self.root, "2026-001")]

    def test_enum_value_invalid_covers_the_other_two_ledgers(self):
        """值域硬拦不只管问题台账：事项的 完成状态 与项目的 阶段 同样等值驱动判据。

        阶段 一列写错尤其危险——不带 `--stage` 的全量校验按它选分支，
        写成一个不存在的档，查的就不是项目当前该查的那一节，且无声无息。
        扩这两本前先在真实盘量过：两项目共 14 行事项、1 行问题、2 行项目，
        越域值 0 条，所以这条门禁上的同时不会砸出一批历史 ERROR。
        """
        item_path = self.proj / "事项清单.csv"
        rows = lib.read_csv(item_path, lib.ITEM_HEADER)
        rows[0]["完成状态"] = "差不多"
        lib.write_csv(item_path, rows, lib.ITEM_HEADER)
        hits = [m for c, m in self._invariant_codes() if c == "ENUM_VALUE_INVALID"]
        self.assertTrue(any("事项 SX-001" in m for m in hits), str(hits))
        rows[0]["完成状态"] = "已完成"
        lib.write_csv(item_path, rows, lib.ITEM_HEADER)
        self.assertEqual([m for c, m in self._invariant_codes()
                          if c == "ENUM_VALUE_INVALID"], [], "改回合法档后不该再报")

        proj_path = self.root / "_系统" / "项目台账.csv"
        prows = lib.read_csv(proj_path, lib.PROJECT_HEADER)
        target = [r for r in prows if r.get("项目编号") == "2026-001"]
        self.assertEqual(len(target), 1, "夹具里项目台账应有本项目一行")
        target[0]["阶段"] = "进行中"
        lib.write_csv(proj_path, prows, lib.PROJECT_HEADER)
        hits = [m for c, m in self._invariant_codes() if c == "ENUM_VALUE_INVALID"]
        self.assertTrue(any("阶段" in m for m in hits), str(hits))
        target[0]["阶段"] = "实施"
        lib.write_csv(proj_path, prows, lib.PROJECT_HEADER)
        self.assertEqual([m for c, m in self._invariant_codes()
                          if c == "ENUM_VALUE_INVALID"], [], "回填合法阶段后应清零")


    def test_penalty_wording_unsorted_is_named(self):
        """文书里冒出处罚字样而台账没有处罚档，就是走错轨道的现形。

        三头都要跑：报了没有（假放）、豁免不误伤（转述其他机关的处罚）、
        选了处罚档后本码让位给 PENALTY_DOC_MISSING（不重复报）。
        """
        report = self.proj / "04_报告" / "审计报告.md"
        _write(report, "---\n文书类型: 审计报告\n成文日期: 2026-10-20\n---\n"
                        "对超标准接待行为，责令改正并处以罚款 2 万元。\n"
                        "## 复核意见\n- 复核人：张三\n- 日期：2026-10-21\n")
        codes = self.codes("处理")
        self.assertIn("PENALTY_WORDING_UNSORTED", codes, str(codes))
        report.unlink()
        _write(self.proj / "04_报告" / "审计事项移送处理书.md",
               "---\n文书类型: 移送处理书\n移送对象: 某某纪委监委\n---\n"
               "涉嫌套取财政资金并获取不当收益，移送后由有权机关依法处以罚款、"
               "没收违法所得。\n")
        codes = self.codes("处理")
        self.assertNotIn("PENALTY_WORDING_UNSORTED", codes,
                         "移送处理书里转述的是有权机关的处罚，不该报：" + str(codes))
        _write(report, "---\n文书类型: 审计报告\n成文日期: 2026-10-20\n---\n"
                       "对超标准接待行为，责令改正并处以罚款 2 万元。\n"
                       "## 复核意见\n- 复核人：张三\n- 日期：2026-10-21\n")
        ld.update_issue(self.root, "2026-001", self.issue, {"处理方式": "审计处罚"})
        codes = self.codes("处理")
        self.assertNotIn("PENALTY_WORDING_UNSORTED", codes,
                         "台账已有处罚档，本码应让位给缺件判定：" + str(codes))
        self.assertIn("PENALTY_DOC_MISSING", codes, str(codes))


if __name__ == "__main__":
    unittest.main(verbosity=2)
