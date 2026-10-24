r"""文档与部署物里不许印凭据值（D4 / 2026-10-25）。

守的性质有两层，都是这个产品自己的行规：

1. **「文档不该印凭据值」这条口径写在 README 里**，却被别的文档打破了：D4 用陌生人视角
   实测全新安装之后，文档打印出来的凭据有 5/7 条登录失败（`HTTP 401`），同一个用户名
   `admin` 在不同文档里有 3 个互不相同的打印值。照着手册做的人第一次登录就撞墙，
   接下来只能猜、翻源码、或者把手册里那个弱口令直接用到生产 —— 三条出路都不是好结果。
2. 部署物里写死的口令是真洞：`monitoring/docker-compose.yml` 的 Grafana 管理员口令
   以前是明文一条，任何人 `docker compose up` 起来都一样。

所以这条用例只看一件事：**凡是告诉别人"怎么登录"的文件，不能出现口令值本身。**
红的时候只列 `文件:行号 + 键的形状 + 值的长度`，不列值 —— 这条规则不许自己犯规。

四种形状，各自只管自己该管的文件：
  (a) markdown 散文/列表：`- **密码**: \`xxx\``
  (b) markdown 里的 JSON 请求体：`"password": "xxx"`
  (c) markdown **表格**：表头出现『密码/口令/password』那一列时，该列每个数据单元格都得是指路
  (d) 部署物赋值 `*_PASSWORD=xxx`：只对**非 markdown** 文件生效 —— 设计文档里的代码摘录
      （`token=token, password=…`）是叙述不是指令，卷进来会让这条判据一辈子红在噪声上
      （2026-10-25 实测：不限定时 60+ 条命中，绝大多数来自 `docs/superpowers/plans/`）。

不在扫描面内、但已在 D4 报告里如实登记的口令字面量：`app/scripts/bootstrap.py` 的演示
auditor 口令（只在 development/test 创建，且有 7 处测试拿那个常量当准绳，动它会波及
并发会话刚收尾的 HUSH 工具面）、`scripts/performance/*` 的压测口令、
`docs/superpowers/plans/**` 与 `test_reports/`、`.trae/`、`.sisyphus/`、`.mimocode/`
里的历史留痕 —— 它们是"当时试过什么"的记录，不是给人照着做的指令。
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

_PATHSPECS = [
    "docs/*.md", "README.md", "monitoring/*.md", "monitoring/*.yml",
    "**/docker-compose*.yml", "*.bat", "*.sh", ".env.example",
]
_EXCLUDES = ["docs/superpowers/**"]

_PROSE_PW = re.compile(
    r"(?im)^\s*[|\-*#>\s]*(?:\*\*)?(?:密码|初始密码|口令|默认密码|默认口令|password)"
    r"(?:\*\*)?\s*[:：]\s*(?:\*\*)?\s*[`\"']?(?P<val>[^`\"'\n|]+)"
)
_JSON_PW = re.compile(r"(?i)\"(?:user_)?password\"\s*:\s*\"(?P<val>[^\"]+)\"")
_ENV_ASSIGN = re.compile(
    r"(?i)\b\w*(?:passwd|password|secret|token|api[_-]?key)\w*\s*=\s*[\"']?(?P<val>[^\s\"'#]{4,})"
)
_PW_HEADER = re.compile(r"(?:密码|口令|password)", re.I)

#: 出现这些形状的是**指路**而不是**印值**。
_MARKS = ("<", ">", "$", "%", "{", "}", "(", ")", "*", "…", "见", "填", "改", "设", "给",
          "自", "哪", "your", "example", "change", "generate", "replace", "todo",
          "口令", "密码", "env", ".generated", "默认值", "一次性")


def _is_placeholder(value: str) -> bool:
    v = (value or "").strip().strip("`*").strip()
    if not v or set(v) <= set("-: "):
        return True
    # 含中日韩文字 = 这是**说明**（「使用该值」「随机生成，写入 …」），不是口令值。
    # 真口令没有汉字；拿这条来判表格单元格，比往标记表里一个个加中文词稳。
    if re.search(r"[぀-ヿ一-鿿]", v):
        return True
    low = v.lower()
    if any(m in v or m in low for m in _MARKS):
        return True
    if re.fullmatch(r"[A-Z][A-Z0-9_]{3,}", v):
        return True
    if "/" in v or "\\" in v:
        return True
    return False


def _tracked() -> list[Path]:
    env = {**os.environ, "GIT_CONFIG_COUNT": "1",
           "GIT_CONFIG_KEY_0": "safe.directory", "GIT_CONFIG_VALUE_0": str(REPO)}
    args = ["git", "ls-files", "-z", "--",
            *_PATHSPECS, *(f":(exclude){p}" for p in _EXCLUDES)]
    r = subprocess.run(args, cwd=REPO, capture_output=True, env=env, timeout=120)
    assert r.returncode == 0, r.stderr[:300]
    return [REPO / n.decode("utf-8") for n in r.stdout.split(b"\0") if n]


def _scan_md_table(text: str, rel: str) -> list[str]:
    """markdown 表格里「密码」那一列不许出现真实值（`docs/ONBOARDING.md` 的形状）。"""
    hits: list[str] = []
    pw_col: int | None = None
    for i, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line.startswith("|"):
            pw_col = None
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if all(set(c) <= set("-: ") for c in cells if c):
            continue
        if pw_col is None:
            pw_col = next((idx for idx, c in enumerate(cells) if _PW_HEADER.search(c)), None)
            continue
        if pw_col is not None and pw_col < len(cells):
            val = cells[pw_col].strip("`* ")
            if not _is_placeholder(val):
                hits.append(f"{rel}:{i} 表格『密码』列单元格 值长度={len(val)}")
    return hits


def _scan_file(path: Path) -> list[str]:
    try:
        text = path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return []
    rel = path.relative_to(REPO).as_posix()
    hits: list[str] = []
    is_md = path.suffix.lower() in (".md", ".rst", ".txt")
    for lineno, line in enumerate(text.splitlines(), start=1):
        pats = (_PROSE_PW, _JSON_PW) if is_md else (_ENV_ASSIGN,)
        for pat in pats:
            for m in pat.finditer(line):
                val = m.group("val")
                if _is_placeholder(val):
                    continue
                # 失败信息里也不许出现值本身：把命中到的那段先从行快照里挖掉再说。
                snippet = line.strip().replace(val, f"<值已抹，长度={len(val)}>")[:60]
                hits.append(f"{rel}:{lineno} 键={snippet!r} 值长度={len(val)}")
    if is_md:
        hits.extend(_scan_md_table(text, rel))
    return hits


def test_no_credential_values_printed_in_instruction_files() -> None:
    offenders = sorted({h for path in _tracked() for h in _scan_file(path)})
    assert not offenders, (
        "这些**给人照着做**的文件里印了口令值（README 自己定的口径：文档不该印凭据值）：\n  "
        + "\n  ".join(offenders)
        + "\n改法：换成指路 —— 环境变量名、`data/.generated_admin_password` 这条读法，"
          "或『首次启动后由安装步骤给出』。"
    )


def test_scan_surface_is_live_and_reaches_the_default_account_table() -> None:
    """扫描面自己必须是活的：一条 0 文件的扫描永远绿，那是假判据（本机踩过两次）。

    除了数文件，还钉一件更硬的事：**`docs/ONBOARDING.md` 那张默认账号表必须真被读到**。
    它一旦改了格式（表头不再写『密码』），表格规则会静默失效而用例照样全绿 ——
    所以这里断言"这张表我确实看见了一个密码列"。
    """
    files = _tracked()
    assert len(files) >= 6, f"扫描面只有 {len(files)} 个文件，规则可能已经漂走"
    onb = REPO / "docs" / "ONBOARDING.md"
    assert onb in files, "ONBOARDING.md 不在扫描面里 —— 这条判据已经瞎了"
    text = onb.read_text(encoding="utf-8")
    header_seen = any(
        _PW_HEADER.search(c)
        for line in text.splitlines() if line.strip().startswith("|")
        for c in [x.strip() for x in line.strip().strip("|").split("|")]
    )
    assert header_seen, "ONBOARDING.md 里已经没有『密码』这一列了：形状漂走，该来看一眼这条判据"
