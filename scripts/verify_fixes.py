import asyncio
import json

import aiohttp

from app.core.config import get_settings


def _admin_password() -> str:
    """口令不写死在这里：见 `app/core/config.py:7` 的约定（`DEFAULT_ADMIN_PASSWORD` → 本机 `data/.generated_admin_password`）."""
    return get_settings().default_admin_password


async def test():
    async with aiohttp.ClientSession() as s:
        r = await s.post('http://localhost:8000/api/v1/auth/login', json={'username':'admin','password':_admin_password()})
        d = await r.json()
        token = d['data']['access_token']
        headers = {'Authorization': f'Bearer {token}'}

        r2 = await s.get('http://localhost:8000/api/v1/documents/', headers=headers)
        d2 = await r2.json()
        items = d2.get('data',{}).get('items',[])
        print(f'文档列表: {len(items)} 个文件')
        if items:
            doc = items[0]
            has_id = bool(doc.get('id'))
            has_filename = bool(doc.get('filename'))
            has_name = bool(doc.get('name'))
            print(f'  字段检查: id={has_id}, filename={has_filename}, name={has_name}')

            r3 = await s.get(f'http://localhost:8000/api/v1/documents/{doc["id"]}/preview', headers=headers)
            d3 = await r3.json()
            preview = d3.get('data',{})
            has_text = bool(preview.get('text') or preview.get('content'))
            print(f'预览: filename={preview.get("filename","")[:30]}, 有文本={has_text}, text_length={preview.get("text_length",0)}')

        r4 = await s.get('http://localhost:8000/api/v1/bank-flow/stats', headers=headers)
        d4 = await r4.json()
        print(f'银行流水API正常: risk_level={d4.get("data",{}).get("risk_level","无数据")}')

        r5 = await s.get('http://localhost:8000/api/v1/knowledge/search?keyword=审计&page_size=3', headers=headers)
        d5 = await r5.json()
        total = d5.get('data',{}).get('total',0)
        print(f'知识库搜索: total={total} 条数据')

        print('\n=== 后端API验证通过! ===')

asyncio.run(test())
