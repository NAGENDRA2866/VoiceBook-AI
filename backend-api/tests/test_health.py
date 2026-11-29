import os
import unittest
from unittest.mock import Mock, patch

import httpx

from app.routes.health import integrations_status


class IntegrationHealthTests(unittest.TestCase):
    def test_reports_voice_engine_provider_status_from_health_endpoint(self):
        response = Mock()
        response.json.return_value = {
            "status": "ok",
            "providers": {
                "deepgram": True,
                "groq": True,
                "cartesia": True,
            },
        }

        with (
            patch.dict(
                os.environ,
                {"VOICE_ENGINE_WS_URL": "wss://voice-engine.example/ws/call"},
                clear=True,
            ),
            patch("app.routes.health.httpx.get", return_value=response) as get,
        ):
            result = integrations_status()

        self.assertEqual(
            result["voice_engine"],
            {
                "status": "ok",
                "deepgram": True,
                "llm": True,
                "tts": True,
            },
        )
        get.assert_called_once_with(
            "https://voice-engine.example/health",
            timeout=2.0,
        )

    def test_reports_unavailable_voice_engine_when_health_check_fails(self):
        with (
            patch.dict(
                os.environ,
                {"VOICE_ENGINE_WS_URL": "wss://voice-engine.example/ws/call"},
                clear=True,
            ),
            patch(
                "app.routes.health.httpx.get",
                side_effect=httpx.ConnectError("connection failed"),
            ),
        ):
            result = integrations_status()

        self.assertEqual(result["voice_engine"]["status"], "unavailable")
        self.assertFalse(result["voice_engine"]["deepgram"])
        self.assertFalse(result["voice_engine"]["llm"])
        self.assertFalse(result["voice_engine"]["tts"])
