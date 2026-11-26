import unittest

from fastapi.testclient import TestClient

from main_agent import app


class VoiceHealthTests(unittest.TestCase):
    def test_health_reports_provider_configuration_without_calling_providers(self):
        response = TestClient(app).get("/health")

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["status"], "ok")
        self.assertEqual(set(body["providers"]), {"deepgram", "groq", "cartesia"})
        self.assertTrue(all(isinstance(value, bool) for value in body["providers"].values()))


if __name__ == "__main__":
    unittest.main()
