"""
流程管理服务测试脚本
"""

from app.services.pipeline_manager import get_pipeline_manager


def main():
    """
    主函数
    """
    print("开始测试流程管理服务...")
    
    # 获取流程管理服务
    pipeline_manager = get_pipeline_manager()
    
    # 列出所有管道
    print("\n1. 列出所有管道:")
    pipelines = pipeline_manager.list_pipelines()
    print(f"成功: {pipelines['success']}")
    print(f"管道数量: {len(pipelines['pipelines'])}")
    for pipeline in pipelines['pipelines']:
        print(f"  - {pipeline}")
    
    # 获取默认管道信息
    print("\n2. 获取默认管道信息:")
    default_pipeline = pipeline_manager.get_pipeline("default")
    print(f"成功: {default_pipeline['success']}")
    if default_pipeline['success']:
        pipeline_info = default_pipeline['pipeline']
        print(f"管道名称: default")
        print(f"阶段: {pipeline_info['stages']}")
        print(f"配置: {pipeline_info['config']}")
    
    # 创建自定义管道
    print("\n3. 创建自定义管道:")
    custom_stages = ["extract", "clean", "import"]
    custom_config = {
        "extract": {"encoding": "utf-8"},
        "clean": {"remove_whitespace": True},
        "import": {"batch_size": 50}
    }
    create_result = pipeline_manager.create_pipeline(
        name="custom",
        stages=custom_stages,
        config=custom_config
    )
    print(f"成功: {create_result['success']}")
    print(f"消息: {create_result.get('message', '无')}")
    
    # 测试运行默认管道
    print("\n4. 测试运行默认管道:")
    test_data = [
        {"id": "1", "content": "  审计法规定，审计机关对财政收支进行审计监督。  "},
        {"id": "2", "content": "预算法要求，政府预算应当公开透明。"},
        {"id": "3", "content": "  审计法规定，审计机关对财政收支进行审计监督。  "}  # 重复数据
    ]
    run_result = pipeline_manager.run_pipeline(
        name="default",
        data=test_data
    )
    print(f"成功: {run_result['success']}")
    if run_result['success']:
        print(f"总耗时: {run_result['duration']:.2f}ms")
        print("各阶段耗时:")
        for stage, info in run_result['results'].items():
            if stage != "total_duration":
                print(f"  {stage}: {info['duration']:.2f}ms")
        print(f"输出类型: {type(run_result['output']).__name__}")
        print(f"输出数量: {len(run_result['output'])}")
    
    # 测试运行自定义管道
    print("\n5. 测试运行自定义管道:")
    custom_run_result = pipeline_manager.run_pipeline(
        name="custom",
        data=test_data
    )
    print(f"成功: {custom_run_result['success']}")
    if custom_run_result['success']:
        print(f"总耗时: {custom_run_result['duration']:.2f}ms")
        print("各阶段耗时:")
        for stage, info in custom_run_result['results'].items():
            if stage != "total_duration":
                print(f"  {stage}: {info['duration']:.2f}ms")
    
    # 删除自定义管道
    print("\n6. 删除自定义管道:")
    delete_result = pipeline_manager.delete_pipeline("custom")
    print(f"成功: {delete_result['success']}")
    print(f"消息: {delete_result.get('message', '无')}")
    
    # 再次列出所有管道
    print("\n7. 再次列出所有管道:")
    final_pipelines = pipeline_manager.list_pipelines()
    print(f"成功: {final_pipelines['success']}")
    print(f"管道数量: {len(final_pipelines['pipelines'])}")
    for pipeline in final_pipelines['pipelines']:
        print(f"  - {pipeline}")
    
    print("\n流程管理服务测试完成！")


if __name__ == "__main__":
    main()