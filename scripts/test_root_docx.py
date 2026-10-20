import sys

sys.path.insert(0, '.')
from pathlib import Path

from docx import Document

root = Path(r'D:\新建文件夹')
for p in root.iterdir():
    if p.is_file() and p.suffix.lower() == '.docx':
        print(f'Testing: {p.name}')
        print(f'  exists: {p.exists()}')
        try:
            doc = Document(str(p))
            text = '\n'.join(par.text.strip() for par in doc.paragraphs if par.text.strip())
            print(f'  text length: {len(text)}')
            print(f'  first 200: {text[:200]}')
            print()
        except Exception as e:
            print(f'  ERROR: {type(e).__name__}: {e}')
            import traceback
            traceback.print_exc()
            print()
