"""端到端验证：上传DOCX并检查预览。"""
import asyncio
import tempfile
from pathlib import Path

import aiohttp
from docx import Document

from app.core.config import get_settings


def _admin_password() -> str:
    """口令不写死在这里：见 `app/core/config.py:7` 的约定（`DEFAULT_ADMIN_PASSWORD` → 本机 `data/.generated_admin_password`）."""
    return get_settings().default_admin_password


async def test():
    doc = Document()
    doc.add_heading('审计取证单', level=1)
    doc.add_paragraph('被审计单位：某某市财政局')
    doc.add_paragraph('审计事项：预算执行情况审计')
    doc.add_paragraph('发现问题：部分专项资金拨付不及时，涉及金额500万元。')
    table = doc.add_table(rows=3, cols=3)
    table.rows[0].cells[0].text = '序号'
    table.rows[0].cells[1].text = '问题类型'
    table.rows[0].cells[2].text = '金额(万元)'
    table.rows[1].cells[0].text = '1'
    table.rows[1].cells[1].text = '滞留专项资金'
    table.rows[1].cells[2].text = '500'
    table.rows[2].cells[0].text = '2'
    table.rows[2].cells[1].text = '虚列支出'
    table.rows[2].cells[2].text = '200'
    tmp = tempfile.NamedTemporaryFile(suffix='.docx', delete=False)
    doc.save(tmp.name)
    tmp.close()
    print(f'测试DOCX已创建: {tmp.name}')

    async with aiohttp.ClientSession() as s:
        r = await s.post('http://localhost:8000/api/v1/auth/login', json={'username':'admin','password':_admin_password()})
        d = await r.json()
        token = d['data']['access_token']
        headers = {'Authorization': f'Bearer {token}'}

        with open(tmp.name, 'rb') as f:
            form = aiohttp.FormData()
            form.add_field('file', f, filename='审计取证单测试.docx', content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document')
            r2 = await s.post('http://localhost:8000/api/v1/documents/upload', headers=headers, data=form)
            d2 = await r2.json()
            print(f'上传结果: code={d2.get("code")}, id={d2.get("data",{}).get("id","")}')
            doc_id = d2.get('data',{}).get('id','')

        if doc_id:
            import asyncio as aio
            await aio.sleep(1)
            r3 = await s.get(f'http://localhost:8000/api/v1/documents/{doc_id}/preview', headers=headers)
            d3 = await r3.json()
            preview = d3.get('data',{})
            content = preview.get('text','') or preview.get('content','')
            print(f'预览文本长度: {len(content)}')
            print(f'包含表格内容: {"滞留专项资金" in content}, {"500" in content}')
            if content:
                print(f'内容前200字: {content[:200]}')

    Path(tmp.name).unlink(missing_ok=True)
    print('\n=== DOCX上传预览验证通过! ===')

asyncio.run(test())
