"""
性能监控测试脚本
"""

from app.services.performance_monitor import get_performance_monitor
from app.services.vector_store import get_vector_store
from app.services.knowledge_base import knowledge_base


def main():
    """
    主函数
    """
    print("开始测试性能监控...")
    
    # 获取性能监控实例
    monitor = get_performance_monitor()
    
    # 收集系统指标
    print("\n收集系统指标...")
    monitor.collect_system_metrics()
    
    # 收集向量库指标
    print("收集向量库指标...")
    vector_store = get_vector_store()
    monitor.collect_vector_store_metrics(vector_store)
    
    # 收集知识库指标
    print("收集知识库指标...")
    monitor.collect_knowledge_base_metrics(knowledge_base)
    
    # 记录一些自定义指标
    print("记录自定义指标...")
    import time
    start_time = time.time()
    # 模拟一些操作
    time.sleep(0.1)
    end_time = time.time()
    monitor.record_metric("test.operation_time", (end_time - start_time) * 1000)
    
    # 获取性能报告
    print("\n获取性能报告...")
    report = monitor.get_performance_report(time_range=3600)
    
    print("\n性能报告摘要:")
    print(f"时间范围: {report['time_range']}秒")
    print(f"生成时间: {report['timestamp']}")
    print(f"监控指标数量: {len(report['metrics'])}")
    
    # 打印具体指标
    print("\n具体指标:")
    for metric_name, metric_data in report['metrics'].items():
        print(f"\n{metric_name}:")
        print(f"  描述: {metric_data['description']}")
        print(f"  类型: {metric_data['type']}")
        print(f"  数据点数量: {len(metric_data['data']['values'])}")
        if metric_data['data']['values']:
            latest_value = metric_data['data']['values'][-1]['value']
            print(f"  最新值: {latest_value}")
    
    print("\n性能监控测试完成！")


if __name__ == "__main__":
    main()