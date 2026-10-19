"""数据采集 API v2 — 全功能数据采集平台。

支持:
  ═══ 结构化数据 ═══
  - 表格文件: Excel(.xlsx/.xls/.ods), CSV/TSV, JSON, XML, Parquet, DBF
  - 数据库直连: SQLite(内置), MySQL, PostgreSQL, SQL Server, Oracle
  - 数据库备份/dump: .sql, .bak/.dump, .mdb/.accdb(Access), .db/.sqlite
  - ERP备份(财务): 用友/金蝶/管家婆/速达/新中大

  ═══ 非结构化数据 ═══
  - 文档: PDF, Word(.docx/.doc), PPT(.pptx), TXT/Markdown/HTML
  - 图片/扫描件: PNG/JPG/BMP/TIFF(自动OCR+图片指纹)
  - 日志文件: .log(结构化解析)
  - 邮件: .eml/.msg(解析元数据+正文+附件)
  - 压缩归档: .zip(自动递归解压导入)

  ═══ SQL 工作台 (AI辅助) ═══
  - 表浏览器: 查看已导入表结构/数据预览
  - SQL执行: 在线查询/分析，支持SELECT/聚合/分组
  - 自然语言转SQL: 用中文提问自动生成SQL
  - 数据画像: 自动统计/异常检测/空值分析/3σ离群点
  - 数据导出: CSV/JSON/SQL/Excel格式

  ═══ 行业适配 ═══
  - 行政事业单位 / 国有企业 / 工程建设 / 金融银行 / 医疗教育 / 通用企业
  - 自动行业检测 / 风险关键词提示 / 必备表清单检查
"""
from __future__ import annotations

import io
import re
import tempfile
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import StreamingResponse

from app.api.deps import get_current_user
from app.api.response import api_success
from app.core.exceptions import AppError, ServiceUnavailableError
from app.core.logging import get_logger
from app.core.offload import run_blocking
from app.core.permissions import Action, Resource, require_action
from app.services.data_collector import get_data_collector, with_thread_scoped_collector

logger = get_logger("audit.api.data_collection")

router = APIRouter()

UPLOAD_SESSIONS: dict[str, dict] = {}
DATA_SOURCES: dict[str, dict] = {}


# ─── 同步工作单元（P2-1：只能经 run_blocking 调用，且必须用线程专属 collector） ───


def _import_file_with_scoped_collector_sync(
    file_path: str, data_type_hint: str = "auto", original_filename: str = ""
) -> dict:
    """在线程内完成一次导入：新建本线程专属 collector → import_file → 关闭连接。

    为什么必须新开实例而不是复用 `get_data_collector()` 单例：该对象持有自己的
    sqlite 连接（`app/services/data_collector.py` 的 `self._connections`），
    `check_same_thread=False` 只关掉报错、不给线程安全性；单例 + 解析线程池
    = 两个线程共用一条连接。先例见 `app/api/sync_tasks.py:110-112`。
    """
    with with_thread_scoped_collector() as dc:
        return dc.import_file(
            file_path,
            data_type_hint=data_type_hint,
            original_filename=original_filename,
        )


def _detect_industry_sync() -> dict:
    """行业检测同样是 sqlite 扫描（`list_tables` + 逐表 `get_table_preview`）。"""
    with with_thread_scoped_collector() as dc:
        return dc.detect_industry()


@router.get("/capabilities", summary="获取数据采集能力清单")
async def get_capabilities(user: dict = Depends(get_current_user)):
    dc = get_data_collector()
    return api_success(data={
        "structured_formats": [
            {"ext": ".xlsx/.xls/.ods", "label": "Excel电子表格", "desc": "支持多Sheet自动识别，自动检测表头"},
            {"ext": ".csv/.tsv", "label": "CSV/TSV文本表格", "desc": "自动编码识别(UTF-8/GBK)，自动分隔符检测"},
            {"ext": ".json/.xml", "label": "JSON/XML结构化数据", "desc": "自动扁平化，嵌套对象序列化"},
            {"ext": ".dbf", "label": "DBF数据库表", "desc": "dBase/FoxPro表文件导入"},
            {"ext": ".parquet", "label": "Parquet列式存储", "desc": "大数据分析常用格式"},
            {"ext": ".db/.sqlite/.sqlite3", "label": "SQLite数据库", "desc": "直接读取所有表，自动导入"},
            {"ext": ".mdb/.accdb", "label": "Access数据库", "desc": "需安装Access驱动，自动读取所有表"},
            {"ext": ".sql", "label": "SQL dump脚本", "desc": "解析CREATE TABLE/INSERT语句导入"},
            {"ext": ".bak/.dump", "label": "数据库备份文件", "desc": "SQLite/Access备份自动识别，其他格式提示还原"},
        ],
        "unstructured_formats": [
            {"ext": ".pdf", "label": "PDF文档", "desc": "提取文本内容+页数+元数据，扫描件可OCR"},
            {"ext": ".docx/.doc", "label": "Word文档", "desc": "提取正文/段落/表格/元数据"},
            {"ext": ".pptx/.ppt", "label": "PPT演示文稿", "desc": "提取文本/备注"},
            {"ext": ".png/.jpg/.jpeg/.bmp/.tiff", "label": "图片/扫描件", "desc": "自动OCR识别文字+图片指纹计算"},
            {"ext": ".log", "label": "日志文件", "desc": "自动解析时间戳/日志级别/IP地址"},
            {"ext": ".eml/.msg", "label": "邮件文件", "desc": "解析发件人/收件人/主题/正文/附件清单"},
            {"ext": ".zip", "label": "ZIP压缩包", "desc": "自动递归解压并导入内部文件"},
            {"ext": ".txt/.md/.html", "label": "文本/网页文件", "desc": "全文索引"},
        ],
        "database_connections": [
            {"db_type": "sqlite", "label": "SQLite", "port": 0, "builtin": True, "desc": "内置支持，无需额外驱动"},
            {"db_type": "mysql", "label": "MySQL/MariaDB", "port": 3306, "builtin": False, "desc": "需pymysql: pip install pymysql"},
            {"db_type": "postgresql", "label": "PostgreSQL", "port": 5432, "builtin": False, "desc": "需psycopg2: pip install psycopg2-binary"},
            {"db_type": "sqlserver", "label": "SQL Server", "port": 1433, "builtin": False, "desc": "需pyodbc: pip install pyodbc"},
            {"db_type": "oracle", "label": "Oracle", "port": 1521, "builtin": False, "desc": "需cx_Oracle: pip install cx_Oracle"},
        ],
        "industry_templates": [
            {"id": k, "name": v["name"], "keywords": v["keywords"][:5], "required_tables": v["required_tables"]}
            for k, v in dc.INDUSTRY_TEMPLATES.items()
        ],
        "sql_workbench": {
            "features": ["SQL执行与结果展示", "自然语言转SQL(中文提问)", "数据画像与质量报告",
                         "3σ统计异常检测", "CSV/JSON/SQL/Excel导出", "多表联合查询"],
        },
    })


@router.post("/upload", summary="上传并导入数据文件（支持所有格式）")
async def upload_data(
    request: Request,
    file: UploadFile = File(...),
    data_type_hint: str = Form(default="auto"),
    project_name: str = Form(default=""),
    industry_hint: str = Form(default=""),
    user: dict = Depends(get_current_user),
):
    suffix = Path(file.filename or "upload.bin").suffix.lower()
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        content = await file.read()
        tmp.write(content)
        tmp_path = tmp.name
    try:
        # P2-1：导入整体走解析线程池，并用**本线程专属**的 collector。
        # 单例 `get_data_collector()` 在这里不能再用了——它持有 sqlite 连接，
        # 而连接现在会被别的解析线程同时使用（见 with_thread_scoped_collector）。
        result = await run_blocking(
            _import_file_with_scoped_collector_sync,
            tmp_path,
            data_type_hint,
            file.filename or "",
            label="data_collection.import_file",
        )
    finally:
        try:
            Path(tmp_path).unlink()
        except OSError:
            pass
    if industry_hint:
        result["industry_hint"] = industry_hint
    result["filename"] = file.filename
    result["upload_time"] = datetime.utcnow().isoformat() + "Z"
    result["project_name"] = project_name
    # 行业检测 = 全表扫描 + 逐表 preview，同样是 sqlite 工作
    result["industry_detection"] = await run_blocking(
        _detect_industry_sync, label="data_collection.detect_industry"
    )
    return api_success(data=result)


@router.post("/batch-upload", summary="批量上传数据文件")
async def batch_upload(
    request: Request,
    files: list[UploadFile] = File(...),
    project_name: str = Form(default=""),
    industry_hint: str = Form(default=""),
    user: dict = Depends(get_current_user),
):
    results = []
    total_tables = 0
    total_rows = 0
    errors = []
    for uf in files:
        suffix = Path(uf.filename or "f.bin").suffix.lower()
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            content = await uf.read()
            tmp.write(content)
            tmp_path = tmp.name
        try:
            r = await run_blocking(
                _import_file_with_scoped_collector_sync,
                tmp_path,
                "auto",
                uf.filename or "",
                label="data_collection.batch_import",
            )
            results.append({
                "filename": uf.filename,
                "status": r.get("status", "completed"),
                "data_category": r.get("data_category", "unknown"),
                "table_count": len(r.get("tables", [])),
                "total_rows": r.get("total_rows", 0),
                "error": r.get("error", ""),
            })
            total_tables += len(r.get("tables", []))
            total_rows += r.get("total_rows", 0)
        except ServiceUnavailableError as pe:
            # 逐文件容错（Task 1 F3 口径）：`run_blocking` 把线程里的任何异常
            # 统一翻成 503 `ServiceUnavailableError`，而它是 `AppError` 的子类 ——
            # 若让它落到下面的 `except AppError: raise`，一份坏文件就会否决整批。
            # 改前的行为是"记 failed、整批继续"，这里必须显式接住才不回归。
            logger.warning("批量导入跳过无法处理的文件 %s: %s", uf.filename, pe)
            errors.append({"filename": uf.filename, "error": str(pe)})
            results.append({"filename": uf.filename, "status": "failed", "error": str(pe)})
        except AppError:
            raise
        except Exception as e:
            errors.append({"filename": uf.filename, "error": str(e)})
            results.append({"filename": uf.filename, "status": "failed", "error": str(e)})
        finally:
            try:
                Path(tmp_path).unlink()
            except OSError:
                pass
    industry = await run_blocking(
        _detect_industry_sync, label="data_collection.batch_detect_industry"
    )
    return api_success(data={
        "batch_id": f"batch-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}",
        "total_files": len(files),
        "succeeded": sum(1 for r in results if r["status"] == "completed"),
        "failed": len(errors),
        "total_tables": total_tables,
        "total_rows": total_rows,
        "results": results,
        "errors": errors,
        "industry_detection": industry,
    })


@router.get("/tables", summary="获取所有已导入数据表列表")
async def list_tables(user: dict = Depends(get_current_user)):
    dc = get_data_collector()
    tables = dc.list_tables()
    return api_success(data={
        "tables": tables,
        "total": len(tables),
        "total_rows": sum(t["row_count"] for t in tables),
    })


@router.get("/tables/{table_name}/preview", summary="获取表数据预览")
async def preview_table(
    table_name: str,
    limit: int = Query(default=50, ge=1, le=1000),
    user: dict = Depends(get_current_user),
):
    dc = get_data_collector()
    data = dc.get_table_preview(table_name, limit=limit)
    if "error" in data:
        raise HTTPException(404, data["error"])
    return api_success(data=data)


@router.get("/tables/{table_name}/profile", summary="获取数据画像（质量报告）")
async def table_profile(table_name: str, user: dict = Depends(get_current_user)):
    dc = get_data_collector()
    profile = dc.get_data_profile(table_name)
    return api_success(data=profile)


@router.get("/profile", summary="全局数据画像（所有表）")
async def global_profile(user: dict = Depends(get_current_user)):
    dc = get_data_collector()
    profile = dc.get_data_profile()
    industry = dc.detect_industry()
    return api_success(data={"profile": profile, "industry_detection": industry})


@router.post("/sql/execute", summary="执行SQL查询")
async def execute_sql(
    body: dict = Body(default_factory=dict),
    user: dict = Depends(require_action(Resource.DATA, Action.EXECUTE)),
):
    dc = get_data_collector()
    sql = body.get("sql", "").strip()
    if not sql:
        raise HTTPException(400, "SQL语句不能为空")

    sql_clean = re.sub(r'/\*.*?\*/', '', sql, flags=re.DOTALL)
    sql_clean = re.sub(r'--.*$', '', sql_clean, flags=re.MULTILINE)
    sql_clean = re.sub(r'\s+', ' ', sql_clean).strip()
    sql_upper = sql_clean.upper()

    if ';' in sql_upper and not sql_upper.rstrip().endswith(';'):
        return api_success(
            message="安全限制：不支持多语句执行",
            data={"success": False, "error": "不支持多语句执行"},
        )

    dangerous_patterns = [
        r'\bDROP\b', r'\bDELETE\b', r'\bINSERT\b', r'\bUPDATE\b',
        r'\bALTER\b', r'\bCREATE\b', r'\bTRUNCATE\b', r'\bREPLACE\b',
        r'\bGRANT\b', r'\bREVOKE\b', r'\bATTACH\b', r'\bDETACH\b',
        r'\bVACUUM\b',
    ]
    for pattern in dangerous_patterns:
        if re.search(pattern, sql_upper):
            kw = pattern.replace(r'\b', '').replace('\\', '')
            return api_success(
                message=f"安全限制：不允许执行{kw}操作，仅支持只读查询",
                data={"success": False, "error": f"不允许执行{kw}操作"},
            )

    # 白名单收口：此前只靠关键词黑名单，而真正交给 sqlite3 执行的是原始串，
    # 且 data_collector.execute_sql() 对"不以 SELECT/PRAGMA/WITH/EXPLAIN 开头"的
    # 语句走 conn.execute() + conn.commit() 写入分支（docs/KNOWN_GAPS.md N1）。
    first_kw = sql_upper.split(' ', 1)[0].rstrip('(')
    if first_kw not in ("SELECT", "WITH", "EXPLAIN", "PRAGMA"):
        return api_success(
            message="安全限制：仅支持 SELECT / WITH / EXPLAIN / 只读 PRAGMA 查询",
            data={"success": False, "error": f"不允许执行 {first_kw or '空'} 语句"},
        )
    # PRAGMA 的赋值形式可改库状态（writable_schema、user_version 等）
    if first_kw == "PRAGMA" and '=' in sql_upper:
        return api_success(
            message="安全限制：PRAGMA 仅允许只读形式（如 PRAGMA table_info(t)）",
            data={"success": False, "error": "不允许写入型 PRAGMA"},
        )

    limit = min(int(body.get("limit", 500)), 1000)
    result = dc.execute_sql(sql, limit=limit)
    if not result.success:
        return api_success(
            message=result.error,
            data={"success": False, "error": result.error, "execution_time_ms": result.execution_time_ms},
        )
    return api_success(data={
        "success": True,
        "sql": sql,
        "columns": result.columns,
        "rows": result.rows,
        "row_count": result.row_count,
        "execution_time_ms": result.execution_time_ms,
        "ai_insights": result.ai_insights,
        "anomalies": result.anomalies,
    })


@router.post("/sql/nl2sql", summary="自然语言转SQL（AI辅助）")
async def nl_to_sql(
    body: dict = Body(default_factory=dict),
    user: dict = Depends(get_current_user),
):
    dc = get_data_collector()
    question = body.get("question", "").strip()
    if not question:
        raise HTTPException(400, "请输入查询问题")
    result = dc.nl_to_sql(question)
    return api_success(data=result)


@router.post("/sql/ask", summary="自然语言查询（自动生成SQL并执行）")
async def ai_ask(
    body: dict = Body(default_factory=dict),
    user: dict = Depends(get_current_user),
):
    dc = get_data_collector()
    question = body.get("question", "").strip()
    if not question:
        raise HTTPException(400, "请输入查询问题")
    nl_result = dc.nl_to_sql(question)
    sql = nl_result.get("sql", "")
    if not sql:
        return api_success(data={"question": question, "sql": "", "explanation": nl_result.get("explanation", ""), "result": None})
    query_result = dc.execute_sql(sql, limit=min(int(body.get("limit", 500)), 10000))
    return api_success(data={
        "question": question,
        "sql": sql,
        "explanation": nl_result.get("explanation", ""),
        "target_table": nl_result.get("target_table", ""),
        "confidence": nl_result.get("confidence", 0),
        "result": {
            "success": query_result.success,
            "columns": query_result.columns,
            "rows": query_result.rows,
            "row_count": query_result.row_count,
            "error": query_result.error,
            "execution_time_ms": query_result.execution_time_ms,
            "ai_insights": query_result.ai_insights,
            "anomalies": query_result.anomalies,
        },
    })


@router.get("/export/{table_name}", summary="导出数据表")
async def export_table(
    table_name: str,
    format: str = Query(default="csv", pattern="^(csv|json|sql|xlsx)$"),
    limit: int = Query(default=100000, ge=1, le=1000000),
    user: dict = Depends(require_action(Resource.DATA, Action.EXPORT)),
):
    dc = get_data_collector()
    try:
        content, media_type, filename = dc.export_data(table_name, fmt=format, limit=limit)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except AppError:
        raise
    except Exception as e:
        raise HTTPException(500, f"导出失败: {e}")
    return StreamingResponse(
        io.BytesIO(content),
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/industry/detect", summary="自动检测行业类型")
async def detect_industry(user: dict = Depends(get_current_user)):
    dc = get_data_collector()
    return api_success(data=dc.detect_industry())


@router.get("/industry/templates", summary="获取行业模板详情")
async def get_industry_templates(user: dict = Depends(get_current_user)):
    dc = get_data_collector()
    return api_success(data={"templates": dc.INDUSTRY_TEMPLATES})


@router.get("/statistics", summary="数据采集统计仪表盘")
async def get_statistics(user: dict = Depends(get_current_user)):
    dc = get_data_collector()
    tables = dc.list_tables()
    profile = dc.get_data_profile()
    industry = dc.detect_industry()
    structured = sum(1 for t in tables if not any(t["name"].startswith(p) for p in ("doc_", "img_", "log_", "email_", "archive_")))
    unstructured = len(tables) - structured
    return api_success(data={
        "total_tables": len(tables),
        "total_rows": sum(t["row_count"] for t in tables),
        "structured_tables": structured,
        "unstructured_tables": unstructured,
        "total_data_quality_issues": profile["summary"]["total_issues"],
        "industry": industry,
        "tables_by_type": {
            "financial": sum(1 for t in tables if any(k in t["name"] for k in ["凭证", "voucher", "科目", "account", "余额", "balance"])),
            "business": sum(1 for t in tables if any(k in t["name"] for k in ["合同", "contract", "订单", "order", "发票", "invoice"])),
            "document": sum(1 for t in tables if t["name"].startswith("doc_")),
            "image": sum(1 for t in tables if t["name"].startswith("img_")),
            "log": sum(1 for t in tables if t["name"].startswith("log_")),
            "email": sum(1 for t in tables if t["name"].startswith("email_")),
        },
    })


@router.post("/database/connect", summary="连接到外部数据库")
async def connect_database(
    body: dict = Body(default_factory=dict),
    user: dict = Depends(require_action(Resource.SYSTEM, Action.EXECUTE)),
):
    """连接到外部数据库并导入表结构。

    仅 admin：参数是任意外部 host/port/凭据，由服务端发起出站连接（SSRF 面）。
    """
    db_type = body.get("db_type", "sqlite")
    dc = get_data_collector()
    if db_type not in dc.DB_TYPE_MAP:
        raise HTTPException(400, f"不支持的数据库类型: {db_type}，支持: {list(dc.DB_TYPE_MAP.keys())}")
    conn_info = {
        "db_type": db_type,
        "host": body.get("host", ""),
        "port": int(body.get("port", dc.DB_TYPE_MAP[db_type]["port"])),
        "database": body.get("database", ""),
        "username": body.get("username", ""),
        "password": body.get("password", ""),
    }
    if db_type == "sqlite":
        db_path = body.get("database", "")
        if db_path:
            try:
                tables, issues = dc.import_sqlite_db(db_path)
                return api_success(data={
                    "status": "connected",
                    "db_type": db_type,
                    "tables_imported": len(tables),
                    "total_rows": sum(t.get("row_count", 0) for t in tables),
                    "tables": tables,
                })
            except AppError:
                raise
            except Exception as e:
                raise HTTPException(400, f"SQLite文件导入失败: {e}")
        else:
            return api_success(data={
                "status": "connected",
                "db_type": db_type,
                "message": "已使用内置分析数据库，可通过SQL工作台直接查询",
                "tables": dc.list_tables(),
            })
    driver = dc.DB_TYPE_MAP[db_type]["driver"]
    try:
        if db_type == "mysql":
            import pymysql
            conn = pymysql.connect(
                host=conn_info["host"], port=conn_info["port"],
                user=conn_info["username"], password=conn_info["password"],
                database=conn_info["database"], charset="utf8mb4",
            )
        elif db_type == "postgresql":
            import psycopg2
            conn = psycopg2.connect(
                host=conn_info["host"], port=conn_info["port"],
                user=conn_info["username"], password=conn_info["password"],
                dbname=conn_info["database"],
            )
        elif db_type == "sqlserver":
            import pyodbc
            conn_str = (f"DRIVER={{ODBC Driver 17 for SQL Server}};"
                       f"SERVER={conn_info['host']},{conn_info['port']};"
                       f"DATABASE={conn_info['database']};"
                       f"UID={conn_info['username']};PWD={conn_info['password']}")
            conn = pyodbc.connect(conn_str)
        else:
            raise HTTPException(400, f"数据库类型 {db_type} 的驱动未安装，请安装 {driver}")
    except ImportError:
        raise HTTPException(400, f"缺少数据库驱动，请安装: pip install {driver}")
    except AppError:
        raise
    except Exception as e:
        logger.error("数据库连接失败: %s", str(e))
        raise HTTPException(400, "数据库连接失败，请检查连接参数")
    imported_tables = []
    try:
        cursor = conn.cursor()
        if db_type == "mysql":
            cursor.execute("SHOW TABLES")
            table_names = [r[0] for r in cursor.fetchall()]
        elif db_type == "postgresql":
            cursor.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='public'")
            table_names = [r[0] for r in cursor.fetchall()]
        elif db_type == "sqlserver":
            cursor.execute("SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_TYPE='BASE TABLE'")
            table_names = [r[0] for r in cursor.fetchall()]
        else:
            table_names = []
        import_limit = min(int(body.get("table_limit", 20)), 100)
        for tname in table_names[:import_limit]:
            try:
                safe_tname = tname.replace('"', '""').replace('`', '``')
                cursor.execute(f"SELECT * FROM `{safe_tname}` LIMIT 10000" if db_type == "mysql" else f'SELECT * FROM "{safe_tname}" LIMIT 10000')  # nosec B608 - 表名来自information_schema系统表
                cols = [d[0] for d in cursor.description]
                rows = [list(r) for r in cursor.fetchall()]
                info = dc._save_table_to_sqlite(dc._get_conn(), f"ext_{db_type}_{tname}", cols, rows)
                info["source_db"] = db_type
                info["source_table"] = tname
                imported_tables.append(info)
            except AppError:
                raise
            except Exception as e:
                logger.warning("导入外部表 %s 失败: %s", tname, e)
    finally:
        try:
            conn.close()
        except AppError:
            raise
        except Exception:
            pass
    ds_id = f"dsrc-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"
    DATA_SOURCES[ds_id] = {
        "id": ds_id, "db_type": db_type, **conn_info,
        "tables_imported": len(imported_tables),
        "connected_at": datetime.utcnow().isoformat() + "Z",
    }
    return api_success(data={
        "status": "connected",
        "datasource_id": ds_id,
        "db_type": db_type,
        "db_label": dc.DB_TYPE_MAP[db_type]["label"],
        "tables_found": len(imported_tables),
        "tables_imported": imported_tables,
        "total_rows": sum(t.get("row_count", 0) for t in imported_tables),
    })


# ─── 兼容旧前端接口 ───

# 兼容旧前端接口: 真实采集辅助
_COLLECT_STRUCTURED_EXTS = {
    ".xlsx", ".xls", ".csv", ".tsv", ".json", ".xml",
    ".db", ".sqlite", ".sqlite3", ".db3", ".sql", ".mdb", ".accdb",
}
_COLLECT_ALL_EXTS = _COLLECT_STRUCTURED_EXTS | {
    ".pdf", ".docx", ".doc", ".pptx", ".ppt", ".txt", ".md", ".rtf", ".html", ".htm",
    ".zip", ".rar", ".7z", ".tar", ".gz", ".log", ".eml", ".msg",
}


def _default_data_source() -> Path:
    root = Path(__file__).resolve().parents[2]
    for cand in (root / "audit_data", root / "data" / "audit_data", root / "资源收集"):
        if cand.exists():
            return cand
    return root / "audit_data"


def _real_collect(body: dict) -> dict:
    """兼容旧前端: 真实扫描源目录并导入, 返回真实统计(消除假成功)。"""
    source = body.get("source_dir") or str(_default_data_source())
    sp = Path(source)
    if not sp.exists():
        raise HTTPException(400, f"源目录不存在: {source}")
    data_type = body.get("data_type", "auto")
    exts = _COLLECT_ALL_EXTS if data_type == "all" else _COLLECT_STRUCTURED_EXTS
    dc = get_data_collector()
    imported_rows = 0
    imported_tables = 0
    errors: list[dict] = []
    files = 0
    for fp in sp.rglob("*"):
        if fp.is_file() and fp.suffix.lower() in exts:
            files += 1
            try:
                r = dc.import_file(fp)
                imported_rows += r.get("total_rows", 0)
                imported_tables += len(r.get("tables", []))
                if r.get("status") == "failed":
                    errors.append({"file": str(fp), "error": r.get("error", "导入失败")})
            except Exception as e:
                errors.append({"file": str(fp), "error": str(e)})
    return {"imported_rows": imported_rows, "imported_tables": imported_tables, "errors": errors, "file_count": files}


@router.post("/collect")
async def collect_data(
    request: Request,
    body: dict = Body(default_factory=dict),
    user: dict = Depends(get_current_user),
):
    res = _real_collect(body)
    task_id = f"collect-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"
    return api_success(data={
        "id": task_id,
        "project_id": body.get("audit_id", body.get("project_id", "unknown")),
        "project_name": body.get("project_name", ""),
        "data_type": body.get("data_type", "auto"),
        "status": "completed",
        "record_count": res["imported_rows"],
        "imported_tables": res["imported_tables"],
        "file_count": res["file_count"],
        "errors": res["errors"],
        "created_at": datetime.utcnow().isoformat() + "Z",
    })


@router.post("/tasks")
async def create_task(
    request: Request,
    body: dict = Body(default_factory=dict),
    user: dict = Depends(get_current_user),
):
    res = _real_collect(body)
    task_id = f"task-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"
    return api_success(data={
        "id": task_id,
        "project_id": body.get("project_id", "unknown"),
        "project_name": body.get("project_name", ""),
        "data_type": body.get("data_type", "auto"),
        "status": "completed",
        "record_count": res["imported_rows"],
        "imported_tables": res["imported_tables"],
        "file_count": res["file_count"],
        "errors": res["errors"],
        "created_at": datetime.utcnow().isoformat() + "Z",
    })


@router.post("/tasks/{task_id}/progress")
async def get_task_progress(task_id: str, user: dict = Depends(get_current_user)):
    return api_success(data={
        "task_id": task_id, "status": "completed", "progress": 100,
        "record_count": 0, "message": "请使用新版数据采集工作台",
    })


@router.get("/projects/{project_id}/items")
async def get_project_items(
    project_id: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user: dict = Depends(get_current_user),
):
    dc = get_data_collector()
    tables = dc.list_tables()
    return api_success(data={"items": tables, "total": len(tables), "page": page, "page_size": page_size})


@router.delete("/tables/{table_name}", summary="删除指定数据表")
async def delete_table(table_name: str, user: dict = Depends(get_current_user)):
    dc = get_data_collector()
    if table_name.startswith(("_", "sqlite_")):
        raise HTTPException(400, "系统表不允许删除")
    ok = dc.drop_table(table_name)
    if not ok:
        raise HTTPException(400, "删除失败，请检查表名是否正确")
    return api_success(data={"table_name": table_name, "deleted": True})


@router.post("/tables/cleanup", summary="清理空表/临时表")
async def cleanup_tables(user: dict = Depends(get_current_user)):
    dc = get_data_collector()
    result = dc.cleanup_tables()
    return api_success(data=result)


@router.get("/tables/{table_name}/profile-fast", summary="快速数据画像（SQL聚合，性能好）")
async def table_profile_fast(table_name: str, user: dict = Depends(get_current_user)):
    dc = get_data_collector()
    profile = dc.get_table_profile_fast(table_name)
    if "error" in profile:
        raise HTTPException(404, profile["error"])
    return api_success(data=profile)


@router.post("/tables/{table_name}/duplicates", summary="检测重复记录")
async def check_duplicates(
    table_name: str,
    body: dict = Body(default_factory=dict),
    user: dict = Depends(get_current_user),
):
    dc = get_data_collector()
    columns = body.get("columns") or None
    limit = min(int(body.get("limit", 100)), 1000)
    result = dc.detect_duplicates(table_name, columns=columns, limit=limit)
    if "error" in result:
        raise HTTPException(400, result["error"])
    return api_success(data=result)


@router.get("/tables/{table_name}/suggestions", summary="获取智能查询建议")
async def query_suggestions(table_name: str, user: dict = Depends(get_current_user)):
    dc = get_data_collector()
    suggestions = dc.get_query_suggestions(table_name)
    return api_success(data={"table_name": table_name, "suggestions": suggestions})


@router.get("/sql/history", summary="获取SQL执行历史")
async def get_sql_history(
    limit: int = Query(default=50, ge=1, le=500),
    user: dict = Depends(get_current_user),
):
    dc = get_data_collector()
    history = dc.get_query_history(limit=limit)
    return api_success(data={"history": history, "total": len(history)})


@router.delete("/sql/history", summary="清空SQL执行历史")
async def clear_sql_history(user: dict = Depends(get_current_user)):
    dc = get_data_collector()
    dc.clear_query_history()
    return api_success(data={"cleared": True})


@router.get("/join-suggestions", summary="获取表关联推荐（JOIN建议）")
async def join_suggestions(user: dict = Depends(get_current_user)):
    dc = get_data_collector()
    suggestions = dc.get_join_recommendations()
    return api_success(data={"suggestions": suggestions, "total": len(suggestions)})
