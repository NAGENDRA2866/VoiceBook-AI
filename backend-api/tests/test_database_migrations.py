import unittest
from unittest.mock import patch

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.pool import StaticPool

from app.core.database import initialize_database


class DatabaseMigrationTests(unittest.TestCase):
    def test_existing_database_is_upgraded_without_losing_bookings(self):
        engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        try:
            with engine.begin() as connection:
                connection.execute(text(
                    "CREATE TABLE appointments ("
                    "id INTEGER PRIMARY KEY, customer_name VARCHAR NOT NULL, "
                    "customer_phone VARCHAR NOT NULL, service_type VARCHAR, "
                    "slot_time VARCHAR NOT NULL, status VARCHAR, created_at DATETIME)"
                ))
                connection.execute(text(
                    "INSERT INTO appointments "
                    "(id, customer_name, customer_phone, slot_time, status) "
                    "VALUES (1, 'Existing Caller', '+15550000000', "
                    "'2030-01-03T09:00:00', 'CONFIRMED')"
                ))
                connection.execute(text(
                    "CREATE TABLE call_logs ("
                    "id INTEGER PRIMARY KEY, call_sid VARCHAR UNIQUE, "
                    "caller_phone VARCHAR, transcript TEXT, outcome VARCHAR)"
                ))

            with patch("app.core.database.engine", engine):
                initialize_database()

            with engine.connect() as connection:
                booking = connection.execute(
                    text("SELECT customer_name, slot_time FROM appointments WHERE id = 1")
                ).one()
                self.assertEqual(booking, ("Existing Caller", "2030-01-03T09:00:00"))

            appointment_columns = {
                column["name"] for column in inspect(engine).get_columns("appointments")
            }
            call_columns = {column["name"] for column in inspect(engine).get_columns("call_logs")}
            self.assertTrue({"calendar_event_id", "sms_consent", "reminder_call_consent"} <= appointment_columns)
            self.assertTrue({"direction", "avg_latency_ms"} <= call_columns)
            self.assertTrue(inspect(engine).has_table("reminder_dispatches"))
        finally:
            engine.dispose()


if __name__ == "__main__":
    unittest.main()
