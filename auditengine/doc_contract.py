# -*- coding: utf-8 -*-
"""契约校验：八份 audit-*/SKILL.md 的 frontmatter、引用路径、触发词互斥。
纯读侧工具，只依赖标准库与已安装的 PyYAML。"""
from __future__ import annotations
import os
import re
import sys
import zipfile
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

# 技能文档（SKILL.md / references）是**判断层**，按设计就住在仓库外的技能目录里，
# 所以这一行是"包内不许有仓库外绝对路径"这条判据的**点名例外之一**（另一个是
# `lib.DEFAULT_ROOT`：业务盘默认根）。豁免是集合，不是自觉 —— 判据断言
# "命中文件集合 == ABS_PATH_EXEMPT"，多一项少一项都红。
# 环境变量优先、缺省才回落到技能目录：没有那个目录的机器上设 AUDIT_SKILLS_DIR 即可，
# 判断层文档本身仍不入包（M6-B1/B2 才处理它的退场）。
SKILLS_DIR = Path(os.environ.get("AUDIT_SKILLS_DIR")
                  or r"C:\Users\admin\.qoder-cn\skills")
from auditengine import RESOURCES_DIR  # M6-A1：包内资源根——官方模板骨架的现在出处
ALL_SKILLS = ["audit-standards", "audit-projects", "audit-prepare", "audit-fieldwork",
              "audit-report", "audit-remediation", "audit-archive", "audit-experts"]
WORKFLOW_SKILLS = ALL_SKILLS[1:]
SCRIPTS = ["audit_lib.py", "bootstrap.py", "ledger.py", "check_project.py",
           "render_docx.py", "read_docx.py", "check_skill_docs.py", "dictionary.py",
           "find_basis.py"]
AUDIT_TYPES = ["预算执行", "经责", "投资", "调查", "跟踪", "国企", "资源", "其他"]
PLUGIN_SECTIONS = ["## 审计目标与范围侧重", "## 必做程序清单",
                   "## 常见问题与依据索引", "## 文书表述差异"]
COMPLETE_TYPES = ["预算执行", "经责", "投资", "调查", "跟踪", "国企", "资源"]
STUB_TYPES = ["其他"]
# 中文正文里混入的小写英文残串（写作事故，如 three、envir-online、management）。
# 连字符串必须一并识别：`envir-online` 若按"前后不能邻接 ASCII 或连字符"来切，
# envir 与 online 都会因邻接 `-` 而漏网——正是当初写下这处事故时的形态。
_LATIN_RE = re.compile(
    r"(?<![A-Za-z0-9_/.])([a-z][a-z0-9]*(?:[-_][a-z0-9]+)*)(?![A-Za-z0-9_/.])")
_LATIN_ALLOW = {"abc", "exe", "shm", "wal", "txt", "log", "sql", "dbf", "utf",
                "http", "https", "org", "com", "gov"}

_FRONT_RE = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n", re.S)
# 必须捕获完整前缀：只从 references/scripts 起匹配会丢掉 audit-standards\ 与
# C:\...\skills\ 前缀，于是共享层文件被解析到引用方技能自己的目录，存在也报不存在。
_REF_RE = re.compile(
    r"(?:[A-Za-z]:[\\/][^\s`|，。；）)]*?[\\/])?"          # 可选绝对前缀
    r"(?:audit-standards[\\/])?"                            # 可选共享层技能名
    r"(?:references|scripts|audit-types)[\\/]"              # 约定目录
    r"[\w.\-一-鿿]*"                                        # 目录本身或文件名
    r"(?:\.(?:md|py|json|docx|csv|txt))?"                   # 可选扩展名
)
_QUOTED_RE = re.compile(r"[“\"']([^”\"']{1,40})[”\"']")
_TODO_RE = re.compile(r"\bTODO:|\bTBD\b|待补充(?!标记)")


def load_frontmatter(path: Path) -> dict:
    text = Path(path).read_text(encoding="utf-8")
    m = _FRONT_RE.match(text)
    if not m:
        raise ValueError(f"{path} 缺少以 --- 开始和结束的 frontmatter")
    if yaml is not None:
        data = yaml.safe_load(m.group(1))
        if not isinstance(data, dict):
            raise ValueError(f"{path} frontmatter 不是键值映射")
        return data
    out = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            out[k.strip()] = v.strip()
    return out


def body_of(path: Path) -> str:
    text = Path(path).read_text(encoding="utf-8")
    m = _FRONT_RE.match(text)
    return text[m.end():] if m else text


def referenced_files(path: Path) -> list[str]:
    return sorted(set(m.group(0).rstrip("，。；）) ") for m in _REF_RE.finditer(body_of(path))))


STANDARDS = SKILLS_DIR / "audit-standards"


def trigger_terms(description: str) -> set[str]:
    """取 description 里引号包裹的触发语，用于检查技能之间不互相吞并。"""
    return set(t.strip() for t in _QUOTED_RE.findall(description) if t.strip())


def _resolve(skill_dir: Path, ref: str) -> Path | None:
    """把引用解析成磁盘路径。既支持技能内相对路径，也支持写全的绝对路径。"""
    ref = ref.strip().strip("\\/ ")
    if not ref:
        return None
    parts = re.split(r"[\\/]", ref.replace("\\", "/"))
    if re.match(r"^[A-Za-z]:", parts[0]):
        cand = [Path(ref)]
    elif parts[0] == "audit-standards":
        cand = [STANDARDS / Path(*parts[1:])]
    else:
        # hub-and-spoke：裸 references 前缀先找本技能目录，再找共享层
        cand = [skill_dir / Path(*parts), STANDARDS / Path(*parts)]
    for p in cand:
        if p.exists():
            return p
    return cand[0]


def _paragraphs_containing(text: str, needle: str) -> list[str]:
    return [para for para in text.split("\n\n") if needle in para]


def _enum_copies(text: str) -> list[str]:
    """检测文档是否复制了值域清单。用权威 ENUMS 反查，比硬编码某个串更不容易失效。
    要求连续三个以上取值同现，单个取值（如正文提到"已销号"）不算复制。

    豁免有原则、不是开后门：同段携带 ENUMS 指针（说明权威仍在 audit_lib）才放行；
    裸抄一份值域清单——即"这段的存在目的是告诉读者有哪些合法值"——照旧报错。
    业务口径定义（如经责责任三分的界定与证据要求）属于必须写清的内容，不该被删。
    """
    try:
        from auditengine import lib as lib
        enums = lib.ENUMS
    except Exception:
        return []
    flat = text.replace("/", "／")
    hits = []
    for field, values in enums.items():
        windows = []
        joined = "／".join(values)
        if joined in flat:
            windows.append(joined)
        else:
            for i in range(len(values) - 2):
                w = "／".join(values[i:i + 3])
                if w in flat:
                    windows.append(w)
                    break
        for w in windows:
            paras = _paragraphs_containing(flat, w)
            if all("ENUMS" in p for p in paras) and paras:
                continue
            hits.append(field)
    return hits


DATA_REQUEST_COMMON = "通用基础资料"
DATA_REQUEST_DIR = STANDARDS / "references" / "data-requests"


def check_latin_artifacts() -> list[str]:
    """中文正文里混入的小写英文残串 = 写作事故，必须被自动抓出来。

    来源：新写的类型插件里出现 three、envir-online、management 这类残串，
    字数与结构检查全部放行，只有内容级检查能抓。
    """
    problems = []
    dirs = [STANDARDS / "references" / "audit-types",
            STANDARDS / "references" / "data-requests"]
    for d in dirs:
        if not d.is_dir():
            continue
        for p in sorted(d.glob("*.md")):
            text = re.sub(r"`[^`]*`", " ", p.read_text(encoding="utf-8"))
            bad = sorted({m for m in _LATIN_RE.findall(text)
                          if m not in _LATIN_ALLOW and sum(c.isalpha() for c in m) >= 3})
            if bad:
                problems.append(f"{p.name}: 正文混入英文残串 {bad}")
    return problems


def check_data_requests() -> list[str]:
    """按审计类型提供的资料与数据清单，必须有检查器兜着。

    新写内容若只靠文字约定，下一次改动就会悄悄漂移或漏类型——
    与本文件拒绝复制值域副本是同一个原则。
    """
    problems = []
    required = [DATA_REQUEST_COMMON] + [t for t in AUDIT_TYPES if t in COMPLETE_TYPES]
    for name in required:
        p = DATA_REQUEST_DIR / f"{name}.md"
        if not p.exists():
            problems.append(f"资料清单缺失: {name}.md")
            continue
        text = p.read_text(encoding="utf-8")
        rows = len(re.findall(r"^\|\s*[^|\s-]", text, re.M))
        if len(text) < 800:
            problems.append(f"{name}.md 字数不足（{len(text)} < 800）")
        if rows < 8:
            problems.append(f"{name}.md 资料条目过少（表行 {rows} < 8）")
        if "提供部门" not in text and "获取要点" not in text:
            problems.append(f"{name}.md 未标明由谁提供或如何取得")
        if "易缺失点" not in text and "易缺失" not in text:
            problems.append(f"{name}.md 未写易缺失点，清单会退化成照抄制度名称")
    common = DATA_REQUEST_DIR / f"{DATA_REQUEST_COMMON}.md"
    if common.exists():
        for t in COMPLETE_TYPES:
            p = DATA_REQUEST_DIR / f"{t}.md"
            if p.exists() and DATA_REQUEST_COMMON not in p.read_text(encoding="utf-8"):
                problems.append(f"{t}.md 未指向 {DATA_REQUEST_COMMON}.md，会重复列共用资料")
    return problems


def check_form_templates() -> list[str]:
    """表单类文书的骨架模板契约：有名单就必须有官方骨架，骨架里必须有表格。

    这条检查的理由：本包曾经用两份工具生成、页面带水印的"模板"当官方模板，
    文件名对得上、内容却不是官方件——只看文件名判定等于没判定。
    """
    problems: list[str] = []
    try:
        from auditengine import render as rd
    except ImportError as exc:  # pragma: no cover
        return [f"导入 render_docx 失败，表单模板契约无法校验：{exc}"]
    tpl_dir = RESOURCES_DIR / "templates"        # M6-A1 原为 SKILLS_DIR / "audit-standards" / "templates"
    if not tpl_dir.is_dir():
        return [f"缺 templates/ 目录，表单类文书 {list(rd.all_form_docs())} 无骨架可用"]
    for family, kind in ((rd.FORM_DOCS, "table"), (rd.PARAGRAPH_FORM_DOCS, "labels")):
        for name in family:
            path = tpl_dir / f"{name}.docx"
            if not path.is_file():
                problems.append(f"表单类文书 {name} 缺骨架 templates/{name}.docx")
                continue
            with zipfile.ZipFile(str(path)) as z:
                names = z.namelist()
                xml = z.read("word/document.xml").decode("utf-8", "replace")
            if kind == "table":
                if "<w:tbl>" not in xml:
                    problems.append(f"templates/{name}.docx 骨架里没有表格，填充无处落格")
            else:
                # 栏目型骨架：填充靠"标签＋冒号"的行，没有标签行就等于没有可填处，
                # 而这类文书走错路径时不会报错——只会把官方栏目整段清空。
                # 下限取 2：官方《被审计单位承诺书》正文是印好的法定文字，
                # 签字区实测只有"单位负责人（签字）："与"单位（盖章）："两处。
                if xml.count("：") < 2:
                    problems.append(f"templates/{name}.docx 骨架里不足两处"
                                    f"「标签：」栏目行，填充无处落笔")
            if any("watermark" in n.lower() for n in names):
                problems.append(f"templates/{name}.docx 带水印部件，疑似生成件而非官方件")
    return problems


def check_dict_headers(skills_dir: Path = SKILLS_DIR) -> list[str]:
    """字典三张表的表头常量必须有唯一来源，且脚本不得自带一份副本。

    与"枚举值域不抄副本"同一条理由：表头在文档或脚本里各写一份，改一处就分叉，
    而分叉后的字典读不出行、门禁静默不评——比报错危险。
    """
    problems: list[str] = []
    script = skills_dir / "audit-standards" / "scripts" / "dictionary.py"
    if not script.is_file():
        return ["缺 scripts/dictionary.py，事项字典链路不存在"]
    try:
        from auditengine import lib as lib
    except Exception as exc:  # noqa
        return [f"导入 audit_lib 失败，字典表头契约无法校验：{exc}"]
    text = script.read_text(encoding="utf-8")
    for const in ("ITEM_DICT_HEADER", "CATEGORY_HEADER", "AUX_HEADER"):
        if not hasattr(lib, const):
            problems.append(f"audit_lib 缺 {const}，字典表头没有唯一来源")
            continue
        if re.search(rf"^{const}\s*=", text, re.M):
            problems.append(f"dictionary.py 自带 {const} 副本，应引用 audit_lib.{const}")
    return problems


INVENTORY_DOC = "official-document-forms.md"


def check_template_inventory(skills_dir: Path = SKILLS_DIR) -> list[str]:
    """清单文档 ↔ templates/ 目录一一对应。

    理由同归档卷内目录：文档说有骨架而盘上没有，使用者按文档出文就会拿到兜底版式；
    盘上有而文档没列，下一个改代码的人以为可以随手删。两边都不靠人记。
    """
    problems: list[str] = []
    doc = skills_dir / "audit-standards" / "references" / INVENTORY_DOC
    tpl_dir = skills_dir / "audit-standards" / "templates"
    if not doc.is_file():
        return [f"缺 references/{INVENTORY_DOC}，官方骨架清单没有唯一出处"]
    if not tpl_dir.is_dir():
        return [f"缺 templates/ 目录，{doc.name} 无从对照"]
    listed = set()
    for line in doc.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\|\s*`([^`]+)`\s*\|", line)
        if m:
            listed.add(m.group(1))
    on_disk = {p.stem for p in tpl_dir.glob("*.docx")}
    missing = sorted(listed - on_disk)
    extra = sorted(on_disk - listed)
    if missing:
        problems.append(f"{INVENTORY_DOC} 列了但 templates/ 没有骨架：{missing}")
    if extra:
        problems.append(f"templates/ 有骨架但 {INVENTORY_DOC} 未登记：{extra}")
    return problems


REMOVED_MARK = "已移除"


def check_gate_code_staleness(skills_dir: Path = SKILLS_DIR) -> list[str]:
    """门禁文档反向核对：文档里有解释行的码，实现里必须真有，除非那行自己声明已移除。

    正向检查（实现有→文档得写）挡不住另一半故障：文档写着一个不再触发的码，
    使用者照着找那条警告，永远找不到还以为门禁漏了。行内以"已移除"开头的属于
    有意保留的历史说明，不报。
    """
    problems: list[str] = []
    cp_py = skills_dir / "audit-standards" / "scripts" / "check_project.py"
    gates_md = skills_dir / "audit-standards" / "references" / "workflow-gates.md"
    if not cp_py.is_file() or not gates_md.is_file():
        return [f"缺 {cp_py.name} 或 {gates_md.name}，门禁码契约无从对照"]
    impl = set(re.findall(r'"([A-Z][A-Z_]{5,})"', cp_py.read_text(encoding="utf-8")))
    for line in gates_md.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\|\s*`([A-Z][A-Z_]{5,})`", line)
        if not m:
            continue
        code = m.group(1)
        if code in impl or REMOVED_MARK in line:
            continue
        problems.append(f"workflow-gates.md: {code} 有解释行但实现里没有，"
                        f"要么补实现要么在该行标注{REMOVED_MARK}")
    return problems


def check_gate_code_asserted(skills_dir: Path = SKILLS_DIR) -> list[str]:
    """每个有文档解释行的门禁码，至少要被一条测试点名断言过。

    这一条是 2026-10-28 的覆盖审计留下来的：50 个码里有 13 个从没被任何测试断言过，
    只被"退出码不为 2"这类间接判据扫到。间接判据的故障方式是——该码不再触发、
    别的码让 rc 仍然是 2，验收照旧绿。写进代码没人跑，和写错一样危险。
    只认引号字面量：出现在测试文件的说明文字里不算断言过。
    """
    gates_md = skills_dir / "audit-standards" / "references" / "workflow-gates.md"
    if not gates_md.is_file():
        return [f"缺 {gates_md.name}，门禁码断言契约无从对照"]
    codes = []
    for line in gates_md.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\|\s*`([A-Z][A-Z_]{5,})`", line)
        if m and REMOVED_MARK not in line:
            codes.append(m.group(1))
    blob = "\n".join(p.read_text(encoding="utf-8", errors="replace")
                     for p in sorted(skills_dir.rglob("test_*.py")))
    problems = []
    if len(codes) < 25:
        problems.append(f"从 workflow-gates.md 只抓到 {len(codes)} 个码，"
                        f"本契约已空转（表格行形状变了？）")
        return problems
    missing = [c for c in codes if f'"{c}"' not in blob and f"'{c}'" not in blob]
    if missing:
        problems.append("这些门禁码有文档解释行、却没有任何测试用引号点名断言过："
                        + "、".join(missing)
                        + "（补 tests/test_code_by_name.py 式的最小夹具）")
    return problems


def cli_surface(scripts_dir: Path) -> list[tuple[str, str]]:
    """脚本对外的能力面：子命令名与长选项名（长选项含中文名，如 --词表）。"""
    out = []
    for py in sorted(scripts_dir.glob("*.py")):
        src = py.read_text(encoding="utf-8", errors="replace")
        for sub in sorted(set(re.findall(r'add_parser\(\s*[\'"]([^\'"]+)[\'"]', src))):
            out.append((py.name, sub))
        for flag in sorted(set(re.findall(r'add_argument\(\s*[\'"]--([^\'"\s]+)[\'"]', src))):
            out.append((py.name, "--" + flag))
    return out


def check_cli_surface_documented(skills_dir: Path = SKILLS_DIR) -> list[str]:
    """每个子命令与每个长选项都要在某个 md 里出现过。

    为什么值得立契约：2026-10-28 量出来 12 个选项在任何文档里都没出现过，其中
    `dictionary.py import` 的三个**必填**项（`--name-col`／`--专业审计`／`--业务分类`）
    一个都没印过——而规范第 10 节写着"正式文本到手后用 dictionary.py import 灌入"。
    使用者真拿到署字典导出表那天，按文档拼不出这条命令，只能去读脚本源码。
    子命令只认名字出现在文档里（不要求示例命令），选项则要求带 `--` 的原样 token。
    """
    scripts_dir = skills_dir / "audit-standards" / "scripts"
    gates_md = scripts_dir.parent / "references" / "audit-dictionary.md"
    if not scripts_dir.is_dir():
        return [f"缺 {scripts_dir}，能力面契约无从对照"]
    md = "\n".join(p.read_text(encoding="utf-8", errors="replace")
                   for p in sorted(skills_dir.rglob("*.md")))
    surface = cli_surface(scripts_dir)
    problems = []
    if len(surface) < 40:
        return [f"能力面只抓到 {len(surface)} 项，本契约已空转（解析正则与脚本写法脱节？）"]
    for name, item in surface:
        if item.startswith("--"):
            ok = item in md
        else:
            ok = ("%s.py %s" % (name[:-3], item)) in md or \
                 re.search(r"[`（\s]%s[`）\s]" % re.escape(item), md) is not None
        if not ok:
            problems.append(f"{name}: 子命令／选项 {item} 在任何技能文档里都没出现过，"
                            f"使用者无法从文档得知这项能力（补用法与必填项到对应参考文档）")
    if not gates_md.is_file():
        problems.append("缺 audit-dictionary.md，import／aux 的命令形状无处可查")
    return problems


def check_plugin_disposition_doors(skills_dir: Path = SKILLS_DIR) -> list[str]:
    """类型插件写了"这类问题走哪一档处理"，就必须交代处罚档用不用。

    起因：2026-10-28 使用者把"审计处罚"单列成一档之后，八个类型插件里那些
    "处理方式匹配：……走审计决定／报告披露／移送"的段落全部漏了这一档。
    插件是审计组判口径的地方，漏一档就等于告诉人"本类项目不存在处罚"，
    而这属于该由人确认的事，不由插件默认。
    合规写法两种：明确提到"审计处罚"，或写明本类不作处理处罚（专项调查就属后者）。
    """
    types_dir = skills_dir / "audit-standards" / "references" / "audit-types"
    if not types_dir.is_dir():
        return [f"缺 {types_dir.name} 目录，类型插件口径契约无从对照"]
    marker = ("处理方式匹配", "处理出口", "报告披露", "管理建议")
    exempt = ("不作处理处罚", "不制作审计决定书", "不使用审计决定档", "不代判")
    problems, scanned = [], 0
    for md in sorted(types_dir.glob("*.md")):
        text = md.read_text(encoding="utf-8", errors="replace")
        if not any(m in text for m in marker):
            continue
        scanned += 1
        if "审计处罚" not in text and not any(e in text for e in exempt):
            problems.append(f"{md.name}: 有处理方式映射却没交代处罚档"
                            f"（要么写明本类可用 审计处罚／《审计处罚决定书》，"
                            f"要么写明本类不作处理处罚）")
    # 2026-10-28 实测：八个插件里四个写了处理出口映射（投资、调查、跟踪、预算执行），
    # 另外四个（经责／国企／资源／其他）只提"取哪些资料"或根本不映射档位。
    # 阈值按这个实测值定：将来标记词与插件正文脱节、只剩一两份被扫到时就报空转。
    if scanned < 4:
        problems.append(f"只扫到 {scanned} 个有处理方式映射的插件，本契约已空转"
                        f"（标记词与插件正文脱节？）")
    return problems


def check_doc_code_claims(skills_dir: Path = SKILLS_DIR) -> list[str]:
    """技能正文里印出来的门禁码，实现里必须真有。

    已有的门禁码契约只核对 `workflow-gates.md` 的**表格行**；但使用者读的是八个
    技能正文与十几份参考文档，正文里写"缺 X 时门禁报 `FOO_MISSING`"而实现没这个码，
    就是空头承诺——2026-10-28 全量扫过一遍，结论是干净的（除实现里用三元式发出的
    `DICT_ID_MALFORMED` 曾被我的正则漏掉，属量法错不是文档错），所以这条值得钉住。
    认码：反引号内全大写且含下划线的 token；豁免同码表行的"已移除"标注。
    """
    scripts_dir = skills_dir / "audit-standards" / "scripts"
    if not scripts_dir.is_dir():
        return [f"缺 {scripts_dir}，正文码契约无从对照"]
    blob = "\n".join(p.read_text(encoding="utf-8", errors="replace")
                     for p in sorted(scripts_dir.glob("*.py")))
    mds = list(skills_dir.glob("audit-*/*.md")) + \
        list((skills_dir / "audit-standards" / "references").rglob("*.md"))
    problems, scanned = [], 0
    for md in mds:
        text = md.read_text(encoding="utf-8", errors="replace")
        for tok in sorted(set(re.findall(r"`([A-Z][A-Z0-9]*_[A-Z0-9_]+)`", text))):
            scanned += 1
            if tok in blob:
                continue
            rows = [ln for ln in text.splitlines() if tok in ln and REMOVED_MARK in ln]
            if rows:
                continue
            problems.append(f"{md.name}: 正文提到 `{tok}`，但 9 个脚本里找不到它，"
                            f"也没有任何一行标注它已移除——要么实现，要么删掉这句承诺")
    if scanned < 40:
        problems.append(f"只扫到 {scanned} 个正文码 token，本契约已空转（认码形状与文档写法脱节？）")
    return problems


def check_expert_roster(skills_dir: Path = SKILLS_DIR) -> list[str]:
    """audit-experts 的名单表：状态列与实际存在的专家文件必须两头对。

    立这条的原因很具体——那张表里同时存在"已建"和"未建"两种行，使用者是按状态列
    决定要不要去翻参考文件的。表里写已建而盘上没有，等于让人找一个不存在的出处；
    反过来文件在而表里写未建，下一个人会当它是野文件删掉。两头都算缺陷。

    判据取"行"而不是取"关键词全文"：只有名单表的第四列才当状态读，
    避免正文里"已建"二字出现在别处时误报。
    """
    problems: list[str] = []
    md = skills_dir / "audit-experts" / "SKILL.md"
    if not md.exists():
        return ["audit-experts: 缺 SKILL.md（专家名单契约无对象）"]
    rows = []
    for line in md.read_text(encoding="utf-8", errors="replace").splitlines():
        s = line.strip()
        if not (s.startswith("|") and s.endswith("|")):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if len(cells) < 4 or set(cells[0]) <= {"-", " "} or cells[0] in ("人物", ""):
            continue
        rows.append(cells)
    built = 0
    for cells in rows:
        name, ref_cell, status_cell = cells[0], cells[2], cells[3]
        m = re.search(r"`references/([^`]+?\.md)`", ref_cell)
        path = skills_dir / "audit-experts" / "references" / m.group(1) if m else None
        if m and not path.exists():
            problems.append(f"专家名单 {name}: 表里写了 {m.group(1)} 但文件不存在")
        if status_cell.startswith("已建"):
            built += 1
            if not m:
                problems.append(f"专家名单 {name}: 状态为已建但没有参考文件路径")
        elif m:
            problems.append(f"专家名单 {name}: 参考文件 {m.group(1)} 存在，状态列却没写已建")
    if built < 2:
        problems.append(f"只认到 {built} 位已建专家，本契约已空转（表格写法与判据脱节？）")
    return problems


# audit-experts 的纪律禁词：出现即说明有人把"题录"写成了"替别人说话"。
# 只收**形态确定**的三类，不收"称/认为"这类正当转述——本包大量使用
# "专访称""词条称"，那是标注二手来源的诚实写法，禁它反而会逼人删掉来源标注。
_QUOTE_RE = re.compile(r"[：:]\s*[“\"'][^”\"']{4,}")
_ANONYMOUS_CLAIMS = ("有学者认为", "普遍认为", "业界公认", "专家表示", "学界认为")
_PERSONA_SECTIONS = ("## 角色扮演规则", "## 身份卡", "## 表达DNA", "## 核心心智模型",
                     "## 智识谱系", "## 人物时间线")


def check_expert_discipline(skills_dir: Path = SKILLS_DIR) -> list[str]:
    """audit-experts 的三条硬规矩里能机器判的那三条，用判据代替自律。

    立这条的理由：规矩写在技能正文里，而正文里的禁令本来就没人守——本包已经反复
    证实"散文禁令不生效，只有检查器生效"。这里只管形态可判的：
    ① 每份专家文件必须自证"不是人格模拟"并带调研日期；
    ② 不得出现直接引语形态（冒号紧跟引号）——未取得原文就不可能有合法引语；
    ③ 不得出现无主引用话术（"有学者认为"一类），那会把出处责任抹平；
    ④ 不得提前引入人物视角模板的章节结构（升级路径要求先有原文，顺序不可颠倒）。

    故意**不做**的一条：不检查"每条题录都带年份"。实测量过，秦荣生文件 15 行含书名
    只有 4 行带年份，因为一条 bullet 并列五本书——那条规则量的是排版换行，不是可核性，
    装上会一次性产出一批假红，逼人把真话改写成合规形状。
    """
    problems: list[str] = []
    root = skills_dir / "audit-experts"
    ref_dir = root / "references"
    files = sorted(ref_dir.glob("*.md")) if ref_dir.is_dir() else []
    if len(files) < 2:
        return [f"专家文件只扫到 {len(files)} 份，本契约已空转"]
    for p in files:
        text = p.read_text(encoding="utf-8", errors="replace")
        label = p.name
        if "不是人格模拟" not in text:
            problems.append(f"{label}: 缺『本文件不是人格模拟』自证行")
        if "调研日期" not in text:
            problems.append(f"{label}: 缺调研日期，出处无法判断时效")
        q = _QUOTE_RE.search(text)
        if q:
            problems.append(f"{label}: 出现直接引语形态（{q.group(0)[:24]}…），"
                            f"未取得原文不得引语")
        for w in _ANONYMOUS_CLAIMS:
            if w in text:
                problems.append(f"{label}: 无主引用话术『{w}』，必须落成某年某刊某题")
        for sec in _PERSONA_SECTIONS:
            if sec in text:
                problems.append(f"{label}: 提前引入人物视角章节『{sec}』，"
                                f"升级顺序须先有原文再有心智模型与口吻")
    return problems


def check_all(skills_dir: Path = SKILLS_DIR) -> list[str]:
    problems: list[str] = []
    for name in ALL_SKILLS:
        p = skills_dir / name / "SKILL.md"
        if not p.exists():
            problems.append(f"{name}: 缺 SKILL.md")
            continue
        try:
            fm = load_frontmatter(p)
        except ValueError as e:
            problems.append(f"{name}: {e}")
            continue
        if fm.get("name") != name:
            problems.append(f"{name}: frontmatter name={fm.get('name')!r} 与目录名不符")
        if not re.fullmatch(r"[a-z0-9-]+", str(fm.get("name", ""))):
            problems.append(f"{name}: name 不是 hyphen-case")
        desc = str(fm.get("description", ""))
        if not desc:
            problems.append(f"{name}: 缺 description")
        if "\n" in desc.strip() and desc.strip():
            pass  # yaml 已折叠成单值，长度以下方判断为准
        if len(desc) > 1024:
            problems.append(f"{name}: description {len(desc)} 字符，超过 1024")
        if len(desc) < 60:
            problems.append(f"{name}: description 过短（{len(desc)}），不足以覆盖触发场景")
        if not any(k in desc for k in ("使用", "Use when", "当")):
            problems.append(f"{name}: description 没有触发条件")
        body = body_of(p)
        if body.count("\n") + 1 > 500:
            problems.append(f"{name}: SKILL.md 正文超过 500 行")
        if _TODO_RE.search(body):
            problems.append(f"{name}: 残留 TODO/TBD/待补充 未处理")
        for ref in referenced_files(p):
            target = _resolve(skills_dir / name, ref)
            if target is None:
                problems.append(f"{name}: 引用无法解析路径 {ref}")
            elif not target.exists():
                problems.append(f"{name}: 引用了不存在的文件 {ref}")

    for f in SCRIPTS:
        if not (skills_dir / "audit-standards" / "scripts" / f).exists():
            problems.append(f"audit-standards: 缺脚本 {f}")

    type_dir = skills_dir / "audit-standards" / "references" / "audit-types"
    for t in AUDIT_TYPES:
        p = type_dir / f"{t}.md"
        if not p.exists():
            problems.append(f"类型插件缺失: {t}.md")
            continue
        text = p.read_text(encoding="utf-8")
        for sec in PLUGIN_SECTIONS:
            if sec not in text:
                problems.append(f"{t}.md: 缺二级标题 {sec}")
        if t in COMPLETE_TYPES:
            if "待补充" in text:
                problems.append(f"{t}.md: 完整插件不应出现 待补充")
            if len(text) < 1200:
                problems.append(f"{t}.md: 完整插件字数不足（{len(text)} < 1200）")
        else:
            if "本类型插件尚未完成" not in text:
                problems.append(f"{t}.md: 占位插件未声明未完成")

    docs = [skills_dir / n / "SKILL.md" for n in ALL_SKILLS]
    docs += sorted((STANDARDS / "references").rglob("*.md")) if (STANDARDS / "references").is_dir() else []
    for d in docs:
        if not d.exists():
            continue
        label = d.parent.name if d.name == "SKILL.md" else d.name
        for field in _enum_copies(d.read_text(encoding="utf-8")):
            problems.append(f"{label}: 复制了 {field} 的值域清单，应改为指向 audit_lib.py 的 ENUMS")

    # finding code 覆盖：实现的码必须在门禁文档里有解释。
    # code 清单活在代码里，任何手抄副本都会过时——这里用差集代替副本。
    cp_py = STANDARDS / "scripts" / "check_project.py"
    gates_md = STANDARDS / "references" / "workflow-gates.md"
    if cp_py.exists() and gates_md.exists():
        impl = set(re.findall(r'"([A-Z][A-Z_]{5,})"', cp_py.read_text(encoding="utf-8")))
        doc = set(re.findall(r"\b([A-Z][A-Z_]{5,})\b", gates_md.read_text(encoding="utf-8")))
        for c in sorted(impl - doc):
            problems.append(f"workflow-gates.md: 未记录 finding code {c}")

    problems += check_data_requests()
    problems += check_latin_artifacts()
    problems += check_form_templates()
    problems += check_dict_headers(skills_dir)
    problems += check_template_inventory(skills_dir)
    problems += check_gate_code_staleness(skills_dir)
    problems += check_gate_code_asserted(skills_dir)
    problems += check_cli_surface_documented(skills_dir)
    problems += check_plugin_disposition_doors(skills_dir)
    problems += check_doc_code_claims(skills_dir)
    problems += check_expert_roster(skills_dir)
    problems += check_expert_discipline(skills_dir)

    terms = {}
    for name in ALL_SKILLS:
        p = skills_dir / name / "SKILL.md"
        if p.exists():
            try:
                terms[name] = trigger_terms(str(load_frontmatter(p).get("description", "")))
            except ValueError:
                terms[name] = set()
    for a in terms:
        for b in terms:
            if a < b:
                overlap = terms[a] & terms[b]
                if overlap:
                    problems.append(f"触发词重叠 {a} / {b}: {sorted(overlap)}")
    return problems


def main() -> int:
    try:
        problems = check_all()
    except Exception as e:  # 契约工具自身的失败要可读，不要甩 traceback
        print(f"error checker {type(e).__name__}")
        return 3
    if not problems:
        # 计数从列表本身取，不再写死数字：状态行曾长期报 scripts=7 而清单已有 8 项。
        print(f"contract ok skills={len(ALL_SKILLS)} plugins={len(AUDIT_TYPES)} "
              f"scripts={len(SCRIPTS)}")
        return 0
    import tempfile
    from datetime import datetime
    root = Path(r"D:\审计业务")
    log_dir = (root / "_系统" / "日志") if root.is_dir() else Path(tempfile.gettempdir())
    report = log_dir / f"技能契约_{datetime.now():%Y%m%dT%H%M%S}.txt"
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        report.write_text("\n".join(problems) + "\n", encoding="utf-8")
    except OSError:
        report = Path(tempfile.gettempdir()) / report.name
        report.write_text("\n".join(problems) + "\n", encoding="utf-8")
    print(f"contract problems={len(problems)} report={report.name}")
    return 2


if __name__ == "__main__":
    sys.exit(main())
