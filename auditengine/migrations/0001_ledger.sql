-- 0001_ledger：台账真相库的初始 schema（重构 M4）
--
-- 列名与顺序必须与 auditengine/lib.py 的 *_HEADER 完全一致：导出是按表头顺序写 CSV 的，
-- 顺序错了 read_csv 直接抛 HeaderError。这层绑定由 tests/engine/test_ledger_schema.py
-- 常驻守住（含"故意少建一列必须红"的变异证据）。
--
-- 业务编号是**项目内作用域**的（实测 SX-001 在 2026-100/2026-101/2027-001 各自存在，
-- WT-001、DG-001 同理），所以除字典外一律 (project_code, 编号) 复合主键；
-- 字典侧 DS-#### 实测全局唯一（1270 行去重后仍 1270），用单列主键。
--
-- project_code / row_no / src_file 是 CSV 里不存在的结构列，导出时被剔除，因此不影响
-- "逐字节相等"判据。三者都不是装饰：
--   project_code —— 业务编号是项目内作用域的，复合主键与外键都要它；
--   row_no —— 每张 CSV 里这一行的**原始行序**。导出按 `ORDER BY row_no` 写回，逐字节相等
--     才是结构性质而不是"这批数据恰好按编号升序"的巧合（2026-11-04 只读实测：真实三案的
--     项目台账/事项清单/问题台账/证据台账与 1270 行事项字典**确实都按编号升序**，但那是对
--     当前数据的观察，不是工具承诺；手工改过一行顺序就会让双跑报出一个并非行为差的 diff）。
--     所以它 NOT NULL 且**不给默认值**：忘了填必须撞墙，不能默默变成 0 而把顺序揉乱。
--   src_file —— 事项字典按 `事项字典_*.csv` 通配合并加载（lib.load_item_dict 会给每行挂
--     `_文件`），导出要能还原"哪条在哪份文件里"，否则多版本文件会被压成一份。
-- 所有可空取值一律用空串而不是 NULL（CSV 层本无 NULL/空串之分，见 test_csv_layer_fidelity）。

CREATE TABLE project (
  "项目编号" TEXT,
  "项目名称" TEXT,
  "被审计单位" TEXT,
  "审计类型" TEXT,
  "审计方式" TEXT,
  "年度" TEXT,
  "阶段" TEXT,
  "联网授权" TEXT,
  "密级" TEXT,
  "审计组长" TEXT,
  "主审" TEXT,
  "成员" TEXT,
  "立项日期" TEXT,
  "进点日" TEXT,
  "报告日" TEXT,
  "整改到期日" TEXT,
  "项目目录" TEXT,
  "状态" TEXT,
  row_no INTEGER NOT NULL,
  PRIMARY KEY ("项目编号")
);

CREATE TABLE item (
  project_code TEXT NOT NULL REFERENCES project("项目编号") ON DELETE RESTRICT,
  "事项编号" TEXT,
  "事项名称" TEXT,
  "对应实施方案条目" TEXT,
  "审计目标" TEXT,
  "拟用审计方法" TEXT,
  "责任人" TEXT,
  "完成状态" TEXT,
  "字典条目" TEXT,
  row_no INTEGER NOT NULL,
  PRIMARY KEY (project_code, "事项编号")
);

CREATE TABLE issue (
  project_code TEXT NOT NULL REFERENCES project("项目编号") ON DELETE RESTRICT,
  "问题编号" TEXT,
  "来源事项" TEXT,
  "所属区域" TEXT,
  "项目名称" TEXT,
  "实施机构" TEXT,
  "责任单位" TEXT,
  "问题标题" TEXT,
  "事实描述" TEXT,
  "事实描述（初稿）" TEXT,
  "涉及金额" TEXT,
  "涉及期间" TEXT,
  "问题大类" TEXT,
  "问题类型" TEXT,
  "风险等级" TEXT,
  "问题类别" TEXT,
  "分析维度" TEXT,
  "业务阶段" TEXT,
  "行为时点" TEXT,
  "依据法规" TEXT,
  "依据条款" TEXT,
  "依据全文状态" TEXT,
  "依据来源" TEXT,
  "底稿编号" TEXT,
  "证据编号" TEXT,
  "穿透分析" TEXT,
  "本质发现" TEXT,
  "制度建议" TEXT,
  "责任类型" TEXT,
  "报告编号" TEXT,
  "处理方式" TEXT,
  "整改要求" TEXT,
  "整改到期日" TEXT,
  "整改状态" TEXT,
  "销号日期" TEXT,
  "佐证材料路径" TEXT,
  "流转状态" TEXT,
  "复核留痕路径" TEXT,
  "字典条目" TEXT,
  row_no INTEGER NOT NULL,
  FOREIGN KEY (project_code, "来源事项") REFERENCES item (project_code, "事项编号") ON DELETE RESTRICT,
  PRIMARY KEY (project_code, "问题编号")
);

CREATE TABLE evidence (
  project_code TEXT NOT NULL REFERENCES project("项目编号") ON DELETE RESTRICT,
  "证据编号" TEXT,
  "问题编号" TEXT,
  "底稿编号" TEXT,
  "证据序号" TEXT,
  "证据名称" TEXT,
  "证据分类" TEXT,
  "附件类型" TEXT,
  "三标注" TEXT,
  "关键数据" TEXT,
  "证明事项" TEXT,
  "取证方式" TEXT,
  "证据来源" TEXT,
  "文件路径" TEXT,
  "完整性" TEXT,
  "针对性" TEXT,
  "取得时间" TEXT,
  row_no INTEGER NOT NULL,
  FOREIGN KEY (project_code, "问题编号") REFERENCES issue (project_code, "问题编号") ON DELETE RESTRICT,
  PRIMARY KEY (project_code, "证据编号")
);

-- 底稿/报告：文件本体仍在盘上（涉密材料不进库），库里存索引与内容哈希。
-- UNIQUE(project_code, path) 让"同一份底稿被登记两次"当场撞键，而不是静默两行。
CREATE TABLE workpaper (
  project_code TEXT NOT NULL REFERENCES project("项目编号") ON DELETE RESTRICT,
  "底稿编号" TEXT NOT NULL,
  path TEXT NOT NULL,
  sha256 TEXT NOT NULL,
  "事项编号" TEXT,
  PRIMARY KEY (project_code, "底稿编号"),
  UNIQUE (project_code, path)
);

CREATE TABLE report_doc (
  project_code TEXT NOT NULL REFERENCES project("项目编号") ON DELETE RESTRICT,
  "报告编号" TEXT NOT NULL,
  path TEXT NOT NULL,
  sha256 TEXT NOT NULL,
  PRIMARY KEY (project_code, "报告编号"),
  UNIQUE (project_code, path)
);

-- 有意的第二份（KNOWN_GAPS N101 同族，收口条件见 spec §5）：v1 为保 38 列导出保真，
-- 仍在 issue 上留 流转状态/复核留痕路径 两列；本表只追加不改写，用于事后追"谁在何时改的"。
CREATE TABLE issue_review (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  project_code TEXT NOT NULL,
  "问题编号" TEXT NOT NULL,
  "流转状态" TEXT NOT NULL DEFAULT '',
  "复核留痕路径" TEXT NOT NULL DEFAULT '',
  recorded_at TEXT NOT NULL,
  FOREIGN KEY (project_code, "问题编号") REFERENCES issue (project_code, "问题编号")
    ON DELETE RESTRICT
);

CREATE TABLE dict_item (
  "条目号" TEXT,
  "专业审计" TEXT,
  "专业审计细分" TEXT,
  "业务分类" TEXT,
  "审计事项" TEXT,
  "事项说明" TEXT,
  "核验状态" TEXT,
  "来源文号" TEXT,
  "来源文件" TEXT,
  "源文件SHA256" TEXT,
  "接收时间" TEXT,
  "扩展说明" TEXT,
  "备注" TEXT,
  src_file TEXT NOT NULL,
  row_no INTEGER NOT NULL,
  PRIMARY KEY ("条目号")
);

CREATE TABLE dict_category (
  "类别号" TEXT,
  "层级" TEXT,
  "名称" TEXT,
  "上级名称" TEXT,
  "核验状态" TEXT,
  "来源文件" TEXT,
  "源文件SHA256" TEXT,
  "说明" TEXT,
  row_no INTEGER NOT NULL,
  PRIMARY KEY ("类别号")
);

CREATE TABLE dict_aux (
  "词表" TEXT,
  "取值" TEXT,
  "层级说明" TEXT,
  "核验状态" TEXT,
  "来源文件" TEXT,
  "源文件SHA256" TEXT,
  row_no INTEGER NOT NULL,
  -- 原来这里还写了一条 UNIQUE ("词表","取值")，与下面的同名 PRIMARY KEY 重复：
  -- SQLite 的表级 PRIMARY KEY 自己就会建唯一索引，留两条只会让人以为它们能各管一件事。
  PRIMARY KEY ("词表", "取值")
);

CREATE TABLE dict_data_category (
  "编码" TEXT,
  "资料类别" TEXT,
  row_no INTEGER NOT NULL,
  PRIMARY KEY ("编码")
);

-- 编号顺延的持久状态。旧实现是"读该表已有编号取最大值"，那在读已提交之后、
-- 写之前有窗口，两个进程能取到同一个号 —— 这正是本库要消灭的类缺陷，所以发号
-- 改成同事务里 UPDATE ... RETURNING 单行取号（见 id_seq_next）。
CREATE TABLE id_seq (
  project_code TEXT NOT NULL REFERENCES project("项目编号") ON DELETE CASCADE,
  kind TEXT NOT NULL,
  next INTEGER NOT NULL CHECK (next > 0),
  PRIMARY KEY (project_code, kind)
);

CREATE TABLE project_seq (
  year TEXT NOT NULL,
  next INTEGER NOT NULL CHECK (next > 0),
  PRIMARY KEY (year)
);

-- 防篡改审计轨迹：沿用平台侧三条约定（naive-UTC 规范化、prev_hash 按 seq-1 定位、
-- hash 先空后回填），seq 与事件同事务取号。旧库(data/audit.db)里这张表 0 行，不迁移。
CREATE TABLE audit_events (
  seq INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL,
  action TEXT NOT NULL,
  user_id TEXT NOT NULL DEFAULT '',
  username TEXT NOT NULL DEFAULT '',
  resource TEXT NOT NULL DEFAULT '',
  path TEXT NOT NULL DEFAULT '',
  method TEXT NOT NULL DEFAULT '',
  status_code INTEGER NOT NULL DEFAULT 0,
  payload_json TEXT NOT NULL DEFAULT '',
  prev_hash TEXT NOT NULL DEFAULT '',
  hash TEXT NOT NULL DEFAULT ''
);
