from datetime import date, datetime, time, timezone

from app.core.config import settings


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def local_now() -> datetime:
    return now_utc().astimezone(settings.timezone)


def local_today() -> date:
    return local_now().date()


def start_of_local_day(day: date | None = None) -> datetime:
    target = day or local_today()
    return datetime.combine(target, time.min, tzinfo=settings.timezone).astimezone(timezone.utc)

