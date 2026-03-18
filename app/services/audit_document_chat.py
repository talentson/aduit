import json
import os
from typing import List, Dict, Any, Optional
from datetime import datetime
from app.services.llm_service import llm_manager
from app.services.document_generator import document_manager
from app.services.audit_rules_database import audit_rules_database as rules_db
from app.core.logger import logger


class AuditDocumentChat:
    """审计文书AI对话助手 - 支持审计通知书、审计报告等文书编写"""
    
    def __init__(self):
        self.conversations: Dict[str, List[Dict]] = {}
        self.document_templates = {
            "审计通知书": self._generate_notification_prompt,
            "审计报告": self._generate_report_prompt,
            "审计决定": self._generate_decision_prompt,
            "审计移送处理书": self._generate_transfer_prompt,
            "审计建议": self._generate_suggestion_prompt,
            "审计底稿": self._generate_working_paper_prompt
        }
        
    def create_session(self, session_id: str, project_info: Dict) -> Dict:
        """创建新的对话会话"""
        self.conversations[session_id] = [
            {
                "role": "system",
                "content": self._build_system_prompt(project_info)
            }
        ]
        return {"session_id": session_id, "status": "created"}
    
    def _build_system_prompt(self, project_info: Dict) -> str:
        """构建系统提示"""
        project_name = project_info.get("project_name", "")
        audit_target = project_info.get("audit_target", "")
        audit_period = project_info.get("audit_period", "")
        
        return f"""你是一位专业的审计助手，擅长编写各类审计文书，包括审计通知书、审计报告、审计决定等。

当前项目信息:
- 项目名称: {project_name}
- 审计对象: {audit_target}  
- 审计期间: {audit_period}

你的职责:
1. 根据用户需求，协助编写审计文书
2. 提供专业的审计建议和修改意见
3. 解释审计相关法规政策
4. 帮助用户完善审计工作底稿

请使用正式、专业的语言风格，保持客观公正的态度。
"""
    
    def chat(
        self,
        session_id: str,
        message: str,
        document_type: Optional[str] = None,
        context: Optional[Dict] = None
    ) -> Dict[str, Any]:
        """处理对话消息"""
        
        # 确保会话存在
        if session_id not in self.conversations:
            self.create_session(session_id, context or {})
        
        conversation = self.conversations[session_id]
        
        # 添加用户消息
        conversation.append({
            "role": "user",
            "content": message
        })
        
        # 如果指定了文书类型，生成相关内容
        response_content = ""
        
        if document_type and document_type in self.document_templates:
            # 生成文书草稿
            response_content = self.document_templates[document_type](message, context or {})
        else:
            # 普通对话
            response_content = self._generate_response(conversation)
        
        # 添加助手回复
        conversation.append({
            "role": "assistant", 
            "content": response_content,
            "document_type": document_type
        })
        
        # 限制对话历史长度
        if len(conversation) > 20:
            conversation = [conversation[0]] + conversation[-19:]
            self.conversations[session_id] = conversation
        
        return {
            "session_id": session_id,
            "response": response_content,
            "document_type": document_type,
            "timestamp": datetime.now().isoformat()
        }
    
    def _generate_response(self, conversation: List[Dict]) -> str:
        """生成回复"""
        try:
            # 构造消息列表
            messages = [{"role": c["role"], "content": c["content"]} for c in conversation]
            
            result = llm_manager.chat(
                model="ollama",
                messages=messages,
                temperature=0.7
            )
            return result
        except Exception as e:
            logger.error(f"对话生成失败: {str(e)}")
            return f"抱歉，处理您的请求时出现错误: {str(e)}"
    
    def _generate_notification_prompt(self, message: str, context: Dict) -> str:
        """生成审计通知书"""
        project_name = context.get("project_name", "")
        audit_target = context.get("audit_target", "")
        audit_period = context.get("audit_period", "")
        
        prompt = f"""请帮我编写一份审计通知书（审计通知书格式）。

项目信息:
- 审计项目名称: {project_name}
- 被审计单位: {audit_target}
- 审计期间: {audit_period}

用户需求: {message}

请按照规范的审计通知书格式编写，包括:
1. 主送单位
2. 审计依据
3. 审计内容及范围
4. 审计时间
5. 需要提供的资料
6. 审计组联系人及联系方式

请以JSON格式输出:
{{
    "title": "文书标题",
    "content": "完整文书内容",
    "key_points": ["关键要点1", "要点2"]
}}
"""
        
        try:
            result = llm_manager.generate(
                model="ollama",
                prompt=prompt,
                temperature=0.3,
                max_tokens=2000
            )
            return self._extract_json_content(result)
        except Exception as e:
            return f"生成失败: {str(e)}"
    
    def _generate_report_prompt(self, message: str, context: Dict) -> str:
        """生成审计报告"""
        issues = context.get("issues", [])
        project_name = context.get("project_name", "")
        audit_target = context.get("audit_target", "")
        
        issues_text = ""
        if issues:
            issues_text = "\n发现的主要问题:\n"
            for i, issue in enumerate(issues[:5], 1):
                issues_text += f"{i}. {issue.get('name', '')} - {issue.get('severity', '')}\n"
                issues_text += f"   {issue.get('description', '')}\n"
        
        prompt = f"""请帮我编写一份审计报告。

项目信息:
- 审计项目: {project_name}
- 被审计单位: {audit_target}
{issues_text}

用户需求: {message}

请按照审计报告规范格式编写，包括:
1. 审计背景
2. 审计依据
3. 审计发现的主要问题（逐项列出）
4. 审计建议
5. 被审计单位意见

请以JSON格式输出:
{{
    "title": "报告标题",
    "sections": [
        {{"title": "章节标题", "content": "章节内容"}}
    ],
    "full_content": "完整报告文本"
}}
"""
        
        try:
            result = llm_manager.generate(
                model="ollama",
                prompt=prompt,
                temperature=0.3,
                max_tokens=3000
            )
            return self._extract_json_content(result)
        except Exception as e:
            return f"生成失败: {str(e)}"
    
    def _generate_decision_prompt(self, message: str, context: Dict) -> str:
        """生成审计决定"""
        issues = context.get("issues", [])
        
        prompt = f"""请帮我编写审计决定书。

发现的问题及处理建议:
{chr(10).join([f'- {i.get("name", "")}: 处理建议 {i.get("handling_basis", [""])[0] if i.get("handling_basis") else "依据法规处理"}' for i in issues[:5]])}

用户需求: {message}

请按规范格式编写审计决定书，包括:
1. 被审计单位
2. 审计决定事项
3. 具体处理处罚决定
4. 权利告知

请输出JSON格式:
{{
    "title": "审计决定书标题",
    "content": "完整内容",
    "decisions": ["决定事项1", "决定事项2"]
}}
"""
        
        try:
            result = llm_manager.generate(
                model="ollama",
                prompt=prompt,
                temperature=0.3,
                max_tokens=2000
            )
            return self._extract_json_content(result)
        except Exception as e:
            return f"生成失败: {str(e)}"
    
    def _generate_transfer_prompt(self, message: str, context: Dict) -> str:
        """生成审计移送处理书"""
        prompt = f"""请帮我编写审计移送处理书。

用户需求: {message}

需要移送的情形:
- 涉及违纪违法需要追究责任的
- 涉嫌犯罪需要移送司法机关的
- 需要移送主管部门处理的

请按规范格式编写。
"""
        
        try:
            result = llm_manager.generate(
                model="ollama",
                prompt=prompt,
                temperature=0.3,
                max_tokens=1500
            )
            return self._extract_json_content(result)
        except Exception as e:
            return f"生成失败: {str(e)}"
    
    def _generate_suggestion_prompt(self, message: str, context: Dict) -> str:
        """生成审计建议书"""
        issues = context.get("issues", [])
        
        prompt = f"""请帮我编写审计建议书。

发现的问题:
{chr(10).join([f'- {i.get("name", "")}: {i.get("description", "")}' for i in issues[:5]])}

用户需求: {message}

请针对问题提出具体可操作的整改建议。
"""
        
        try:
            result = llm_manager.generate(
                model="ollama",
                prompt=prompt,
                temperature=0.5,
                max_tokens=2000
            )
            return self._extract_json_content(result)
        except Exception as e:
            return f"生成失败: {str(e)}"
    
    def _generate_working_paper_prompt(self, message: str, context: Dict) -> str:
        """生成审计工作底稿"""
        prompt = f"""请帮我编写审计工作底稿。

用户需求: {message}

审计工作底稿应包括:
1. 审计事项
2. 审计过程记录
3. 审计结论
4. 审计人员签字

请提供模板或示例。
"""
        
        try:
            result = llm_manager.generate(
                model="ollama",
                prompt=prompt,
                temperature=0.5,
                max_tokens=1500
            )
            return self._extract_json_content(result)
        except Exception as e:
            return f"生成失败: {str(e)}"
    
    def _extract_json_content(self, text: str) -> str:
        """提取JSON内容"""
        import re
        try:
            json_match = re.search(r'\{[\s\S]*\}', text)
            if json_match:
                json_obj = json.loads(json_match.group())
                return json.dumps(json_obj, ensure_ascii=False, indent=2)
        except:
            pass
        return text
    
    def generate_document(
        self,
        document_type: str,
        project_info: Dict,
        issues: Optional[List[Dict]] = None
    ) -> Dict[str, Any]:
        """生成完整文书"""
        
        context = {
            **project_info,
            "issues": issues or []
        }
        
        if document_type not in self.document_templates:
            return {"error": f"不支持的文书类型: {document_type}"}
        
        prompt_func = self.document_templates[document_type]
        
        # 构造完整提示
        full_prompt = f"请生成{document_type}。项目信息: {json.dumps(context, ensure_ascii=False)}"
        
        try:
            result = llm_manager.generate(
                model="ollama",
                prompt=full_prompt,
                temperature=0.3,
                max_tokens=3000
            )
            
            return {
                "document_type": document_type,
                "content": result,
                "project_info": project_info
            }
        except Exception as e:
            return {"error": str(e)}
    
    def get_conversation_history(self, session_id: str) -> List[Dict]:
        """获取对话历史"""
        return self.conversations.get(session_id, [])
    
    def clear_session(self, session_id: str) -> bool:
        """清除会话"""
        if session_id in self.conversations:
            del self.conversations[session_id]
            return True
        return False
    
    def search_legal_basis(self, keyword: str) -> List[Dict]:
        """搜索法规依据"""
        return rules_db.search_rules(keyword, limit=10)


# 创建全局实例
audit_document_chat = AuditDocumentChat()
