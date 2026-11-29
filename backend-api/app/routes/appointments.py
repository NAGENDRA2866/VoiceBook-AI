import logging
from datetime import date, datetime, time

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_api_access
from app.core.timezone import clinic_now
from app.models.models import Appointment
from app.services.calendar_service import (
    CalendarServiceError,
    calendar_status,
    create_appointment_event,
    delete_appointment_event,
    get_busy_slots,
    update_appointment_event,
)
from app.services.sms_service import SmsServiceError, send_booking_confirmation, send_sms, sms_is_configured

logger = logging.getLogger(__name__)
router = APIRouter(
    prefix="/appointments",
    tags=["Appointments"],
    dependencies=[Depends(require_api_access)],
)
DAILY_SLOTS = (
    time(9),
    time(10),
    time(11),
    time(13),
    time(14),
    time(15),
    time(16),
    time(17),
)


class BookingRequest(BaseModel):
    customer_name: str = Field(min_length=1, max_length=200)
    customer_phone: str = Field(min_length=1, max_length=40)
    slot_time: datetime
    service_type: str = Field(default="General Consultation", min_length=1, max_length=200)
    sms_consent: bool = False
    reminder_call_consent: bool = False


class RescheduleRequest(BaseModel):
    slot_time: datetime
    caller_phone: str | None = Field(default=None, max_length=40)


class CancelRequest(BaseModel):
    caller_phone: str | None = Field(default=None, max_length=40)


def _normalized_slot(value: datetime) -> str:
    if value.tzinfo is not None or value.time() not in DAILY_SLOTS:
        raise HTTPException(status_code=422, detail="Choose one of the available appointment times.")
    if value <= clinic_now():
        raise HTTPException(status_code=422, detail="Appointment time must be in the future.")
    return value.replace(microsecond=0).isoformat()


def _validate_slot(db: Session, value: datetime, exclude_id: int | None = None) -> str:
    slot_time = _normalized_slot(value)
    query = db.query(Appointment).filter(
        Appointment.slot_time == slot_time,
        Appointment.status == "CONFIRMED",
    )
    if exclude_id is not None:
        query = query.filter(Appointment.id != exclude_id)
    if query.first():
        raise HTTPException(status_code=409, detail="Slot already taken. Please choose another time.")

    try:
        busy_slots = get_busy_slots(value.date(), list(DAILY_SLOTS))
    except CalendarServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    if slot_time in busy_slots:
        raise HTTPException(status_code=409, detail="Slot is busy in the connected Google Calendar.")
    return slot_time


def _calendar_result(operation, *args):
    try:
        event_id = operation(*args)
        return {
            "status": "synced" if event_id or calendar_status()["configured"] else "not_configured",
            "event_id": event_id,
        }
    except CalendarServiceError as exc:
        logger.error("%s", exc)
        return {"status": "failed", "error": str(exc)}


def _send_confirmation(appointment):
    if not appointment.sms_consent:
        return {"status": "not_consented"}
    if not sms_is_configured():
        return {"status": "not_configured"}
    try:
        return {"status": "sent", "message_id": send_booking_confirmation(appointment)}
    except SmsServiceError as exc:
        logger.error("%s", exc)
        return {"status": "failed", "error": str(exc)}


@router.get("/slots")
def get_available_slots(slot_date: date = Query(alias="date"), db: Session = Depends(get_db)):
    now = clinic_now()
    if slot_date < now.date():
        return {"date": slot_date.isoformat(), "available_slots": []}

    day_start = datetime.combine(slot_date, time.min).isoformat()
    day_end = datetime.combine(slot_date, time.max).isoformat()
    booked = db.query(Appointment.slot_time).filter(
        Appointment.slot_time >= day_start,
        Appointment.slot_time <= day_end,
        Appointment.status == "CONFIRMED",
    ).all()
    booked_times = {datetime.fromisoformat(row[0]) for row in booked}
    available = [
        datetime.combine(slot_date, slot).isoformat()
        for slot in DAILY_SLOTS
        if datetime.combine(slot_date, slot) > now
        and datetime.combine(slot_date, slot) not in booked_times
    ]
    try:
        busy_slots = get_busy_slots(slot_date, list(DAILY_SLOTS))
    except CalendarServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    available = [slot for slot in available if slot not in busy_slots]
    return {"date": slot_date.isoformat(), "available_slots": available}


@router.post("/book", status_code=201)
def book_appointment(req: BookingRequest, db: Session = Depends(get_db)):
    slot_time = _validate_slot(db, req.slot_time)
    customer_name = req.customer_name.strip()
    customer_phone = req.customer_phone.strip()
    service_type = req.service_type.strip()
    if not customer_name or not customer_phone or not service_type:
        raise HTTPException(status_code=422, detail="Name, phone number, and service are required.")

    appointment = Appointment(
        customer_name=customer_name,
        customer_phone=customer_phone,
        service_type=service_type,
        slot_time=slot_time,
        sms_consent=req.sms_consent,
        reminder_call_consent=req.reminder_call_consent,
    )
    db.add(appointment)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Slot was booked by another caller.") from exc
    db.refresh(appointment)

    calendar = _calendar_result(create_appointment_event, appointment)
    if calendar["event_id"] is not None:
        appointment.calendar_event_id = calendar["event_id"]
        db.commit()
    confirmation = _send_confirmation(appointment)
    return {
        "success": True,
        "appointment_id": appointment.id,
        "slot_time": appointment.slot_time,
        "status": appointment.status,
        "integrations": {
            "calendar": calendar["status"],
            "sms": confirmation["status"],
            "sms_message_id": confirmation.get("message_id"),
        },
        "integration_errors": [
            result["error"]
            for result in (calendar, confirmation)
            if result.get("error")
        ],
    }


@router.post("/{appointment_id}/cancel")
def cancel_appointment(
    appointment_id: int,
    req: CancelRequest | None = None,
    db: Session = Depends(get_db),
):
    appointment = db.get(Appointment, appointment_id)
    if appointment is None:
        raise HTTPException(status_code=404, detail="Appointment not found.")
    if appointment.status != "CONFIRMED":
        raise HTTPException(status_code=409, detail="Only confirmed appointments can be cancelled.")
    if req and req.caller_phone and req.caller_phone.strip() != appointment.customer_phone:
        raise HTTPException(status_code=404, detail="Appointment not found for this caller.")

    calendar = _calendar_result(delete_appointment_event, appointment.calendar_event_id)
    appointment.status = "CANCELLED"
    db.commit()

    sms = {"status": "not_consented"}
    if appointment.sms_consent and sms_is_configured():
        try:
            message_id = send_sms(
                appointment.customer_phone,
                f"Your {appointment.service_type} appointment on {appointment.slot_time} has been cancelled. Reply STOP to opt out.",
            )
            sms = {"status": "sent", "message_id": message_id}
        except SmsServiceError as exc:
            logger.error("%s", exc)
            sms = {"status": "failed", "error": str(exc)}
    return {
        "success": True,
        "status": appointment.status,
        "integrations": {
            "calendar": calendar["status"],
            "sms": sms["status"],
            "sms_message_id": sms.get("message_id"),
        },
        "integration_errors": [
            result["error"] for result in (calendar, sms) if result.get("error")
        ],
    }


@router.post("/{appointment_id}/reschedule")
def reschedule_appointment(
    appointment_id: int,
    req: RescheduleRequest,
    db: Session = Depends(get_db),
):
    appointment = db.get(Appointment, appointment_id)
    if appointment is None:
        raise HTTPException(status_code=404, detail="Appointment not found.")
    if appointment.status != "CONFIRMED":
        raise HTTPException(status_code=409, detail="Only confirmed appointments can be rescheduled.")
    if req.caller_phone and req.caller_phone.strip() != appointment.customer_phone:
        raise HTTPException(status_code=404, detail="Appointment not found for this caller.")

    new_slot = _validate_slot(db, req.slot_time, exclude_id=appointment.id)
    old_slot = appointment.slot_time
    appointment.slot_time = new_slot
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        appointment.slot_time = old_slot
        raise HTTPException(status_code=409, detail="Slot was booked by another caller.") from exc
    db.refresh(appointment)

    calendar = _calendar_result(
        update_appointment_event,
        appointment.calendar_event_id,
        appointment,
    )
    if calendar.get("event_id"):
        appointment.calendar_event_id = calendar["event_id"]
        db.commit()
    sms = {"status": "not_consented"}
    if appointment.sms_consent and sms_is_configured():
        try:
            message_id = send_sms(
                appointment.customer_phone,
                f"Your {appointment.service_type} appointment is rescheduled to {new_slot}. Reply STOP to opt out.",
            )
            sms = {"status": "sent", "message_id": message_id}
        except SmsServiceError as exc:
            logger.error("%s", exc)
            sms = {"status": "failed", "error": str(exc)}
    return {
        "success": True,
        "appointment_id": appointment.id,
        "slot_time": appointment.slot_time,
        "integrations": {
            "calendar": calendar["status"],
            "sms": sms["status"],
            "sms_message_id": sms.get("message_id"),
        },
        "integration_errors": [
            result["error"] for result in (calendar, sms) if result.get("error")
        ],
    }


@router.get("")
def list_appointments(db: Session = Depends(get_db)):
    return db.query(Appointment).order_by(Appointment.id.desc()).all()


@router.get("/mine")
def list_callers_appointments(
    phone: str = Query(min_length=1, max_length=40),
    db: Session = Depends(get_db),
):
    appointments = db.query(Appointment).filter(
        Appointment.customer_phone == phone.strip(),
        Appointment.status == "CONFIRMED",
        Appointment.slot_time >= clinic_now().isoformat(),
    ).order_by(Appointment.slot_time.asc()).all()
    return [
        {
            "id": appointment.id,
            "customer_name": appointment.customer_name,
            "service_type": appointment.service_type,
            "slot_time": appointment.slot_time,
            "status": appointment.status,
        }
        for appointment in appointments
    ]
