"""Root API v1 router aggregating domain routers."""

from fastapi import APIRouter

from app.api.v1.auth import router as auth_router
from app.api.v1.collections import router as collections_router
from app.api.v1.conversations import router as conversations_router
from app.api.v1.dashboard import router as dashboard_router
from app.api.v1.documents import router as documents_router
from app.api.v1.health import router as health_router
from app.api.v1.retrieval import router as retrieval_router

api_v1_router = APIRouter()
api_v1_router.include_router(health_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(documents_router)
api_v1_router.include_router(collections_router)
api_v1_router.include_router(retrieval_router)
api_v1_router.include_router(conversations_router)
api_v1_router.include_router(dashboard_router)
