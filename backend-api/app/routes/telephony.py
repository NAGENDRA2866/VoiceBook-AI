import os
from xml.sax.saxutils import escape
from xml.sax.saxutils import quoteattr

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from twilio.request_validator import RequestValidator

from app.core.database import get_db
from app.core.security import require_api_access
from app.models.models import Appointment, CallLog

router = APIRouter(prefix="/telephony", tags=["Telephony"])


class CallSummary(BaseModel):
    call_sid: str = Field(min_length=1, max_length=64)
    caller_phone: str | None = Field(default=None, max_length=40)
    direction: str = Field(default="INBOUND", max_length=20)
    transcript: str = Field(default="", max_length=250_000)
    outcome: str = Field(default="COMPLETED", max_length=40)
    avg_latency_ms: int = Field(default=0, ge=0)


def _validate_twilio_request(request: Request, params: dict, signature: str | None):
    auth_token = os.getenv("TWILIO_AUTH_TOKEN")
    if not auth_token:
        if os.getenv("APP_ENV", "development").lower() == "production":
            raise HTTPException(status_code=503, detail="Twilio webhook validation is not configured.")
        return

    if not signature:
        raise HTTPException(status_code=403, detail="Missing Twilio request signature.")
    base_url = os.getenv("PUBLIC_BACKEND_URL", str(request.base_url).rstrip("/"))
    url = f"{base_url.rstrip('/')}{request.url.path}"
    if request.url.query:
        url = f"{url}?{request.url.query}"
    if not RequestValidator(auth_token).validate(url, params, signature):
        raise HTTPException(status_code=403, detail="Invalid Twilio request signature.")


def _stream_twiml(ws_url: str, custom_parameters: dict[str, str]) -> str:
    params = "".join(
        f"<Parameter name={quoteattr(name)} value={quoteattr(value)} />"
        for name, value in custom_parameters.items()
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f"<Response><Connect><Stream url={quoteattr(ws_url)}>{params}</Stream></Connect></Response>"
    )


@router.post("/incoming")
async def incoming_call(
    request: Request,
    db: Session = Depends(get_db),
    signature: str | None = Header(default=None, alias="X-Twilio-Signature"),
):
    form = await request.form()
    params = dict(form.multi_items())
    _validate_twilio_request(request, params, signature)

    call_sid = str(form.get("CallSid", ""))
    caller_phone = str(form.get("From", "Unknown"))
    if not call_sid:
        raise HTTPException(status_code=422, detail="Twilio did not provide a CallSid.")

    log = db.query(CallLog).filter(CallLog.call_sid == call_sid).first()
    if log is None:
        db.add(CallLog(call_sid=call_sid, caller_phone=caller_phone, direction="INBOUND"))
        db.commit()

    twiml = _stream_twiml(
        request.app.state.voice_engine_ws_url,
        {"caller_phone": caller_phone, "call_sid": call_sid, "mode": "INBOUND"},
    )
    return Response(content=twiml, media_type="application/xml")


@router.post("/outbound")
async def outbound_call(
    request: Request,
    appointment_id: int,
    db: Session = Depends(get_db),
    signature: str | None = Header(default=None, alias="X-Twilio-Signature"),
):
    form = await request.form()
    _validate_twilio_request(request, dict(form.multi_items()), signature)

    appointment = db.get(Appointment, appointment_id)
    if appointment is None or appointment.status != "CONFIRMED":
        return Response(
            content='<?xml version="1.0" encoding="UTF-8"?><Response><Say>This appointment is no longer active.</Say></Response>',
            media_type="application/xml",
        )

    return Response(
        content=_stream_twiml(
            request.app.state.voice_engine_ws_url,
            {
                "mode": "REMINDER",
                "caller_phone": appointment.customer_phone,
                "customer_name": appointment.customer_name,
                "slot_time": appointment.slot_time,
            },
        ),
        media_type="application/xml",
    )


@router.post("/sms")
async def incoming_sms(
    request: Request,
    db: Session = Depends(get_db),
    signature: str | None = Header(default=None, alias="X-Twilio-Signature"),
):
    form = await request.form()
    _validate_twilio_request(request, dict(form.multi_items()), signature)

    sender = str(form.get("From", "")).strip()
    body = str(form.get("Body", "")).strip().upper()
    if not sender:
        raise HTTPException(status_code=422, detail="Twilio did not provide a sender number.")

    if body in {"STOP", "STOPALL", "UNSUBSCRIBE", "CANCEL", "END", "QUIT"}:
        db.query(Appointment).filter(
            Appointment.customer_phone == sender,
            Appointment.sms_consent.is_(True),
        ).update({"sms_consent": False}, synchronize_session=False)
        db.commit()
        reply = "You have been unsubscribed from VoiceBook AI text reminders."
    elif body == "HELP":
        reply = "For appointment help, please contact the clinic directly."
    elif body == "START":
        reply = "To opt in to appointment texts, please contact the clinic or give consent when booking."
    else:
        reply = "For appointment help, please contact the clinic directly."

    twiml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f"<Response><Message>{escape(reply)}</Message></Response>"
    )
    return Response(content=twiml, media_type="application/xml")


@router.post("/logs/sync")
def sync_call_summary(
    summary: CallSummary,
    db: Session = Depends(get_db),
    authorization: str | None = Header(default=None),
):
    api_token = os.getenv("VOICE_ENGINE_API_TOKEN")
    if api_token and authorization != f"Bearer {api_token}":
        raise HTTPException(status_code=403, detail="Invalid voice-engine API token.")
    if not api_token and os.getenv("APP_ENV", "development").lower() == "production":
        raise HTTPException(status_code=503, detail="Voice-engine API authentication is not configured.")

    log = db.query(CallLog).filter(CallLog.call_sid == summary.call_sid).first()
    if log is None:
        log = CallLog(
            call_sid=summary.call_sid,
            caller_phone=summary.caller_phone or "Unknown",
        )
        db.add(log)

    if summary.caller_phone:
        log.caller_phone = summary.caller_phone
    log.direction = summary.direction
    log.transcript = summary.transcript
    log.outcome = summary.outcome
    log.avg_latency_ms = summary.avg_latency_ms
    db.commit()
    db.refresh(log)
    return {"success": True, "call_log_id": log.id}


@router.get("/logs", dependencies=[Depends(require_api_access)])
def list_call_logs(db: Session = Depends(get_db)):
    return db.query(CallLog).order_by(CallLog.id.desc()).all()
