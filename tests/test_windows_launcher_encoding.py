"""Windows 启动器与"文档里那条命令真的存在吗"（D4 / 2026-10-25）。

两条判据都不需要把系统跑起来，都是"陌生人照文档做"那一次实跑里长出来的。

1. **`.bat` 在中文 Windows 上必须自己切代码页。**
   `start.bat` 从前是 UTF-8 无 BOM、且没有任何 `chcp`。cmd.exe 按控制台 OEM 码本
   （本机 cp936）逐行读批处理，UTF-8 的中文注释被解成垃圾字节，其中一旦蹦出 `)`，
   正在进行的 `if (...)` 块就提前闭合，块里剩下的文字**被当成命令执行**。
   D4 抓到的原始输出（节选，完整在 `.superpowers/evidence/d4_startbat_cascade.txt`）：

   ```
   '一?*，由人决定) if' is not recognized as an internal or external command
   'logs' is not recognized as an internal or external command
   'neq' is not recognized as an internal or external command
   文件名、目录名或卷标语法不正确。
   ```

   一条文档推荐的"一键启动"，在它自己声明的平台上连解析都不能保证。所以这条用例只问
   一件事：**含非 ASCII 字节的 `.bat`，在那个字节出现之前必须已经切过代码页。**
   （`chcp 65001` 之后的行 cmd 会按 UTF-8 重读 —— 这是这条修复能生效的机制。）
   ⚠️ 修的时候踩过一次自伤：我先把中文 REM 说明插在 `chcp` 之前，于是那条说明自己就是
   第一个非 ASCII 字节，守卫继续报红。**守卫是对的，是修复错了** —— 记在这里是因为
   "工具报红"和"文件坏了"是两件事，只能靠读输出分辨。

2. **文档围栏代码块里让读者敲的启动器，文件必须在仓库里。**
   `docs/ONBOARDING.md` 从前让 Linux/macOS 用户执行 `./start.sh`，而仓库里只有
   `start-all.sh`。指一条不存在的命令比指一条慢的命令更糟：它把"照文档做"变成"照文档猜"。
   只认围栏块 —— 散文与表格里的同名文字是**叙述**：`docs/OPERATIONS.md` 的表格里明说
   "这个 checker 在仓库外"，roadmap 里写"删除 `verify_fixes.ps1` 散落"，不限定就会把
   这两类读成假红（2026-10-25 实测：各贡献 2-3 条）。
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

_DOC_PATHSPECS = ["docs/*.md", "README.md"]
_EXCLUDES = ["docs/superpowers/**"]
_CHCP = re.compile(r"(?im)^\s*chcp\s+\d+")
_FENCE = re.compile(r"^(?:```+|~~~+)")
_INVOCATION = re.compile(r"(?:^|[\s`])(?:\./)?([A-Za-z0-9_\-./]+\.(?:sh|bat|ps1))\b")


def _git_ls(pathspecs: list[str], excludes: list[str] = ()) -> list[Path]:
    env = {**os.environ, "GIT_CONFIG_COUNT": "1",
           "GIT_CONFIG_KEY_0": "safe.directory", "GIT_CONFIG_VALUE_0": str(REPO)}
    args = ["git", "ls-files", "-z", "--", *pathspecs, *(f":(exclude){p}" for p in excludes)]
    r = subprocess.run(args, cwd=REPO, capture_output=True, env=env, timeout=120)
    assert r.returncode == 0, r.stderr[:300]
    return [REPO / n.decode("utf-8") for n in r.stdout.split(b"\0") if n]


def test_bat_launchers_switch_codepage_before_any_non_ascii() -> None:
    """非 ASCII 字节之前必须有 `chcp`；纯 ASCII 的批处理怎么读都对，直接放过。"""
    bats = _git_ls(["*.bat", "scripts/*.bat"])
    assert len(bats) >= 3, f"只扫到 {len(bats)} 个 .bat —— 扫描面漂了，这条判据已经瞎"
    offenders: list[str] = []
    with_non_ascii = 0
    for bat in bats:
        raw = bat.read_bytes()
        idx = next((i for i, b in enumerate(raw) if b > 0x7F), None)
        if idx is None:
            continue
        with_non_ascii += 1
        head = raw[:idx].decode("utf-8", errors="replace")
        if not _CHCP.search(head):
            offenders.append(
                f"{bat.relative_to(REPO).as_posix()}: 第 {idx} 字节起出现非 ASCII，"
                "但它之前没有 chcp（cp936 控制台下这一行会被解成垃圾，垃圾里的 ) 会闭合 if 块）"
            )
    assert with_non_ascii >= 1, "没有任何 .bat 含非 ASCII —— 扫描面或规则漂走了，来看一眼"
    assert not offenders, (
        "这些 .bat 在中文 Windows 的控制台码本下不能可靠解析：\n  " + "\n  ".join(offenders)
        + "\n改法：在 `@echo off` 之后、任何中文出现之前加一行 `chcp 65001 >nul`，"
          "或者把注释改成 ASCII。"
    )


def test_documented_launcher_commands_point_at_real_files() -> None:
    """文档**围栏代码块**里让读者敲的启动器路径，必须能在仓库根或 `scripts/` 下找到。"""
    missing: list[str] = []
    checked = 0
    for doc in _git_ls(_DOC_PATHSPECS, _EXCLUDES):
        rel = doc.relative_to(REPO).as_posix()
        in_fence = False
        for lineno, line in enumerate(
            doc.read_text(encoding="utf-8", errors="replace").splitlines(), start=1
        ):
            if _FENCE.match(line.strip()):
                in_fence = not in_fence
                continue
            if not in_fence:
                continue
            # 注释不是命令：shell 的 `#` 之后、批处理的整行 REM/@REM 都不参与匹配。
            # （实测假红形状：ONBOARDING 修好之后那行写成 `./start-all.sh  # 仓库里没有 start.sh`,
            #  被这条判据读成"让读者执行 start.sh" —— 文档说的是反话，判据不懂反话，所以只读命令位。）
            probe = line.strip()
            if probe.startswith("#"):
                continue  # 整行 shell 注释（DEPLOYMENT.md:43 就是这种：叙述里提到 start.bat）
            if probe.upper().startswith(("REM", "::", "@REM")):
                continue
            probe = probe.split(" #", 1)[0]
            for name in _INVOCATION.findall(probe):
                checked += 1
                base = name.split("/")[-1]
                if (REPO / name).exists() or (REPO / "scripts" / base).exists():
                    continue
                missing.append(
                    f"{rel}:{lineno} 代码块里让读者执行 `{name}`，"
                    "但仓库根与 scripts/ 下都没有这个文件"
                )
    assert checked >= 2, (
        f"围栏代码块里只点到 {checked} 条启动器命令（2026-10-25 的读数是 2 条："
        "漂了 —— 两种都该人来判一次，不该让它默默变绿"
    )
    assert not missing, (
        "这些文档指向了不存在的启动脚本（指一条不存在的命令 = 让读者去猜）：\n  "
        + "\n  ".join(sorted(set(missing)))
    )
