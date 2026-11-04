# -*- coding: utf-8 -*-
"""M3 双跑装置的常驻判据：干净跑必须绿，三种 canary 各必须红且点名。

为什么"同一个用例断言两条相反结果"是交付条件：只断言绿的判据，第二天就变成恒绿的装饰。
本文件每个红用例都要求报告**点名到具体列 / 具体编号 / 具体门禁码**，不点名就是瞎。

真案那一档（spec §双跑装置要求的 (b) 臂）不在这里：把 `D:\\审计业务` 的某一案拷进仓库当
夹具，等于把办案内容写进工具仓 —— 本次重构自己定的规矩就是"涉密材料不进库"。所以
真案臂做成操作者脚本 `scripts/prove_dual_run_on_real_root.py`（业务根挂载时手动跑，
读数落 `.superpowers/refactor/`），而本文件的合成夹具按真案**实测出来的形状**造：
三个项目共用同一批业务编号、空链接列、金额写成 `2.3万`、开放词表列有多套写法。
见 KNOWN_GAPS N104。
"""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from auditengine import bootstrap as bs, dualrun, gates, ledger, lib  # noqa: E402
from auditengine import csvstore  # noqa: E402


def synth_root(with_second_project=True):
    """造一个"像真案"的根：编号跨项目重复、空链接列、金额是文本、开放词表多写法。"""
    tmp = tempfile.TemporaryDirectory()
    root = Path(tmp.name)
    (root / "_系统").mkdir(parents=True, exist_ok=True)
    bs.bootstrap_root(root)
    codes = ["2026-100", "2026-101"] if with_second_project else ["2026-100"]
    for code in codes:
        bs.ensure_project(root, code, "某某局", "预算执行审计")
    for code in codes:
        # 两个项目各自都有 SX-001 / WT-001 / ZJ-001 —— 真案实测就是这样（跨项目重号）
        ledger.add_item(root, code, {"事项名称": "隐性债务与财政风险", "完成状态": "已完成"})
        ledger.add_issue(root, code, {
            "来源事项": "SX-001", "问题标题": "政府付费与绩效结果脱钩",
            "涉及金额": "2.3万", "问题大类": "七·隐性债务与财政风险",
            "风险等级": "高风险", "问题类别": "违反财政财务制度",
            "处理方式": "报告披露", "整改状态": "未整改", "流转状态": "草拟",
            "责任类型": "不适用", "底稿编号": "DG-001", "报告编号": "BG-001"})
        # 第二条问题**不挂来源事项**：空链接列在真案里也存在
        ledger.add_issue(root, code, {"问题标题": "尚未挂事项的问题",
                                      "涉及金额": "23000", "风险等级": "中风险",
                                      "处理方式": "不予处理", "整改状态": "未整改",
                                      "流转状态": "草拟", "责任类型": "不适用",
                                      "问题大类": "一·财政财务", "问题类别": "违反财政财务制度"})
        ledger.add_evidence(root, code, {"问题编号": "WT-001", "证据名称": "付费拨付明细表",
                                         "取证方式": "调阅+核对", "证据来源": "财政局",
                                         "完整性": "完整"})
        ledger.add_evidence(root, code, {"问题编号": "WT-002", "证据名称": "绩效考核台账",
                                         "取证方式": "纸质复印", "证据来源": "财务室",
                                         "完整性": "缺失"})
    lib.write_csv(root / lib.DICT_DIR / "事项字典_本局口径.csv", [
        {"条目号": "DS-0001", "专业审计": "企业", "专业审计细分": "", "业务分类": "财务",
         "审计事项": "财务收支", "事项说明": "", "核验状态": "本局口径", "来源文号": "",
         "来源文件": "本局口径表", "源文件SHA256": "a" * 64, "接收时间": "2026-10-28",
         "扩展说明": "", "备注": ""}], lib.ITEM_DICT_HEADER)
    return root, tmp


class DualRunCleanTest(unittest.TestCase):
    def setUp(self):
        self.src, self.keep = synth_root()
        self.addCleanup(self.keep.cleanup)
        self.work = Path(tempfile.mkdtemp(prefix="dualrun_test_"))
        self.addCleanup(lambda: shutil.rmtree(self.work, ignore_errors=True))

    def run_device(self, canary=None, work=None):
        return dualrun.run(self.src, work=work or self.work, canary=canary or "")

    # ------------------------------------------------------------------ 绿的那一半

    def test_clean_case_is_green_across_all_layers(self):
        rc, payload = self.run_device()
        self.assertEqual(payload["counts"], {k: 0 for k in dualrun.LAYER_KEYS},
                         payload["report"])
        self.assertEqual(rc, 0, payload["report"])
        self.assertEqual(payload["source_write"], False)
        self.assertEqual(payload["cases"], ["2026-100", "2026-101"])

    def test_clean_case_actually_compared_something(self):
        """绿必须建立在"真的比过东西"上：比的文件清单要能数出来。

        一条什么都不比的判据和一条全对的判据在 counts 全 0 时长得一模一样 ——
        这是本仓栽过最多次的坑，所以清单本身是断言对象。
        """
        rc, payload = self.run_device()
        self.assertEqual(rc, 0, payload["report"])
        compared = payload["compared"]
        # 两案 × 3 张台账 + 项目台账 + 3 张单文件字典 + 1 份事项字典版本文件
        self.assertEqual(len(compared), 2 * 3 + 1 + 3 + 1, compared)
        for name in ("事项清单.csv", "问题台账.csv", "证据台账.csv"):
            self.assertEqual(sum(1 for c in compared if c.endswith(name)), 2, compared)
        self.assertIn("_系统/项目台账.csv", compared)
        self.assertIn(f"{lib.DICT_DIR}/事项字典_本局口径.csv", compared)
        self.assertIn("_系统/资料类别编码.csv", compared)

    # ------------------------------------------------------------------ 红的那一半

    def test_canary_field_breaks_layer3_and_names_the_column(self):
        rc, payload = self.run_device(canary="field:本质发现", work=self.work / "f")
        self.assertEqual(rc, 1, "field canary 没让装置红 ⇒ 第③层是摆设")
        # 两个项目各有一行命中（canary 打的是 row_no 最小的那一行，跨项目都命中）
        self.assertGreaterEqual(payload["injected"], 1, payload["report"])
        self.assertGreaterEqual(payload["counts"]["layer3"], 1, payload["report"])
        self.assertIn("本质发现", payload["report"], "红了但没点名是哪一列")
        self.assertIn("问题台账.csv", payload["report"], "红了但没说在哪张表")

    def test_canary_seq_breaks_layer2_and_names_the_id(self):
        rc, payload = self.run_device(canary="seq", work=self.work / "s")
        self.assertEqual(rc, 1, "seq canary 没让装置红 ⇒ 第②层是摆设")
        self.assertGreaterEqual(payload["injected"], 1)
        self.assertIn("ZJ-001", payload["report"], "编号变了却没在报告里出现")

    def test_canary_gate_breaks_layer5_and_names_the_code(self):
        # 先测出一个**真在响**的码，不用我猜的码
        arms, cases = dualrun.prepare(self.src, self.work / "probe")
        csvstore.import_csv(arms["new"], replace=True)
        csvstore.export_csv(arms["new"])
        ms, _rc, _fs = dualrun.findings_multiset(arms["old"], "2026-100")
        self.assertTrue(ms, "旧臂一条门禁结论都没有 ⇒ 本用例没法判第⑤层")
        code = sorted(k[0] for k in ms)[0]
        rc, payload = self.run_device(canary="gate:" + code, work=self.work / "g")
        self.assertEqual(rc, 1, f"gate:{code} canary 没让装置红 ⇒ 第⑤层是摆设")
        self.assertGreaterEqual(payload["injected"], 1,
                                "注入数为 0 ⇒ 所谓红是巧合，不是这条 canary 造成的")
        self.assertIn(code, payload["report"], "红了但报告没点名那个码")

    def test_unknown_canary_target_reports_blindness_not_success(self):
        """canary 指到一个不存在的码时，必须报"注入没生效"而不是悄悄绿过去。"""
        rc, payload = self.run_device(canary="gate:NO_SUCH_CODE_AT_ALL",
                                      work=self.work / "gn")
        self.assertEqual(rc, 1)
        self.assertIn("注入没生效", payload["report"])

    def test_bogus_canary_name_is_a_device_error_not_a_green(self):
        with self.assertRaises(dualrun.DualRunError):
            self.run_device(canary="nonsense:whatever")

    # --------------------------------------------------------- 每一层各自被制造过一次

    def arms_after_clean_run(self, work=None):
        """跑一次干净双跑，返回 (arms, cases, payload)。"手动制造差异"的几条用例共用。"""
        work = Path(work) if work else self.work / "clean"
        rc, payload = dualrun.run(self.src, work=work)
        self.assertEqual(rc, 0, payload["report"])
        return {"old": work / "old", "new": work / "new"}, dualrun.case_dirs(work / "old"), payload

    def test_layer1_names_a_header_mismatch(self):
        """把新臂导出的一张表头改掉，第①层必须点名到那张文件。"""
        arms, cases, _payload = self.arms_after_clean_run(self.work / "l1")
        victim = next(arms["new"].rglob("问题台账.csv"))
        raw = victim.read_bytes()
        victim.write_bytes(raw.replace("问题编号".encode(), "编号".encode(), 1))
        problems = {k: [] for k in dualrun.LAYER_KEYS}
        dualrun._compare_csv_arms(arms, cases, problems)
        self.assertTrue(problems["layer1"], "改了表头却没被第①层发现")
        self.assertIn("问题台账.csv", problems["layer1"][0])

    def test_layer3_does_not_normalize_money(self):
        """spec 点名的一条：`2.3万` 与 `23000` 不许被当成相等。

        这是四层里最容易骗人的一层：任何"顺手做个数值归一"都会让真实的口径差异
        在双跑里消失，而钱的口径差异恰恰是要报的东西。
        """
        arms, cases, _payload = self.arms_after_clean_run(self.work / "l3")
        rows_old = lib.read_csv(next(arms["old"].rglob("问题台账.csv")), lib.ISSUE_HEADER)
        self.assertEqual({r["涉及金额"] for r in rows_old}, {"2.3万", "23000"},
                         "夹具没造出两种金额写法，本用例判不到它想判的东西")
        conn = csvstore.db.connect(arms["new"])
        n = conn.execute('UPDATE issue SET "涉及金额"=? WHERE "涉及金额"=?',
                         ("23000", "2.3万")).rowcount
        conn.commit()
        conn.close()
        self.assertGreaterEqual(n, 1, "夹具里的 2.3万 没进到库，本用例是空的")
        csvstore.export_csv(arms["new"])
        problems = {k: [] for k in dualrun.LAYER_KEYS}
        dualrun._compare_csv_arms(arms, cases, problems)
        self.assertTrue(problems["layer3"], "金额被归一了而第③层没反应 ⇒ 它在偷偷归一")
        self.assertIn("涉及金额", "\n".join(problems["layer3"]))

    def test_layer4_catches_a_silently_fixed_enum_value(self):
        """旧行里一个越界枚举值，新路若"顺手改好"，第④层必须报两边违规集合不等。

        两头都要证明，否则这条是单向的：
        (a) 两边都带同一个越界值 ⇒ 第④层**不该**报（报了就是误伤）；
        (b) 新路把它改成合法值 ⇒ 第④层必须报（不报就是在掩护静默改良）。
        """
        arms, cases, _payload = self.arms_after_clean_run(self.work / "l4")
        first = next(iter(cases))
        scope = {first: cases[first]}
        path = next(arms["old"].rglob("问题台账.csv"))
        rows = lib.read_csv(path, lib.ISSUE_HEADER)
        rows[0]["整改状态"] = "拒不整改"      # ENUMS 之外的值：旧路照写，只有门禁会报
        lib.write_csv(path, rows, lib.ISSUE_HEADER)
        # 前置：第④层自己的取值器必须认得这个越界值。（不拿"门禁会不会报"当前置 ——
        # 实测该案停在准备阶段，越界的 `整改状态` 在这一阶段不进任何 finding；那是门禁的
        # 阶段口径，不是第④层的事。第一版我选了 `风险等级`，实测它根本不在 ENUMS 的
        # 17 个键里（那是个自由文本列），越界判定当然不会响 —— 选错列比写错断言更隐蔽。）
        viol = dualrun.enum_violations(rows, lib.ISSUE_HEADER, "issue")
        self.assertIn(("WT-001", "整改状态", "拒不整改"), viol,
                      f"越界值没被第④层的取值器认出来：{viol}")
        conn = csvstore.db.connect(arms["new"])
        conn.execute('UPDATE issue SET "整改状态"=? WHERE row_no='
                     '(SELECT MIN(row_no) FROM issue)', ("拒不整改",))
        conn.commit()
        conn.close()
        csvstore.export_csv(arms["new"])
        problems = {k: [] for k in dualrun.LAYER_KEYS}
        dualrun._compare_csv_arms(arms, scope, problems)
        self.assertEqual(problems["layer4"], [],
                         "两边都带同一个越界值却被报成不等 ⇒ 第④层在误伤")
        # 现在让新路"把它改好"：越界值变成合法值 —— 集合就不同了，必须被抓
        conn = csvstore.db.connect(arms["new"])
        conn.execute('UPDATE issue SET "整改状态"=? WHERE "整改状态"=?',
                     ("未整改", "拒不整改"))
        conn.commit()
        conn.close()
        csvstore.export_csv(arms["new"])
        problems = {k: [] for k in dualrun.LAYER_KEYS}
        dualrun._compare_csv_arms(arms, scope, problems)
        self.assertTrue(problems["layer4"],
                        "新路偷偷把越界枚举改合法了，第④层却没说 ⇒ 它在掩护静默改良")

    def test_layer5_catches_a_real_gate_divergence_end_to_end(self):
        """不走 canary，直接让新臂多一条门禁结论：第⑤层必须报不等。

        第⑤层有两种证明：注入一条（上面测了），或端到端真的跑出不同结论（这条）。
        第一版我用"删一份 md 文书"制造差异，结果两侧结论一模一样 —— 那个案子里没有
        任何门禁在数文书数量，我造的其实是个**空差异**，而用例差点就这么绿过去。
        现在改成往新臂的问题台账里多塞一行：实测这确实多出结论（`after_old != after_new`
        是跑出来的，不是我推的）。本条判据依赖的是"两臂行数不同"，不依赖那行的枚举值。
        """
        arms, cases, _payload = self.arms_after_clean_run(self.work / "l5")
        before_old, rc_old, _ = dualrun.findings_multiset(arms["old"], "2026-100")
        before_new, rc_new, _ = dualrun.findings_multiset(arms["new"], "2026-100")
        self.assertEqual((before_old, rc_old), (before_new, rc_new),
                         "两臂本来就不等，后面的断言判不到我加的那一行")
        self.assertTrue(before_old, "旧臂一条门禁结论都没有，多重集比较判不到任何东西")
        path = next(arms["new"].rglob("问题台账.csv"))
        rows = lib.read_csv(path, lib.ISSUE_HEADER)
        rows.append(dict(rows[0], 问题编号="WT-999", 风险等级="极高"))
        lib.write_csv(path, rows, lib.ISSUE_HEADER)
        after_old, _rc_o, _ = dualrun.findings_multiset(arms["old"], "2026-100")
        after_new, _rc_n, _ = dualrun.findings_multiset(arms["new"], "2026-100")
        self.assertEqual(before_old, after_old, "旧臂被动了，本用例的前提不成立")
        self.assertNotEqual(after_old, after_new,
                            "加了一行越界值而新臂门禁结论条数没变 ⇒ 没有门禁在数它，"
                            "本用例的差异是空的")
        problems = {k: [] for k in dualrun.LAYER_KEYS}
        injected = dualrun.compare_gates({"2026-100": cases["2026-100"]}, arms, problems)
        self.assertEqual(injected, 0, "没给 drop_from_new 却报注入")
        self.assertTrue(problems["layer5"],
                        f"新臂多一条结论而第⑤层判等 ⇒ 它只在看 rc（旧 {len(after_old)} / "
                        f"新 {len(after_new)}）")

    # ---------------------------------------------------------------- 写面与只读性

    def test_device_never_writes_into_the_source_root(self):
        """写围栏：lib.log 与 gates._write_report 的目标都必须落在 work 里面。

        只比"源根没变"不够 —— 那能证明没写坏，证明不了"是装置自己不去写"而不是
        恰好没触发那条代码。这里直接把两个写入口盯住。
        """
        seen = []
        real_log = lib.log
        real_rep = gates._write_report

        def spy_log(root, line):
            seen.append(Path(root))
            return real_log(root, line)

        def spy_report(root, target, findings, stage=None, **kw):
            seen.append(Path(root))
            return real_rep(root, target, findings, stage=stage, **kw)

        lib.log = spy_log
        gates._write_report = spy_report
        try:
            rc, payload = self.run_device()
        finally:
            lib.log = real_log
            gates._write_report = real_rep
        self.assertEqual(rc, 0, payload["report"])
        work = Path(payload["work"]).resolve()
        self.assertTrue(seen, "两个写入口一次都没被调到 ⇒ 本用例其实什么都没盯")
        for target in seen:
            self.assertEqual(work.drive, target.drive, "写面与 work 不在同一个盘")
            self.assertTrue(str(target.resolve()).startswith(str(work)),
                            f"写面 {target} 落在 work（{work}）之外")
            self.assertNotIn("审计业务", str(target), "写面落进了真业务根")

    def test_source_root_fingerprint_is_unchanged_after_run(self):
        before = {p.name: p.stat().st_mtime_ns for p in self.src.rglob("*.csv") if p.is_file()}
        rc, payload = self.run_device()
        self.assertEqual(rc, 0)
        after = {p.name: p.stat().st_mtime_ns for p in self.src.rglob("*.csv") if p.is_file()}
        self.assertEqual(before, after, "源根的 CSV 被装置改过")
        self.assertFalse(payload["source_write"])

    def test_prepare_does_not_shrink_the_copy_when_case_is_selected(self):
        """`--case` 只缩小比较范围，不缩小拷贝。

        实测教训：第一版连拷贝一起缩小，新臂 import 时因"台账里有 2026-101、盘上没这个
        目录"直接 ValueError —— 装置自己造了一个源根里不存在的状态，那条红既不是新路缺陷
        也不是源根问题，纯属仪器自伤。
        """
        arms, cases = dualrun.prepare(self.src, self.work / "scope", only_case="2026-100")
        self.assertEqual(sorted(cases), ["2026-100", "2026-101"],
                         "被点名的案子以外的目录不该不见")
        for arm in arms.values():
            self.assertTrue((arm / "2026-101_某某局_预算执行").is_dir(),
                            "只拷了一个案子 ⇒ 项目台账与盘上目录不一致")
        rc, payload = dualrun.run(self.src, work=self.work / "scope2", only_case="2026-100")
        self.assertEqual(rc, 0, payload["report"])
        self.assertEqual(payload["cases"], ["2026-100"], "比较范围没被缩小")


class DeviceRefusalTest(unittest.TestCase):
    def test_unknown_case_is_a_device_error(self):
        src, keep = synth_root(with_second_project=False)
        self.addCleanup(keep.cleanup)
        work = Path(tempfile.mkdtemp(prefix="dualrun_refuse_"))
        with self.assertRaises(dualrun.DualRunError):
            dualrun.run(src, work=work, only_case="2099-777")

    def test_roster_entry_without_a_directory_is_refused(self):
        """台账里有个号、盘上没目录：装置必须拒绝而不是"就当没有这个案子"。"""
        src, keep = synth_root()
        self.addCleanup(keep.cleanup)
        shutil.rmtree(next(p for p in src.iterdir() if p.name.startswith("2026-101")))
        with self.assertRaises(dualrun.DualRunError):
            dualrun.prepare(src, Path(tempfile.mkdtemp(prefix="dualrun_refuse2_")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
