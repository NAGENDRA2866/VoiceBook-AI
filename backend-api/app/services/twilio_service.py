import os
from urllib.parse import urlencode

class TwilioServiceError(RuntimeError):
    pass


def telephony_is_configured() -> bool:
    return all(
        os.getenv(key)
        for key in ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_PHONE_NUMBER")
    )


def create_reminder_call(appointment) -> str:
    required = ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_PHONE_NUMBER", "PUBLIC_BACKEND_URL")
    missing = [key for key in required if not os.getenv(key)]
    if missing:
        raise TwilioServiceError(f"Outbound calling is missing configuration: {', '.join(missing)}")

    query = urlencode({"appointment_id": appointment.id})
    callback_url = f"{os.environ['PUBLIC_BACKEND_URL'].rstrip('/')}/telephony/outbound?{query}"
    try:
        from twilio.rest import Client

        client = Client(os.environ["TWILIO_ACCOUNT_SID"], os.environ["TWILIO_AUTH_TOKEN"])
        result = client.calls.create(
            to=appointment.customer_phone,
            from_=os.environ["TWILIO_PHONE_NUMBER"],
            url=callback_url,
            method="POST",
        )
        if not result.sid:
            raise TwilioServiceError("Twilio did not return a reminder call ID.")
        return result.sid
    except TwilioServiceError:
        raise
    except Exception as exc:
        raise TwilioServiceError(f"Twilio reminder call failed: {exc}") from exc
