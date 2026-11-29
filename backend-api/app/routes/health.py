import logging
import os
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, Depends

from app.core.security import require_api_access
from app.services.calendar_service import calendar_status
from app.services.sms_service import sms_is_configured
from app.services.twilio_service import telephony_is_configured

router = APIRouter(tags=["Health"])
logger = logging.getLogger(__name__)


def _voice_engine_status():
    ws_url = os.getenv("VOICE_ENGINE_WS_URL", "").strip()
    parsed_url = urlsplit(ws_url)
    if parsed_url.scheme != "wss" or not parsed_url.netloc or parsed_url.path != "/ws/call":
        return {
            "status": "not_configured",
            "deepgram": False,
            "llm": False,
            "tts": False,
        }

    try:
        response = httpx.get(f"https://{parsed_url.netloc}/health", timeout=2.0)
        response.raise_for_status()
        health = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("Voice engine health check failed: %s", exc)
        return {
            "status": "unavailable",
            "error": "Voice engine health check failed.",
            "deepgram": False,
            "llm": False,
            "tts": False,
        }

    providers = health.get("providers") if isinstance(health, dict) else None
    if not isinstance(providers, dict):
        return {
            "status": "invalid_response",
            "error": "Voice engine health response did not include provider status.",
            "deepgram": False,
            "llm": False,
            "tts": False,
        }

    return {
        "status": health.get("status", "unknown"),
        "deepgram": bool(providers.get("deepgram")),
        "llm": bool(providers.get("groq")),
        "tts": bool(providers.get("cartesia")),
    }


@router.get("/health")
def health_check():
    return {"status": "ok"}


@router.get("/integrations", dependencies=[Depends(require_api_access)])
def integrations_status():
    return {
        "calendar": calendar_status(),
        "sms": {"configured": sms_is_configured()},
        "telephony": {"configured": telephony_is_configured()},
        "voice_engine": _voice_engine_status(),
    }
