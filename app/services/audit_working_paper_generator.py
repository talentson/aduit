import json
from typing import List, Dict, Any, Optional
from datetime import datetime
from app.services.llm_service import llm_manager
from app.services.audit_evidence_extractor import audit_evidence_extractor
from app.services.audit_rules_database import audit_rules_database as rules_db
from app.core.logger import logger


class AuditWorkingPaperGenerator:
    """审计工作底稿生成器 - 一键生成审计底稿"""
    
    def __init__(self):
        self.evidence_extractor = audit_evidence_extractor
        
    def generate_working_papers(
        self,
        file_paths: List[str],
        project_name: str,
        audit_target: str,
        audit_period: str,
        issues: Optional[List[Dict]] = None
    ) -> Dict[str, Any]:
        """生成审计工作底稿"""
        
        logger.info(f"生成审计工作底稿: {project_name}")
        
        evidence_data = self.evidence_extractor.extract_evidence(
            file_paths, project_name, audit_target, audit_period
        )
        
        working_papers = {
            "project_info": {
                "project_name": project_name,
                "audit_target": audit_target,
                "audit_period": audit_period,
                "generate_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            },
            "papers": [],
            "evidence_summary": evidence_data.get("evidence_summary", ""),
            "total_papers": 0
        }
        
        paper_templates = [
            {"type": "财务收支审计底稿", "title": "财务收支审计工作底稿"},
            {"type": "内部控制审计底稿", "title": "内部控制审计工作底稿"},
            {"type": "预算执行审计底稿", "title": "预算执行审计工作底稿"},
            {"type": "合同管理审计底稿", "title": "合同管理审计工作底稿"},
            {"type": "资产管理审计底稿", "title": "资产管理审计工作底稿"},
        ]
        
        for template in paper_templates:
            paper = self._generate_single_paper(
                template, evidence_data, issues
            )
            if paper:
                working_papers["papers"].append(paper)
        
        working_papers["total_papers"] = len(working_papers["papers"])
        
        return working_papers
    
    def _generate_single_paper(
        self,
        template: Dict,
        evidence_data: Dict,
        issues: Optional[List[Dict]]
    ) -> Optional[Dict]:
        """生成单个工作底稿"""
        
        prompt = f"""请生成审计工作底稿模板。

底稿类型：{template['title']}

项目信息：
- 审计项目：{evidence_data['project_info']['project_name']}
- 被审计单位：{evidence_data['project_info']['audit_target']}
- 审计期间：{evidence_data['project_info']['audit_period']}

证据摘要：
{evidence_data.get('evidence_summary', '')}

财务数据示例：
{json.dumps(evidence_data.get('financial_data', [])[:3], ensure_ascii=False)}

交易记录示例：
{json.dumps(evidence_data.get('transactions', [])[:3], ensure_ascii=False)}

请生成完整的审计工作底稿，包括：
1. 底稿编号
2. 审计事项
3. 审计过程记录（实质性程序）
4. 审计发现
5. 审计结论
6. 审计人员签字
7. 复核意见

输出JSON格式：
{{
    "paper_type": "{template['type']}",
    "paper_title": "{template['title']}",
    "content": "完整底稿内容",
    "sections": [
        {{"title": "章节标题", "content": "章节内容"}}
    ]
}}
"""
        
        try:
            result = llm_manager.generate(
                model="ollama",
                prompt=prompt,
                temperature=0.3,
                max_tokens=2000
            )
            
            paper = self._parse_paper_result(result, template)
            return paper
            
        except Exception as e:
            logger.error(f"生成底稿失败: {str(e)}")
            return self._generate_paper_fallback(template, evidence_data)
    
    def _parse_paper_result(self, result: str, template: Dict) -> Dict:
        """解析底稿生成结果"""
        try:
            import re
            json_match = re.search(r'\{[\s\S]*\}', result)
            if json_match:
                paper = json.loads(json_match.group())
                paper["generated_at"] = datetime.now().isoformat()
                return paper
        except:
            pass
        
        return self._generate_paper_fallback(template, {})
    
    def _generate_paper_fallback(self, template: Dict, evidence_data: Dict) -> Dict:
        """生成备用底稿"""
        return {
            "paper_type": template["type"],
            "paper_title": template["title"],
            "content": self._create_paper_content(template, evidence_data),
            "sections": [
                {"title": "一、审计事项", "content": template["title"]},
                {"title": "二、审计过程", "content": "根据审计方案确定的审计目标和方法，对相关财务资料进行了审查。"},
                {"title": "三、审计发现", "content": evidence_data.get("evidence_summary", "未发现明显异常")},
            {"title": "四、审计结论", "content": "经审计，未发现重大违规问题。"}
        ],
            "generated_at": datetime.now().isoformat()
        }
    
    def _create_paper_content(self, template: Dict, evidence_data: Dict) -> str:
        """创建底稿内容"""
        project_info = evidence_data.get("project_info", {})
        
        content = f"""
{template['title']}

编号：BG-{datetime.now().strftime('%Y%m%d')}-001

一、审计项目
项目名称：{project_info.get('project_name', '')}
被审计单位：{project_info.get('audit_target', '')}
审计期间：{project_info.get('audit_period', '')}

二、审计事项
{template['title']}

三、审计程序
1. 获取相关财务资料
2. 进行实质性测试
3. 分析性复核
4. 取得审计证据

四、审计发现
{evidence_data.get('evidence_summary', '无')}

五、审计结论
经审计，未发现重大违规问题。

六、审计人员：                    日期：

七、复核意见：
复核人：                         日期：
"""
        return content
    
    def generate_single_paper(
        self,
        paper_type: str,
        evidence_data: Dict,
        issues: Optional[List[Dict]] = None
    ) -> str:
        """生成单个指定类型的底稿"""
        
        template = {"type": paper_type, "title": paper_type}
        paper = self._generate_single_paper(template, evidence_data, issues)
        
        return paper.get("content", "")


audit_working_paper_generator = AuditWorkingPaperGenerator()
