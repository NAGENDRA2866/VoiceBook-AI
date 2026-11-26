import json
import os
import unittest
from unittest.mock import patch

import httpx

from pipeline.llm_runner import _call_tool


class LlmToolApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_booking_tool_passes_caller_phone_and_consent_to_backend(self):
        requests = []

        def handler(request):
            requests.append(request)
            return httpx.Response(201, json={"success": True, "appointment_id": 42})

        with patch("pipeline.llm_runner.BACKEND_URL", "http://voicebook.test"), patch.dict(
            os.environ,
            {"API_ACCESS_TOKEN": "test-token"},
        ):
            async with httpx.AsyncClient(
                base_url="http://voicebook.test",
                transport=httpx.MockTransport(handler),
            ) as client:
                result = await _call_tool(
                    client,
                    "book_appointment",
                    {
                        "customer_name": "Avery Caller",
                        "service_type": "Consultation",
                        "slot_time": "2030-01-03T09:00:00",
                        "sms_consent": True,
                        "reminder_call_consent": False,
                    },
                    "+15550000000",
                )

        request = requests[0]
        self.assertEqual(request.url.path, "/appointments/book")
        self.assertEqual(request.headers["Authorization"], "Bearer test-token")
        payload = json.loads(request.content)
        self.assertEqual(payload["customer_phone"], "+15550000000")
        self.assertTrue(payload["sms_consent"])
        self.assertFalse(payload["reminder_call_consent"])
        self.assertEqual(json.loads(result)["appointment_id"], 42)

    async def test_backend_conflict_is_returned_to_agent_as_error(self):
        def handler(_request):
            return httpx.Response(409, json={"detail": "Slot already taken."})

        with patch("pipeline.llm_runner.BACKEND_URL", "http://voicebook.test"):
            async with httpx.AsyncClient(
                base_url="http://voicebook.test",
                transport=httpx.MockTransport(handler),
            ) as client:
                result = await _call_tool(
                    client,
                    "check_availability",
                    {"date": "2030-01-03"},
                    "+15550000000",
                )

        self.assertEqual(json.loads(result)["error"], "Slot already taken.")


if __name__ == "__main__":
    unittest.main()
