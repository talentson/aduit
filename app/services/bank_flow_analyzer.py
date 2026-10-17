"""银行流水分析核心引擎。

功能:
  1. 多格式银行流水导入(Excel/CSV/自定义格式)
  2. 异常交易检测:
     - 大额整数交易(整数金额转账)
     - 频繁小额交易(蚂蚁搬家)
     - 快进快出(资金停留时间短)
     - 夜间/节假日交易
     - 对手方异常(关联方、空壳公司)
     - 拆分交易(化整为零规避监管)
     - 现金存取异常
     - 公转私异常
     - 相同金额定期交易(规律性)
  3. 资金流向追踪:
     - 资金链路追踪(上游→中游→下游)
     - 资金闭环检测(资金回流)
     - 多层嵌套追踪
  4. 账户画像:
     - 收支统计
     - 交易对手分析
     - 周期性交易模式
     - 余额趋势
"""
from __future__ import annotations

import csv
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from app.core.logging import get_logger

logger = get_logger("audit.bank_flow")


@dataclass
class Transaction:
    """单条交易记录。"""
    tx_id: str
    trade_date: str
    trade_time: str = ""
    debit_amount: float = 0.0
    credit_amount: float = 0.0
    balance: float = 0.0
    counterparty_account: str = ""
    counterparty_name: str = ""
    counterparty_bank: str = ""
    summary: str = ""
    voucher_no: str = ""
    channel: str = ""
    is_cash: bool = False


@dataclass
class Anomaly:
    """异常交易。"""
    anomaly_type: str
    severity: str
    title: str
    description: str
    tx_ids: list[str]
    evidence: dict
    risk_score: int
    related_amount: float = 0.0


@dataclass
class BankFlowAnalysisResult:
    """银行流水分析结果。"""
    account_name: str
    account_number: str
    total_transactions: int = 0
    total_inflow: float = 0.0
    total_outflow: float = 0.0
    net_flow: float = 0.0
    opening_balance: float = 0.0
    closing_balance: float = 0.0
    date_range: tuple[str, str] = ("", "")
    anomalies: list[Anomaly] = field(default_factory=list)
    counterparty_stats: dict = field(default_factory=dict)
    monthly_flow: list[dict] = field(default_factory=list)
    fund_chains: list[dict] = field(default_factory=list)
    risk_summary: dict = field(default_factory=dict)
    parsed_transactions: list[Transaction] = field(default_factory=list)


# ══════════════════════════════════════════════════════════════════
# 解析健壮性辅助函数(源自银行流水解析实战经验)
#   - 单元格清洗: 去除隐藏 Tab / BOM / 不可见字符(招行 CSV 字段值前缀藏 TAB 陷阱)
#   - 日期校验: 支持多格式, 脏数据(页尾合计行等)匹配不到合法日期则跳过
#   - 分隔符探测: quote-aware, 避免把 TSV 误读成单列
#   - 科目层级编码: 4/6/8 位 → "上级_明细" 路径
# ══════════════════════════════════════════════════════════════════

_HIDDEN_WS = "\t\u00a0\ufeff\r"


def clean_cell(v) -> str:
    """清洗单元格: 去首尾空白与隐藏控制字符(Tab/BOM/不间断空格)。

    招行等银行导出的 CSV 会在字段值前面藏 TAB(如 ``"\t20260720"``),
    若不做清洗, 后续日期/数值解析会失败, 真实流水被整批误杀。
    """
    if v is None:
        return ""
    s = str(v).strip()
    if s == "nan" or s == "None":
        return ""
    for ch in _HIDDEN_WS:
        s = s.strip(ch)
    # 兜底: 去内部首尾不可见字符
    s = re.sub(r"^[\s\t\u00a0]+|[\s\t\u00a0]+$", "", s)
    # 去除可能存在的成对引号(部分来源字段带引号未解析掉)
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        s = s[1:-1].strip()
    return s


_DATE_PATTERNS = [
    re.compile(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})$"),      # 2026-07-20 / 2026/7/20
    re.compile(r"^(\d{4})年(\d{1,2})月(\d{1,2})日$"),          # 2026年7月20日
    re.compile(r"^(\d{4})(\d{2})(\d{2})$"),                  # 20260720 紧凑8位
]


def parse_date_cell(v) -> str:
    """将任意常见日期单元格解析为 ``YYYY-MM-DD``; 非法返回空串。

    支持的形态: 横杠/斜杠日期、中文日期、紧凑8位(20260720),
    并兼容尾部拼接的时间(``2026-07-20 09:08:46`` / ``T09:08:46``)。
    年份限定 1990~2100, 避免把 8 位账号/金额误判为日期。
    """
    s = clean_cell(v)
    if not s:
        return ""
    s = re.split(r"[\sT]", s)[0]  # 去掉拼接的时间部分
    for pat in _DATE_PATTERNS:
        m = pat.match(s)
        if not m:
            continue
        y, mo, d = (int(x) for x in m.groups())
        if not (1990 <= y <= 2100):
            return ""
        try:
            datetime(y, mo, d)  # 校验月/日合法性
            return f"{y:04d}-{mo:02d}-{d:02d}"
        except ValueError:
            return ""
    return ""


def _count_delim_outside_quotes(line: str, delim: str) -> int:
    """统计一行中"引号外"某分隔符出现次数(忽略字段内部的分隔符)。"""
    cnt = 0
    in_q = False
    for i, ch in enumerate(line):
        if ch == '"':
            if in_q and i + 1 < len(line) and line[i + 1] == '"':  # 转义双引号
                i += 1
                continue
            in_q = not in_q
        elif ch == delim and not in_q:
            cnt += 1
    return cnt


def detect_delimiter(text: str, default: str = ",") -> str:
    """探测文本的分隔符(逗号/Tab/分号/竖线), quote-aware。

    优先用 csv.Sniffer; 失败则统计各行"引号外"候选分隔符, 取出现次数
    一致且最多者。这样带引号的 CSV 中字段内的 Tab 不会被误判为分隔符。
    """
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        return default
    candidates = [",", "\t", ";", "|"]
    try:
        dialect = csv.Sniffer().sniff("\n".join(lines[:25]), delimiters="".join(candidates))
        if dialect.delimiter in candidates:
            return dialect.delimiter
    except Exception:
        pass
    best, best_score = default, -1
    for c in candidates:
        counts = [_count_delim_outside_quotes(ln, c) for ln in lines[:25]]
        if not counts:
            continue
        if all(k == counts[0] for k in counts) and counts[0] > 0:
            score = counts[0]
        else:
            score = 0
        if score > best_score:
            best, best_score = c, score
    return best


def parse_account_code(code: str) -> dict:
    """解析科目编码层级(文章 V1.1 科目层级规则)。

    一级 4 位; 二级 6 位(前 4 位为上级); 三级 8 位(前 6 位为上级)。
    返回 ``{level, code, level1, level2, level3, parent_code}``。
    """
    s = clean_cell(code).replace(" ", "").replace("-", "")
    if not s.isdigit():
        return {"level": 0, "code": s, "level1": "", "level2": "", "level3": "", "parent_code": ""}
    if len(s) >= 8:
        return {"level": 3, "code": s, "level1": s[:4], "level2": s[:6], "level3": s[:8], "parent_code": s[:6]}
    if len(s) >= 6:
        return {"level": 2, "code": s, "level1": s[:4], "level2": s[:6], "parent_code": s[:4]}
    if len(s) >= 4:
        return {"level": 1, "code": s, "level1": s[:4], "parent_code": ""}
    return {"level": 0, "code": s, "level1": "", "level2": "", "level3": "", "parent_code": ""}


def build_account_path(code: str, name: str = "", name_map: dict | None = None) -> str:
    """拼出科目完整路径, 如 ``100207 → 银行存款_***招行卡``。

    - 传入 ``name_map``(编码→名称): 逐级拼接名称, 形如 ``上级_明细``。
    - 仅传 ``name``: 返回 ``编码_名称``。
    - 均无: 返回原始编码。
    """
    info = parse_account_code(code)
    if info["level"] == 0:
        return clean_cell(name) or info["code"]
    nm = clean_cell(name)
    if name_map:
        parts = []
        for lvl in ("level1", "level2", "level3"):
            code_i = info.get(lvl, "")
            if not code_i:
                continue
            if lvl != "level1" and code_i == info["level1"]:
                continue
            parts.append(name_map.get(code_i, code_i))
        path = "_".join(parts)
        return path if path else (nm or info["code"])
    if nm:
        return f"{info['code']}_{nm}"
    return info["code"]


class BankFlowAnalyzer:
    """银行流水分析器。"""

    LARGE_AMOUNT_THRESHOLD = 200000.0
    SMALL_AMOUNT_THRESHOLD = 1000.0
    FREQUENT_TX_WINDOW_HOURS = 24
    FREQUENT_TX_COUNT = 10
    SPLIT_TX_WINDOW_HOURS = 72
    SPLIT_TX_SIMILAR_AMOUNT_RATIO = 0.1

    SUSPICIOUS_KEYWORDS = [
        "借款", "还款", "往来", "备用金", "服务费", "咨询费", "顾问费",
        "回扣", "好处费", "打点", "感谢费", "返点", "贴息", "现金",
        "工资", "奖金", "分红", "投资", "理财",
    ]

    CASH_KEYWORDS = ["现金", "现取", "现存", "ATM", "atm", "取现", "存现"]
    PUBLIC_TO_PRIVATE_KEYWORDS = ["个人", "私户", "个人账户", "某某某"]

    def __init__(self):
        pass

    def parse_excel(self, file_path: str | Path) -> list[Transaction]:
        """从Excel文件解析银行流水。"""
        import pandas as pd
        path = Path(file_path)
        transactions = []
        try:
            df = pd.read_excel(path, dtype=str)
            transactions = self._parse_dataframe(df)
        except ImportError:
            logger.warning("pandas未安装，无法解析Excel")
        except Exception as e:
            logger.error("Excel解析失败: %s", e)
        return transactions

    def parse_csv(self, file_path: str | Path, encoding: str = "utf-8") -> list[Transaction]:
        """从CSV文件解析银行流水。

        分隔符自动探测(逗号/Tab/分号/竖线, quote-aware), 解决银行导出
        TSV 被当成单列、交易整批丢失的问题; 探测无果再退回 pandas 原生嗅探。
        """
        import pandas as pd
        path = Path(file_path)
        transactions = []
        for enc in [encoding, "utf-8-sig", "gbk", "gb2312", "utf-8"]:
            try:
                raw = path.read_text(encoding=enc, errors="replace")
                sep = detect_delimiter(raw)
                df = pd.read_csv(path, dtype=str, encoding=enc, sep=sep, engine="python")
                transactions = self._parse_dataframe(df)
                if transactions:
                    break
                # 探测分隔符未解析出交易时, 退回 pandas 原生嗅探
                df2 = pd.read_csv(path, dtype=str, encoding=enc, sep=None, engine="python")
                transactions = self._parse_dataframe(df2)
                if transactions:
                    break
            except Exception:
                continue
        return transactions

    def parse_pdf(self, file_path: str | Path) -> list[Transaction]:
        """从PDF银行对账单解析流水（支持电子PDF和扫描件OCR）。"""
        path = Path(file_path)
        transactions = self._parse_pdf_with_pdfplumber(path)
        if not transactions:
            transactions = self._parse_pdf_with_fitz(path)
        if not transactions:
            transactions = self._parse_pdf_with_ocr(path)
        return transactions

    def parse_image(self, file_path: str | Path) -> list[Transaction]:
        """从图片（银行流水扫描件）OCR识别并解析流水。"""
        return self._parse_image_with_ocr(Path(file_path))

    def _parse_dataframe(self, df) -> list[Transaction]:
        """从DataFrame解析交易记录。

        健壮性增强(源自银行流水解析实战):
          - 所有单元格先做 clean_cell(去隐藏 Tab/BOM/不可见字符)
          - 日期列经 parse_date_cell 校验, 支持 YYYYMMDD/YYYY-MM-DD/中文日期等
          - 匹配不到合法日期的行(页尾"收入合计/支出合计"合计行)一律跳过, 不再误当交易
        """
        column_map = self._detect_columns(df)
        date_col = column_map.get("date")
        transactions = []
        for idx, row in df.iterrows():
            try:
                date_val = parse_date_cell(row.get(date_col)) if date_col else ""
                if not date_val:
                    # 脏数据拦截: 映射列无日期时, 在行内任意单元格回退探测一次
                    for c in df.columns:
                        cand = parse_date_cell(row.get(c))
                        if cand:
                            date_val = cand
                            break
                if not date_val:
                    # 文章要求: 匹配不到日期格式的行(合计行等脏数据)直接跳过
                    continue
                tx = Transaction(
                    tx_id=clean_cell(row.get(column_map.get("id", ""), f"tx-{idx}")) or f"tx-{idx}",
                    trade_date=date_val,
                    trade_time=clean_cell(row.get(column_map.get("time", ""))),
                    debit_amount=self._parse_float(row.get(column_map.get("debit", ""), 0)),
                    credit_amount=self._parse_float(row.get(column_map.get("credit", ""), 0)),
                    balance=self._parse_float(row.get(column_map.get("balance", ""), 0)),
                    counterparty_account=clean_cell(row.get(column_map.get("cp_account", ""))),
                    counterparty_name=clean_cell(row.get(column_map.get("cp_name", ""))),
                    counterparty_bank=clean_cell(row.get(column_map.get("cp_bank", ""))),
                    summary=clean_cell(row.get(column_map.get("summary", ""))),
                    voucher_no=clean_cell(row.get(column_map.get("voucher", ""))),
                    channel=clean_cell(row.get(column_map.get("channel", ""))),
                )
                summary_lower = tx.summary.lower()
                tx.is_cash = any(kw in tx.summary or kw.lower() in summary_lower for kw in self.CASH_KEYWORDS)
                if tx.debit_amount > 0 or tx.credit_amount > 0:
                    transactions.append(tx)
            except Exception:
                continue
        return transactions

    def _detect_columns(self, df) -> dict:
        """自动检测列名映射。"""
        cols = list(df.columns)
        mapping = {}
        patterns = {
            "date": ["日期", "交易日期", "记账日期", "交易日", "date", "trade date"],
            "time": ["时间", "交易时间", "time"],
            "debit": ["借方", "支出", "付款金额", "转出", "付方金额", "debit", "outflow", "withdrawal"],
            "credit": ["贷方", "收入", "收款金额", "转入", "收方金额", "credit", "inflow", "deposit"],
            "balance": ["余额", "账户余额", "balance"],
            "cp_name": ["对方户名", "对方单位", "对手方", "交易对方", "收款人", "付款人", "counterparty", "payee", "payer"],
            "cp_account": ["对方账号", "对方账户", "对手账号", "账号", "account"],
            "cp_bank": ["对方银行", "对方开户行", "开户行", "bank"],
            "summary": ["摘要", "用途", "备注", "附言", "summary", "memo", "description", "remark"],
            "voucher": ["凭证号", "凭证种类", "交易流水号", "流水号", "voucher", "reference"],
            "channel": ["渠道", "交易渠道", "交易类型", "channel", "type"],
        }
        cols_lower = {c.lower().strip(): c for c in cols}
        for key, kws in patterns.items():
            for kw in kws:
                if kw.lower() in cols_lower:
                    mapping[key] = cols_lower[kw.lower()]
                    break
                for c in cols:
                    if kw in str(c):
                        mapping[key] = c
                        break
                if key in mapping:
                    break
        return mapping

    def _parse_float(self, val) -> float:
        if val is None:
            return 0.0
        s = str(val).replace(",", "").replace("￥", "").replace("¥", "").strip()
        if not s or s == "nan":
            return 0.0
        try:
            return float(s)
        except ValueError:
            m = re.search(r"-?\d+\.?\d*", s)
            if m:
                try:
                    return float(m.group())
                except ValueError:
                    pass
            return 0.0

    def _process_pdf_table(self, table: list, header: list | None) -> tuple[list, list]:
        all_rows = []
        if not table or len(table) < 2:
            return header, all_rows
        if header is None:
            header = [str(c or "").strip() for c in table[0]]
            data_rows = table[1:]
        else:
            first_row = [str(c or "").strip() for c in table[0]]
            if any(kw in " ".join(first_row) for kw in ["日期", "摘要", "余额", "借方", "贷方", "支出", "收入"]):
                header = first_row
                data_rows = table[1:]
            else:
                data_rows = table
        for row in data_rows:
            cells = [str(c or "").strip() if c else "" for c in row]
            if any(cells):
                all_rows.append(cells)
        return header, all_rows

    def _extract_text_lines_from_page(self, page, transactions: list[Transaction]):
        text = page.extract_text() or ""
        if text:
            for line in text.split("\n"):
                line = line.strip()
                if line:
                    tx = self._parse_text_line_to_tx(line)
                    if tx:
                        transactions.append(tx)

    def _build_df_from_rows(self, header: list, all_rows: list):
        import pandas as pd
        clean_header = []
        for i, h in enumerate(header):
            h = h.replace("\n", "").strip()
            if not h:
                h = f"col_{i}"
            clean_header.append(h)
        normalized_rows = []
        for row in all_rows:
            while len(row) < len(clean_header):
                row.append("")
            normalized_rows.append(row[:len(clean_header)])
        return pd.DataFrame(normalized_rows, columns=clean_header)

    def _parse_pdf_with_pdfplumber(self, path: Path) -> list[Transaction]:
        """用pdfplumber提取PDF表格解析银行流水。"""
        transactions = []
        try:
            import pdfplumber
            with pdfplumber.open(str(path)) as pdf:
                all_rows = []
                header = None
                for page in pdf.pages:
                    tables = page.extract_tables()
                    for table in tables:
                        header, new_rows = self._process_pdf_table(table, header)
                        all_rows.extend(new_rows)
                    if not tables:
                        self._extract_text_lines_from_page(page, transactions)
                if all_rows and header:
                    df = self._build_df_from_rows(header, all_rows)
                    transactions.extend(self._parse_dataframe(df))
        except ImportError:
            logger.warning("pdfplumber未安装，无法解析PDF银行流水")
        except Exception as e:
            logger.warning("pdfplumber解析PDF银行流水失败: %s", e)
        return transactions

    def _parse_pdf_with_fitz(self, path: Path) -> list[Transaction]:
        """用PyMuPDF提取PDF文本解析银行流水。"""
        transactions = []
        try:
            import fitz
            doc = fitz.open(str(path))
            for page in doc:
                text = page.get_text()
                for line in text.split("\n"):
                    line = line.strip()
                    if line:
                        tx = self._parse_text_line_to_tx(line)
                        if tx:
                            transactions.append(tx)
            doc.close()
        except ImportError:
            pass
        except Exception as e:
            logger.warning("PyMuPDF解析PDF银行流水失败: %s", e)
        return transactions

    def _parse_pdf_with_ocr(self, path: Path) -> list[Transaction]:
        """扫描件PDF通过OCR识别后解析。"""
        transactions = []
        try:
            from app.services.document_service import DocumentService
            svc = DocumentService()
            import asyncio
            try:
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    import concurrent.futures
                    with concurrent.futures.ThreadPoolExecutor() as pool:
                        text = pool.submit(asyncio.run, svc.extract_text(str(path))).result()
                else:
                    text = loop.run_until_complete(svc.extract_text(str(path)))
            except RuntimeError:
                text = asyncio.run(svc.extract_text(str(path)))
            if text:
                transactions = self._parse_text_to_transactions(text)
        except Exception as e:
            logger.warning("OCR解析PDF银行流水失败: %s", e)
        return transactions

    def _parse_image_with_ocr(self, path: Path) -> list[Transaction]:
        """图片通过OCR识别后解析银行流水。"""
        transactions = []
        try:
            from app.services.document_service import DocumentService
            svc = DocumentService()
            import asyncio
            try:
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    import concurrent.futures
                    with concurrent.futures.ThreadPoolExecutor() as pool:
                        text = pool.submit(asyncio.run, svc.extract_text(str(path))).result()
                else:
                    text = loop.run_until_complete(svc.extract_text(str(path)))
            except RuntimeError:
                text = asyncio.run(svc.extract_text(str(path)))
            if text:
                transactions = self._parse_text_to_transactions(text)
        except Exception as e:
            logger.warning("OCR解析图片银行流水失败: %s", e)
        return transactions

    def _parse_text_to_transactions(self, text: str) -> list[Transaction]:
        """从OCR/纯文本中逐行解析交易记录。"""
        transactions = []
        lines = text.split("\n")
        for line in lines:
            line = line.strip()
            if not line:
                continue
            tx = self._parse_text_line_to_tx(line)
            if tx:
                transactions.append(tx)
        return transactions

    def _extract_date_from_line(self, line: str) -> tuple[str, re.Match | None]:
        date_patterns = [
            r"(\d{4}[-/]\d{1,2}[-/]\d{1,2})",
            r"(\d{4}年\d{1,2}月\d{1,2}日)",
        ]
        for pat in date_patterns:
            m = re.search(pat, line)
            if m:
                raw_date = m.group(1)
                raw_date = raw_date.replace("年", "-").replace("月", "-").replace("日", "").replace("/", "-")
                parts = raw_date.split("-")
                if len(parts) == 3:
                    trade_date = f"{parts[0]}-{int(parts[1]):02d}-{int(parts[2]):02d}"
                    return trade_date, m
        return "", None

    def _extract_amounts_from_line(self, line: str, date_match: re.Match | None) -> tuple[float, float, float]:
        amount_pattern = r"([\d,]+\.?\d*)"
        line_for_amounts = line
        if date_match:
            line_for_amounts = line[date_match.end():]
        amounts = re.findall(amount_pattern, line_for_amounts.replace("￥", "").replace("¥", ""))
        if not amounts:
            return 0.0, 0.0, 0.0
        float_amounts = []
        for a in amounts:
            try:
                float_amounts.append(float(a.replace(",", "")))
            except ValueError:
                pass
        _debit, _credit, _balance = 0.0, 0.0, 0.0
        if len(float_amounts) >= 3:
            return self._determine_debit_credit_3(line, float_amounts)
        elif len(float_amounts) == 2:
            return self._determine_debit_credit_2(line, float_amounts)
        elif len(float_amounts) == 1:
            return self._determine_debit_credit_1(line, float_amounts)
        return 0.0, 0.0, 0.0

    def _determine_debit_credit_3(self, line: str, float_amounts: list[float]) -> tuple[float, float, float]:
        debit = float_amounts[-3]
        credit = float_amounts[-2]
        balance = float_amounts[-1]
        has_debit_kw = self._looks_like_debit(line, float_amounts[-3])
        has_credit_kw = self._looks_like_credit(line, float_amounts[-2])
        if has_debit_kw and not has_credit_kw:
            credit = 0.0
        elif has_credit_kw and not has_debit_kw:
            debit = 0.0
        elif not has_debit_kw and not has_credit_kw:
            en_debit = bool(re.search(r"debit|withdraw|outflow|payment|transfer out|支出|借方", line, re.I))
            en_credit = bool(re.search(r"credit|deposit|inflow|salary|income|transfer in|收入|贷方", line, re.I))
            if en_debit and not en_credit:
                credit = 0.0
            elif en_credit and not en_debit:
                debit = 0.0
        return debit, credit, balance

    def _determine_debit_credit_2(self, line: str, float_amounts: list[float]) -> tuple[float, float, float]:
        cn_debit = bool(re.search(r"支出|借方|付|转[-出]|支取|提现|取现", line))
        cn_credit = bool(re.search(r"收入|贷方|收|转[入]|存入|工资|报销", line))
        en_debit = bool(re.search(r"debit|withdraw|outflow|payment|transfer out|card|repay", line, re.I))
        en_credit = bool(re.search(r"credit|deposit|inflow|salary|income|transfer in|reimburs", line, re.I))
        if cn_debit or en_debit:
            return float_amounts[0], 0.0, float_amounts[1]
        elif cn_credit or en_credit:
            return 0.0, float_amounts[0], float_amounts[1]
        else:
            return float_amounts[0], 0.0, float_amounts[1]

    def _determine_debit_credit_1(self, line: str, float_amounts: list[float]) -> tuple[float, float, float]:
        val = float_amounts[0]
        if re.search(r"支出|借|付|转[-出]|支取|debit|withdraw|payment", line, re.I):
            return val, 0.0, 0.0
        elif re.search(r"收入|贷|收|转[入]|存入|credit|deposit|salary|income", line, re.I):
            return 0.0, val, 0.0
        return 0.0, 0.0, 0.0

    def _extract_summary_from_line(self, line: str) -> str:
        cn_match = re.search(r"[\u4e00-\u9fff][\u4e00-\u9fff\w]{2,}", line)
        if cn_match:
            return cn_match.group(0)[:100]
        en_match = re.search(r"[A-Za-z]{3,}(?:\s+[A-Za-z]+){0,5}", line)
        if en_match:
            return en_match.group(0)[:100]
        return ""

    def _extract_counterparty_from_line(self, line: str) -> str:
        cp_match = re.search(r"(?:对方|收款|付款|向|给)([\u4e00-\u9fff]{2,10})(?:公司|账户|户名)?", line)
        if cp_match:
            return cp_match.group(1)
        return ""

    def _parse_text_line_to_tx(self, line: str) -> Transaction | None:
        """从单行文本解析交易记录（支持常见银行对账单格式）。"""
        trade_date, date_match = self._extract_date_from_line(line)
        if not trade_date:
            return None
        debit, credit, balance = self._extract_amounts_from_line(line, date_match)
        if debit == 0.0 and credit == 0.0:
            return None
        summary = self._extract_summary_from_line(line)
        cp_name = self._extract_counterparty_from_line(line)
        tx_id = f"ocr-{trade_date}-{len(line)}"
        is_cash = any(kw in line for kw in ["现金", "现取", "现存", "ATM", "atm", "取现", "存现"])
        return Transaction(
            tx_id=tx_id,
            trade_date=trade_date,
            debit_amount=debit,
            credit_amount=credit,
            balance=balance,
            counterparty_name=cp_name,
            summary=summary,
            is_cash=is_cash,
        )

    def _looks_like_debit(self, line: str, val: float) -> bool:
        return any(kw in line for kw in ["支出", "借方", "付", "转出", "支取", "借"])

    def _looks_like_credit(self, line: str, val: float) -> bool:
        return any(kw in line for kw in ["收入", "贷方", "收", "转入", "存入", "贷"])

    def analyze(self, transactions: list[dict] | list[Transaction], account_name: str = "", account_number: str = "") -> BankFlowAnalysisResult:
        """执行完整的银行流水分析。"""
        tx_list = []
        for t in transactions:
            if isinstance(t, Transaction):
                tx_list.append(t)
            elif isinstance(t, dict):
                debit = 0.0
                credit = 0.0
                if "debit_amount" in t or "debit" in t or "outflow" in t:
                    debit = float(t.get("debit_amount", t.get("debit", t.get("outflow", 0))) or 0)
                if "credit_amount" in t or "credit" in t or "inflow" in t:
                    credit = float(t.get("credit_amount", t.get("credit", t.get("inflow", 0))) or 0)
                if debit == 0 and credit == 0 and "amount" in t:
                    amount = float(t.get("amount", 0) or 0)
                    direction = str(t.get("direction", "")).lower()
                    if direction in ("out", "outflow", "debit", "支出", "付", "借"):
                        debit = amount
                    else:
                        credit = amount

                is_cash = bool(t.get("is_cash", False))
                summary = str(t.get("summary", t.get("memo", t.get("description", ""))))
                summary_lower = summary.lower()
                if not is_cash:
                    is_cash = any(kw in summary or kw.lower() in summary_lower for kw in self.CASH_KEYWORDS)

                cp_name = str(t.get("counterparty_name", t.get("cp_name", t.get("counterparty", ""))))

                tx_list.append(Transaction(
                    tx_id=str(t.get("tx_id", t.get("id", ""))),
                    trade_date=str(t.get("trade_date", t.get("date", ""))),
                    trade_time=str(t.get("trade_time", t.get("time", ""))),
                    debit_amount=debit,
                    credit_amount=credit,
                    balance=float(t.get("balance", 0) or 0),
                    counterparty_account=str(t.get("counterparty_account", t.get("cp_account", ""))),
                    counterparty_name=cp_name,
                    counterparty_bank=str(t.get("counterparty_bank", t.get("cp_bank", ""))),
                    summary=summary,
                    voucher_no=str(t.get("voucher_no", t.get("voucher", ""))),
                    channel=str(t.get("channel", "")),
                    is_cash=is_cash,
                ))

        tx_list.sort(key=lambda x: x.trade_date)
        result = BankFlowAnalysisResult(
            account_name=account_name,
            account_number=account_number,
            total_transactions=len(tx_list),
            parsed_transactions=tx_list,
        )

        if not tx_list:
            result.risk_summary = {"risk_level": "无数据", "risk_score": 0, "anomaly_count": 0}
            return result

        self._calc_stats(tx_list, result)
        self._detect_large_integer_tx(tx_list, result)
        self._detect_split_tx(tx_list, result)
        self._detect_frequent_small_tx(tx_list, result)
        self._detect_quick_in_out(tx_list, result)
        self._detect_abnormal_time_tx(tx_list, result)
        self._detect_cash_tx(tx_list, result)
        self._detect_keyword_tx(tx_list, result)
        self._detect_round_number_periodic(tx_list, result)
        self._detect_counterparty_concentration(tx_list, result)
        self._calc_counterparty_stats(tx_list, result)
        self._calc_monthly_flow(tx_list, result)

        total_risk = sum(a.risk_score for a in result.anomalies)
        if total_risk >= 50:
            risk_level = "高风险"
        elif total_risk >= 25:
            risk_level = "中风险"
        elif total_risk >= 10:
            risk_level = "低风险"
        else:
            risk_level = "正常"

        result.risk_summary = {
            "risk_level": risk_level,
            "risk_score": total_risk,
            "anomaly_count": len(result.anomalies),
            "suspicious_amount": round(sum(a.related_amount for a in result.anomalies), 2),
        }
        return result

    def _calc_stats(self, txs: list[Transaction], result: BankFlowAnalysisResult):
        result.total_inflow = round(sum(t.credit_amount for t in txs), 2)
        result.total_outflow = round(sum(t.debit_amount for t in txs), 2)
        result.net_flow = round(result.total_inflow - result.total_outflow, 2)
        dates = [t.trade_date for t in txs if t.trade_date]
        if dates:
            result.date_range = (min(dates), max(dates))
        if txs:
            if txs[0].balance > 0:
                result.opening_balance = txs[0].balance
            elif txs[-1].balance > 0:
                result.closing_balance = txs[-1].balance
            for t in txs:
                if t.balance > 0:
                    result.closing_balance = t.balance
                    break
            for t in reversed(txs):
                if t.balance > 0:
                    result.closing_balance = t.balance
                    break

    def _detect_large_integer_tx(self, txs: list[Transaction], result: BankFlowAnalysisResult):
        """大额整数交易检测。"""
        suspicious = []
        for t in txs:
            amt = max(t.debit_amount, t.credit_amount)
            if amt >= self.LARGE_AMOUNT_THRESHOLD and amt % 10000 == 0:
                suspicious.append(t)
        if suspicious:
            total_amt = sum(max(t.debit_amount, t.credit_amount) for t in suspicious)
            result.anomalies.append(Anomaly(
                anomaly_type="large_integer",
                severity="重要",
                title="大额整数交易",
                description=f"发现{len(suspicious)}笔大额整数交易(≥20万元且为万元整数倍)，合计{total_amt:,.2f}元，需核实交易背景真实性",
                tx_ids=[t.tx_id for t in suspicious],
                evidence={"count": len(suspicious), "amount": round(total_amt, 2)},
                risk_score=min(20, len(suspicious) * 3),
                related_amount=total_amt,
            ))

    def _detect_split_tx(self, txs: list[Transaction], result: BankFlowAnalysisResult):
        """拆分交易检测(化整为零)。"""
        by_cp = defaultdict(list)
        for t in txs:
            key = t.counterparty_name or t.counterparty_account or "unknown"
            if max(t.debit_amount, t.credit_amount) > 0 and max(t.debit_amount, t.credit_amount) < self.LARGE_AMOUNT_THRESHOLD:
                by_cp[key].append(t)

        for cp, cptxs in by_cp.items():
            if len(cptxs) < 3:
                continue
            amounts = [max(t.debit_amount, t.credit_amount) for t in cptxs]
            total = sum(amounts)
            if total >= self.LARGE_AMOUNT_THRESHOLD:
                avg_amt = total / len(amounts)
                similar = all(abs(a - avg_amt) / avg_amt < self.SPLIT_TX_SIMILAR_AMOUNT_RATIO for a in amounts if avg_amt > 0)
                if similar or len(cptxs) >= 5:
                    result.anomalies.append(Anomaly(
                        anomaly_type="split_transaction",
                        severity="重要",
                        title="疑似拆分交易(化整为零)",
                        description=f"对手方「{cp}」短期内发生{len(cptxs)}笔相近金额交易，合计{total:,.2f}元，疑似拆分以规避大额交易监控",
                        tx_ids=[t.tx_id for t in cptxs],
                        evidence={"counterparty": cp, "count": len(cptxs), "total_amount": round(total, 2)},
                        risk_score=15,
                        related_amount=total,
                    ))

    def _detect_frequent_small_tx(self, txs: list[Transaction], result: BankFlowAnalysisResult):
        """频繁小额交易(蚂蚁搬家)。"""
        date_txs = defaultdict(list)
        for t in txs:
            if max(t.debit_amount, t.credit_amount) <= self.SMALL_AMOUNT_THRESHOLD and max(t.debit_amount, t.credit_amount) > 0:
                date_txs[t.trade_date].append(t)
        hot_dates = {d: ts for d, ts in date_txs.items() if len(ts) >= self.FREQUENT_TX_COUNT}
        if hot_dates:
            all_tx = [t for ts in hot_dates.values() for t in ts]
            total_amt = sum(max(t.debit_amount, t.credit_amount) for t in all_tx)
            result.anomalies.append(Anomaly(
                anomaly_type="ant_moving",
                severity="一般",
                title="频繁小额交易(蚂蚁搬家)",
                description=f"发现{len(hot_dates)}天内单日小额交易≥{self.FREQUENT_TX_COUNT}笔，疑似蚂蚁搬家式资金转移",
                tx_ids=[t.tx_id for t in all_tx],
                evidence={"hot_dates": list(hot_dates.keys())[:10], "total_txs": len(all_tx)},
                risk_score=8,
                related_amount=total_amt,
            ))

    def _detect_quick_in_out(self, txs: list[Transaction], result: BankFlowAnalysisResult):
        """快进快出检测(资金停留时间短)。"""
        for i in range(len(txs) - 1):
            t_in = txs[i]
            t_out = txs[i + 1]
            if t_in.credit_amount > 0 and t_out.debit_amount > 0:
                amt_in = t_in.credit_amount
                amt_out = t_out.debit_amount
                if abs(amt_in - amt_out) / max(amt_in, amt_out) < 0.05 and amt_in >= self.SMALL_AMOUNT_THRESHOLD:
                    result.anomalies.append(Anomaly(
                        anomaly_type="quick_in_out",
                        severity="重要",
                        title="资金快进快出",
                        description=f"{t_in.trade_date}入账{amt_in:,.2f}元后迅速转出{amt_out:,.2f}元，疑似过账/走账",
                        tx_ids=[t_in.tx_id, t_out.tx_id],
                        evidence={"in": amt_in, "out": amt_out, "date": t_in.trade_date},
                        risk_score=10,
                        related_amount=max(amt_in, amt_out),
                    ))

    def _detect_abnormal_time_tx(self, txs: list[Transaction], result: BankFlowAnalysisResult):
        """非工作时间交易检测。"""
        night_tx = []
        weekend_tx = []
        for t in txs:
            if t.trade_time:
                try:
                    h = int(t.trade_time.split(":")[0])
                    if h < 7 or h >= 22:
                        night_tx.append(t)
                except Exception:
                    pass
            if t.trade_date:
                try:
                    dt = datetime.strptime(t.trade_date[:10], "%Y-%m-%d")
                    if dt.weekday() >= 5:
                        weekend_tx.append(t)
                except Exception:
                    pass
        if len(night_tx) >= 3:
            total = sum(max(t.debit_amount, t.credit_amount) for t in night_tx)
            result.anomalies.append(Anomaly(
                anomaly_type="night_tx",
                severity="一般",
                title="夜间/凌晨交易",
                description=f"发现{len(night_tx)}笔深夜(22:00-7:00)交易，合计{total:,.2f}元",
                tx_ids=[t.tx_id for t in night_tx[:30]],
                evidence={"count": len(night_tx), "amount": round(total, 2)},
                risk_score=6,
                related_amount=total,
            ))

    def _detect_cash_tx(self, txs: list[Transaction], result: BankFlowAnalysisResult):
        """大额现金交易检测。"""
        cash_tx = [t for t in txs if t.is_cash and max(t.debit_amount, t.credit_amount) >= 50000]
        if cash_tx:
            total = sum(max(t.debit_amount, t.credit_amount) for t in cash_tx)
            result.anomalies.append(Anomaly(
                anomaly_type="large_cash",
                severity="重要",
                title="大额现金存取",
                description=f"发现{len(cash_tx)}笔大额现金存取(≥5万元)，合计{total:,.2f}元，需核实现金来源和去向",
                tx_ids=[t.tx_id for t in cash_tx],
                evidence={"count": len(cash_tx), "amount": round(total, 2)},
                risk_score=10,
                related_amount=total,
            ))

    def _detect_keyword_tx(self, txs: list[Transaction], result: BankFlowAnalysisResult):
        """敏感关键词交易检测。"""
        kw_txs = defaultdict(list)
        for t in txs:
            for kw in self.SUSPICIOUS_KEYWORDS:
                if kw in t.summary:
                    kw_txs[kw].append(t)
        for kw, ktxs in kw_txs.items():
            total = sum(max(t.debit_amount, t.credit_amount) for t in ktxs)
            if len(ktxs) >= 2 or total >= 50000:
                result.anomalies.append(Anomaly(
                    anomaly_type="keyword_tx",
                    severity="一般",
                    title=f"摘要含敏感关键词「{kw}」",
                    description=f"发现{len(ktxs)}笔交易摘要含「{kw}」，合计{total:,.2f}元，建议关注",
                    tx_ids=[t.tx_id for t in ktxs[:30]],
                    evidence={"keyword": kw, "count": len(ktxs), "amount": round(total, 2)},
                    risk_score=5,
                    related_amount=total,
                ))

    def _detect_round_number_periodic(self, txs: list[Transaction], result: BankFlowAnalysisResult):
        """固定金额周期性交易检测(如利息、好处费分期)。"""
        amount_day = defaultdict(set)
        for t in txs:
            amt = max(t.debit_amount, t.credit_amount)
            if 1000 <= amt <= 500000 and amt % 100 == 0:
                amount_day[amt].add(t.trade_date[:10] if t.trade_date else "")
        periodic = {amt: days for amt, days in amount_day.items() if len(days) >= 3}
        for amt, days in periodic.items():
            sorted_days = sorted(days)
            intervals = []
            for i in range(1, len(sorted_days)):
                try:
                    d1 = datetime.strptime(sorted_days[i-1], "%Y-%m-%d")
                    d2 = datetime.strptime(sorted_days[i], "%Y-%m-%d")
                    intervals.append((d2 - d1).days)
                except Exception:
                    pass
            if intervals:
                avg_int = sum(intervals) / len(intervals)
                regular = all(abs(i - avg_int) <= 3 for i in intervals)
                if regular and 25 <= avg_int <= 35:
                    txs_found = [t for t in txs if abs(max(t.debit_amount, t.credit_amount) - amt) < 0.01]
                    result.anomalies.append(Anomaly(
                        anomaly_type="periodic_payment",
                        severity="一般",
                        title=f"固定金额周期性交易(月付{amt:,.0f}元)",
                        description=f"发现{len(days)}笔金额为{amt:,.2f}元的交易按月定期支付，平均间隔{avg_int:.0f}天，疑似固定费用/月供/好处费",
                        tx_ids=[t.tx_id for t in txs_found],
                        evidence={"amount": amt, "interval_days": round(avg_int), "count": len(days)},
                        risk_score=7,
                        related_amount=amt * len(days),
                    ))

    def _detect_counterparty_concentration(self, txs: list[Transaction], result: BankFlowAnalysisResult):
        """对手方集中度检测。"""
        cp_total = defaultdict(float)
        cp_count = defaultdict(int)
        total_out = 0.0
        for t in txs:
            if t.debit_amount > 0:
                key = t.counterparty_name or t.counterparty_account or "未知"
                cp_total[key] += t.debit_amount
                cp_count[key] += 1
                total_out += t.debit_amount
        if total_out > 0:
            for cp, amt in sorted(cp_total.items(), key=lambda x: -x[1]):
                ratio = amt / total_out
                if ratio > 0.5 and amt >= self.LARGE_AMOUNT_THRESHOLD:
                    result.anomalies.append(Anomaly(
                        anomaly_type="counterparty_concentration",
                        severity="一般",
                        title="资金对手方高度集中",
                        description=f"对手方「{cp}」支出占比达{ratio*100:.1f}%({amt:,.2f}元)，资金流向高度集中",
                        tx_ids=[],
                        evidence={"counterparty": cp, "amount": round(amt, 2), "ratio": round(ratio, 4)},
                        risk_score=8,
                        related_amount=amt,
                    ))

    def _calc_counterparty_stats(self, txs: list[Transaction], result: BankFlowAnalysisResult):
        cp_in = defaultdict(float)
        cp_out = defaultdict(float)
        cp_count = defaultdict(int)
        for t in txs:
            key = t.counterparty_name or t.counterparty_account or "未知"
            if t.credit_amount > 0:
                cp_in[key] += t.credit_amount
            if t.debit_amount > 0:
                cp_out[key] += t.debit_amount
            cp_count[key] += 1
        top_cps = []
        for cp in sorted(cp_count.keys(), key=lambda k: cp_in[k] + cp_out[k], reverse=True)[:20]:
            top_cps.append({
                "name": cp,
                "inflow": round(cp_in[cp], 2),
                "outflow": round(cp_out[cp], 2),
                "total": round(cp_in[cp] + cp_out[cp], 2),
                "count": cp_count[cp],
            })
        result.counterparty_stats = {"top": top_cps, "total_counterparties": len(cp_count)}

    def _calc_monthly_flow(self, txs: list[Transaction], result: BankFlowAnalysisResult):
        monthly = defaultdict(lambda: {"inflow": 0.0, "outflow": 0.0, "count": 0})
        for t in txs:
            if not t.trade_date or len(t.trade_date) < 7:
                continue
            month = t.trade_date[:7]
            monthly[month]["inflow"] += t.credit_amount
            monthly[month]["outflow"] += t.debit_amount
            monthly[month]["count"] += 1
        for m in sorted(monthly.keys()):
            result.monthly_flow.append({
                "month": m,
                "inflow": round(monthly[m]["inflow"], 2),
                "outflow": round(monthly[m]["outflow"], 2),
                "net": round(monthly[m]["inflow"] - monthly[m]["outflow"], 2),
                "count": monthly[m]["count"],
            })


def transaction_to_dict(tx: Transaction) -> dict:
    amount = tx.credit_amount - tx.debit_amount
    direction = "收入" if tx.credit_amount > 0 else "支出"
    return {
        "id": tx.tx_id,
        "date": tx.trade_date,
        "time": tx.trade_time,
        "description": tx.summary,
        "counterparty": tx.counterparty_name,
        "counterparty_account": tx.counterparty_account,
        "counterparty_bank": tx.counterparty_bank,
        "debit": round(tx.debit_amount, 2),
        "credit": round(tx.credit_amount, 2),
        "amount": round(amount, 2),
        "balance": round(tx.balance, 2),
        "direction": direction,
        "channel": tx.channel,
        "voucher_no": tx.voucher_no,
        "is_cash": tx.is_cash,
    }


def result_to_dict(result: BankFlowAnalysisResult) -> dict:
    tx_map = {tx.tx_id: tx for tx in result.parsed_transactions}
    anomalies = []
    anomaly_tx_ids = set()
    for a in result.anomalies:
        related_txs = []
        for tid in a.tx_ids[:50]:
            if tid in tx_map:
                related_txs.append(transaction_to_dict(tx_map[tid]))
                anomaly_tx_ids.add(tid)
        anomalies.append({
            "type": a.anomaly_type,
            "severity": a.severity,
            "title": a.title,
            "description": a.description,
            "tx_ids": a.tx_ids[:50],
            "transactions": related_txs,
            "evidence": a.evidence,
            "risk_score": a.risk_score,
            "related_amount": round(a.related_amount, 2),
        })
    transactions = [transaction_to_dict(tx) for tx in result.parsed_transactions]
    for t in transactions:
        t["is_anomaly"] = t["id"] in anomaly_tx_ids

    return {
        "account_name": result.account_name,
        "account_number": result.account_number,
        "total_transactions": result.total_transactions,
        "total_inflow": result.total_inflow,
        "total_outflow": result.total_outflow,
        "net_flow": result.net_flow,
        "opening_balance": result.opening_balance,
        "closing_balance": result.closing_balance,
        "date_range": list(result.date_range),
        "risk_summary": result.risk_summary,
        "anomalies": anomalies,
        "transactions": transactions,
        "counterparty_stats": result.counterparty_stats,
        "monthly_flow": result.monthly_flow,
        "fund_chains": result.fund_chains,
    }


_analyzer_instance: BankFlowAnalyzer | None = None


def get_bank_flow_analyzer() -> BankFlowAnalyzer:
    global _analyzer_instance
    if _analyzer_instance is None:
        _analyzer_instance = BankFlowAnalyzer()
    return _analyzer_instance
