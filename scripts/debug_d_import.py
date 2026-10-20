import os
import re
import sys

sys.path.insert(0, '.')
sys.path.insert(0, 'scripts')
from pathlib import Path

SCAN_ROOT = Path(r'D:\新建文件夹')

def extract_docx_text(path):
    from docx import Document
    doc = Document(str(path))
    parts = []
    for para in doc.paragraphs:
        if para.text.strip():
            parts.append(para.text.strip())
    for table in doc.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                parts.append(" | ".join(cells))
    return "\n".join(parts)

def clean_content(text, max_len=10000):
    text = re.sub(r"^#{1,6}\s*", "", text, flags=re.MULTILINE)
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"\*(.+?)\*", r"\1", text)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"^\s*\|.+\|\s*$", "", text, flags=re.MULTILINE)
    text = re.sub(r"^[-=]{3,}$", "", text, flags=re.MULTILINE)
    text = re.sub(r"!\[[^\]]*\]\([^)]+\)", "", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\r\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = text.strip()
    if len(text) > max_len:
        text = text[:max_len].rsplit("\n", 1)[0] + "\n...(内容过长已截断)"
    return text

def is_valid_content(text):
    bad_markers = ["转换失败", "此文件无法自动解析", "Package not found",
        "docx转换未得到文本", "该文件为扫描图片", "文件是空的", "扫描件无法提取", "需要OCR"]
    for m in bad_markers:
        if m in text:
            return False
    cleaned = re.sub(r"\s+", "", text)
    if len(cleaned) < 150:
        return False
    chinese = len(re.findall(r"[\u4e00-\u9fff]", text))
    if chinese < 80:
        return False
    if chinese / max(len(cleaned), 1) < 0.3:
        if chinese < 300:
            return False
    return True

for fn in os.listdir(SCAN_ROOT):
    p = SCAN_ROOT / fn
    if p.is_file() and p.suffix.lower() in ('.docx', '.doc'):
        print(f'\n=== Processing: {fn} ===')
        try:
            if p.suffix.lower() == '.docx':
                text = extract_docx_text(p)
            else:
                continue
            print(f'  text_len={len(text)}')
            if len(text.strip()) < 100:
                print('  SKIP: too short')
                continue
            if not is_valid_content(text):
                print('  SKIP: invalid content')
                continue
            cleaned = clean_content(text)
            print(f'  cleaned_len={len(cleaned)}')
            print('  OK!')
        except Exception as e:
            import traceback
            print(f'  ERROR: {type(e).__name__}: {e}')
            traceback.print_exc()
