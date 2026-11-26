from fastapi import APIRouter

from app.services.calendar_service import calendar_status

router = APIRouter(prefix="/calendar", tags=["Calendar"])


@router.get("/status")
def calendar_sync_status():
    return calendar_status()