"""
快速启动脚本
配置模型、集成监控、验证部署
"""

import sys
import subprocess
from pathlib import Path

def print_header(title):
    """打印标题"""
    print("\n" + "="*60)
    print(title)
    print("="*60)

def check_ollama_service():
    """检查Ollama服务"""
    print_header("1. 检查Ollama服务")
    
    try:
        import requests
        response = requests.get("http://localhost:11434/api/tags", timeout=5)
        
        if response.status_code == 200:
            print("✓ Ollama服务运行正常")
            
            models = response.json().get("models", [])
            print(f"\n已安装模型 ({len(models)}个):")
            
            for model in models:
                name = model["name"]
                size = model["size"] / (1024**3)  # 转换为GB
                print(f"  - {name} ({size:.2f} GB)")
            
            return True
        else:
            print("✗ Ollama服务响应异常")
            return False
            
    except Exception as e:
        print(f"✗ Ollama服务不可用: {e}")
        print("\n请启动Ollama服务:")
        print("  ollama serve")
        return False

def check_required_models():
    """检查必需模型"""
    print_header("2. 检查必需模型")
    
    required_models = {
        "audit-assistant-v6:latest": "审计分析LLM",
        "nomic-embed-text:latest": "文本嵌入模型"
    }
    
    try:
        import requests
        response = requests.get("http://localhost:11434/api/tags", timeout=5)
        models = response.json().get("models", [])
        installed = [m["name"] for m in models]
        
        all_ok = True
        for model, desc in required_models.items():
            if model in installed:
                print(f"✓ {model} - {desc}")
            else:
                print(f"✗ {model} - {desc} (未安装)")
                all_ok = False
        
        if not all_ok:
            print("\n缺少必需模型，请安装:")
            for model, desc in required_models.items():
                if model not in installed:
                    print(f"  ollama pull {model}")
        
        return all_ok
        
    except Exception as e:
        print(f"✗ 检查失败: {e}")
        return False

def test_model_response():
    """测试模型响应"""
    print_header("3. 测试模型响应")
    
    try:
        import requests
        import json
        
        # 测试LLM
        print("测试 audit-assistant-v6:latest...")
        payload = {
            "model": "audit-assistant-v6:latest",
            "messages": [{"role": "user", "content": "什么是审计？"}],
            "stream": False
        }
        
        response = requests.post(
            "http://localhost:11434/api/chat",
            json=payload,
            timeout=30
        )
        
        if response.status_code == 200:
            result = response.json()
            content = result.get("message", {}).get("content", "")
            print(f"✓ LLM响应正常 (长度: {len(content)})")
            print(f"  响应预览: {content[:100]}...")
        else:
            print(f"✗ LLM响应失败: {response.status_code}")
            return False
        
        # 测试嵌入
        print("\n测试 nomic-embed-text:latest...")
        payload = {
            "model": "nomic-embed-text:latest",
            "prompt": "审计程序"
        }
        
        response = requests.post(
            "http://localhost:11434/api/embeddings",
            json=payload,
            timeout=10
        )
        
        if response.status_code == 200:
            result = response.json()
            embedding = result.get("embedding", [])
            print(f"✓ 嵌入模型响应正常 (维度: {len(embedding)})")
        else:
            print(f"✗ 嵌入模型响应失败: {response.status_code}")
            return False
        
        return True
        
    except Exception as e:
        print(f"✗ 测试失败: {e}")
        return False

def setup_monitoring():
    """设置性能监控"""
    print_header("4. 设置性能监控")
    
    try:
        # 检查监控模块
        from app.core.performance_monitor import performance_collector
        from app.core.monitoring_config import get_monitoring_config
        
        config = get_monitoring_config()
        
        print(f"✓ 性能监控模块加载成功")
        print(f"  监控启用: {config['enabled']}")
        print(f"  慢操作阈值: {config['slow_operation']['threshold']}s")
        print(f"  告警阈值: {config['slow_operation']['alert_threshold']}s")
        
        return True
        
    except Exception as e:
        print(f"✗ 性能监控设置失败: {e}")
        return False

def verify_performance_baseline():
    """验证性能基线"""
    print_header("5. 验证性能基线")
    
    try:
        from app.core.monitoring_config import get_performance_baseline
        
        baseline = get_performance_baseline()
        
        print(f"✓ 性能基线配置加载成功")
        print(f"  基线保留天数: {baseline['retention_days']}")
        print(f"  监控操作数: {len(baseline['baselines'])}")
        
        # 显示部分基线
        print("\n  示例基线:")
        for i, (op, values) in enumerate(list(baseline['baselines'].items())[:3]):
            print(f"    {op}:")
            print(f"      P50: {values['p50']}s, P95: {values['p95']}s, P99: {values['p99']}s")
        
        return True
        
    except Exception as e:
        print(f"✗ 性能基线验证失败: {e}")
        return False

def run_performance_test():
    """运行性能测试"""
    print_header("6. 运行性能测试")
    
    print("是否运行完整性能测试？(y/n): ", end="")
    choice = input().strip().lower()
    
    if choice == 'y':
        print("\n运行性能测试...")
        try:
            result = subprocess.run(
                [sys.executable, "final_performance_test.py"],
                cwd=Path(__file__).parent,
                timeout=300
            )
            
            if result.returncode == 0:
                print("✓ 性能测试完成")
                return True
            else:
                print("✗ 性能测试失败")
                return False
                
        except Exception as e:
            print(f"✗ 性能测试异常: {e}")
            return False
    else:
        print("跳过性能测试")
        return True

def generate_summary():
    """生成部署总结"""
    print_header("部署总结")
    
    print("""
✓ 部署完成！

关键配置文件:
  - app/core/model_config.py          模型配置
  - app/core/monitoring_config.py     监控配置
  - app/core/performance_monitor.py   性能监控
  - app/core/monitoring_integration.py 监控集成

监控端点:
  - /health   健康检查
  - /stats    性能统计
  - /metrics  Prometheus指标

下一步:
  1. 启动应用: uvicorn app.main:app --host 0.0.0.0 --port 8000
  2. 访问健康检查: curl http://localhost:8000/health
  3. 查看性能统计: curl http://localhost:8000/stats
  4. 查看部署指南: cat 部署指南.md

文档:
  - 部署指南.md
  - 最终性能测试报告.md
  - 性能测试修复总结报告.md
    """)

def main():
    """主函数"""
    print("\n" + "="*60)
    print("审计系统部署脚本")
    print("="*60)
    
    results = []
    
    # 执行检查
    results.append(("Ollama服务", check_ollama_service()))
    results.append(("必需模型", check_required_models()))
    results.append(("模型响应", test_model_response()))
    results.append(("性能监控", setup_monitoring()))
    results.append(("性能基线", verify_performance_baseline()))
    results.append(("性能测试", run_performance_test()))
    
    # 显示结果
    print_header("检查结果")
    
    all_passed = True
    for name, passed in results:
        status = "✓" if passed else "✗"
        print(f"{status} {name}")
        if not passed:
            all_passed = False
    
    if all_passed:
        generate_summary()
    else:
        print("\n✗ 部署检查未通过，请修复上述问题后重试")

if __name__ == "__main__":
    main()
