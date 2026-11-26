import logging
import os
from datetime import datetime, timedelta

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy.exc import IntegrityError

from app.core.database import SessionLocal
from app.core.timezone import clinic_now, clinic_timezone
from app.models.models import Appointment, ReminderDispatch
from app.services.sms_service import SmsServiceError, send_sms, sms_is_configured
from app.services.twilio_service import TwilioServiceError, create_reminder_call

logger = logging.getLogger(__name__)
REMINDER_HOURS = int(os.getenv("REMINDER_HOURS", "24"))


def dispatch_due_reminders():
    channels = {
        channel.strip().lower()
        for channel in os.getenv("REMINDER_CHANNELS", "sms").split(",")
        if channel.strip()
    }
    now = clinic_now()
    timezone = clinic_timezone()

    with SessionLocal() as db:
        appointments = db.query(Appointment).filter(
            Appointment.status == "CONFIRMED"
        ).all()
        for appointment in appointments:
            appointment_time = datetime.fromisoformat(appointment.slot_time).replace(tzinfo=timezone)
            local_now = now.replace(tzinfo=timezone)
            due_time = appointment_time - timedelta(hours=REMINDER_HOURS)
            if due_time > local_now or appointment_time <= local_now:
                continue

            for channel in channels:
                if channel == "sms" and not appointment.sms_consent:
                    logger.debug(
                        "SMS reminder skipped for appointment %s because the caller did not consent.",
                        appointment.id,
                    )
                    continue
                if channel == "voice" and not appointment.reminder_call_consent:
                    logger.debug(
                        "Voice reminder skipped for appointment %s because the caller did not consent.",
                        appointment.id,
                    )
                    continue
                existing = db.query(ReminderDispatch).filter(
                    ReminderDispatch.appointment_id == appointment.id,
                    ReminderDispatch.channel == channel,
                ).first()
                if existing and existing.status in {"SENT", "FAILED"}:
                    continue
                if existing is None:
                    existing = ReminderDispatch(
                        appointment_id=appointment.id,
                        channel=channel,
                        status="PENDING",
                    )
                    db.add(existing)
                    try:
                        db.commit()
                    except IntegrityError:
                        db.rollback()
                        continue

                try:
                    if channel == "sms":
                        if not sms_is_configured():
                            raise SmsServiceError("SMS reminder skipped: Twilio SMS is not configured.")
                        provider_id = send_sms(
                            appointment.customer_phone,
                            (
                                f"Reminder: your {appointment.service_type} appointment is "
                                f"{appointment.slot_time.replace('T', ' ')}. Reply STOP to opt out."
                            ),
                        )
                    elif channel == "voice":
                        provider_id = create_reminder_call(appointment)
                    else:
                        raise ValueError(f"Unsupported reminder channel: {channel}")
                    existing.status = "SENT"
                    existing.provider_id = provider_id
                    existing.sent_at = clinic_now()
                    existing.error = None
                    db.commit()
                except (SmsServiceError, TwilioServiceError, ValueError) as exc:
                    existing.status = "FAILED"
                    existing.error = str(exc)
                    db.commit()
                    logger.error(
                        "Reminder %s for appointment %s failed: %s",
                        channel,
                        appointment.id,
                        exc,
                    )


def start_scheduler():
    channels = os.getenv("REMINDER_CHANNELS", "").strip()
    if not channels:
        logger.info("Reminder scheduler disabled because REMINDER_CHANNELS is empty.")
        return None

    scheduler = BackgroundScheduler()
    scheduler.add_job(
        dispatch_due_reminders,
        "interval",
        minutes=1,
        id="appointment-reminders",
        replace_existing=True,
        max_instances=1,
    )
    scheduler.start()
    logger.info("Appointment reminder scheduler started.")
    return scheduler