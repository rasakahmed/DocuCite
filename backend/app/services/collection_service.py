"""Collection domain service enforcing per-user ownership and membership integrity."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.models.collection import Collection
from app.models.user import User
from app.repositories.collection_repository import CollectionRepository
from app.repositories.document_repository import DocumentRepository
from app.schemas.collection import (
    CollectionAddDocumentsRequest,
    CollectionCreateRequest,
    CollectionDetailResponse,
    CollectionListResponse,
    CollectionSummaryResponse,
    CollectionUpdateRequest,
)
from app.services.document_service import build_document_response


def _to_summary(
    collection: Collection,
    doc_count: int,
    ready_count: int,
) -> CollectionSummaryResponse:
    return CollectionSummaryResponse(
        id=collection.id,
        name=collection.name,
        description=collection.description,
        document_count=doc_count,
        ready_document_count=ready_count,
        created_at=collection.created_at,
        updated_at=collection.updated_at,
    )


class CollectionService:
    """Manages collections and many-to-many document membership for a user."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._collections = CollectionRepository(session)
        self._documents = DocumentRepository(session)

    async def create_collection(
        self,
        *,
        user: User,
        payload: CollectionCreateRequest,
    ) -> CollectionSummaryResponse:
        existing = await self._collections.get_by_name_and_user(payload.name, user.id)
        if existing is not None:
            raise ConflictError(f"A collection named '{payload.name}' already exists.")

        collection = await self._collections.create(
            user_id=user.id,
            name=payload.name,
            description=payload.description,
        )
        await self._session.commit()
        return _to_summary(collection, 0, 0)

    async def list_collections(self, *, user: User) -> CollectionListResponse:
        rows = await self._collections.list_for_user(user.id)
        items = [_to_summary(col, total, ready) for col, total, ready in rows]
        return CollectionListResponse(items=items, total=len(items))

    async def get_collection_detail(
        self,
        *,
        user: User,
        collection_id: uuid.UUID,
    ) -> CollectionDetailResponse:
        summary_row = await self._collections.get_with_counts(collection_id, user.id)
        if summary_row is None:
            raise NotFoundError("Collection not found.")
        collection, doc_count, ready_count = summary_row

        doc_rows = await self._documents.list_user_documents(
            user.id,
            collection_id=collection.id,
        )
        docs = [build_document_response(doc, count, job) for doc, count, job in doc_rows]

        return CollectionDetailResponse(
            id=collection.id,
            name=collection.name,
            description=collection.description,
            document_count=doc_count,
            ready_document_count=ready_count,
            documents=docs,
            created_at=collection.created_at,
            updated_at=collection.updated_at,
        )

    async def update_collection(
        self,
        *,
        user: User,
        collection_id: uuid.UUID,
        payload: CollectionUpdateRequest,
    ) -> CollectionSummaryResponse:
        collection = await self._collections.get_by_id_and_user(collection_id, user.id)
        if collection is None:
            raise NotFoundError("Collection not found.")

        if payload.name is not None and payload.name != collection.name:
            conflict = await self._collections.get_by_name_and_user(payload.name, user.id)
            if conflict is not None and conflict.id != collection.id:
                raise ConflictError(f"A collection named '{payload.name}' already exists.")
            collection.name = payload.name

        if "description" in payload.model_fields_set:
            collection.description = payload.description

        self._session.add(collection)
        await self._session.commit()
        await self._session.refresh(collection)

        summary_row = await self._collections.get_with_counts(collection.id, user.id)
        assert summary_row is not None
        return _to_summary(*summary_row)

    async def delete_collection(self, *, user: User, collection_id: uuid.UUID) -> None:
        collection = await self._collections.get_by_id_and_user(collection_id, user.id)
        if collection is None:
            raise NotFoundError("Collection not found.")
        await self._collections.delete(collection)
        await self._session.commit()

    async def add_documents(
        self,
        *,
        user: User,
        collection_id: uuid.UUID,
        payload: CollectionAddDocumentsRequest,
    ) -> CollectionDetailResponse:
        collection = await self._collections.get_by_id_and_user(collection_id, user.id)
        if collection is None:
            raise NotFoundError("Collection not found.")

        unique_ids = list(dict.fromkeys(payload.document_ids))
        owned_docs = await self._documents.get_user_documents_by_ids(unique_ids, user.id)
        if len(owned_docs) != len(unique_ids):
            raise NotFoundError("One or more specified documents were not found.")

        await self._collections.add_documents(collection.id, unique_ids)
        await self._session.commit()
        return await self.get_collection_detail(user=user, collection_id=collection.id)

    async def remove_document(
        self,
        *,
        user: User,
        collection_id: uuid.UUID,
        document_id: uuid.UUID,
    ) -> None:
        collection = await self._collections.get_by_id_and_user(collection_id, user.id)
        if collection is None:
            raise NotFoundError("Collection not found.")

        removed = await self._collections.remove_document(collection.id, document_id)
        if not removed:
            raise NotFoundError("Document is not a member of this collection.")
        await self._session.commit()
