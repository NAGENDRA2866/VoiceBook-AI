import asyncio
import logging
import os
import time

import httpx
from fastapi import WebSocket
from groq.types.chat import ChatCompletionMessageParam

from pipeline.llm_runner import run_llm_turn
from pipeline.tts_stream import stream_tts_to_twilio

logger = logging.getLogger(__name__)
BACKEND_URL = os.getenv("BACKEND_API_URL", "http://127.0.0.1:8000").rstrip("/")


class CallSessionManager:
    def __init__(self, twilio_ws: WebSocket):
        self.twilio_ws = twilio_ws
        self.stream_sid: str | None = None
        self.call_sid: str | None = None
        self.caller_phone = "Unknown"
        self.direction = "INBOUND"
        self.customer_name = ""
        self.history: list[ChatCompletionMessageParam] = []
        self.transcript_lines: list[str] = []
        self.latencies: list[int] = []
        self.tts_task: asyncio.Task | None = None

    async def start_call(self, start_payload: dict, stream_sid: str):
        params = start_payload.get("customParameters", {})
        self.stream_sid = stream_sid
        self.call_sid = params.get("call_sid") or start_payload.get("callSid")
        self.caller_phone = params.get("caller_phone", "Unknown")
        self.customer_name = params.get("customer_name", "")
        self.direction = "OUTBOUND" if params.get("mode") == "REMINDER" else "INBOUND"

        if self.direction == "OUTBOUND":
            clinic_name = os.getenv("CLINIC_NAME", "VoiceBook Clinic")
            greeting = (
                f"Hello {self.customer_name}, this is an automated reminder from {clinic_name} about "
                f"your appointment at {self._spoken_time(params.get('slot_time', ''))}. "
                "This call may be transcribed to manage your appointment. Would you like to keep, reschedule, or cancel it?"
            )
        else:
            greeting = (
                "Hello, I'm Aria, VoiceBook's AI scheduling assistant. This call may be transcribed "
                "to manage your appointment. I can help you book, reschedule, or cancel a visit."
            )

        self._record("Aria", greeting)
        self.tts_task = asyncio.create_task(self._speak(greeting))

    @staticmethod
    def _spoken_time(value: str) -> str:
        try:
            from datetime import datetime

            return datetime.fromisoformat(value).strftime("%A, %B %d at %I:%M %p")
        except ValueError:
            return value or "your scheduled time"

    def _record(self, speaker: str, text: str):
        self.transcript_lines.append(f"{speaker}: {text}")

    async def _speak(self, text: str, language: str = "en"):
        if not self.stream_sid:
            return
        try:
            await stream_tts_to_twilio(
                text,
                self.twilio_ws,
                self.stream_sid,
                language=language[:2],
            )
        except Exception:
            logger.exception("Text-to-speech failed for call %s.", self.call_sid or "unknown")

    async def handle_barge_in(self):
        if self.tts_task and not self.tts_task.done():
            self.tts_task.cancel()
            try:
                await self.tts_task
            except asyncio.CancelledError:
                pass
            if self.stream_sid:
                await self.twilio_ws.send_json({"event": "clear", "streamSid": self.stream_sid})

    async def process_user_speech(self, text: str, detected_lang: str = "en"):
        started = time.perf_counter()
        self._record("Caller", text)
        self.history.append({"role": "user", "content": text})
        try:
            reply = await run_llm_turn(self.history, self.caller_phone)
        except Exception:
            logger.exception("Language-model turn failed for call %s.", self.call_sid or "unknown")
            reply = "I'm having trouble reaching the scheduling system right now. Please try again in a moment."

        latency_ms = int((time.perf_counter() - started) * 1000)
        self.latencies.append(latency_ms)
        logger.info(
            "Call %s turn completed in %d ms (%s).",
            self.call_sid or "unknown",
            latency_ms,
            detected_lang,
        )
        self._record("Aria", reply)
        self.tts_task = asyncio.create_task(self._speak(reply, detected_lang))

    async def save_call_summary(self, outcome: str = "COMPLETED"):
        if not self.call_sid:
            return
        average_latency = int(sum(self.latencies) / len(self.latencies)) if self.latencies else 0
        headers = {}
        api_token = os.getenv("VOICE_ENGINE_API_TOKEN")
        if api_token:
            headers["Authorization"] = f"Bearer {api_token}"

        payload = {
            "call_sid": self.call_sid,
            "caller_phone": self.caller_phone,
            "direction": self.direction,
            "transcript": "\n".join(self.transcript_lines),
            "outcome": outcome,
            "avg_latency_ms": average_latency,
        }
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.post(
                f"{BACKEND_URL}/telephony/logs/sync",
                json=payload,
                headers=headers,
            )
            response.raise_for_status()
