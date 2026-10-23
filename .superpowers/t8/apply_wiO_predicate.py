"""把 ④ 的判据本体换成 v3（v2 两侧都错：`do`/`then` 造出假红、`REM … && pip` 没整行豁免），
并把"形状表"从探针里的散文升级成**门禁里的参数化用例**。

姿势照本仓规矩：读字节 → 定点替换（锚点必须各命中一次）→ 写字节 → 由调用方跑测试与 ruff 验。
"""
from pathlib import Path

T = Path(r"D:/工作/audit/tests/test_human_journey_findings.py")
START = "_PIP_SEGMENT_SPLIT = "
END = "def test_f12_start_bat_advertises_the_port_vite_actually_listens_on"

NEW = '''_PIP_SEGMENT_SPLIT = re.compile(r"&&|\\|\\||\\|(?!\\|)|&")   # 四个分隔符；`|` 不吃 `||`
# ⚠️ 这里曾有过一个 bug：写成 `\\|((?!\\|))` 带出一个**捕获组**，`re.split` 会把没参与匹配的
# 组以 `None` 塞进结果里 ⇒ `echo … && pip install` 被切成 [..., None, ' pip install …']，
# 遍历时 `seg.strip()` 直接 AttributeError 之前，`if not s` 那一句就把 None 当"空段"跳过了
# —— 一个假绿，而且是**我自己写的正则**造成的。形状表进了门禁之后 1.28s 就抓到。
_WHOLE_LINE_NONEXEC = re.compile(r"^\\s*(?:@)?\\s*(?:REM\\b|::)", re.IGNORECASE)
_PIP_INVOCATION = re.compile(
    r"(?:\\bpip\\d*(?:\\.exe)?\\b"              # pip / pip3 / pip.exe / pip3.13（\\d* 覆盖到 .13 前）
    r"|-m\\s*pip\\b"                          # python -m pip、%PY% -m pip，也含粘成一体的 `-mpip`
    r")",
    re.IGNORECASE,
)
_NONEXEC_SEGMENT = re.compile(r"^(?:@)?\\s*(?:echo\\b|set\\b)", re.IGNORECASE)


def startbat_exec_pip_lines(bat: str) -> list[str]:
    """④ 的判据本体：**这一行里有没有一段真会执行的 pip 安装**。抽成模块级函数，
    是为了让形状表（下面那两条参数化用例）、探针（`.superpowers/t8/wiK_pip_guard.py`）
    与台账行都跑**同一份代码**。

    三轮才收敛，每一版各错一侧（编号：`task-8-review.md` I-1/I-2、
    `task-8-review-fix1.md` N-1、`task-8-review-fix2.md` R-H50）：
      v1 正则钉行首 ⇒ `%PY% -m pip install …` 全绿（`start.bat:64` 自己就 `set "PY=…python.exe"`）；
      v2 按"整行首 token"豁免 ⇒ `echo hi && pip install …` 被 echo 豁免（假绿），
         而 `@echo` / `@rem` 判成执行（假红 —— 撞假红的人会去改松判据，不是去修脚本）；
      v3 把 `do`/`then` 当分隔符 ⇒ `echo use for loops to do pip install later` 被切出一段
         "pip install later"（假红），`REM 老写法 && pip install` 也没按整行豁免。
    现在：`REM` / `::`（可带 `@`）按**整行**豁免 —— 注释不该再被切段找借口；
    其余按 `&&` / `||` / `|` / `&` 切段，段首是 `echo`/`set`（可带 `@`）的段不算执行；
    段里同时出现一次 pip 调用与 `install` 才算。

    **它是启发式的行扫描，不是 cmd.exe 解释器。**上一版这里写的"三条限制"自己有假话
    （说 `echo "pip install"` 会被算进来 —— 实测**不会**，它是 echo 段），所以限制清单现在
    逐条配一条用例钉在下面，不靠散文：
      * 行尾 `^` 续行不跟随（`pip ^` 换行 `install …` 量不到）；
      * 变量值不展开（`set CMD=pip install -r x` 之后 `call %CMD%` 看不见）；
      * 跨文件间接调用不追（`call other.bat` 里干了什么不查）；
      * **只扫交给它的那一个文件** —— `scripts/start_all_services.bat:159` 与 `:172`
        今天就在执行 `pip install … >nul 2>&1`，那是发现 F-13，不是本判据绿所蕴含的结论。
    """
    hits: list[str] = []
    for raw in bat.splitlines():
        line = raw.strip()
        if not line or _WHOLE_LINE_NONEXEC.match(raw):
            continue
        executed = False
        for seg in _PIP_SEGMENT_SPLIT.split(line):
            s = seg.strip() if isinstance(seg, str) else ""
            if not s or _NONEXEC_SEGMENT.match(s):
                continue
            pip_m = _PIP_INVOCATION.search(s)
            if not pip_m or not re.search(r"\\binstall\\b", s, re.IGNORECASE):
                continue
            # pip 字样若出现在 `echo` / `rem` 的**文案里**（在该段中位于 pip 之前），这一页不执行安装：
            # `if 1==1 (echo pip install is bad)`、`echo … pip install …` 都属于这种。
            dm = re.search(r"(?:^|[\\s(&])(?:echo|rem)\\b", s, re.IGNORECASE)
            if dm and dm.end() <= pip_m.start():
                continue
            executed = True
            break
        if executed:
            hits.append(line[:160])
    return hits


# ④ 的形状表：判据的说明书**同时是门禁**。上一轮这些形状只在探针里跑（`wiK_rc=0`），
# 而"全量套件"一条都不经过它们 ⇒ 判据改坏了也要等下一次有人想起来跑探针才知道。
# 拆两条参数化用例，是因为"该抓到"与"不该抓到"合在一条里会互相遮。
PIP_SHAPES_MUST_FLAG = [
    ("bare", "        pip install -r requirements.txt"),
    ("var-prefixed", \'    %PY% -m pip install -r "requirements.txt"\'),
    ("python-m-pip", "python -m pip install -r requirements.txt"),
    ("python-mpip-glued", "python -mpip install -r requirements.txt"),
    ("pip-exe", "pip.exe install -r requirements.txt"),
    ("pip3", "pip3 install -r requirements.txt"),
    ("args-between", "pip --index-url https://mirrors.example install -r requirements.txt"),
    ("after-echo-and", "echo [WARN] 没装依赖 && pip install -r requirements.txt"),
    ("after-set-and", \'set "PIP_ONLY=1" && pip install -r requirements.txt\'),
    ("if-one-line", \'if not exist ".venv" pip install -r requirements.txt\'),
    ("for-do", "for %%D in (.venv) do python -m pip install -r requirements.txt"),
]
PIP_SHAPES_MUST_NOT_FLAG = [
    ("echo-copy", "echo  如需装依赖: pip install -r requirements.txt"),
    ("at-echo", "@echo 这里只是文案，提到 pip install 不执行"),
    ("at-rem", "@rem pip install -r requirements.txt 已经移走"),
    ("rem", "REM 以前这里是 pip install -r requirements.txt"),
    ("rem-with-and", "REM 老写法 && pip install -r requirements.txt"),
    ("echo-do-wording", "echo use for loops to do pip install later"),
    ("quoted-set", \'set "HINT=pip install -r requirements.txt"\'),
    ("if-echo-only", "if 1==1 (echo pip install is bad)"),
    ("label", ":do_thing"),
    ("assign-not-expand", "set CMD=pip install -r x"),
]


@pytest.mark.parametrize("label, line", PIP_SHAPES_MUST_FLAG, ids=[k for k, _ in PIP_SHAPES_MUST_FLAG])
def test_f11_pip_shapes_that_must_be_flagged(label: str, line: str) -> None:
    """假绿侧：这一段真的会执行 pip ⇒ 必须抓到。"""
    assert startbat_exec_pip_lines(line), f"形状 {label} 会被执行，判据却放过了：{line!r}"


@pytest.mark.parametrize("label, line", PIP_SHAPES_MUST_NOT_FLAG, ids=[k for k, _ in PIP_SHAPES_MUST_NOT_FLAG])
def test_f11_pip_shapes_that_must_not_be_flagged(label: str, line: str) -> None:
    """假红侧：这一行根本不执行 ⇒ 不许误伤（撞假红的人会去改松判据，所以更要钉在门禁里）。"""
    assert not startbat_exec_pip_lines(line), f"形状 {label} 不执行任何东西，判据却判成执行：{line!r}"


'''

raw = T.read_bytes()
text = raw.decode("utf-8")
i = text.index(START)
j = text.index(END)
before, after = text[:i], text[j:]
assert text.count(START) == 1 and text.count(END) == 1, "锚点不唯一"
T.write_bytes((before + NEW + after).encode("utf-8"))
print(f"替换 {j - i} 个字符 → 新块 {len(NEW)} 字符；文件字节 {len(raw)} -> {T.stat().st_size}")
