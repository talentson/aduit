import requests, json, time

def test_model(name, prompt):
    print(f"\n=== 测试 {name} ===")
    start = time.time()
    try:
        resp = requests.post("http://127.0.0.1:11434/api/generate", json={
            "model": name, "prompt": prompt, "stream": False,
            "options": {"temperature": 0.3, "num_predict": 500}
        }, timeout=90)
        elapsed = time.time() - start
        if resp.status_code == 200:
            data = resp.json()
            text = data.get("response", "")
            print(f"  耗时: {elapsed:.1f}s | 输出: {len(text)}字")
            print(f"  内容预览:\n{text[:400]}...")
            return len(text)
        else:
            print(f"  状态码: {resp.status_code}")
            return 0
    except Exception as e:
        print(f"  错误: {e}")
        return 0

prompt = """你是政府审计专家。请将以下审计发现摘要展开为500-800字的审计分析报告。

标题: 虚列工程支出套取财政资金
摘要: 某县交通局在公路养护工程中，通过虚报工程量、伪造验收单套取财政资金500万元
类型: 工程违规

按以下格式输出:
【审计背景】项目来源和审计范围
【违规事实】违规行为的具体过程
【违规定性】违反法规条款
【责任界定】主要责任方
【处理建议】整改措施"""

# 测试可用的大模型
for model in ["qwen3:8b", "qwen3.5:4b", "qwen2.5:3b"]:
    test_model(model, prompt)