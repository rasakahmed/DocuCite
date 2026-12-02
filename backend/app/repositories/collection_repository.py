"""Repository for Collections and CollectionDocument associations."""

import uuid
from collections.abc import Sequence

from sqlalchemy import case, delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.collection import Collection, CollectionDocument
from app.models.document import Document, DocumentStatus


class CollectionRepository:
    """Async SQLAlchemy repository enforcing per-user collection isolation."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id_and_user(
        self,
        collection_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> Collection | None:
        result = await self._session.execute(
            select(Collection).where(
                Collection.id == collection_id,
                Collection.user_id == user_id,
            )
        )
        return result.scalar_one_or_none()

    async def get_by_name_and_user(
        self,
        name: str,
        user_id: uuid.UUID,
    ) -> Collection | None:
        result = await self._session.execute(
            select(Collection).where(
                Collection.user_id == user_id,
                Collection.name == name.strip(),
            )
        )
        return result.scalar_one_or_none()

    async def create(
        self,
        *,
        user_id: uuid.UUID,
        name: str,
        description: str | None,
    ) -> Collection:
        collection = Collection(
            user_id=user_id,
            name=name.strip(),
            description=description,
        )
        self._session.add(collection)
        await self._session.flush()
        await self._session.refresh(collection)
        return collection

    async def list_for_user(
        self,
        user_id: uuid.UUID,
    ) -> list[tuple[Collection, int, int]]:
        ready_case = case((Document.status == DocumentStatus.READY.value, 1), else_=0)
        stmt = (
            select(
                Collection,
                func.count(Document.id),
                func.coalesce(func.sum(ready_case), 0),
            )
            .outerjoin(CollectionDocument, CollectionDocument.collection_id == Collection.id)
            .outerjoin(Document, Document.id == CollectionDocument.document_id)
            .where(Collection.user_id == user_id)
            .group_by(Collection.id)
            .order_by(Collection.created_at.desc())
        )
        result = await self._session.execute(stmt)
        return [(row[0], int(row[1]), int(row[2])) for row in result.all()]

    async def get_with_counts(
        self,
        collection_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> tuple[Collection, int, int] | None:
        ready_case = case((Document.status == DocumentStatus.READY.value, 1), else_=0)
        stmt = (
            select(
                Collection,
                func.count(Document.id),
                func.coalesce(func.sum(ready_case), 0),
            )
            .outerjoin(CollectionDocument, CollectionDocument.collection_id == Collection.id)
            .outerjoin(Document, Document.id == CollectionDocument.document_id)
            .where(Collection.id == collection_id, Collection.user_id == user_id)
            .group_by(Collection.id)
        )
        result = await self._session.execute(stmt)
        row = result.one_or_none()
        if row is None:
            return None
        return (row[0], int(row[1]), int(row[2]))

    async def count_for_user(self, user_id: uuid.UUID) -> int:
        result = await self._session.execute(
            select(func.count(Collection.id)).where(Collection.user_id == user_id)
        )
        return int(result.scalar_one())

    async def add_documents(
        self,
        collection_id: uuid.UUID,
        document_ids: Sequence[uuid.UUID],
    ) -> None:
        if not document_ids:
            return
        unique_ids = list(dict.fromkeys(document_ids))
        stmt = (
            pg_insert(CollectionDocument)
            .values(
                [{"collection_id": collection_id, "document_id": doc_id} for doc_id in unique_ids]
            )
            .on_conflict_do_nothing(index_elements=["collection_id", "document_id"])
        )
        await self._session.execute(stmt)
        await self._session.flush()

    async def remove_document(
        self,
        collection_id: uuid.UUID,
        document_id: uuid.UUID,
    ) -> bool:
        result = await self._session.execute(
            delete(CollectionDocument).where(
                CollectionDocument.collection_id == collection_id,
                CollectionDocument.document_id == document_id,
            )
        )
        await self._session.flush()
        rowcount = getattr(result, "rowcount", 0)
        return bool(rowcount and rowcount > 0)

    async def delete(self, collection: Collection) -> None:
        await self._session.delete(collection)
        await self._session.flush()
