import asyncio
import logging
import os
from contextlib import asynccontextmanager

from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from twilio.request_validator import RequestValidator

from agents.call_agent import CallSessionManager
from pipeline.stt_stream import connect_deepgram, forward_deepgram_transcripts
from telephony.twilio_ws import forward_twilio_audio

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger(__name__)


def _validate_twilio_websocket(websocket: WebSocket) -> bool:
    token = os.getenv("TWILIO_AUTH_TOKEN")
    if not token:
        return os.getenv("APP_ENV", "development").lower() != "production"

    signature = websocket.headers.get("x-twilio-signature", "")
    if not signature:
        return False

    public_url = os.getenv("VOICE_ENGINE_PUBLIC_URL")
    if public_url:
        url = public_url.rstrip("/") + websocket.url.path
        if websocket.url.query:
            url = f"{url}?{websocket.url.query}"
    else:
        scheme = "https" if websocket.url.scheme == "wss" else "http"
        url = f"{scheme}://{websocket.headers.get('host', websocket.url.netloc)}{websocket.url.path}"
    return RequestValidator(token).validate(url, {}, signature)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    yield


app = FastAPI(title="VoiceBook AI Real-Time Voice Engine", lifespan=lifespan)


@app.get("/health")
def health_check():
    return {
        "status": "ok",
        "providers": {
            "deepgram": bool(os.getenv("DEEPGRAM_API_KEY")),
            "groq": bool(os.getenv("GROQ_API_KEY")),
            "cartesia": bool(os.getenv("CARTESIA_API_KEY") and os.getenv("CARTESIA_VOICE_ID")),
        },
    }


@app.websocket("/ws/call")
async def handle_call(twilio_ws: WebSocket):
    if not _validate_twilio_websocket(twilio_ws):
        await twilio_ws.close(code=1008, reason="Invalid Twilio signature or missing configuration.")
        return

    await twilio_ws.accept()
    session = CallSessionManager(twilio_ws)
    outcome = "FAILED"
    tasks = []
    try:
        async with connect_deepgram() as deepgram_ws:
            tasks = [
                asyncio.create_task(forward_twilio_audio(twilio_ws, deepgram_ws, session)),
                asyncio.create_task(forward_deepgram_transcripts(deepgram_ws, session)),
            ]
            _, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in pending:
                task.cancel()
            results = await asyncio.gather(*tasks, return_exceptions=True)
            for result in results:
                if isinstance(result, Exception):
                    raise result
        outcome = "COMPLETED"
    except WebSocketDisconnect:
        outcome = "DISCONNECTED"
    except Exception:
        logger.exception("Voice call processing failed.")
    finally:
        for task in tasks:
            if not task.done():
                task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        if session.tts_task and not session.tts_task.done():
            session.tts_task.cancel()
            await asyncio.gather(session.tts_task, return_exceptions=True)
        try:
            await session.save_call_summary(outcome)
        except Exception:
            logger.exception("Could not save call summary for %s.", session.call_sid or "unknown")
