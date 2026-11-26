import os
from datetime import datetime
from zoneinfo import ZoneInfo


def clinic_timezone() -> ZoneInfo:
    return ZoneInfo(os.getenv("CLINIC_TIMEZONE", "UTC"))


def clinic_now() -> datetime:
    return datetime.now(clinic_timezone()).replace(tzinfo=None)
