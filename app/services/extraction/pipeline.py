import time
from typing import List, Optional
from app.services.extraction.base import EntityExtractor, Entity, ExtractionContext, ExtractionResult
from app.services.extraction.merger import EntityMerger
from app.core.logger import logger


class ExtractionPipeline:
    def __init__(self, extractors: Optional[List[EntityExtractor]] = None, merger: Optional[EntityMerger] = None):
        self._extractors = extractors or []
        self._merger = merger or EntityMerger()

    def add_extractor(self, extractor: EntityExtractor):
        self._extractors.append(extractor)
        logger.info(f"Added extractor: {extractor.name}")

    async def extract(self, text: str, context: Optional[ExtractionContext] = None) -> ExtractionResult:
        ctx = context or ExtractionContext()
        start = time.time()
        all_entities: List[Entity] = []
        source_breakdown = {}
        for extractor in self._extractors:
            try:
                entities = await extractor.extract(text, ctx)
                all_entities.extend(entities)
                source_breakdown[extractor.name] = len(entities)
                logger.debug(f"Extractor '{extractor.name}' found {len(entities)} entities")
            except Exception as e:
                logger.error(f"Extractor '{extractor.name}' failed: {e}")
                source_breakdown[extractor.name] = 0
        merged = self._merger.merge(all_entities)
        duration = (time.time() - start) * 1000
        return ExtractionResult(
            entities=merged,
            source_breakdown=source_breakdown,
            text_length=len(text),
            duration_ms=duration,
        )