"""Время из базы в UTC"""

from datetime import datetime, timezone


def as_utc(value: datetime) -> datetime:
    # sqlite иногда отдаёт время без часового пояса
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)
