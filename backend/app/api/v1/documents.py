"""Document upload, status inspection, private file streaming, reprocess, and delete routes."""

import uuid
from typing import Annotated, Literal

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    Query,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ai.embeddings.embedder import EmbeddingProvider
from app.api.deps import (
    CurrentUser,
    get_document_service,
    get_embedding_provider,
    get_session_factory,
)
from app.core.config import Settings, get_settings
from app.core.rate_limit import enforce_upload_rate_limit
from app.schemas.document import (
    DocumentListResponse,
    DocumentResponse,
    DocumentUploadResponse,
)
from app.services.document_service import DocumentService
from app.workers.ingestion_worker import run_document_ingestion_task

router = APIRouter(prefix="/documents", tags=["documents"])


@router.post(
    "/upload",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_upload_rate_limit)],
    summary="Upload one or more PDF/TXT files and enqueue background ingestion",
)
async def upload_documents(
    background_tasks: BackgroundTasks,
    current_user: CurrentUser,
    service: Annotated[DocumentService, Depends(get_document_service)],
    settings: Annotated[Settings, Depends(get_settings)],
    embedder: Annotated[EmbeddingProvider, Depends(get_embedding_provider)],
    session_factory: Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)],
    files: Annotated[list[UploadFile], File(description="One or more .pdf or .txt files")],
    collection_id: Annotated[uuid.UUID | None, Form()] = None,
) -> DocumentUploadResponse:
    queued_items = await service.upload_documents(
        user=current_user,
        files=files,
        collection_id=collection_id,
    )
    for item in queued_items:
        background_tasks.add_task(
            run_document_ingestion_task,
            document_id=item.document_id,
            job_id=item.job_id,
            session_factory=session_factory,
            settings=settings,
            embedder=embedder,
        )
    return DocumentUploadResponse(uploaded=[item.response for item in queued_items])


@router.get(
    "",
    response_model=DocumentListResponse,
    summary="List documents owned by the authenticated user",
)
async def list_documents(
    current_user: CurrentUser,
    service: Annotated[DocumentService, Depends(get_document_service)],
    status_filter: Annotated[
        Literal["queued", "processing", "ready", "failed"] | None,
        Query(alias="status"),
    ] = None,
    collection_id: Annotated[uuid.UUID | None, Query()] = None,
) -> DocumentListResponse:
    return await service.list_documents(
        user=current_user,
        status_filter=status_filter,
        collection_id=collection_id,
    )


@router.get(
    "/{document_id}",
    response_model=DocumentResponse,
    summary="Get document details and latest ingestion job status",
)
async def get_document(
    document_id: uuid.UUID,
    current_user: CurrentUser,
    service: Annotated[DocumentService, Depends(get_document_service)],
) -> DocumentResponse:
    return await service.get_document(user=current_user, document_id=document_id)


@router.get(
    "/{document_id}/file",
    summary="Stream original private PDF or TXT file for document viewer",
)
async def download_document_file(
    document_id: uuid.UUID,
    current_user: CurrentUser,
    service: Annotated[DocumentService, Depends(get_document_service)],
) -> FileResponse:
    private_file = await service.get_private_file(user=current_user, document_id=document_id)
    return FileResponse(
        path=private_file.path,
        media_type=private_file.mime_type,
        filename=private_file.filename,
        content_disposition_type="inline",
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.post(
    "/{document_id}/reprocess",
    response_model=DocumentResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(enforce_upload_rate_limit)],
    summary="Re-enqueue background ingestion for a failed document",
)
async def reprocess_document(
    document_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    current_user: CurrentUser,
    service: Annotated[DocumentService, Depends(get_document_service)],
    settings: Annotated[Settings, Depends(get_settings)],
    embedder: Annotated[EmbeddingProvider, Depends(get_embedding_provider)],
    session_factory: Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)],
) -> DocumentResponse:
    queued = await service.reprocess_document(user=current_user, document_id=document_id)
    background_tasks.add_task(
        run_document_ingestion_task,
        document_id=queued.document_id,
        job_id=queued.job_id,
        session_factory=session_factory,
        settings=settings,
        embedder=embedder,
        force_reembed=True,
    )
    return queued.response


@router.delete(
    "/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete document, cascaded pgvector chunks, and private stored file",
)
async def delete_document(
    document_id: uuid.UUID,
    current_user: CurrentUser,
    service: Annotated[DocumentService, Depends(get_document_service)],
) -> Response:
    await service.delete_document(user=current_user, document_id=document_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
