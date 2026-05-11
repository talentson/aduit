from fastapi import APIRouter
from pydantic import BaseModel
from typing import List
from ..knowledge.batch_upload import batch_upload

router = APIRouter(prefix="/knowledge/batch", tags=["knowledge_batch"])

class Item(BaseModel):
    title: str
    content: str

class Batch(BaseModel):
    items: List[Item]

@router.post("/")
def upload_batch(batch: Batch):
    payload = [{"title": it.title, "content": it.content} for it in batch.items]
    return batch_upload(payload)
