import os
from typing import Any

from dotenv import load_dotenv
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.models.models import Base

load_dotenv()

database_url = os.getenv("DATABASE_URL", "sqlite:///./voicebook.db")
engine_options: dict[str, Any] = (
    {"connect_args": {"check_same_thread": False}}
    if database_url.startswith("sqlite")
    else {}
)
if database_url in {"sqlite://", "sqlite:///:memory:"}:
    engine_options["poolclass"] = StaticPool
engine = create_engine(database_url, **engine_options)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def initialize_database():
    Base.metadata.create_all(bind=engine)
    existing_columns = {
        "appointments": {
            "calendar_event_id": "VARCHAR",
            "sms_consent": "BOOLEAN NOT NULL DEFAULT FALSE",
            "reminder_call_consent": "BOOLEAN NOT NULL DEFAULT FALSE",
        },
        "call_logs": {
            "direction": "VARCHAR NOT NULL DEFAULT 'INBOUND'",
            "avg_latency_ms": "INTEGER NOT NULL DEFAULT 0",
        },
    }
    inspector = inspect(engine)
    with engine.begin() as connection:
        for table_name, columns in existing_columns.items():
            if not inspector.has_table(table_name):
                continue
            present = {column["name"] for column in inspector.get_columns(table_name)}
            for column_name, definition in columns.items():
                if column_name not in present:
                    connection.execute(text(
                        f"ALTER TABLE {table_name} ADD COLUMN {column_name} {definition}"
                    ))
        if engine.dialect.name in {"sqlite", "postgresql"}:
            connection.execute(text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_confirmed_appointment_slot "
                "ON appointments (slot_time) WHERE status = 'CONFIRMED'"
            ))


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
