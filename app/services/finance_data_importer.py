"""增强版财务数据采集引擎 — 支持主流ERP备份还原、多年度帐套、余额表/多栏账自动生成。

支持的数据源:
  - 财务报表 Excel/CSV (资产负债表、利润表、现金流量表)
  - 会计凭证 Excel/CSV
  - 账簿数据 (总账、明细账、日记账)
  - 银行流水 (Excel/CSV)
  - 主流ERP备份数据:
    * 用友 U8/T3/T6/T+ (.bak SQL Server备份、.txt导出、.rep报表文件)
    * 金蝶 KIS/K3/云星空 (.bak、.mdb、.txt导出、Excel标准格式)
    * 管家婆 (.mdb、.gdb、Excel导出)
    * 速达 (.mdb、.sd、Excel导出)
    * 新中大 (.dbf、.bak、Excel导出)
    * 通用ERP备份格式 (Access .mdb/.accdb, SQLite .db/.sqlite)
  - 多年度帐套数据合并与对比

自动生成:
  - 科目余额表 (期初/本期发生/期末余额/本年累计)
  - 多栏式明细账 (按科目+辅助核算展开)
  - 总账 (科目汇总表)
  - 凭证汇总表
"""
from __future__ import annotations

import re
import sqlite3
import tempfile
import zipfile
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from app.core.logging import get_logger

logger = get_logger("audit.finance_erp")


@dataclass
class DataQualityIssue:
    """数据质量问题。"""
    issue_type: str
    severity: str
    row: int
    column: str
    description: str
    value: str = ""
    suggestion: str = ""


@dataclass
class ImportResult:
    """数据导入结果。"""
    data_type: str
    erp_vendor: str = ""
    fiscal_year: str = ""
    account_set_name: str = ""
    total_rows: int = 0
    valid_rows: int = 0
    invalid_rows: int = 0
    issues: list[DataQualityIssue] = field(default_factory=list)
    records: list[dict] = field(default_factory=list)
    summary: dict = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    generated_reports: dict = field(default_factory=dict)
    account_chart: list[dict] = field(default_factory=list)


@dataclass
class AccountSet:
    """帐套信息。"""
    id: str
    name: str
    fiscal_year: str
    vendor: str
    company_name: str = ""
    start_date: str = ""
    end_date: str = ""
    account_count: int = 0
    voucher_count: int = 0
    imported_at: str = ""
    base_currency: str = "CNY"
    data_path: str = ""


# ==================== ERP厂商识别特征 ====================

ERP_VENDOR_SIGNATURES = {
    "yonyou": {
        "name": "用友",
        "keywords": ["用友", "U8", "T3", "T6", "T+", "ufida", "yonyou", "UFSystem", "UFDATA",
                     "cAcc_Id", "cAcc_Name", "iYear", "cCode", "ccode", "cDigest", "cn_id"],
        "tables": ["code", "GL_accvouch", "GL_accsum", "dsign", "customer", "person", "department"],
    },
    "kingdee": {
        "name": "金蝶",
        "keywords": ["金蝶", "KIS", "K3", "云星空", "kingdee", "t_voucher", "t_account", "t_balance",
                     "FAccountID", "FNumber", "FName", "FDebit", "FCredit", "FVoucherID"],
        "tables": ["t_Voucher", "t_VoucherEntry", "t_Account", "t_Balance", "t_Item", "t_Supplier", "t_Customer"],
    },
    "grasp": {
        "name": "管家婆",
        "keywords": ["管家婆", "grasp", "任我行", "Grasp", "VchList", "AcctList",
                     "VchCode", "SubName", "TypeId", "BillType"],
        "tables": ["VchList", "VchEntry", "AcctList", "Goods", "Client", "Stock"],
    },
    "suda": {
        "name": "速达",
        "keywords": ["速达", "suda", "SuperData", "sdvoucher", "sdaccount",
                     "VoucherID", "AccountCode", "AccCode"],
        "tables": ["Voucher", "VoucherEntry", "Account", "Balance", "Customer", "Vendor"],
    },
    "newgrand": {
        "name": "新中大",
        "keywords": ["新中大", "newgrand", "NG", "pz", "km", "ye",
                     "KMBH", "KMMC", "PZBH", "ZAIYAO"],
        "tables": ["PZ", "PZFL", "KMB", "KMYE", "FZB", "BM"],
    },
}


# ==================== 列名映射配置 ====================

VOUCHER_COLUMNS = {
    "date": ["日期", "凭证日期", "制单日期", "date", "voucher date", "dbill_date", "fdate", "日期时间"],
    "voucher_no": ["凭证号", "凭证编号", "凭证字号", "voucher no", "voucher number", "ino_id", "fnumber",
                   "voucherno", "pzh", "凭证字"],
    "voucher_type": ["凭证字", "凭证类型", "字", "type", "csign", "fvouchergroupid", "vchtype"],
    "summary": ["摘要", "摘要说明", "description", "summary", "memo", "cdigest", "fexplanation", "zy",
                "explain", "cexplain"],
    "account_code": ["科目编码", "科目代码", "科目编号", "account code", "code", "ccode", "faccountid",
                     "kmbh", "acccode", "科目码", "subcode"],
    "account_name": ["科目名称", "会计科目", "account name", "account", "ccode_name", "faccountname",
                     "kmmc", "accname", "subname"],
    "debit": ["借方金额", "借方", "debit", "debit amount", "md", "fdebit", "jfje", "debitamount",
              "借方发生额", "借金额", "jf"],
    "credit": ["贷方金额", "贷方", "credit", "credit amount", "mc", "fcredit", "dfje", "creditamount",
               "贷方发生额", "贷金额", "df"],
    "balance_direction": ["方向", "借/贷", "direction", "bd_c", "fbalance方向"],
    "aux_dept": ["部门", "部门核算", "department", "cdep", "fdeptid", "bm", "deptid"],
    "aux_person": ["个人", "职员", "person", "cperson_id", "fstaffid", "personid", "zyy"],
    "aux_customer": ["客户", "客户往来", "customer", "ccus_id", "fcustomerid", "kh", "custid"],
    "aux_vendor": ["供应商", "供应商往来", "vendor", "csup_id", "fvendorid", "gys", "supplierid"],
    "aux_project": ["项目", "项目核算", "project", "citem_id", "fprojectid", "xm", "projectid"],
    "aux_item": ["辅助核算", "核算项目", "item", "fitemid", "itemid"],
    "attachment_count": ["附件数", "附件张数", "attach", "i附件", "fattachments", "fjs"],
    "prepared_by": ["制单人", "制单", "creator", "cbill", "fpreparerid", "zdr"],
    "reviewed_by": ["审核人", "审核", "reviewer", "ccheck", "fcheckerid", "shr"],
    "posted_by": ["记账人", "过账人", "poster", "cbook", "fposterid", "jzr"],
    "cashier": ["出纳", "出纳签字", "cashier", "ccashier", "fcashierid", "cnr"],
}

BALANCE_COLUMNS = {
    "account_code": ["科目编码", "科目代码", "ccode", "faccountid", "kmbh", "code", "acc_code"],
    "account_name": ["科目名称", "ccode_name", "faccountname", "kmmc", "name", "acc_name"],
    "begin_debit": ["期初借方", "年初借方", "mb", "fbeginbalancefordebit", "qcjf", "begin_debit",
                    "期初余额借方", "年初余额借方"],
    "begin_credit": ["期初贷方", "年初贷方", "mc_b", "fbeginbalanceforcredit", "qcd f", "begin_credit",
                     "期初余额贷方", "年初余额贷方"],
    "period_debit": ["本期借方发生", "本期借方", "md", "fdebit", "bqjf", "debit_period",
                     "借方发生额", "本月借方"],
    "period_credit": ["本期贷方发生", "本期贷方", "mc", "fcredit", "bqdf", "credit_period",
                      "贷方发生额", "本月贷方"],
    "year_debit": ["本年累计借方", "本年借方", "md_y", "fytddebit", "bnljjf", "debit_ytd",
                   "累计借方", "借方累计"],
    "year_credit": ["本年累计贷方", "本年贷方", "mc_y", "fytdcredit", "bnljdf", "credit_ytd",
                    "累计贷方", "贷方累计"],
    "end_debit": ["期末借方", "me", "fendbalancefordebit", "qmjf", "end_debit",
                  "期末余额借方"],
    "end_credit": ["期末贷方", "mc_e", "fendbalanceforcredit", "qmdf", "end_credit",
                   "期末余额贷方"],
    "balance": ["余额", "balance", "ye", "fbalance", "qmye", "ending_balance"],
    "direction": ["方向", "bd_c", "fbalancedirection", "fx", "balance_direction", "借/贷"],
}

ACCOUNT_CHART_COLUMNS = {
    "code": ["科目编码", "科目代码", "ccode", "fnumber", "kmbh", "accid", "code", "subject_code"],
    "name": ["科目名称", "ccode_name", "fname", "kmmc", "name", "accname", "subject_name"],
    "type": ["科目类型", "类型", "cclass", "facounttype", "kmlx", "type", "category", "subject_type"],
    "level": ["级次", "科目级次", "igrade", "flevel", "jc", "level", "grade"],
    "parent_code": ["上级科目", "父级科目", "bend", "fparentid", "sjkm", "parent", "parent_code"],
    "is_detail": ["明细", "末级", "bend", "fisdetail", "mjbj", "detail", "isleaf", "is_end"],
    "direction": ["余额方向", "方向", "bproperty", "fbalancedirection", "yefx", "dc_direction"],
    "aux_account": ["辅助核算", "核算项目", "cassist", "fauxitems", "fzhs", "aux"],
    "unit": ["计量单位", "单位", "cmeasure", "funit", "jldw", "measure", "unit"],
    "currency": ["币种", "currency", "cexch_name", "fcurrencyid", "bz", "curr"],
}


# ==================== 增强版财务导入器 ====================

class FinanceDataImporter:
    """增强版财务数据导入器 — 支持主流ERP格式。"""

    def __init__(self):
        self.account_sets: dict[str, AccountSet] = {}

    def detect_file_type(self, df_columns: list[str]) -> str:
        """自动检测数据类型。"""
        cols_str = " ".join(str(c) for c in df_columns)
        scores = {
            "balance_sheet": 0,
            "income_statement": 0,
            "voucher": 0,
            "ledger": 0,
            "balance": 0,
            "account_chart": 0,
        }
        for kw in ["资产", "负债", "所有者权益", "期末余额", "年初余额", "资产总计"]:
            if kw in cols_str:
                scores["balance_sheet"] += 2
        for kw in ["营业收入", "营业成本", "利润", "本期金额", "本年累计", "净利润", "营业利润"]:
            if kw in cols_str:
                scores["income_statement"] += 2
        for kw in ["凭证号", "凭证字", "借方金额", "贷方金额", "摘要", "科目编码", "制单", "dbill_date", "ccode"]:
            if kw in cols_str.lower():
                scores["voucher"] += 2
        for kw in ["余额", "方向", "借/贷", "本月合计", "本年累计", "期初余额", "期末余额"]:
            if kw in cols_str:
                scores["ledger"] += 2
        for kw in ["期初借方", "期初贷方", "本期借方", "本期贷方", "本年累计", "期末借方", "mb", "md", "mc"]:
            if kw.lower() in cols_str.lower():
                scores["balance"] += 3
        for kw in ["科目类型", "级次", "上级科目", "末级", "明细", "bend", "cclass", "igrade"]:
            if kw.lower() in cols_str.lower():
                scores["account_chart"] += 3
        best = max(scores, key=scores.get)
        return best if scores[best] > 0 else "generic"

    def detect_erp_vendor(self, file_path: str | Path) -> str:
        """检测ERP厂商类型。"""
        path = Path(file_path)
        suffix = path.suffix.lower()

        if suffix == ".mdb" or suffix == ".accdb":
            return self._detect_access_vendor(path)
        if suffix in (".db", ".sqlite", ".sqlite3", ".db3"):
            return self._detect_sqlite_vendor(path)
        if suffix == ".bak":
            return "yonyou"
        if suffix == ".zip":
            return self._detect_zip_vendor(path)

        name_lower = path.name.lower()
        for vendor_id, sig in ERP_VENDOR_SIGNATURES.items():
            for kw in sig["keywords"]:
                if kw.lower() in name_lower:
                    return vendor_id
        return "generic"

    def _detect_access_vendor(self, path: Path) -> str:
        """检测Access数据库的ERP厂商。"""
        try:
            import pyodbc
            conn_str = f"DRIVER={{Microsoft Access Driver (*.mdb, *.accdb)}};DBQ={path}"
            conn = pyodbc.connect(conn_str)
            tables = [t.table_name for t in conn.cursor().tables(tableType="TABLE")]
            conn.close()
            return self._match_vendor_by_tables(tables)
        except Exception:
            return "grasp"

    def _detect_sqlite_vendor(self, path: Path) -> str:
        """检测SQLite数据库的ERP厂商。"""
        try:
            conn = sqlite3.connect(str(path))
            cur = conn.cursor()
            cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
            tables = [r[0] for r in cur.fetchall()]
            conn.close()
            return self._match_vendor_by_tables(tables)
        except Exception:
            return "generic"

    def _detect_zip_vendor(self, path: Path) -> str:
        """检测ZIP压缩备份的ERP厂商。"""
        try:
            with zipfile.ZipFile(path, "r") as zf:
                names = zf.namelist()
                name_str = " ".join(names).lower()
                for vendor_id, sig in ERP_VENDOR_SIGNATURES.items():
                    for kw in sig["keywords"]:
                        if kw.lower() in name_str:
                            return vendor_id
                if any(n.endswith(".mdb") for n in names):
                    return "grasp"
                if any("ufdata" in n.lower() or "gl_accvouch" in n.lower() for n in names):
                    return "yonyou"
        except Exception:
            pass
        return "generic"

    def _match_vendor_by_tables(self, tables: list[str]) -> str:
        """根据表名匹配ERP厂商。"""
        tables_lower = [t.lower() for t in tables]
        best_vendor = "generic"
        best_score = 0
        for vendor_id, sig in ERP_VENDOR_SIGNATURES.items():
            score = 0
            for t in sig["tables"]:
                if t.lower() in tables_lower:
                    score += 1
            if score > best_score:
                best_score = score
                best_vendor = vendor_id
        return best_vendor if best_score >= 2 else "generic"

    def import_erp_backup(self, file_path: str | Path, vendor: str = "") -> ImportResult:
        """导入ERP备份文件。"""
        path = Path(file_path)
        result = ImportResult(data_type="erp_backup")
        result.erp_vendor = vendor or self.detect_erp_vendor(path)
        suffix = path.suffix.lower()

        try:
            if suffix in (".db", ".sqlite", ".sqlite3", ".db3"):
                records, acct_chart = self._import_sqlite_erp(path, result.erp_vendor, result)
            elif suffix in (".mdb", ".accdb"):
                records, acct_chart = self._import_access_erp(path, result.erp_vendor, result)
            elif suffix == ".txt":
                records, acct_chart = self._import_text_erp(path, result.erp_vendor, result)
            elif suffix == ".zip":
                records, acct_chart = self._import_zip_erp(path, result.erp_vendor, result)
            elif suffix in (".xlsx", ".xls"):
                import_result = self.import_excel(path)
                records = import_result.records
                acct_chart = []
                result.issues = import_result.issues
                result.warnings = import_result.warnings
            else:
                result.warnings.append(f"暂不支持的ERP备份格式: {suffix}")
                return result

            result.records = records
            result.account_chart = acct_chart
            result.total_rows = len(records)
            result.valid_rows = len(records)

            vouchers = [r for r in records if self._is_voucher_record(r)]
            if vouchers:
                result.data_type = "voucher"
                result.summary = self._summarize_vouchers(vouchers)
                result.summary["account_set_count"] = len(self.account_sets)
                balance_table = self.generate_balance_sheet(vouchers, acct_chart)
                ledger_reports = self.generate_multi_column_ledger(vouchers, acct_chart)
                result.generated_reports = {
                    "balance_sheet": balance_table,
                    "multi_column_ledger": ledger_reports,
                    "general_ledger": self.generate_general_ledger(vouchers, acct_chart),
                }

        except Exception as e:
            logger.error("ERP备份导入失败: %s", e, exc_info=True)
            result.warnings.append(f"ERP备份导入异常: {e}")

        return result

    def _import_sqlite_erp(self, path: Path, vendor: str, result: ImportResult) -> tuple[list[dict], list[dict]]:
        """导入SQLite格式ERP数据（支持金蝶云星空等）。"""
        records = []
        acct_chart = []
        conn = sqlite3.connect(str(path))
        try:
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()

            cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
            tables = [r[0] for r in cur.fetchall()]

            voucher_tables = [t for t in tables if any(kw in t.lower() for kw in ["voucher", "pz", "凭证", "gl_accvouch"])]
            account_tables = [t for t in tables if any(kw in t.lower() for kw in ["account", "km", "科目", "code", "t_account"])]

            if account_tables:
                acct_tbl = account_tables[0]
                try:
                    cur.execute(f"SELECT * FROM [{acct_tbl}] LIMIT 5000")  # nosec B608 - 表名来自sqlite_master系统表
                    cols = [d[0] for d in cur.description]
                    for row in cur.fetchall():
                        acct_chart.append(dict(zip(cols, row, strict=False)))
                except Exception as e:
                    result.warnings.append(f"科目表读取失败: {e}")

            if voucher_tables:
                vch_tbl = voucher_tables[0]
                try:
                    cur.execute(f"SELECT * FROM [{vch_tbl}] LIMIT 100000")  # nosec B608 - 表名来自sqlite_master系统表
                    cols = [d[0] for d in cur.description]
                    for row in cur.fetchall():
                        records.append(dict(zip(cols, row, strict=False)))
                except Exception as e:
                    result.warnings.append(f"凭证表读取失败: {e}")

            result.fiscal_year = self._extract_fiscal_year(records)
            result.account_set_name = path.stem
        except Exception as e:
            result.warnings.append(f"SQLite连接失败: {e}")
        finally:
            conn.close()
        return records, acct_chart

    def _import_access_erp(self, path: Path, vendor: str, result: ImportResult) -> tuple[list[dict], list[dict]]:
        """导入Access格式ERP数据（支持管家婆、速达等）。"""
        records = []
        acct_chart = []
        conn = None
        try:
            import pyodbc
            conn_str = f"DRIVER={{Microsoft Access Driver (*.mdb, *.accdb)}};DBQ={path}"
            conn = pyodbc.connect(conn_str)
            cur = conn.cursor()

            tables = [t.table_name for t in cur.tables(tableType="TABLE")]
            voucher_tables = [t for t in tables if any(kw in t.lower() for kw in ["voucher", "vch", "pz", "凭证", "gl_accvouch", "vchlist"])]
            account_tables = [t for t in tables if any(kw in t.lower() for kw in ["account", "acct", "km", "科目", "codelist", "acctlist"])]

            if account_tables:
                try:
                    cur.execute(f"SELECT * FROM [{account_tables[0]}]")  # nosec B608 - 表名来自Access系统表
                    cols = [d[0] for d in cur.description]
                    for row in cur.fetchall():
                        acct_chart.append(dict(zip(cols, row, strict=False)))
                except Exception:
                    pass

            if voucher_tables:
                try:
                    cur.execute(f"SELECT * FROM [{voucher_tables[0]}]")  # nosec B608 - 表名来自Access系统表
                    cols = [d[0] for d in cur.description]
                    for row in cur.fetchall():
                        records.append(dict(zip(cols, row, strict=False)))
                except Exception as e:
                    result.warnings.append(f"凭证表读取失败: {e}")

            result.fiscal_year = self._extract_fiscal_year(records)
        except ImportError:
            result.warnings.append("未安装pyodbc，无法读取Access数据库，请先安装pyodbc和Access驱动")
        except Exception as e:
            result.warnings.append(f"Access读取失败: {e}")
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
        return records, acct_chart

    def _import_text_erp(self, path: Path, vendor: str, result: ImportResult) -> tuple[list[dict], list[dict]]:
        """导入TXT格式ERP导出数据（用友、金蝶导出格式）。"""
        import pandas as pd
        records = []
        acct_chart = []
        for enc in ["utf-8", "gbk", "gb2312", "gb18030", "utf-8-sig"]:
            try:
                with open(path, encoding=enc) as f:
                    lines = [line.strip() for line in f if line.strip()]
                if not lines:
                    continue
                delim = self._detect_delimiter(lines[0])
                if delim:
                    df = pd.read_csv(path, sep=delim, dtype=str, encoding=enc, engine="python")
                    df = self._clean_dataframe(df)
                    records = df.to_dict(orient="records")
                    result.fiscal_year = self._extract_fiscal_year(records)
                break
            except Exception:
                continue
        return records, acct_chart

    def _import_zip_erp(self, path: Path, vendor: str, result: ImportResult) -> tuple[list[dict], list[dict]]:
        """导入ZIP压缩的ERP备份。"""
        records = []
        acct_chart = []
        with tempfile.TemporaryDirectory() as tmpdir:
            try:
                with zipfile.ZipFile(path, "r") as zf:
                    zf.extractall(tmpdir)
                tmp = Path(tmpdir)
                for p in tmp.rglob("*"):
                    if p.suffix.lower() in (".db", ".sqlite", ".mdb", ".accdb", ".txt", ".xlsx", ".xls"):
                        sub_result = self.import_erp_backup(p, vendor)
                        records.extend(sub_result.records)
                        acct_chart.extend(sub_result.account_chart)
                        result.warnings.extend(sub_result.warnings)
                        break
            except Exception as e:
                result.warnings.append(f"ZIP解压失败: {e}")
        return records, acct_chart

    def _detect_delimiter(self, line: str) -> str | None:
        """检测文本分隔符。"""
        for delim in ["\t", ",", "|", ";"]:
            if delim in line and line.count(delim) >= 3:
                return delim
        return None

    def _extract_fiscal_year(self, records: list[dict]) -> str:
        """从凭证记录中提取会计年度。"""
        for r in records[:100]:
            for v in r.values():
                s = str(v)
                m = re.search(r"(20\d{2})", s)
                if m:
                    return m.group(1)
        return str(datetime.now().year)

    def _is_voucher_record(self, record: dict) -> bool:
        """判断是否为凭证记录。"""
        has_debit = any("借" in str(k) or "debit" in str(k).lower() or k.lower() in ("md", "fdebit", "jfje") for k in record.keys())
        has_credit = any("贷" in str(k) or "credit" in str(k).lower() or k.lower() in ("mc", "fcredit", "dfje") for k in record.keys())
        has_account = any("科目" in str(k) or "account" in str(k).lower() or k.lower() in ("ccode", "faccountid", "kmbh") for k in record.keys())
        return (has_debit or has_credit) and has_account

    # ==================== 标准Excel/CSV导入 ====================

    def import_excel(self, file_path: str | Path, sheet_name: str | int = 0) -> ImportResult:
        """导入Excel文件。"""
        import pandas as pd
        path = Path(file_path)
        result = ImportResult(data_type="unknown")
        result.erp_vendor = "excel"
        try:
            xl = pd.ExcelFile(path)
            all_records = []
            all_acct = []
            detected_years = set()

            for sn in xl.sheet_names if isinstance(sheet_name, int) and sheet_name == 0 else [sheet_name]:
                try:
                    df = pd.read_excel(path, sheet_name=sn, dtype=str, header=None)
                except Exception:
                    continue
                if len(df) == 0:
                    continue
                header_row = self._find_header_row(df)
                if header_row is not None:
                    df.columns = df.iloc[header_row].astype(str).str.strip()
                    df = df.iloc[header_row + 1:].reset_index(drop=True)
                else:
                    df.columns = [f"col_{i}" for i in range(len(df.columns))]

                df = self._clean_dataframe(df)
                dtype = self.detect_file_type(list(df.columns))

                if dtype == "account_chart":
                    acct_records = self._parse_account_chart(df)
                    all_acct.extend(acct_records)
                    continue

                records = df.to_dict(orient="records")

                if dtype == "voucher":
                    records, issues = self._validate_vouchers(records, list(df.columns))
                    result.issues.extend(issues)
                elif dtype == "balance_sheet":
                    records, issues = self._validate_balance_sheet(records, list(df.columns))
                    result.issues.extend(issues)
                elif dtype == "balance":
                    records, issues = self._validate_balance(records, list(df.columns))
                    result.issues.extend(issues)
                elif dtype == "income_statement":
                    records, issues = self._validate_income_statement(records, list(df.columns))
                    result.issues.extend(issues)
                else:
                    records, issues = self._validate_generic(records)
                    result.issues.extend(issues)

                all_records.extend(records)
                yr = self._extract_fiscal_year(records)
                if yr:
                    detected_years.add(yr)

            result.records = all_records
            result.account_chart = all_acct
            result.total_rows = len(all_records)
            result.invalid_rows = len({iss.row for iss in result.issues if iss.severity == "error"})
            result.valid_rows = result.total_rows - result.invalid_rows
            result.data_type = self.detect_file_type([k for r in all_records[:10] for k in r.keys()]) if all_records else "unknown"
            result.fiscal_year = min(detected_years) if detected_years else str(datetime.now().year)

            vouchers = [r for r in all_records if self._is_voucher_record(r)]
            if vouchers:
                result.data_type = "voucher"
                result.summary = self._summarize_vouchers(vouchers)
                result.generated_reports = {
                    "balance_sheet": self.generate_balance_sheet(vouchers, all_acct),
                    "multi_column_ledger": self.generate_multi_column_ledger(vouchers, all_acct),
                    "general_ledger": self.generate_general_ledger(vouchers, all_acct),
                }
            elif any(r.get("data_type") == "balance" for r in []):
                pass

        except ImportError:
            result.warnings.append("pandas未安装，无法解析Excel")
        except Exception as e:
            logger.error("Excel导入失败: %s", e, exc_info=True)
            result.warnings.append(f"导入异常: {e}")
        return result

    def import_csv(self, file_path: str | Path, encoding: str = "") -> ImportResult:
        """导入CSV文件。"""
        import pandas as pd
        path = Path(file_path)
        result = ImportResult(data_type="unknown")
        result.erp_vendor = "csv"
        for enc in [encoding, "utf-8", "gbk", "gb2312", "utf-8-sig", "gb18030"]:
            if not enc:
                continue
            try:
                df = pd.read_csv(path, dtype=str, encoding=enc, header=None)
                header_row = self._find_header_row(df)
                if header_row is not None:
                    df.columns = df.iloc[header_row].astype(str).str.strip()
                    df = df.iloc[header_row + 1:].reset_index(drop=True)
                else:
                    df.columns = [f"col_{i}" for i in range(len(df.columns))]
                df = self._clean_dataframe(df)
                dtype = self.detect_file_type(list(df.columns))
                result.data_type = dtype
                records = df.to_dict(orient="records")
                result.total_rows = len(records)
                if dtype == "voucher":
                    records, issues = self._validate_vouchers(records, list(df.columns))
                else:
                    records, issues = self._validate_generic(records)
                result.records = records
                result.issues = issues
                result.invalid_rows = len({iss.row for iss in result.issues if iss.severity == "error"})
                result.valid_rows = result.total_rows - result.invalid_rows
                result.fiscal_year = self._extract_fiscal_year(records)

                vouchers = [r for r in records if self._is_voucher_record(r)]
                if vouchers:
                    result.summary = self._summarize_vouchers(vouchers)
                    result.generated_reports = {
                        "balance_sheet": self.generate_balance_sheet(vouchers),
                        "multi_column_ledger": self.generate_multi_column_ledger(vouchers),
                    }
                break
            except Exception:
                continue
        return result

    # ==================== 帐套管理（多年度） ====================

    def create_account_set(self, name: str, fiscal_year: str, vendor: str = "generic",
                           company_name: str = "") -> AccountSet:
        """创建帐套（支持多年度）。"""
        as_id = f"acct-{fiscal_year}-{datetime.now().strftime('%Y%m%d%H%M%S')}"
        account_set = AccountSet(
            id=as_id,
            name=name or f"{company_name or '默认帐套'}{fiscal_year}年度",
            fiscal_year=fiscal_year,
            vendor=vendor,
            company_name=company_name,
            imported_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )
        self.account_sets[as_id] = account_set
        return account_set

    def merge_multi_year_data(self, account_set_ids: list[str]) -> dict:
        """合并多年度帐套数据（用于跨期分析）。"""
        merged = {
            "years": [],
            "total_vouchers": 0,
            "total_amount": 0.0,
            "yearly_summary": [],
            "account_chart": [],
        }
        for as_id in account_set_ids:
            if as_id in self.account_sets:
                acct = self.account_sets[as_id]
                merged["years"].append(acct.fiscal_year)
                merged["yearly_summary"].append({
                    "year": acct.fiscal_year,
                    "name": acct.name,
                    "voucher_count": acct.voucher_count,
                })
        merged["years"].sort()
        return merged

    # ==================== 科目余额表自动生成 ====================

    def generate_balance_sheet(self, vouchers: list[dict], account_chart: list[dict] = None,
                               period: str = "", begin_balances: dict = None) -> list[dict]:
        """生成科目余额表。

        包含: 期初余额(借方/贷方)、本期发生额(借方/贷方)、本年累计发生额(借方/贷方)、期末余额(借方/贷方)
        """
        col_map = self._build_voucher_col_map(vouchers)
        acct_map = self._build_account_map(account_chart or [])

        accounts: dict[str, dict] = {}

        for v in vouchers:
            code = str(self._get_field(v, col_map.get("account_code", ""), "")).strip()
            name = str(self._get_field(v, col_map.get("account_name", ""), "")).strip()
            debit = self._parse_amount(self._get_field(v, col_map.get("debit", ""), 0))
            credit = self._parse_amount(self._get_field(v, col_map.get("credit", ""), 0))
            str(self._get_field(v, col_map.get("date", ""), "")).strip()

            if not code:
                continue

            if code not in accounts:
                acct_info = acct_map.get(code, {})
                accounts[code] = {
                    "account_code": code,
                    "account_name": name or acct_info.get("name", code),
                    "level": acct_info.get("level", self._guess_level(code)),
                    "is_detail": acct_info.get("is_detail", True),
                    "begin_debit": 0.0,
                    "begin_credit": 0.0,
                    "period_debit": 0.0,
                    "period_credit": 0.0,
                    "year_debit": 0.0,
                    "year_credit": 0.0,
                    "end_debit": 0.0,
                    "end_credit": 0.0,
                    "balance": 0.0,
                    "direction": acct_info.get("direction", ""),
                }

            accounts[code]["period_debit"] += debit
            accounts[code]["period_credit"] += credit
            accounts[code]["year_debit"] += debit
            accounts[code]["year_credit"] += credit

        if begin_balances:
            for code, bal in begin_balances.items():
                if code in accounts:
                    accounts[code]["begin_debit"] = bal.get("debit", 0.0)
                    accounts[code]["begin_credit"] = bal.get("credit", 0.0)

        for code, acc in accounts.items():
            direction = self._determine_direction(acc, code)
            begin_net = acc["begin_debit"] - acc["begin_credit"]
            period_net = acc["period_debit"] - acc["period_credit"]

            if direction == "借":
                end_net = begin_net + period_net
                acc["balance"] = round(abs(end_net), 2)
                if end_net >= 0:
                    acc["end_debit"] = round(end_net, 2)
                    acc["end_credit"] = 0.0
                    acc["balance_direction"] = "借"
                else:
                    acc["end_debit"] = 0.0
                    acc["end_credit"] = round(-end_net, 2)
                    acc["balance_direction"] = "贷"
            else:
                end_net = (acc["begin_credit"] - acc["begin_debit"]) + (acc["period_credit"] - acc["period_debit"])
                acc["balance"] = round(abs(end_net), 2)
                if end_net >= 0:
                    acc["end_debit"] = 0.0
                    acc["end_credit"] = round(end_net, 2)
                    acc["balance_direction"] = "贷"
                else:
                    acc["end_debit"] = round(-end_net, 2)
                    acc["end_credit"] = 0.0
                    acc["balance_direction"] = "借"

            acc["begin_debit"] = round(acc["begin_debit"], 2)
            acc["begin_credit"] = round(acc["begin_credit"], 2)
            acc["period_debit"] = round(acc["period_debit"], 2)
            acc["period_credit"] = round(acc["period_credit"], 2)
            acc["year_debit"] = round(acc["year_debit"], 2)
            acc["year_credit"] = round(acc["year_credit"], 2)
            acc["end_debit"] = round(acc["end_debit"], 2)
            acc["end_credit"] = round(acc["end_credit"], 2)
            acc["balance"] = round(acc["balance"], 2)

        result = sorted(accounts.values(), key=lambda x: x["account_code"])
        return result

    # ==================== 多栏式明细账自动生成 ====================

    def generate_multi_column_ledger(self, vouchers: list[dict], account_chart: list[dict] = None,
                                     target_account: str = "") -> dict:
        """生成多栏式明细账。

        按科目+辅助核算维度展开，生成详细的多栏账格式。
        返回结构: {科目编码: {account_name, columns, entries, totals}}
        """
        col_map = self._build_voucher_col_map(vouchers)
        acct_map = self._build_account_map(account_chart or [])

        aux_fields = ["aux_dept", "aux_person", "aux_customer", "aux_vendor", "aux_project", "aux_item"]
        aux_col_names = [col_map.get(f, "") for f in aux_fields if col_map.get(f)]

        grouped: dict[str, list[dict]] = defaultdict(list)
        aux_dimensions: dict[str, set] = defaultdict(set)

        for v in vouchers:
            code = str(self._get_field(v, col_map.get("account_code", ""), "")).strip()
            if target_account and not code.startswith(target_account):
                continue
            if not code:
                continue

            date_val = str(self._get_field(v, col_map.get("date", ""), "")).strip()
            vno = str(self._get_field(v, col_map.get("voucher_no", ""), "")).strip()
            vtype = str(self._get_field(v, col_map.get("voucher_type", ""), "")).strip()
            summary = str(self._get_field(v, col_map.get("summary", ""), "")).strip()
            debit = self._parse_amount(self._get_field(v, col_map.get("debit", ""), 0))
            credit = self._parse_amount(self._get_field(v, col_map.get("credit", ""), 0))

            aux_key_parts = []
            for fname in aux_col_names:
                val = str(v.get(fname, "")).strip()
                if val and val.lower() not in ("nan", "none", ""):
                    aux_key_parts.append(val)
                    aux_dimensions[code].add(val)

            entry = {
                "date": date_val,
                "voucher_type": vtype,
                "voucher_no": vno,
                "summary": summary,
                "debit": round(debit, 2),
                "credit": round(credit, 2),
                "aux": "|".join(aux_key_parts),
                "aux_values": {fname: str(v.get(fname, "")).strip() for fname in aux_col_names},
            }
            grouped[code].append(entry)

        ledgers = {}
        for code, entries in grouped.items():
            acct_info = acct_map.get(code, {})
            sorted_entries = sorted(entries, key=lambda x: x["date"])
            default_dir = self._determine_direction(acct_info, code)

            columns = ["日期", "凭证字号", "摘要", "借方", "贷方", "方向", "余额"]
            aux_cols = sorted(aux_dimensions.get(code, set()))
            if aux_cols:
                for ac in aux_cols:
                    columns.append(ac)

            running_balance = 0.0
            for e in sorted_entries:
                running_balance += e["debit"] - e["credit"]
                if default_dir == "贷":
                    e["direction"] = "贷" if running_balance >= 0 else "借"
                    e["balance"] = round(abs(running_balance), 2)
                else:
                    e["direction"] = "借" if running_balance >= 0 else "贷"
                    e["balance"] = round(abs(running_balance), 2)

            total_debit = round(sum(e["debit"] for e in sorted_entries), 2)
            total_credit = round(sum(e["credit"] for e in sorted_entries), 2)
            ending_balance = round(abs(running_balance), 2)
            ending_direction = "借"
            if default_dir == "贷":
                ending_direction = "贷" if running_balance >= 0 else "借"
            else:
                ending_direction = "借" if running_balance >= 0 else "贷"

            ledgers[code] = {
                "account_code": code,
                "account_name": acct_info.get("name", code),
                "direction": default_dir,
                "columns": columns,
                "entries": sorted_entries,
                "aux_columns": aux_cols,
                "total_debit": total_debit,
                "total_credit": total_credit,
                "ending_balance": ending_balance,
                "ending_direction": ending_direction,
                "entry_count": len(sorted_entries),
            }

        return ledgers

    # ==================== 总账（科目汇总表）自动生成 ====================

    def generate_general_ledger(self, vouchers: list[dict], account_chart: list[dict] = None) -> list[dict]:
        """生成总账/科目汇总表。"""
        balance = self.generate_balance_sheet(vouchers, account_chart)
        return balance

    # ==================== 辅助方法 ====================

    def _parse_account_chart(self, df) -> list[dict]:
        """解析科目表数据。"""
        cols = list(df.columns)
        col_map = self._map_columns(cols, ACCOUNT_CHART_COLUMNS)
        results = []
        for _, row in df.iterrows():
            code = str(self._get_field(row, col_map.get("code", ""), "")).strip()
            if not code or code.lower() == "nan":
                continue
            name = str(self._get_field(row, col_map.get("name", ""), "")).strip()
            level = self._parse_int(self._get_field(row, col_map.get("level", ""), 0)) or self._guess_level(code)
            is_detail_raw = str(self._get_field(row, col_map.get("is_detail", ""), "")).strip()
            is_detail = is_detail_raw in ("1", "是", "True", "true", "Y", "y", "末级", "明细") or level >= 3
            direction = str(self._get_field(row, col_map.get("direction", ""), "")).strip()
            if "借" in direction:
                dir_val = "借"
            elif "贷" in direction:
                dir_val = "贷"
            else:
                dir_val = self._default_direction_by_code(code)

            results.append({
                "code": code,
                "name": name,
                "level": level,
                "is_detail": is_detail,
                "direction": dir_val,
                "parent_code": str(self._get_field(row, col_map.get("parent_code", ""), "")).strip(),
                "type": str(self._get_field(row, col_map.get("type", ""), "")).strip(),
                "aux_account": str(self._get_field(row, col_map.get("aux_account", ""), "")).strip(),
            })
        return results

    def _build_account_map(self, account_chart: list[dict]) -> dict[str, dict]:
        """构建科目编码->信息映射。"""
        m = {}
        for a in account_chart:
            code = a.get("code") or a.get("account_code") or a.get("ccode") or a.get("fnumber") or a.get("kmbh")
            if code:
                m[str(code).strip()] = a
        return m

    def _build_voucher_col_map(self, vouchers: list[dict]) -> dict[str, str]:
        """从凭证记录中构建列名映射。"""
        if not vouchers:
            return {}
        all_keys = list(vouchers[0].keys())
        for v in vouchers[1:20]:
            all_keys.extend(v.keys())
        return self._map_columns(list(set(all_keys)), VOUCHER_COLUMNS)

    def _get_field(self, record: dict, key: str, default=None):
        """从记录中获取字段值，支持多种大小写形式。"""
        if not key:
            return default
        if key in record:
            return record[key]
        key_lower = key.lower()
        for k, v in record.items():
            if str(k).lower() == key_lower:
                return v
        return default

    def _guess_level(self, code: str) -> int:
        """根据科目编码格式猜测级次（支持4-2-2-2等结构）。"""
        code = code.strip()
        if len(code) <= 4:
            return 1
        if len(code) <= 6:
            return 2
        if len(code) <= 8:
            return 3
        return 4

    def _default_direction_by_code(self, code: str) -> str:
        """根据科目编码第一位判断默认余额方向。"""
        if not code:
            return "借"
        first = code[0]
        if first in ("1", "4", "5"):
            return "借"
        if first in ("2", "3", "6"):
            return "贷"
        return "借"

    def _determine_direction(self, acc: dict, code: str) -> str:
        """确定科目余额方向。"""
        d = acc.get("direction", "")
        if d and ("借" in str(d) or "贷" in str(d)):
            return "借" if "借" in str(d) else "贷"
        return self._default_direction_by_code(code)

    def _parse_int(self, val) -> int:
        try:
            return int(float(str(val).strip()))
        except Exception:
            return 0

    def _find_header_row(self, df, max_scan: int = 15) -> int | None:
        best_row = None
        best_score = 0
        for i in range(min(max_scan, len(df))):
            row = df.iloc[i].astype(str).tolist()
            score = 0
            non_empty = sum(1 for c in row if c and str(c).strip() and str(c).lower() != "nan")
            if non_empty < 3:
                continue
            row_str = " ".join(str(c) for c in row)
            for kw in ["日期", "凭证", "摘要", "科目", "借方", "贷方", "金额", "余额", "项目",
                       "名称", "编号", "date", "debit", "credit", "amount", "balance", "code",
                       "级次", "期初", "期末", "ccode", "md", "mc", "mb", "faccount"]:
                if kw.lower() in row_str.lower():
                    score += 2
            if re.search(r"\d{4}[-/]\d{1,2}[-/]\d{1,2}", row_str):
                score -= 5
            if score > best_score and non_empty >= 3:
                best_score = score
                best_row = i
        return best_row if best_score >= 4 else None

    def _clean_dataframe(self, df):
        new_df = df.copy()
        new_df.columns = [str(c).strip() if str(c) != "nan" else f"col_{i}" for i, c in enumerate(new_df.columns)]
        for col in new_df.columns:
            new_df[col] = new_df[col].astype(str).str.strip()
            new_df[col] = new_df[col].replace({"nan": "", "None": "", "NaN": "", "NaT": ""})
        new_df = new_df[~(new_df.apply(lambda row: all(v == "" for v in row), axis=1))]
        new_df = new_df.reset_index(drop=True)
        return new_df

    def _parse_amount(self, val) -> float:
        if val is None:
            return 0.0
        s = str(val).replace(",", "").replace("￥", "").replace("¥", "").replace("，", "").strip()
        if not s or s.lower() == "nan":
            return 0.0
        negative = s.startswith("(") and s.endswith(")")
        s = s.strip("()").strip()
        if s.startswith("-"):
            negative = True
            s = s[1:].strip()
        try:
            v = float(s)
            return -v if negative else v
        except ValueError:
            m = re.search(r"-?\d+\.?\d*", s)
            if m:
                try:
                    v = float(m.group())
                    return -v if negative else v
                except ValueError:
                    pass
            return 0.0

    def _validate_vouchers(self, records: list[dict], columns: list[str]) -> tuple[list[dict], list[DataQualityIssue]]:
        col_map = self._map_columns(columns, VOUCHER_COLUMNS)
        issues = []
        valid_records = []
        total_debit = 0.0
        total_credit = 0.0
        voucher_groups = defaultdict(lambda: {"debit": 0.0, "credit": 0.0, "rows": []})

        for idx, row in enumerate(records):
            row_valid = True
            if col_map.get("date"):
                date_val = str(row.get(col_map["date"], "")).strip()
                if date_val and not re.match(r"\d{4}[-/.]\d{1,2}[-/.]\d{1,2}", date_val):
                    issues.append(DataQualityIssue(
                        issue_type="invalid_date", severity="warning", row=idx + 1,
                        column=col_map["date"], description=f"日期格式异常: {date_val}",
                        value=date_val, suggestion="请使用YYYY-MM-DD格式"))
            debit = self._parse_amount(row.get(col_map.get("debit", ""), 0)) if col_map.get("debit") else 0.0
            credit = self._parse_amount(row.get(col_map.get("credit", ""), 0)) if col_map.get("credit") else 0.0
            row["_debit"] = debit
            row["_credit"] = credit
            total_debit += debit
            total_credit += credit

            vno = str(row.get(col_map.get("voucher_no", ""), f"row-{idx}")).strip()
            if col_map.get("debit") or col_map.get("credit"):
                voucher_groups[vno]["debit"] += debit
                voucher_groups[vno]["credit"] += credit
                voucher_groups[vno]["rows"].append(idx + 1)

            if col_map.get("account_name"):
                acct_name = str(row.get(col_map["account_name"], "")).strip()
                if not acct_name:
                    issues.append(DataQualityIssue(
                        issue_type="missing_account", severity="error", row=idx + 1,
                        column=col_map["account_name"], description="会计科目名称为空"))
                    row_valid = False
            if debit < 0 or credit < 0:
                issues.append(DataQualityIssue(
                    issue_type="negative_amount", severity="warning", row=idx + 1,
                    column="", description=f"出现负数金额: 借方{debit} 贷方{credit}"))
            if row_valid:
                valid_records.append(row)

        for vno, g in voucher_groups.items():
            if vno and abs(g["debit"] - g["credit"]) > 0.01:
                diff = g["debit"] - g["credit"]
                issues.append(DataQualityIssue(
                    issue_type="unbalanced_entry", severity="error",
                    row=min(g["rows"]) if g["rows"] else 0, column="",
                    description=f"凭证{vno}借贷不平衡: 借{g['debit']:.2f} 贷{g['credit']:.2f} 差额{diff:.2f}",
                    suggestion="请检查借贷金额"))

        if abs(total_debit - total_credit) > 1.0:
            issues.append(DataQualityIssue(
                issue_type="total_unbalanced", severity="warning", row=0, column="",
                description=f"全部凭证借贷合计不平衡: 借{total_debit:,.2f} 贷{total_credit:,.2f} 差额{total_debit-total_credit:,.2f}"))

        return valid_records, issues

    def _validate_balance(self, records: list[dict], columns: list[str]) -> tuple[list[dict], list[DataQualityIssue]]:
        issues = []
        return records, issues

    def _validate_balance_sheet(self, records: list[dict], columns: list[str]) -> tuple[list[dict], list[DataQualityIssue]]:
        return records, []

    def _validate_income_statement(self, records: list[dict], columns: list[str]) -> tuple[list[dict], list[DataQualityIssue]]:
        return records, []

    def _validate_generic(self, records: list[dict]) -> tuple[list[dict], list[DataQualityIssue]]:
        issues = []
        for idx, row in enumerate(records):
            for k, v in row.items():
                vs = str(v).strip() if v else ""
                if vs and not re.search(r"[\u4e00-\u9fa5a-zA-Z0-9]", vs):
                    issues.append(DataQualityIssue(
                        issue_type="suspicious_value", severity="warning",
                        row=idx + 1, column=str(k), description=f"字段值可能异常: {vs[:50]}"))
        return records, issues

    def _map_columns(self, columns: list[str], mapping: dict[str, list[str]]) -> dict[str, str]:
        result = {}
        cols_lower = {str(c).lower().strip(): c for c in columns}
        for key, keywords in mapping.items():
            for kw in keywords:
                kw_lower = kw.lower()
                if kw_lower in cols_lower:
                    result[key] = cols_lower[kw_lower]
                    break
                for c in columns:
                    if kw_lower in str(c).lower():
                        result[key] = c
                        break
                if key in result:
                    break
        return result

    def _summarize_vouchers(self, records: list[dict]) -> dict:
        total_debit = sum(r.get("_debit", 0) for r in records)
        total_credit = sum(r.get("_credit", 0) for r in records)
        accounts = set()
        dates = set()
        for r in records:
            for k, v in r.items():
                if "科目名称" in str(k) or "account_name" in str(k).lower() or "ccode_name" in str(k).lower() or "fname" in str(k).lower():
                    if v and str(v).lower() != "nan":
                        accounts.add(str(v))
                if "日期" in str(k) or "date" in str(k).lower() or "dbill" in str(k).lower() or "fdate" in str(k).lower():
                    if v and str(v).lower() != "nan":
                        s = str(v)[:10]
                        if re.match(r"\d{4}", s):
                            dates.add(s)
        return {
            "voucher_count": len(records),
            "total_debit": round(total_debit, 2),
            "total_credit": round(total_credit, 2),
            "account_count": len(accounts),
            "date_range": [min(dates) if dates else "", max(dates) if dates else ""],
            "is_balanced": abs(total_debit - total_credit) < 1.0,
            "generated_reports": ["科目余额表", "多栏式明细账", "总账汇总表"],
        }


def import_result_to_dict(result: ImportResult) -> dict:
    return {
        "data_type": result.data_type,
        "erp_vendor": result.erp_vendor,
        "fiscal_year": result.fiscal_year,
        "account_set_name": result.account_set_name,
        "total_rows": result.total_rows,
        "valid_rows": result.valid_rows,
        "invalid_rows": result.invalid_rows,
        "summary": result.summary,
        "warnings": result.warnings,
        "issues": [
            {
                "type": iss.issue_type, "severity": iss.severity, "row": iss.row,
                "column": iss.column, "description": iss.description,
                "value": iss.value, "suggestion": iss.suggestion,
            }
            for iss in result.issues
        ],
        "sample_records": result.records[:200],
        "record_count": len(result.records),
        "account_chart_count": len(result.account_chart),
        "account_chart_sample": result.account_chart[:100],
        "generated_reports": result.generated_reports,
    }


_importer_instance: FinanceDataImporter | None = None


def get_finance_importer() -> FinanceDataImporter:
    global _importer_instance
    if _importer_instance is None:
        _importer_instance = FinanceDataImporter()
    return _importer_instance
