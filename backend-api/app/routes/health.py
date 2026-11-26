import os

from fastapi import APIRouter, Depends

from app.core.security import require_api_access
from app.services.calendar_service import calendar_status
from app.services.sms_service import sms_is_configured
from app.services.twilio_service import telephony_is_configured

router = APIRouter(tags=["Health"])


@router.get("/health")
def health_check():
    return {"status": "ok"}


@router.get("/integrations", dependencies=[Depends(require_api_access)])
def integrations_status():
    return {
        "calendar": calendar_status(),
        "sms": {"configured": sms_is_configured()},
        "telephony": {"configured": telephony_is_configured()},
        "voice_engine": {
            "deepgram": bool(os.getenv("DEEPGRAM_API_KEY")),
            "llm": bool(os.getenv("GROQ_API_KEY")),
            "tts": bool(os.getenv("CARTESIA_API_KEY") and os.getenv("CARTESIA_VOICE_ID")),
        },
    }
