# -*- coding: utf-8 -*-
import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from auditengine import lib as lib
from auditengine import bootstrap as bs
from auditengine import ledger as ld
from auditengine import gates as cp
from helpers import _write, _set_card, make_root, chain_setup


class ChainGateTest(unittest.TestCase):
    def setUp(self):
        # 夹具唯一一份，放在 tests/helpers.py 的 chain_setup（计划 Task 5
        # 要求共享夹具不在每个文件复制；ChainGateTest 断言逐字保留）。
        chain_setup(self)

    def test_clean_chain_has_no_error(self):
        errs = [f for f in cp.run_chain_gates(self.root, "2026-001") if f.level == "ERROR"]
        self.assertEqual(errs, [])

    def test_dangling_draft_is_error(self):
        ld.update_issue(self.root, "2026-001", self.issue, {"底稿编号": "DG-777"})
        codes = [f.code for f in cp.run_chain_gates(self.root, "2026-001")]
        self.assertIn("DG_MISSING", codes)

    def test_issue_without_draft_is_error(self):
        self.dg.unlink()
        codes = [f.code for f in cp.run_chain_gates(self.root, "2026-001")]
        self.assertIn("DG_MISSING", codes)

    def test_issue_without_any_evidence_is_error(self):
        ld.update_issue(self.root, "2026-001", self.issue, {"证据编号": ""})
        codes = [f.code for f in cp.run_chain_gates(self.root, "2026-001")]
        self.assertIn("ZJ_MISSING", codes)

    def test_regulation_absent_from_library_is_error(self):
        ld.update_issue(self.root, "2026-001", self.issue, {"依据法规": "《不存在的规定》"})
        codes = [f.code for f in cp.run_chain_gates(self.root, "2026-001")]
        self.assertIn("REG_MISSING", codes)

    def test_index_only_status_downgrades_to_warn(self):
        (self.root / "_系统" / "法规库" / "审计法.txt").unlink()
        ld.update_issue(self.root, "2026-001", self.issue, {"依据全文状态": "仅索引"})
        fs = cp.run_chain_gates(self.root, "2026-001")
        self.assertIn("REG_INDEX_ONLY", [f.code for f in fs if f.level == "WARN"])
        self.assertNotIn("REG_INDEX_ONLY", [f.code for f in fs if f.level == "ERROR"])

    def test_source_other_is_warn_not_error(self):
        ld.add_issue(self.root, "2026-001", {
            "来源事项": "其他", "问题标题": "计划外发现", "问题类别": "其他",
            "依据法规": "《审计法》", "依据条款": "第四十九条",
            "依据全文状态": "有全文", "依据来源": "本地法规库",
            "底稿编号": "DG-002", "证据编号": "ZJ-001",
            "处理方式": "不予处理", "整改要求": "r",
            "整改状态": "未整改", "流转状态": "草拟", "责任类型": "不适用"})
        (self.proj / "03_实施" / "底稿" / "DG-002_计划外发现.md").write_text("x", encoding="utf-8")
        fs = cp.run_chain_gates(self.root, "2026-001")
        self.assertIn("SOURCE_OTHER", [f.code for f in fs if f.level == "WARN"])
        self.assertNotIn("SOURCE_OTHER", [f.code for f in fs if f.level == "ERROR"])

    def test_exit_code_maps_levels(self):
        self.assertEqual(cp.exit_code([]), 0)
        self.assertEqual(cp.exit_code([cp.Finding("WARN", "X", "m")]), 1)
        self.assertEqual(cp.exit_code([cp.Finding("ERROR", "X", "m")]), 2)


class StageGateTest(unittest.TestCase):
    # setUp 同 ChainGateTest（共用 helpers.chain_setup）

    def setUp(self):
        chain_setup(self)

    def test_prepare_needs_plan_and_notice_delivery_date(self):
        codes = [f.code for f in cp.run_stage_gates(self.root, "2026-001", "准备")]
        self.assertIn("PLAN_MISSING", codes)
        self.assertIn("NOTICE_MISSING", codes)

    def test_notice_must_be_delivered_three_days_before_fieldwork(self):
        _write(self.proj / "02_准备" / "审计实施方案.md", "# 实施方案\n略")
        _write(self.proj / "02_准备" / "提供资料通知书.md", "略")
        _write(self.proj / "02_准备" / "被审计单位承诺书.md", "略")
        notice = self.proj / "02_准备" / "审计通知书.md"
        _write(notice, "---\n送达日期: 2026-11-02\n---\n正文")
        _set_card(self.proj, {"进点日": "2026-11-01"})
        codes = [f.code for f in cp.run_stage_gates(self.root, "2026-001", "准备")]
        self.assertIn("NOTICE_TOO_LATE", codes)

    def test_report_stage_blocks_draft_issues_when_formal_report_exists(self):
        _write(self.proj / "04_报告" / "审计报告.md", "# 审计报告\n略")
        codes = [f.code for f in cp.run_stage_gates(self.root, "2026-001", "报告")]
        self.assertIn("UNREVIEWED_ISSUE", codes)

    def test_report_needs_review_blocks(self):
        _write(self.proj / "04_报告" / "审计报告征求意见稿.md",
               "---\n发出日期: 2026-10-01\n---\n正文")
        fs = cp.run_stage_gates(self.root, "2026-001", "报告")
        self.assertIn("REVIEW_BLOCK_MISSING", [f.code for f in fs])

    def test_decision_without_basis_or_relief_notice_is_error(self):
        ld.update_issue(self.root, "2026-001", self.issue, {"处理方式": "审计决定"})
        _write(self.proj / "04_报告" / "审计决定书.md", "# 审计决定书\n未告知复议诉讼权利")
        codes = [f.code for f in cp.run_stage_gates(self.root, "2026-001", "处理")]
        self.assertIn("DECISION_RELIEF_MISSING", codes)

    def test_transfer_needs_recipient(self):
        ld.update_issue(self.root, "2026-001", self.issue, {"处理方式": "移送处理"})
        _write(self.proj / "04_报告" / "移送处理书.md", "# 移送处理书\n正文无对象")
        codes = [f.code for f in cp.run_stage_gates(self.root, "2026-001", "处理")]
        self.assertIn("TRANSFER_RECIPIENT_MISSING", codes)

    def test_archive_needs_catalog_match(self):
        _write(self.proj / "06_归档" / "卷内文件目录.md",
               "| 序号 | 文件 |\n|---|---|\n| 1 | 不存在的文件.md |")
        codes = [f.code for f in cp.run_stage_gates(self.root, "2026-001", "归档")]
        self.assertIn("ARCHIVE_MISMATCH", codes)


    def test_archive_catalog_accepts_official_document_numbers(self):
        """真实公文号里的 〔〕、全角（）和间隔号 · 不能被截断成假文件名。

        2026-11-09 真实案卷实测：景审资专报〔2026〕2号_…docx 被
        `_DOC_TOKEN_RE` 截成 `2号_…docx`，同时报“列出但不存在”和“目录外还有文件”。
        """
        names = [
            "景审资专报〔2026〕2号_PPP项目资本金不实及壳社会资本方问题_v6.3.docx",
            "景德镇市全市PPP项目专项审计调查报告（2026年8月·v28.0）.docx",
            "景德镇市全市政府投资PPP项目基本情况表（优化提升版v12_20260816）.xlsx",
        ]
        rows = []
        for i, name in enumerate(names, 1):
            _write(self.proj / "06_归档" / name, "x")
            rows.append(f"| {i} | {name} |")
        _write(self.proj / "06_归档" / "卷内文件目录.md",
               "| 序号 | 文件 |\n|---|---|\n" + "\n".join(rows))
        codes = [f.code for f in cp.run_stage_gates(self.root, "2026-001", "归档")]
        self.assertNotIn("ARCHIVE_MISMATCH", codes,
                         "真实公文号/全角括号/间隔号不应被当成目录不匹配：" + str(codes))


    def test_archive_missing_file_is_reported_once(self):
        """同一文件名在“文件名称”和“备注路径”各出现一次时，缺件只报一条。"""
        _write(self.proj / "06_归档" / "卷内文件目录.md",
               "| 序号 | 文件 |\n|---|---|\n| 1 | 缺失文件.md |\n| 2 | 缺失文件.md |")
        fs = [f for f in cp.run_stage_gates(self.root, "2026-001", "归档")
              if f.code == "ARCHIVE_MISMATCH" and "缺失文件.md" in f.message]
        self.assertEqual(len(fs), 1, "同一缺件被报了两遍：" + str(fs))


    def test_archive_write_catalog_builds_matching_index(self):
        _write(self.proj / "06_归档" / "审计决定书.md", "x")
        _write(self.proj / "06_归档" / "质量自查.md", "x")
        cp.main(["--root", str(self.root), "--project", "2026-001",
                 "--stage", "归档", "--write-catalog"])
        text = (self.proj / "06_归档" / "卷内文件目录.md").read_text(encoding="utf-8")
        self.assertIn("审计决定书.md", text)
        self.assertIn("质量自查.md", text)
        codes = [f.code for f in cp.run_stage_gates(self.root, "2026-001", "归档")]
        self.assertNotIn("ARCHIVE_MISMATCH", codes)

    def test_write_catalog_requires_archive_stage(self):
        with self.assertRaises(SystemExit) as cm:
            cp.main(["--root", str(self.root), "--project", "2026-001",
                     "--stage", "准备", "--write-catalog"])
        self.assertEqual(cm.exception.code, 2)

    def test_archive_warns_when_core_procedure_docs_missing(self):
        # 真实案卷的实施方案在 03_参考资料与模板；它不能被误报为缺件。
        _write(self.proj / "03_参考资料与模板" / "项目审计实施方案.docx", "x")
        _write(self.proj / "06_归档" / "质量自查.md", "x")
        _write(self.proj / "06_归档" / "卷内文件目录.md",
               "| 序号 | 文件 |\n|---|---|\n| 1 | 质量自查.md |")
        fs = [f for f in cp.run_stage_gates(self.root, "2026-001", "归档")
              if f.code == "ARCHIVE_PROC_MISSING"]
        self.assertEqual(len(fs), 1, "程序文书缺件应报一条 WARN：" + str(fs))
        self.assertEqual(fs[0].level, "WARN")
        self.assertIn("审计通知书", fs[0].message)
        self.assertNotIn("审计实施方案", fs[0].message)


    def test_archive_write_catalog_includes_external_glob(self):
        _write(self.proj / "07_审计文书" / "V39.xlsx", "x")
        cp.main(["--root", str(self.root), "--project", "2026-001",
                 "--stage", "归档", "--write-catalog",
                 "--include", "07_审计文书/*.xlsx"])
        text = (self.proj / "06_归档" / "卷内文件目录.md").read_text(encoding="utf-8")
        self.assertIn("V39.xlsx", text)
        self.assertIn("07_审计文书/V39.xlsx", text)
        codes = [f.code for f in cp.run_stage_gates(self.root, "2026-001", "归档")]
        self.assertNotIn("ARCHIVE_MISMATCH", codes)

    def test_archive_write_catalog_files_from_external_list(self):
        _write(self.proj / "07_审计文书" / "A.xlsx", "x")
        _write(self.proj / "07_审计文书" / "B.xlsx", "x")
        listing = self.root / "catalog_files.txt"
        listing.write_text("07_审计文书/A.xlsx\n07_审计文书/B.xlsx\n", encoding="utf-8")
        cp.main(["--root", str(self.root), "--project", "2026-001",
                 "--stage", "归档", "--write-catalog",
                 "--files-from", str(listing)])
        text = (self.proj / "06_归档" / "卷内文件目录.md").read_text(encoding="utf-8")
        self.assertIn("A.xlsx", text)
        self.assertIn("B.xlsx", text)
        codes = [f.code for f in cp.run_stage_gates(self.root, "2026-001", "归档")]
        self.assertNotIn("ARCHIVE_MISMATCH", codes)

    def test_files_from_requires_write_catalog(self):
        with self.assertRaises(SystemExit) as cm:
            cp.main(["--root", str(self.root), "--project", "2026-001",
                     "--files-from", "whatever.txt"])
        self.assertEqual(cm.exception.code, 2)

    def test_archive_write_catalog_marks_missing_files_from_list(self):
        listing = self.root / "catalog_missing.txt"
        listing.write_text("07_审计文书/不存在.xlsx\n", encoding="utf-8")
        cp.main(["--root", str(self.root), "--project", "2026-001",
                 "--stage", "归档", "--write-catalog",
                 "--files-from", str(listing)])
        text = (self.proj / "06_归档" / "卷内文件目录.md").read_text(encoding="utf-8")
        self.assertIn("不存在.xlsx", text)
        self.assertIn("缺失", text)
        codes = [f.code for f in cp.run_stage_gates(self.root, "2026-001", "归档")]
        self.assertIn("ARCHIVE_MISMATCH", codes)


class DeadlineTest(unittest.TestCase):
    def setUp(self):
        chain_setup(self)

    def test_declared_feedback_date_drives_the_deadline(self):
        """md 声明了反馈期限就按声明判——文书上写"×年×月×日前"，那天才是期限。"""
        _write(self.proj / "04_报告" / "审计报告征求意见稿.md",
               "---\n发出日期: 2026-10-01\n反馈期限: 2026-10-16\n---\n正文")
        fs = cp.run_deadline_gates(self.root, "2026-001", today="2026-10-20")
        hits = [f for f in fs if f.code == "FEEDBACK_OVERDUE"]
        self.assertEqual(len(hits), 1, [f.code for f in fs])
        self.assertIn("反馈期限 2026-10-16", hits[0].message)

    def test_declared_later_date_overrides_the_ten_day_default(self):
        """声明的期限晚于"发出起 10 日"时不得照默认误拦。
        本局取证单材料里 5 个工作日与 10 个工作日两种写法并存，工作日跨周末又比 10 个
        日历日晚——旧实现只按日历日 10 天判，会把仍在期内的文书报成超期。"""
        _write(self.proj / "04_报告" / "审计报告征求意见稿.md",
               "---\n发出日期: 2026-10-01\n反馈期限: 2026-10-26\n---\n正文")
        codes = [f.code for f in cp.run_deadline_gates(self.root, "2026-001",
                                                      today="2026-10-20")]
        self.assertNotIn("FEEDBACK_OVERDUE", codes)

    def test_deadline_day_itself_is_not_overdue(self):
        """"×日前反馈"含当日：到期日当天仍不算逾期，次日才算。"""
        _write(self.proj / "04_报告" / "审计报告征求意见稿.md",
               "---\n发出日期: 2026-10-01\n反馈期限: 2026-10-20\n---\n正文")
        self.assertNotIn("FEEDBACK_OVERDUE",
                         [f.code for f in cp.run_deadline_gates(self.root, "2026-001",
                                                                today="2026-10-20")])
        self.assertIn("FEEDBACK_OVERDUE",
                      [f.code for f in cp.run_deadline_gates(self.root, "2026-001",
                                                             today="2026-10-21")])

    def test_statutory_ten_day_default_still_blocks_when_undeclared(self):
        """没声明期限就退回 10 日反馈期口径，不得因为"没写期限"而放过征求意见程序。"""
        _write(self.proj / "04_报告" / "审计报告征求意见稿.md",
               "---\n发出日期: 2026-10-01\n---\n正文")
        fs = cp.run_deadline_gates(self.root, "2026-001", today="2026-10-20")
        hits = [f for f in fs if f.code == "FEEDBACK_OVERDUE"]
        self.assertEqual(len(hits), 1, [f.code for f in fs])
        self.assertIn("发出日 2026-10-01 起 10 日", hits[0].message)

    def test_no_objection_flag_suppresses_the_deadline(self):
        _write(self.proj / "04_报告" / "审计报告征求意见稿.md",
               "---\n发出日期: 2026-10-01\n视为无异议: 是\n---\n正文")
        codes = [f.code for f in cp.run_deadline_gates(self.root, "2026-001",
                                                      today="2026-10-20")]
        self.assertNotIn("FEEDBACK_OVERDUE", codes)

    def test_remediation_due_passed_is_warn(self):
        ld.update_issue(self.root, "2026-001", self.issue, {"整改到期日": "2026-10-01"})
        fs = cp.run_deadline_gates(self.root, "2026-001", today="2026-10-20")
        self.assertIn("REMEDY_OVERDUE", [f.code for f in fs if f.level == "WARN"])


class OfflineGateTest(unittest.TestCase):
    def setUp(self):
        chain_setup(self)

    def test_online_source_without_authorization_is_error(self):
        ld.update_issue(self.root, "2026-001", self.issue, {"依据来源": "联网核对"})
        codes = [f.code for f in cp.run_offline_gate(self.root, "2026-001")]
        self.assertIn("UNAUTHORIZED_ONLINE_SOURCE", codes)


class ReportNameVariantsTest(unittest.TestCase):
    """报告与处理阶段的文件匹配不能只认"审计报告…"这一种前缀。

    实测的漏检形状：`_draft_files` 只 glob `审计报告征求意见稿*.md`、
    `_formal_files` 只 glob `审计报告*.md`、移送只 glob `移送处理书*.md`。
    而随包发布的官方类型里就有"经济责任审计报告征求意见稿""经济责任审计报告"，
    移送处理书的官方题名更是"审计事项移送处理书"。经责项目照官式命名出文时，
    征求意见稿存在性那条（glob 是 `*征求意见稿*`）说"有"，而发出日期、复核区块、
    草拟未审这几项一概看不见——漏检不报错，只一切通过，是假绿里最坏的一种。
    """

    def setUp(self):
        chain_setup(self)

    def _write_doc(self, name, text):
        _write(self.proj / "04_报告" / (name + ".md"), text)

    def codes(self, stage="报告"):
        return [f.code for f in cp.run_stage_gates(self.root, "2026-001", stage)]

    def test_jingze_draft_is_seen_by_the_date_check(self):
        self._write_doc("经济责任审计报告征求意见稿", "---\n文书类型: 经济责任审计报告征求意见稿\n---\n正文\n")
        self.assertEqual(len(cp._draft_files(self.root, "2026-001")), 1,
                         "经责的征求意见稿没进 _draft_files，发出日期检查对它失效")
        self.assertIn("DRAFT_DATE_MISSING", self.codes())

    def test_jingze_formal_report_triggers_the_unreviewed_check(self):
        self._write_doc("经济责任审计报告", "---\n文书类型: 经济责任审计报告\n---\n正文\n")
        self.assertEqual(len(cp._formal_files(self.root, "2026-001")), 1,
                         "经责正式报告不被 _formal_files 认，草拟未审这条永远不触发")
        self.assertIn("UNREVIEWED_ISSUE", self.codes())

    def test_jingze_notice_counts_as_a_notice(self):
        """官方的经责审计通知书题名是"经济责任审计通知书"，前缀式 glob 会当它不存在。

        这一头的后果比误放更直接：项目照官式下了通知书，门禁仍报 NOTICE_MISSING，
        并且提前三日送达那两条（NOTICE_DATE_MISSING／NOTICE_TOO_LATE）根本没读过它。
        """
        _write(self.proj / "02_准备" / "经济责任审计通知书.md",
               "---\n送达日期: 2026-09-20\n---\n正文")
        self.assertEqual(
            [p.name for p in sorted((self.proj / "02_准备").glob("*审计通知书*.md"))],
            ["经济责任审计通知书.md"])
        codes = [f.code for f in cp.run_stage_gates(self.root, "2026-001", "准备")]
        self.assertNotIn("NOTICE_MISSING", codes, str(codes))

    def test_issue_catalog_is_not_mistaken_for_a_formal_report(self):
        """"未在审计报告中反映的问题清单"名里有"报告"，但不是报告——别把它当正式报告。

        这条是修 glob 时自己埋的反向坑：放宽成"名里含报告"就把这份清单也认成报告，
        于是台账还有草拟时就报 UNREVIEWED_ISSUE、清单缺复核区块时报 REVIEW_BLOCK_MISSING。
        """
        self._write_doc("未在审计报告中反映的问题清单",
                        "---\n文书类型: 未在审计报告中反映的问题清单\n---\n"
                        "| 问题编号 | 不予反映的理由 |\n|---|---|\n| WT-001 | 已另行整改 |\n")
        self.assertEqual(cp._formal_files(self.root, "2026-001"), [],
                         "问题清单被当成正式报告，会凭空造出报告阶段的缺项")
        codes = self.codes()
        self.assertNotIn("UNREVIEWED_ISSUE", codes, str(codes))
        self.assertNotIn("REVIEW_BLOCK_MISSING", codes, str(codes))


    def test_official_transfer_title_is_recognised(self):
        """移送处理书的官方题名是"审计事项移送处理书"，照官式命名不该被当成没出文。

        这条方向的教训：glob 只认前缀时，移送那一项是**误拦**——文件写了移送对象也照样
        报 TRANSFER_RECIPIENT_MISSING，因为门禁根本没看见这份文件。
        征求意见稿与正式报告则是反方向（误放）。同一个缺陷两头都伤。
        """
        ld.update_issue(self.root, "2026-001", self.issue, {"处理方式": "移送处理"})
        self._write_doc("审计事项移送处理书",
                        "---\n文书类型: 移送处理书\n移送对象: 某某纪委监委\n"
                        "---\n正文：已移送某某纪委监委处理。\n")
        codes = self.codes("处理")
        self.assertNotIn("TRANSFER_RECIPIENT_MISSING", codes,
                         "照官方题名命名并写明移送对象的移送处理书被误拦")


class ReportScopeTest(unittest.TestCase):
    """门禁报告必须写清"这次查了什么"。

    真实盘上撞到的坑：同一分钟内先后两份 门禁_all_*.md，一份是全量（8 条）、
    一份是 --stage 准备（6 条），文件名和内容都看不出差别。拿着 6/1 那份当基线
    去比 8/2，就会把"别人的阶段限定跑"读成"门禁回退"，反过来也一样。
    跨项目跑更直接：报告里只写 WT-001，两个项目都有 WT-001，读的人无法归位。
    """

    def setUp(self):
        self.root, self.proj = make_root(self)

    def _log_dir(self):
        return self.root / "_系统" / "日志"

    def _reports(self):
        return sorted(p.name for p in self._log_dir().glob("门禁_*.md"))

    def test_stage_scoped_report_is_distinguishable(self):
        cp.main(["--root", str(self.root), "--project", "2026-001", "--stage", "准备"])
        scoped = self._reports()
        self.assertEqual(len(scoped), 1, str(scoped))
        self.assertIn("准备", scoped[0], "阶段限定的报告文件名要带阶段，否则与全量报告同名难分")
        body = (self._log_dir() / scoped[0]).read_text(encoding="utf-8")
        self.assertIn("阶段：准备", body, "报告正文要写明本次只查了哪个阶段")
        cp.main(["--root", str(self.root), "--project", "2026-001"])
        full = [n for n in self._reports() if n not in scoped]
        self.assertEqual(len(full), 1, str(self._reports()))
        self.assertNotIn("准备", full[0], "全量报告不得带上阶段名")
        body = (self._log_dir() / full[0]).read_text(encoding="utf-8")
        self.assertIn("阶段：全部", body)

    def test_cross_project_report_names_the_project(self):
        bs.ensure_project(self.root, "2026-002", "某某局二", "预算执行审计")
        item = ld.add_item(self.root, "2026-001", {"事项名称": "三公经费"})
        ld.add_issue(self.root, "2026-001", {
            "来源事项": item, "问题标题": "超标准接待",
            "问题大类": "二·采购招标", "问题类型": "2.4 招标程序不合规",
            "风险等级": "高风险", "问题类别": "违反中央八项规定精神",
            "依据法规": "《审计法》", "依据条款": "第四十九条",
            "依据全文状态": "有全文", "依据来源": "本地法规库",
            "底稿编号": "DG-900", "证据编号": "ZJ-900",
            "处理方式": "不予处理", "整改要求": "r", "整改状态": "未整改",
            "流转状态": "草拟", "责任类型": "不适用"})
        rc = cp.main(["--root", str(self.root), "--all"])
        self.assertEqual(rc, 2, "缺底稿必须报错，否则本用例没有可归位的行")
        name = [n for n in self._reports()][-1]
        rows = [ln for ln in (self._log_dir() / name).read_text(encoding="utf-8")
                .splitlines() if ln.startswith("| ") and "DG_MISSING" in ln]
        self.assertEqual(len(rows), 1, "\n".join(rows))
        self.assertIn("2026-001", rows[0],
                      "跨项目报告必须写明这条属于哪个项目：两个项目都有 WT-001")
        cells = [c.strip() for c in rows[0].strip("|").split("|")]
        self.assertEqual(cells[0], "ERROR", "表格第一列仍是级别，项目列不能把顺序打乱")
        self.assertIn("2026-001", cells, str(cells))


class IndexRenderTest(unittest.TestCase):
    """`索引.md` 是审计组每天看的那张纸：范围、计数、期限三样都得自洽且齐。

    真修掉的两处：表头计数原先只算不带 `--stage` 那遍，出现过"表头 ERROR：0"
    而下面列出三条未来阶段的 ERROR；"各阶段缺失项"一节原先其实只跑当前阶段分支，
    归档缺什么在这张纸上是隐形的。另补 处理方式分布 与 反馈期限——
    规格 §5 说三处程序性时限都要进索引，反馈期限写在文书元数据里，以前没列。
    """

    def setUp(self):
        chain_setup(self)

    def test_index_table_and_header_counts_agree(self):
        text = cp.build_index(self.root, "2026-001")
        rows = [ln for ln in text.splitlines() if ln.startswith("| ") and "|" in ln[2:]]
        body = [r for r in rows if not r.startswith("|---")]
        data = [r for r in body if "级别" not in r]
        errs = sum(1 for r in data if "| ERROR |" in r)
        warns = sum(1 for r in data if "| WARN |" in r)
        self.assertIn(f"- 全部阶段 ERROR：{errs}，WARN：{warns}", text,
                      "表头计数与表格行数不一致：\n" + text[:400])
        self.assertGreater(errs, 0, "空骨架的索引本该有缺项，0 条说明这一节没跑")
        stages = {r.split("|")[1].strip() for r in data}
        self.assertIn("归档", stages,
                      "未来阶段的缺项没被列出来，推进前看不见要补什么：" + str(stages))
        self.assertTrue(stages <= (cp.STAGE_GATED | {"当前"}),
                        "阶段列出现了没有门禁分支的名字：" + str(stages))
        self.assertIn("当前阶段范围内 ERROR：", text, "少了区分当前范围与全阶段的第二行计数")

    def test_index_shows_deadline_and_disposition_mix(self):
        _write(self.proj / "04_报告" / "审计报告征求意见稿.md",
               "---\n发出日期: 2026-10-08\n反馈期限: 2026-10-25\n视为无异议: 是\n---\n正文\n\n"
               "## 复核意见\n- 复核人：张三\n- 日期：2026-10-09\n")
        ld.update_issue(self.root, "2026-001", self.issue, {"处理方式": "审计处罚"})
        text = cp.build_index(self.root, "2026-001")
        self.assertIn("反馈期限（文书上写明的到期日）：审计报告征求意见稿→2026-10-25", text,
                      "索引没列出文书上写明的反馈到期日")
        self.assertIn("处理方式分布：审计处罚 1 项", text,
                      "索引没统计各档处理方式的条数：" + text[-600:])
        self.assertIn("通知书送达／征求意见稿发出：", text)
        self.assertIn("审计报告征求意见稿→2026-10-08", text)
