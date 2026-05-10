from app.core.logger import logger


class KnowledgeIntegration:
    def __init__(self):
        pass

    async def fetch_regulations(self, query: str = "", limit: int = 50):
        try:
            from app.services.knowledge.knowledge_search import search_regulations
            return await search_regulations(query, limit=limit)
        except ImportError:
            logger.warning("Knowledge service not available for training data")
            return []

    async def fetch_cases(self, query: str = "", limit: int = 50):
        try:
            from app.services.knowledge.knowledge_search import search_cases
            return await search_cases(query, limit=limit)
        except ImportError:
            return []


class RegulationFetcher:
    def __init__(self):
        self._integration = KnowledgeIntegration()

    async def fetch_all(self, limit: int = 100):
        regulations = await self._integration.fetch_regulations(limit=limit)
        logger.info(f"Fetched {len(regulations)} regulations")
        return regulations

    async def fetch_by_category(self, category: str, limit: int = 50):
        regulations = await self._integration.fetch_regulations(query=category, limit=limit)
        return [r for r in regulations if category in str(r).lower()]


class CaseFetcher:
    def __init__(self):
        self._integration = KnowledgeIntegration()

    async def fetch_all(self, limit: int = 100):
        cases = await self._integration.fetch_cases(limit=limit)
        logger.info(f"Fetched {len(cases)} cases")
        return cases


class KnowledgeSyncer:
    def __init__(self):
        self._regulation_fetcher = RegulationFetcher()
        self._case_fetcher = CaseFetcher()

    async def sync_all(self):
        regulations = await self._regulation_fetcher.fetch_all()
        cases = await self._case_fetcher.fetch_all()
        return {"regulations": len(regulations), "cases": len(cases)}