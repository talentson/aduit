# AI模块API路由

from fastapi import APIRouter
from app.api.ai import ner, relation, legal, issue, report, benchmark

router = APIRouter(prefix="/ai", tags=["AI Modules"])

router.include_router(ner.router, prefix="/ner", tags=["NER"])
router.include_router(relation.router, prefix="/relation", tags=["Relation"])
router.include_router(legal.router, prefix="/legal", tags=["Legal"])
router.include_router(issue.router, prefix="/issue", tags=["Issue"])
router.include_router(report.router, prefix="/report", tags=["Report"])
router.include_router(benchmark.router, prefix="/benchmark", tags=["Benchmark"])