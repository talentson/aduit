"""
LLM服务适配器
支持多提供商切换的统一接口
"""

from typing import Optional, Dict, Any, List
from abc import ABC, abstractmethod
import json

from app.core.logger import logger
from app.services.llm_service import LLMService, ModelConfig


class LLMAdapterError(Exception):
    """LLM适配器异常"""
    pass


class LLMClientInterface(ABC):
    """LLM客户端接口"""
    
    @abstractmethod
    async def generate(
        self,
        prompt: str,
        temperature: float = 0.7,
        max_tokens: int = 4000,
        **kwargs
    ) -> str:
        """生成文本"""
        pass
    
    @abstractmethod
    async def generate_with_context(
        self,
        prompt: str,
        context: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: int = 4000,
        **kwargs
    ) -> str:
        """带上下文的生成"""
        pass


class OllamaClient(LLMClientInterface):
    """Ollama客户端(本地部署)"""
    
    def __init__(self, base_url: str = "http://localhost:11434", model: str = "llama2"):
        self.base_url = base_url
        self.model = model
    
    async def generate(
        self,
        prompt: str,
        temperature: float = 0.7,
        max_tokens: int = 4000,
        **kwargs
    ) -> str:
        """生成文本"""
        import aiohttp
        
        payload = {
            "model": self.model,
            "prompt": prompt,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens
            }
        }
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    f"{self.base_url}/api/generate",
                    json=payload
                ) as response:
                    if response.status == 200:
                        result = await response.json()
                        return result.get("response", "")
                    else:
                        raise LLMAdapterError(f"Ollama API error: {response.status}")
        except Exception as e:
            logger.error(f"Ollama生成失败: {e}")
            raise LLMAdapterError(f"Ollama服务不可用: {e}")
    
    async def generate_with_context(
        self,
        prompt: str,
        context: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: int = 4000,
        **kwargs
    ) -> str:
        """带上下文的生成"""
        if context:
            full_prompt = f"背景信息:\n{context}\n\n任务:\n{prompt}"
        else:
            full_prompt = prompt
        
        return await self.generate(full_prompt, temperature, max_tokens, **kwargs)


class OpenAIClient(LLMClientInterface):
    """OpenAI客户端(云服务)"""
    
    def __init__(self, api_key: str, model: str = "gpt-4", base_url: str = "https://api.openai.com/v1"):
        self.api_key = api_key
        self.model = model
        self.base_url = base_url
    
    async def generate(
        self,
        prompt: str,
        temperature: float = 0.7,
        max_tokens: int = 4000,
        **kwargs
    ) -> str:
        """生成文本"""
        import aiohttp
        
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}"
        }
        
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": temperature,
            "max_tokens": max_tokens
        }
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    f"{self.base_url}/chat/completions",
                    headers=headers,
                    json=payload
                ) as response:
                    if response.status == 200:
                        result = await response.json()
                        return result["choices"][0]["message"]["content"]
                    else:
                        error_text = await response.text()
                        raise LLMAdapterError(f"OpenAI API error: {error_text}")
        except Exception as e:
            logger.error(f"OpenAI生成失败: {e}")
            raise LLMAdapterError(f"OpenAI服务不可用: {e}")
    
    async def generate_with_context(
        self,
        prompt: str,
        context: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: int = 4000,
        **kwargs
    ) -> str:
        """带上下文的生成"""
        messages = []
        
        if context:
            messages.append({
                "role": "system",
                "content": f"背景信息:\n{context}"
            })
        
        messages.append({
            "role": "user",
            "content": prompt
        })
        
        import aiohttp
        
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}"
        }
        
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens
        }
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    f"{self.base_url}/chat/completions",
                    headers=headers,
                    json=payload
                ) as response:
                    if response.status == 200:
                        result = await response.json()
                        return result["choices"][0]["message"]["content"]
                    else:
                        error_text = await response.text()
                        raise LLMAdapterError(f"OpenAI API error: {error_text}")
        except Exception as e:
            logger.error(f"OpenAI生成失败: {e}")
            raise LLMAdapterError(f"OpenAI服务不可用: {e}")


class LLMAdapter:
    """LLM服务适配器"""
    
    def __init__(self, provider: str = "ollama", **kwargs):
        """
        初始化LLM适配器
        
        Args:
            provider: 提供商(ollama/openai)
            **kwargs: 客户端配置参数
        """
        self.provider = provider
        self.client = self._create_client(provider, **kwargs)
    
    def _create_client(self, provider: str, **kwargs) -> LLMClientInterface:
        """创建LLM客户端"""
        if provider == "ollama":
            return OllamaClient(
                base_url=kwargs.get("base_url", "http://localhost:11434"),
                model=kwargs.get("model", "llama2")
            )
        elif provider == "openai":
            api_key = kwargs.get("api_key")
            if not api_key:
                raise ValueError("OpenAI API key is required")
            
            return OpenAIClient(
                api_key=api_key,
                model=kwargs.get("model", "gpt-4"),
                base_url=kwargs.get("base_url", "https://api.openai.com/v1")
            )
        else:
            raise ValueError(f"不支持的LLM提供商: {provider}")
    
    async def generate_audit_plan(
        self,
        project_info: Dict[str, Any],
        knowledge_context: Optional[Dict[str, Any]] = None,
        enable_web_search: bool = False
    ) -> Dict[str, Any]:
        """
        生成审计实施方案
        
        Args:
            project_info: 项目信息
            knowledge_context: 知识库上下文
            enable_web_search: 是否启用网络搜索
            
        Returns:
            生成的计划内容
        """
        # 构建提示词
        prompt = self._build_plan_prompt(project_info, knowledge_context)
        
        # 构建上下文
        context = None
        if knowledge_context:
            context = self._format_knowledge_context(knowledge_context)
        
        # 调用LLM
        try:
            response = await self.client.generate_with_context(
                prompt=prompt,
                context=context,
                temperature=0.7,
                max_tokens=4000
            )
            
            # 解析响应
            return self._parse_plan_response(response)
        
        except LLMAdapterError as e:
            logger.error(f"生成审计计划失败: {e}")
            raise
    
    async def analyze_document(
        self,
        content: str,
        knowledge_context: Optional[Dict[str, Any]] = None,
        analysis_type: str = "audit_material"
    ) -> Dict[str, Any]:
        """
        分析文档内容
        
        Args:
            content: 文档内容
            knowledge_context: 知识库上下文
            analysis_type: 分析类型
            
        Returns:
            分析结果
        """
        prompt = self._build_analysis_prompt(content, analysis_type)
        
        context = None
        if knowledge_context:
            context = self._format_knowledge_context(knowledge_context)
        
        try:
            response = await self.client.generate_with_context(
                prompt=prompt,
                context=context,
                temperature=0.5,
                max_tokens=3000
            )
            
            return self._parse_analysis_response(response)
        
        except LLMAdapterError as e:
            logger.error(f"文档分析失败: {e}")
            raise
    
    async def optimize_content(
        self,
        content: str,
        optimization_type: str = "workpaper"
    ) -> Dict[str, Any]:
        """
        优化内容
        
        Args:
            content: 待优化内容
            optimization_type: 优化类型
            
        Returns:
            优化结果
        """
        prompt = self._build_optimization_prompt(content, optimization_type)
        
        try:
            response = await self.client.generate(
                prompt=prompt,
                temperature=0.3,
                max_tokens=4000
            )
            
            return self._parse_optimization_response(response)
        
        except LLMAdapterError as e:
            logger.error(f"内容优化失败: {e}")
            raise
    
    async def verify_compliance(
        self,
        content: str,
        regulations: List[str]
    ) -> Dict[str, Any]:
        """
        验证合规性
        
        Args:
            content: 待验证内容
            regulations: 法规列表
            
        Returns:
            验证结果
        """
        prompt = self._build_compliance_prompt(content, regulations)
        
        try:
            response = await self.client.generate(
                prompt=prompt,
                temperature=0.2,
                max_tokens=2000
            )
            
            return self._parse_compliance_response(response)
        
        except LLMAdapterError as e:
            logger.error(f"合规性验证失败: {e}")
            raise
    
    def _build_plan_prompt(
        self,
        project_info: Dict[str, Any],
        knowledge_context: Optional[Dict[str, Any]]
    ) -> str:
        """构建审计计划提示词"""
        prompt = f"""
请根据以下项目信息生成审计实施方案:

项目名称: {project_info.get('name', '')}
财政年度: {project_info.get('fiscal_year', '')}
项目描述: {project_info.get('description', '')}

请生成包含以下内容的审计实施方案:
1. 审计目标和范围
2. 审计重点和风险点
3. 审计方法和程序
4. 时间安排和人员分工
5. 预期成果和报告要求

请以JSON格式返回结果。
"""
        return prompt.strip()
    
    def _build_analysis_prompt(self, content: str, analysis_type: str) -> str:
        """构建分析提示词"""
        prompt = f"""
请分析以下文档内容,识别关键信息和潜在问题:

文档内容:
{content[:2000]}  # 限制长度

请提供:
1. 关键内容摘要
2. 潜在审计问题列表
3. 风险评估
4. 建议关注的重点

请以JSON格式返回结果。
"""
        return prompt.strip()
    
    def _build_optimization_prompt(self, content: str, optimization_type: str) -> str:
        """构建优化提示词"""
        prompt = f"""
请优化以下内容,使其更加专业、准确和完整:

内容:
{content}

请提供:
1. 优化后的内容
2. 修改说明
3. 改进建议

请以JSON格式返回结果。
"""
        return prompt.strip()
    
    def _build_compliance_prompt(self, content: str, regulations: List[str]) -> str:
        """构建合规性验证提示词"""
        regulations_text = "\n".join(regulations)
        prompt = f"""
请验证以下内容是否符合相关法规要求:

内容:
{content}

相关法规:
{regulations_text}

请提供:
1. 是否合规
2. 违规项列表
3. 整改建议

请以JSON格式返回结果。
"""
        return prompt.strip()
    
    def _format_knowledge_context(self, knowledge_context: Dict[str, Any]) -> str:
        """格式化知识库上下文"""
        if isinstance(knowledge_context, dict):
            return json.dumps(knowledge_context, ensure_ascii=False, indent=2)
        return str(knowledge_context)
    
    def _parse_plan_response(self, response: str) -> Dict[str, Any]:
        """解析计划响应"""
        try:
            # 尝试提取JSON
            if "```json" in response:
                json_str = response.split("```json")[1].split("```")[0].strip()
                return json.loads(json_str)
            elif "{" in response and "}" in response:
                # 尝试直接解析
                return json.loads(response)
            else:
                # 返回原始文本
                return {"content": response}
        except json.JSONDecodeError:
            return {"content": response}
    
    def _parse_analysis_response(self, response: str) -> Dict[str, Any]:
        """解析分析响应"""
        return self._parse_plan_response(response)
    
    def _parse_optimization_response(self, response: str) -> Dict[str, Any]:
        """解析优化响应"""
        return self._parse_plan_response(response)
    
    def _parse_compliance_response(self, response: str) -> Dict[str, Any]:
        """解析合规性响应"""
        return self._parse_plan_response(response)
