import json
import os

import websockets

from agents.call_agent import CallSessionManager

DEEPGRAM_URL = (
    "wss://api.deepgram.com/v1/listen"
    "?model=nova-3&language=multi&encoding=mulaw&sample_rate=8000"
    "&channels=1&endpointing=300&interim_results=true&utterance_end_ms=1000"
)


def connect_deepgram():
    api_key = os.getenv("DEEPGRAM_API_KEY")
    if not api_key:
        raise RuntimeError("DEEPGRAM_API_KEY is required to process a live call.")
    return websockets.connect(
        DEEPGRAM_URL,
        extra_headers={"Authorization": f"Token {api_key}"},
        open_timeout=10,
        ping_interval=20,
    )


async def forward_deepgram_transcripts(dg_ws, session: CallSessionManager):
    async for raw in dg_ws:
        result = json.loads(raw)
        if result.get("type") != "Results":
            continue

        channels = result.get("channel", {}).get("alternatives", [])
        if not channels:
            continue
        alternative = channels[0]
        text = alternative.get("transcript", "").strip()
        if not text:
            continue

        if not result.get("is_final", False):
            await session.handle_barge_in()
            continue

        detected_language = result.get("channel", {}).get("detected_language") or "en"
        await session.process_user_speech(text, detected_language)
