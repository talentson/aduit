"""
Qwen 3 8B 专用服务模块

该模块提供针对Qwen 3 8B模型的专用服务实现，包括：
- 审计专用Prompt模板
- 模型自动拉取
- 健康检查
- GPU检测和利用

v4.0.0 新增模块
"""

import os
import json
import subprocess
import platform
from typing import Dict, List, Optional, Any

import requests
from tenacity import retry, stop_after_attempt, wait_exponential

from app.services.llm_service import OllamaService, ModelConfig
from app.core.logger import logger


class Qwen3Service(OllamaService):
    """Qwen 3 8B 专用服务"""

    # 模型配置
    MODEL_NAME = "qwen3:8b"
    CONTEXT_LENGTH = 8192
    DEFAULT_TEMPERATURE = 0.7
    DEFAULT_MAX_TOKENS = 4096

    # 审计专用Prompt模板
    AUDIT_PROMPTS = {
        "issue_analysis": """你是一位专业的审计人员，请分析以下审计文档内容，识别其中可能存在的问题。

文档内容：
{content}

请从以下几个方面进行分析：
1. 问题类型（如：财务违规、预算管理、资产管理等）
2. 问题描述
3. 涉及金额（如有）
4. 违反的法规或制度
5. 整改建议

请以结构化的方式输出分析结果。""",

        "regulation_match": """你是一位审计法规专家，请根据以下问题描述，匹配适用的法规条款。

问题描述：
{issue}

请提供：
1. 适用法规名称
2. 具体条款内容
3. 法规效力级别（法律/行政法规/部门规章/党内法规）
4. 定性依据

请确保引用的法规准确、有效。""",

        "report_generation": """你是一位审计报告撰写专家，请根据以下审计发现，撰写审计报告的相关章节。

审计发现：
{findings}

请按照以下格式撰写：
一、审计发现的主要问题
（按问题严重程度排序）

二、问题定性和法规依据
（逐项说明）

三、审计建议
（针对每个问题提出具体可行的建议）

请使用规范的审计文书语言。""",

        "evidence_extract": """请从以下文档内容中提取审计证据信息。

文档内容：
{content}

请提取：
1. 关键事实
2. 涉及金额
3. 时间节点
4. 相关人员或单位
5. 证据来源

请确保提取的信息准确、完整。""",

        "risk_assessment": """请对以下审计发现进行风险评估。

审计发现：
{findings}

请评估：
1. 风险等级（高/中/低）
2. 风险类型
3. 潜在影响
4. 发生可能性
5. 建议关注程度

请给出客观、专业的评估意见。"""
    }

    def __init__(self, config: ModelConfig = None):
        """
        初始化Qwen3服务

        Args:
            config: 模型配置，如果为None则使用默认配置
        """
        if config is None:
            config = ModelConfig(
                model_name=self.MODEL_NAME,
                api_key="",
                base_url=os.environ.get("OLLAMA_HOST", "http://localhost:11434"),
                max_tokens=self.DEFAULT_MAX_TOKENS,
                temperature=self.DEFAULT_TEMPERATURE
            )
        super().__init__(config)

    def analyze_issue(self, content: str, **kwargs) -> str:
        """
        分析审计问题

        Args:
            content: 文档内容
            **kwargs: 额外参数

        Returns:
            分析结果
        """
        prompt = self.AUDIT_PROMPTS["issue_analysis"].format(content=content)
        messages = [{"role": "user", "content": prompt}]
        return self.chat(messages, **kwargs)

    def match_regulation(self, issue: str, **kwargs) -> str:
        """
        匹配法规

        Args:
            issue: 问题描述
            **kwargs: 额外参数

        Returns:
            法规匹配结果
        """
        prompt = self.AUDIT_PROMPTS["regulation_match"].format(issue=issue)
        messages = [{"role": "user", "content": prompt}]
        return self.chat(messages, **kwargs)

    def generate_report(self, findings: str, **kwargs) -> str:
        """
        生成审计报告

        Args:
            findings: 审计发现
            **kwargs: 额外参数

        Returns:
            生成的报告内容
        """
        prompt = self.AUDIT_PROMPTS["report_generation"].format(findings=findings)
        messages = [{"role": "user", "content": prompt}]
        return self.chat(messages, **kwargs)

    def extract_evidence(self, content: str, **kwargs) -> str:
        """
        提取审计证据

        Args:
            content: 文档内容
            **kwargs: 额外参数

        Returns:
            提取的证据信息
        """
        prompt = self.AUDIT_PROMPTS["evidence_extract"].format(content=content)
        messages = [{"role": "user", "content": prompt}]
        return self.chat(messages, **kwargs)

    def assess_risk(self, findings: str, **kwargs) -> str:
        """
        风险评估

        Args:
            findings: 审计发现
            **kwargs: 额外参数

        Returns:
            风险评估结果
        """
        prompt = self.AUDIT_PROMPTS["risk_assessment"].format(findings=findings)
        messages = [{"role": "user", "content": prompt}]
        return self.chat(messages, **kwargs)


class OllamaManager:
    """Ollama服务管理器"""

    def __init__(self, host: str = "http://localhost:11434"):
        """
        初始化Ollama管理器

        Args:
            host: Ollama服务地址
        """
        self.host = host

    def is_running(self) -> bool:
        """检查Ollama服务是否运行"""
        try:
            response = requests.get(f"{self.host}/api/tags", timeout=5)
            return response.status_code == 200
        except Exception:
            return False

    def get_models(self) -> List[Dict[str, Any]]:
        """获取已安装的模型列表"""
        try:
            response = requests.get(f"{self.host}/api/tags", timeout=10)
            if response.status_code == 200:
                return response.json().get("models", [])
        except Exception as e:
            logger.error(f"获取模型列表失败: {e}")
        return []

    def has_model(self, model_name: str) -> bool:
        """检查是否安装了指定模型"""
        models = self.get_models()
        return any(model_name in m.get("name", "") for m in models)

    def pull_model(self, model_name: str) -> bool:
        """
        拉取模型

        Args:
            model_name: 模型名称

        Returns:
            是否成功
        """
        try:
            logger.info(f"正在拉取模型: {model_name}")
            logger.info("这可能需要几分钟时间，请耐心等待...")

            # 使用ollama命令拉取
            result = subprocess.run(
                ["ollama", "pull", model_name],
                capture_output=True
            )

            if result.returncode == 0:
                logger.info(f"模型 {model_name} 拉取成功")
                return True
            else:
                stderr = result.stderr.decode("utf-8", errors="replace") if result.stderr else ""
                logger.error(f"模型拉取失败: {stderr}")
                return False

        except FileNotFoundError:
            logger.error("未找到ollama命令，请先安装Ollama")
            return False
        except Exception as e:
            logger.error(f"模型拉取异常: {e}")
            return False

    def start_ollama(self) -> bool:
        """
        启动Ollama服务

        Returns:
            是否成功启动
        """
        if self.is_running():
            logger.info("Ollama服务已在运行")
            return True

        try:
            logger.info("正在启动Ollama服务...")

            # 根据操作系统启动
            system = platform.system()

            if system == "Windows":
                # Windows: 使用start命令后台启动
                subprocess.Popen(
                    ["ollama", "serve"],
                    creationflags=subprocess.CREATE_NO_WINDOW
                )
            else:
                # Linux/macOS: 后台启动
                subprocess.Popen(
                    ["ollama", "serve"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL
                )

            # 等待服务启动
            import time
            for _ in range(10):
                time.sleep(1)
                if self.is_running():
                    logger.info("Ollama服务启动成功")
                    return True

            logger.error("Ollama服务启动超时")
            return False

        except FileNotFoundError:
            logger.error("未找到ollama命令，请先安装Ollama")
            return False
        except Exception as e:
            logger.error(f"启动Ollama服务失败: {e}")
            return False

    def ensure_model(self, model_name: str = "qwen3:8b") -> bool:
        """
        确保模型可用

        Args:
            model_name: 模型名称

        Returns:
            模型是否可用
        """
        # 检查服务
        if not self.is_running():
            if not self.start_ollama():
                return False

        # 检查模型
        if not self.has_model(model_name):
            logger.info(f"模型 {model_name} 未安装")
            auto_pull = os.environ.get("OLLAMA_AUTO_PULL", "true").lower() == "true"

            if auto_pull:
                return self.pull_model(model_name)
            else:
                logger.info(f"请手动执行: ollama pull {model_name}")
                return False

        return True

    def get_gpu_info(self) -> Optional[Dict[str, Any]]:
        """获取GPU信息"""
        try:
            result = subprocess.run(
                ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
                capture_output=True
            )

            if result.returncode == 0:
                stdout = result.stdout.decode("utf-8", errors="replace") if result.stdout else ""
                lines = stdout.strip().split('\n')
                gpus = []
                for line in lines:
                    parts = line.split(', ')
                    if len(parts) >= 2:
                        gpus.append({
                            "name": parts[0],
                            "memory": parts[1]
                        })
                return {"gpus": gpus}
        except Exception:
            pass

        return None


# 全局Ollama管理器
ollama_manager = OllamaManager()


def get_qwen_service() -> Optional[Qwen3Service]:
    """
    获取Qwen3服务实例

    Returns:
        Qwen3Service实例，如果不可用则返回None
    """
    host = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
    manager = OllamaManager(host)

    if manager.ensure_model("qwen3:8b"):
        config = ModelConfig(
            model_name="qwen3:8b",
            api_key="",
            base_url=host
        )
        return Qwen3Service(config)

    return None


if __name__ == "__main__":
    # 测试Qwen3服务
    logger.info("=" * 60)
    logger.info("Qwen3服务测试")
    logger.info("=" * 60)

    # 检查Ollama
    manager = OllamaManager()
    logger.info(f"\nOllama服务状态: {'运行中' if manager.is_running() else '未运行'}")

    # 获取模型列表
    models = manager.get_models()
    logger.info(f"已安装模型: {[m['name'] for m in models]}")

    # 检查GPU
    gpu_info = manager.get_gpu_info()
    if gpu_info:
        logger.info(f"GPU信息: {gpu_info}")
    else:
        logger.info("GPU: 未检测到或不可用")

    # 测试服务
    if manager.is_running() and manager.has_model("qwen3:8b"):
        logger.info("\n测试Qwen3服务...")
        service = get_qwen_service()
        if service:
            response = service.chat([{"role": "user", "content": "你好，请简单介绍一下你自己。"}])
            logger.info(f"响应: {response}")
