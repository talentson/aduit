#!/usr/bin/env python3
"""
测试文档解析器，特别是 .doc 文件的支持
"""
import os
import sys
from pathlib import Path

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

def test_batch_importer():
    """测试 BatchImporter 的功能"""
    from app.bid_review.core.batch_importer import BatchImporter, DocumentFormat
    
    print("=" * 60)
    print("测试 BatchImporter")
    print("=" * 60)
    
    # 初始化 BatchImporter
    importer = BatchImporter()
    
    # 打印支持的格式
    print("\n支持的文件格式:")
    for ext in importer.get_supported_formats():
        print(f"  - {ext}")
    
    # 检查 .doc 是否在支持的格式中
    if '.doc' in importer.get_supported_formats():
        print("\n✅ .doc 格式已支持")
    else:
        print("\n❌ .doc 格式未支持")
        return False
    
    # 创建一个测试文件
    test_dir = Path(__file__).parent / "test_data"
    test_dir.mkdir(exist_ok=True)
    
    # 创建一个简单的文本文件作为测试
    test_txt = test_dir / "test.txt"
    test_txt.write_text("这是一个测试文档，用于验证文档解析器功能。\n包含多行文本内容。")
    
    print(f"\n创建测试文件: {test_txt}")
    
    # 测试导入
    print("\n开始测试导入...")
    results = importer.import_batch([str(test_txt)])
    
    if results and len(results) > 0:
        result = results[0]
        print(f"\n导入结果:")
        print(f"  文件名: {result.file_name}")
        print(f"  成功: {result.success}")
        print(f"  格式: {result.format}")
        print(f"  内容长度: {len(result.content) if result.content else 0}")
        print(f"  页数: {result.page_count}")
        
        if result.success:
            print("\n✅ 导入成功!")
            print(f"内容预览: {result.content[:100]}...")
            return True
        else:
            print(f"\n❌ 导入失败: {result.error_message}")
            return False
    
    return False

def test_document_parser():
    """测试 DocumentParser 的功能"""
    from app.bid_review.core.document_parser import DocumentParser
    
    print("\n" + "=" * 60)
    print("测试 DocumentParser")
    print("=" * 60)
    
    parser = DocumentParser()
    
    print(f"\n支持的扩展名: {parser.supported_extensions}")
    
    if '.doc' in parser.supported_extensions:
        print("✅ .doc 格式已在支持列表中")
    else:
        print("❌ .doc 格式未在支持列表中")
        return False
    
    return True

def check_test_files():
    """检查是否有可用的测试文件"""
    print("\n" + "=" * 60)
    print("检查可用的测试文件")
    print("=" * 60)
    
    test_dirs = [
        Path(__file__).parent / "审计取证",
        Path(__file__).parent / "test_data",
    ]
    
    doc_files = []
    
    for test_dir in test_dirs:
        if test_dir.exists():
            print(f"\n检查目录: {test_dir}")
            for file in test_dir.iterdir():
                if file.suffix.lower() in ['.doc', '.docx']:
                    doc_files.append(file)
                    print(f"  - {file.name}")
    
    if doc_files:
        print(f"\n找到 {len(doc_files)} 个 Word 文档")
        return True
    else:
        print("\n未找到可用的 Word 文档进行测试")
        return False

def main():
    """主测试函数"""
    print("\n" + "=" * 60)
    print("文档解析器测试")
    print("=" * 60)
    
    all_passed = True
    
    # 测试 1: BatchImporter
    try:
        if test_batch_importer():
            print("\n✅ BatchImporter 测试通过")
        else:
            print("\n❌ BatchImporter 测试失败")
            all_passed = False
    except Exception as e:
        print(f"\n❌ BatchImporter 测试异常: {e}")
        import traceback
        traceback.print_exc()
        all_passed = False
    
    # 测试 2: DocumentParser
    try:
        if test_document_parser():
            print("\n✅ DocumentParser 测试通过")
        else:
            print("\n❌ DocumentParser 测试失败")
            all_passed = False
    except Exception as e:
        print(f"\n❌ DocumentParser 测试异常: {e}")
        import traceback
        traceback.print_exc()
        all_passed = False
    
    # 测试 3: 检查可用测试文件
    check_test_files()
    
    # 总结
    print("\n" + "=" * 60)
    if all_passed:
        print("✅ 所有核心功能测试通过！")
    else:
        print("❌ 部分测试失败，请检查错误信息")
    print("=" * 60)
    
    return all_passed

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
