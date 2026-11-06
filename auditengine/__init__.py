# -*- coding: utf-8 -*-
"""auditengine —— 技能层 standards 侧 9 个脚本的仓内副本（重构 M1 搬迁，M6-A1 资源入包）。

M1 的口径是**逐字搬迁**：本包 9 个模块与技能侧 `audit-standards/scripts/*.py` 逐字等价，
只允许两类改动（模块级 sys.path 注入换包内 import、模块间引用换包内形式）。
M1 当时把两个资源根常量写成了仓库外的绝对路径（`bootstrap.py` 的 SKILL_STANDARDS_DIR 与
`doc_contract.py` 的 SKILLS_DIR 同形），代价记在 `docs/KNOWN_GAPS.md` N99：引擎套件因此在
没有那个技能目录的机器/CI 上必炸。M6-A1 已把官方模板（28 份 `.docx`）与
`类别编码.md` 逐字节复制进 `resources/`，那两个常量随之改回包内相对取值，
资源来源与逐文件 sha256 见 `resources/MANIFEST.md`。

包里现在只有两个**点名豁免**的仓库外绝对路径（判据见
`tests/engine/test_package_self_containment.py` 的 `ABS_PATH_EXEMPT`，集合相等断言）：
`lib.DEFAULT_ROOT`（业务盘默认根，按设计在仓库外）与 `doc_contract.SKILLS_DIR`
（判断层技能文档的靶子，同上）。业务根仍是各脚本自己的 `--root`；
统一 AUDIT_ROOT 是 M2 的事，本次不动。

技能目录在 M1 一字未改、未删；封存它是 M6 后续任务的事，且以 M3 的双跑装置为前置闸门。
"""
from pathlib import Path

RESOURCES_DIR = Path(__file__).resolve().parent / "resources"
OFFICIAL_TEMPLATE_DIR = RESOURCES_DIR / "templates"
CATEGORY_CODE_DOC = RESOURCES_DIR / "references" / "类别编码.md"
