import os


class SmsServiceError(RuntimeError):
    pass


def sms_is_configured() -> bool:
    return all(
        bool(os.getenv(key))
        for key in ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_PHONE_NUMBER")
    )


def send_sms(to_phone: str, message: str) -> str:
    if not sms_is_configured():
        raise SmsServiceError("Twilio SMS is not configured.")

    try:
        from twilio.rest import Client

        client = Client(os.environ["TWILIO_ACCOUNT_SID"], os.environ["TWILIO_AUTH_TOKEN"])
        result = client.messages.create(
            to=to_phone,
            from_=os.environ["TWILIO_PHONE_NUMBER"],
            body=message,
        )
        if not result.sid:
            raise SmsServiceError("Twilio did not return an SMS message ID.")
        return result.sid
    except SmsServiceError:
        raise
    except Exception as exc:
        raise SmsServiceError(f"Twilio SMS delivery failed: {exc}") from exc


def send_booking_confirmation(appointment) -> str:
    return send_sms(
        appointment.customer_phone,
        (
            f"Your {appointment.service_type} appointment is booked for "
            f"{appointment.slot_time.replace('T', ' ')}. Reply STOP to opt out."
        ),
    )