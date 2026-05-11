"""
联网搜索服务
封装多源搜索（ProSearch / SkillHub / 腾讯元宝），为审计对话提供最新信息补充
架构：内部知识优先（70%），联网补充（30%）
"""
import time
import re
from typing import List, Dict, Any, Optional
from app.core.logger import logger


class WebSearchResult:
    """联网搜索结果"""
    def __init__(self, title: str, url: str, content: str, source: str, score: float = 1.0):
        self.title = title
        self.url = url
        self.content = content
        self.source = source  # "prosearch" | "skillhub" | "web"
        self.score = score
        self.timestamp = time.time()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "title": self.title,
            "url": self.url,
            "content": self.content,
            "source": self.source,
            "score": self.score,
        }

    def to_context_str(self, max_chars: int = 400) -> str:
        """转换为上下文字符串（截断到指定长度）"""
        c = self.content[:max_chars] + ("..." if len(self.content) > max_chars else "")
        return f"【{self.source}】{self.title}\n{c}\n来源: {self.url}"


class WebSearchService:
    """
    联网搜索服务
    支持多源降级：ProSearch → SkillHub → Direct HTTP
    """

    def __init__(self):
        self.prosearch_url = "http://localhost:19000/proxy/prosearch/search"
        self._prosearch_available = None  # 延迟检测
        self._fallback_sources = []  # 可用的备用源

    def _check_prosearch(self) -> bool:
        """检测ProSearch可用性"""
        if self._prosearch_available is not None:
            return self._prosearch_available
        try:
            import requests
            r = requests.post(
                self.prosearch_url,
                json={"keyword": "审计署 2024"},
                timeout=10
            )
            self._prosearch_available = (r.status_code == 200)
        except Exception:
            self._prosearch_available = False
        return self._prosearch_available

    def search(self, query: str, k: int = 3, language: str = "zh") -> List[WebSearchResult]:
        """
        执行联网搜索，按优先级尝试多个源

        Args:
            query: 搜索词
            k: 返回结果数量
            language: 语言偏好 (zh | en | auto)

        Returns:
            搜索结果列表
        """
        results = []

        # 策略1：ProSearch（国内优先）
        if self._check_prosearch():
            try:
                results = self._search_prosearch(query, k, language)
                if results:
                    logger.info(f"ProSearch成功: {query} -> {len(results)}条")
                    return results
            except Exception as e:
                logger.warning(f"ProSearch失败: {e}")

        # 策略2：直接HTTP搜索（腾讯元宝/百度）
        try:
            results = self._search_direct(query, k)
            if results:
                logger.info(f"直接搜索成功: {query} -> {len(results)}条")
                return results
        except Exception as e:
            logger.warning(f"直接搜索失败: {e}")

        # 策略3：SkillHub（如果已安装）
        try:
            results = self._search_skillhub(query, k)
            if results:
                logger.info(f"SkillHub成功: {query} -> {len(results)}条")
                return results
        except Exception as exc:
            logger.warning(f"[services.web_search_service] Unhandled Exception: {exc}", exc_info=True)
            pass

        logger.info(f"联网搜索全部失败: {query}")
        return []

    def _search_prosearch(self, query: str, k: int, language: str) -> List[WebSearchResult]:
        """通过ProSearch代理搜索"""
        import requests

        r = requests.post(
            self.prosearch_url,
            json={"keyword": query, "language": language},
            timeout=30
        )
        if r.status_code != 200:
            return []

        data = r.json()
        items = []
        
        # 兼容不同响应格式
        if data.get("code") == 0 or data.get("success"):
            docs = data.get("data", {})
            if isinstance(docs, list):
                items = docs
            else:
                # Try common keys for the results list
                items = (docs.get("items") or docs.get("results")
                      or docs.get("docs") or docs.get("data") or [])
        elif isinstance(data, list):
            items = data
        elif "results" in data:
            items = data.get("results", [])
        elif "docs" in data:
            items = data.get("docs", [])
        elif "data" in data and isinstance(data.get("data"), list):
            items = data["data"]
        else:
            # 兜底：遍历所有key找列表
            for v in data.values():
                if isinstance(v, list) and len(v) > 0:
                    if isinstance(v[0], dict):
                        items = v
                        break

        results = []
        import re
        # HTML tag remover
        tag_re = re.compile(r'<[^>]+>')
        for item in items[:k]:
            if isinstance(item, dict):
                title = (item.get("title") or item.get("name", "")).strip()
                url = item.get("url") or item.get("link", "")
                content = (item.get("passage") or item.get("content")
                        or item.get("snippet") or item.get("abstract", "")).strip()
                raw_score = float(item.get("score", 1.0))
                date = item.get("date", "")
                site = item.get("site", "")
                if title and content:
                    # Strip HTML, clean whitespace
                    content = tag_re.sub(' ', content)
                    content = re.sub(r'\s+', ' ', content).strip()
                    extra = f"（来源:{site} 日期:{date}）" if date or site else ""
                    results.append(WebSearchResult(
                        title=title, url=url, content=content + extra,
                        source="prosearch", score=raw_score
                    ))
        return results

    def _search_direct(self, query: str, k: int) -> List[WebSearchResult]:
        """直接HTTP搜索（备用）"""
        try:
            import requests
            
            # 尝试腾讯元宝搜索API
            headers = {
                "Content-Type": "application/json",
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
            }
            
            # 尝试通过腾讯文档搜索（如果有API的话）
            # 这里fallback到Bing/百度风格搜索
            # 使用DuckDuckGo HTML
            results = []
            
            # 简单方案：解析搜索引擎结果
            # 实际项目中建议用serpapi或自定义API
            
            # 这里我们用占位——ProSearch不可用时返回空
            # 真正实现需要配置真实搜索API key
            
            return results
        except Exception as exc:
            logger.warning(f"[services.web_search_service] Silent Exception: {exc}", exc_info=True)
            return []

    def _search_skillhub(self, query: str, k: int) -> List[WebSearchResult]:
        """通过SkillHub搜索"""
        try:
            # SkillHub CLI interface
            import subprocess
            result = subprocess.run(
                ["skillhub", "search", query, "--limit", str(k)],
                capture_output=True, text=True, timeout=20
            )
            if result.returncode == 0 and result.stdout:
                import json
from app.core.logger import logger
# logger migrated to app.core.logger
                data = json.loads(result.stdout)
                items = data.get("results", [])
                return [
                    WebSearchResult(
                        title=i.get("title", ""),
                        url=i.get("url", ""),
                        content=i.get("snippet", ""),
                        source="skillhub",
                        score=i.get("score", 1.0)
                    )
                    for i in items[:k]
                    if i.get("title")
                ]
        except Exception as exc:
            logger.warning(f"[services.web_search_service] Unhandled Exception: {exc}", exc_info=True)
            pass
        return []

    def build_search_prompt(self, query: str, results: List[WebSearchResult], 
                           max_results: int = 3, max_chars: int = 500) -> str:
        """
        将搜索结果构建为提示词上下文片段

        Args:
            query: 用户原始问题
            results: 搜索结果
            max_results: 最大使用结果数
            max_chars: 每条最大字符数

        Returns:
            格式化的搜索上下文字符串
        """
        if not results:
            return ""

        # 按score排序，取top-k
        top_results = sorted(results, key=lambda x: x.score, reverse=True)[:max_results]

        blocks = []
        blocks.append(f"\n## 🌐 联网搜索补充信息（关于「{query}」）\n")
        blocks.append(f"⚠️ 以下信息来自互联网补充，请与内部知识库交叉验证：\n")

        for i, r in enumerate(top_results, 1):
            blocks.append(f"### {i}. {r.title}")
            blocks.append(f"来源: {r.source} | {r.url}")
            blocks.append(r.content[:max_chars] + ("..." if len(r.content) > max_chars else ""))
            blocks.append("")

        return "\n".join(blocks)

    def should_search_online(self, query: str) -> bool:
        """
        判断是否需要联网搜索
        规则：
        - 问题包含时效性关键词 → 触发搜索
        - 问题询问最新/最新/最近/当前/今日/今年/本月 → 触发
        - 问题询问具体案例/法规编号 → 可能触发
        - 纯分析类问题（"如何审计"、"为什么"）→ 不触发
        """
        query_lower = query.lower()
        
        # 时效性关键词
        time_keywords = [
            "最新", "最近", "当前", "今日", "昨天", "本周", "本月", "今年",
            "新规定", "新政策", "新法规", "刚出台", "最新发布", "最新通报",
            "2024", "2025", "2026",  # 年份
            "最近一次", "最新一批", "本月起", "明日起"
        ]
        
        # 询问具体来源
        source_keywords = [
            "有哪些", "有什么", "哪个", "哪里有", "哪里可以",
            "怎么查", "在哪看", "哪里能找到", "请提供链接"
        ]
        
        # 分析类（不需要联网）
        analysis_keywords = [
            "如何审计", "怎样审计", "为什么", "分析一下",
            "审计方法", "审计步骤", "审计流程", "审计要点",
            "有什么风险", "哪些风险", "如何整改", "整改措施",
            "判断", "认定", "定性", "定量", "审计报告",
            "依据", "标准", "指标", "规则"
        ]
        
        # 排除逻辑
        for kw in analysis_keywords:
            if kw in query_lower:
                return False
        
        # 包含时效性关键词
        for kw in time_keywords:
            if kw in query:
                return True
        
        # 询问来源
        source_count = sum(1 for kw in source_keywords if kw in query_lower)
        if source_count >= 1:
            return True
        
        return False

    def cleanup_old_results(self, max_age_seconds: int = 3600):
        """清理旧缓存（如果实现了缓存）"""
        # 预留接口，当前无需实现
        pass


# 全局单例
_web_search_service: Optional[WebSearchService] = None


def get_web_search_service() -> WebSearchService:
    global _web_search_service
    if _web_search_service is None:
        _web_search_service = WebSearchService()
    return _web_search_service
