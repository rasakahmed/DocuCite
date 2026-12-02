"""Configurable chunk retrieval HTTP endpoint (vector, keyword, and hybrid RRF)."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import CurrentUser, get_retrieval_service
from app.schemas.retrieval import RetrievalSearchRequest, RetrievalSearchResponse
from app.services.retrieval_service import RetrievalService

router = APIRouter(prefix="/retrieval", tags=["retrieval"])


@router.post(
    "/search",
    response_model=RetrievalSearchResponse,
    summary="Search chunks in a collection or document via vector, keyword, or hybrid RRF",
)
async def search_chunks(
    payload: RetrievalSearchRequest,
    current_user: CurrentUser,
    service: Annotated[RetrievalService, Depends(get_retrieval_service)],
) -> RetrievalSearchResponse:
    return await service.search(user=current_user, payload=payload)
