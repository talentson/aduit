"""
跨文件关联分析功能
"""

from typing import Dict, List, Optional, Any
from app.core.logger import logger
from app.services.document_parser import DocumentParser


class CrossFileAnalyzer:
    """
    跨文件关联分析器
    """
    
    def __init__(self):
        self.parser = DocumentParser()
        self.analysis_results = {}
    
    def analyze_cross_file_relations(self, file_paths: List[str]) -> Dict[str, Any]:
        """
        分析跨文件关联关系
        
        Args:
            file_paths: 文件路径列表
        
        Returns:
            分析结果
        """
        analysis_id = f"analysis_{hash(tuple(file_paths))}"
        
        # 解析所有文件
        parsed_files = []
        for file_path in file_paths:
            try:
                parsed_content = self.parser.parse_document(file_path, file_path.split('.')[-1])
                parsed_files.append({
                    "file_path": file_path,
                    "content": parsed_content,
                    "metadata": self._extract_metadata(parsed_content)
                })
            except Exception as e:
                logger.error(f"解析文件 {file_path} 失败: {str(e)}")
        
        # 分析关联关系
        relations = self._analyze_relations(parsed_files)
        
        # 生成分析报告
        report = {
            "analysis_id": analysis_id,
            "file_count": len(parsed_files),
            "relations": relations,
            "summary": self._generate_summary(relations)
        }
        
        self.analysis_results[analysis_id] = report
        return report
    
    def _extract_metadata(self, content: Dict[str, Any]) -> Dict[str, Any]:
        """
        提取文件元数据
        
        Args:
            content: 解析后的内容
        
        Returns:
            元数据
        """
        metadata = {
            "entities": [],
            "dates": [],
            "amounts": [],
            "references": []
        }
        
        # 提取实体
        if "text" in content:
            text = content["text"]
            # 这里可以使用NLP工具提取实体
            # 简化实现，仅做示例
        
        # 提取日期
        if "text" in content:
            text = content["text"]
            # 提取日期
        
        # 提取金额
        if "tables" in content:
            for table in content["tables"]:
                # 提取金额
        
        return metadata
    
    def _analyze_relations(self, parsed_files: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        分析文件间关联关系
        
        Args:
            parsed_files: 解析后的文件列表
        
        Returns:
            关联关系列表
        """
        relations = []
        
        # 分析文件间的关联
        for i, file1 in enumerate(parsed_files):
            for j, file2 in enumerate(parsed_files):
                if i >= j:
                    continue
                
                relation = self._compare_files(file1, file2)
                if relation["strength"] > 0:
                    relations.append(relation)
        
        # 按关联强度排序
        relations.sort(key=lambda x: x["strength"], reverse=True)
        
        return relations
    
    def _compare_files(self, file1: Dict[str, Any], file2: Dict[str, Any]) -> Dict[str, Any]:
        """
        比较两个文件的关联关系
        
        Args:
            file1: 第一个文件
            file2: 第二个文件
        
        Returns:
            关联关系
        """
        strength = 0
        common_elements = []
        
        # 比较文本内容
        if "text" in file1["content"] and "text" in file2["content"]:
            text1 = file1["content"]["text"]
            text2 = file2["content"]["text"]
            # 简单的文本相似度分析
            common_words = self._find_common_words(text1, text2)
            if common_words:
                strength += len(common_words) / max(len(text1.split()), len(text2.split())) * 100
                common_elements.extend(common_words[:5])  # 取前5个共同词
        
        # 比较表格数据
        if "tables" in file1["content"] and "tables" in file2["content"]:
            for table1 in file1["content"]["tables"]:
                for table2 in file2["content"]["tables"]:
                    table_similarity = self._compare_tables(table1, table2)
                    strength += table_similarity * 20  # 表格相似度权重更高
        
        # 比较元数据
        if "metadata" in file1 and "metadata" in file2:
            metadata_similarity = self._compare_metadata(file1["metadata"], file2["metadata"])
            strength += metadata_similarity * 10
        
        return {
            "file1": file1["file_path"],
            "file2": file2["file_path"],
            "strength": strength,
            "common_elements": common_elements,
            "relation_type": self._determine_relation_type(strength)
        }
    
    def _find_common_words(self, text1: str, text2: str) -> List[str]:
        """
        查找两个文本的共同词
        
        Args:
            text1: 第一个文本
            text2: 第二个文本
        
        Returns:
            共同词列表
        """
        words1 = set(text1.lower().split())
        words2 = set(text2.lower().split())
        common = list(words1.intersection(words2))
        # 过滤停用词
        stop_words = set(["的", "了", "和", "是", "在", "有", "我", "他", "她", "它"])
        common = [word for word in common if word not in stop_words and len(word) > 1]
        return common
    
    def _compare_tables(self, table1: List[List[str]], table2: List[List[str]]) -> float:
        """
        比较两个表格的相似度
        
        Args:
            table1: 第一个表格
            table2: 第二个表格
        
        Returns:
            相似度
        """
        # 简化实现，比较表格大小和内容
        if not table1 or not table2:
            return 0.0
        
        rows1, cols1 = len(table1), len(table1[0]) if table1 else 0
        rows2, cols2 = len(table2), len(table2[0]) if table2 else 0
        
        # 表格结构相似度
        structure_similarity = min(rows1, rows2) / max(rows1, rows2) * min(cols1, cols2) / max(cols1, cols2)
        
        # 内容相似度
        content_similarity = 0
        min_rows = min(rows1, rows2)
        min_cols = min(cols1, cols2)
        
        for i in range(min_rows):
            for j in range(min_cols):
                if table1[i][j] == table2[i][j]:
                    content_similarity += 1
        
        total_cells = min_rows * min_cols
        content_similarity = content_similarity / total_cells if total_cells > 0 else 0
        
        return (structure_similarity + content_similarity) / 2
    
    def _compare_metadata(self, metadata1: Dict[str, Any], metadata2: Dict[str, Any]) -> float:
        """
        比较两个文件的元数据相似度
        
        Args:
            metadata1: 第一个文件的元数据
            metadata2: 第二个文件的元数据
        
        Returns:
            相似度
        """
        similarity = 0
        
        # 比较实体
        if "entities" in metadata1 and "entities" in metadata2:
            common_entities = set(metadata1["entities"]).intersection(set(metadata2["entities"]))
            similarity += len(common_entities) / max(len(metadata1["entities"]), len(metadata2["entities"]), 1)
        
        # 比较日期
        if "dates" in metadata1 and "dates" in metadata2:
            common_dates = set(metadata1["dates"]).intersection(set(metadata2["dates"]))
            similarity += len(common_dates) / max(len(metadata1["dates"]), len(metadata2["dates"]), 1)
        
        return similarity / 2
    
    def _determine_relation_type(self, strength: float) -> str:
        """
        根据关联强度确定关系类型
        
        Args:
            strength: 关联强度
        
        Returns:
            关系类型
        """
        if strength > 70:
            return "strong"
        elif strength > 30:
            return "medium"
        else:
            return "weak"
    
    def _generate_summary(self, relations: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        生成分析摘要
        
        Args:
            relations: 关联关系列表
        
        Returns:
            摘要
        """
        strong_relations = [r for r in relations if r["relation_type"] == "strong"]
        medium_relations = [r for r in relations if r["relation_type"] == "medium"]
        weak_relations = [r for r in relations if r["relation_type"] == "weak"]
        
        return {
            "total_relations": len(relations),
            "strong_relations": len(strong_relations),
            "medium_relations": len(medium_relations),
            "weak_relations": len(weak_relations),
            "top_relations": relations[:3]  # 前3个最强关联
        }
    
    def get_analysis_result(self, analysis_id: str) -> Optional[Dict[str, Any]]:
        """
        获取分析结果
        
        Args:
            analysis_id: 分析ID
        
        Returns:
            分析结果
        """
        return self.analysis_results.get(analysis_id)


# 创建全局跨文件分析器实例
cross_file_analyzer = CrossFileAnalyzer()
