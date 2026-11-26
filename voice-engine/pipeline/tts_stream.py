import base64
import os

import httpx
from fastapi import WebSocket

CARTESIA_URL = "https://api.cartesia.ai/tts/bytes"


async def stream_tts_to_twilio(
    text: str,
    twilio_ws: WebSocket,
    stream_sid: str,
    language: str = "en",
):
    api_key = os.getenv("CARTESIA_API_KEY")
    voice_id = os.getenv("CARTESIA_VOICE_ID")
    if not api_key or not voice_id:
        raise RuntimeError("CARTESIA_API_KEY and CARTESIA_VOICE_ID are required for speech output.")

    payload = {
        "model_id": os.getenv("CARTESIA_MODEL_ID", "sonic-3.6"),
        "transcript": text,
        "voice": {"mode": "id", "id": voice_id},
        "output_format": {"container": "raw", "encoding": "pcm_mulaw", "sample_rate": 8000},
        "language": language,
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Cartesia-Version": os.getenv("CARTESIA_API_VERSION", "2026-08-14"),
        "Content-Type": "application/json",
    }

    buffer = bytearray()
    async with httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=5.0)) as client:
        async with client.stream("POST", CARTESIA_URL, json=payload, headers=headers) as response:
            response.raise_for_status()
            async for chunk in response.aiter_bytes():
                buffer.extend(chunk)
                while len(buffer) >= 1600:
                    await _send_audio(twilio_ws, stream_sid, bytes(buffer[:1600]))
                    del buffer[:1600]

    if buffer:
        await _send_audio(twilio_ws, stream_sid, bytes(buffer))


async def _send_audio(twilio_ws: WebSocket, stream_sid: str, audio: bytes):
    await twilio_ws.send_json({
        "event": "media",
        "streamSid": stream_sid,
        "media": {"payload": base64.b64encode(audio).decode("ascii")},
    })
