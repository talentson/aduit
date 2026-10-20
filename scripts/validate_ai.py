import json
import re
import time

import requests

MODEL_NAME = "qwen2.5:3b"
OLLAMA_URL = "http://127.0.0.1:11434/api/generate"

test_cases = [
    ("虚列工程支出套取财政资金", "某县交通局在公路养护工程中通过虚报工程量、伪造验收单套取财政资金500万元", "工程违规", "固定资产投资审计"),
    ("违规发放津补贴", "某单位以加班费、值班费等名义违规发放津补贴共计200万元", "违规发放", "财政预算审计"),
    ("政府采购围标串标", "三家供应商在政府采购项目中串通投标，涉及采购金额800万元", "串通投标", "政府采购审计"),
]

for case_name, desc, vtype, cat in test_cases:
    prompt = f"""你是资深政府审计专家。请将以下审计发现展开为300-500字的专业审计分析报告。

案例名称: {case_name}
违规摘要: {desc}
违规类型: {vtype}
审计领域: {cat}

按以下格式输出:
【审计背景】项目来源和审计范围简介
【违规事实】违规行为的具体过程和手段
【违规定性】违反的具体法规条款
【责任界定】主要责任单位或责任人
【处理建议】具体整改措施和处理意见"""

    start = time.time()
    try:
        resp = requests.post(OLLAMA_URL, json={
            "model": MODEL_NAME, "prompt": prompt, "stream": False,
            "options": {"temperature": 0.3, "num_predict": 800}
        }, timeout=120)
        elapsed = time.time() - start
        if resp.status_code == 200:
            text = resp.json().get("response", "").strip()
            sections = ['审计背景', '违规事实', '违规定性', '责任界定', '处理建议']
            found = sum(1 for s in sections if s in text)
            print(f"\n{'='*50}")
            print(f"案例: {case_name}")
            print(f"耗时: {elapsed:.1f}s | 字数: {len(text)} | 结构分: {found}/5")
            print(f"内容:\n{text[:500]}")
            if len(text) > 500:
                print(f"...(共{len(text)}字)")
        else:
            print(f"状态码: {resp.status_code}")
    except Exception as e:
        print(f"错误: {e}")
