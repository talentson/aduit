"""
Glue Programming Utilities Tests
"""

import pytest

from app.utils.glue import (
    build_keyword_index,
    calculate_text_similarity,
    compile_patterns,
    evaluate_context_quality,
    extract_amounts,
    extract_context,
    extract_document_refs,
    extract_locations,
    extract_text_from_data,
    filter_by_confidence,
    format_response,
    generate_unique_id,
    limit_by_category,
    merge_dicts,
    safe_execute,
    sanitize_string,
    sort_by_severity,
    validate_input,
)


class TestGlueUtilities:
    """测试 Glue 编程工具"""

    def test_extract_text_from_data(self):
        """测试从数据中提取文本"""
        data = {
            "documents": [{"text": "文档1内容"}, {"text": "文档2内容"}],
            "texts": [{"text": "文本1内容"}, {"text": "文本2内容"}],
            "tables": [
                {
                    "data": [
                        {"col1": "表格1内容1", "col2": "表格1内容2"},
                        {"col1": "表格2内容1", "col2": "表格2内容2"},
                    ]
                }
            ],
        }

        result = extract_text_from_data(data)
        assert "文档1内容" in result
        assert "文档2内容" in result
        assert "文本1内容" in result
        assert "文本2内容" in result
        assert "表格1内容1" in result
        assert "表格1内容2" in result
        assert "表格2内容1" in result
        assert "表格2内容2" in result

    def test_extract_document_refs(self):
        """测试提取文档引用"""
        data = {
            "documents": [{"file_path": "path/to/doc1.txt"}, {"file_path": "path/to/doc2.txt"}],
            "texts": [{"file_path": "path/to/text1.txt"}],
        }

        result = extract_document_refs(data)
        assert "doc1.txt" in result
        assert "doc2.txt" in result
        assert "text1.txt" in result
        assert len(result) == 3

    def test_extract_amounts(self):
        """测试提取金额"""
        text = "虚列支出100万元，套取资金50万元，金额为150元"
        result = extract_amounts(text)
        assert 100.0 in result
        assert 50.0 in result
        assert 150.0 in result

    def test_extract_locations(self):
        """测试提取位置"""
        text = "北京市朝阳区，上海市浦东新区，广东省深圳市"
        result = extract_locations(text)
        assert "北京市" in result
        assert "上海市" in result
        assert "广东省" in result

    def test_calculate_text_similarity(self):
        """测试计算文本相似度"""
        text1 = "这是一段测试文本"
        text2 = "这是一段测试文本"
        text3 = "这是另一段不同的文本"

        assert calculate_text_similarity(text1, text2) == 1.0
        assert calculate_text_similarity(text1, text3) < 1.0

    def test_generate_unique_id(self):
        """测试生成唯一ID"""
        prefix = "test"
        content = "test content"
        id1 = generate_unique_id(prefix, content)
        id2 = generate_unique_id(prefix, content)
        id3 = generate_unique_id(prefix, "different content")

        assert id1 == id2
        assert id1 != id3
        assert id1.startswith("test_")

    def test_extract_context(self):
        """测试提取上下文"""
        text = "这是一段测试文本，包含关键词，用于测试上下文提取"
        matched_text = "关键词"
        window_size = 20

        result = extract_context(text, matched_text, window_size)
        assert "关键词" in result
        assert len(result) <= window_size * 2

    def test_evaluate_context_quality(self):
        """测试评估上下文质量"""
        good_context = "这是一段完整的句子，包含关键词。"
        bad_context = "关键词"

        good_score = evaluate_context_quality(good_context)
        bad_score = evaluate_context_quality(bad_context)

        assert good_score > bad_score

    def test_build_keyword_index(self):
        """测试构建关键词索引"""
        keywords = ["关键词1", "关键词2", "关键词3"]
        index = build_keyword_index(keywords)

        assert "关键词1" in index
        assert "关键词2" in index
        assert "关键词3" in index

    def test_compile_patterns(self):
        """测试编译正则模式"""
        patterns = [r"\d+", r"[a-z]+"]
        compiled = compile_patterns(patterns)

        assert r"\d+" in compiled
        assert r"[a-z]+" in compiled

    def test_filter_by_confidence(self):
        """测试按置信度过滤"""

        class MockItem:
            def __init__(self, confidence):
                self.confidence = confidence

        items = [MockItem(0.1), MockItem(0.5), MockItem(0.9)]
        result = filter_by_confidence(items, "confidence", 0.5)

        assert len(result) == 2
        assert all(item.confidence >= 0.5 for item in result)

    def test_limit_by_category(self):
        """测试按类别限制"""

        class MockItem:
            def __init__(self, category):
                self.category = category

        items = [
            MockItem("类别1"),
            MockItem("类别1"),
            MockItem("类别1"),
            MockItem("类别2"),
            MockItem("类别2"),
        ]
        result = limit_by_category(items, "category", 2)

        assert len(result) == 4
        category_counts = {}
        for item in result:
            category_counts[item.category] = category_counts.get(item.category, 0) + 1
        assert category_counts["类别1"] == 2
        assert category_counts["类别2"] == 2

    def test_sort_by_severity(self):
        """测试按严重程度排序"""

        class MockItem:
            def __init__(self, severity):
                self.severity = severity

        items = [MockItem("一般"), MockItem("重大"), MockItem("重要")]
        severity_order = {"重大": 3, "重要": 2, "一般": 1}
        result = sort_by_severity(items, "severity", severity_order)

        assert result[0].severity == "重大"
        assert result[1].severity == "重要"
        assert result[2].severity == "一般"

    def test_safe_execute(self):
        """测试安全执行"""

        def success_func():
            return "success"

        def error_func():
            raise Exception("error")

        assert safe_execute(success_func) == "success"
        assert safe_execute(error_func) is None

    def test_merge_dicts(self):
        """测试合并字典"""
        dict1 = {"a": 1, "b": [1, 2], "c": {"d": 3}}
        dict2 = {"b": [3, 4], "c": {"e": 4}, "f": 5}
        result = merge_dicts(dict1, dict2)

        assert result["a"] == 1
        assert result["b"] == [1, 2, 3, 4]
        assert result["c"] == {"d": 3, "e": 4}
        assert result["f"] == 5

    def test_validate_input(self):
        """测试验证输入"""
        data = {"a": 1, "b": 2}
        required_fields = ["a", "b"]
        is_valid, missing = validate_input(data, required_fields)
        assert is_valid
        assert len(missing) == 0

        data = {"a": 1}
        is_valid, missing = validate_input(data, required_fields)
        assert not is_valid
        assert "b" in missing

    def test_sanitize_string(self):
        """测试清理字符串"""
        text = "  这是一段  包含  多余空格  的文本  "
        result = sanitize_string(text)
        assert result == "这是一段 包含 多余空格 的文本"

    def test_format_response(self):
        """测试格式化响应"""
        success_response = format_response(True, {"data": "test"})
        assert success_response["success"] is True
        assert success_response["data"] == "test"

        error_response = format_response(False, error="error message")
        assert error_response["success"] is False
        assert error_response["error"] == "error message"
