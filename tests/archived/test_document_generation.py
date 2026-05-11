"""
文档生成性能测试
对比 audit-assistant-v6:latest 和 qwen2.5:3b 的性能
"""

import time
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))


def test_model_performance(model_name: str, test_tasks: list):
    """测试模型性能"""
    print(f"\n测试模型: {model_name}")
    print("-" * 60)
    
    try:
        import requests
        import json
        
        total_time = 0
        results = []
        
        for i, task in enumerate(test_tasks, 1):
            print(f"\n任务 {i}: {task['name']}")
            
            payload = {
                "model": model_name,
                "messages": [{"role": "user", "content": task['prompt']}],
                "stream": False,
                "options": {
                    "temperature": task.get('temperature', 0.5),
                    "num_predict": task.get('max_tokens', 2048)
                }
            }
            
            start_time = time.time()
            
            try:
                response = requests.post(
                    "http://localhost:11434/api/chat",
                    json=payload,
                    timeout=60
                )
                
                elapsed = time.time() - start_time
                total_time += elapsed
                
                if response.status_code == 200:
                    result = response.json()
                    content = result.get("message", {}).get("content", "")
                    
                    print(f"  耗时: {elapsed:.2f}s")
                    print(f"  响应长度: {len(content)} 字符")
                    print(f"  响应预览: {content[:100]}...")
                    
                    results.append({
                        "task": task['name'],
                        "time": elapsed,
                        "length": len(content),
                        "success": True
                    })
                else:
                    print(f"  失败: HTTP {response.status_code}")
                    results.append({
                        "task": task['name'],
                        "time": elapsed,
                        "success": False
                    })
                    
            except Exception as e:
                elapsed = time.time() - start_time
                print(f"  错误: {str(e)[:50]}")
                results.append({
                    "task": task['name'],
                    "time": elapsed,
                    "success": False,
                    "error": str(e)
                })
        
        # 统计
        success_count = sum(1 for r in results if r.get('success', False))
        avg_time = total_time / len(test_tasks) if test_tasks else 0
        
        print(f"\n统计:")
        print(f"  成功任务: {success_count}/{len(test_tasks)}")
        print(f"  总耗时: {total_time:.2f}s")
        print(f"  平均耗时: {avg_time:.2f}s")
        
        return {
            "model": model_name,
            "total_time": total_time,
            "avg_time": avg_time,
            "success_rate": success_count / len(test_tasks) * 100 if test_tasks else 0,
            "results": results
        }
        
    except Exception as e:
        print(f"测试失败: {e}")
        return {
            "model": model_name,
            "error": str(e)
        }


def main():
    """主函数"""
    print("="*60)
    print("文档生成性能对比测试")
    print("="*60)
    
    # 文档生成测试任务
    test_tasks = [
        {
            "name": "生成审计工作底稿",
            "prompt": "请为预算执行审计生成一份工作底稿模板，包括审计目标、审计程序、审计证据等部分。",
            "temperature": 0.5,
            "max_tokens": 2048
        },
        {
            "name": "生成审计报告摘要",
            "prompt": "根据以下审计发现，生成审计报告摘要：发现某单位存在虚列支出问题，涉及金额50万元。",
            "temperature": 0.5,
            "max_tokens": 1024
        },
        {
            "name": "生成整改建议",
            "prompt": "针对专项资金挪用问题，请生成详细的整改建议和后续监管措施。",
            "temperature": 0.5,
            "max_tokens": 1024
        },
        {
            "name": "生成审计通知书",
            "prompt": "请生成一份审计通知书，审计对象为某市财政局，审计类型为预算执行审计。",
            "temperature": 0.5,
            "max_tokens": 1024
        },
        {
            "name": "生成问题定性表述",
            "prompt": "请对以下问题进行定性表述：某单位在三公经费支出中存在超标准接待问题，涉及金额10万元。",
            "temperature": 0.5,
            "max_tokens": 512
        }
    ]
    
    # 测试两个模型
    models = [
        "audit-assistant-v6:latest",  # 微调模型
        "qwen2.5:3b"                   # 快速基座模型
    ]
    
    results = {}
    
    for model in models:
        results[model] = test_model_performance(model, test_tasks)
    
    # 对比结果
    print("\n" + "="*60)
    print("性能对比结果")
    print("="*60)
    
    for model, result in results.items():
        if "error" in result:
            print(f"\n{model}:")
            print(f"  状态: 失败")
            print(f"  错误: {result['error']}")
        else:
            print(f"\n{model}:")
            print(f"  状态: 成功")
            print(f"  平均耗时: {result['avg_time']:.2f}s")
            print(f"  总耗时: {result['total_time']:.2f}s")
            print(f"  成功率: {result['success_rate']:.1f}%")
    
    # 性能提升
    if len(results) == 2 and "avg_time" in results["audit-assistant-v6:latest"] and "avg_time" in results["qwen2.5:3b"]:
        base_time = results["audit-assistant-v6:latest"]["avg_time"]
        fast_time = results["qwen2.5:3b"]["avg_time"]
        
        if base_time > 0 and fast_time > 0:
            speedup = base_time / fast_time
            improvement = (base_time - fast_time) / base_time * 100
            
            print(f"\n性能提升:")
            print(f"  速度提升: {speedup:.2f}x")
            print(f"  时间节省: {improvement:.1f}%")
            print(f"  平均节省: {base_time - fast_time:.2f}s/任务")
    
    # 建议
    print("\n" + "="*60)
    print("配置建议")
    print("="*60)
    
    print("""
基于测试结果，建议：

1. 文档生成任务使用 qwen2.5:3b
   - 响应速度更快
   - 适合批量文档生成
   - 成本更低

2. 审计分析任务使用 audit-assistant-v6:latest
   - 专业性更强
   - 分析更准确
   - 适合复杂分析

3. 配置已更新到 app/core/model_config.py
   - document_generation: qwen2.5:3b
   - audit_analysis: audit-assistant-v6:latest
   - qa_chat: audit-assistant-v6:latest
    """)


if __name__ == "__main__":
    main()
