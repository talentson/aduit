# -*- coding: utf-8 -*-
"""契约测试：把 check_skill_docs.py 的判定拆成可定位的用例。
本文件故意严格——技能或脚本还没交付时应当失败，不允许用 skip 蒙过去。"""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from auditengine import doc_contract as sd  # noqa: E402


class FrontmatterTest(unittest.TestCase):
    def test_name_matches_dir(self):
        for n in sd.ALL_SKILLS:
            fm = sd.load_frontmatter(sd.SKILLS_DIR / n / "SKILL.md")
            self.assertEqual(fm.get("name"), n, f"{n} 的 frontmatter name 与目录名不符")

    def test_description_size_and_trigger(self):
        for n in sd.ALL_SKILLS:
            desc = str(sd.load_frontmatter(sd.SKILLS_DIR / n / "SKILL.md").get("description", ""))
            self.assertGreaterEqual(len(desc), 60, f"{n} description 过短，兜不住触发场景")
            self.assertLessEqual(len(desc), 1024, f"{n} description 超过 1024 字符")
            self.assertTrue(any(k in desc for k in ("使用", "Use when", "当")), f"{n} 没写触发条件")

    def test_frontmatter_parser_rejects_missing_block(self):
        p = Path(tempfile.mkdtemp()) / "SKILL.md"
        p.write_text("# 没有 frontmatter\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            sd.load_frontmatter(p)


class ReferenceTest(unittest.TestCase):
    def test_absolute_shared_ref_resolves_to_standards_dir(self):
        # 回归：正则吞掉 audit-standards\\ 前缀时，共享层文件会被解析到引用方自己的目录，
        # 明明存在却报"不存在"。这一条锁住那个修法。
        p = sd.SKILLS_DIR / "audit-prepare" / "SKILL.md"
        refs = sd.referenced_files(p)
        self.assertTrue(any(r.startswith("C:") for r in refs), "audit-prepare 应含绝对引用")
        bad = [r for r in refs
               if (r.startswith("C:") and not Path(r).exists())
               or (not r.startswith("C:") and sd._resolve(sd.SKILLS_DIR / "audit-prepare", r)
                   and not sd._resolve(sd.SKILLS_DIR / "audit-prepare", r).exists())]
        self.assertEqual(bad, [], f"绝对引用解析错误: {bad}")

    def test_all_referenced_paths_exist(self):
        missing = [x for x in sd.check_all() if "引用了不存在" in x or "引用无法解析" in x]
        self.assertEqual(missing, [], "存在悬空引用：\n" + "\n".join(missing))


class ScriptTest(unittest.TestCase):
    def test_shared_layer_has_all_scripts(self):
        for f in sd.SCRIPTS:
            self.assertTrue((sd.STANDARDS / "scripts" / f).exists(), f"缺脚本 {f}")


class PluginTest(unittest.TestCase):
    def test_complete_plugins_structure_and_size(self):
        for t in sd.COMPLETE_TYPES:
            p = sd.STANDARDS / "references" / "audit-types" / f"{t}.md"
            self.assertTrue(p.exists(), f"{t}.md 缺失")
            text = p.read_text(encoding="utf-8")
            for sec in sd.PLUGIN_SECTIONS:
                self.assertIn(sec, text, f"{t}.md 缺二级标题 {sec}")
            self.assertGreaterEqual(len(text), 1200, f"{t}.md 字数不足 {len(text)}")
            self.assertNotIn("待补充", text, f"{t}.md 完整插件不得留待补充")

    def test_stub_plugins_declare_incomplete(self):
        for t in sd.STUB_TYPES:
            p = sd.STANDARDS / "references" / "audit-types" / f"{t}.md"
            self.assertTrue(p.exists(), f"{t}.md 缺失")
            self.assertIn("本类型插件尚未完成", p.read_text(encoding="utf-8"), f"{t}.md 未声明未完成")


class NoEnumCopyTest(unittest.TestCase):
    def test_no_value_range_copied_into_docs(self):
        hits = [x for x in sd.check_all() if "复制了" in x]
        self.assertEqual(hits, [], "文档复制了值域副本（权威定义只在 audit_lib.ENUMS）：\n"
                                   + "\n".join(hits))


class TriggerDisjointTest(unittest.TestCase):
    def test_no_two_skills_share_a_trigger_phrase(self):
        hits = [x for x in sd.check_all() if "触发词重叠" in x]
        self.assertEqual(hits, [], "技能之间触发词互相吞并，命中会不稳定：\n" + "\n".join(hits))


class DictHeaderContractTest(unittest.TestCase):
    """字典表头契约的可达性证明：把违规写进临时副本，检查器必须报出来。

    检查器没被违规触发过就等于没验证过——本包已多次踩到"零问题其实是零检测"。
    """

    def _copy_skills(self, tmp):
        import shutil
        dst = Path(tmp) / "skills"
        shutil.copytree(sd.SKILLS_DIR, dst, ignore=shutil.ignore_patterns("__pycache__"))
        return dst

    def test_header_copy_is_detected_and_absence_too(self):
        import shutil
        with tempfile.TemporaryDirectory() as tmp:
            dst = self._copy_skills(tmp)
            self.assertEqual(sd.check_dict_headers(dst), [])      # 起点：干净副本必须为 0
            script = dst / "audit-standards" / "scripts" / "dictionary.py"
            with script.open("a", encoding="utf-8") as fh:
                fh.write('\n\nITEM_DICT_HEADER = ["条目号", "假列"]\n')
            found = sd.check_dict_headers(dst)
            self.assertTrue(any("ITEM_DICT_HEADER" in p for p in found), found)
            shutil.move(str(dst / "audit-standards" / "scripts" / "dictionary.py"),
                        str(dst / "gone.py"))
            self.assertTrue(any("dictionary.py" in p for p in sd.check_dict_headers(dst)))


class TemplateInventoryContractTest(unittest.TestCase):
    """官方骨架清单 ↔ templates/ 的双向漂移都要被报出来。

    同 DictHeaderContractTest 的规矩：先证明干净副本返回空，再把违规做进去。
    单向检查会漏——只查"清单有盘上没"时，随手扔进 templates 的骨架永远不被登记，
    下一个人以为可以删掉它。
    """

    def _copy_skills(self, tmp):
        dst = Path(tmp) / "skills"
        shutil.copytree(sd.SKILLS_DIR, dst, ignore=shutil.ignore_patterns("__pycache__"))
        return dst

    def test_both_directions_of_drift_are_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            dst = self._copy_skills(tmp)
            self.assertEqual(sd.check_template_inventory(dst), [])   # 起点：干净副本必须为 0
            tpl = dst / "audit-standards" / "templates"
            first = sorted(tpl.glob("*.docx"))[0]
            name = first.stem
            first.unlink()
            found = sd.check_template_inventory(dst)
            self.assertEqual(len(found), 1, found)
            self.assertIn("列了但 templates/ 没有骨架", found[0])
            self.assertIn(name, found[0])
            first.write_bytes(b"")                                   # 放回，改测另一向
            (tpl / "野骨架.docx").write_bytes(b"")
            found = sd.check_template_inventory(dst)
            self.assertEqual(len(found), 1, found)
            self.assertIn("未登记", found[0])
            self.assertIn("野骨架", found[0])

    def test_missing_inventory_doc_is_itself_a_problem(self):
        with tempfile.TemporaryDirectory() as tmp:
            dst = self._copy_skills(tmp)
            (dst / "audit-standards" / "references" / sd.INVENTORY_DOC).unlink()
            found = sd.check_template_inventory(dst)
            self.assertEqual(len(found), 1, found)
            self.assertIn(sd.INVENTORY_DOC, found[0])

    def test_inventory_listed_every_shipped_skeleton(self):
        # 真机断言：28 份骨架（9 表格式 + 19 公文类）都得在清单里挂号。
        on_disk = {p.stem for p in (sd.STANDARDS / "templates").glob("*.docx")}
        self.assertEqual(len(on_disk), 28, sorted(on_disk))
        self.assertEqual(sd.check_template_inventory(sd.SKILLS_DIR), [])


class BasisLookupWiringTest(unittest.TestCase):
    """依据线索查询（find_basis）必须真的接进技能链，而不只是躺在脚本目录里。

    写法沿用本文件既有约定：断言的是"接线存在"，不是"内容正确"；
    命令可运行性用临时根参数化（照搬 helpers 的教训：硬编码根路径的检查器
    改不动判定，只能证明它读过真机）。
    """

    STD = sd.SKILLS_DIR / "audit-standards"

    def test_script_is_in_contract_list(self):
        self.assertIn("find_basis.py", sd.SCRIPTS,
                      "新脚本必须进 check_skill_docs.SCRIPTS，否则契约不覆盖它")
        self.assertTrue((self.STD / "scripts" / "find_basis.py").exists())

    def test_source_reference_file_exists(self):
        ref = self.STD / "references" / "common-issues-sources.md"
        self.assertTrue(ref.exists(), "缺 references/common-issues-sources.md")
        self.assertGreaterEqual(len(ref.read_text(encoding="utf-8")), 1200)

    def test_standards_skill_routes_to_it(self):
        text = (self.STD / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("find_basis", text, "共享层 SKILL.md 没路由到依据查询")
        self.assertIn("common-issues-sources", text)

    def test_fieldwork_skill_routes_to_it(self):
        """写底稿补依据是 fieldwork 的动作，那里必须让人找到查询工具。"""
        text = (sd.SKILLS_DIR / "audit-fieldwork" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("find_basis", text)

    def test_type_plugins_point_at_the_lookup(self):
        for t in ("国企", "经责"):
            p = self.STD / "references" / "audit-types" / f"{t}.md"
            text = p.read_text(encoding="utf-8")
            seg = text.split("## 常见问题与依据索引", 1)
            self.assertEqual(len(seg), 2, f"{t}.md 缺 常见问题与依据索引 段")
            self.assertTrue("find_basis" in seg[1] or "向导" in seg[1],
                            f"{t}.md 的依据索引段没指向任何可查来源")

    def test_documented_command_runs_verbatim(self):
        """参考文件里写的依据查询命令必须能原样运行（根路径参数化，其余一字不改）。

        M6-B1 起文档命令面翻到 `python -m auditengine basis`；抓取两种形态，
        契约本身不变——照抄文档里印出来的那条命令必须能跑。
        """
        import subprocess
        import tempfile
        from helpers import make_kb
        ref = (self.STD / "references" / "common-issues-sources.md").read_text(encoding="utf-8")
        cmds = [ln.strip() for ln in ref.splitlines()
                if ln.strip().startswith("python")
                and ("find_basis.py" in ln or "-m auditengine basis" in ln)]
        self.assertTrue(cmds, "参考文件里没有一条可运行的 find_basis/basis 查询命令")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            make_kb(root)
            for c in cmds:
                self.assertIn("--root", c, f"命令未显式给 --root，无法参数化验证：{c}")
                real = c.replace(str(sd.PATH_DEFAULT) if hasattr(sd, "PATH_DEFAULT")
                                 else r"D:\审计业务", str(root))
                self.assertNotEqual(real, c, "--root 替换没生效，本用例等于没跑")
                r = subprocess.run(real.replace("python ", sys.executable + " ", 1),
                                   shell=True, capture_output=True, text=True,
                                   encoding="utf-8", errors="replace")
                self.assertEqual(r.returncode, 0, f"命令跑不通：{c}\n{r.stderr[:300]}")
                self.assertTrue((r.stdout or "").strip().isascii(),
                                f"stdout 必须是 ASCII 状态行：{r.stdout[:200]}")


class GateCodeStalenessTest(unittest.TestCase):
    """门禁文档的反向契约：文档解释行不得指向实现里不存在的码（除标注"已移除"）。

    正向那条（实现有→文档得写）已经在了；这一条管另一半：文档留着一条永远不会
    触发的码，使用者就会去找那条不存在的警告。
    """

    def _copy_skills(self, tmp):
        dst = Path(tmp) / "skills"
        shutil.copytree(sd.SKILLS_DIR, dst, ignore=shutil.ignore_patterns("__pycache__"))
        return dst

    def _append_row(self, dst, row):
        p = dst / "audit-standards" / "references" / "workflow-gates.md"
        p.write_text(p.read_text(encoding="utf-8") + "\n" + row + "\n", encoding="utf-8")

    def test_stale_row_is_caught_and_removed_mark_exempts_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            dst = self._copy_skills(tmp)
            self.assertEqual(sd.check_gate_code_staleness(dst), [],     # 起点：干净副本必须为 0
                             "现网文档已经带着不会触发的码行了")
            self._append_row(dst, "| `CODE_NEVER_IMPLEMENTED` | ERROR | 假码 | 假 |")
            found = sd.check_gate_code_staleness(dst)
            self.assertTrue(any("CODE_NEVER_IMPLEMENTED" in p for p in found), found)
            self._append_row(dst, "| `ALSO_FAKE_CODE` | WARN | **已移除**：判定本就错 | 无需修复 |")
            found = sd.check_gate_code_staleness(dst)
            self.assertEqual([p for p in found if "ALSO_FAKE_CODE" in p], [],
                             "标注已移除的行仍被报，等于逼人删掉历史说明")
            self.assertTrue(any("CODE_NEVER_IMPLEMENTED" in p for p in found), found)

    def test_dual_disposition_row_is_the_real_exempt_case(self):
        # 现网真有一条已移除的码；若它被报出来，说明豁免条件写漏了。
        self.assertEqual(sd.check_gate_code_staleness(sd.SKILLS_DIR), [])
        text = (sd.STANDARDS / "references" / "workflow-gates.md").read_text(encoding="utf-8")
        self.assertIn("DUAL_DISPOSITION", text)


class GateCodeAssertedTest(unittest.TestCase):
    """正向覆盖率契约：文档里每条会触发的码，都必须被某条测试用引号点名。

    这条自己也得自证不瞎——把断言里的码改掉，检查必须立刻报出那个码没人断言。
    """

    def test_current_package_has_no_unasserted_code(self):
        self.assertEqual(sd.check_gate_code_asserted(), [],
                         "\n".join(sd.check_gate_code_asserted()))

    def test_removing_an_assertion_makes_the_checker_bite(self):
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / "skills"
            shutil.copytree(sd.SKILLS_DIR, dst,
                            ignore=shutil.ignore_patterns("__pycache__"))
            hit = 0
            for p in (dst / "audit-standards" / "tests").glob("test_*.py"):
                text = p.read_text(encoding="utf-8")
                if '"DG_MISSING"' in text:
                    hit += text.count('"DG_MISSING"')
                    p.write_text(text.replace('"DG_MISSING"', '"DG_MISSING_MOVED"'),
                                 encoding="utf-8")
            self.assertGreaterEqual(hit, 2, "副本里 DG_MISSING 的断言太少，本用例没有对象")
            found = sd.check_gate_code_asserted(dst)
            self.assertTrue(any("DG_MISSING" in x for x in found),
                            "断言被删掉却没报，说明这条契约是空转：" + str(found))

    def test_thin_inventory_is_reported_as_vacuous(self):
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / "skills"
            (dst / "audit-standards" / "references").mkdir(parents=True)
            (dst / "audit-standards" / "references" / "workflow-gates.md").write_text(
                "| `ONLY_ONE_CODE` | ERROR | x | y |\n", encoding="utf-8")
            found = sd.check_gate_code_asserted(dst)
            self.assertTrue(any("空转" in x for x in found),
                            "只抓到 1 个码却静默通过：" + str(found))


class CliSurfaceContractTest(unittest.TestCase):
    """能力面契约：每个子命令与每个长选项都必须在某个 md 里露过面。

    立这条的直接原因：量出来 12 个选项文档里一个都没提，其中 `dictionary.py import`
    的三个必填项全都没印过——而规范写着"正式文本到手后用 import 灌入"。
    """

    def _copy_skills(self, tmp):
        dst = Path(tmp) / "skills"
        shutil.copytree(sd.SKILLS_DIR, dst, ignore=shutil.ignore_patterns("__pycache__"))
        return dst

    def test_every_option_is_documented(self):
        surface = sd.cli_surface(sd.SKILLS_DIR / "audit-standards" / "scripts")
        self.assertGreaterEqual(len(surface), 40,
                                "能力面只抓到 %d 项，下面的断言会空转" % len(surface))
        self.assertEqual(sd.check_cli_surface_documented(), [],
                         "\n".join(sd.check_cli_surface_documented()))

    def test_renaming_an_option_in_code_makes_the_checker_bite(self):
        with tempfile.TemporaryDirectory() as tmp:
            dst = self._copy_skills(tmp)
            py = dst / "audit-standards" / "scripts" / "dictionary.py"
            text = py.read_text(encoding="utf-8")
            self.assertGreaterEqual(text.count('"--词表"') + text.count("'--词表'"), 1,
                                    "副本里没有 --词表，本用例失去对象")
            py.write_text(text.replace('"--词表"', '"--词表改名"'), encoding="utf-8")
            found = sd.check_cli_surface_documented(dst)
            self.assertTrue(any("--词表改名" in x for x in found),
                            "改了代码里的选项名却没报：" + str(found))


class PluginDispositionDoorContractTest(unittest.TestCase):
    """类型插件交代了"这类问题走哪一档"，就必须同时交代处罚档用不用。

    这条是 2026-10-28 加"审计处罚"档时欠下的：八个插件里四个写着处理出口映射，
    没有一个提到处罚档——插件不写，审计组就会把它当成"本类不存在处罚"。
    """

    def test_current_plugins_account_for_the_penalty_door(self):
        self.assertEqual(sd.check_plugin_disposition_doors(), [],
                         "\n".join(sd.check_plugin_disposition_doors()))

    def test_a_mapping_without_the_penalty_clause_is_caught(self):
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / "skills"
            shutil.copytree(sd.SKILLS_DIR, dst, ignore=shutil.ignore_patterns("__pycache__"))
            types_dir = dst / "audit-standards" / "references" / "audit-types"
            (types_dir / "甲测试类型.md").write_text(
                "5. 处理方式匹配：违规资金走审计决定，其余走报告披露。\n", encoding="utf-8")
            (types_dir / "乙测试类型.md").write_text(
                "处理出口以报告披露为主；本类不作处理处罚，涉个案移送有权机关。\n",
                encoding="utf-8")
            found = sd.check_plugin_disposition_doors(dst)
            self.assertTrue(any("甲测试类型" in x for x in found),
                            "只映射了档位却没交代处罚档却没报：" + str(found))
            self.assertEqual([x for x in found if "乙测试类型" in x], [],
                             "写明不作处理处罚的插件被误报，等于逼人删掉豁免说明")


class DocCodeClaimContractTest(unittest.TestCase):
    """正文里印出来的门禁码必须真存在——已有的码契约只管门禁总表的表格行。

    2026-10-28 全量扫过：32 份 md、61 个不同的码 token 全部对得上实现，
    唯一的"查无此码"是我自己的正则漏了用三元式发出的 `DICT_ID_MALFORMED`。
    既然现在是干净的，就该钉住：以后谁在技能正文里写一句"缺 X 报 FOO_MISSING"
    而没实现，契约直接报，而不是等使用者去找那条永远不会出现的警告。
    """

    def _copy_skills(self, tmp):
        dst = Path(tmp) / "skills"
        shutil.copytree(sd.SKILLS_DIR, dst, ignore=shutil.ignore_patterns("__pycache__"))
        return dst

    def test_current_docs_invent_no_codes(self):
        self.assertEqual(sd.check_doc_code_claims(), [],
                         "\n".join(sd.check_doc_code_claims()))

    def test_invented_code_is_caught_and_removed_mark_exempts_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            dst = self._copy_skills(tmp)
            skill = dst / "audit-report" / "SKILL.md"
            skill.write_text(skill.read_text(encoding="utf-8") +
                             "\n缺采纳说明时门禁报 `GHOST_CODE_MISSING`。\n",
                             encoding="utf-8")
            found = sd.check_doc_code_claims(dst)
            self.assertTrue(any("GHOST_CODE_MISSING" in x for x in found),
                            "正文凭空立了个码却没报：" + str(found))
            skill.write_text(skill.read_text(encoding="utf-8") +
                             "\n`GHOST_CODE_MISSING`：**已移除**，判定本身错。\n",
                             encoding="utf-8")
            found = sd.check_doc_code_claims(dst)
            self.assertEqual([x for x in found if "GHOST_CODE_MISSING" in x], [],
                             "标注已移除仍被报，等于逼人删掉历史说明")


class ExpertRosterContractTest(unittest.TestCase):
    """audit-experts 名单表的状态列 ↔ 盘上专家文件，两个方向的漂移都要报。

    立这条的理由很具体：那张表里同时存在"已建"和"未建"两种行，而使用者是按状态列
    决定要不要去翻专家文件的。表写已建而盘上没有，是让人找一个不存在的出处；
    文件在而表写未建，下一个人会当野文件删掉。专家文件的主题（谁可引、谁拒绝模拟）
    本身就是有后果的内容，不能只靠正文自律。
    """

    def _copy_skills(self, tmp):
        dst = Path(tmp) / "skills"
        shutil.copytree(sd.SKILLS_DIR, dst, ignore=shutil.ignore_patterns("__pycache__"))
        return dst

    def test_current_roster_matches_disk(self):
        self.assertEqual(sd.check_expert_roster(), [],
                         "\n".join(sd.check_expert_roster()))

    def test_registered_skill_missing_is_reported(self):
        """注册进 ALL_SKILLS 必须真的有牙齿：副本里删掉目录，检查要报。"""
        with tempfile.TemporaryDirectory() as tmp:
            dst = self._copy_skills(tmp)
            shutil.rmtree(dst / "audit-experts")
            found = [x for x in sd.check_all(dst) if "audit-experts" in x]
            self.assertTrue(found, "名单登记了 audit-experts，删掉目录却没有任何报告")

    def test_both_directions_of_drift_are_caught(self):
        with tempfile.TemporaryDirectory() as tmp:
            dst = self._copy_skills(tmp)
            self.assertEqual(sd.check_expert_roster(dst), [],   # 起点：干净副本必须为 0
                             "现网名单已经与实际文件脱节")
            ref = dst / "audit-experts" / "references" / "陈关亭.md"
            ref.unlink()
            found = sd.check_expert_roster(dst)
            self.assertTrue(any("陈关亭" in x for x in found),
                            "表里指向已删文件却没报：" + str(found))
            ref.write_text("占位\n", encoding="utf-8")
            md = dst / "audit-experts" / "SKILL.md"
            flipped = md.read_text(encoding="utf-8").replace(
                "| `references/秦荣生.md` | 已建 |", "| `references/秦荣生.md` | 未建 |")
            self.assertNotEqual(flipped, md.read_text(encoding="utf-8"),
                                "副本里没找到要改的状态行，本用例失去对象")
            md.write_text(flipped, encoding="utf-8")
            found = sd.check_expert_roster(dst)
            self.assertTrue(any("秦荣生" in x and "状态列" in x for x in found),
                            "文件在而状态没写已建，却没报：" + str(found))

    def test_thin_roster_is_reported_as_vacuous(self):
        with tempfile.TemporaryDirectory() as tmp:
            dst = self._copy_skills(tmp)
            (dst / "audit-experts" / "SKILL.md").write_text(
                "---\nname: audit-experts\n---\n\n"
                "| 人物 | 定位 | 参考文件 | 状态 |\n|---|---|---|---|\n"
                "| 陈关亭 | 略 | `references/陈关亭.md` | 已建 |\n", encoding="utf-8")
            found = sd.check_expert_roster(dst)
            self.assertTrue(any("空转" in x for x in found),
                            "只认到 1 位已建专家却静默通过：" + str(found))

    def test_expert_files_are_not_stubs(self):
        """专家文件不许是占位：字数下限与类型插件同级（1200）。"""
        ref_dir = sd.SKILLS_DIR / "audit-experts" / "references"
        files = sorted(ref_dir.glob("*.md"))
        self.assertGreaterEqual(len(files), 2, "专家文件太少，本用例没有对象")
        for p in files:
            n = len(p.read_text(encoding="utf-8"))
            self.assertGreaterEqual(n, 1200, f"{p.name} 仅 {n} 字，专家文件不许占位")


class ExpertDisciplineContractTest(unittest.TestCase):
    """audit-experts 的三条硬规矩里可机器判的那几条，每条都要被证明抓得住。

    规矩原先只写在技能正文里，而本包已经反复证实"散文禁令不生效"——所以这里逐条
    种违规、断它响，再撤销、断它消失。只断"现在干净"等于没测。
    """

    def _copy(self, tmp):
        dst = Path(tmp) / "skills"
        shutil.copytree(sd.SKILLS_DIR, dst, ignore=shutil.ignore_patterns("__pycache__"))
        return dst

    def _one(self, dst):
        return dst / "audit-experts" / "references" / "陈关亭.md"

    def test_current_files_are_disciplined(self):
        self.assertEqual(sd.check_expert_discipline(), [],
                         "\n".join(sd.check_expert_discipline()))

    def test_planted_violations_are_caught_and_released(self):
        plants = (
            ("\n陈关亭在访谈中说：“我认为审计应当前置。”\n", "直接引语"),
            ("\n有学者认为内部控制评价应当量化。\n", "有学者认为"),
            ("\n## 核心心智模型\n\n- 模型1 风险导向\n", "核心心智模型"),
        )
        with tempfile.TemporaryDirectory() as tmp:
            dst = self._copy(tmp)
            f = self._one(dst)
            original = f.read_text(encoding="utf-8")
            self.assertEqual(sd.check_expert_discipline(dst), [])   # 起点必须干净
            for text, token in plants:
                f.write_text(original + text, encoding="utf-8")
                found = sd.check_expert_discipline(dst)
                self.assertTrue(any(token in x for x in found),
                                f"种进『{token}』却没报，这条禁令是空转：" + str(found))
            f.write_text(original, encoding="utf-8")
            self.assertEqual(sd.check_expert_discipline(dst), [],
                             "撤销违规后仍报，说明判据会误伤真话")

    def test_selfproof_and_date_are_both_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            dst = self._copy(tmp)
            f = self._one(dst)
            text = f.read_text(encoding="utf-8").replace("不是人格模拟", "是引用清单", 1)
            f.write_text(text, encoding="utf-8")
            found = sd.check_expert_discipline(dst)
            self.assertTrue(any("自证行" in x and "陈关亭" in x for x in found), found)
            text = text.replace("调研日期", "日期", 1)
            f.write_text(text, encoding="utf-8")
            found = sd.check_expert_discipline(dst)
            self.assertTrue(any("调研日期" in x for x in found),
                            "去掉调研日期标记却没报：" + str(found))

    def test_thin_inventory_is_reported_as_vacuous(self):
        with tempfile.TemporaryDirectory() as tmp:
            dst = self._copy(tmp)
            ref = dst / "audit-experts" / "references"
            for p in list(ref.glob("*.md")):
                if p.name != "陈关亭.md":
                    p.unlink()
            found = sd.check_expert_discipline(dst)
            self.assertTrue(any("空转" in x for x in found),
                            "只剩 1 份专家文件却静默通过：" + str(found))


class ExpertWiringContractTest(unittest.TestCase):
    """audit-experts 必须真的被技能链接到，且每处接线都自带"这不是依据"的边界。

    照 BasisLookupWiringTest 的先例：新增能力躺在目录里而没人路由，等于没有。
    另一半更要紧——只断"提到了 audit-experts"会奖励光秃秃的提及，那种提及在使用者
    手里就会被读成依据；所以要求同一段落里必须同时出现"依据"二字的限制性表述。
    """

    ROUTED = ["audit-prepare", "audit-fieldwork", "audit-report", "audit-standards"]
    MARKER = "不作定性依据"

    def _offenders(self, base=None):
        """四段接线的共同判据：提到 audit-experts 的段落必须带禁止标记。"""
        root = base or sd.SKILLS_DIR
        out = []
        for n in self.ROUTED:
            body = sd.body_of(root / n / "SKILL.md")
            paras = sd._paragraphs_containing(body, "audit-experts")
            if not paras:
                out.append(f"{n} 没有含 audit-experts 的段落")
            for p in paras:
                if self.MARKER not in p:
                    out.append(f"{n} 的接线段落缺『{self.MARKER}』标记")
        return out

    def test_stage_skills_route_to_it(self):
        self.assertEqual(self._offenders(), [], "\n".join(self._offenders()))

    def test_stripping_the_marker_makes_it_bite(self):
        """上一版这条只判"段落里有没有依据二字"，种进违规却抓不住——路由句本身就写着
        "定性依据一律走 find_basis"，光判词表会长期空转。这条钉住判据真能咬。"""
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / "skills"
            shutil.copytree(sd.SKILLS_DIR, dst, ignore=shutil.ignore_patterns("__pycache__"))
            self.assertEqual(self._offenders(dst), [], "现网接线已经缺标记")
            f = dst / "audit-fieldwork" / "SKILL.md"
            body = sd.body_of(f)
            stripped = body.replace("专家题录**不作定性依据**", "专家题录可参考")
            self.assertNotEqual(stripped, body, "副本里没找到要改的句子，本用例失去对象")
            f.write_text("---\nname: audit-fieldwork\n---\n" + stripped, encoding="utf-8")
            found = self._offenders(dst)
            self.assertTrue(any("audit-fieldwork" in x for x in found),
                            "剥掉禁止标记却没报，判据仍是空转：" + str(found))

    def test_experts_skill_declares_it_emits_no_documents(self):
        """它不参与门禁与文书，所以引用它不该改变任何缺项判定。"""
        body = sd.body_of(sd.SKILLS_DIR / "audit-experts" / "SKILL.md")
        self.assertIn("不产出文书", body)
        self.assertIn("不含可执行命令", body)


if __name__ == "__main__":
    unittest.main(verbosity=2)
