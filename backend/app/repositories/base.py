from typing import Any, Generic, Type, TypeVar
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from app.models.base import Base

ModelType = TypeVar("ModelType", bound=Base)


class BaseRepository(Generic[ModelType]):
    """
    Generic async repository providing standard CRUD operations.

    Session lifecycle (commit/rollback) is the caller's responsibility.
    Repositories only add objects to the session and flush when necessary —
    they never call commit() or rollback().
    """

    def __init__(self, model: Type[ModelType], db_session: AsyncSession):
        self.model = model
        self.db = db_session

    async def get(self, id: UUID) -> ModelType | None:
        """
        Retrieves a single record by primary key UUID.
        Returns None if not found.
        """
        result = await self.db.execute(
            select(self.model).where(self.model.id == id)
        )
        return result.scalars().first()

    async def get_multi(self, skip: int = 0, limit: int = 100) -> list[ModelType]:
        """
        Retrieves multiple records with offset/limit pagination.
        """
        query = select(self.model).offset(skip).limit(limit)
        result = await self.db.execute(query)
        return list(result.scalars().all())

    async def create(self, obj_in: dict[str, Any]) -> ModelType:
        """
        Adds a new record to the session.
        Does NOT commit — the caller is responsible for committing.
        """
        db_obj = self.model(**obj_in)
        self.db.add(db_obj)
        await self.db.flush()
        await self.db.refresh(db_obj)
        return db_obj

    async def update(self, db_obj: ModelType, obj_in: dict[str, Any]) -> ModelType:
        """
        Applies field updates to an existing ORM object.
        Does NOT commit — the caller is responsible for committing.
        """
        for field, value in obj_in.items():
            if hasattr(db_obj, field):
                setattr(db_obj, field, value)
        self.db.add(db_obj)
        await self.db.flush()
        await self.db.refresh(db_obj)
        return db_obj

    async def delete(self, id: UUID) -> ModelType | None:
        """
        Marks a record for deletion by UUID.
        Does NOT commit — the caller is responsible for committing.
        Returns the deleted object, or None if not found.
        """
        obj = await self.get(id)
        if obj:
            await self.db.delete(obj)
            await self.db.flush()
        return obj

    async def exists(self, id: UUID) -> bool:
        """
        Returns True if a record with the given UUID exists, False otherwise.
        """
        result = await self.db.execute(
            select(self.model.id).where(self.model.id == id)
        )
        return result.first() is not None
