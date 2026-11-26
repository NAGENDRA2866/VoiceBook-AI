import base64
import binascii
import json
import logging

from fastapi import WebSocket, WebSocketDisconnect

from agents.call_agent import CallSessionManager

logger = logging.getLogger(__name__)


async def forward_twilio_audio(twilio_ws: WebSocket, dg_ws, session: CallSessionManager):
    try:
        async for raw in twilio_ws.iter_text():
            try:
                message = json.loads(raw)
            except json.JSONDecodeError:
                logger.warning("Ignoring invalid JSON from Twilio media stream.")
                continue

            event = message.get("event")
            if event == "connected":
                continue
            if event == "start":
                start_payload = message.get("start", {})
                stream_sid = message.get("streamSid")
                if not stream_sid:
                    raise ValueError("Twilio start event did not include streamSid.")
                await session.start_call(start_payload, stream_sid)
            elif event == "media":
                media = message.get("media", {})
                if media.get("track") not in (None, "inbound"):
                    continue
                try:
                    audio = base64.b64decode(media["payload"], validate=True)
                except (KeyError, binascii.Error) as exc:
                    logger.warning("Ignoring malformed audio frame from Twilio: %s", exc)
                    continue
                await dg_ws.send(audio)
            elif event == "stop":
                await dg_ws.send(json.dumps({"type": "CloseStream"}))
                return
    except WebSocketDisconnect:
        logger.info("Twilio media stream disconnected.")
