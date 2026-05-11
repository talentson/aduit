"""
数据质量评估测试脚本
"""

import json
from pathlib import Path
from app.services.data_quality import get_data_quality_service


def main():
    """
    主函数
    """
    print("开始测试数据质量评估...")
    
    # 加载知识库数据
    knowledge_file = Path("app/data/knowledge_index.json")
    if not knowledge_file.exists():
        print("知识库文件不存在，无法评估质量")
        return
    
    with open(knowledge_file, "r", encoding="utf-8") as f:
        knowledge_data = json.load(f)
    
    # 获取数据质量评估服务
    quality_service = get_data_quality_service()
    
    # 评估向量库质量
    print("\n评估向量库质量...")
    vector_quality = quality_service.assess_vector_store_quality()
    
    if "error" in vector_quality:
        print(f"向量库质量评估失败: {vector_quality['error']}")
    else:
        print(f"向量库向量数量: {vector_quality.get('vector_count', 0)}")
        print(f"向量库质量分数: {vector_quality.get('overall_score', 0):.2f}")
        print("向量库质量指标:")
        for metric_name, value in vector_quality.get('metrics', {}).items():
            print(f"  {metric_name}: {value:.2f}")
    
    # 评估知识库质量
    print("\n评估知识库质量...")
    knowledge_quality = quality_service.assess_knowledge_base_quality(knowledge_data)
    
    if "error" in knowledge_quality:
        print(f"知识库质量评估失败: {knowledge_quality['error']}")
    else:
        print(f"知识库质量分数: {knowledge_quality.get('overall_score', 0):.2f}")
        print("知识库质量指标:")
        for metric_name, value in knowledge_quality.get('metrics', {}).items():
            print(f"  {metric_name}: {value:.2f}")
    
    # 评估整体数据质量
    print("\n评估整体数据质量...")
    overall_quality = quality_service.assess_overall_data_quality(knowledge_data)
    
    if "error" in overall_quality:
        print(f"整体数据质量评估失败: {overall_quality['error']}")
    else:
        print(f"整体数据质量分数: {overall_quality.get('overall_score', 0):.2f}")
        print(f"向量库质量分数: {overall_quality.get('vector_store_score', 0):.2f}")
        print(f"知识库质量分数: {overall_quality.get('knowledge_base_score', 0):.2f}")
    
    # 获取质量报告
    print("\n获取质量报告...")
    report = quality_service.get_quality_report(time_range=3600)
    
    if "error" in report:
        print(f"获取质量报告失败: {report['error']}")
    else:
        print(f"时间范围: {report['time_range']}秒")
        print(f"生成时间: {report['timestamp']}")
        print(f"质量指标数量: {len(report['quality_metrics'])}")
        
        # 打印具体指标
        print("\n具体质量指标:")
        for metric_name, metric_data in report['quality_metrics'].items():
            print(f"\n{metric_name}:")
            print(f"  描述: {metric_data['description']}")
            print(f"  维度: {metric_data['dimension']}")
            print(f"  数据点数量: {len(metric_data['data']['values'])}")
            if metric_data['data']['values']:
                latest_value = metric_data['data']['values'][-1]['value']
                print(f"  最新值: {latest_value:.2f}")
    
    print("\n数据质量评估测试完成！")


if __name__ == "__main__":
    main()