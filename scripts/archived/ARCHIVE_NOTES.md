# Archived Scripts - 归档说明

> 生成时间: 2026-06-05T14:40:39.955572
> 总数: 14 个脚本被标记为 deprecated

## 替代对照表

| 旧脚本 | 替代方案 |
| --- | --- |
| `cleanup_final.py` | 已被 e2e_smoke_test.py 替代 |
| `final_cleanup.py` | 已被 e2e_smoke_test.py 替代 |
| `final_merge.py` | 已被 services/knowledge/ 下的新检索替代 |
| `fix_all_flows.py` | 已被 app/api/* 的修复 round 替代 |
| `fix_flow.py` | 已被 app/api/* 的修复 round 替代 |
| `fix_flow_all.py` | 已被 app/api/* 的修复 round 替代 |
| `import_batch3.py` | 已被 scripts/import_knowledge_batch.py 替代 |
| `import_batch4.py` | 已被 scripts/import_knowledge_batch.py 替代 |
| `merge_indexes.py` | 已被 app/services/knowledge/incremental.py 替代 |
| `prep_rebuild.py` | 已被 pyproject.toml 的 console_scripts 替代 |
| `quick_verify.py` | 已被 pytest tests/ 替代 |
| `rebuild_fast.py` | 已被 alembic upgrade head 替代 |
| `sync_cases_v2.py` | 已被 scripts/import_knowledge_batch.py 替代 |
| `sync_to_faiss.py` | 已被 app/services/knowledge/incremental.py 替代 |

## 恢复方法

如需恢复某个脚本,删除首行 `# DEPRECATED:` 注释即可。

## 清理方法

确认不再需要后,可执行 `rm scripts/archived/*.deprecated.py` 物理删除。
