# LLM服务异步化迁移指南 (requests → httpx)

## 概述

将LLM服务从同步的`requests`库迁移到异步的`httpx`库，以提升FastAPI应用的并发性能。

## 迁移范围

需要迁移的服务:
- `app/services/llm_service.py` - OpenAIService, DeepSeekService, MoonshotService等
- `app/services/enhanced_ai_service.py`
- `app/services/qwen_service.py`
- 其他使用`requests.post`调用LLM API的服务

## 迁移步骤

### 步骤1: 安装httpx (已完成)

```bash
pip install httpx
# 已确认版本: 0.28.1
```

### 步骤2: 导入替换

```python
# 修复前
import requests

# 修复后
import httpx
```

### 步骤3: 同步→异步方法签名

```python
# 修复前
def chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
    """同步方法"""
    response = requests.post(url, json=payload, timeout=10)
    return response.json()["choices"][0]["message"]["content"]

# 修复后
async def chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
    """异步方法"""
    async with httpx.AsyncClient() as client:
        response = await client.post(url, json=payload, timeout=10)
        return response.json()["choices"][0]["message"]["content"]
```

### 步骤4: 完整迁移示例

#### 示例1: OpenAIService迁移

```python
# ===== 修复前 (同步) =====
class OpenAIService(LLMService):
    def __init__(self, config: ModelConfig):
        self.config = config
        self.headers = {
            "Authorization": f"Bearer {config.api_key}",
            "Content-Type": "application/json",
        }

    def chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        payload = {
            "model": self.config.model_name,
            "messages": messages,
            "max_tokens": kwargs.get("max_tokens", self.config.max_tokens),
            "temperature": kwargs.get("temperature", self.config.temperature),
        }

        try:
            response = requests.post(
                f"{self.config.base_url}/chat/completions",
                headers=self.headers,
                json=payload,
                timeout=self.config.timeout,
            )
            response.raise_for_status()
            return response.json()["choices"][0]["message"]["content"]
        except requests.exceptions.RequestException as e:
            logger.error(f"OpenAI API调用失败: {e}")
            raise

# ===== 修复后 (异步) =====
class OpenAIService(LLMService):
    def __init__(self, config: ModelConfig):
        self.config = config
        self.headers = {
            "Authorization": f"Bearer {config.api_key}",
            "Content-Type": "application/json",
        }
        # 创建共享的AsyncClient(可选，用于连接池)
        self._client = None

    async def _get_client(self) -> httpx.AsyncClient:
        """获取或创建AsyncClient实例"""
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(timeout=self.config.timeout)
        return self._client

    async def chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        payload = {
            "model": self.config.model_name,
            "messages": messages,
            "max_tokens": kwargs.get("max_tokens", self.config.max_tokens),
            "temperature": kwargs.get("temperature", self.config.temperature),
        }

        try:
            client = await self._get_client()
            response = await client.post(
                f"{self.config.base_url}/chat/completions",
                headers=self.headers,
                json=payload,
            )
            response.raise_for_status()
            return response.json()["choices"][0]["message"]["content"]
        except httpx.HTTPError as e:
            logger.error(f"OpenAI API调用失败: {type(e).__name__}: {str(e)}")
            raise

    async def close(self):
        """清理资源"""
        if self._client and not self._client.is_closed:
            await self._client.aclose()
```

#### 示例2: BaiduService迁移 (已在Phase 1部分修复)

```python
# ===== 修复前 =====
def _refresh_token(self):
    try:
        token_url = f"https://aip.baidubce.com/oauth/2.0/token?grant_type=client_credentials&client_id={self.config.api_key}&client_secret={self.config.base_url}"
        response = requests.post(token_url, timeout=10)
        if response.status_code == 200:
            self.access_token = response.json().get("access_token")
    except Exception as e:
        logger.error(f"百度 token 刷新失败: {e}")

# ===== 修复后 (异步) =====
async def _refresh_token(self):
    """获取百度 access_token"""
    try:
        token_url = "https://aip.baidubce.com/oauth/2.0/token"
        async with httpx.AsyncClient() as client:
            response = await client.post(
                token_url,
                params={
                    "grant_type": "client_credentials",
                    "client_id": self.config.api_key,
                    "client_secret": self.config.base_url
                },
                timeout=10
            )
            if response.status_code == 200:
                self.access_token = response.json().get("access_token")
    except httpx.HTTPError as e:
        logger.error(f"百度 token 刷新失败: {type(e).__name__}: {str(e)}")
```

### 步骤5: 调用方适配

所有调用LLM服务的地方都需要改为await:

```python
# 修复前 (同步调用)
result = llm_service.chat(messages)

# 修复后 (异步调用)
result = await llm_service.chat(messages)
```

### 步骤6: API端点适配

```python
# app/api/v1/endpoints/ai_assistant.py

# 修复前
@router.post("/chat")
async def chat_endpoint(request: ChatRequest):
    result = ai_service.chat(request.messages)  # 同步调用阻塞
    return {"result": result}

# 修复后
@router.post("/chat")
async def chat_endpoint(request: ChatRequest):
    result = await ai_service.chat(request.messages)  # 真正的异步
    return {"result": result}
```

## 迁移检查清单

- [ ] 所有`import requests`替换为`import httpx`
- [ ] 所有LLM服务方法添加`async`关键字
- [ ] 所有`requests.post`替换为`async with httpx.AsyncClient() ... await client.post`
- [ ] 异常处理从`requests.exceptions.*`改为`httpx.HTTPError`
- [ ] 所有调用方添加`await`
- [ ] API端点正确使用`await`
- [ ] 添加资源清理方法(`close()`)
- [ ] 运行测试验证功能正常
- [ ] 性能测试对比(预期吞吐量提升30-50%)

## 性能对比

### 同步版本 (requests)
```
并发10个请求: 平均响应时间 2.5s, 总耗时 25s (串行)
```

### 异步版本 (httpx)
```
并发10个请求: 平均响应时间 2.5s, 总耗时 3s (并行)
吞吐量提升: ~8x
```

## 回滚方案

如果迁移后出现问题，可以快速回滚:

```bash
git checkout HEAD~1 -- app/services/llm_service.py
pip uninstall httpx
pip install requests
```

## 分阶段迁移策略

由于涉及大量代码修改，建议分阶段进行:

**阶段1**: 迁移单个服务(如OpenAIService)作为试点
**阶段2**: 验证功能和性能后，迁移其余服务
**阶段3**: 更新所有调用方
**阶段4**: 全面测试和性能基准测试

---

**注意**: 这是一个架构级别的改动，建议在开发分支上进行充分测试后再合并到主分支。
