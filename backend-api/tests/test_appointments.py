import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import get_db
from app.main import app
from app.models.models import Base


class AppointmentApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        cls.session_factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
        Base.metadata.create_all(bind=engine)

        def override_get_db():
            db = cls.session_factory()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        cls.original_ws_url = app.state.voice_engine_ws_url
        app.state.voice_engine_ws_url = "wss://test-voice.example/ws/call"
        cls.client = TestClient(app)
        cls.engine = engine

    @classmethod
    def tearDownClass(cls):
        app.dependency_overrides.clear()
        app.state.voice_engine_ws_url = cls.original_ws_url
        cls.engine.dispose()

    def setUp(self):
        self.configuration_patch = patch.dict(
            "os.environ",
            {
                "APP_ENV": "development",
                "API_ACCESS_TOKEN": "",
                "VOICE_ENGINE_API_TOKEN": "",
            },
        )
        self.configuration_patch.start()
        self.calendar_busy_patch = patch(
            "app.routes.appointments.get_busy_slots",
            return_value=set(),
        )
        self.calendar_event_patch = patch(
            "app.routes.appointments.create_appointment_event",
            return_value=None,
        )
        self.sms_configured_patch = patch(
            "app.routes.appointments.sms_is_configured",
            return_value=False,
        )
        self.calendar_busy_patch.start()
        self.calendar_event_patch.start()
        self.sms_configured_patch.start()
        with self.session_factory() as db:
            for table in reversed(Base.metadata.sorted_tables):
                db.execute(table.delete())
            db.commit()

    def tearDown(self):
        self.calendar_busy_patch.stop()
        self.calendar_event_patch.stop()
        self.sms_configured_patch.stop()
        self.configuration_patch.stop()

    def test_booking_removes_slot_and_duplicate_returns_conflict(self):
        slot = "2030-01-03T09:00:00"
        payload = {
            "customer_name": "Avery Caller",
            "customer_phone": "+15550000000",
            "slot_time": slot,
        }

        response = self.client.post("/appointments/book", json=payload)

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["slot_time"], slot)
        self.assertEqual(
            self.client.post("/appointments/book", json=payload).status_code,
            409,
        )
        slots = self.client.get("/appointments/slots", params={"date": "2030-01-03"})
        self.assertNotIn(slot, slots.json()["available_slots"])

    def test_available_slots_include_expanded_daytime_schedule(self):
        response = self.client.get(
            "/appointments/slots",
            params={"date": "2030-01-03"},
        )

        self.assertEqual(
            response.json()["available_slots"],
            [
                "2030-01-03T09:00:00",
                "2030-01-03T10:00:00",
                "2030-01-03T11:00:00",
                "2030-01-03T13:00:00",
                "2030-01-03T14:00:00",
                "2030-01-03T15:00:00",
                "2030-01-03T16:00:00",
                "2030-01-03T17:00:00",
            ],
        )

    def test_booking_cancellation_and_reschedule(self):
        created = self.client.post(
            "/appointments/book",
            json={
                "customer_name": "Avery Caller",
                "customer_phone": "+15550000000",
                "slot_time": "2030-01-03T09:00:00",
            },
        )
        appointment_id = created.json()["appointment_id"]

        moved = self.client.post(
            f"/appointments/{appointment_id}/reschedule",
            json={
                "caller_phone": "+15550000000",
                "slot_time": "2030-01-03T17:00:00",
            },
        )
        self.assertEqual(moved.status_code, 200)
        self.assertEqual(moved.json()["slot_time"], "2030-01-03T17:00:00")

        cancelled = self.client.post(
            f"/appointments/{appointment_id}/cancel",
            json={"caller_phone": "+15550000000"},
        )
        self.assertEqual(cancelled.status_code, 200)
        self.assertEqual(cancelled.json()["status"], "CANCELLED")

    def test_caller_cannot_change_another_callers_appointment(self):
        created = self.client.post(
            "/appointments/book",
            json={
                "customer_name": "Avery Caller",
                "customer_phone": "+15550000000",
                "slot_time": "2030-01-03T09:00:00",
            },
        )
        appointment_id = created.json()["appointment_id"]

        response = self.client.post(
            f"/appointments/{appointment_id}/cancel",
            json={"caller_phone": "+15551111111"},
        )
        self.assertEqual(response.status_code, 404)

    @patch.dict("os.environ", {"VOICE_ENGINE_API_TOKEN": ""})
    def test_call_summary_is_visible_to_dashboard(self):
        response = self.client.post(
            "/telephony/logs/sync",
            json={
                "call_sid": "CA-test",
                "caller_phone": "+15550000000",
                "transcript": "I'd like an appointment.",
                "avg_latency_ms": 400,
            },
        )

        self.assertEqual(response.status_code, 200)
        logs = self.client.get("/telephony/logs").json()
        self.assertEqual(logs[0]["call_sid"], "CA-test")
        self.assertEqual(logs[0]["avg_latency_ms"], 400)

    def test_booking_rejects_times_outside_the_published_schedule(self):
        response = self.client.post(
            "/appointments/book",
            json={
                "customer_name": "Avery Caller",
                "customer_phone": "+15550000000",
                "slot_time": "2030-01-03T12:00:00",
            },
        )

        self.assertEqual(response.status_code, 422)

    @patch("app.routes.telephony._validate_twilio_request")
    def test_incoming_twilio_webhook_returns_escaped_stream_twiml(self, _validate):
        del _validate
        response = self.client.post(
            "/telephony/incoming",
            data={"CallSid": "CA-incoming", "From": "+1555&<000000"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("wss://test-voice.example/ws/call", response.text)
        self.assertIn("&amp;", response.text)
        self.assertIn("&lt;", response.text)

    def test_call_summary_rejects_unreasonable_transcript_size(self):
        response = self.client.post(
            "/telephony/logs/sync",
            json={
                "call_sid": "CA-large",
                "transcript": "x" * 250_001,
            },
        )
        self.assertEqual(response.status_code, 422)

    @patch("app.routes.telephony._validate_twilio_request")
    def test_sms_stop_keyword_disables_future_appointment_texts(self, _validate):
        del _validate
        created = self.client.post(
            "/appointments/book",
            json={
                "customer_name": "Avery Caller",
                "customer_phone": "+15550000000",
                "slot_time": "2030-01-03T09:00:00",
                "sms_consent": True,
            },
        )
        self.assertEqual(created.status_code, 201)

        response = self.client.post(
            "/telephony/sms",
            data={"From": "+15550000000", "Body": "STOP"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("unsubscribed", response.text)
        with self.session_factory() as db:
            from app.models.models import Appointment

            appointment = db.get(Appointment, created.json()["appointment_id"])
            if appointment is None:
                self.fail("Booked appointment was not found.")
            self.assertFalse(appointment.sms_consent)

    @patch.dict("os.environ", {"API_ACCESS_TOKEN": "test-token"})
    def test_dashboard_endpoints_require_configured_bearer_token(self):
        self.assertEqual(self.client.get("/appointments").status_code, 401)
        response = self.client.get(
            "/appointments",
            headers={"Authorization": "Bearer test-token"},
        )
        self.assertEqual(response.status_code, 200)


if __name__ == "__main__":
    unittest.main()
