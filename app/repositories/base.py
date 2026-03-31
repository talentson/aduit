from typing import Generic, TypeVar, Type, Optional, List
from sqlalchemy.orm import Session

ModelType = TypeVar("ModelType")


class BaseRepository(Generic[ModelType]):
    def __init__(self, model: Type[ModelType], db: Session):
        self.model = model
        self.db = db

    def get_by_id(self, id: str) -> Optional[ModelType]:
        return self.db.query(self.model).filter(self.model.id == id).first()

    def list_all(
        self,
        skip: int = 0,
        limit: int = 10,
        order_by=None,
        desc: bool = True,
    ) -> List[ModelType]:
        query = self.db.query(self.model)
        if order_by:
            col = getattr(self.model, order_by) if isinstance(order_by, str) else order_by
            query = query.order_by(col.desc() if desc else col.asc())
        return query.offset(skip).limit(limit).all()

    def count(self) -> int:
        return self.db.query(self.model).count()

    def create(self, obj: ModelType) -> ModelType:
        self.db.add(obj)
        self.db.commit()
        self.db.refresh(obj)
        return obj

    def update(self, obj: ModelType, **kwargs) -> ModelType:
        for key, value in kwargs.items():
            setattr(obj, key, value)
        self.db.add(obj)
        self.db.commit()
        self.db.refresh(obj)
        return obj

    def delete(self, obj: ModelType) -> bool:
        self.db.delete(obj)
        self.db.commit()
        return True
