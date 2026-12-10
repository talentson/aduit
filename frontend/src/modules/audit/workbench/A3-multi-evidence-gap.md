# A3 实现说明：多条取证关联缺口

现有 `POST /workpapers/generate-from-forensics` 只接受单个 `forensics_id`；第一期向导在用户勾选一条时调用 `generateFromForensics(id, 'default')`，勾选多条时仍用 `create({ project_id, title })` 完成底稿保存，并继续展示已取证列表，不写入多对多关联。

本期不修改后端数据模型或 API。该缺口不是第一期否决项。
