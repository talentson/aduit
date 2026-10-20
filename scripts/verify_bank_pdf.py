"""验证银行流水PDF解析功能 - 用fitz创建简单测试PDF。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import tempfile

import fitz

from app.services.bank_flow_analyzer import BankFlowAnalyzer


def create_test_pdf():
    tmp = tempfile.NamedTemporaryFile(suffix='.pdf', delete=False)
    tmp_path = tmp.name
    tmp.close()

    doc = fitz.open()
    page = doc.new_page()
    text_lines = [
        "ICBC Bank Statement",
        "Account: 6222****1234",
        "",
        "Date        Description         Debit      Credit     Balance",
        "2025-01-05  Salary                       15,000.00   50,000.00",
        "2025-01-06  Transfer to Li     5,000.00              45,000.00",
        "2025-01-10  ATM Withdrawal     2,000.00              43,000.00",
        "2025-01-15  Reimbursement                  3,000.00   46,000.00",
        "2025-01-20  Credit Card        8,000.00              38,000.00",
    ]
    y = 70
    for line in text_lines:
        page.insert_text((50, y), line, fontsize=10)
        y += 20
    doc.save(tmp_path)
    doc.close()
    return tmp_path

pdf_path = create_test_pdf()
print(f'测试PDF创建: {pdf_path}')

analyzer = BankFlowAnalyzer()
try:
    txs = analyzer.parse_pdf(pdf_path)
    print(f'解析到 {len(txs)} 笔交易')
    for tx in txs:
        print(f'  date={tx.trade_date} debit={tx.debit_amount} credit={tx.credit_amount} balance={tx.balance} summary={tx.summary[:30]}')
    print(f'\n=== 银行流水PDF解析验证完成 (解析到{len(txs)}笔交易) ===')
except Exception as e:
    print(f'PDF解析异常: {e}')
    import traceback

    traceback.print_exc()
finally:
    Path(pdf_path).unlink(missing_ok=True)
