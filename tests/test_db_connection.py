import asyncio
from app.database import AsyncSessionLocal

async def test_db():
    print('数据库连接模块导入成功')
    try:
        async with AsyncSessionLocal() as session:
            print('数据库连接成功')
    except Exception as e:
        print(f'数据库连接失败: {e}')

if __name__ == '__main__':
    asyncio.run(test_db())
