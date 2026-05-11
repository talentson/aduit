"""
向量库数据填充脚本
"""

from app.services.data_population import get_data_population_service


def main():
    """
    主函数
    """
    print("开始填充向量库数据...")
    
    # 获取数据填充服务
    service = get_data_population_service()
    
    # 填充向量库
    result = service.populate_vector_store()
    
    if result.get("success"):
        print("\n填充结果:")
        print(f"总文档数: {result.get('total_documents', 0)}")
        print(f"成功导入: {result.get('imported_documents', 0)}")
        print(f"导入失败: {result.get('failed_documents', 0)}")
        
        # 获取向量库统计信息
        stats = service.get_vector_store_stats()
        if stats.get("success"):
            print(f"\n向量库当前状态:")
            print(f"向量数量: {stats.get('vector_count', 0)}")
        else:
            print(f"获取统计信息失败: {stats.get('error', '未知错误')}")
    else:
        print(f"填充失败: {result.get('error', '未知错误')}")


if __name__ == "__main__":
    main()