#!/usr/bin/env python3

import json
import sys
import time

import requests

OLLAMA_HOST = "http://localhost:11434"
MODELS = ["audit-assistant-v3:latest", "audit-assistant-v2:latest"]

TEST_CASES = [
    {
        "category": "审计定义",
        "question": "什么是内部审计？",
        "keywords": ["独立", "评价", "风险管理", "控制", "治理"]
    },
    {
        "category": "法规引用",
        "question": "发现某单位虚列支出套取资金，应引用哪些法规？",
        "keywords": ["预算法", "财政违法行为", "处罚处分"]
    },
    {
        "category": "问题识别",
        "question": "某国企未经招投标直接将工程发包给关联方，存在什么问题？",
        "keywords": ["招投标", "关联方", "利益输送", "违规"]
    },
    {
        "category": "审计程序",
        "question": "财务收支审计应该实施哪些主要审计程序？",
        "keywords": ["抽查", "核对", "函证", "分析"]
    },
    {
        "category": "报告生成",
        "question": "请生成经济责任审计报告的大纲结构。",
        "keywords": ["基本情况", "审计发现", "审计建议", "责任认定"]
    }
]


def call_model(model, prompt, timeout=90):
    try:
        resp = requests.post(
            f"{OLLAMA_HOST}/api/generate",
            json={"model": model, "prompt": prompt, "stream": False},
            timeout=timeout
        )
        if resp.status_code == 200:
            return resp.json().get("response", "")
        return f"Error: {resp.status_code}"
    except Exception as e:
        return f"Exception: {e}"


def evaluate(response, keywords):
    found = [kw for kw in keywords if kw in response]
    return {
        "coverage": len(found) / len(keywords) if keywords else 0,
        "found": found,
        "missing": [kw for kw in keywords if kw not in found],
        "length": len(response)
    }


def main():
    print("=" * 70)
    print("审计大模型 Benchmark 评估")
    print("=" * 70)

    results = {m: [] for m in MODELS}

    for model in MODELS:
        print(f"\n测试模型: {model}")
        print("-" * 50)

        for i, tc in enumerate(TEST_CASES, 1):
            print(f"  [{i}/{len(TEST_CASES)}] {tc['category']}... ", end="", flush=True)

            response = call_model(model, tc["question"])
            eval_result = evaluate(response, tc["keywords"])

            results[model].append({
                "category": tc["category"],
                "question": tc["question"],
                "evaluation": eval_result,
                "response_preview": response[:100]
            })

            print(f"覆盖率={eval_result['coverage']:.0%} 长度={eval_result['length']}")

    print("\n" + "=" * 70)
    print("对比结果")
    print("=" * 70)

    for i, tc in enumerate(TEST_CASES):
        print(f"\n[{i+1}] {tc['category']}: {tc['question'][:40]}...")
        for model in MODELS:
            ev = results[model][i]["evaluation"]
            print(f"  {model.split(':')[0]}: 覆盖率={ev['coverage']:.0%} 长度={ev['length']} 缺失={ev['missing']}")

    print("\n" + "=" * 70)
    print("平均得分")
    print("=" * 70)

    for model in MODELS:
        avg_coverage = sum(r["evaluation"]["coverage"] for r in results[model]) / len(results[model])
        avg_length = sum(r["evaluation"]["length"] for r in results[model]) / len(results[model])
        print(f"{model.split(':')[0]}: 平均覆盖率={avg_coverage:.0%} 平均长度={avg_length:.0f}")

    with open("benchmark_results.json", "w", encoding="utf-8") as f:
        json.dump({
            "models": MODELS,
            "results": results
        }, f, ensure_ascii=False, indent=2)

    print("\n详细结果已保存到: benchmark_results.json")


if __name__ == "__main__":
    main()
