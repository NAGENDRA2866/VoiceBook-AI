import json
import os
from datetime import date, datetime, time, timedelta
from functools import lru_cache
from zoneinfo import ZoneInfo


class CalendarServiceError(RuntimeError):
    pass


def calendar_status():
    credentials_json = os.getenv("GOOGLE_CALENDAR_CREDENTIALS_JSON", "").strip()
    credentials_file = os.getenv("GOOGLE_CALENDAR_CREDENTIALS_FILE", "")
    configured = bool(
        (credentials_json or (credentials_file and os.path.isfile(credentials_file)))
        and os.getenv("GOOGLE_CALENDAR_ID")
    )
    return {
        "provider": "Google Calendar",
        "configured": configured,
        "mode": "GOOGLE_CALENDAR" if configured else "LOCAL_DATABASE",
        "calendar_id": os.getenv("GOOGLE_CALENDAR_ID", ""),
        "timezone": os.getenv("CLINIC_TIMEZONE", "UTC"),
    }


@lru_cache(maxsize=1)
def _calendar_client():
    status = calendar_status()
    if not status["configured"]:
        return None

    try:
        from google.oauth2.service_account import Credentials
        from googleapiclient.discovery import build

        scopes = ["https://www.googleapis.com/auth/calendar"]
        credentials_json = os.getenv("GOOGLE_CALENDAR_CREDENTIALS_JSON", "").strip()
        if credentials_json:
            credentials = Credentials.from_service_account_info(
                json.loads(credentials_json),
                scopes=scopes,
            )
        else:
            credentials = Credentials.from_service_account_file(
                os.environ["GOOGLE_CALENDAR_CREDENTIALS_FILE"],
                scopes=scopes,
            )
        return build("calendar", "v3", credentials=credentials, cache_discovery=False)
    except Exception as exc:
        raise CalendarServiceError(f"Google Calendar configuration failed: {exc}") from exc


def _calendar_time(value: datetime) -> dict[str, str]:
    timezone = os.getenv("CLINIC_TIMEZONE", "UTC")
    aware = value.replace(tzinfo=ZoneInfo(timezone))
    return {"dateTime": aware.isoformat(), "timeZone": timezone}


def get_busy_slots(day: date, slot_times: list[time]) -> set[str]:
    client = _calendar_client()
    if client is None:
        return set()

    timezone = os.getenv("CLINIC_TIMEZONE", "UTC")
    day_start = datetime.combine(day, time.min, tzinfo=ZoneInfo(timezone))
    day_end = day_start + timedelta(days=1)
    try:
        response = client.freebusy().query(body={
            "timeMin": day_start.isoformat(),
            "timeMax": day_end.isoformat(),
            "timeZone": timezone,
            "items": [{"id": os.environ["GOOGLE_CALENDAR_ID"]}],
        }).execute()
        busy = response["calendars"][os.environ["GOOGLE_CALENDAR_ID"]]["busy"]
        busy_ranges = [
            (
                datetime.fromisoformat(item["start"]),
                datetime.fromisoformat(item["end"]),
            )
            for item in busy
        ]
    except Exception as exc:
        raise CalendarServiceError(f"Google Calendar availability check failed: {exc}") from exc

    unavailable = set()
    for slot in slot_times:
        start = datetime.combine(day, slot, tzinfo=ZoneInfo(timezone))
        end = start + timedelta(minutes=30)
        if any(start < busy_end and end > busy_start for busy_start, busy_end in busy_ranges):
            unavailable.add(start.replace(tzinfo=None).isoformat())
    return unavailable


def create_appointment_event(appointment) -> str | None:
    client = _calendar_client()
    if client is None:
        return None

    start = datetime.fromisoformat(appointment.slot_time)
    event = {
        "summary": f"{appointment.service_type} — {appointment.customer_name}",
        "description": f"VoiceBook AI appointment. Contact: {appointment.customer_phone}",
        "start": _calendar_time(start),
        "end": _calendar_time(start + timedelta(minutes=30)),
    }
    try:
        created = client.events().insert(
            calendarId=os.environ["GOOGLE_CALENDAR_ID"],
            body=event,
        ).execute()
        return created["id"]
    except Exception as exc:
        raise CalendarServiceError(f"Google Calendar event creation failed: {exc}") from exc


def update_appointment_event(event_id: str | None, appointment) -> str | None:
    if not event_id:
        return create_appointment_event(appointment)

    client = _calendar_client()
    if client is None:
        return None

    start = datetime.fromisoformat(appointment.slot_time)
    event = {
        "summary": f"{appointment.service_type} — {appointment.customer_name}",
        "description": f"VoiceBook AI appointment. Contact: {appointment.customer_phone}",
        "start": _calendar_time(start),
        "end": _calendar_time(start + timedelta(minutes=30)),
    }
    try:
        updated = client.events().update(
            calendarId=os.environ["GOOGLE_CALENDAR_ID"],
            eventId=event_id,
            body=event,
        ).execute()
        return updated["id"]
    except Exception as exc:
        raise CalendarServiceError(f"Google Calendar event update failed: {exc}") from exc


def delete_appointment_event(event_id: str | None) -> None:
    if not event_id:
        return
    client = _calendar_client()
    if client is None:
        return
    try:
        client.events().delete(
            calendarId=os.environ["GOOGLE_CALENDAR_ID"],
            eventId=event_id,
        ).execute()
    except Exception as exc:
        raise CalendarServiceError(f"Google Calendar event cancellation failed: {exc}") from exc