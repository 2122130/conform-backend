from fastapi import APIRouter
from app.services.cleanup import get_storage_stats

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/storage-stats")
async def storage_stats():
    return get_storage_stats()
