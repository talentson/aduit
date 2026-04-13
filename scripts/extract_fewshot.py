#!/usr/bin/env python3

import json
import sys

sys.stdout.reconfigure(encoding='utf-8')

with open('data/ait_dataset/ait_full_dataset.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

fewshot_examples = []

def find_sample(task_type, min_output_len):
    for sample in data:
        if sample.get('task_type') == task_type and len(sample.get('output', '')) > min_output_len:
            return sample
    return None

samples_to_extract = [
    ('sentence_ner', 30, 'NER'),
    ('sentence_relation', 1, '关系抽取'),
    ('sentence_phrase', 1, '短语分类'),
    ('paragraph_legal', 100, '法规推荐'),
    ('paragraph_issue', 100, '审计问题'),
    ('paragraph_qa_issue', 50, '问题问答'),
    ('paragraph_qa_legal', 50, '法律问答'),
    ('paragraph_qa_definition', 50, '定义问答'),
    ('document_risk', 50, '风险分析'),
    ('document_report', 90, '报告生成'),
]

for task_type, min_len, label in samples_to_extract:
    sample = find_sample(task_type, min_len)
    if sample:
        fewshot_examples.append({
            'type': label,
            'instruction': sample['instruction'],
            'input': sample.get('input', ''),
            'output': sample['output']
        })

print("=== Few-shot Examples ===")
for i, ex in enumerate(fewshot_examples, 1):
    print(f"\n--- Example {i} ({ex['type']}) ---")
    print(f"Instruction: {ex['instruction']}")
    if ex['input']:
        print(f"Input: {ex['input']}")
    print(f"Output: {ex['output'][:300]}")

with open('data/fewshot_examples.json', 'w', encoding='utf-8') as f:
    json.dump(fewshot_examples, f, ensure_ascii=False, indent=2)

print(f"\nSaved {len(fewshot_examples)} examples to data/fewshot_examples.json")
