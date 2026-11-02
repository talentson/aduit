# -*- coding: utf-8 -*-
"""auditengine —— 技能层 standards 侧 9 个脚本的仓内副本（重构 M1）。

M1 的口径是**逐字搬迁**：本包 9 个模块与
`C:\\Users\\admin\\.qoder-cn\\skills\\audit-standards\\scripts\\*.py` 逐字等价，
只允许两类改动（模块级 sys.path 注入换包内 import、模块间引用换包内形式），
外加 `bootstrap.py` 里那两个资源根常量（templates/ 与 references/ 仍在技能目录，
M6 才入包）。业务根仍是各脚本自己的 `--root`，
`lib.DEFAULT_ROOT = r"D:\\审计业务"` 本次不动（统一 AUDIT_ROOT 是 M2 的事）。

技能目录在 M1 一字未改、未删；删除它是 M6 的事，且以 M3 的双跑装置为前置闸门。
"""
