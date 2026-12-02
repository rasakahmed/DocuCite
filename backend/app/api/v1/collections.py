"""Collection CRUD and collection-document membership HTTP routes."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from app.api.deps import CurrentUser, get_collection_service
from app.schemas.collection import (
    CollectionAddDocumentsRequest,
    CollectionCreateRequest,
    CollectionDetailResponse,
    CollectionListResponse,
    CollectionSummaryResponse,
    CollectionUpdateRequest,
)
from app.services.collection_service import CollectionService

router = APIRouter(prefix="/collections", tags=["collections"])


@router.post(
    "",
    response_model=CollectionSummaryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new document collection",
)
async def create_collection(
    payload: CollectionCreateRequest,
    current_user: CurrentUser,
    service: Annotated[CollectionService, Depends(get_collection_service)],
) -> CollectionSummaryResponse:
    return await service.create_collection(user=current_user, payload=payload)


@router.get(
    "",
    response_model=CollectionListResponse,
    summary="List collections owned by the authenticated user",
)
async def list_collections(
    current_user: CurrentUser,
    service: Annotated[CollectionService, Depends(get_collection_service)],
) -> CollectionListResponse:
    return await service.list_collections(user=current_user)


@router.get(
    "/{collection_id}",
    response_model=CollectionDetailResponse,
    summary="Get collection details and attached documents",
)
async def get_collection(
    collection_id: uuid.UUID,
    current_user: CurrentUser,
    service: Annotated[CollectionService, Depends(get_collection_service)],
) -> CollectionDetailResponse:
    return await service.get_collection_detail(user=current_user, collection_id=collection_id)


@router.patch(
    "/{collection_id}",
    response_model=CollectionSummaryResponse,
    summary="Rename or update description of a collection",
)
async def update_collection(
    collection_id: uuid.UUID,
    payload: CollectionUpdateRequest,
    current_user: CurrentUser,
    service: Annotated[CollectionService, Depends(get_collection_service)],
) -> CollectionSummaryResponse:
    return await service.update_collection(
        user=current_user,
        collection_id=collection_id,
        payload=payload,
    )


@router.delete(
    "/{collection_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a collection without deleting underlying documents",
)
async def delete_collection(
    collection_id: uuid.UUID,
    current_user: CurrentUser,
    service: Annotated[CollectionService, Depends(get_collection_service)],
) -> Response:
    await service.delete_collection(user=current_user, collection_id=collection_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{collection_id}/documents",
    response_model=CollectionDetailResponse,
    summary="Attach one or more owned documents to a collection",
)
async def add_documents_to_collection(
    collection_id: uuid.UUID,
    payload: CollectionAddDocumentsRequest,
    current_user: CurrentUser,
    service: Annotated[CollectionService, Depends(get_collection_service)],
) -> CollectionDetailResponse:
    return await service.add_documents(
        user=current_user,
        collection_id=collection_id,
        payload=payload,
    )


@router.delete(
    "/{collection_id}/documents/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove a document from a collection",
)
async def remove_document_from_collection(
    collection_id: uuid.UUID,
    document_id: uuid.UUID,
    current_user: CurrentUser,
    service: Annotated[CollectionService, Depends(get_collection_service)],
) -> Response:
    await service.remove_document(
        user=current_user,
        collection_id=collection_id,
        document_id=document_id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
