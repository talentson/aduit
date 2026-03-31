import re
from typing import List, Dict, Any

def truncate_text(text: str, max_length: int = 100, suffix: str = "...") -> str:
    """截断文本"""
    if len(text) <= max_length:
        return text
    return text[: max_length - len(suffix)] + suffix

def extract_amounts(text: str) -> List[Dict[str, Any]]:
    """提取文本中的金额"""
    patterns = [
        r"(\d+(?:,\d{3})*(?:\.\d{1,2})?)\s*(万元|元|亿)",
        r"(¥|￥)\s*(\d+(?:,\d{3})*(?:\.\d{1,2}))",
        r"人民币\s*(\d+(?:,\d{3})*(?:\.\d{1,2})?)\s*(万元|元|亿)?",
    ]

    amounts = []
    for pattern in patterns:
        for match in re.finditer(pattern, text):
            amount_str = match.group(1).replace(",", "")
            try:
                amount = float(amount_str)
                unit = match.group(2) if len(match.groups()) > 1 else "元"
                if "万" in unit:
                    amount *= 10000
                elif "亿" in unit:
                    amount *= 100000000

                amounts.append(
                    {
                        "original": match.group(0),
                        "amount": amount,
                        "unit": unit,
                        "position": match.start(),
                        "context": text[max(0, match.start() - 50) : match.end() + 50],
                    }
                )
            except ValueError:
                continue

    return amounts

def extract_dates(text: str) -> List[Dict[str, Any]]:
    """提取文本中的日期"""
    patterns = [
        r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日?",
        r"(\d{4})[-/年](\d{1,2})[-/月](\d{1,2})",
        r"(\d{1,2})\s*月\s*(\d{1,2})\s*日",
    ]

    dates = []
    for pattern in patterns:
        for match in re.finditer(pattern, text):
            dates.append(
                {
                    "original": match.group(0),
                    "position": match.start(),
                    "context": text[max(0, match.start() - 30) : match.end() + 30],
                }
            )

    return dates

def split_text_into_chunks(text: str, chunk_size: int = 1000, overlap: int = 100) -> List[str]:
    """将文本分割成块"""
    chunks = []
    start = 0
    text_length = len(text)

    while start < text_length:
        end = min(start + chunk_size, text_length)
        if end >= text_length:
            chunks.append(text[start:])
            break
        # 找到最近的句子结束符
        end_pos = text.rfind(".", start, end)
        if end_pos != -1:
            end = end_pos + 1
        chunks.append(text[start:end])
        # 确保start始终前进，避免无限循环
        start = max(start + 1, end - overlap)

    return chunks

def validate_email(email: str) -> bool:
    """验证邮箱格式"""
    pattern = r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$"
    return re.match(pattern, email) is not None

def validate_phone(phone: str) -> bool:
    """验证手机号格式"""
    pattern = r"^1[3-9]\d{9}$"
    return re.match(pattern, phone) is not None