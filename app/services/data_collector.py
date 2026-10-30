"""通用数据采集引擎 — 支持多源数据接入、SQL直连、文件导入、行业模板。

支持的数据源类型:
  ── 结构化数据 ──
  - 关系型数据库直连: SQLite(内置), MySQL, PostgreSQL, SQL Server, Oracle(可选)
  - 数据库备份/dump: .sql, .bak, .dump, .sqlite/.db, .mdb/.accdb
  - 表格文件: .xlsx/.xls, .csv/.tsv, .dbf, .ods, .parquet, .json, .xml
  - ERP备份(财务): 用友/金蝶/管家婆/速达/新中大 (复用 finance_data_importer)

  ── 非结构化数据 ──
  - 文档: .pdf, .docx/.doc, .pptx/.ppt, .txt, .md
  - 图片/扫描件: .png/.jpg/.jpeg/.bmp/.tiff(自动OCR)
  - 日志: .log, .txt(结构化日志解析)
  - 邮件: .eml, .msg, .pst
  - 压缩归档: .zip, .rar, .7z, .tar.gz(自动解压递归)

  ── 行业模板 ──
  - 行政事业单位: 预算/决算/三公经费/政府采购/固定资产
  - 国有企业: 财务报表/国资监管/三重一大/投资管理
  - 工程建设: 招投标/合同/结算/签证/进度款
  - 金融/银行: 贷款/存款/票据/反洗钱/信贷
  - 医疗/教育: 收费/医保/采购/科研经费
  - 通用企业: 全科目财务/税务/人力/供应链

  ── SQL AI辅助 ──
  - 自然语言转SQL
  - 自动Schema理解
  - 查询结果异常检测
  - 智能数据画像
"""
from __future__ import annotations

import csv
import io
import json
import re
import sqlite3
import uuid as _uuid
import zipfile
from collections import defaultdict
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

import defusedxml.ElementTree as ET

from app.core.logging import get_logger

logger = get_logger("audit.data_collector")

def _str_uuid():
    return str(_uuid.uuid4())


@dataclass
class DataSourceInfo:
    """数据源连接信息。"""
    id: str
    name: str
    db_type: str
    host: str = ""
    port: int = 0
    database: str = ""
    username: str = ""
    password: str = ""
    conn_str: str = ""
    tables: list[dict] = field(default_factory=list)
    status: str = "disconnected"
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat() + "Z")


@dataclass
class DataSet:
    """导入的数据集。"""
    id: str
    name: str
    source_type: str
    tables: dict[str, list[dict]] = field(default_factory=dict)
    schema: dict[str, list[dict]] = field(default_factory=dict)
    total_rows: int = 0
    metadata: dict = field(default_factory=dict)
    quality_issues: list[dict] = field(default_factory=list)
    imported_at: str = field(default_factory=lambda: datetime.utcnow().isoformat() + "Z")


@dataclass
class SQLQueryResult:
    """SQL查询结果。"""
    success: bool
    columns: list[str] = field(default_factory=list)
    rows: list[dict] = field(default_factory=list)
    row_count: int = 0
    error: str = ""
    execution_time_ms: float = 0.0
    ai_insights: list[str] = field(default_factory=list)
    anomalies: list[dict] = field(default_factory=list)
    affected_rows: int = 0
    last_insert_id: int | None = None


class UniversalDataCollector:
    """通用数据采集器。"""

    STRUCTURED_EXTS = {
        ".xlsx", ".xls", ".csv", ".tsv", ".mdb", ".accdb",
        ".db", ".sqlite", ".sqlite3", ".db3",
        ".json", ".xml", ".dbf", ".ods", ".parquet",
        ".sql", ".bak", ".dump",
    }
    UNSTRUCTURED_EXTS = {
        ".pdf", ".docx", ".doc", ".pptx", ".ppt",
        ".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".tif", ".gif",
        ".log", ".eml", ".msg",
        ".zip", ".rar", ".7z", ".tar", ".gz",
        ".txt", ".md", ".rtf", ".html", ".htm",
    }

    FINANCE_EXTS = {".xlsx", ".xls", ".csv", ".mdb", ".accdb", ".db", ".sqlite", ".bak", ".txt", ".zip"}

    INDUSTRY_TEMPLATES = {
        "government": {
            "name": "行政事业单位",
            "keywords": ["预算", "决算", "三公经费", "政府采购", "固定资产", "财政拨款", "非税收入", "国库支付", "往来款"],
            "required_tables": ["凭证", "余额表", "预算", "决算"],
            "risk_keywords": ["公款", "私存", "违规", "超标准", "虚列"],
        },
        "soe": {
            "name": "国有企业",
            "keywords": ["国资", "三重一大", "投资", "融资", "担保", "关联交易", "改制", "评估", "产权"],
            "required_tables": ["凭证", "报表", "投资", "担保"],
            "risk_keywords": ["国有资产流失", "违规担保", "利益输送", "暗箱操作"],
        },
        "construction": {
            "name": "工程建设",
            "keywords": ["招标", "投标", "中标", "合同", "结算", "签证", "进度款", "变更", "索赔", "竣工"],
            "required_tables": ["招标", "合同", "结算", "签证"],
            "risk_keywords": ["围标", "串标", "转包", "违法分包", "虚假签证"],
        },
        "finance": {
            "name": "金融/银行",
            "keywords": ["贷款", "存款", "票据", "信贷", "授信", "担保", "不良", "利差", "反洗钱"],
            "required_tables": ["贷款", "存款", "票据"],
            "risk_keywords": ["违规放贷", "关联贷款", "资金池", "影子银行"],
        },
        "medical": {
            "name": "医疗机构",
            "keywords": ["收费", "医保", "药品", "耗材", "采购", "处方", "检查", "住院", "门诊"],
            "required_tables": ["收费", "药品", "采购"],
            "risk_keywords": ["骗保", "过度医疗", "回扣", "虚记费用"],
        },
        "education": {
            "name": "教育机构",
            "keywords": ["学费", "科研经费", "采购", "基建", "奖学金", "助学金", "招生"],
            "required_tables": ["收费", "经费", "采购"],
            "risk_keywords": ["乱收费", "套取经费", "违规招生"],
        },
        "enterprise": {
            "name": "通用企业",
            "keywords": ["凭证", "账簿", "报表", "发票", "合同", "银行", "往来", "存货", "应收", "应付"],
            "required_tables": ["凭证", "余额表", "报表"],
            "risk_keywords": ["两套账", "虚开发票", "账外账", "小金库"],
        },
    }

    DB_TYPE_MAP = {
        "sqlite": {"port": 0, "label": "SQLite", "driver": "builtin"},
        "mysql": {"port": 3306, "label": "MySQL/MariaDB", "driver": "pymysql"},
        "postgresql": {"port": 5432, "label": "PostgreSQL", "driver": "psycopg2"},
        "sqlserver": {"port": 1433, "label": "SQL Server", "driver": "pyodbc"},
        "oracle": {"port": 1521, "label": "Oracle", "driver": "cx_Oracle"},
    }

    def __init__(self, work_dir: str | None = None):
        if work_dir:
            base_dir = Path(work_dir)
        else:
            try:
                from app.core.config import get_settings
                base_dir = Path(get_settings().upload_dir)
            except Exception:
                base_dir = Path("./output")
        self.work_dir = base_dir / "data_collection"
        self.work_dir.mkdir(parents=True, exist_ok=True)
        self.db_dir = self.work_dir / "databases"
        self.db_dir.mkdir(parents=True, exist_ok=True)
        self.file_dir = self.work_dir / "files"
        self.file_dir.mkdir(parents=True, exist_ok=True)
        self.unstructured_dir = self.work_dir / "unstructured"
        self.unstructured_dir.mkdir(parents=True, exist_ok=True)
        self._datasets: dict[str, DataSet] = {}
        self._connections: dict[str, sqlite3.Connection] = {}
        self._closed = False

    def close(self) -> None:
        """关闭所有SQLite连接，释放资源。"""
        if self._closed:
            return
        self._closed = True
        for conn in self._connections.values():
            try:
                conn.close()
            except Exception:
                pass
        self._connections.clear()

    def __enter__(self) -> UniversalDataCollector:
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:
            pass

    def _get_conn(self, ds_id: str = "default") -> sqlite3.Connection:
        if self._closed:
            raise RuntimeError("UniversalDataCollector 已关闭，请重新创建实例")
        if ds_id not in self._connections:
            db_path = self.db_dir / f"{ds_id}.db"
            # 本类是模块级单例，目录只在 __init__ 建过一次；运行期间目录被清理
            # （测试的 tmp upload_dir、或运维删了 output/）就会让 connect() 抛
            # OperationalError: unable to open database file，且直到重启才恢复。
            self.db_dir.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(str(db_path), check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA foreign_keys=ON")
            self._connections[ds_id] = conn
            self._ensure_meta_table(conn)
        return self._connections[ds_id]

    def _ensure_meta_table(self, conn: sqlite3.Connection):
        conn.execute("""
            CREATE TABLE IF NOT EXISTS _table_meta (
                table_name TEXT PRIMARY KEY,
                original_name TEXT DEFAULT '',
                source_file TEXT DEFAULT '',
                imported_at TEXT DEFAULT '',
                data_category TEXT DEFAULT '',
                row_count INTEGER DEFAULT 0
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS _query_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sql_text TEXT NOT NULL,
                success INTEGER DEFAULT 0,
                execution_time_ms REAL DEFAULT 0,
                affected_rows INTEGER DEFAULT 0,
                error_message TEXT DEFAULT '',
                executed_at TEXT DEFAULT ''
            )
        """)
        conn.commit()

    def _save_table_meta(self, conn: sqlite3.Connection, table_name: str, original_name: str,
                         source_file: str = "", data_category: str = "", row_count: int = 0):
        conn.execute(
            "INSERT OR REPLACE INTO _table_meta (table_name, original_name, source_file, imported_at, data_category, row_count) VALUES (?,?,?,?,?,?)",
            (table_name, original_name, source_file, datetime.utcnow().isoformat() + "Z", data_category, row_count)
        )
        conn.commit()

    def _get_table_meta(self, conn: sqlite3.Connection, table_name: str) -> dict:
        cur = conn.execute("SELECT * FROM _table_meta WHERE table_name=?", (table_name,))
        row = cur.fetchone()
        if row:
            return dict(row)
        return {}

    def _sanitize_table_name(self, name: str) -> str:
        clean = re.sub(r'[^\w\u4e00-\u9fff]', '_', name)
        return f"t_{clean}"[:60]

    def _sanitize_identifier(self, name: str) -> str:
        return re.sub(r'[^\w\u4e00-\u9fff]', '_', str(name))

    def _detect_column_type(self, values: list) -> str:
        non_null = [v for v in values if v is not None and str(v).strip() != ""]
        if not non_null:
            return "TEXT"
        date_patterns = [
            (re.compile(r'^\d{4}[-/]\d{1,2}[-/]\d{1,2}\s+\d{1,2}:\d{1,2}(:\d{1,2})?$'), "DATETIME"),
            (re.compile(r'^\d{4}[-/]\d{1,2}[-/]\d{1,2}$'), "DATE"),
            (re.compile(r'^\d{4}年\d{1,2}月\d{1,2}日(\s+\d{1,2}[:时]\d{1,2}分?)?$'), "DATETIME"),
            (re.compile(r'^\d{1,2}[-/]\d{1,2}[-/]\d{4}$'), "DATE"),
        ]
        date_hits = 0
        datetime_hits = 0
        for v in non_null[:80]:
            s = str(v).strip()
            for pat, tp in date_patterns:
                if pat.match(s):
                    if tp == "DATETIME":
                        datetime_hits += 1
                    else:
                        date_hits += 1
                    break
        total = min(len(non_null), 80)
        if date_hits + datetime_hits > total * 0.7:
            return "DATETIME" if datetime_hits > date_hits else "DATE"
        try:
            for v in non_null[:80]:
                s = str(v).replace(",", "").replace("￥", "").replace("%", "").strip()
                float(s)
            has_pct = any("%" in str(v) for v in non_null[:50])
            has_dec = any("." in str(v).replace(",", "") for v in non_null[:50])
            return "REAL" if has_dec or has_pct else "INTEGER"
        except (ValueError, TypeError):
            return "TEXT"

    def _save_table_to_sqlite(self, conn: sqlite3.Connection, table_name: str,
                               columns: list[str], rows: list[list],
                               column_types: dict[str, str] | None = None,
                               source_file: str = "", data_category: str = "") -> dict:
        safe_name = self._sanitize_table_name(table_name)
        col_types = column_types or {}
        col_defs = []
        safe_columns = [self._sanitize_identifier(c) for c in columns]
        for idx, col in enumerate(safe_columns):
            sample_vals = [r[idx] for r in rows[:200] if idx < len(r) and r[idx] is not None]
            ct = col_types.get(columns[idx], self._detect_column_type(sample_vals))
            col_defs.append(f'"{col}" {ct}')
        col_defs.insert(0, '"_row_id" INTEGER PRIMARY KEY AUTOINCREMENT')
        create_sql = f'CREATE TABLE IF NOT EXISTS "{safe_name}" ({", ".join(col_defs)})'  # nosec B608 - safe_name已验证，列名已清理
        conn.execute(f'DROP TABLE IF EXISTS "{safe_name}"')  # nosec B608
        conn.execute(create_sql)
        if rows:
            placeholders = ", ".join(["?"] * len(safe_columns))
            insert_sql = f'INSERT INTO "{safe_name}" ({", ".join(f"{chr(34)}{c}{chr(34)}" for c in safe_columns)}) VALUES ({placeholders})'  # nosec B608
            batch_size = 500
            for i in range(0, len(rows), batch_size):
                batch = []
                for r in rows[i:i+batch_size]:
                    row = list(r) + [None] * (len(safe_columns) - len(r))
                    batch.append(tuple(row[:len(safe_columns)]))
                conn.executemany(insert_sql, batch)
        conn.commit()
        cur = conn.execute(f'SELECT COUNT(*) FROM "{safe_name}"')  # nosec B608
        count = cur.fetchone()[0]
        cursor = conn.execute(f'PRAGMA table_info("{safe_name}")')  # nosec B608
        schema = [{"name": r[1], "type": r[2], "notnull": bool(r[3]), "pk": bool(r[5])} for r in cursor.fetchall()]
        self._save_table_meta(conn, safe_name, table_name, source_file, data_category, count)
        return {"table_name": safe_name, "original_name": table_name, "row_count": count, "columns": schema}

    def import_csv(self, file_path: str | Path, delimiter: str = ",", encoding: str = "", table_name: str = "", source_file: str = "") -> tuple[dict, list[dict]]:
        """导入CSV/TSV文件。"""
        path = Path(file_path)
        tname = table_name or path.stem
        src_file = source_file or path.name
        encodings = [encoding] if encoding else ["utf-8-sig", "utf-8", "gbk", "gb2312", "latin-1"]
        content = None
        used_enc = "utf-8"
        for enc in encodings:
            try:
                content = path.read_text(encoding=enc)
                used_enc = enc
                break
            except (UnicodeDecodeError, UnicodeError):
                continue
        if content is None:
            content = path.read_bytes().decode("latin-1")
            used_enc = "latin-1"
        if delimiter == "\t" or path.suffix.lower() == ".tsv":
            delimiter = "\t"
        sniffer = csv.Sniffer()
        # 候选集**必须限制**（先例就在本仓：`app/services/bank_flow_analyzer.py:170-183`
        # 的 `detect_delimiter` 只允许 `candidates` 里的字符，还要 `if dialect.delimiter in candidates`）。
        # 原来这里 `sniff(content[:4096])` 不带 delimiters，于是单列 CSV 会被它拿**数字当分隔符**
        # ——2026-10-24 D3 复审实测：一份 amount 单列文件被嗅成 `'1'`/`'2'`，
        # `0.1×6000` 整列存成 `0.0`、`2.0/10.1×6000` 整列存成 NULL，**且没有任何报错**。
        # 对审计产品这是最坏的一类：数据在进入任何指标之前就被静默改写。
        # 限制成 `,;\t|` 之后，嗅不到就抛 → 走下面 except → 沿用调用方传来的分隔符（默认 `,`），
        # 也就是"宁可按显式参数读，也不猜一个把列撕碎的角色"。
        # 仍然没解决的一点（记在 D3 报告里）：签名是 `delimiter: str = ","`，
        # 所以"调用方显式要 `;`"与"没人传参数、默认 `,`"在这里不可区分，嗅出来的仍会盖掉显式值；
        # 要真正尊重调用方，需要把默认值换成哨兵（`None`）并检查所有调用点 —— 那是另一笔账。
        try:
            dialect = sniffer.sniff(content[:4096], delimiters=",;\t|")
            if dialect.delimiter in (",", ";", "\t", "|"):
                delimiter = dialect.delimiter
        except Exception:
            pass
        reader = csv.reader(io.StringIO(content), delimiter=delimiter)
        rows_list = list(reader)
        if not rows_list:
            return {"table_name": path.stem, "row_count": 0, "columns": []}, []
        headers = [h.strip() if h.strip() else f"col_{i}" for i, h in enumerate(rows_list[0])]
        seen = set()
        unique_headers = []
        for h in headers:
            base = h
            n = 1
            while h in seen:
                h = f"{base}_{n}"
                n += 1
            seen.add(h)
            unique_headers.append(h)
        data_rows = rows_list[1:]
        parsed_rows = []
        issues = []
        for _ri, row in enumerate(data_rows):
            parsed = []
            for ci, val in enumerate(row):
                if ci >= len(unique_headers):
                    break
                v = val.strip() if isinstance(val, str) else val
                if v == "":
                    parsed.append(None)
                else:
                    try:
                        parsed.append(int(v.replace(",", "")))
                    except (ValueError, TypeError):
                        try:
                            parsed.append(float(v.replace(",", "").replace("￥", "").replace("%", "")))
                        except (ValueError, TypeError):
                            parsed.append(v)
            parsed_rows.append(parsed)
        conn = self._get_conn()
        info = self._save_table_to_sqlite(conn, tname, unique_headers, parsed_rows,
                                           source_file=src_file, data_category="csv")
        info["source_file"] = src_file
        info["encoding"] = used_enc
        info["delimiter"] = delimiter
        return info, issues

    def _find_excel_header_idx(self, all_rows: list[list]) -> int:
        header_idx = 0
        for i, row in enumerate(all_rows[:10]):
            non_empty = sum(1 for c in row if c is not None and str(c).strip())
            if non_empty >= 2:
                header_idx = i
                break
        return header_idx

    def _build_merge_map(self, ws) -> dict:
        merge_map = {}
        for mr in ws.merged_cells.ranges:
            min_col, min_row, max_col, max_row = mr.bounds
            top_left = ws.cell(row=min_row, column=min_col).value
            for rr in range(min_row, max_row + 1):
                for cc in range(min_col, max_col + 1):
                    if rr != min_row or cc != min_col:
                        merge_map[(rr, cc)] = top_left
        return merge_map

    def _extract_excel_headers(self, all_rows: list[list], header_idx: int, merge_map: dict) -> list[str]:
        headers = []
        for ci, h in enumerate(all_rows[header_idx]):
            cell_key = (header_idx + 1, ci + 1)
            if h is None and cell_key in merge_map:
                h = merge_map[cell_key]
            col_name = str(h).strip() if h is not None else f"col_{ci}"
            if not col_name:
                col_name = f"col_{ci}"
            headers.append(col_name[:64])
        seen = set()
        unique_headers = []
        for h in headers:
            base = h
            n = 1
            while h in seen:
                h = f"{base}_{n}"
                n += 1
            seen.add(h)
            unique_headers.append(h)
        return unique_headers

    def _parse_excel_data_rows(self, all_rows: list[list], header_idx: int, unique_headers: list[str], merge_map: dict) -> list[list]:
        data_rows = []
        for ri in range(header_idx + 1, len(all_rows)):
            raw_row = all_rows[ri]
            parsed = []
            for ci in range(len(unique_headers)):
                v = raw_row[ci] if ci < len(raw_row) else None
                cell_key = (ri + 1, ci + 1)
                if v is None and cell_key in merge_map:
                    v = merge_map[cell_key]
                if isinstance(v, (datetime, date)):
                    v = v.strftime("%Y-%m-%d %H:%M:%S") if isinstance(v, datetime) else v.strftime("%Y-%m-%d")
                if isinstance(v, str):
                    v = v.strip()
                    if v == "":
                        v = None
                parsed.append(v)
            if any(v is not None for v in parsed):
                data_rows.append(parsed)
        return data_rows

    def _generate_sheet_table_name(self, base_name: str, sname: str | int, sheets_to_process: list, wb_sheetnames: list[str]) -> str:
        tname = f"{base_name}_{sname}" if len(sheets_to_process) > 1 or isinstance(sname, str) else base_name
        if isinstance(sname, int):
            tname = f"{base_name}_{wb_sheetnames[sname]}"
        return tname

    def import_excel(self, file_path: str | Path, sheet_name: str | int | None = None, table_name: str = "", source_file: str = "") -> tuple[list[dict], list[dict]]:
        """导入Excel文件（支持多sheet）。"""
        from openpyxl import load_workbook
        path = Path(file_path)
        base_name = table_name or path.stem
        src_file = source_file or path.name
        wb = load_workbook(str(path), read_only=False, data_only=True)
        try:
            results = []
            all_issues = []
            sheets_to_process = [sheet_name] if sheet_name is not None else wb.sheetnames
            for sname in sheets_to_process:
                try:
                    ws = wb[sname] if isinstance(sname, str) else wb[wb.sheetnames[sname]]
                except (KeyError, IndexError):
                    continue
                all_rows = []
                for row in ws.iter_rows(values_only=True):
                    all_rows.append(list(row))
                if len(all_rows) < 2:
                    continue
                header_idx = self._find_excel_header_idx(all_rows)
                merge_map = self._build_merge_map(ws)
                unique_headers = self._extract_excel_headers(all_rows, header_idx, merge_map)
                data_rows = self._parse_excel_data_rows(all_rows, header_idx, unique_headers, merge_map)
                tname = self._generate_sheet_table_name(base_name, sname, sheets_to_process, wb.sheetnames)
                conn = self._get_conn()
                info = self._save_table_to_sqlite(conn, tname, unique_headers, data_rows,
                                                   source_file=src_file, data_category="excel")
                info["source_file"] = src_file
                info["sheet_name"] = str(sname)
                results.append(info)
            return results, all_issues
        finally:
            wb.close()

    def import_json(self, file_path: str | Path, table_name: str = "", source_file: str = "") -> tuple[dict, list[dict]]:
        """导入JSON文件（支持数组或对象，多list自动拆表）。"""
        path = Path(file_path)
        tname = table_name or path.stem
        src_file = source_file or path.name
        content = path.read_text(encoding="utf-8")
        data = json.loads(content)

        def _flatten_record_lists(obj, prefix=""):
            tables = []
            if isinstance(obj, list) and obj and all(isinstance(x, dict) for x in obj):
                tables.append((prefix or tname, obj))
            elif isinstance(obj, dict):
                for key, val in obj.items():
                    if isinstance(val, list) and val and all(isinstance(x, dict) for x in val):
                        tables.append((f"{prefix}_{key}" if prefix else key, val))
                    elif isinstance(val, dict):
                        tables.extend(_flatten_record_lists(val, f"{prefix}_{key}" if prefix else key))
            return tables

        sub_tables = _flatten_record_lists(data)
        if not sub_tables:
            if isinstance(data, list):
                sub_tables = [(tname, data)]
            elif isinstance(data, dict):
                sub_tables = [(tname, [data])]
            else:
                sub_tables = [(tname, [{"value": data}])]

        conn = self._get_conn()
        all_infos = []
        for sub_name, records in sub_tables:
            safe_name = sub_name if sub_name != tname else tname
            if not records:
                continue
            if not isinstance(records[0], dict):
                records = [{"value": v} for v in records]
            columns_set = []
            for r in records[:500]:
                for k in r.keys():
                    if k not in columns_set:
                        columns_set.append(k)
            rows = []
            for r in records:
                row = []
                for col in columns_set:
                    v = r.get(col)
                    if isinstance(v, (dict, list)):
                        v = json.dumps(v, ensure_ascii=False)
                    row.append(v)
                rows.append(row)
            info = self._save_table_to_sqlite(conn, safe_name, columns_set, rows,
                                               source_file=src_file, data_category="json")
            info["source_file"] = src_file
            all_infos.append(info)
        if not all_infos:
            return [], []
        return all_infos, []

    def import_xml(self, file_path: str | Path, table_name: str = "", source_file: str = "") -> tuple[dict, list[dict]]:
        """导入XML文件（扁平化）。"""
        path = Path(file_path)
        tname = table_name or path.stem
        src_file = source_file or path.name
        tree = ET.parse(str(path))
        root = tree.getroot()
        records = []
        for elem in root.iter():
            if len(elem) > 0 and all(len(child) == 0 or not child.attrib for child in elem):
                rec = {}
                for child in elem:
                    if child.text and child.text.strip():
                        rec[child.tag] = child.text.strip()
                rec.update(elem.attrib)
                if rec:
                    records.append(rec)
        if not records:
            for elem in root.iter():
                if elem.attrib:
                    records.append(dict(elem.attrib))
                    break
        if not records:
            records = [{"tag": root.tag, "text": (root.text or "").strip()}]
        columns_set = []
        for r in records[:500]:
            for k in r.keys():
                if k not in columns_set:
                    columns_set.append(k)
        rows = [[r.get(c) for c in columns_set] for r in records]
        conn = self._get_conn()
        info = self._save_table_to_sqlite(conn, tname, columns_set, rows,
                                           source_file=src_file, data_category="xml")
        info["source_file"] = src_file
        return info, []

    def import_sqlite_db(self, file_path: str | Path, table_prefix: str = "") -> tuple[list[dict], list[dict]]:
        """导入SQLite数据库文件（附加到分析库）。"""
        path = Path(file_path)
        src_conn = sqlite3.connect(str(path))
        try:
            src_conn.row_factory = sqlite3.Row
            cur = src_conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")
            tables = [r[0] for r in cur.fetchall()]
            results = []
            conn = self._get_conn()
            if table_prefix:
                prefix = table_prefix.rstrip("_") + "_"
            else:
                prefix = f"{path.stem}_"
            for tname in tables:
                try:
                    src_cur = src_conn.execute(f'SELECT * FROM "{tname}"')  # nosec B608 - 表名来自系统表sqlite_master
                    col_info = src_cur.description
                    columns = [d[0] for d in col_info]
                    rows = [list(r) for r in src_cur.fetchall()]
                    new_name = prefix + tname
                    info = self._save_table_to_sqlite(conn, new_name, columns, rows,
                                                       source_file=path.name, data_category="sqlite_db")
                    info["original_db"] = path.name
                    info["original_table"] = tname
                    results.append(info)
                except Exception as e:
                    logger.warning("导入SQLite表 %s 失败: %s", tname, e)
            return results, []
        finally:
            src_conn.close()

    def _read_sql_file(self, path: Path) -> str | None:
        encodings = ["utf-8", "utf-8-sig", "gbk", "gb2312", "latin-1"]
        for enc in encodings:
            try:
                return path.read_text(encoding=enc, errors="replace")
            except Exception:
                continue
        return None

    def _clean_sql_comments(self, content: str) -> str:
        content = re.sub(r'--.*$', '', content, flags=re.MULTILINE)
        content = re.sub(r'/\*.*?\*/', '', content, flags=re.DOTALL)
        return content

    def _parse_create_columns(self, body: str) -> list[str]:
        cols = []
        depth = 0
        cur_line = ""
        for ch in body:
            if ch == "(":
                depth += 1
                cur_line += ch
            elif ch == ")":
                depth -= 1
                cur_line += ch
            elif ch == "," and depth == 0:
                line = cur_line.strip().rstrip(",")
                if line and not line.upper().startswith(("PRIMARY", "KEY", "FOREIGN", "CONSTRAINT", "UNIQUE", "INDEX", "CHECK", "FULLTEXT")):
                    cm = re.match(r'[`"\']?(\w+)[`"\']?\s+', line)
                    if cm:
                        cols.append(cm.group(1))
                cur_line = ""
            else:
                cur_line += ch
        line = cur_line.strip().rstrip(",")
        if line and not line.upper().startswith(("PRIMARY", "KEY", "FOREIGN", "CONSTRAINT", "UNIQUE", "INDEX", "CHECK", "FULLTEXT")):
            cm = re.match(r'[`"\']?(\w+)[`"\']?\s+', line)
            if cm:
                cols.append(cm.group(1))
        return cols

    def _parse_create_tables(self, content: str) -> dict[str, list[str]]:
        create_re = re.compile(
            r'CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?[`"\']?(\w+)[`"\']?\s*\((.*?)\)\s*;',
            re.IGNORECASE | re.DOTALL
        )
        table_columns: dict[str, list[str]] = {}
        for m in create_re.finditer(content):
            tname = m.group(1)
            body = m.group(2)
            cols = self._parse_create_columns(body)
            if cols:
                table_columns[tname] = cols
        return table_columns

    def _split_values(self, s: str) -> list[str]:
        groups = []
        depth = 0
        current = ""
        in_str = False
        str_char = None
        for ch in s:
            if ch in ("'", '"') and not in_str:
                in_str = True
                str_char = ch
                current += ch
            elif ch == str_char and in_str:
                in_str = False
                str_char = None
                current += ch
            elif ch == "(" and not in_str:
                if depth == 0:
                    current = ""
                else:
                    current += ch
                depth += 1
            elif ch == ")" and not in_str:
                depth -= 1
                if depth == 0:
                    groups.append(current.strip())
                    current = ""
                else:
                    current += ch
            elif ch == "," and depth == 0 and not in_str:
                pass
            else:
                current += ch
        return groups

    def _parse_value(self, p: str):
        p = p.strip()
        if p.upper() in ("NULL", "DEFAULT"):
            return None
        if (p.startswith("'") and p.endswith("'")) or (p.startswith('"') and p.endswith('"')):
            return p[1:-1].replace("''", "'").replace("\\'", "'")
        try:
            return int(p)
        except ValueError:
            try:
                return float(p)
            except ValueError:
                return p

    def _parse_row(self, v: str) -> list:
        parts = []
        cur = ""
        in_s = False
        sc = None
        for ch in v:
            if ch in ("'", '"') and not in_s:
                in_s = True
                sc = ch
            elif ch == sc and in_s:
                in_s = False
                sc = None
            elif ch == "," and not in_s:
                parts.append(cur.strip())
                cur = ""
                continue
            cur += ch
        if cur.strip():
            parts.append(cur.strip())
        return [self._parse_value(p) for p in parts]

    def _parse_insert_statements(self, content: str, table_columns: dict[str, list[str]]) -> dict[str, list[list]]:
        insert_re = re.compile(
            r'INSERT\s+(?:IGNORE\s+)?INTO\s+[`"\']?(\w+)[`"\']?\s*(?:\(([^)]+)\))?\s*VALUES\s*(.*?)\s*;',
            re.IGNORECASE | re.DOTALL
        )
        tables: dict[str, list[list]] = defaultdict(list)
        for m in insert_re.finditer(content):
            tname = m.group(1)
            col_str = m.group(2)
            val_str = m.group(3)
            if col_str:
                cols = [c.strip().strip('`"\'[]') for c in col_str.split(",")]
            else:
                cols = table_columns.get(tname, [])
            if not cols:
                continue
            value_groups = self._split_values(val_str)
            for vg in value_groups:
                if not vg.strip():
                    continue
                row = self._parse_row(vg)
                if len(row) == len(cols):
                    tables[tname].append(row)
                elif len(row) > len(cols):
                    tables[tname].append(row[:len(cols)])
        return tables

    def import_sql_dump(self, file_path: str | Path) -> tuple[list[dict], list[dict]]:
        """导入SQL dump文件（.sql，支持INSERT/CREATE语句解析）。"""
        path = Path(file_path)
        content = self._read_sql_file(path)
        if content is None:
            return [{"table_name": "sql_dump_meta", "error": "无法读取文件编码", "source_file": path.name}], []
        content = self._clean_sql_comments(content)
        table_columns = self._parse_create_tables(content)
        tables = self._parse_insert_statements(content, table_columns)
        results = []
        conn = self._get_conn()
        for tname, rows in tables.items():
            cols = table_columns.get(tname, [f"col_{i}" for i in range(len(rows[0]) if rows else 0)])
            if not cols and rows:
                cols = [f"col_{i}" for i in range(len(rows[0]))]
            info = self._save_table_to_sqlite(conn, tname, cols, rows,
                                               source_file=path.name, data_category="sql_dump")
            info["source_file"] = path.name
            results.append(info)
        if not results:
            logger.info("SQL dump无INSERT语句可导入，仅记录元数据")
            return [{"table_name": "sql_dump_meta", "row_count": 0, "note": "无可导入数据", "source_file": path.name}], []
        return results, []

    def import_access(self, file_path: str | Path) -> tuple[list[dict], list[dict]]:
        """导入Access数据库(.mdb/.accdb)。"""
        try:
            import pyodbc
        except ImportError:
            logger.warning("pyodbc未安装，Access数据库需要安装pyodbc和Microsoft Access驱动")
            return self._import_access_via_mdb(file_path)
        path = Path(file_path)
        results = []
        conn = None
        try:
            conn_str = f"DRIVER={{Microsoft Access Driver (*.mdb, *.accdb)}};DBQ={path}"
            conn = pyodbc.connect(conn_str)
            cur = conn.cursor()
            tables = [r.table_name for r in cur.tables(tableType="TABLE")]
            for tname in tables:
                try:
                    cur.execute(f"SELECT * FROM [{tname}]")  # nosec B608 - 表名来自Access系统表
                    cols = [d[0] for d in cur.description]
                    rows = [list(r) for r in cur.fetchall()]
                    info = self._save_table_to_sqlite(self._get_conn(), tname, cols, rows)
                    info["source_file"] = path.name
                    results.append(info)
                except Exception as e:
                    logger.warning("导入Access表 %s 失败: %s", tname, e)
        except Exception as e:
            logger.warning("Access连接失败，尝试备用方案: %s", e)
            return self._import_access_via_mdb(file_path)
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
        return results, []

    def _import_access_via_mdb(self, file_path: str | Path) -> tuple[list[dict], list[dict]]:
        """Access备用解析（读取文件头信息）。"""
        path = Path(file_path)
        return [{"table_name": "access_metadata", "row_count": 0,
                 "note": "Access数据库需安装pyodbc+Access驱动或使用mdb-tools",
                 "source_file": path.name, "file_size": path.stat().st_size}], []

    def import_file(self, file_path: str | Path, data_type_hint: str = "auto", original_filename: str = "") -> dict:
        """通用文件导入入口，自动识别格式。"""
        path = Path(file_path)
        orig_name = Path(original_filename) if original_filename else path
        suffix = path.suffix.lower() if path.suffix else orig_name.suffix.lower()
        if not suffix.startswith('.'):
            suffix = f".{suffix}"
        orig_stem = orig_name.stem or path.stem
        orig_filename = original_filename or path.name
        result: dict[str, Any] = {
            "filename": orig_filename,
            "file_size": path.stat().st_size,
            "file_type": suffix,
            "tables": [],
            "issues": [],
            "data_category": "unknown",
        }
        try:
            if suffix in (".xlsx", ".xls"):
                tables, issues = self.import_excel(path, table_name=orig_stem, source_file=orig_filename)
                result["tables"] = tables
                result["issues"] = issues
                result["data_category"] = "excel"
            elif suffix in (".csv", ".tsv"):
                info, issues = self.import_csv(path, table_name=orig_stem, source_file=orig_filename)
                result["tables"] = [info]
                result["issues"] = issues
                result["data_category"] = "csv"
            elif suffix == ".json":
                tables, issues = self.import_json(path, table_name=orig_stem, source_file=orig_filename)
                result["tables"] = tables if tables else []
                result["issues"] = issues
                result["data_category"] = "json"
            elif suffix == ".xml":
                info, issues = self.import_xml(path, table_name=orig_stem, source_file=orig_filename)
                result["tables"] = [info]
                result["data_category"] = "xml"
            elif suffix in (".db", ".sqlite", ".sqlite3", ".db3"):
                tables, issues = self.import_sqlite_db(path)
                result["tables"] = tables
                result["issues"] = issues
                result["data_category"] = "database"
            elif suffix == ".sql":
                tables, issues = self.import_sql_dump(path)
                result["tables"] = tables
                result["issues"] = issues
                result["data_category"] = "database_dump"
            elif suffix in (".mdb", ".accdb"):
                tables, issues = self.import_access(path)
                result["tables"] = tables
                result["issues"] = issues
                result["data_category"] = "database"
            elif suffix in (".pdf", ".docx", ".doc", ".pptx", ".ppt", ".txt", ".md", ".rtf", ".html", ".htm"):
                result["data_category"] = "unstructured_document"
                result["tables"] = self._index_document(path)
            elif suffix in (".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".tif", ".gif"):
                result["data_category"] = "unstructured_image"
                result["tables"] = self._index_image(path)
            elif suffix in (".log",):
                result["data_category"] = "unstructured_log"
                info = self._parse_log(path)
                result["tables"] = [info]
            elif suffix in (".eml", ".msg"):
                result["data_category"] = "unstructured_email"
                info = self._parse_email(path)
                result["tables"] = [info]
            elif suffix in (".zip", ".rar", ".7z", ".tar", ".gz"):
                result["data_category"] = "archive"
                result["tables"] = self._extract_archive(path)
            elif suffix in (".bak", ".dump"):
                result["data_category"] = "database_dump"
                try:
                    tables, issues = self.import_sqlite_db(path)
                    result["tables"] = tables
                    result["issues"] = issues
                except Exception:
                    result["tables"] = [{"table_name": "backup_meta", "row_count": 0,
                                         "note": "备份文件需对应数据库引擎还原", "source_file": path.name}]
            else:
                result["data_category"] = "unknown"
                result["tables"] = [{"table_name": "raw_file", "row_count": 1,
                                     "columns": [{"name": "filename", "type": "TEXT"}, {"name": "content", "type": "BLOB"}],
                                     "source_file": path.name}]
        except Exception as e:
            logger.exception("导入文件失败: %s", path.name)
            result["error"] = str(e)
            result["status"] = "failed"
        result["total_rows"] = sum(t.get("row_count", 0) for t in result.get("tables", []))
        result["status"] = "completed" if "error" not in result else "failed"
        ds_id = _str_uuid()
        ds = DataSet(id=ds_id, name=path.stem, source_type=result["data_category"],
                     total_rows=result["total_rows"], metadata=result)
        for t in result.get("tables", []):
            ds.tables[t["table_name"]] = []
            ds.schema[t["table_name"]] = t.get("columns", [])
        self._datasets[ds_id] = ds
        result["dataset_id"] = ds_id
        return result

    def _index_document(self, path: Path) -> list[dict]:
        """索引文档文件元数据。"""
        stat = path.stat()
        text_content = ""
        pages = 0
        doc_type = path.suffix.lower()
        if doc_type == ".pdf":
            try:
                import fitz
                doc = fitz.open(str(path))
                pages = len(doc)
                text_content = "\n".join(p.get_text()[:2000] for p in doc[:min(5, pages)])
                doc.close()
            except Exception:
                pass
        elif doc_type == ".docx":
            try:
                from docx import Document as DocxDoc
                doc = DocxDoc(str(path))
                paras = [p.text for p in doc.paragraphs if p.text.strip()]
                text_content = "\n".join(paras[:100])
                pages = len(paras)
            except Exception:
                pass
        elif doc_type == ".doc":
            try:
                import subprocess
                result = subprocess.run(
                    ["antiword", str(path)], capture_output=True, text=True, timeout=30
                )
                if result.returncode == 0:
                    text_content = result.stdout[:5000]
                    pages = text_content.count("\f") + 1
            except Exception:
                pass
            if not text_content:
                try:
                    text_content = path.read_text(encoding="utf-8", errors="replace")[:5000]
                    pages = text_content.count("\n") + 1
                except Exception:
                    pass
        elif doc_type in (".pptx",):
            try:
                from pptx import Presentation
                prs = Presentation(str(path))
                slides_text = []
                for i, slide in enumerate(prs.slides):
                    texts = []
                    for shape in slide.shapes:
                        if hasattr(shape, "text") and shape.text.strip():
                            texts.append(shape.text.strip())
                    if texts:
                        slides_text.append(f"=== 第{i+1}页 ===\n" + "\n".join(texts[:50]))
                text_content = "\n".join(slides_text[:20])
                pages = len(prs.slides)
            except ImportError:
                text_content = "[PPTX解析需安装python-pptx: pip install python-pptx]"
            except Exception as e:
                text_content = f"[PPTX解析失败: {e}]"
        elif doc_type in (".txt", ".md", ".log", ".csv", ".json", ".xml", ".html", ".htm", ".ini", ".cfg", ".yaml", ".yml"):
            try:
                for enc in ("utf-8", "utf-8-sig", "gbk", "gb2312", "latin-1"):
                    try:
                        text_content = path.read_text(encoding=enc, errors="replace")[:8000]
                        pages = text_content.count("\n") + 1
                        break
                    except Exception:
                        continue
            except Exception:
                pass
        conn = self._get_conn()
        cols = ["filename", "file_type", "file_size", "pages", "content_preview", "created_at"]
        row = [path.name, path.suffix, stat.st_size, pages, text_content[:5000], datetime.utcnow().isoformat()+"Z"]
        info = self._save_table_to_sqlite(conn, f"doc_{path.stem}", cols, [row],
                                           source_file=path.name, data_category="document")
        info["is_unstructured"] = True
        info["doc_pages"] = pages
        return [info]

    def _index_image(self, path: Path) -> list[dict]:
        """索引图片文件元数据。"""
        stat = path.stat()
        width = height = 0
        img_hash = ""
        ocr_text = ""
        try:
            from PIL import Image as PILImage
            img = PILImage.open(str(path))
            width, height = img.size
            import hashlib
            img_hash = hashlib.md5(path.read_bytes(), usedforsecurity=False).hexdigest()[:16]
        except Exception:
            pass
        try:
            import pytesseract
            from PIL import Image as PILImage
            img = PILImage.open(str(path))
            ocr_text = pytesseract.image_to_string(img, lang="chi_sim+eng")[:3000]
        except ImportError:
            ocr_text = ""
        except Exception:
            pass
        conn = self._get_conn()
        cols = ["filename", "file_type", "file_size", "width", "height", "md5_hash", "ocr_text", "created_at"]
        row = [path.name, path.suffix, stat.st_size, width, height, img_hash, ocr_text, datetime.utcnow().isoformat()+"Z"]
        info = self._save_table_to_sqlite(conn, f"img_{path.stem}", cols, [row],
                                           source_file=path.name, data_category="image")
        info["is_unstructured"] = True
        info["image_size"] = f"{width}x{height}"
        info["has_ocr"] = bool(ocr_text.strip())
        return [info]

    def _parse_log(self, path: Path) -> dict:
        """解析日志文件。"""
        import re
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        log_patterns = [
            (re.compile(r'^(\d{4}[-/]\d{2}[-/]\d{2}[\sT]\d{2}:\d{2}:\d{2})'), "timestamp"),
            (re.compile(r'\[(ERROR|WARN|INFO|DEBUG|FATAL|CRITICAL)\]', re.I), "level"),
            (re.compile(r'\b(?:\d{1,3}\.){3}\d{1,3}\b'), "ip"),
        ]
        records = []
        for line in lines[:10000]:
            rec = {"raw_line": line[:500], "line_length": len(line)}
            for pat, key in log_patterns:
                m = pat.search(line)
                if m:
                    rec[key] = m.group(1) if m.lastindex else m.group(0)
            if any(k in rec for k in ("timestamp", "level", "ip")):
                records.append(rec)
        if not records:
            records = [{"line_num": i+1, "raw_line": line[:300]} for i, line in enumerate(lines[:5000])]
        if records:
            cols = list(records[0].keys())
            rows = [[r.get(c) for c in cols] for r in records]
            conn = self._get_conn()
            info = self._save_table_to_sqlite(conn, f"log_{path.stem}", cols, rows)
            info["total_log_lines"] = len(lines)
            info["parsed_lines"] = len(records)
            return info
        return {"table_name": f"log_{path.stem}", "row_count": 0, "source_file": path.name}

    def _parse_email(self, path: Path) -> dict:
        """解析邮件文件(.eml)。"""
        try:
            from email import policy
            from email.parser import BytesParser
            with open(path, "rb") as f:
                msg = BytesParser(policy=policy.default).parse(f)
            cols = ["filename", "subject", "from_addr", "to_addr", "cc", "date", "body_preview", "attachments"]
            body = ""
            if msg.get_body(preferencelist=("plain",)):
                body = msg.get_body(preferencelist=("plain",)).get_content()[:2000]
            elif msg.get_body(preferencelist=("html",)):
                html = msg.get_body(preferencelist=("html",)).get_content()
                body = re.sub(r'<[^>]+>', '', html)[:2000]
            atts = [p.get_filename() for p in msg.iter_attachments() if p.get_filename()]
            row = [path.name, msg.get("subject", ""), msg.get("from", ""),
                   msg.get("to", ""), msg.get("cc", ""), str(msg.get("date", "")),
                   body[:2000], ", ".join(atts)]
            conn = self._get_conn()
            info = self._save_table_to_sqlite(conn, f"email_{path.stem}", cols, [row])
            info["attachment_count"] = len(atts)
            return info
        except Exception as e:
            return {"table_name": f"email_{path.stem}", "row_count": 0, "error": str(e), "source_file": path.name}

    def _extract_archive(self, path: Path) -> list[dict]:
        """解压归档文件并递归导入。"""
        results = []
        extract_dir = self.file_dir / f"extract_{_str_uuid()[:8]}"
        extract_dir.mkdir(parents=True, exist_ok=True)
        extracted_count = 0
        try:
            if path.suffix.lower() == ".zip" or (path.suffix.lower() in (".gz", ".tgz") and ".tar" in path.name):
                with zipfile.ZipFile(str(path), "r") as zf:
                    safe_members = [m for m in zf.namelist() if not m.startswith("/") and ".." not in m]
                    for m in safe_members[:100]:
                        try:
                            zf.extract(m, str(extract_dir))
                            extracted_count += 1
                            ep = extract_dir / m
                            member_basename = Path(m).name
                            if ep.is_file() and ep.suffix.lower() in (self.STRUCTURED_EXTS | self.UNSTRUCTURED_EXTS):
                                sub_result = self.import_file(str(ep), original_filename=member_basename)
                                for t in sub_result.get("tables", []):
                                    t["from_archive"] = path.name
                                    t["archive_member"] = m
                                    results.append(t)
                        except Exception as e:
                            logger.warning("解压文件 %s 失败: %s", m, e)
            elif path.suffix.lower() == ".rar":
                try:
                    import rarfile
                    with rarfile.RarFile(str(path), "r") as rf:
                        for m in rf.namelist()[:100]:
                            try:
                                rf.extract(m, str(extract_dir))
                                extracted_count += 1
                                ep = extract_dir / m
                                member_basename = Path(m).name
                                if ep.is_file() and ep.suffix.lower() in (self.STRUCTURED_EXTS | self.UNSTRUCTURED_EXTS):
                                    sub_result = self.import_file(str(ep), original_filename=member_basename)
                                    for t in sub_result.get("tables", []):
                                        t["from_archive"] = path.name
                                        t["archive_member"] = m
                                        results.append(t)
                            except Exception as e:
                                logger.warning("解压RAR文件 %s 失败: %s", m, e)
                except ImportError:
                    results.append({"table_name": "archive_meta", "row_count": 0,
                                    "note": "RAR格式需要安装 rarfile 库（pip install rarfile）并安装WinRAR/UnRAR",
                                    "source_file": path.name})
            elif path.suffix.lower() == ".7z":
                try:
                    import py7zr
                    with py7zr.SevenZipFile(str(path), "r") as sz:
                        sz.extractall(str(extract_dir))
                        for ep in sorted(extract_dir.rglob("*"))[:100]:
                            if ep.is_file() and ep.suffix.lower() in (self.STRUCTURED_EXTS | self.UNSTRUCTURED_EXTS):
                                extracted_count += 1
                                member_basename = ep.name
                                sub_result = self.import_file(str(ep), original_filename=member_basename)
                                for t in sub_result.get("tables", []):
                                    t["from_archive"] = path.name
                                    results.append(t)
                except ImportError:
                    results.append({"table_name": "archive_meta", "row_count": 0,
                                    "note": "7z格式需要安装 py7zr 库（pip install py7zr）",
                                    "source_file": path.name})
            else:
                results.append({"table_name": "archive_meta", "row_count": 0,
                                "note": f"不支持的归档格式: {path.suffix}（支持.zip/.rar/.7z）",
                                "source_file": path.name})
        except Exception as e:
            results.append({"table_name": "archive_meta", "row_count": 0, "error": str(e), "source_file": path.name})
        meta = {"table_name": f"archive_{path.stem}", "row_count": extracted_count,
                "source_file": path.name, "extracted_count": extracted_count,
                "columns": [{"name": "extracted_count", "type": "INTEGER"}]}
        results.insert(0, meta)
        return results

    def execute_sql(self, sql: str, params: tuple = (), limit: int = 500) -> SQLQueryResult:
        """在本地分析库上执行SQL查询。"""
        import time
        conn = self._get_conn()
        start = time.time()
        affected_rows = 0
        last_insert_id = None
        try:
            sql_stripped = sql.strip()
            is_select = sql_stripped.upper().startswith(("SELECT", "PRAGMA", "WITH", "EXPLAIN"))
            if is_select:
                cur = conn.execute(sql, params)
                columns = [d[0] for d in cur.description] if cur.description else []
                rows = []
                for i, row in enumerate(cur):
                    if i >= limit:
                        break
                    rows.append(dict(row))
                elapsed = (time.time() - start) * 1000
                result = SQLQueryResult(
                    success=True, columns=columns, rows=rows,
                    row_count=len(rows), execution_time_ms=round(elapsed, 1),
                )
                if rows:
                    result.ai_insights = self._analyze_query_result(columns, rows)
                    result.anomalies = self._detect_anomalies(columns, rows)
                self._record_query_history(conn, sql, True, elapsed, 0, "")
                return result
            else:
                cur = conn.execute(sql, params)
                conn.commit()
                affected_rows = cur.rowcount if cur.rowcount != -1 else 0
                last_insert_id = cur.lastrowid
                elapsed = (time.time() - start) * 1000
                self._record_query_history(conn, sql, True, elapsed, affected_rows, "")
                return SQLQueryResult(success=True, columns=[], rows=[],
                                      row_count=0, execution_time_ms=round(elapsed, 1),
                                      affected_rows=affected_rows, last_insert_id=last_insert_id)
        except Exception as e:
            elapsed = (time.time() - start) * 1000
            self._record_query_history(conn, sql, False, elapsed, 0, str(e)[:500])
            return SQLQueryResult(success=False, error=str(e), execution_time_ms=round(elapsed, 1))

    def _record_query_history(self, conn: sqlite3.Connection, sql: str, success: bool,
                              elapsed_ms: float, affected_rows: int, error: str):
        try:
            conn.execute(
                "INSERT INTO _query_history (sql_text, success, execution_time_ms, affected_rows, error_message, executed_at) VALUES (?,?,?,?,?,?)",
                (sql, 1 if success else 0, round(elapsed_ms, 1), affected_rows, error, datetime.utcnow().isoformat() + "Z")
            )
            conn.commit()
        except Exception:
            pass

    def get_query_history(self, limit: int = 100) -> list[dict]:
        conn = self._get_conn()
        cur = conn.execute(
            "SELECT id, sql_text, success, execution_time_ms, affected_rows, error_message, executed_at FROM _query_history ORDER BY id DESC LIMIT ?",
            (limit,)
        )
        return [dict(r) for r in cur.fetchall()]

    def clear_query_history(self):
        conn = self._get_conn()
        conn.execute("DELETE FROM _query_history")
        conn.commit()

    def drop_table(self, table_name: str) -> bool:
        conn = self._get_conn()
        safe_name = table_name if table_name.startswith("t_") else self._sanitize_table_name(table_name)
        system_tables = {"_table_meta", "_query_history", "sqlite_sequence"}
        if safe_name in system_tables:
            return False
        try:
            conn.execute(f'DROP TABLE IF EXISTS "{safe_name}"')  # nosec B608
            conn.execute("DELETE FROM _table_meta WHERE table_name=?", (safe_name,))
            conn.commit()
            return True
        except Exception:
            return False

    def cleanup_tables(self) -> dict:
        conn = self._get_conn()
        cur = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 't_%'")
        dropped = []
        for r in cur.fetchall():
            tname = r[0]
            try:
                cnt = conn.execute(f'SELECT COUNT(*) FROM "{tname}"').fetchone()[0]  # nosec B608 - 表名来自系统表
                if cnt == 0:
                    conn.execute(f'DROP TABLE IF EXISTS "{tname}"')  # nosec B608
                    conn.execute("DELETE FROM _table_meta WHERE table_name=?", (tname,))
                    dropped.append(tname)
            except Exception:
                pass
        conn.commit()
        return {"dropped": dropped, "count": len(dropped)}

    def _analyze_query_result(self, columns: list[str], rows: list[dict]) -> list[str]:
        """AI简单分析查询结果（本地规则）。"""
        insights = []
        if not rows:
            return ["查询结果为空"]
        for col in columns:
            vals = [r.get(col) for r in rows if r.get(col) is not None]
            if not vals:
                continue
            numeric_vals = []
            for v in vals:
                try:
                    numeric_vals.append(float(v))
                except (ValueError, TypeError):
                    pass
            if numeric_vals and len(numeric_vals) >= 3:
                total = sum(numeric_vals)
                avg = total / len(numeric_vals)
                mn, mx = min(numeric_vals), max(numeric_vals)
                insights.append(f"【{col}】共{len(numeric_vals)}条数值，合计{total:,.2f}，平均{avg:,.2f}，最小{mn:,.2f}，最大{mx:,.2f}")
                if mx > 0 and mn < 0:
                    insights.append(f"⚠ 【{col}】同时存在正负值，可能存在冲销/调整记录")
                if mx > avg * 10 and len(numeric_vals) > 5:
                    insights.append(f"⚠ 【{col}】最大值{mx:,.2f}远超平均值{avg:,.2f}（>10倍），存在异常大额记录")
            if len(vals) == len(rows):
                unique = len({str(v) for v in vals})
                if unique == 1:
                    insights.append(f"【{col}】所有记录值相同（{vals[0]}），可能为常量字段")
        return insights[:8]

    def _detect_anomalies(self, columns: list[str], rows: list[dict]) -> list[dict]:
        """检测数据异常。"""
        anomalies = []
        for col in columns:
            vals = [r.get(col) for r in rows if r.get(col) is not None]
            numeric_vals = []
            for v in vals:
                try:
                    numeric_vals.append(float(v))
                except (ValueError, TypeError):
                    pass
            if len(numeric_vals) >= 5:
                avg = sum(numeric_vals) / len(numeric_vals)
                variance = sum((x - avg) ** 2 for x in numeric_vals) / len(numeric_vals)
                std = variance ** 0.5 if variance > 0 else 0
                if std > 0:
                    for ri, r in enumerate(rows):
                        v = r.get(col)
                        try:
                            fv = float(v)
                            if abs(fv - avg) > 3 * std:
                                anomalies.append({
                                    "type": "statistical_outlier",
                                    "column": col,
                                    "row_index": ri,
                                    "value": v,
                                    "mean": round(avg, 2),
                                    "std": round(std, 2),
                                    "description": f"3σ异常：值{fv:,.2f}偏离均值{avg:,.2f}超过3个标准差",
                                })
                        except (ValueError, TypeError):
                            pass
        return anomalies[:20]

    def _select_target_table(self, question: str, tables: list[dict]) -> str:
        table_names = [t["name"] for t in tables]
        table_row_counts = {t["name"]: t["row_count"] for t in tables}
        question_lower = question.lower()
        target_table = ""
        KEYWORD_TABLE_MAP = {
            "凭证": ["凭证", "voucher", "记账"],
            "科目": ["科目", "账户", "account"],
            "金额": ["凭证", "voucher", "明细", "交易", "流水", "记录"],
            "借方": ["凭证", "voucher", "明细"],
            "贷方": ["凭证", "voucher", "明细"],
            "部门": ["凭证", "voucher", "部门", "工资", "费用"],
            "合同": ["合同", "contract"],
            "发票": ["发票", "invoice", "票据"],
            "工资": ["工资", "薪酬", "payroll", "salary"],
            "客户": ["客户", "应收", "customer"],
            "供应商": ["供应商", "应付", "supplier"],
            "库存": ["库存", "存货", "inventory", "stock"],
            "销售": ["销售", "订单", "sales", "order"],
            "采购": ["采购", "purchase"],
            "费用": ["费用", "报销", "expense"],
            "银行": ["银行", "流水", "bank"],
            "现金": ["现金", "cash"],
        }
        best_score = 0
        for kw, table_kws in KEYWORD_TABLE_MAP.items():
            if kw in question:
                for tname in table_names:
                    orig = next((t.get("original_name", tname) for t in tables if t["name"] == tname), tname)
                    for tkw in table_kws:
                        if tkw.lower() in tname.lower() or tkw in orig:
                            score = 100 + table_row_counts.get(tname, 0) / 100
                            if score > best_score:
                                best_score = score
                                target_table = tname
        if not target_table:
            for t in table_names:
                orig = next((tt.get("original_name", t) for tt in tables if tt["name"] == t), t)
                t_lower = t.lower().replace("t_", "")
                orig_lower = orig.lower()
                q_clean = question_lower.replace(" ", "").replace("的", "")
                if any(tk in q_clean for tk in [t_lower, t_lower.replace("_", ""), orig_lower, orig_lower.replace("_", "")]):
                    target_table = t
                    break
        if not target_table:
            non_meta_tables = [t for t in table_names if not t.lower().endswith("_meta") and not t.lower().endswith("_index")]
            if non_meta_tables:
                non_meta_tables.sort(key=lambda x: -table_row_counts.get(x, 0))
                target_table = non_meta_tables[0]
            elif table_names:
                target_table = table_names[0]
        return target_table

    def _parse_limit(self, question: str) -> int:
        limit = 100
        m = re.search(r'前\s*(\d+)\s*(条|个|行)', question)
        if m:
            limit = int(m.group(1))
        return limit

    def _pick_col(self, preferred_kws: list[str], all_num_cols: list[str]) -> str:
        for pk in preferred_kws:
            for c in all_num_cols:
                if pk.lower() in c.lower():
                    return c
        return all_num_cols[0] if all_num_cols else ""

    def _col_keyword_score(self, question: str, col: str) -> int:
        EXCLUDE_TEXT = ["编码", "编号", "号", "code", "id", "no", "日期", "date", "time", "凭证号"]
        score = 0
        for kw in EXCLUDE_TEXT:
            if kw.lower() in col.lower():
                return -10
        for n in range(4, 1, -1):
            for i in range(len(question) - n + 1):
                sub = question[i:i+n]
                if sub in col and len(sub) >= 2 and not re.match(r'^[a-z]+$', sub):
                    score += n * 10
        for kw in ["部门", "科目", "类型", "类别", "名称", "name", "dept", "type", "category", "status"]:
            if kw.lower() in col.lower():
                score += 5
        return score

    def _text_score(self, question: str, target_table: str, c: str) -> int:
        if self._is_numeric_col(target_table, c):
            return -999
        return self._col_keyword_score(question, c)

    def _pick_num_col_from_question(self, q: str, ncols: list[str]) -> str:
        for c in ncols:
            cl = c.lower()
            for kw in ["金额", "借方", "贷方", "余额", "amount", "total", "sum", "费用", "收入", "支出", "成本"]:
                if kw.lower() in cl and kw in q:
                    return c
        return ncols[0] if ncols else ""

    def _build_select_all_sql(self, target_table: str, limit: int) -> tuple[str, str]:
        safe_table = self._sanitize_identifier(target_table)
        sql = f'SELECT * FROM "{safe_table}" LIMIT {limit}'  # nosec B608 - 表名/列名来自内部可信源
        explanation = f"查询表 {target_table} 的全部数据（最多{limit}行）"
        return sql, explanation

    def _build_groupby_sql(self, question: str, target_table: str, limit: int) -> tuple[str, str]:
        cols = self._get_columns(target_table)
        text_cols = sorted(
            [c for c in cols if not self._is_numeric_col(target_table, c)],
            key=lambda c: self._text_score(question, target_table, c),
            reverse=True,
        )
        num_cols = self._get_numeric_columns(target_table)
        sql = ""
        explanation = ""
        safe_table = self._sanitize_identifier(target_table)
        if text_cols and num_cols:
            gc = self._sanitize_identifier(text_cols[0])
            nc = self._pick_num_col_from_question(question, num_cols)
            if nc:
                nc_safe = self._sanitize_identifier(nc)
                sql = f'SELECT "{gc}", COUNT(*) AS 记录数, SUM("{nc_safe}") AS {nc_safe}合计 FROM "{safe_table}" GROUP BY "{gc}" ORDER BY "{nc_safe}合计" DESC LIMIT {limit}'  # nosec B608
                explanation = f"按 {gc} 分组统计记录数和 {nc} 合计"
            else:
                sql = f'SELECT "{gc}", COUNT(*) AS 记录数 FROM "{safe_table}" GROUP BY "{gc}" ORDER BY 记录数 DESC LIMIT {limit}'  # nosec B608
                explanation = f"按 {gc} 分组统计频次"
        elif text_cols:
            gc = self._sanitize_identifier(text_cols[0])
            sql = f'SELECT "{gc}", COUNT(*) AS 记录数 FROM "{safe_table}" GROUP BY "{gc}" ORDER BY 记录数 DESC LIMIT {limit}'  # nosec B608
            explanation = f"按 {gc} 分组统计频次"
        return sql, explanation

    def _build_count_sql(self, target_table: str) -> tuple[str, str]:
        safe_table = self._sanitize_identifier(target_table)
        sql = f'SELECT COUNT(*) AS 记录数 FROM "{safe_table}"'  # nosec B608
        explanation = f"统计表 {target_table} 的记录总数"
        return sql, explanation

    def _build_sum_sql(self, question: str, target_table: str) -> tuple[str, str]:
        numeric_cols = self._get_numeric_columns(target_table)
        col = self._pick_col([q for q in ["借方", "贷方", "金额", "amount", "total", "price", "费用"] if q in question], numeric_cols)
        safe_table = self._sanitize_identifier(target_table)
        if col:
            col_safe = self._sanitize_identifier(col)
            sql = f'SELECT SUM("{col_safe}") AS 合计 FROM "{safe_table}"'  # nosec B608
            explanation = f"对表 {target_table} 的 {col} 列求和"
        else:
            sql = f'SELECT COUNT(*) AS 记录数 FROM "{safe_table}"'  # nosec B608
            explanation = f"（无数值列）统计表 {target_table} 的记录数"
        return sql, explanation

    def _build_avg_sql(self, question: str, target_table: str) -> tuple[str, str]:
        numeric_cols = self._get_numeric_columns(target_table)
        col = self._pick_col([q for q in ["借方", "贷方", "金额", "amount", "price", "费用"] if q in question], numeric_cols)
        sql = ""
        explanation = ""
        safe_table = self._sanitize_identifier(target_table)
        if col:
            col_safe = self._sanitize_identifier(col)
            sql = f'SELECT AVG("{col_safe}") AS 平均值 FROM "{safe_table}"'  # nosec B608
            explanation = f"计算表 {target_table} 的 {col} 列平均值"
        return sql, explanation

    def _build_max_sql(self, question: str, target_table: str) -> tuple[str, str]:
        numeric_cols = self._get_numeric_columns(target_table)
        col = self._pick_col([q for q in ["借方", "贷方", "金额", "amount", "price"] if q in question], numeric_cols)
        sql = ""
        explanation = ""
        safe_table = self._sanitize_identifier(target_table)
        if col:
            col_safe = self._sanitize_identifier(col)
            sql = f'SELECT MAX("{col_safe}") AS 最大值 FROM "{safe_table}"'  # nosec B608
            explanation = f"查询表 {target_table} 的 {col} 列最大值"
        return sql, explanation

    def _build_min_sql(self, question: str, target_table: str) -> tuple[str, str]:
        numeric_cols = self._get_numeric_columns(target_table)
        col = self._pick_col([q for q in ["借方", "贷方", "金额", "amount", "price"] if q in question], numeric_cols)
        sql = ""
        explanation = ""
        safe_table = self._sanitize_identifier(target_table)
        if col:
            col_safe = self._sanitize_identifier(col)
            sql = f'SELECT MIN("{col_safe}") AS 最小值 FROM "{safe_table}"'  # nosec B608
            explanation = f"查询表 {target_table} 的 {col} 列最小值"
        return sql, explanation

    def _build_top_sql(self, target_table: str, limit: int) -> tuple[str, str]:
        numeric_cols = self._get_numeric_columns(target_table)
        cols = self._get_columns(target_table)
        sql = ""
        explanation = ""
        safe_table = self._sanitize_identifier(target_table)
        if numeric_cols:
            order_col = self._sanitize_identifier(numeric_cols[0])
            name_col = next((c for c in cols if not self._is_numeric_col(target_table, c) and c.lower() not in ("_row_id",)), cols[0] if cols else "")
            if name_col:
                name_safe = self._sanitize_identifier(name_col)
                sql = f'SELECT "{name_safe}", "{order_col}" FROM "{safe_table}" ORDER BY "{order_col}" DESC LIMIT {limit}'  # nosec B608
                explanation = f"按 {order_col} 降序查询前{limit}条记录"
            else:
                sql = f'SELECT * FROM "{safe_table}" ORDER BY "{order_col}" DESC LIMIT {limit}'  # nosec B608
                explanation = f"按 {order_col} 降序查询前{limit}条记录"
        return sql, explanation

    def nl_to_sql(self, question: str, tables_hint: list[dict] | None = None) -> dict:
        """自然语言转SQL（基于规则的模板+LLM增强）。"""
        tables = self.list_tables()
        target_table = self._select_target_table(question, tables)
        if not target_table:
            return {"sql": "", "explanation": "当前无数据表，请先导入数据", "confidence": 0}
        limit = self._parse_limit(question)
        has_groupby = any(kw in question for kw in ["分组", "group", "分类", "各"]) or \
                     (("按" in question) and any(kw in question for kw in ["统计", "合计", "汇总", "求和"]))
        sql = ""
        if any(kw in question for kw in ["全部", "所有", "列出", "查询", "查看", "显示"]) and not has_groupby:
            sql, explanation = self._build_select_all_sql(target_table, limit)
        elif has_groupby:
            sql, explanation = self._build_groupby_sql(question, target_table, limit)
        elif any(kw in question for kw in ["统计", "总数", "多少", "记录数", "count"]):
            sql, explanation = self._build_count_sql(target_table)
        elif any(kw in question for kw in ["求和", "合计", "总额", "sum", "总共"]):
            sql, explanation = self._build_sum_sql(question, target_table)
        elif any(kw in question for kw in ["平均", "均值", "avg"]):
            s, e = self._build_avg_sql(question, target_table)
            if s:
                sql, explanation = s, e
        elif any(kw in question for kw in ["最大", "最高", "max"]):
            s, e = self._build_max_sql(question, target_table)
            if s:
                sql, explanation = s, e
        elif any(kw in question for kw in ["最小", "最低", "min"]):
            s, e = self._build_min_sql(question, target_table)
            if s:
                sql, explanation = s, e
        elif any(kw in question for kw in ["前", "top", "排名"]):
            s, e = self._build_top_sql(target_table, limit)
            if s:
                sql, explanation = s, e
        else:
            sql, explanation = self._build_select_all_sql(target_table, limit)
            explanation = f"查询表 {target_table} 的数据（默认前{limit}条）。建议使用：统计、求和、平均、分组、排名等关键词。"
        return {"sql": sql, "explanation": explanation, "target_table": target_table, "confidence": 0.7}

    def _get_columns(self, table_name: str) -> list[str]:
        conn = self._get_conn()
        try:
            safe_table = self._sanitize_identifier(table_name)
            cur = conn.execute(f'PRAGMA table_info("{safe_table}")')  # nosec B608
            return [r[1] for r in cur.fetchall() if r[1] != "_row_id"]
        except Exception:
            return []

    def _get_numeric_columns(self, table_name: str) -> list[str]:
        conn = self._get_conn()
        try:
            safe_table = self._sanitize_identifier(table_name)
            cur = conn.execute(f'PRAGMA table_info("{safe_table}")')  # nosec B608
            all_num_cols = [r[1] for r in cur.fetchall() if r[2] in ("INTEGER", "REAL", "FLOAT", "NUMERIC") and r[1] != "_row_id"]
        except Exception:
            return []
        AMOUNT_KW = ["金额", "借方", "贷方", "余额", "合计", "amount", "price", "total", "sum", "费用", "收入", "支出", "成本", "quantity", "qty", "数量", "价", "费", "款"]
        EXCLUDE_KW = ["编码", "编号", "号", "code", "id", "no", "num", "凭证", "科目编码", "单号", "票号", "序号", "行号", "年", "月", "日"]
        scored = []
        for col in all_num_cols:
            score = 0
            cl = col.lower()
            for kw in AMOUNT_KW:
                if kw.lower() in cl:
                    score += 15
            for kw in EXCLUDE_KW:
                if kw.lower() in cl:
                    score -= 30
            if col.endswith("号") or col.endswith("编号") or col.endswith("编码") or col.endswith("ID") or col.endswith("id"):
                score -= 50
            scored.append((score, col))
        scored.sort(key=lambda x: -x[0])
        good_cols = [c for s, c in scored if s > 0]
        return good_cols if good_cols else [c for s, c in scored if s > -20] or all_num_cols

    def _is_numeric_col(self, table: str, col: str) -> bool:
        conn = self._get_conn()
        try:
            safe_table = self._sanitize_identifier(table)
            cur = conn.execute(f'PRAGMA table_info("{safe_table}")')  # nosec B608
            for r in cur.fetchall():
                if r[1] == col:
                    return r[2] in ("INTEGER", "REAL", "FLOAT", "NUMERIC")
        except Exception:
            pass
        return False

    def list_tables(self) -> list[dict]:
        """列出所有已导入的表。"""
        conn = self._get_conn()
        system_tables = {"sqlite_sequence", "_table_meta", "_query_history"}
        cur = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")
        tables = []
        for r in cur.fetchall():
            tname = r[0]
            if tname in system_tables:
                continue
            try:
                cnt_cur = conn.execute(f'SELECT COUNT(*) FROM "{tname}"')  # nosec B608 - 表名来自系统表
                count = cnt_cur.fetchone()[0]
                col_cur = conn.execute(f'PRAGMA table_info("{tname}")')  # nosec B608
                cols = [{"name": cr[1], "type": cr[2]} for cr in col_cur.fetchall() if cr[1] != "_row_id"]
                meta = self._get_table_meta(conn, tname)
                tables.append({
                    "name": tname,
                    "original_name": meta.get("original_name", tname.replace("t_", "", 1)),
                    "row_count": count,
                    "columns": cols,
                    "source_file": meta.get("source_file", ""),
                    "imported_at": meta.get("imported_at", ""),
                    "data_category": meta.get("data_category", ""),
                })
            except Exception:
                pass
        return tables

    def get_table_preview(self, table_name: str, limit: int = 20) -> dict:
        """获取表预览数据。"""
        conn = self._get_conn()
        try:
            safe_table = self._sanitize_identifier(table_name)
            cur = conn.execute(f'PRAGMA table_info("{safe_table}")')  # nosec B608
            cols = [r[1] for r in cur.fetchall()]
            cur = conn.execute(f'SELECT * FROM "{safe_table}" LIMIT {limit}')  # nosec B608
            rows = [dict(r) for r in cur.fetchall()]
            cur = conn.execute(f'SELECT COUNT(*) FROM "{safe_table}"')  # nosec B608
            total = cur.fetchone()[0]
            meta = self._get_table_meta(conn, safe_table)
            return {"table_name": table_name, "original_name": meta.get("original_name", ""),
                    "columns": cols, "rows": rows, "total_rows": total}
        except Exception as e:
            return {"table_name": table_name, "error": str(e), "columns": [], "rows": [], "total_rows": 0}

    def get_table_profile_fast(self, table_name: str) -> dict:
        """使用SQL聚合快速获取数据画像（不加载全量数据）。"""
        conn = self._get_conn()
        try:
            safe_table = self._sanitize_identifier(table_name)
            cur = conn.execute(f'PRAGMA table_info("{safe_table}")')  # nosec B608
            col_info = [{"name": r[1], "type": r[2]} for r in cur.fetchall() if r[1] != "_row_id"]
            total_cur = conn.execute(f'SELECT COUNT(*) FROM "{safe_table}"')  # nosec B608
            total_rows = total_cur.fetchone()[0]
            columns_profile = []
            for ci in col_info:
                col = self._sanitize_identifier(ci["name"])
                ctype = ci["type"]
                quoted = f'"{col}"'
                profile: dict[str, Any] = {"name": col, "type": ctype}
                try:
                    null_cur = conn.execute(f'SELECT COUNT(*) FROM "{safe_table}" WHERE {quoted} IS NULL')  # nosec B608
                    profile["null_count"] = null_cur.fetchone()[0]
                    profile["null_rate"] = round(profile["null_count"] / total_rows, 4) if total_rows else 0
                    if ctype in ("INTEGER", "REAL", "FLOAT", "NUMERIC"):
                        stat_cur = conn.execute(
                            f'SELECT COUNT(DISTINCT {quoted}), MIN({quoted}), MAX({quoted}), AVG({quoted}), SUM({quoted}) FROM "{safe_table}"'  # nosec B608
                        )
                        dist, mn, mx, avg, sm = stat_cur.fetchone()
                        profile["distinct_count"] = dist
                        profile["min"] = mn
                        profile["max"] = mx
                        profile["avg"] = round(float(avg), 4) if avg is not None else None
                        profile["sum"] = float(sm) if sm is not None else None
                    else:
                        dist_cur = conn.execute(f'SELECT COUNT(DISTINCT {quoted}) FROM "{safe_table}"')  # nosec B608
                        profile["distinct_count"] = dist_cur.fetchone()[0]
                        if total_rows > 0 and total_rows <= 50000:
                            top_cur = conn.execute(
                                f'SELECT {quoted} as val, COUNT(*) as cnt FROM "{safe_table}" WHERE {quoted} IS NOT NULL GROUP BY {quoted} ORDER BY cnt DESC LIMIT 10'  # nosec B608
                            )
                            profile["top_values"] = [{"value": r[0], "count": r[1]} for r in top_cur.fetchall()]
                except Exception:
                    pass
                columns_profile.append(profile)
            meta = self._get_table_meta(conn, safe_table)
            return {
                "table_name": table_name,
                "original_name": meta.get("original_name", ""),
                "total_rows": total_rows,
                "column_count": len(col_info),
                "columns": columns_profile,
                "source_file": meta.get("source_file", ""),
            }
        except Exception as e:
            return {"table_name": table_name, "error": str(e), "total_rows": 0, "columns": []}

    def detect_duplicates(self, table_name: str, columns: list[str] | None = None, limit: int = 100) -> dict:
        """检测重复记录。"""
        conn = self._get_conn()
        try:
            safe_table = self._sanitize_identifier(table_name)
            if not columns:
                cur = conn.execute(f'PRAGMA table_info("{safe_table}")')  # nosec B608
                columns = [r[1] for r in cur.fetchall() if r[1] != "_row_id"]
            safe_cols = [self._sanitize_identifier(c) for c in columns]
            quoted_cols = ", ".join(f'"{c}"' for c in safe_cols)
            dup_cur = conn.execute(
                f'SELECT {quoted_cols}, COUNT(*) as _cnt FROM "{safe_table}" GROUP BY {quoted_cols} HAVING _cnt > 1 ORDER BY _cnt DESC LIMIT {limit}'  # nosec B608
            )
            dups = [dict(r) for r in dup_cur.fetchall()]
            dup_groups = len(dups)
            dup_records = sum(d["_cnt"] - 1 for d in dups)
            return {"table_name": table_name, "duplicate_groups": dup_groups,
                    "duplicate_records": dup_records, "columns": columns,
                    "samples": dups[:20]}
        except Exception as e:
            return {"table_name": table_name, "error": str(e), "duplicate_groups": 0, "duplicate_records": 0}

    def get_query_suggestions(self, table_name: str) -> list[dict]:
        """根据表结构生成常用查询建议。"""
        conn = self._get_conn()
        suggestions = []
        try:
            safe_table = self._sanitize_identifier(table_name)
            cur = conn.execute(f'PRAGMA table_info("{safe_table}")')  # nosec B608
            cols_info = [(r[1], r[2]) for r in cur.fetchall() if r[1] != "_row_id"]
            num_cols = self._get_numeric_columns(table_name)
            text_cols = [c for c, t in cols_info if t in ("TEXT", "DATE", "DATETIME", "") and not self._is_numeric_col(table_name, c)]
            suggestions.append({"label": "查看全部数据", "sql": f'SELECT * FROM "{safe_table}" LIMIT 100', "type": "select"})  # nosec B608
            suggestions.append({"label": "记录总数", "sql": f'SELECT COUNT(*) as total FROM "{safe_table}"', "type": "aggregate"})  # nosec B608
            for nc in num_cols[:3]:
                nc_safe = self._sanitize_identifier(nc)
                suggestions.append({
                    "label": f"统计【{nc}】",
                    "sql": f'SELECT COUNT(*) as cnt, SUM("{nc_safe}") as total, AVG("{nc_safe}") as avg, MIN("{nc_safe}") as min, MAX("{nc_safe}") as max FROM "{safe_table}"',  # nosec B608
                    "type": "aggregate"
                })
            for tc in text_cols[:2]:
                tc_safe = self._sanitize_identifier(tc)
                suggestions.append({
                    "label": f"【{tc}】分组TOP",
                    "sql": f'SELECT "{tc_safe}", COUNT(*) as cnt FROM "{safe_table}" WHERE "{tc_safe}" IS NOT NULL GROUP BY "{tc_safe}" ORDER BY cnt DESC LIMIT 20',  # nosec B608
                    "type": "group"
                })
            for tc in text_cols[:1]:
                for nc in num_cols[:1]:
                    tc_safe = self._sanitize_identifier(tc)
                    nc_safe = self._sanitize_identifier(nc)
                    suggestions.append({
                        "label": f"按【{tc}】汇总【{nc}】",
                        "sql": f'SELECT "{tc_safe}", COUNT(*) as cnt, SUM("{nc_safe}") as total FROM "{safe_table}" WHERE "{tc_safe}" IS NOT NULL GROUP BY "{tc_safe}" ORDER BY total DESC LIMIT 20',  # nosec B608
                        "type": "group"
                    })
            safe_cols_info = [(self._sanitize_identifier(c), t) for c, t in cols_info[:5]]
            suggestions.append({"label": "查找空值", "sql": f'SELECT * FROM "{safe_table}" WHERE ' + " OR ".join(f'"{c}" IS NULL' for c, _ in safe_cols_info) + " LIMIT 50", "type": "quality"})  # nosec B608
        except Exception:
            pass
        return suggestions

    def detect_industry(self, tables_data: dict[str, list[dict]] | None = None) -> dict:
        """自动检测行业类型。"""
        scores = dict.fromkeys(self.INDUSTRY_TEMPLATES, 0)
        all_text = ""
        tables = tables_data or {}
        for tname, rows in tables.items():
            all_text += tname + " "
            for r in (rows or [])[:20]:
                for v in r.values() if isinstance(r, dict) else []:
                    if v:
                        all_text += str(v)[:100] + " "
        if not all_text:
            for t in self.list_tables():
                all_text += t["name"] + " "
                preview = self.get_table_preview(t["name"], limit=5)
                for r in preview.get("rows", []):
                    for v in r.values():
                        if v:
                            all_text += str(v)[:50] + " "
        for industry_id, tpl in self.INDUSTRY_TEMPLATES.items():
            for kw in tpl["keywords"]:
                if kw in all_text:
                    scores[industry_id] += 1
        best = max(scores, key=scores.get) if any(scores.values()) else "enterprise"
        if scores[best] == 0:
            best = "enterprise"
        return {
            "detected_industry": best,
            "industry_name": self.INDUSTRY_TEMPLATES[best]["name"],
            # `confidence` 是 `命中关键词数 / 5` 封顶 1.0 —— 一个用于排序的刻度，不是概率，
            # 也没有任何精度实测支撑它。前端必须显示 `scores` 里那个真实命中数（历史上它把这里
            # 乘 100 显示成"置信度 %"，等于把数关键词说成把握）。
            "confidence": min(scores[best] / 5, 1.0),
            "scores": {self.INDUSTRY_TEMPLATES[k]["name"]: v for k, v in scores.items()},
            "risk_keywords": self.INDUSTRY_TEMPLATES[best]["risk_keywords"],
            "required_tables": self.INDUSTRY_TEMPLATES[best]["required_tables"],
        }

    def export_data(self, table_name: str, fmt: str = "csv", limit: int = 100000) -> tuple[bytes, str, str]:
        """导出数据为指定格式。"""
        preview = self.get_table_preview(table_name, limit=limit)
        rows = preview.get("rows", [])
        columns = [c for c in preview.get("columns", []) if c != "_row_id"]
        if fmt == "csv":
            buf = io.StringIO()
            writer = csv.DictWriter(buf, fieldnames=columns, extrasaction="ignore")
            writer.writeheader()
            for r in rows:
                writer.writerow({k: r.get(k, "") for k in columns})
            return buf.getvalue().encode("utf-8-sig"), "text/csv", f"{table_name}.csv"
        elif fmt == "json":
            data = [{k: r.get(k) for k in columns} for r in rows]
            return json.dumps(data, ensure_ascii=False, indent=2, default=str).encode("utf-8"), "application/json", f"{table_name}.json"
        elif fmt == "sql":
            safe_table = self._sanitize_identifier(table_name)
            safe_cols = [self._sanitize_identifier(c) for c in columns]
            lines = [f"-- Export of table {table_name}", f"-- Total rows: {len(rows)}", ""]
            for r in rows:
                vals = []
                for c in safe_cols:
                    v = r.get(c)
                    if v is None:
                        vals.append("NULL")
                    elif isinstance(v, (int, float)):
                        vals.append(str(v))
                    else:
                        vals.append("'" + str(v).replace("'", "''") + "'")
                lines.append(f'INSERT INTO "{safe_table}" ({", ".join(f"{chr(34)}{c}{chr(34)}" for c in safe_cols)}) VALUES ({", ".join(vals)});')  # nosec B608 - 导出SQL，标识符已清理
            return "\n".join(lines).encode("utf-8"), "text/plain", f"{table_name}.sql"
        elif fmt == "xlsx":
            from openpyxl import Workbook
            wb = Workbook()
            ws = wb.active
            ws.title = table_name[:31]
            ws.append(columns)
            for r in rows:
                ws.append([r.get(c) for c in columns])
            buf = io.BytesIO()
            wb.save(buf)
            return buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", f"{table_name}.xlsx"
        else:
            raise ValueError(f"不支持的导出格式: {fmt}")

    def get_data_profile(self, table_name: str = "") -> dict:
        """生成数据画像（数据质量报告）。"""
        tables = [table_name] if table_name else [t["name"] for t in self.list_tables()]
        profile = {"tables": {}, "summary": {"total_tables": 0, "total_rows": 0, "total_issues": 0,
                                             "issues_by_severity": {"warning": 0, "info": 0}}}
        for tname in tables:
            info = self.get_table_preview(tname, limit=5000)
            rows = info.get("rows", [])
            cols = [c for c in info.get("columns", []) if c != "_row_id"]
            col_stats = {}
            issues = []
            for col in cols:
                vals = [r.get(col) for r in rows if r.get(col) is not None]
                null_count = sum(1 for r in rows if r.get(col) is None)
                unique_count = len({str(v) for v in vals})
                stat = {"total": len(rows), "non_null": len(vals), "null_count": null_count,
                        "null_rate": round(null_count / max(len(rows), 1), 3),
                        "unique_count": unique_count,
                        "unique_rate": round(unique_count / max(len(vals), 1), 3)}
                numeric_vals = []
                for v in vals:
                    try:
                        numeric_vals.append(float(v))
                    except (ValueError, TypeError):
                        pass
                if numeric_vals:
                    stat["min"] = min(numeric_vals)
                    stat["max"] = max(numeric_vals)
                    stat["avg"] = round(sum(numeric_vals) / len(numeric_vals), 2)
                    stat["sum"] = sum(numeric_vals)
                col_stats[col] = stat
                issues.extend(self._detect_column_quality_issues(col, vals, stat))
            table_profile = {
                "name": tname, "total_rows": info.get("total_rows", 0), "columns": col_stats,
                "column_count": len(cols), "issues": issues,
            }
            profile["tables"][tname] = table_profile
            profile["summary"]["total_tables"] += 1
            profile["summary"]["total_rows"] += info.get("total_rows", 0)
            profile["summary"]["total_issues"] += len(issues)
            for iss in issues:
                sev = iss.get("severity", "info")
                profile["summary"]["issues_by_severity"][sev] = profile["summary"]["issues_by_severity"].get(sev, 0) + 1
        if not table_name:
            profile["join_recommendations"] = self.get_join_recommendations()
        return profile


    def _detect_column_quality_issues(self, col: str, vals: list, stat: dict) -> list[dict]:
        issues = []
        if stat["null_rate"] > 0.5:
            issues.append({"column": col, "type": "high_null_rate", "severity": "warning",
                           "description": f"列{col}空值率{stat['null_rate']:.0%}，数据可能不完整"})
        elif stat["null_rate"] > 0.2:
            issues.append({"column": col, "type": "medium_null_rate", "severity": "info",
                           "description": f"列{col}空值率{stat['null_rate']:.0%}"})
        if stat["unique_rate"] == 1.0 and len(vals) == stat["unique_count"] and stat["unique_count"] == stat["total"] and col.lower() not in ("id", "_row_id"):
            if stat["total"] > 10:
                issues.append({"column": col, "type": "all_unique", "severity": "info",
                               "description": f"列{col}所有值唯一，可能为标识列"})
        if stat["unique_rate"] < 0.01 and stat["total"] > 100:
            issues.append({"column": col, "type": "low_cardinality", "severity": "info",
                           "description": f"列{col}基数极低（仅{stat['unique_count']}个不同值），可能为枚举/状态列"})
        numeric_vals = []
        for v in vals:
            try:
                numeric_vals.append(float(v))
            except (ValueError, TypeError):
                pass
        if numeric_vals and len(numeric_vals) >= 5:
            try:
                import statistics
                avg = statistics.mean(numeric_vals)
                std = statistics.stdev(numeric_vals) if len(numeric_vals) > 1 else 0
                mn, mx = min(numeric_vals), max(numeric_vals)
                if any(kw in col for kw in ["金额", "借方", "贷方", "余额", "收入", "支出", "费用", "数量", "价格"]) and mn < 0 and mx > 0:
                    issues.append({"column": col, "type": "mixed_signs", "severity": "info",
                                   "description": f"列{col}同时存在正负值（冲销/调整），最小值{mn:,.2f}，最大值{mx:,.2f}"})
                if std > 0 and mx > 0:
                    z_scores = [abs(v - avg) / std for v in numeric_vals]
                    outliers = sum(1 for z in z_scores if z > 3)
                    if outliers > 0:
                        issues.append({"column": col, "type": "statistical_outliers", "severity": "warning",
                                       "description": f"列{col}存在{outliers}个3σ统计异常值（均值{avg:,.2f}，标准差{std:,.2f}）"})
            except Exception:
                pass
        return issues

    def get_join_recommendations(self) -> list[dict]:
        tables = self.list_tables()
        tnames = [t["name"] for t in tables]
        table_cols = {}
        for t in tables:
            table_cols[t["name"]] = [c["name"] for c in t["columns"]]
        recommendations = []
        JOIN_KEY_KW = ["id", "编号", "编码", "号", "code", "no", "凭证", "科目", "客户", "供应商", "部门", "合同", "发票"]
        for i, t1 in enumerate(tnames):
            for t2 in tnames[i+1:]:
                cols1 = set(table_cols[t1])
                cols2 = set(table_cols[t2])
                common = cols1 & cols2
                join_keys = []
                for c in common:
                    cl = c.lower()
                    if any(kw.lower() in cl for kw in JOIN_KEY_KW) or c.endswith("ID") or c.endswith("Id") or c.endswith("id") or c.endswith("号") or c.endswith("编号"):
                        join_keys.append(c)
                if join_keys:
                    orig1 = next((t["original_name"] for t in tables if t["name"] == t1), t1)
                    orig2 = next((t["original_name"] for t in tables if t["name"] == t2), t2)
                    t1_safe = self._sanitize_identifier(t1)
                    t2_safe = self._sanitize_identifier(t2)
                    k_safe = self._sanitize_identifier(join_keys[0])
                    recommendations.append({
                        "table1": t1, "table2": t2,
                        "original1": orig1, "original2": orig2,
                        "join_keys": join_keys,
                        # 只用于排序的刻度（共同键个数 × 0.3 封顶 0.9），不是概率：没有任何精度实测。
                        # 展示层读的是 `join_keys` 的个数（见 DataCollection.tsx 的"共同键 N"）。
                        "confidence": min(len(join_keys) * 0.3, 0.9),
                        "suggested_sql": f'SELECT * FROM "{t1_safe}" t1 JOIN "{t2_safe}" t2 ON ' + f't1."{k_safe}" = t2."{k_safe}"'  # nosec B608 - 推荐SQL，标识符已清理
                    })
        recommendations.sort(key=lambda x: -x["confidence"])
        return recommendations[:20]


_collector: UniversalDataCollector | None = None


def get_data_collector() -> UniversalDataCollector:
    global _collector
    if _collector is None:
        _collector = UniversalDataCollector()
    return _collector


@contextmanager
def with_thread_scoped_collector() -> Iterator[UniversalDataCollector]:
    """给线程内用：每次进入返回**本线程专属**的 collector。

    为什么不能复用 `get_data_collector()` 的单例：`UniversalDataCollector` 自己
    持有 sqlite 连接（`self._connections`，`_get_conn()` 里
    `sqlite3.connect(..., check_same_thread=False)`，见 :192/:228 那两处连接状态），
    而 `check_same_thread=False` 只是**关掉跨线程使用的报错**，并不让一条
    sqlite3 连接变成线程安全：两个线程共用一条连接会在游标/事务层面互相踩，
    WAL 下表现为随机的 `database is locked` 或脏读半提交。端点把这些导入丢进
    解析线程池（`app/core/offload.py`）之后并发是常态，不能再共用单例。
    仓库里已有正确先例：`app/api/sync_tasks.py:110-112` 就是"每个线程新建一个"。

    为什么不做成 thread-local 缓存而是"每次新建"：导入是一次性动作，连接的
    建立成本（`mkdir` + `sqlite3.connect` + PRAGMA）毫秒级，换来的是
    "用完即关、不留悬挂连接"——线程池的线程是长期复用的，thread-local 会把
    上一个请求的写事务带进下一个请求。

    数据本身不会因为换了实例而丢失：所有实例都指向同一个
    `<upload_dir>/data_collection/databases/default.db`，表与 `_table_meta`
    都在文件里，异步侧的单例继续用它的连接读同一批表。

    **只给线程内用**：这是同步上下文管理器，`finally` 里的 `close()` 会关掉
    连接并把实例置为已关闭（`_get_conn()` 之后调用会抛 RuntimeError）。
    异步侧继续走 `get_data_collector()` 单例，不要 `with` 它。

    `close()` 的幂等性已核实（`:195-204`：`if self._closed: return`，
    且 `__exit__`/`__del__` 本来就可能二次调用），所以这里直接依赖它。
    """
    collector = UniversalDataCollector()
    try:
        yield collector
    finally:
        collector.close()
