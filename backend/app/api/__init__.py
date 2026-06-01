from fastapi import APIRouter

from app.api import (
    assistant,
    client_chat,
    dataroom,
    deals,
    diligence,
    documents,
    folders,
    portal,
    timeline,
    webhooks,
)

api_router = APIRouter()
api_router.include_router(deals.router)
api_router.include_router(documents.router)
api_router.include_router(folders.router)
api_router.include_router(timeline.router)
api_router.include_router(assistant.router)
api_router.include_router(diligence.router)
api_router.include_router(client_chat.router)
api_router.include_router(dataroom.router)
api_router.include_router(portal.router)
api_router.include_router(webhooks.router)
