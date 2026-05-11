"""
快速功能测试脚本
"""

import asyncio
import httpx


async def quick_test():
    """快速测试核心功能"""
    base_url = "http://localhost:8080"
    client = httpx.AsyncClient(timeout=10.0)

    print("=" * 60)
    print("快速功能测试")
    print("=" * 60)

    # 1. 健康检查
    print("\n1. 健康检查...")
    try:
        response = await client.get(f"{base_url}/api/v1/system/health")
        print(f"   状态: {response.status_code}")
        if response.status_code == 200:
            print("   [PASS] 系统健康")
        else:
            print(f"   [FAIL] {response.text[:100]}")
    except Exception as e:
        print(f"   [FAIL] 异常: {str(e)[:100]}")

    # 2. 用户注册
    print("\n2. 用户注册...")
    try:
        response = await client.post(
            f"{base_url}/api/v1/auth/register",
            json={
                "username": "testuser_quick",
                "email": "testuser_quick@test.com",
                "password": "TestPass123!",
                "full_name": "Quick Test User",
            },
        )
        print(f"   状态: {response.status_code}")
        if response.status_code in [200, 201]:
            print("   [PASS] 注册成功")
        elif response.status_code == 400:
            print("   [PASS] 用户已存在")
        else:
            print(f"   [FAIL] {response.text[:100]}")
    except Exception as e:
        print(f"   [FAIL] 异常: {str(e)[:100]}")

    # 3. 用户登录
    print("\n3. 用户登录...")
    token = None
    try:
        response = await client.post(
            f"{base_url}/api/v1/auth/login",
            json={"username": "testuser_quick", "password": "TestPass123!"},
        )
        print(f"   状态: {response.status_code}")
        if response.status_code == 200:
            data = response.json()
            token = data.get("access_token")
            print(f"   [PASS] 登录成功，Token长度: {len(token) if token else 0}")
        else:
            print(f"   [FAIL] {response.text[:100]}")
    except Exception as e:
        print(f"   [FAIL] 异常: {str(e)[:100]}")

    if not token:
        print("\n无法继续测试，需要登录Token")
        await client.aclose()
        return

    headers = {"Authorization": f"Bearer {token}"}

    # 4. 创建审计项目
    print("\n4. 创建审计项目...")
    try:
        response = await client.post(
            f"{base_url}/api/v1/audit/projects",
            headers=headers,
            json={
                "name": "快速测试项目",
                "description": "Quick test project",
                "audit_type": "财务审计",
                "audit_year": 2024,
            },
        )
        print(f"   状态: {response.status_code}")
        if response.status_code in [200, 201]:
            print("   [PASS] 项目创建成功")
        else:
            print(f"   [FAIL] {response.text[:100]}")
    except Exception as e:
        print(f"   [FAIL] 异常: {str(e)[:100]}")

    # 5. 获取项目列表
    print("\n5. 获取项目列表...")
    try:
        response = await client.get(f"{base_url}/api/v1/audit/projects", headers=headers)
        print(f"   状态: {response.status_code}")
        if response.status_code == 200:
            data = response.json()
            projects = data if isinstance(data, list) else data.get("items", [])
            print(f"   [PASS] 项目数量: {len(projects)}")
        else:
            print(f"   [FAIL] {response.text[:100]}")
    except Exception as e:
        print(f"   [FAIL] 异常: {str(e)[:100]}")

    # 6. AI对话
    print("\n6. AI对话...")
    try:
        response = await client.post(
            f"{base_url}/api/v1/ai-assistant/chat",
            headers=headers,
            json={"query": "什么是审计?", "context": {}},
        )
        print(f"   状态: {response.status_code}")
        if response.status_code == 200:
            print("   [PASS] AI对话成功")
        else:
            print(f"   [FAIL] {response.text[:100]}")
    except Exception as e:
        print(f"   [FAIL] 异常: {str(e)[:100]}")

    # 7. 知识库搜索
    print("\n7. 知识库搜索...")
    try:
        response = await client.get(
            f"{base_url}/api/v1/knowledge/search",
            headers=headers,
            params={"query": "审计程序", "limit": 5},
        )
        print(f"   状态: {response.status_code}")
        if response.status_code == 200:
            print("   [PASS] 知识库搜索成功")
        else:
            print(f"   [FAIL] {response.text[:100]}")
    except Exception as e:
        print(f"   [FAIL] 异常: {str(e)[:100]}")

    print("\n" + "=" * 60)
    print("快速测试完成")
    print("=" * 60)

    await client.aclose()


if __name__ == "__main__":
    asyncio.run(quick_test())
