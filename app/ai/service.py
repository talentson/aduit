import asyncio
import json
import os
import time
from typing import Any, Callable, Dict, List, Optional


class LLMManager:
    """大模型管理器 - 统一管理不同大模型的调用"""

    def __init__(self):
        self.models = {
            "openai": self._get_openai_client,
            "ollama": self._get_ollama_client,
            "deepseek": self._get_deepseek_client,
            "moonshot": self._get_moonshot_client,
            "baidu": self._get_baidu_client,
            "alibaba": self._get_alibaba_client,
        }
        self.clients = {}

    def _get_openai_client(self):
        """获取OpenAI客户端"""
        try:
            from openai import OpenAI

            api_key = os.environ.get("OPENAI_API_KEY")
            if api_key:
                return OpenAI(api_key=api_key)
            return None
        except ImportError:
            return None

    def _get_ollama_client(self):
        """获取Ollama客户端"""
        try:
            import requests

            return requests
        except ImportError:
            return None

    def _get_deepseek_client(self):
        """获取DeepSeek客户端"""
        try:
            import requests

            return requests
        except ImportError:
            return None

    def _get_moonshot_client(self):
        """获取Moonshot客户端"""
        try:
            import requests

            return requests
        except ImportError:
            return None

    def _get_baidu_client(self):
        """获取百度客户端"""
        try:
            import requests

            return requests
        except ImportError:
            return None

    def _get_alibaba_client(self):
        """获取阿里巴巴客户端"""
        try:
            import requests

            return requests
        except ImportError:
            return None

    def get_client(self, model_type: str):
        """获取指定类型的客户端"""
        if model_type not in self.clients:
            client_factory = self.models.get(model_type)
            if client_factory:
                self.clients[model_type] = client_factory()
        return self.clients.get(model_type)

    def chat(
        self,
        model: str,
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 1000,
    ) -> str:
        """聊天功能"""
        if model.startswith("openai"):
            return self._chat_openai(model, messages, temperature, max_tokens)
        elif model.startswith("ollama"):
            return self._chat_ollama(model, messages, temperature, max_tokens)
        elif model.startswith("deepseek"):
            return self._chat_deepseek(model, messages, temperature, max_tokens)
        elif model.startswith("moonshot"):
            return self._chat_moonshot(model, messages, temperature, max_tokens)
        elif model.startswith("baidu"):
            return self._chat_baidu(model, messages, temperature, max_tokens)
        elif model.startswith("alibaba"):
            return self._chat_alibaba(model, messages, temperature, max_tokens)
        else:
            return "不支持的模型类型"

    def _chat_openai(
        self, model: str, messages: List[Dict[str, str]], temperature: float, max_tokens: int
    ) -> str:
        """OpenAI聊天"""
        client = self.get_client("openai")
        if not client:
            return "OpenAI客户端未初始化"

        try:
            model_name = model.split("-")[1] if "-" in model else "gpt-3.5-turbo"
            response = client.chat.completions.create(
                model=model_name, messages=messages, temperature=temperature, max_tokens=max_tokens
            )
            return response.choices[0].message.content
        except Exception as e:
            return f"OpenAI调用失败: {str(e)}"

    def _chat_ollama(
        self, model: str, messages: List[Dict[str, str]], temperature: float, max_tokens: int
    ) -> str:
        """Ollama聊天"""
        client = self.get_client("ollama")
        if not client:
            return "Ollama客户端未初始化"

        try:
            model_name = model.split("-")[1] if "-" in model else "llama3"
            response = client.post(
                "http://localhost:11434/api/chat",
                json={
                    "model": model_name,
                    "messages": messages,
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                },
            )
            if response.status_code == 200:
                return response.json().get("message", {}).get("content", "")
            return f"Ollama调用失败: {response.text}"
        except Exception as e:
            return f"Ollama调用失败: {str(e)}"

    def _chat_deepseek(
        self, model: str, messages: List[Dict[str, str]], temperature: float, max_tokens: int
    ) -> str:
        """DeepSeek聊天"""
        client = self.get_client("deepseek")
        if not client:
            return "DeepSeek客户端未初始化"

        try:
            # 使用配置的API密钥
            api_key = os.environ.get("DEEPSEEK_API_KEY")
            if not api_key:
                return "DeepSeek API密钥未设置，请在环境变量中设置 DEEPSEEK_API_KEY"

            response = client.post(
                "https://api.deepseek.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": "deepseek-chat",
                    "messages": messages,
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                },
            )
            if response.status_code == 200:
                return response.json().get("choices", [{}])[0].get("message", {}).get("content", "")
            return f"DeepSeek调用失败: {response.text}"
        except Exception as e:
            return f"DeepSeek调用失败: {str(e)}"

    def _chat_moonshot(
        self, model: str, messages: List[Dict[str, str]], temperature: float, max_tokens: int
    ) -> str:
        """Moonshot聊天"""
        client = self.get_client("moonshot")
        if not client:
            return "Moonshot客户端未初始化"

        try:
            api_key = os.environ.get("MOONSHOT_API_KEY")
            if not api_key:
                return "Moonshot API密钥未设置"

            response = client.post(
                "https://api.moonshot.cn/v1/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": "moonshot-v1-8k",
                    "messages": messages,
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                },
            )
            if response.status_code == 200:
                return response.json().get("choices", [{}])[0].get("message", {}).get("content", "")
            return f"Moonshot调用失败: {response.text}"
        except Exception as e:
            return f"Moonshot调用失败: {str(e)}"

    def _chat_baidu(
        self, model: str, messages: List[Dict[str, str]], temperature: float, max_tokens: int
    ) -> str:
        """百度聊天"""
        client = self.get_client("baidu")
        if not client:
            return "百度客户端未初始化"

        try:
            api_key = os.environ.get("BAIDU_API_KEY")
            secret_key = os.environ.get("BAIDU_SECRET_KEY")
            if not api_key or not secret_key:
                return "百度API密钥未设置"

            # 获取access token
            token_response = client.post(
                "https://aip.baidubce.com/oauth/2.0/token",
                params={
                    "grant_type": "client_credentials",
                    "client_id": api_key,
                    "client_secret": secret_key,
                },
            )
            access_token = token_response.json().get("access_token")
            if not access_token:
                return "获取百度access token失败"

            response = client.post(
                "https://aip.baidubce.com/rpc/2.0/ai_custom/v1/wenxinworkshop/chat/completions",
                params={"access_token": access_token},
                json={
                    "messages": messages,
                    "temperature": temperature,
                    "max_output_tokens": max_tokens,
                },
            )
            if response.status_code == 200:
                return response.json().get("result", "")
            return f"百度调用失败: {response.text}"
        except Exception as e:
            return f"百度调用失败: {str(e)}"

    def _chat_alibaba(
        self, model: str, messages: List[Dict[str, str]], temperature: float, max_tokens: int
    ) -> str:
        """阿里巴巴聊天"""
        client = self.get_client("alibaba")
        if not client:
            return "阿里巴巴客户端未初始化"

        try:
            api_key = os.environ.get("ALIBABA_API_KEY")
            if not api_key:
                return "阿里巴巴API密钥未设置"

            response = client.post(
                "https://ark.cn-beijing.volces.com/api/v3/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": "ep-20240507155444-9w9w7",
                    "messages": messages,
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                },
            )
            if response.status_code == 200:
                return response.json().get("choices", [{}])[0].get("message", {}).get("content", "")
            return f"阿里巴巴调用失败: {response.text}"
        except Exception as e:
            return f"阿里巴巴调用失败: {str(e)}"

    def generate(
        self, model: str, prompt: str, temperature: float = 0.7, max_tokens: int = 1000
    ) -> str:
        """生成文本"""
        messages = [
            {"role": "system", "content": "你是一个专业的审计助手，精通审计法规和实务。"},
            {"role": "user", "content": prompt},
        ]
        return self.chat(model, messages, temperature, max_tokens)


class AuditAIAssistant:
    """审计AI助手"""

    def __init__(self, llm_manager: LLMManager):
        self.llm_manager = llm_manager

    def analyze_audit_issues(
        self, issues: List[Dict[str, Any]], project_name: str, audit_target: str, audit_period: str
    ) -> str:
        """分析审计问题"""
        # 限制问题数量，提高分析效率
        max_issues = 20
        limited_issues = issues[:max_issues]

        # 按严重程度分组问题
        severity_groups = {"重大": [], "重要": [], "一般": []}
        for issue in limited_issues:
            severity = issue.get("severity", "一般")
            if severity in severity_groups:
                severity_groups[severity].append(issue)

        # 构建提示词
        prompt = f"""你是一名专业的审计专家，负责对审计分析结果进行深度分析和总结。

审计项目：{project_name}
审计对象：{audit_target}
审计期间：{audit_period}

请根据以下发现的审计问题，进行综合分析：

"""

        # 按严重程度排序输出问题
        for severity in ["重大", "重要", "一般"]:
            if severity_groups[severity]:
                prompt += f"【{severity}问题】\n"
                for i, issue in enumerate(severity_groups[severity], 1):
                    prompt += f"{i}. 类别：{issue.get('category', '未分类')}"
                    prompt += f"\n   描述：{issue.get('description', '无')}"
                    prompt += f"\n   依据：{', '.join(issue.get('regulations', [])[:2])}"
                    prompt += "\n"

        if len(issues) > max_issues:
            prompt += f"... 等共{len(issues)}个问题\n\n"

        prompt += """
请提供以下分析：
1. 综合评价：对审计发现的问题进行整体评价，分析问题的严重程度和影响范围
2. 问题关联：分析不同问题之间的关联关系，是否存在系统性问题
3. 风险评估：评估这些问题可能带来的风险和后果
4. 改进建议：基于发现的问题，提出具体的改进措施和建议
5. 优先级建议：对需要优先处理的问题进行排序
6. 合规建议：针对发现的问题，提供具体的合规建议和整改方案

请提供专业、客观、全面的分析，使用中文回答，控制在800字以内。
"""

        # 尝试使用不同的模型，优先使用本地模型
        models = ["ollama-llama3", "ollama-phi3", "openai-gpt4o"]

        for model in models:
            try:
                result = self.llm_manager.chat(
                    model,
                    [
                        {
                            "role": "system",
                            "content": "你是一名专业的审计专家，精通审计法规和实务，能够提供专业的审计分析和建议。",
                        },
                        {"role": "user", "content": prompt},
                    ],
                    temperature=0.2,
                    max_tokens=1500,
                )
                return result
            except Exception as e:
                continue

        # 如果所有模型都失败，返回默认分析
        return "AI分析暂时不可用，已使用规则引擎进行分析。请检查大模型配置或网络连接。"

    def generate_audit_opinion(self, analysis_result: Dict[str, Any]) -> str:
        """生成审计意见"""
        issues = analysis_result.get("issues", [])
        project_name = analysis_result.get("project_name", "未知项目")
        audit_target = analysis_result.get("audit_target", "未知对象")
        audit_period = analysis_result.get("audit_period", "未知期间")

        prompt = f"""你是一名专业的审计师，负责根据审计分析结果生成审计意见。

审计项目：{project_name}
审计对象：{audit_target}
审计期间：{audit_period}

审计发现：
- 共发现 {len(issues)} 个问题
- 重大问题：{sum(1 for i in issues if i.get('severity') == '重大')} 个
- 重要问题：{sum(1 for i in issues if i.get('severity') == '重要')} 个
- 一般问题：{sum(1 for i in issues if i.get('severity') == '一般')} 个

请生成一份专业的审计意见，包括：
1. 审计意见类型（无保留意见、保留意见、否定意见或无法表示意见）
2. 审计意见正文
3. 强调事项（如有）
4. 其他事项（如有）

请使用中文回答，格式规范，专业客观。
"""

        try:
            result = self.llm_manager.generate(
                "ollama-llama3", prompt, temperature=0.3, max_tokens=1000
            )
            return result
        except Exception as e:
            return f"生成审计意见失败: {str(e)}"


class AuditDocumentChat:
    """审计文档聊天"""

    def __init__(self, llm_manager: LLMManager):
        self.llm_manager = llm_manager

    def chat_with_document(
        self, document_content: str, user_question: str, history: List[Dict[str, str]] = None
    ) -> str:
        """与文档聊天"""
        if history is None:
            history = []

        # 限制文档内容长度
        max_document_length = 5000
        if len(document_content) > max_document_length:
            document_content = document_content[:max_document_length] + "...（文档内容已截断）"

        # 构建提示词
        prompt = f"""你是一名专业的审计助手，负责根据文档内容回答用户问题。

文档内容：
{document_content}

用户问题：{user_question}

请基于文档内容回答用户问题，确保回答准确、专业、简洁。如果文档中没有相关信息，请明确说明。
"""

        try:
            result = self.llm_manager.chat(
                "ollama-llama3",
                [
                    {"role": "system", "content": "你是一名专业的审计助手，精通审计法规和实务。"},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.3,
                max_tokens=1000,
            )
            return result
        except Exception as e:
            return f"文档聊天失败: {str(e)}"

    def summarize_document(self, document_content: str) -> str:
        """总结文档内容"""
        # 限制文档内容长度
        max_document_length = 10000
        if len(document_content) > max_document_length:
            document_content = document_content[:max_document_length] + "...（文档内容已截断）"

        prompt = f"""你是一名专业的审计助手，负责总结文档内容。

请对以下文档内容进行总结，包括：
1. 文档主要内容和结构
2. 关键信息和数据
3. 重要结论和发现
4. 可能的审计关注点

文档内容：
{document_content}

请使用中文回答，总结要全面、准确、简洁，控制在500字以内。
"""

        try:
            result = self.llm_manager.generate(
                "ollama-llama3", prompt, temperature=0.3, max_tokens=800
            )
            return result
        except Exception as e:
            return f"文档总结失败: {str(e)}"


class AIService:
    """AI服务 - 统一管理AI相关功能"""

    def __init__(self):
        self.llm_manager = LLMManager()
        self.audit_assistant = AuditAIAssistant(self.llm_manager)
        self.document_chat = AuditDocumentChat(self.llm_manager)

    def analyze_audit_issues(
        self, issues: List[Dict[str, Any]], project_name: str, audit_target: str, audit_period: str
    ) -> str:
        """分析审计问题"""
        return self.audit_assistant.analyze_audit_issues(
            issues, project_name, audit_target, audit_period
        )

    def generate_audit_opinion(self, analysis_result: Dict[str, Any]) -> str:
        """生成审计意见"""
        return self.audit_assistant.generate_audit_opinion(analysis_result)

    def chat_with_document(
        self, document_content: str, user_question: str, history: List[Dict[str, str]] = None
    ) -> str:
        """与文档聊天"""
        return self.document_chat.chat_with_document(document_content, user_question, history)

    def summarize_document(self, document_content: str) -> str:
        """总结文档内容"""
        return self.document_chat.summarize_document(document_content)

    def generate_text(
        self,
        prompt: str,
        model: str = "ollama-llama3",
        temperature: float = 0.7,
        max_tokens: int = 1000,
    ) -> str:
        """生成文本"""
        return self.llm_manager.generate(model, prompt, temperature, max_tokens)

    def chat(
        self,
        messages: List[Dict[str, str]],
        model: str = "ollama-llama3",
        temperature: float = 0.7,
        max_tokens: int = 1000,
    ) -> str:
        """聊天"""
        return self.llm_manager.chat(model, messages, temperature, max_tokens)


# 全局AI服务实例
ai_service = AIService()
