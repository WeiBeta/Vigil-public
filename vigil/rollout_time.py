"""Parse and compare strict UTC rollout timestamps with integer nanosecond precision."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
import re


_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_ZERO = timedelta(0)
_NS_PER_SECOND = 1_000_000_000
_NS_PER_MICROSECOND = 1_000
_ROLLOUT_UTC = re.compile(
    r"([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2})(?:\.([0-9]{1,9}))?Z"
)


def parse_rollout_utc_ns(value: object) -> int | None:
    """Parse a strict UTC 'Z' rollout timestamp (0..9 fractional digits) into integer UTC ns."""
    if type(value) is not str:
        return None
    match = _ROLLOUT_UTC.fullmatch(value)
    if match is None:
        return None
    try:
        delta = datetime.fromisoformat(match[1] + "Z") - _EPOCH
    except ValueError:
        return None
    return (
        (delta.days * 86_400 + delta.seconds) * _NS_PER_SECOND
        + int((match[2] or "").ljust(9, "0"))
    )


def parse_rollout_timestamp(value: object) -> tuple[str, int] | None:
    """Validate a rollout timestamp, returning the preserved raw string and exact UTC ns."""
    utc_ns = parse_rollout_utc_ns(value)
    if utc_ns is None:
        return None
    assert type(value) is str
    return value, utc_ns


def validate_rollout_timestamp(value: object) -> str | None:
    """Return the exact original string when valid, or None otherwise."""
    if parse_rollout_utc_ns(value) is None:
        return None
    assert type(value) is str
    return value


def datetime_to_utc_ns(value: object) -> int:
    """Convert an aware UTC datetime to exact integer UTC nanoseconds without float rounding."""
    if type(value) is not datetime or value.tzinfo is None or value.utcoffset() != _ZERO:
        raise ValueError("invalid_utc_datetime")
    delta = value - _EPOCH
    return ((delta.days * 86_400 + delta.seconds) * 1_000_000 + delta.microseconds) * _NS_PER_MICROSECOND
