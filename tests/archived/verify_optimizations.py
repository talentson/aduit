"""
优化验证脚本
验证所有优化是否正确实施
"""

import os
import sys


def check_file_exists(filepath: str, description: str) -> bool:
    """检查文件是否存在"""
    exists = os.path.exists(filepath)
    status = "[OK]" if exists else "[FAIL]"
    print(f"{status} {description}: {filepath}")
    return exists


def check_env_config(key: str, expected_value: str = None) -> bool:
    """检查环境变量配置"""
    value = os.getenv(key)
    if value is None:
        print(f"[FAIL] 环境变量 {key} 未设置")
        return False

    if expected_value and value != expected_value:
        print(f"[WARN] 环境变量 {key} = {value} (期望: {expected_value})")
        return True

    print(f"[OK] 环境变量 {key} = {value}")
    return True


def main():
    """主函数"""
    print("=" * 60)
    print("优化验证脚本")
    print("=" * 60)
    print()

    # 加载环境变量
    from dotenv import load_dotenv
    load_dotenv()

    all_passed = True

    # 1. 检查新增文件
    print("1. 检查新增文件...")
    print("-" * 60)

    files_to_check = [
        ("app/services/model_config_manager.py", "模型配置管理器"),
        ("app/services/monitoring_service.py", "监控服务"),
        ("app/services/enhanced_ocr_service.py", "增强OCR服务"),
        ("frontend/src/components/common/LoadingOverlay.tsx", "加载状态组件"),
        ("frontend/src/components/common/ErrorDisplay.tsx", "错误提示组件"),
        ("start_redis.bat", "Redis启动脚本"),
        ("redis.conf", "Redis配置文件"),
        ("OPTIMIZATION_SUMMARY.md", "优化总结文档"),
    ]

    for filepath, description in files_to_check:
        if not check_file_exists(filepath, description):
            all_passed = False

    print()

    # 2. 检查环境变量配置
    print("2. 检查环境变量配置...")
    print("-" * 60)

    env_checks = [
        ("OLLAMA_MODEL_DOCUMENT_GENERATION", "qwen2.5:3b"),
        ("OLLAMA_MODEL_PROFESSIONAL_ANALYSIS", "audit-assistant-v6:latest"),
        ("OLLAMA_MODEL_EMBEDDING", "nomic-embed-text"),
        ("EMBEDDING_DIMENSIONS", "768"),
        ("REDIS_ENABLED", "true"),
        ("MONITORING_ENABLED", "true"),
    ]

    for key, expected in env_checks:
        if not check_env_config(key, expected):
            all_passed = False

    print()

    # 3. 测试模型配置管理器
    print("3. 测试模型配置管理器...")
    print("-" * 60)

    try:
        from app.services.model_config_manager import ModelConfigManager

        doc_model = ModelConfigManager.get_document_generation_model()
        analysis_model = ModelConfigManager.get_professional_analysis_model()
        embedding_model = ModelConfigManager.get_embedding_model()
        dimensions = ModelConfigManager.get_embedding_dimensions()

        print(f"[OK] 文档生成模型: {doc_model}")
        print(f"[OK] 专业分析模型: {analysis_model}")
        print(f"[OK] 向量嵌入模型: {embedding_model}")
        print(f"[OK] 向量维度: {dimensions}")

        if doc_model != "qwen2.5:3b":
            print(f"[WARN] 文档生成模型不是 qwen2.5:3b")
        if analysis_model != "audit-assistant-v6:latest":
            print(f"[WARN] 专业分析模型不是 audit-assistant-v6:latest")
        if embedding_model != "nomic-embed-text":
            print(f"[WARN] 向量模型不是 nomic-embed-text")
        if dimensions != 768:
            print(f"[WARN] 向量维度不是 768")

    except Exception as e:
        print(f"[FAIL] 模型配置管理器测试失败: {e}")
        all_passed = False

    print()

    # 4. 测试监控服务
    print("4. 测试监控服务...")
    print("-" * 60)

    try:
        from app.services.monitoring_service import monitoring_service

        metrics = monitoring_service.get_metrics()
        print(f"[OK] 监控服务正常")
        print(f"[OK] 系统状态: {metrics['system'].get('status', 'unknown')}")

        services = metrics.get('services', {})
        for service, status in services.items():
            service_status = status.get('status', 'unknown')
            print(f"[OK] {service}: {service_status}")

    except Exception as e:
        print(f"[FAIL] 监控服务测试失败: {e}")
        all_passed = False

    print()

    # 5. 检查Redis连接
    print("5. 检查Redis连接...")
    print("-" * 60)

    try:
        import redis
        r = redis.from_url(os.getenv("REDIS_URL", "redis://localhost:6379"))
        r.ping()
        print("[OK] Redis连接正常")
    except Exception as e:
        print(f"[WARN] Redis连接失败: {e}")
        print("[INFO] 请启动Redis服务: start_redis.bat 或 docker run -d -p 6379:6379 redis:7-alpine")

    print()

    # 6. 检查Ollama服务
    print("6. 检查Ollama服务...")
    print("-" * 60)

    try:
        import requests
        response = requests.get(
            f"{os.getenv('OLLAMA_BASE_URL', 'http://localhost:11434')}/api/tags",
            timeout=5,
        )
        if response.status_code == 200:
            models = response.json().get('models', [])
            print(f"[OK] Ollama服务正常，可用模型: {len(models)}")

            required_models = ["qwen2.5:3b", "audit-assistant-v6:latest", "nomic-embed-text"]
            available_models = [m['name'] for m in models]

            for model in required_models:
                if model in available_models:
                    print(f"[OK] 模型 {model} 已安装")
                else:
                    print(f"[WARN] 模型 {model} 未安装，请运行: ollama pull {model}")
        else:
            print(f"[WARN] Ollama服务响应异常: HTTP {response.status_code}")
    except Exception as e:
        print(f"[WARN] Ollama服务连接失败: {e}")

    print()

    # 总结
    print("=" * 60)
    if all_passed:
        print("[SUCCESS] 所有优化验证通过！")
        print()
        print("下一步操作:")
        print("1. 启动Redis服务: start_redis.bat")
        print("2. 重启应用: python -m uvicorn app.main:app --reload")
        print("3. 访问系统: http://localhost:8080")
    else:
        print("[WARNING] 部分优化验证失败，请检查上述错误")
    print("=" * 60)


if __name__ == "__main__":
    main()
