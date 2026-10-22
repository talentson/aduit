"""单独跑 E 那一遍（反证：摘掉判据 (b) 那道闸之后，"像 HUSH 但不是本轮造的"那个 PID 必须被杀掉）。

为什么单独跑：整本驱动 A..E 跑一遍要起停好几个服务，而 A/B/C/D 的读数与 rc 都已经落盘
（`.superpowers/tmp/t7fix2/wiG_controller_run_stdout.txt` 末行 `wiG_rc=1` —— **工件里是有 rc 的**，
骗人的是我那条命令的外壳：`… > f 2>&1; echo "wiG_rc=$?" | tee -a f` 让后台任务上报了 `tee` 的 0。
退出码要取**自己那条**，见 [[feedback-measure-claims-before-briefing]] 第 2 条的同族）。
E 那一遍上次死在 `NameError: GUARD_B`（实现者写完了 probe 却没来得及定义四个锚点就撞上轮次上限）。
"""
import importlib
import sys
from pathlib import Path

# 这本脚本自己就住在 `.superpowers/t7/` 里 ⇒ parent 就是那个目录。
# 原来写的是 `parent.parent / ".superpowers" / "t7"`，解出 `D:\工作\audit\.superpowers\.superpowers\t7`
# （**不存在的目录**）—— import 当时能成，只是因为解释器把"脚本所在目录"放进了 sys.path[0]，
# 不是我那行路径对。评审 F-4 点的就是这种"靠运气成立的 import"。
sys.path.insert(0, str(Path(__file__).resolve().parent))

m = importlib.import_module("wiG_orphan_guard")

rc, body, survived, md5_ok = m.guard_removal_probe()
print(f"[E] probe rc={rc}")
print(f"[E] 摘闸后那个占用者还活着吗 = {survived}（**期望 False**：闸摘了就该被杀掉，这才叫承重）")
print(f"[E] 还原 md5 一致 = {md5_ok}（期望 True）")
print(f"[E] 工件 = {m.OUT / 'wiG_E_guard_dead.txt'}")
sys.exit(0 if (not survived and md5_ok) else 1)
