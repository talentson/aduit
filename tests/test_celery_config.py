#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Celery 配置测试脚本
验证所有组件是否正确配置
"""

import sys
import os
import io

# 设置标准输出编码为UTF-8
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

# 设置Python路径
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

os.chdir(PROJECT_ROOT)

# 加载环境变量
from dotenv import load_dotenv
load_dotenv()

print("=" * 60)
print("Celery 分布式任务调度系统 - 配置测试")
print("=" * 60)

# 1. 测试Celery应用加载
print("\n[1] 测试Celery应用加载...")
try:
    from app.tasks.celery_app import celery_app
    print("✅ Celery应用加载成功")
    print(f"   - 应用名称: {celery_app.main}")
    print(f"   - Broker: {celery_app.conf.broker_url}")
    print(f"   - Backend: {celery_app.conf.result_backend}")
except Exception as e:
    print(f"❌ Celery应用加载失败: {e}")
    sys.exit(1)

# 2. 测试任务注册
print("\n[2] 测试任务注册...")
try:
    registered_tasks = [task for task in celery_app.tasks.keys() if not task.startswith('celery.')]
    print(f"✅ 已注册 {len(registered_tasks)} 个任务:")
    for task in registered_tasks:
        print(f"   - {task}")
except Exception as e:
    print(f"❌ 任务注册检查失败: {e}")

# 3. 测试队列配置
print("\n[3] 测试队列配置...")
try:
    queues = celery_app.conf.task_queues
    print(f"✅ 已配置 {len(queues)} 个队列:")
    for queue in queues:
        print(f"   - {queue.name} (routing_key: {queue.routing_key})")
except Exception as e:
    print(f"❌ 队列配置检查失败: {e}")

# 4. 测试任务模块导入
print("\n[4] 测试任务模块导入...")
modules = [
    ("app.tasks.audit_tasks", "审计任务"),
    ("app.tasks.report_tasks", "报告任务"),
    ("app.tasks.index_tasks", "索引任务"),
    ("app.tasks.document_tasks", "文档任务"),
]

for module_name, desc in modules:
    try:
        __import__(module_name)
        print(f"✅ {desc}模块导入成功")
    except Exception as e:
        print(f"❌ {desc}模块导入失败: {e}")

# 5. 测试任务调度服务
print("\n[5] 测试任务调度服务...")
try:
    from app.services.task_service import task_service, TaskStatus
    print("✅ 任务调度服务加载成功")
    print(f"   - 任务状态枚举: {[s.value for s in TaskStatus]}")
except Exception as e:
    print(f"❌ 任务调度服务加载失败: {e}")

# 6. 测试API路由
print("\n[6] 测试API路由...")
try:
    from app.api.task_api import router
    print("✅ 任务API路由加载成功")
    print(f"   - 路由前缀: {router.prefix}")
    print(f"   - 路由数量: {len(router.routes)}")
    for route in router.routes:
        if hasattr(route, 'methods'):
            print(f"   - {route.methods} {route.path}")
except Exception as e:
    print(f"❌ 任务API路由加载失败: {e}")

# 7. 测试Redis连接
print("\n[7] 测试Redis连接...")
try:
    import redis
    redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    r = redis.from_url(redis_url)
    r.ping()
    print(f"✅ Redis连接成功: {redis_url}")
except Exception as e:
    print(f"⚠️  Redis连接失败: {e}")
    print("   请确保Redis服务已启动")
    print("   启动命令: redis-server")

# 8. 配置摘要
print("\n" + "=" * 60)
print("配置摘要")
print("=" * 60)
print(f"项目根目录: {PROJECT_ROOT}")
print(f"Python版本: {sys.version}")
print(f"Celery配置文件: app/tasks/celery_app.py")
print(f"任务模块目录: app/tasks/")
print(f"服务文件: app/services/task_service.py")
print(f"API文件: app/api/task_api.py")
print(f"启动脚本: start_celery.py")

print("\n" + "=" * 60)
print("下一步操作")
print("=" * 60)
print("1. 启动Redis服务:")
print("   redis-server")
print("\n2. 启动Celery Worker:")
print("   python start_celery.py worker")
print("\n3. 启动Celery Beat (定时任务):")
print("   python start_celery.py beat")
print("\n4. 启动FastAPI应用:")
print("   python app/main.py")
print("\n5. 查看使用文档:")
print("   cat CELERY_USAGE.md")

print("\n" + "=" * 60)
print("✅ 所有配置测试完成")
print("=" * 60)
